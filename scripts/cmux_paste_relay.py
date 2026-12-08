"""Host-only input relay for a verified direct cmux connection.

cmux materializes screenshots as a Mac temporary PNG and sends that pathname
inside bracketed paste. Only a matching, fresh file in the current user's
private macOS temp directory, confirmed against the actual clipboard, may be
replaced. Output from the guest is never passed to the input parser.
"""
import errno
import fcntl
import os
from pathlib import Path
import pty
import re
import select
import signal
import stat
import subprocess
import termios
import threading
import time
import tty

START = b"\x1b[200~"
END = b"\x1b[201~"
MAX_FRAME = 512
MAX_IMAGE = 20 * 1024 * 1024
PNG = b"\x89PNG\r\n\x1a\n"
FILENAME = re.compile(rb"clipboard-[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{6}-[0-9a-fA-F]{8}\.png")
GUEST_PATH = re.compile(rb"/tmp/devbox-images-[1-9][0-9]*/image-[0-9a-f]{32}\.png")


def suffix_prefix(data, delimiter):
    for size in range(min(len(data), len(delimiter) - 1), 0, -1):
        if delimiter.startswith(data[-size:]):
            return size
    return 0


class PasteFilter:
    """Bounded incremental framing, preserving all bytes except an opted-in image."""

    def __init__(self, replace):
        self.replace = replace
        self.buffer = b""
        self.mode = "text"

    def feed(self, data):
        self.buffer += data
        output = bytearray()
        while self.buffer:
            delimiter = START if self.mode == "text" else END
            index = self.buffer.find(delimiter)
            if self.mode == "candidate":
                if index >= 0:
                    payload = self.buffer[:index]
                    replacement = self.replace(payload) if len(payload) <= MAX_FRAME else None
                    # None means literal passthrough, b"" means a recognized but
                    # refused transfer (do not send a broken Mac pathname).
                    if replacement != b"":
                        output.extend(START + (payload if replacement is None else replacement) + END)
                    self.buffer = self.buffer[index + len(END):]
                    self.mode = "text"
                    continue
                if len(self.buffer) <= MAX_FRAME + len(END) - 1:
                    break
                output.extend(START)
                self.mode = "passthrough"
                continue
            if index >= 0:
                if self.mode == "text":
                    output.extend(self.buffer[:index])
                    self.mode = "candidate"
                else:
                    output.extend(self.buffer[:index + len(delimiter)])
                    self.mode = "text"
                self.buffer = self.buffer[index + len(delimiter):]
                continue
            keep = suffix_prefix(self.buffer, delimiter)
            split = len(self.buffer) - keep
            output.extend(self.buffer[:split])
            self.buffer = self.buffer[split:]
            break
        return bytes(output)

    def flush(self):
        """Incomplete frames (or a lone Escape) must not stall normal input."""
        output = (START if self.mode == "candidate" else b"") + self.buffer
        if self.mode == "candidate":
            self.mode = "passthrough"
        self.buffer = b""
        return output

    @property
    def waiting(self):
        return bool(self.buffer) or self.mode == "candidate"


def darwin_temp_root():
    # Do not take a pathname or TMPDIR from the guest or the pasted text.
    result = subprocess.run(["/usr/bin/getconf", "DARWIN_USER_TEMP_DIR"], capture_output=True,
                            check=True, timeout=3)
    root = Path(os.fsdecode(result.stdout.strip())).resolve(strict=True)
    if not re.fullmatch(r"/private/var/folders/[A-Za-z0-9_]+/[A-Za-z0-9_]+/T", str(root)):
        raise ValueError("Unexpected macOS user temporary directory")
    return root


def candidate_name(payload, root):
    # macOS exposes /var as an alias of /private/var. Do not resolve the pasted
    # path itself, follow a symlink, accept path traversal, or parse shell text.
    prefix = os.fsencode(root) + b"/"
    aliases = [prefix]
    if prefix.startswith(b"/private/var/"):
        aliases.append(prefix[len(b"/private"):])
    for alias in aliases:
        if payload.startswith(alias):
            name = payload[len(alias):]
            if FILENAME.fullmatch(name):
                return name
    return None


def read_image(root, name, now=None):
    if not FILENAME.fullmatch(name):
        raise ValueError("Not a cmux screenshot filename")
    now = time.time() if now is None else now
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Unsafe macOS temporary directory")
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                    or info.st_mode & 0o022 or not 8 <= info.st_size <= MAX_IMAGE
                    or not -2 <= now - info.st_mtime <= 60):
                raise ValueError("Unsafe or stale cmux screenshot")
            data = stream.read(MAX_IMAGE + 1)
            after = os.fstat(stream.fileno())
            if (len(data) != info.st_size or len(data) > MAX_IMAGE or not data.startswith(PNG)
                    or after.st_size != info.st_size or after.st_mtime_ns != info.st_mtime_ns):
                raise ValueError("Invalid or changing cmux screenshot")
            return data
    finally:
        os.close(directory)


def image_replacer(root, verify_target, clipboard_image, transfer, report):
    def replace(payload, active=lambda: True):
        name = candidate_name(payload, root)
        if name is None:
            return None
        def verify():
            if not active():
                raise ValueError("Direct connection closed")
            verify_target()
        try:
            verify()
            current = clipboard_image()
            if current is None:
                # A pathname copied as ordinary text is not an image paste.
                return None
            data = read_image(root, name)
            # Exact equality is deliberate. An old file or an image whose
            # encoding cannot be verified is not permission to send different
            # clipboard contents to the guest.
            if current != data:
                raise ValueError("The screenshot no longer matches the clipboard")
            verify()
            guest_path = transfer(data)
            if not GUEST_PATH.fullmatch(guest_path):
                raise ValueError("Invalid guest image path")
            verify()
            return guest_path
        except (OSError, ValueError, subprocess.SubprocessError):
            report("Screenshot not pasted: image, target, or guest admission could not be verified. Copy it again and retry.")
            return b""
    return replace


def write_all(fd, data):
    while data:
        written = os.write(fd, data)
        if not written:
            raise OSError("Terminal output closed")
        data = data[written:]


def relay_loop(master, replace):
    """Forward output independently, even while a screenshot is transferred."""
    stopped = threading.Event()
    failures = []
    os.set_blocking(master, False)

    def output():
        try:
            while not stopped.is_set():
                if not select.select([master], [], [], 0.1)[0]:
                    continue
                try:
                    data = os.read(master, 65536)
                except BlockingIOError:
                    continue
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    return
                if not data:
                    return
                # No guest output is ever interpreted by the input filter.
                write_all(1, data)
        except (OSError, ValueError) as error:
            failures.append(error)
        finally:
            stopped.set()

    worker = threading.Thread(target=output, daemon=True)
    parser = PasteFilter(lambda payload: replace(payload, lambda: not stopped.is_set()))
    pending = bytearray()
    deadline = None
    worker.start()
    try:
        while not stopped.is_set():
            if deadline is not None and time.monotonic() >= deadline:
                pending.extend(parser.flush())
                deadline = None
            readers = [0] if len(pending) < 65536 else []
            readable, writable, _ = select.select(readers, [master] if pending else [], [], 0.05)
            if 0 in readable:
                data = os.read(0, 65536)
                if not data:
                    return
                pending.extend(parser.feed(data))
                deadline = time.monotonic() + 0.10 if parser.waiting else None
            if master in writable and pending and not stopped.is_set():
                try:
                    written = os.write(master, pending)
                    del pending[:written]
                except BlockingIOError:
                    pass
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    return  # Child closed its PTY while input was pending.
        if failures:
            raise failures[0]
    finally:
        stopped.set()
        worker.join(timeout=0.5)


def reap_client(pid, grace=2):
    """Bound cleanup of our *host* transport PID after its PTY is closed.

    waitpid pins a child identity until reaped. No guest process or VM is
    addressed, even when the local limactl client needs to be interrupted.
    """
    for request in (None, signal.SIGHUP, signal.SIGTERM, signal.SIGKILL):
        if request is not None:
            try:
                os.kill(pid, request)
            except ProcessLookupError:
                pass
        deadline = time.monotonic() + grace
        while True:
            waited, status = os.waitpid(pid, os.WNOHANG)
            if waited == pid:
                return status
            if time.monotonic() >= deadline:
                break
            time.sleep(min(0.05, max(0, deadline - time.monotonic())))
    raise OSError("Host terminal client did not exit after its PTY closed")


def run_pty(command, options, replace):
    """A real controlling PTY for limactl, with resize and raw-mode restoration."""
    saved = termios.tcgetattr(0)
    size = fcntl.ioctl(0, termios.TIOCGWINSZ, b"\0" * 8)
    pid, master = pty.fork()
    if pid == 0:
        try:
            termios.tcsetattr(0, termios.TCSANOW, saved)
            fcntl.ioctl(0, termios.TIOCSWINSZ, size)
            os.chdir(options["cwd"])
            os.execve(command[0], command, options["env"])
        except BaseException:
            os._exit(127)
    previous = {}
    def resize(*_):
        try:
            fcntl.ioctl(master, termios.TIOCSWINSZ, fcntl.ioctl(0, termios.TIOCGWINSZ, b"\0" * 8))
        except OSError:
            pass
    def interrupted(signum, _):
        raise SystemExit(128 + signum)
    try:
        resize()
        previous[signal.SIGWINCH] = signal.signal(signal.SIGWINCH, resize)
        for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
            previous[sig] = signal.signal(sig, interrupted)
        tty.setraw(0, termios.TCSANOW)
        relay_loop(master, replace)
    finally:
        try:
            termios.tcsetattr(0, termios.TCSANOW, saved)
        except (OSError, termios.error):
            pass
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        os.close(master)
        # Closing the controlling PTY normally ends the client. Bound cleanup
        # so a stuck local transport cannot hold the host lifecycle locks.
        status = reap_client(pid)
    return os.WEXITSTATUS(status) if os.WIFEXITED(status) else 128 + os.WTERMSIG(status)
