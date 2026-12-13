#!/usr/bin/python3 -I
"""Owner-routed GitHub credential cache for the unprivileged devbox account."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys

RUNTIME = Path(f"/run/user/{os.getuid()}")
GIT = "/usr/bin/git"
DEFAULT_CACHE_HOURS = 7 * 24
MAX_CACHE_HOURS = 30 * 24
TIMEOUT = DEFAULT_CACHE_HOURS * 3600
OWNER = re.compile(r"[a-z0-9][a-z0-9-]{0,38}", re.ASCII)


def owner_name(value):
    value = value.lower()
    return value if OWNER.fullmatch(value) else None


def socket(owner):
    if not owner_name(owner):
        raise ValueError("Invalid owner")
    return RUNTIME / f"devbox-git-{owner}.sock"


def cache(owner, operation, data=b"", timeout=TIMEOUT):
    return subprocess.run(
        [GIT, "credential-cache", f"--socket={socket(owner)}", f"--timeout={timeout}", operation],
        input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True,
    ).stdout


def clear(keep=()):
    # The old single-host cache must not survive migration.
    for path in RUNTIME.glob("devbox-git*.sock"):
        if not re.fullmatch(r"devbox-git(?:-[a-z0-9][a-z0-9-]{0,38})?\.sock", path.name):
            continue
        if path in keep:
            continue
        subprocess.run([GIT, "credential-cache", f"--socket={path}", "exit"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=True)


def provision(hours=DEFAULT_CACHE_HOURS):
    if type(hours) is not int or not 1 <= hours <= MAX_CACHE_HOURS:
        raise ValueError("Invalid credential cache lifetime")
    profiles = json.load(sys.stdin)
    if not isinstance(profiles, dict):
        raise ValueError("Invalid profiles")
    for owner, entry in profiles.items():
        if owner_name(owner) != owner or not re.fullmatch(r"[A-Za-z0-9-]+", entry["username"]) or not re.fullmatch(r"github_pat_[A-Za-z0-9_]+", entry["token"]):
            raise ValueError("Invalid credential profile")
    clear({socket(owner) for owner in profiles})
    # A normal refresh must not briefly remove the helper from an active
    # Git client. Initialize or repair settings only when they differ.
    helper_key = "credential.https://github.com.helper"
    path_key = "credential.https://github.com.useHttpPath"
    def configured(key, expected):
        result = subprocess.run([GIT, "config", "--global", "--get-all", key],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        return result.returncode == 0 and result.stdout == expected

    commands = []
    if not configured(helper_key, b"\n/usr/local/bin/devbox-github helper\n"):
        commands.extend([
            ["--replace-all", helper_key, ""],
            ["--add", helper_key, "/usr/local/bin/devbox-github helper"],
        ])
    if not configured(path_key, b"true\n"):
        commands.append(["--replace-all", path_key, "true"])
    for command in commands:
        subprocess.run([GIT, "config", "--global", *command], check=True, stdout=subprocess.DEVNULL)
    try:
        for owner, entry in profiles.items():
            # A resource owner maps to exactly one enrolled login. A host-only
            # erase removes stale usernames on this owner socket before store.
            cache(owner, "erase", b"protocol=https\nhost=github.com\n\n")
            data = f"protocol=https\nhost=github.com\nusername={entry['username']}\npassword={entry['token']}\n\n".encode()
            cache(owner, "store", data, timeout=hours * 3600)
    except Exception:
        clear()
        raise


def helper(operation):
    # Git supplies the path only when credential.useHttpPath is enabled.
    fields = dict(line.split("=", 1) for line in sys.stdin.read().splitlines() if "=" in line)
    if fields.get("protocol") != "https" or fields.get("host", "").lower() != "github.com":
        return
    parts = fields.get("path", "").split("/")
    owner = owner_name(parts[0]) if len(parts) >= 2 and parts[1] else None
    if not owner or operation == "store":
        return
    data = b"protocol=https\nhost=github.com\n"
    if fields.get("username"):
        data += f"username={fields['username']}\n".encode()
    if operation == "erase":
        cache(owner, "erase", data + b"\n")
    else:
        sys.stdout.buffer.write(cache(owner, "get", data + b"\n"))


def repo_owner(value):
    match = re.fullmatch(r"(?:https://github\.com/|git@github\.com:)?([A-Za-z0-9-]+)/[^/\s]+(?:/)?", value)
    return owner_name(match[1]) if match else None


def gh(args):
    if args in (["--version"], ["--help"], ["-h"]):
        return os.execv("/usr/bin/gh", ["gh", *args])
    # Explicit profile wins; otherwise an explicit --repo/-R or origin determines owner.
    # Non-repository API operations require explicit selection.
    explicit = os.environ.get("DEVBOX_GITHUB_OWNER")
    selected = owner_name(explicit) if explicit else None
    if explicit and not selected:
        raise ValueError("Invalid DEVBOX_GITHUB_OWNER")
    target = None
    for i, arg in enumerate(args):
        if arg in ("-R", "--repo") and i+1 < len(args):
            target = repo_owner(args[i+1])
        elif arg.startswith("--repo="):
            target = repo_owner(arg.split("=", 1)[1])
    if not selected:
        selected = target
    if not selected:
        origin = subprocess.run([GIT, "remote", "get-url", "origin"], capture_output=True, text=True)
        if origin.returncode == 0:
            selected = repo_owner(origin.stdout.strip())
    if not selected:
        print("Choose a profile: DEVBOX_GITHUB_OWNER=OWNER gh ...", file=sys.stderr)
        return 1
    if target and target != selected:
        print("Selected profile does not match the --repo owner.", file=sys.stderr)
        return 1
    data = cache(selected, "get", b"protocol=https\nhost=github.com\n\n")
    token = next((line[9:] for line in data.splitlines() if line.startswith(b"password=")), None)
    if not token:
        print(f"No cached token for {selected}; run devctl credentials refresh on Mac.", file=sys.stderr)
        return 1
    os.environ["GH_TOKEN"] = token.decode("ascii")
    os.environ.pop("GITHUB_TOKEN", None)
    os.execv("/usr/bin/gh", ["gh", *args])


@contextmanager
def credential_lock(exclusive):
    # Prevent a Git/gh lookup from observing the erase/store gap during refresh.
    # Python's file descriptor is non-inheritable, so gh exec releases the lock.
    with open(RUNTIME / "devbox-github.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        yield


def main():
    args = sys.argv[1:]
    if args in (["provision"], ["clear"]) or (len(args) == 3 and args[:2] == ["provision", "--cache-hours"]):
        hours = DEFAULT_CACHE_HOURS
        if len(args) == 3:
            if not re.fullmatch(r"[0-9]{1,3}", args[2]):
                raise ValueError("Invalid credential cache lifetime")
            hours = int(args[2])
            if not 1 <= hours <= MAX_CACHE_HOURS:
                raise ValueError("Invalid credential cache lifetime")
        with credential_lock(exclusive=True):
            if args[0] == "provision":
                provision(hours)
            else:
                clear()
    elif len(args) == 2 and args[0] == "helper" and args[1] in {"get", "store", "erase"}:
        with credential_lock(exclusive=False):
            helper(args[1])
    elif args and args[0] == "gh":
        with credential_lock(exclusive=False):
            return gh(args[1:])
    else:
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError):
        print("Guest GitHub credential operation failed.", file=sys.stderr)
        sys.exit(1)
