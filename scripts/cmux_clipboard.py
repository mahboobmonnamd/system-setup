"""Explicit, target-bound Mac clipboard delivery; no shell key injection."""
import contextlib
import fcntl
import os
import re
import secrets
import stat
import subprocess

UUID = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
PATH = re.compile(r"/tmp/devbox-images-[1-9][0-9]*/image-[0-9a-f]{32}\.png")
FOCUSED = '''
if application "cmux" is not running then error "cmux is not running"
tell application "cmux"
    if not frontmost then error "cmux is not frontmost"
    return id of focused terminal of selected tab of front window
end tell
'''
PASTE = '''
on run argv
    set targetID to item 1 of argv
    set pathText to item 2 of argv
    if application "cmux" is not running then error "cmux is not running"
    tell application "cmux"
        if not frontmost then error "cmux is not frontmost"
        set currentID to id of focused terminal of selected tab of front window
        if currentID is not targetID then error "Terminal focus changed"
        input text pathText to (terminal id targetID)
    end tell
end run
'''


def query(source, *args):
    result = subprocess.run(["/usr/bin/osascript", "-e", source, *args],
                            capture_output=True, text=True, timeout=15)
    if result.returncode:
        raise ValueError("cmux focus or scripting is unavailable; check Automation permission and cmux version.")
    return result.stdout.strip()


def focused():
    surface = query(FOCUSED)
    if not UUID.fullmatch(surface):
        raise ValueError("cmux did not report a stable terminal identity")
    return surface


def marker(root, surface):
    if not UUID.fullmatch(surface):
        raise ValueError("Invalid cmux terminal identity")
    return root / ("cmux-target-" + surface.lower() + ".lock")


def check_file(fd):
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Unsafe cmux connection marker")


@contextlib.contextmanager
def direct_connection(root, surface=None):
    """A marker exists only for an explicit direct input connection's lifetime."""
    if not surface or not UUID.fullmatch(surface):
        yield
        return
    fd = os.open(marker(root, surface), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        check_file(fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.ftruncate(fd, 0)
        os.write(fd, secrets.token_hex(16).encode("ascii"))
        yield
    finally:
        os.close(fd)


def connection_token(root, surface):
    """Require an active holder, not just a stale marker from a previous process."""
    try:
        fd = os.open(marker(root, surface), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        raise ValueError("This cmux surface is not a direct guest agent connection.") from None
    try:
        check_file(fd)
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            value = os.read(fd, 33)
            if re.fullmatch(rb"[0-9a-f]{32}", value):
                return value
        raise ValueError("No active direct guest agent connection in this cmux surface.")
    finally:
        os.close(fd)


def capture(root):
    surface = focused()
    return surface, connection_token(root, surface)


def deliver(root, target, path):
    surface, token = target
    if not PATH.fullmatch(path):
        raise ValueError("Invalid guest image path")
    if focused().lower() != surface.lower() or connection_token(root, surface) != token:
        raise ValueError("Terminal focus or connection changed; image not pasted.")
    # The recipient is the original UUID, never whichever panel is current
    # when the Apple event executes. No Enter, pbcopy or app activation.
    query(PASTE, surface, path)
