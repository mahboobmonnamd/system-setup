#!/usr/bin/env python3
"""Manage independent guest task checkouts and disposable caches."""

import argparse
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time


DEFAULT_ROOT = Path.home() / ".local/share/agent-workspace"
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


def mkdir(name, parent):
    try:
        os.mkdir(name, 0o700, dir_fd=parent)
    except FileExistsError:
        pass


def start(args, root, root_fd):
    checkout = root / args.task / "checkout"
    os.mkdir(args.task, 0o700, dir_fd=root_fd)
    with directory(args.task, root_fd) as task, lease(task, args.task, wait=True) as lock:
        git = ["git", "clone", "--no-local"]
        if args.ref:
            git += ["--branch", args.ref]
        git += ["--", args.repo, str(checkout)]
        env = os.environ.copy()
        for name in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_OBJECT_DIRECTORY",
                     "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_INDEX_FILE", "GIT_NAMESPACE"):
            env.pop(name, None)
        result = subprocess.run(git, stdout=sys.stderr, env=env, pass_fds=(lock,))
        if result.returncode:
            raise WorkspaceError(f"Clone failed for {args.task}, which remains reserved as incomplete")
        mark("active", task)
    print(checkout)
    return 0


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
    env = os.environ.copy()
    with directory("checkout", task):
        mkdir("cache", task)
        with directory("cache", task) as cache_fd:
            for variable, child in CACHE_DIRS.items():
                mkdir(child, cache_fd)
                with directory(child, cache_fd):
                    env[variable] = str(cache / child)
            result = subprocess.run(command, cwd=checkout, env=env, pass_fds=(lock,))
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


def finish(args, task):
    if not marker("active", task):
        raise WorkspaceError(f"Task {args.task} is incomplete")
    if not marker("released", task):
        mark("released", task)
    return 0


def task_names(root_fd):
    return sorted(name for name in os.listdir(root_fd) if TASK_ID.fullmatch(name))


def list_tasks(root, root_fd):
    for name in task_names(root_fd):
        info = entry(name, root_fd)
        if info is None or not stat.S_ISDIR(info.st_mode):
            continue
        with directory(name, root_fd) as task:
            status = "incomplete"
            if marker("released", task):
                status = "released"
            elif marker("active", task):
                status = "active"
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


def clean_task(name, root_fd, retention):
    info = entry(name, root_fd)
    if info is None or not stat.S_ISDIR(info.st_mode):
        return
    with directory(name, root_fd) as task, lease(task, name):
        released = marker("released", task)
        if not marker("active", task) or not released:
            return
        cache = entry("cache", task)
        if cache is None or not stat.S_ISDIR(cache.st_mode):
            return
        if time.time() - released.st_mtime >= retention:
            try:
                shutil.rmtree("cache", dir_fd=task)
            except PermissionError:
                make_cache_writable("cache", task)
                shutil.rmtree("cache", dir_fd=task)
            print(name)


def clean(args, root_fd):
    if not shutil.rmtree.avoids_symlink_attacks:
        raise WorkspaceError("Symlink-resistant directory cleanup is unavailable")
    failed = False
    for name in task_names(root_fd):
        try:
            clean_task(name, root_fd, args.min_age_days * 86400)
        except TaskBusy:
            continue
        except (OSError, WorkspaceError) as error:
            print(f"workspace: {name}: {error}", file=sys.stderr)
            failed = True
    return int(failed)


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
                return clean(args, root_fd)
            with directory(args.task, root_fd) as task, lease(task, args.task) as lock:
                if args.action == "run":
                    return run(args, root, task, lock)
                return finish(args, task)
    except (OSError, WorkspaceError) as error:
        print(f"workspace: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
