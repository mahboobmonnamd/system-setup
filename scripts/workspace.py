#!/usr/bin/env python3
"""Manage registered Git repositories, task worktrees and disposable caches."""

import argparse
import hmac
import json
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
import tarfile
import tempfile
import time
import unicodedata
import uuid


LOCAL_ROOT = Path.home() / ".local/share/agent-workspace"
SHARED_ROOT = Path("/mnt/devbox-shared/.devbox-workspaces")
SHARED_CACHE = Path.home() / ".local/share/agent-workspace-cache"
SHARED_LOCKS = Path.home() / ".local/share/agent-workspace-locks"
MODE_FILE = Path("/var/lib/devbox/workspace-mode")
DEFAULT_ROOT = SHARED_ROOT if MODE_FILE.is_file() else LOCAL_ROOT


def cache_path(root, name):
    return SHARED_CACHE / name if root == SHARED_ROOT else root / name / "cache"


def check_shared_root(root):
    if root != SHARED_ROOT:
        if root.parent == SHARED_ROOT.parent and root.name.casefold() == SHARED_ROOT.name.casefold():
            raise WorkspaceError(f"Use the exact shared workspace directory {SHARED_ROOT}.")
        return
    tag_path = Path("/var/lib/devbox/shared-mount-tag")
    try:
        info = tag_path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022):
            raise WorkspaceError("Invalid shared mount identity")
        tag = tag_path.read_text(encoding="ascii").strip()
        observed = subprocess.check_output(
            ["/usr/bin/findmnt", "-rn", "-M", "/mnt/devbox-shared", "-o", "SOURCE,FSTYPE,OPTIONS"],
            text=True, timeout=5, stderr=subprocess.DEVNULL,
        ).split()
        if (not re.fullmatch(r"lima-[0-9a-f]{16}", tag) or len(observed) != 3
                or observed[:2] != [tag, "virtiofs"] or "rw" not in observed[2].split(",")
                or root.is_symlink() or not root.is_dir()):
            raise WorkspaceError("Invalid shared mount identity or checkout root")
    except (OSError, ValueError, subprocess.SubprocessError, WorkspaceError) as error:
        raise WorkspaceError("Shared workspace mount missing or unsafe; refusing local fallback") from error
# Provisioning installs the monitor modules here; a repository checkout has them alongside.
MONITOR_LIBRARY = Path("/usr/local/lib/devbox")
TASK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
HERDR_SESSION = re.compile(r"[A-Za-z0-9_.-]{1,64}")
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


def shared_lock_key(fd):
    # Use guest-local locks even when source and task markers reside on VirtioFS.
    # The host can edit shared files but cannot delete or replace live lease inodes.
    if DEFAULT_ROOT != SHARED_ROOT:
        return None
    path = Path(os.readlink(f"/proc/self/fd/{fd}"))
    if path == SHARED_ROOT:
        return "root-gate"
    if path.parent == SHARED_ROOT and (TASK_ID.fullmatch(path.name) or path.name == ".repositories"):
        return "lease-" + path.name
    return None


def open_local_lock(key, flags):
    if flags & os.O_CREAT:
        SHARED_LOCKS.mkdir(mode=0o700, parents=True, exist_ok=True)
    with directory(SHARED_LOCKS) as parent:
        return os.open(key, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=parent)


def open_lease(task, *, create):
    flags = os.O_RDWR | os.O_CREAT if create else os.O_RDONLY
    key = shared_lock_key(task)
    if key:
        return open_local_lock(key, flags)
    return os.open("lease", flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=task)


def lease_stat(task):
    try:
        fd = open_lease(task, create=False)
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise WorkspaceError("Invalid lease file")
        return info
    finally:
        os.close(fd)


@contextmanager
def lease(task, name, *, wait=False):
    lock = open_lease(task, create=True)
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


@contextmanager
def gate(fd, *, exclusive):
    key = shared_lock_key(fd)
    if key == "root-gate":
        local = open_local_lock(key, os.O_RDWR | os.O_CREAT)
        try:
            if not stat.S_ISREG(os.fstat(local).st_mode):
                raise WorkspaceError("Invalid root gate")
            with gate(local, exclusive=exclusive):
                yield
        finally:
            os.close(local)
        return
    try:
        fcntl.flock(fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
    except BlockingIOError as error:
        raise TaskBusy("Workspace maintenance or a managed writer is active") from error
    try:
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextmanager
def guest_admission():
    # Installed workspace commands participate in root-owned guest maintenance.
    if Path(__file__).resolve() != Path("/usr/local/bin/guest-workspace"):
        yield
        return
    with directory("/var/lib/devbox") as fd, gate(fd, exclusive=False):
        if not Path("/var/lib/devbox/ready").is_file():
            raise WorkspaceError("Guest provisioning is incomplete")
        yield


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
    if root == SHARED_ROOT:
        args.clone = True  # portable, self-contained Git metadata on both operating systems
    if TASK_ID.fullmatch(args.repo) and not args.clone:
        return linked_start(args, root, root_fd)
    if args.clone and TASK_ID.fullmatch(args.repo):
        with registry(root, root_fd) as repos:
            repo = repos / args.repo
            if not repo.is_dir() or repo.is_symlink():
                raise WorkspaceError(f"Unknown repository {args.repo}")
            args.repo = git_checked(["-C", str(repo), "remote", "get-url", "origin"], capture=True)
    return clone_start(args, root, root_fd)


def require_portable_tree(checkout, commit):
    """Reject paths that would alias on ordinary case-insensitive APFS before checkout."""
    result = subprocess.run(
        ["git", "-C", str(checkout), "ls-tree", "-r", "-z", "--name-only", commit],
        env=git_env(), capture_output=True, check=True,
    )
    seen = {}
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        parts = os.fsdecode(raw).split("/")
        for length in range(1, len(parts) + 1):
            original = "/".join(parts[:length])
            key = unicodedata.normalize("NFD", original).casefold()
            other = seen.setdefault(key, original)
            if other != original:
                raise WorkspaceError(f"Shared checkout has case/Unicode-colliding paths: {other!r}, {original!r}. Use isolated mode.")


def clone_start(args, root, root_fd):
    checkout = root / args.task / "checkout"
    os.mkdir(args.task, 0o700, dir_fd=root_fd)
    with directory(args.task, root_fd) as task, lease(task, args.task, wait=True) as lock:
        git = ["git", "clone", "--no-local"]
        if root == SHARED_ROOT:
            git += ["--no-checkout"]
        elif args.ref:
            git += ["--branch", args.ref]
        git += ["--", args.repo, str(checkout)]
        env = os.environ.copy()
        for name in GIT_LOCATION_VARIABLES:
            env.pop(name, None)
        result = subprocess.run(git, stdout=sys.stderr, env=env, pass_fds=(lock,))
        if result.returncode:
            raise WorkspaceError(f"Clone failed for {args.task}, which remains reserved as incomplete")
        if root == SHARED_ROOT:
            ref = args.ref or "refs/remotes/origin/HEAD"
            if args.ref and not args.ref.startswith("refs/"):
                remote_ref = f"refs/remotes/origin/{ref}"
                candidate = subprocess.run(["git", "-C", str(checkout), "rev-parse", "--verify",
                                            "--quiet", "--end-of-options", remote_ref + "^{commit}"],
                                           env=git_env(), capture_output=True)
                if candidate.returncode == 0:
                    ref = remote_ref
            commit = git_checked(["-C", str(checkout), "rev-parse", "--verify",
                                  "--end-of-options", ref + "^{commit}"], capture=True)
            require_portable_tree(checkout, commit)
            git_checked(["-C", str(checkout), "switch", "-c", f"workspace/{args.task}", commit])
        mark("active", task)
    print(checkout)
    return 0


def registered_worktrees(checkout, *, include_missing=False):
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
    return [path for path in paths if (include_missing or path.exists()) and path != checkout.resolve()]


def require_no_scratch_worktree(root, name, *, any_repository=False):
    scratch = (cache_path(root, name).resolve(), short_temporary(root, name).resolve())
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
    cache = cache_path(root, args.task)
    require_idle(args.task)
    scoped = user_manager()  # sets XDG_RUNTIME_DIR before the environment is copied
    env = os.environ.copy()
    with directory("checkout", task) as checkout_fd:
        # Enter the validated checkout before setting up the command or its scope.
        os.fchdir(checkout_fd)
        env["PWD"] = os.getcwd()
        cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        with directory(cache) as cache_fd:
            for variable, child in CACHE_DIRS.items():
                mkdir(child, cache_fd)
                with directory(child, cache_fd):
                    env[variable] = str(cache / child)
            env["TMPDIR"] = str(temporary_directory(root, args.task, cache))
            if root == SHARED_ROOT:
                # uv supports an external project environment; plain venv and npm need project configuration.
                env["UV_PROJECT_ENVIRONMENT"] = str(cache / "venv")
                env["PYTHONPYCACHEPREFIX"] = str(cache / "pycache")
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
                result = subprocess.run(command, env=env, pass_fds=(lock,))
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
                has_lease = False
                if lease_stat(task):
                    fd = open_lease(task, create=False)
                    try:
                        with gate(fd, exclusive=False):
                            pass
                    except TaskBusy:
                        has_lease = True
                    finally:
                        os.close(fd)
            if has_lease or scopes(name):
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
        cache = cache_path(root, name)
        if not cache.is_dir() or cache.is_symlink():
            return
        if time.time() - released.st_mtime >= retention:
            require_no_scratch_worktree(root, name, any_repository=True)
            with directory(cache.parent) as cache_parent:
                try:
                    shutil.rmtree(cache.name, dir_fd=cache_parent)
                except PermissionError:
                    make_cache_writable(cache.name, cache_parent)
                    shutil.rmtree(cache.name, dir_fd=cache_parent)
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
        except (OSError, EOFError, WorkspaceError, tarfile.TarError) as error:
            print(f"workspace: {name}: {error}", file=sys.stderr)
            failed = True
    return int(failed)


def walk_failure(error):
    raise error


def require_no_nested_git(checkout):
    for root, dirs, files in os.walk(checkout, onerror=walk_failure):
        if Path(root) == checkout:
            if ".git" in dirs:
                dirs.remove(".git")
        elif ".git" in dirs or ".git" in files:
            raise WorkspaceError(f"Nested Git checkout must be backed up separately: {root}")


def require_no_auxiliary_git(base):
    for sibling in base.iterdir():
        if sibling.name in {"checkout", "cache", "lease"} or sibling.is_symlink() or not sibling.is_dir():
            continue
        if os.path.lexists(sibling / ".git"):
            raise WorkspaceError(f"Nested Git checkout must be backed up separately: {sibling}")
        require_no_nested_git(sibling)


def write_archive(root, entries, *, excludes=()):
    # Prevent macOS tar from adding AppleDouble entries the restorer would see as files.
    env = {**os.environ, "COPYFILE_DISABLE": "1"}
    return subprocess.run(["tar", "-C", str(root), *excludes, "-czf", "-", "--", *entries],
                          env=env).returncode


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
        require_no_nested_git(checkout)
        require_no_auxiliary_git(base)
        if registered_worktrees(checkout, include_missing=True):
            raise WorkspaceError("This clone has a linked worktree; back up the repository and all links together")
        gitdir = checkout / ".git"
        require_self_contained_git(checkout, gitdir)
    entries = sorted(set(os.listdir(task)) - {"cache", "lease"})
    check_archive_tree(base, entries, set(), gitdirs={gitdir})
    return write_archive(base, entries)


def require_self_contained_git(checkout, gitdir):
    result = subprocess.run(
        ["git", "-C", str(checkout), "config", "--get-regexp",
         r"^(core\.worktree|extensions\.partialclone|remote\..*\.promisor)$"],
        env=git_env(), capture_output=True,
    )
    if result.returncode != 1:
        raise WorkspaceError("Explicit core.worktree, promisor objects or unreadable Git configuration")
    if any(os.path.lexists(gitdir / "objects/info" / name) for name in ("alternates", "http-alternates")):
        raise WorkspaceError("Git objects are borrowed from outside the task's archived object store")
    if os.path.lexists(gitdir / "modules"):
        raise WorkspaceError("Git submodule metadata must be backed up separately")


def check_archive_tree(root, entries, excluded, gitdirs):
    """Reject entries the separate-destination restorer cannot safely reproduce."""
    pending = [root / name for name in entries]
    while pending:
        path = pending.pop()
        if path in excluded:
            continue
        mode = path.lstat().st_mode
        if stat.S_ISDIR(mode):
            pending.extend(path.iterdir())
        elif stat.S_ISLNK(mode):
            if any(path.is_relative_to(gitdir) for gitdir in gitdirs):
                raise WorkspaceError(f"Symlink in Git metadata is not supported: {path}")
            target = Path(os.readlink(path))
            try:
                resolved = (path.parent / target).resolve()
                if (target.is_absolute()
                        or not any(resolved.is_relative_to(root / name) for name in entries)
                        or any(resolved.is_relative_to(skip) for skip in excluded)):
                    raise WorkspaceError(f"Archive would include a symlink to excluded or external data: {path}")
            except RuntimeError as exc:
                raise WorkspaceError(f"Archive would include a symlink cycle: {path}") from exc
        elif not stat.S_ISREG(mode):
            raise WorkspaceError(f"Archive would include an unsupported file: {path}")


def export_all(root, root_fd):
    """Export managed checkouts and shared Git metadata together, while leases are held."""
    if sys.stdout.isatty():
        raise WorkspaceError("Redirect the archive to a file")
    with ExitStack() as held:
        held.enter_context(gate(root_fd, exclusive=True))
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
            require_no_auxiliary_git(root / name)
        # Refuse external registered worktrees or borrowed object stores.
        repositories = []
        if (root / ".repositories").exists():
            repositories.extend(p for p in (root / ".repositories").iterdir()
                                if TASK_ID.fullmatch(p.name) and p.name != "lease")
        repositories.extend(root / name / "checkout" for name in names)
        gitdirs = set()
        for repo in repositories:
            if not repo.is_dir() or repo.is_symlink():
                raise WorkspaceError("Invalid repository entry in managed root")
            require_no_nested_git(repo)
            common = (repo / git_checked(["-C", str(repo), "rev-parse", "--git-common-dir"],
                                         capture=True)).resolve()
            allowed = {(root / ".repositories" / repo.name / ".git")} if repo.parent == root / ".repositories" else (
                {repo / ".git"} | {p / ".git" for p in repositories if p.parent == root / ".repositories"})
            if common not in allowed or common.is_symlink() or not common.is_dir():
                raise WorkspaceError(f"Unsupported or external Git directory: {common}")
            gitdir = Path(git_checked(["-C", str(repo), "rev-parse", "--absolute-git-dir"], capture=True))
            if gitdir != common and (gitdir.parent != common / "worktrees" or
                                    common.parent.parent != root / ".repositories" or
                                    not TASK_ID.fullmatch(gitdir.name)
                                    or (repo / ".git").read_text().strip() != "gitdir: " + str(gitdir)):
                raise WorkspaceError(f"Unsupported worktree Git directory: {gitdir}")
            require_self_contained_git(repo, common)
            gitdirs.add(common)
            for path in registered_worktrees(repo, include_missing=True):
                if not path.is_relative_to(root.resolve()):
                    raise WorkspaceError(f"External linked worktree: {path}")
                if path not in {root / name / "checkout" for name in names}:
                    raise WorkspaceError(f"Unmanaged linked worktree: {path}")
        entries = names + ([".repositories"] if (root / ".repositories").exists() else [])
        if not entries:
            raise WorkspaceError("No managed workspaces to export")
        excluded = {root / name / leaf for name in names for leaf in ("cache", "lease")}
        excluded.add(root / ".repositories" / "lease")
        check_archive_tree(root, entries, excluded, gitdirs)
        excludes = ["--exclude=./" + str(path.relative_to(root)) for path in sorted(excluded)]
        return write_archive(root, ("./" + name for name in entries), excludes=excludes)


def restore(args, root):
    """Verify and extract to a new directory; Git repair is a separate trusted step."""
    if not re.fullmatch(r"[0-9a-fA-F]{64}", args.sha256):
        raise WorkspaceError("Expected the trusted SHA-256 printed by devctl archive")
    if not hasattr(tarfile, "data_filter"):
        raise WorkspaceError("Restore requires Python with tarfile.data_filter (use 3.12+)")
    with args.archive.open("rb") as stream:
        # Read the same opened file for verification and extraction. A backup must be
        # kept in a private directory, not modified concurrently.
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if not hmac.compare_digest(actual, args.sha256.lower()):
            raise WorkspaceError("Archive SHA-256 does not match")
        stream.seek(0)
        root.mkdir(mode=0o700)  # Never populate an existing directory.
        try:
            seen = {}
            with tarfile.open(fileobj=stream, mode="r:gz") as archive:
                for item in archive:
                    name = item.name.removeprefix("./")
                    parts = name.split("/")
                    if any(part in {"", ".", ".."} for part in parts):
                        raise WorkspaceError("Archive contains an unsafe path")
                    if name in seen or any(
                        seen.get("/".join(parts[:i]), "dir") != "dir"
                        for i in range(1, len(parts))
                    ):
                        raise WorkspaceError("Archive contains duplicate paths or traverses a link")
                    if item.islnk():
                        target = item.linkname.removeprefix("./")
                        if seen.get(target) != "file":
                            raise WorkspaceError("Archive hard link must target an earlier regular file")
                    if not (item.isdir() or item.isreg() or item.issym() or item.islnk()):
                        raise WorkspaceError("Archive contains an unsupported file type")
                    archive.extract(item, root, filter="data")
                    seen[name] = "dir" if item.isdir() else "file" if item.isreg() else "link"
            if not seen:
                raise WorkspaceError("Archive is empty")
            # Resolve again after all targets exist. An earlier link can point
            # through a later one, changing the effective meaning of '..'.
            for name, kind in seen.items():
                if kind == "link":
                    try:
                        if not (root / name).resolve().is_relative_to(root):
                            raise WorkspaceError("Archive link escapes the restore directory")
                    except RuntimeError as exc:
                        raise WorkspaceError("Archive contains a link cycle") from exc
        except BaseException:
            shutil.rmtree(root)
            raise
    print(f"Verified archive extracted to {root}")
    return 0


def replace_pointer(path, contents):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, prefix=".git-link-",
                                     delete=False) as stream:
        partial = Path(stream.name)
        try:
            stream.write(contents + "\n")
            stream.close()
            os.replace(partial, path)
        finally:
            partial.unlink(missing_ok=True)


def repair_all(root, root_fd):
    """Relocate trusted worktree metadata without touching the original repos."""
    if root in {DEFAULT_ROOT, LOCAL_ROOT, SHARED_ROOT}:
        raise WorkspaceError("Repair requires --root pointing to a separate restored directory")
    with ExitStack() as held:
        held.enter_context(gate(root_fd, exclusive=True))
        if entry(".repositories", root_fd) is not None:
            held.enter_context(registry(root, root_fd))
        checkouts = []
        repairs = []
        gitdirs = set()
        for name in task_names(root_fd):
            task = held.enter_context(directory(name, root_fd))
            held.enter_context(lease(task, name))
            if not marker("active", task):
                raise WorkspaceError(f"Incomplete task {name}")
            checkout = root / name / "checkout"
            held.enter_context(directory("checkout", task))
            checkouts.append(checkout)
            pointer = checkout / ".git"
            if pointer.is_symlink():
                raise WorkspaceError(f"Unsafe Git pointer: {pointer}")
            if pointer.is_dir():
                gitdirs.add(pointer)
                continue
            raw = pointer.read_text().strip()
            old = Path(raw.removeprefix("gitdir: "))
            parts = old.parts
            if (not raw.startswith("gitdir: ") or not old.is_absolute() or len(parts) < 6
                    or parts[-5] != ".repositories" or parts[-3:-1] != (".git", "worktrees")):
                raise WorkspaceError(f"Unsupported Git pointer: {pointer}")
            repo, record = parts[-4], parts[-1]
            if not TASK_ID.fullmatch(repo) or not TASK_ID.fullmatch(record):
                raise WorkspaceError(f"Invalid worktree metadata: {pointer}")
            common = root / ".repositories" / repo / ".git"
            target = common / "worktrees" / record
            if not target.is_dir() or target.resolve() != target:
                raise WorkspaceError(f"Missing or unsafe worktree metadata: {target}")
            backfile = target / "gitdir"
            commonfile = target / "commondir"
            if any(file.is_symlink() or not file.is_file() for file in (backfile, commonfile)):
                raise WorkspaceError(f"Missing or unsafe worktree metadata for {name}")
            backlink = Path(backfile.read_text().strip())
            if (not backlink.is_absolute() or backlink.parts[-3:] != (name, "checkout", ".git")
                    or commonfile.read_text().strip() != "../.."
                    or (backlink != pointer and old != target
                        and backlink != old.parents[4] / name / "checkout" / ".git")):
                raise WorkspaceError(f"Worktree record does not identify {name}")
            repairs.append((pointer, target, backfile))
            gitdirs.add(common)

        repos = root / ".repositories"
        if repos.is_dir():
            for path in repos.iterdir():
                if path.name != "lease":
                    gitdirs.add(path / ".git")
        targets = {target for _, target, _ in repairs}
        if len(targets) != len(repairs):
            raise WorkspaceError("Multiple checkouts claim the same worktree record")
        for gitdir in gitdirs:
            if not gitdir.is_dir() or gitdir.resolve() != gitdir:
                raise WorkspaceError(f"Unsafe Git directory: {gitdir}")
            records = gitdir / "worktrees"
            if records.is_symlink() or (records.exists() and set(records.iterdir()) - targets):
                raise WorkspaceError(f"Unmatched worktree record in {gitdir}")
            if any(os.path.lexists(gitdir / "objects/info" / name)
                   for name in ("alternates", "http-alternates")):
                raise WorkspaceError(f"External object store in {gitdir}")

        # Git's repair can follow otherwise-valid old absolute paths and update
        # the originals. Rewrite *only* the validated pointers in this copy.
        for pointer, target, backfile in repairs:
            replace_pointer(pointer, "gitdir: " + str(target))
            replace_pointer(backfile, str(pointer))
        for checkout in [*checkouts, *(repo.parent for repo in gitdirs if repo.parent.parent == repos)]:
            git_checked(["-C", str(checkout), "fsck", "--full"])
        for checkout in checkouts:
            print(f"Restored {checkout.parent.name}:", file=sys.stderr)
            git_checked(["-c", "core.fsmonitor=false", "-C", str(checkout), "status",
                         "--short", "--ignored", "--untracked-files=all"])
    return 0


def native_id(value):
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError, TypeError):
        return None


def workspace_for(cwd, checkouts):
    if not isinstance(cwd, str) or not Path(cwd).is_absolute():
        return None
    try:
        path = Path(cwd).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    return next((name for name, checkout in checkouts.items() if path.is_relative_to(checkout)), None)


def saved_sessions(checkouts):
    """Read bounded local provider metadata; never print JSONL records or paths."""
    locations = monitor_module("devmon").locations()
    for provider, folder, pattern in (("claude", "projects", "*.jsonl"),
                                      ("codex", "sessions", "rollout-*.jsonl"),
                                      ("codex", "archived_sessions", "rollout-*.jsonl")):
        for path in (locations[provider] / folder).rglob(pattern):
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                with os.fdopen(fd, "rb") as stream:
                    if not stat.S_ISREG(os.fstat(fd).st_mode):
                        continue
                    for _ in range(24):
                        line = stream.readline(256 * 1024)
                        if not line or not line.endswith(b"\n"):
                            break
                        try:
                            event = json.loads(line)
                        except (ValueError, RecursionError):
                            continue
                        if not isinstance(event, dict):
                            continue
                        if provider == "codex":
                            if event.get("type") != "session_meta" or not isinstance(event.get("payload"), dict):
                                continue
                            event = event["payload"]
                        identifier = native_id(event.get("sessionId" if provider == "claude" else "id"))
                        if identifier and isinstance(event.get("cwd"), str):
                            task = workspace_for(event["cwd"], checkouts)
                            if task:
                                yield task, provider, identifier
                            break
            except OSError:
                continue


def herdr_query(*args):
    result = subprocess.run(["herdr", *args], capture_output=True, timeout=3, check=True)
    parsed = json.loads(result.stdout)
    if not isinstance(parsed, dict):
        raise ValueError("Invalid Herdr API response")
    return parsed


def sessions(root, root_fd):
    print("REGISTERED REPOSITORIES", flush=True)
    repos = root / ".repositories"
    if not repos.is_symlink() and repos.is_dir():
        for repo in sorted(repos.iterdir()):
            if TASK_ID.fullmatch(repo.name) and not repo.is_symlink() and repo.is_dir():
                print(repo.name)
    print("\nWORKSPACES")
    list_tasks(root, root_fd)
    checkouts = {name: root / name / "checkout" for name in task_names(root_fd)
                 if not (root / name).is_symlink() and not (root / name / "checkout").is_symlink()
                 and (root / name / "checkout").is_dir()}

    print("\nHERDR SESSIONS (server state; attachment not reported)", flush=True)
    live = set()
    try:
        inventory = herdr_query("session", "list", "--json")["sessions"]
        if not isinstance(inventory, list):
            raise ValueError("Invalid Herdr session list")
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        print("Herdr inventory unavailable; try hl in the guest.")
    else:
        for session in inventory:
            if not isinstance(session, dict):
                continue
            name = session.get("name")
            if not isinstance(name, str) or name in (".", "..") or not HERDR_SESSION.fullmatch(name):
                continue
            if session.get("running") is not True:
                state = "unreachable" if session.get("connection_error") else "stopped"
                print(name, state, sep="\t")
                continue
            print(name, "running — attach with hr", sep="\t")
            try:
                agents = herdr_query("--session=" + name, "agent", "list")["result"]["agents"]
                if not isinstance(agents, list):
                    raise ValueError("Invalid Herdr agent list")
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
                print("  Agent metadata unavailable")
                continue
            for agent in agents:
                if not isinstance(agent, dict):
                    continue
                metadata = agent.get("agent_session")
                pane = agent.get("pane_id")
                if not isinstance(pane, str) or not re.fullmatch(r"w[0-9]+:p[0-9]+", pane):
                    continue
                terminal = agent.get("terminal_id")
                terminal_text = f" · terminal {terminal}" if isinstance(terminal, str) and re.fullmatch(r"term_[0-9a-f]{2,48}", terminal) else ""
                if not isinstance(metadata, dict):
                    provider = agent.get("agent")
                    label = provider if provider in ("claude", "codex") else "agent reported"
                    print(f"  {pane} — {label}; no native conversation ID{terminal_text}")
                    continue
                provider = metadata.get("agent")
                if provider not in ("claude", "codex"):
                    continue
                identifier = native_id(metadata.get("value")) if metadata.get("kind") == "id" else None
                task = workspace_for(agent.get("foreground_cwd"), checkouts)
                if identifier:
                    live.add((provider, identifier))
                print(f"  {pane} — {provider} · {task or 'workspace unknown'} · {identifier or 'ID unavailable'}{terminal_text}")
    print("\nSAVED CONVERSATIONS (matches by recorded checkout path)")
    for task, provider, identifier in sorted(set(saved_sessions(checkouts))):
        state = "reported by Herdr" if (provider, identifier) in live else "saved; live state unknown"
        print(task, provider, identifier, state, sep="\t")
    print("Use ha NAME for a live terminal. For saved work: ws reopen TASK if released, then")
    print("  ws run TASK -- claude --resume [ID]  or  ws run TASK -- codex resume [ID]")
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
Typical workflow:
  ws register project URL          Register a shared repository once
  ws start project feature         Create a worktree (shared mode: independent clone)
  ws run feature -- claude         Start an agent under the checkout's lease
  ws sessions                      Find workspaces and Herdr sessions
  ws finish feature                Release an idle task; keep all source
  ws reopen feature                Make it runnable again without starting an agent
  ws run feature -- claude --resume
                                   Resume intentionally from the same checkout

Use ws COMMAND --help for details. A URL/path passed to ws start still creates
an independent clone. Detach Herdr to leave processes running; exit the agent and
use its native resume command to recover a saved conversation. Clean only removes
released caches. Never launch a second writer by bypassing ws run.
"""


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, epilog=HELP,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, metavar="DIRECTORY",
                        help="workspace data root; specify a fresh directory for restore")
    commands = parser.add_subparsers(title="Commands", dest="action", metavar="COMMAND", required=True)
    def command_parser(name, *, help, **options):
        return commands.add_parser(name, help=help, description=help.capitalize() + ".", **options)

    register_parser = command_parser("register", help="register a repository once")
    register_parser.add_argument("name", type=task_id)
    register_parser.add_argument("url")
    command_parser("repos", help="list registered repositories")
    start_parser = command_parser("start", help="create a task from a registered repository or legacy clone URL")
    start_parser.add_argument("repo")
    start_parser.add_argument("task", type=task_id)
    start_parser.add_argument("--ref", help="starting branch or tag (commit also supported for worktrees)")
    start_parser.add_argument("--clone", action="store_true", help="use an independent clone instead of a worktree")
    run_parser = command_parser("run", help="run one foreground command in the task: run TASK -- COMMAND")
    run_parser.add_argument("task", type=task_id)
    run_parser.add_argument("command", nargs=argparse.REMAINDER)
    finish_parser = command_parser("finish", help="release a task and declare its cache disposable")
    finish_parser.add_argument("task", type=task_id)
    command_parser("reopen", help="reactivate a released task without changing source").add_argument("task", type=task_id)
    clean_parser = command_parser("clean", help="remove caches of released tasks; checkouts stay")
    clean_parser.add_argument("--min-age-days", type=retention_days, default=7)
    command_parser("list", help="show tasks, their state and checkout paths")
    command_parser("path", help="print a managed task checkout path").add_argument("task", type=task_id)
    command_parser("export-all", help="export all managed tasks and shared Git objects together")
    restore_parser = command_parser("restore", help="verify and extract into a new --root directory")
    restore_parser.add_argument("archive", type=Path)
    restore_parser.add_argument("--sha256", required=True, help="trusted SHA-256 from backup creation")
    command_parser("repair-all", help="repair and validate restored managed Git worktrees")
    command_parser("sessions", help="show workspace and Herdr session inventories")
    top_parser = command_parser("top", help="live read-only dashboard of workspaces, VM and provider usage")
    top_parser.add_argument("--interval", type=refresh_interval, default=2.0, help="refresh seconds (default 2)")
    top_parser.add_argument("--once", action="store_true", help="print one report and exit")
    top_parser.add_argument("--no-storage", action="store_true", help="do not measure checkout and cache sizes")
    metrics_parser = command_parser("metrics", help="print aggregate guest metrics as JSON; no names unless asked")
    metrics_parser.add_argument("--since", type=int, help="count today's tokens from this Unix time")
    metrics_parser.add_argument("--task-names", action="store_true", help="also list active tasks by name")
    line_parser = command_parser("statusline", help="Claude Code status line: record subscription limits")
    line_parser.add_argument("--quiet", action="store_true", help="record only; print nothing")
    for action, text in (("stop", "stop every process in the task's scopes"),
                         ("export", "write a gzip tar of the checkout to standard output")):
        command_parser(action, help=text).add_argument("task", type=task_id)
    argv = sys.argv[1:]
    if argv == ["help"]:
        argv = ["--help"]
    elif len(argv) == 2 and argv[0] == "help":
        argv = [argv[1], "--help"]
    return parser.parse_args(argv)


def main():
    args = parse_args()
    root = args.root.expanduser().absolute()
    root = root.parent.resolve() / root.name
    try:
        check_shared_root(root)
        if args.action in {"top", "metrics", "statusline"}:
            return monitor(args, root)
        if args.action == "restore":
            if root in {DEFAULT_ROOT, LOCAL_ROOT, SHARED_ROOT}:
                raise WorkspaceError("Restore requires an explicit, nonexistent --root directory")
            return restore(args, root)
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with ExitStack() as held:
            root_fd = held.enter_context(directory(root))
            if args.action in {"register", "start", "run", "reopen", "finish", "clean"}:
                held.enter_context(guest_admission())
                held.enter_context(gate(root_fd, exclusive=False))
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
            # A case-insensitive filesystem can open a different spelling of the same task.
            # Use the stored spelling so the checkout, scope and cache share one ID.
            if args.task not in os.listdir(root_fd):
                raise WorkspaceError(f"Unknown task {args.task}. Use the exact ID shown by ws list.")
            with directory(args.task, root_fd) as task:
                if args.action == "path":
                    with directory("checkout", task):
                        print(root / args.task / "checkout")
                    return 0
                if args.action == "stop":
                    return stop(args)
                with lease(task, args.task) as lock:
                    if args.action == "run":
                        return run(args, root, task, lock)
                    if args.action == "export":
                        return export(args, root, task)
                    if args.action == "reopen":
                        return reopen(args, root, task)
                    return finish(args, root, task)
    except (OSError, EOFError, WorkspaceError, tarfile.TarError, subprocess.SubprocessError) as error:
        print(f"workspace: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
