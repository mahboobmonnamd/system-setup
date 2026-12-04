#!/usr/bin/env python3
"""Manage independent guest task checkouts and disposable caches."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import time


DEFAULT_ROOT = Path.home() / ".local/share/agent-workspace"
TASK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
# Only remove creates these, after verifying the task, so finishing one loses nothing.
REMOVING = re.compile(r"\.removing-([A-Za-z0-9][A-Za-z0-9_.-]{0,79})-[0-9]+")
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
CACHE_DIRS = {
    "XDG_CACHE_HOME": "xdg",
    "TMPDIR": "tmp",
    "CARGO_TARGET_DIR": "cargo-target",
    "npm_config_cache": "npm",
    "PIP_CACHE_DIR": "pip",
    "UV_CACHE_DIR": "uv",
    "GOCACHE": "go-build",
    "GOMODCACHE": "go-mod",
}


GIT_LOCATION_VARIABLES = (
    "GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_INDEX_FILE", "GIT_NAMESPACE",
)


class WorkspaceError(Exception):
    pass


class TaskBusy(WorkspaceError):
    pass


def task_id(value):
    if not TASK_ID.fullmatch(value):
        raise argparse.ArgumentTypeError("expected an ID of 1–80 letters, digits, dots, underscores or hyphens, starting with a letter or digit")
    return value


def retention_days(value):
    days = int(value)
    if days < 0:
        raise argparse.ArgumentTypeError("retention must be zero or greater")
    return days


@contextmanager
def directory(path, parent=None):
    fd = os.open(path, DIRECTORY_FLAGS, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


@contextmanager
def lease(task, name, *, wait=False):
    lock = os.open(
        "lease", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
        0o600, dir_fd=task,
    )
    try:
        if not stat.S_ISREG(os.fstat(lock).st_mode):
            raise WorkspaceError(f"Invalid lease file for {name}")
        flags = fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB
        try:
            fcntl.flock(lock, flags)
        except BlockingIOError as error:
            raise TaskBusy(f"Task {name} is busy") from error
        yield lock
    finally:
        os.close(lock)


def entry(name, task):
    try:
        return os.stat(name, dir_fd=task, follow_symlinks=False)
    except FileNotFoundError:
        return None


def marker(name, task):
    info = entry(name, task)
    if info is not None and not stat.S_ISREG(info.st_mode):
        raise WorkspaceError(f"Invalid {name} marker")
    return info


def mark(name, task):
    os.close(os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=task))


def user_manager():
    """True when this account has a systemd user manager that can own task scopes."""
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    os.environ["XDG_RUNTIME_DIR"] = runtime
    return bool(os.path.exists(os.path.join(runtime, "systemd/private"))
                and shutil.which("systemd-run") and shutil.which("systemctl"))


def scopes(name="*"):
    """Names of live task scopes. ':' cannot occur in a task ID, so patterns cannot overlap."""
    if not user_manager():
        return []
    result = subprocess.run(
        ["systemctl", "--user", "list-units", "--type=scope", "--state=running",
         "--no-legend", "--plain", f"agent-task:{name}:*.scope"],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise WorkspaceError("Could not query running task processes")
    return [line.split()[0] for line in result.stdout.splitlines() if line.strip()]


def require_idle(name):
    if scopes(name):
        raise TaskBusy(f"Task {name} still has running processes; run: guest-workspace stop {name}")


def stop(args):
    units = scopes(args.task)
    if units and subprocess.run(["systemctl", "--user", "stop", *units]).returncode:
        raise WorkspaceError(f"Could not stop the processes of {args.task}")
    require_idle(args.task)
    return 0


def mkdir(name, parent):
    try:
        os.mkdir(name, 0o700, dir_fd=parent)
    except FileExistsError:
        pass


def short_temporary(root, name):
    key = hashlib.sha256(os.fsencode(root / name)).hexdigest()[:16]
    return Path(f"/tmp/aw-{os.getuid()}-{key}")


def temporary_directory(root, name, cache):
    """Unix socket paths are limited to about 107 bytes, so long task paths use /tmp."""
    if len(str(cache / "tmp")) <= 70:
        return cache / "tmp"
    path = short_temporary(root, name)
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        pass
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise WorkspaceError(f"Unsafe temporary directory: {path}")
    return path


def discard_temporary(root, name):
    path = short_temporary(root, name)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid():
        shutil.rmtree(path, ignore_errors=True)


def start(args, root, root_fd):
    checkout = root / args.task / "checkout"
    os.mkdir(args.task, 0o700, dir_fd=root_fd)
    with directory(args.task, root_fd) as task, lease(task, args.task, wait=True) as lock:
        git = ["git", "clone", "--no-local"]
        if args.ref:
            git += ["--branch", args.ref]
        git += ["--", args.repo, str(checkout)]
        env = os.environ.copy()
        for name in GIT_LOCATION_VARIABLES:
            env.pop(name, None)
        result = subprocess.run(git, stdout=sys.stderr, env=env, pass_fds=(lock,))
        if result.returncode:
            raise WorkspaceError(f"Clone failed for {args.task}, which remains reserved as incomplete")
        mark("active", task)
    print(checkout)
    return 0


def registered_worktrees(checkout):
    """Existing linked worktrees, read from Git's own records rather than by running Git,
    so a damaged repository cannot hide one from cleanup. Unreadable records refuse."""
    records = checkout / ".git" / "worktrees"
    if not os.path.lexists(records):
        return []
    if records.is_symlink() or not records.is_dir():
        raise WorkspaceError(f"Unreadable worktree records in {records}")
    paths = []
    try:
        for record in records.iterdir():
            # gitdir names the worktree's own .git file, absolute or relative to the record.
            gitdir = (record / "gitdir").read_text(errors="surrogateescape").strip()
            paths.append((record / gitdir).parent.resolve())
    except OSError as error:
        raise WorkspaceError(f"Unreadable worktree records in {records}: {error}") from error
    return [path for path in paths if path.exists() and path != checkout.resolve()]


def require_no_scratch_worktree(root, name, *, any_repository=False):
    scratch = ((root / name / "cache").resolve(), short_temporary(root, name).resolve())
    for path in registered_worktrees(root / name / "checkout"):
        if any(path.is_relative_to(base) for base in scratch):
            raise WorkspaceError(f"A linked worktree is in disposable storage; move or remove it first: {path}")
    if any_repository:
        # Any repository can register a worktree here, and its records live elsewhere.
        # Ordinary clones in tool caches have a .git directory; a linked worktree has a
        # .git file naming .../worktrees/NAME. Submodule checkouts name .../modules/NAME.
        for base in scratch:
            if not os.path.lexists(base):  # nothing there yet, so nothing to protect
                continue
            try:
                for current, directories, files in os.walk(base, onerror=walk_failure):
                    if ".git" in files and is_linked_worktree(Path(current) / ".git", base):
                        raise WorkspaceError("A linked worktree is in disposable storage; move or remove it "
                                             f"first: {current}")
            except OSError as error:
                raise WorkspaceError(f"Could not check {base} for worktrees ({error}); "
                                     f"make it readable with: chmod -R u+rX {base}") from error


def is_linked_worktree(dot_git, base):
    try:
        text = dot_git.read_bytes()[:4096].decode(errors="replace")
    except OSError:
        return True  # unreadable: assume it matters
    if not text.startswith("gitdir:"):
        return True
    # Disposable only when it is a submodule of a clone that is itself in this storage:
    # its Git directory is a whole repository (no commondir, as Git marks linked
    # worktrees) inside the base. A separate Git directory elsewhere, a linked worktree,
    # or anything unclear holds work the cache does not, so it is kept.
    gitdir = dot_git.parent / text[len("gitdir:"):].strip()
    try:
        disposable = (gitdir.resolve().is_relative_to(base) and (gitdir / "HEAD").is_file()
                      and not (gitdir / "commondir").exists())
    except OSError:
        return True
    return not disposable


def run(args, root, task, lock):
    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        raise WorkspaceError("Specify a command after the task ID")
    if marker("released", task):
        raise WorkspaceError(f"Task {args.task} has been released")
    if not marker("active", task):
        raise WorkspaceError(f"Task {args.task} is incomplete")
    checkout = root / args.task / "checkout"
    cache = checkout.parent / "cache"
    scoped = user_manager()  # sets XDG_RUNTIME_DIR before the environment is copied
    env = os.environ.copy()
    with directory("checkout", task):
        mkdir("cache", task)
        with directory("cache", task) as cache_fd:
            for variable, child in CACHE_DIRS.items():
                mkdir(child, cache_fd)
                with directory(child, cache_fd):
                    env[variable] = str(cache / child)
            env["TMPDIR"] = str(temporary_directory(root, args.task, cache))
            if scoped:
                # A scope tracks every descendant, including daemons that drop the lease.
                command = ["systemd-run", "--user", "--scope", "--quiet", "--collect",
                           "--property=TimeoutStopSec=10",
                           # One task cannot take all guest memory or process slots.
                           "--property=MemoryMax=75%", "--property=TasksMax=8192",
                           f"--unit=agent-task:{args.task}:{os.getpid()}.scope", "--", *command]
            # Terminal interrupts go to the whole process group. Wait for the command to
            # handle them; a caught handler is reset to the default in the child.
            previous = {number: signal.signal(number, lambda *_: None)
                        for number in (signal.SIGINT, signal.SIGQUIT)}
            try:
                result = subprocess.run(command, cwd=checkout, env=env, pass_fds=(lock,))
            finally:
                for number, handler in previous.items():
                    signal.signal(number, handler)
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


def finish(args, root, task):
    if not marker("active", task):
        raise WorkspaceError(f"Task {args.task} is incomplete")
    require_idle(args.task)
    require_no_scratch_worktree(root, args.task, any_repository=True)
    if not marker("released", task):
        mark("released", task)
    return 0


def task_names(root_fd):
    return sorted(name for name in os.listdir(root_fd) if TASK_ID.fullmatch(name))


def list_tasks(root, root_fd):
    # Entries that are not tasks are shown too, so nothing in the root uses space unseen.
    for name in sorted(set(os.listdir(root_fd)) - set(task_names(root_fd))):
        status = "interrupted-removal" if REMOVING.fullmatch(name) else "unmanaged"
        print(name, status, root / name, sep="\t")
    for name in task_names(root_fd):
        info = entry(name, root_fd)
        if info is None or not stat.S_ISDIR(info.st_mode):
            print(name, "unmanaged", root / name, sep="\t")
            continue
        try:
            with directory(name, root_fd) as task:
                if not ({"checkout", "lease", "active", "released"} & set(os.listdir(task))):
                    print(name, "unmanaged", root / name, sep="\t")
                    continue
                status = "incomplete"
                if marker("released", task):
                    status = "released"
                elif marker("active", task):
                    status = "active"
            if scopes(name):
                status += ",running"
        except (OSError, WorkspaceError):
            status = "invalid"
        print(name, status, root / name / "checkout", sep="\t")
    return 0


def make_cache_writable(name, parent):
    with directory(name, parent) as cache:
        info = os.fstat(cache)
        if not info.st_mode & stat.S_IWUSR:
            os.fchmod(cache, stat.S_IMODE(info.st_mode) | stat.S_IWUSR)
        with os.scandir(cache) as entries:
            for child in entries:
                if child.is_dir(follow_symlinks=False):
                    make_cache_writable(child.name, cache)


def clean_task(name, root, root_fd, retention):
    info = entry(name, root_fd)
    if info is None or not stat.S_ISDIR(info.st_mode):
        return
    with directory(name, root_fd) as task, lease(task, name):
        released = marker("released", task)
        if not marker("active", task) or not released or scopes(name):
            return
        cache = entry("cache", task)
        if cache is None or not stat.S_ISDIR(cache.st_mode):
            return
        if time.time() - released.st_mtime >= retention:
            require_no_scratch_worktree(root, name, any_repository=True)
            try:
                shutil.rmtree("cache", dir_fd=task)
            except PermissionError:
                make_cache_writable("cache", task)
                shutil.rmtree("cache", dir_fd=task)
            discard_temporary(root, name)
            print(name)


def clean(args, root, root_fd):
    if not shutil.rmtree.avoids_symlink_attacks:
        raise WorkspaceError("Symlink-resistant directory cleanup is unavailable")
    failed = False
    for name in sorted(os.listdir(root_fd)):
        leftover = REMOVING.fullmatch(name)
        info = entry(name, root_fd) if leftover else None
        if info is not None and stat.S_ISDIR(info.st_mode):
            try:
                discard_tree(name, root_fd)
                if entry(leftover.group(1), root_fd) is None:  # a new task may reuse the name
                    discard_temporary(root, leftover.group(1))
                print(name)
            except OSError as error:
                print(f"workspace: {name}: {error}", file=sys.stderr)
                failed = True
    for name in task_names(root_fd):
        try:
            clean_task(name, root, root_fd, args.min_age_days * 86400)
        except TaskBusy:
            continue
        except (OSError, WorkspaceError) as error:
            print(f"workspace: {name}: {error}", file=sys.stderr)
            failed = True
    return int(failed)


def git_output(checkout, *args, failure=None):
    env = {key: value for key, value in os.environ.items() if key not in GIT_LOCATION_VARIABLES}
    result = subprocess.run(["git", "-C", str(checkout), *args], env=env, stdout=subprocess.PIPE)
    if result.returncode:
        raise WorkspaceError(failure or f"git {args[0]} failed; the checkout was kept")
    return result.stdout.decode(errors="surrogateescape")


def unrecoverable(checkout, discard_ignored, discard_reflog):
    """Return the first reason why deleting this checkout could lose work, else None."""
    if not (checkout / ".git").is_dir() or (checkout / ".git").is_symlink():
        return "the checkout has no ordinary Git directory"
    origin = git_output(checkout, "config", "--get", "remote.origin.url",
                        failure="no origin remote is configured").strip()
    if not origin.startswith(("https://", "ssh://")):
        return "origin is not an HTTPS or SSH URL, so nothing proves a durable copy exists"
    for name, reason in (("modules", "submodule repositories"), ("lfs", "Git LFS objects"),
                         ("worktrees", "linked worktrees")):
        path = checkout / ".git" / name
        if path.exists() and any(path.iterdir()):
            return f"the checkout holds {reason} that this command cannot verify"
    config = git_output(checkout, "config", "--local", "--list", "--name-only").lower().splitlines()
    if "core.worktree" in config:
        return "core.worktree redirects Git away from this directory"
    top = git_output(checkout, "rev-parse", "--show-toplevel").rstrip("\n")
    if not os.path.samefile(top, checkout):
        return "Git reports a different working tree"
    for name in ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD",
                 "REVERT_HEAD", "MERGE_AUTOSTASH", "BISECT_LOG", "sequencer"):
        if os.path.lexists(checkout / ".git" / name):
            return f"a Git operation is in progress ({name})"
    for current, directories, files in os.walk(checkout, onerror=walk_failure):
        if Path(current) != checkout and (".git" in directories or ".git" in files):
            return f"a nested repository exists at {Path(current).relative_to(checkout)}"
        if ".git" in directories:
            directories.remove(".git")
    if any(line.startswith("160000 ") for line in git_output(checkout, "ls-files", "--stage").splitlines()):
        return "the index records a nested repository or submodule"
    for line in git_output(checkout, "for-each-ref",
                           "--format=%(objecttype)\t%(*objecttype)\t%(refname)").splitlines():
        kind, target, ref = line.split("\t", 2)
        if kind != "commit" and not (kind == "tag" and target == "commit"):
            return f"ref {ref} holds a {target or kind} that cannot be verified on origin"
    if any(line[:1].islower() or line.startswith("S ")
           for line in git_output(checkout, "ls-files", "-v").splitlines()):
        return "files are hidden from status by assume-unchanged or skip-worktree"
    status = git_output(checkout, "status", "--porcelain", "--untracked-files=all",
                        "--ignored=matching", "--ignore-submodules=none").splitlines()
    if any(not line.startswith("!!") for line in status):
        return "there are uncommitted or untracked files"
    if status and not discard_ignored:
        shown = ", ".join(line[3:] for line in status[:5])
        return f"ignored files exist ({shown}); review them, then pass --discard-ignored"
    if git_output(checkout, "stash", "list").strip():
        return "the stash is not empty"
    git_output(checkout, "fetch", "--quiet", "--prune", "--no-tags", "origin",
               "+refs/heads/*:refs/remotes/origin/*",
               failure="could not fetch origin to confirm what it holds")
    if git_output(checkout, "rev-list", "--max-count=1", "HEAD", "--all", "--not",
                  "--remotes=origin").strip():
        return "commits are not on origin (compare git log --all --not --remotes=origin)"
    published = dict(reversed(line.split("\t", 1)) for line in git_output(
        checkout, "ls-remote", "--tags", "--refs", "origin",
        failure="could not fetch origin tags").splitlines())
    for line in git_output(checkout, "for-each-ref", "--format=%(objectname)\t%(refname)",
                           "refs/tags").splitlines():
        value, ref = line.split("\t", 1)
        if published.get(ref) != value:
            return f"tag {ref} is not on origin"
    if not discard_reflog and git_output(
            checkout, "rev-list", "--max-count=1", "--reflog", "--not", "--remotes=origin").strip():
        return "the reflog holds commits that origin lacks; review git reflog, then pass --discard-reflog"
    return None


def walk_failure(error):
    raise error


def remove(args, root, root_fd, task):
    if not marker("active", task):
        raise WorkspaceError(f"Task {args.task} is incomplete")
    if not marker("released", task):
        raise WorkspaceError(f"Release the task first: guest-workspace finish {args.task}")
    require_idle(args.task)
    beside = sorted(set(os.listdir(task)) - {"checkout", "cache", "lease", "active", "released"})
    if beside:
        raise WorkspaceError(f"Kept {args.task}: files exist beside the checkout ({', '.join(beside[:5])})")
    with directory("checkout", task):
        reason = unrecoverable(root / args.task / "checkout", args.discard_ignored, args.discard_reflog)
    if reason:
        raise WorkspaceError(f"Kept {args.task}: {reason}")
    require_no_scratch_worktree(root, args.task, any_repository=True)
    if not shutil.rmtree.avoids_symlink_attacks:
        raise WorkspaceError("Symlink-resistant directory cleanup is unavailable")
    # Rename first so an interrupted deletion can never look like an intact task.
    discarded = f".removing-{args.task}-{os.getpid()}"
    os.rename(args.task, discarded, src_dir_fd=root_fd, dst_dir_fd=root_fd)
    discard_tree(discarded, root_fd)
    discard_temporary(root, args.task)
    return 0


def discard_tree(name, parent):
    try:
        shutil.rmtree(name, dir_fd=parent)
    except PermissionError:
        make_cache_writable(name, parent)
        shutil.rmtree(name, dir_fd=parent)


def export(args, root, task):
    if not marker("active", task):
        raise WorkspaceError(f"Task {args.task} is incomplete")
    require_idle(args.task)
    if sys.stdout.isatty():
        raise WorkspaceError("Redirect the archive to a file")
    base = root / args.task
    checkout = base / "checkout"
    with directory("checkout", task):
        # A damaged repository must still be exportable, so only positive findings refuse.
        if os.path.lexists(checkout / ".git") and ((checkout / ".git").is_symlink() or not (checkout / ".git").is_dir()):
            raise WorkspaceError("The Git directory is stored elsewhere; back up the whole guest instead")
        require_no_scratch_worktree(root, args.task)
        for path in registered_worktrees(checkout):
            if not path.is_relative_to(base.resolve()):
                raise WorkspaceError(f"A linked worktree outside the task would be missed: {path}")
        found = subprocess.run(["git", "-C", str(checkout), "config", "--get", "core.worktree"],
                               capture_output=True).returncode
        if found == 0:
            raise WorkspaceError("core.worktree points the repository elsewhere; archive that tree first")
        if found != 1:  # 1 means unset; anything else means Git could not read the config
            raise WorkspaceError("Git could not read the repository configuration; back up the whole guest instead")
        try:
            borrowed = (checkout / ".git/objects/info/alternates").read_text(errors="surrogateescape")
        except FileNotFoundError:
            borrowed = ""
        for line in borrowed.splitlines():
            if line and not (checkout / ".git/objects" / line).resolve().is_relative_to(base.resolve()):
                raise WorkspaceError(f"Git objects are borrowed from outside the task: {line}")
    entries = sorted(set(os.listdir(task)) - {"cache", "lease"})
    return subprocess.run(["tar", "-C", str(base), "-czf", "-", "--", *entries]).returncode


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    commands = parser.add_subparsers(dest="action", required=True)
    start_parser = commands.add_parser("start")
    start_parser.add_argument("repo")
    start_parser.add_argument("task", type=task_id)
    start_parser.add_argument("--ref")
    run_parser = commands.add_parser("run")
    run_parser.add_argument("task", type=task_id)
    run_parser.add_argument("command", nargs=argparse.REMAINDER)
    finish_parser = commands.add_parser("finish")
    finish_parser.add_argument("task", type=task_id)
    clean_parser = commands.add_parser("clean")
    clean_parser.add_argument("--min-age-days", type=retention_days, default=7)
    commands.add_parser("list")
    for action in ("stop", "export"):
        commands.add_parser(action).add_argument("task", type=task_id)
    remove_parser = commands.add_parser("remove")
    remove_parser.add_argument("task", type=task_id)
    remove_parser.add_argument("--discard-ignored", action="store_true")
    remove_parser.add_argument("--discard-reflog", action="store_true")
    return parser.parse_args()


def main():
    args = parse_args()
    root = args.root.expanduser().absolute()
    root = root.parent.resolve() / root.name
    try:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with directory(root) as root_fd:
            if args.action == "start":
                return start(args, root, root_fd)
            if args.action == "list":
                return list_tasks(root, root_fd)
            if args.action == "clean":
                return clean(args, root, root_fd)
            if args.action == "stop":
                with directory(args.task, root_fd):
                    return stop(args)
            with directory(args.task, root_fd) as task, lease(task, args.task) as lock:
                if args.action == "run":
                    return run(args, root, task, lock)
                if args.action == "remove":
                    return remove(args, root, root_fd, task)
                if args.action == "export":
                    return export(args, root, task)
                return finish(args, root, task)
    except (OSError, WorkspaceError) as error:
        print(f"workspace: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
