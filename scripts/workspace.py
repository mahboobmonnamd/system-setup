#!/usr/bin/env python3
"""Manage registered Git repositories, task worktrees and disposable caches."""

import argparse
from contextlib import contextmanager, ExitStack
import fcntl
import hashlib
import importlib.util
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
# Provisioning installs the monitor modules here; a repository checkout has them alongside.
MONITOR_LIBRARY = Path("/usr/local/lib/devbox")
TASK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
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


def git_env():
    env = os.environ.copy()
    for name in GIT_LOCATION_VARIABLES:
        env.pop(name, None)
    return env


def git_checked(command, *, capture=False):
    result = subprocess.run(["git", *command], env=git_env(),
                            stdout=subprocess.PIPE if capture else sys.stderr, text=True)
    if result.returncode:
        raise WorkspaceError("Git operation failed; inspect the preceding diagnostic")
    return result.stdout.strip() if capture else None


@contextmanager
def registry(root, root_fd):
    # Hidden reserved directory cannot collide with valid task names.
    mkdir(".repositories", root_fd)
    with directory(".repositories", root_fd) as repos, lease(repos, "repository registry", wait=True):
        yield root / ".repositories"


def register(args, root, root_fd):
    with registry(root, root_fd) as repos:
        target = repos / args.name
        if os.path.lexists(target):
            raise WorkspaceError(f"Repository {args.name} is already registered or incomplete")
        # A normal no-checkout clone retains remote-tracking refs and push semantics.
        git_checked(["clone", "--no-local", "--no-checkout", "--", args.url, str(target)])
    print(target)
    return 0


def repositories(root, root_fd):
    with registry(root, root_fd) as repos:
        for path in sorted(repos.iterdir()):
            if TASK_ID.fullmatch(path.name) and path.is_dir() and not path.is_symlink():
                print(path.name, path, sep="\t")
    return 0


def linked_start(args, root, root_fd):
    with registry(root, root_fd) as repos:
        repo = repos / args.repo
        if not repo.is_dir() or repo.is_symlink():
            raise WorkspaceError(f"Unknown repository {args.repo}; register it first")
        # Fetch on task creation, without changing the registered clone's branch.
        git_checked(["-C", str(repo), "fetch", "--prune", "origin"])
        ref = args.ref or "refs/remotes/origin/HEAD"
        if args.ref and not args.ref.startswith("refs/"):
            candidate = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify",
                                        "--quiet", "--end-of-options",
                                        f"refs/remotes/origin/{ref}^{{commit}}"],
                                       env=git_env(), capture_output=True, text=True)
            if candidate.returncode == 0:
                ref = f"refs/remotes/origin/{ref}"
        commit = git_checked(["-C", str(repo), "rev-parse", "--verify",
                              "--end-of-options", ref + "^{commit}"], capture=True)
        checkout = root / args.task / "checkout"
        os.mkdir(args.task, 0o700, dir_fd=root_fd)
        with directory(args.task, root_fd) as task, lease(task, args.task, wait=True):
            # A unique branch is created immediately; never force or reuse an existing branch.
            git_checked(["-C", str(repo), "worktree", "add", "-b", f"workspace/{args.task}",
                         str(checkout), commit])
            mark("active", task)
        print(checkout)
    return 0


def start(args, root, root_fd):
    # Old URL/path invocations remain independent clones. Registered aliases default to worktrees.
    if TASK_ID.fullmatch(args.repo) and not args.clone:
        return linked_start(args, root, root_fd)
    if args.clone and TASK_ID.fullmatch(args.repo):
        with registry(root, root_fd) as repos:
            repo = repos / args.repo
            if not repo.is_dir() or repo.is_symlink():
                raise WorkspaceError(f"Unknown repository {args.repo}")
            args.repo = git_checked(["-C", str(repo), "remote", "get-url", "origin"], capture=True)
    return clone_start(args, root, root_fd)


def clone_start(args, root, root_fd):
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
    gitdir = checkout / ".git"
    if gitdir.is_file() and not gitdir.is_symlink():
        # Linked worktrees keep records in the shared common directory.
        common = git_checked(["-C", str(checkout), "rev-parse", "--git-common-dir"], capture=True)
        gitdir = (checkout / common).resolve()
    records = gitdir / "worktrees"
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
        # Ordinary clones in tool caches have a .git directory. A .git file may be a linked
        # worktree or a separate Git directory holding uncommitted work, so refuse and name
        # it; a harmless submodule checkout is removed by hand.
        for base in scratch:
            if not os.path.lexists(base):  # nothing there yet, so nothing to protect
                continue
            try:
                for current, directories, files in os.walk(base, onerror=walk_failure):
                    if ".git" in files:
                        raise WorkspaceError("A linked worktree is in disposable storage; move or remove it "
                                             f"first: {current}")
            except OSError as error:
                raise WorkspaceError(f"Could not check {base} for worktrees ({error}); "
                                     f"make it readable with: chmod -R u+rX {base}") from error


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


def reopen(args, root, task):
    if not marker("active", task):
        raise WorkspaceError(f"Task {args.task} is incomplete")
    require_idle(args.task)
    with directory("checkout", task):
        pass
    if marker("released", task):
        os.unlink("released", dir_fd=task)
    return 0


def task_names(root_fd):
    return sorted(name for name in os.listdir(root_fd) if TASK_ID.fullmatch(name))


def list_tasks(root, root_fd):
    # Entries that are not tasks are shown too, so nothing in the root uses space unseen.
    for name in sorted(set(os.listdir(root_fd)) - set(task_names(root_fd)) - {".repositories"}):
        print(name, "unmanaged", root / name, sep="\t")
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
    for name in task_names(root_fd):
        try:
            clean_task(name, root, root_fd, args.min_age_days * 86400)
        except TaskBusy:
            continue
        except (OSError, WorkspaceError) as error:
            print(f"workspace: {name}: {error}", file=sys.stderr)
            failed = True
    return int(failed)


def walk_failure(error):
    raise error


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
            raise WorkspaceError("The Git directory is stored elsewhere; copy it out of the guest by hand")
        require_no_scratch_worktree(root, args.task)
        for path in registered_worktrees(checkout):
            if not path.is_relative_to(base.resolve()):
                raise WorkspaceError(f"A linked worktree outside the task would be missed: {path}")
        found = subprocess.run(["git", "-C", str(checkout), "config", "--get", "core.worktree"],
                               capture_output=True).returncode
        if found == 0:
            raise WorkspaceError("core.worktree points the repository elsewhere; archive that tree first")
        if found != 1:  # 1 means unset; anything else means Git could not read the config
            raise WorkspaceError("Git could not read the repository configuration; copy it out of the guest by hand")
        try:
            borrowed = (checkout / ".git/objects/info/alternates").read_text(errors="surrogateescape")
        except FileNotFoundError:
            borrowed = ""
        for line in borrowed.splitlines():
            if line and not (checkout / ".git/objects" / line).resolve().is_relative_to(base.resolve()):
                raise WorkspaceError(f"Git objects are borrowed from outside the task: {line}")
    entries = sorted(set(os.listdir(task)) - {"cache", "lease"})
    return subprocess.run(["tar", "-C", str(base), "-czf", "-", "--", *entries]).returncode


def export_all(root, root_fd):
    """Export managed checkouts and shared Git metadata together, while leases are held."""
    if sys.stdout.isatty():
        raise WorkspaceError("Redirect the archive to a file")
    with ExitStack() as held:
        names = task_names(root_fd)
        if entry(".repositories", root_fd) is not None:
            held.enter_context(registry(root, root_fd))
        for name in names:
            task = held.enter_context(directory(name, root_fd))
            held.enter_context(lease(task, name))
            require_idle(name)
            if not marker("active", task):
                raise WorkspaceError(f"Incomplete task {name}; recover it separately")
            require_no_scratch_worktree(root, name, any_repository=True)
        # Refuse external registered worktrees or borrowed object stores.
        repositories = []
        if (root / ".repositories").exists():
            repositories.extend(p for p in (root / ".repositories").iterdir()
                                if TASK_ID.fullmatch(p.name))
        repositories.extend(root / name / "checkout" for name in names)
        for repo in repositories:
            common = (repo / git_checked(["-C", str(repo), "rev-parse", "--git-common-dir"],
                                         capture=True)).resolve()
            if not common.is_relative_to(root.resolve()):
                raise WorkspaceError(f"External Git directory: {common}")
            for path in registered_worktrees(repo):
                if not path.is_relative_to(root.resolve()):
                    raise WorkspaceError(f"External linked worktree: {path}")
                if not any(path.is_relative_to((root / name / "checkout").resolve()) for name in names):
                    raise WorkspaceError(f"Unmanaged linked worktree: {path}")
            if (common / "objects/info/alternates").exists():
                raise WorkspaceError(f"Borrowed Git objects in {common}; archive separately")
        entries = names + ([".repositories"] if (root / ".repositories").exists() else [])
        if not entries:
            raise WorkspaceError("No managed workspaces to export")
        excludes = ["--exclude=./" + name + "/cache" for name in names]
        excludes += ["--exclude=./" + name + "/lease" for name in names]
        return subprocess.run(["tar", "-C", str(root), *excludes, "-czf", "-", "--",
                               *("./" + name for name in entries)]).returncode


def repair_all(root, root_fd):
    """Repair Git's worktree links after restoring a trusted archive."""
    with ExitStack() as held:
        if entry(".repositories", root_fd) is not None:
            held.enter_context(registry(root, root_fd))
        names = task_names(root_fd)
        for name in names:
            task = held.enter_context(directory(name, root_fd))
            held.enter_context(lease(task, name))
            require_idle(name)
            if not marker("active", task):
                raise WorkspaceError(f"Incomplete task {name}")
        for name in names:
            checkout = root / name / "checkout"
            pointer = checkout / ".git"
            if pointer.is_symlink():
                raise WorkspaceError(f"Unsafe Git pointer: {pointer}")
            if pointer.is_file():
                raw = pointer.read_text().strip()
                if not raw.startswith("gitdir: "):
                    raise WorkspaceError(f"Invalid Git pointer: {pointer}")
                old = Path(raw[8:].strip())
                # Registered clones have exactly this metadata layout.
                parts = old.parts
                if len(parts) < 5 or parts[-5] != ".repositories" or parts[-3:-1] != (".git", "worktrees"):
                    raise WorkspaceError(f"Unsupported Git pointer: {pointer}")
                repo, record = parts[-4], parts[-1]
                if not TASK_ID.fullmatch(repo) or not TASK_ID.fullmatch(record):
                    raise WorkspaceError(f"Invalid worktree metadata: {pointer}")
                common = root / ".repositories" / repo
                target = common / ".git/worktrees" / record
                if not target.is_dir() or not target.resolve().is_relative_to(root.resolve()):
                    raise WorkspaceError(f"Missing worktree metadata: {target}")
                # Verify the record identifies the original task before rewriting.
                backlink = Path((target / "gitdir").read_text().strip())
                if backlink.parts[-3:] != (name, "checkout", ".git"):
                    raise WorkspaceError(f"Worktree record does not identify {name}")
                pointer.write_text("gitdir: " + str(target) + "\n")
                git_checked(["-C", str(common), "worktree", "repair", str(checkout)])
            git_checked(["-C", str(checkout), "fsck", "--full"])
            git_checked(["-C", str(checkout), "status", "--short"])
    return 0


def sessions(root, root_fd):
    print("WORKSPACES")
    list_tasks(root, root_fd)
    print("\nHERDR SESSIONS", flush=True)
    if shutil.which("herdr"):
        subprocess.run(["herdr", "session", "list"], check=False)
    else:
        print("Herdr unavailable")
    print("\nSAVED CONVERSATIONS")
    print("In the original checkout: claude --resume or codex resume")
    print("For a released task: ws reopen TASK before ws run TASK -- claude --resume")
    return 0


def monitor_module(name):
    here = Path(__file__).resolve()
    base = here.parent if here.suffix == ".py" else MONITOR_LIBRARY
    spec = importlib.util.spec_from_file_location(name, base / f"{name}.py")
    if spec is None or not (base / f"{name}.py").is_file():
        raise WorkspaceError(f"Monitor module {name} is missing from {base}; run devup on the Mac")
    module = importlib.util.module_from_spec(spec)
    previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def monitor(args, root):
    """Read-only commands: they create no directory and take no lease."""
    devmon = monitor_module("devmon")
    if args.action == "statusline":
        return devmon.statusline(args)
    top = monitor_module("devmon_top")
    return getattr(top, args.action)(sys.modules[__name__], devmon, args, root)


def refresh_interval(value):
    seconds = float(value)
    if not 1 <= seconds <= 3600:
        raise argparse.ArgumentTypeError("interval must be between 1 and 3600 seconds")
    return seconds


HELP = """
Registered repositories share Git objects through task worktrees; legacy URL/path tasks\nare independent clones. Each task has its own disposable cache. A run holds an exclusive
lease in its own systemd scope, limited to 75% of guest memory and 8192 processes, and
sends build and cache output to the task's cache. Containers and user services run outside
that scope. Nothing deletes a checkout. finish, clean and export refuse while a task is in
use; finish and clean also refuse while the cache holds a directory with a .git file.
Anything else listed in the data directory is shown as unmanaged: inspect it yourself.
"""


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, epilog=HELP,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    commands = parser.add_subparsers(dest="action", required=True)
    register_parser = commands.add_parser("register", help="register a repository once")
    register_parser.add_argument("name", type=task_id)
    register_parser.add_argument("url")
    commands.add_parser("repos", help="list registered repositories")
    start_parser = commands.add_parser("start", help="create a task from a registered repository or legacy clone URL")
    start_parser.add_argument("repo")
    start_parser.add_argument("task", type=task_id)
    start_parser.add_argument("--ref", help="starting branch or tag (commit also supported for worktrees)")
    start_parser.add_argument("--clone", action="store_true", help="use an independent clone instead of a worktree")
    run_parser = commands.add_parser("run", help="run one foreground command in the task: run TASK -- COMMAND")
    run_parser.add_argument("task", type=task_id)
    run_parser.add_argument("command", nargs=argparse.REMAINDER)
    finish_parser = commands.add_parser("finish", help="release a task and declare its cache disposable")
    finish_parser.add_argument("task", type=task_id)
    commands.add_parser("reopen", help="reactivate a released task without changing source").add_argument("task", type=task_id)
    clean_parser = commands.add_parser("clean", help="remove caches of released tasks; checkouts stay")
    clean_parser.add_argument("--min-age-days", type=retention_days, default=7)
    commands.add_parser("list", help="show tasks, their state and checkout paths")
    commands.add_parser("export-all", help="export all managed tasks and shared Git objects together")
    commands.add_parser("repair-all", help="repair and validate restored managed Git worktrees")
    commands.add_parser("sessions", help="show workspace and Herdr session inventories")
    top_parser = commands.add_parser("top", help="live read-only dashboard of workspaces, VM and provider usage")
    top_parser.add_argument("--interval", type=refresh_interval, default=2.0, help="refresh seconds (default 2)")
    top_parser.add_argument("--once", action="store_true", help="print one report and exit")
    top_parser.add_argument("--no-storage", action="store_true", help="do not measure checkout and cache sizes")
    metrics_parser = commands.add_parser("metrics", help="print aggregate guest metrics as JSON, without names")
    metrics_parser.add_argument("--since", type=int, help="count today's tokens from this Unix time")
    line_parser = commands.add_parser("statusline", help="Claude Code status line: record subscription limits")
    line_parser.add_argument("--quiet", action="store_true", help="record only; print nothing")
    for action, text in (("stop", "stop every process in the task's scopes"),
                         ("export", "write a gzip tar of the checkout to standard output")):
        commands.add_parser(action, help=text).add_argument("task", type=task_id)
    return parser.parse_args()


def main():
    args = parse_args()
    root = args.root.expanduser().absolute()
    root = root.parent.resolve() / root.name
    try:
        if args.action in {"top", "metrics", "statusline"}:
            return monitor(args, root)
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with directory(root) as root_fd:
            if args.action == "register":
                return register(args, root, root_fd)
            if args.action == "repos":
                return repositories(root, root_fd)
            if args.action == "start":
                return start(args, root, root_fd)
            if args.action == "list":
                return list_tasks(root, root_fd)
            if args.action == "export-all":
                return export_all(root, root_fd)
            if args.action == "repair-all":
                return repair_all(root, root_fd)
            if args.action == "sessions":
                return sessions(root, root_fd)
            if args.action == "clean":
                return clean(args, root, root_fd)
            if args.action == "stop":
                with directory(args.task, root_fd):
                    return stop(args)
            with directory(args.task, root_fd) as task, lease(task, args.task) as lock:
                if args.action == "run":
                    return run(args, root, task, lock)
                if args.action == "export":
                    return export(args, root, task)
                if args.action == "reopen":
                    return reopen(args, root, task)
                return finish(args, root, task)
    except (OSError, WorkspaceError) as error:
        print(f"workspace: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
