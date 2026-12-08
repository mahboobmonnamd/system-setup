"""Host-only paste framing and real PTY fixtures (no actual clipboard or VM)."""
import errno
import fcntl
import importlib.util
import os
from pathlib import Path
import pty
import select
import signal
import struct
import sys
import tempfile
import termios
import time
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cmux_paste_relay", ROOT / "scripts/cmux_paste_relay.py")
relay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(relay)
NAME = b"clipboard-2026-12-08-153134-D786B9ED.png"
IMAGE = relay.PNG + b"fixture bytes"
GUEST = b"/tmp/devbox-images-1001/image-" + b"a" * 32 + b".png"


def frame(payload):
    return relay.START + payload + relay.END


class PasteFilterTests(unittest.TestCase):
    def test_fragmented_and_coalesced_paste_preserves_order_and_text(self):
        replace = Mock(side_effect=lambda value: GUEST if value == b"match" else None)
        parser = relay.PasteFilter(replace)
        data = b"abc" + frame(b"match") + frame("ordinary café".encode()) + b"\r\x03"
        output = b"".join(parser.feed(bytes([byte])) for byte in data) + parser.flush()
        self.assertEqual(output, b"abc" + frame(GUEST) + frame("ordinary café".encode()) + b"\r\x03")
        self.assertEqual([x.args[0] for x in replace.call_args_list], [b"match", "ordinary café".encode()])

    def test_large_text_is_streamed_without_transform_or_unbounded_buffer(self):
        replace = Mock()
        parser = relay.PasteFilter(replace)
        data = frame(b"x" * 100000)
        output = bytearray()
        for start in range(0, len(data), 67):
            output.extend(parser.feed(data[start:start + 67]))
            self.assertLessEqual(len(parser.buffer), relay.MAX_FRAME + len(relay.END))
        self.assertEqual(output + parser.flush(), data)
        replace.assert_not_called()

    def test_incomplete_escape_and_paste_flush_are_literal(self):
        replace = Mock()
        parser = relay.PasteFilter(replace)
        self.assertEqual(parser.feed(b"\x1b"), b"")
        self.assertEqual(parser.flush(), b"\x1b")
        self.assertEqual(parser.feed(relay.START + b"partial"), b"")
        self.assertEqual(parser.flush(), relay.START + b"partial")
        self.assertEqual(parser.feed(b" rest" + relay.END), b" rest" + relay.END)
        replace.assert_not_called()

    def test_refusal_suppresses_only_the_candidate(self):
        parser = relay.PasteFilter(lambda payload: b"" if payload == b"bad" else None)
        self.assertEqual(parser.feed(b"a" + frame(b"bad") + frame(b"text") + b"b"),
                         b"a" + frame(b"text") + b"b")


class FilePolicyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.file = self.directory / os.fsdecode(NAME)
        self.file.write_bytes(IMAGE)
        self.payload = os.fsencode(self.file)
        self.verify, self.clipboard, self.transfer, self.report = Mock(), Mock(return_value=IMAGE), Mock(return_value=GUEST), Mock()
        self.replace = relay.image_replacer(self.directory, self.verify, self.clipboard,
                                            self.transfer, self.report)

    def test_only_exact_filename_in_private_root_and_matching_clipboard_is_imported(self):
        self.assertEqual(self.replace(self.payload), GUEST)
        self.transfer.assert_called_once_with(IMAGE)
        self.assertEqual(self.verify.call_count, 3)
        self.report.assert_not_called()
        self.assertTrue(self.file.exists())  # cmux owns its temp file
        for value in (b"/Users/user/secret.png", self.payload + b"\n", self.payload + b" extra",
                      self.payload.replace(b"/clipboard", b"/../clipboard"), self.payload.replace(b".png", b".jpg")):
            self.assertIsNone(self.replace(value))
        self.assertEqual(self.transfer.call_count, 1)

    def test_darwin_var_alias_is_exact(self):
        root = Path("/private/var/folders/tt/abcdefgh/T")
        self.assertEqual(relay.candidate_name(os.fsencode(root / os.fsdecode(NAME)), root), NAME)
        self.assertEqual(relay.candidate_name(b"/var/folders/tt/abcdefgh/T/" + NAME, root), NAME)
        self.assertIsNone(relay.candidate_name(b"/var/folders/tt/other/T/" + NAME, root))

    def test_copied_text_path_passes_through_without_reading_file(self):
        self.clipboard.return_value = None
        self.file.unlink()
        self.assertIsNone(self.replace(self.payload))
        self.transfer.assert_not_called()
        self.report.assert_not_called()

    def test_clipboard_mismatch_and_changed_target_never_transfer(self):
        self.clipboard.return_value = IMAGE + b"changed"
        self.assertEqual(self.replace(self.payload), b"")
        self.transfer.assert_not_called()
        self.clipboard.return_value = IMAGE
        self.verify.side_effect = [None, ValueError("focus")]
        self.assertEqual(self.replace(self.payload), b"")
        self.transfer.assert_not_called()
        self.assertEqual(self.replace(self.payload, lambda: False), b"")
        self.transfer.assert_not_called()

    def test_target_change_after_transfer_does_not_paste(self):
        self.verify.side_effect = [None, None, ValueError("focus changed")]
        self.assertEqual(self.replace(self.payload), b"")
        self.transfer.assert_called_once_with(IMAGE)
        self.report.assert_called_once()

    def test_no_symlinks_hardlinks_stale_files_or_unsafe_directory(self):
        real = self.directory / "other.png"
        real.write_bytes(IMAGE)
        self.file.unlink()
        self.file.symlink_to(real)
        self.assertEqual(self.replace(self.payload), b"")
        self.file.unlink()
        os.link(real, self.file)
        self.assertEqual(self.replace(self.payload), b"")
        self.file.unlink()
        self.file.write_bytes(IMAGE)
        os.utime(self.file, (1, 1))
        self.assertEqual(self.replace(self.payload), b"")
        self.file.write_bytes(IMAGE)
        self.directory.chmod(0o755)
        self.assertEqual(self.replace(self.payload), b"")
        self.transfer.assert_not_called()

    def test_invalid_image_and_invalid_response_do_not_paste(self):
        self.file.write_bytes(b"no PNG at all")
        self.assertEqual(self.replace(self.payload), b"")
        self.transfer.assert_not_called()
        self.file.write_bytes(IMAGE)
        self.transfer.return_value = b"/etc/passwd"
        self.assertEqual(self.replace(self.payload), b"")


class PTYTests(unittest.TestCase):
    def test_stuck_host_client_is_reaped_without_unbounded_wait(self):
        reader, writer = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(reader)
            signal.signal(signal.SIGHUP, signal.SIG_IGN)
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            os.write(writer, b"ready")
            os.close(writer)
            while True:
                signal.pause()
        os.close(writer)
        try:
            self.assertEqual(os.read(reader, 5), b"ready")
            status = relay.reap_client(pid, grace=0.05)
            pid = None
            self.assertEqual(os.WTERMSIG(status), signal.SIGKILL)
        finally:
            os.close(reader)
            if pid is not None:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)

    def test_real_nested_pty_preserves_input_resize_output_and_exit_status(self):
        # Run the relay inside a genuine disposable controlling terminal. The
        # child prints a paste-looking string as *output* before reading input;
        # it must never cause a transfer or be filtered.
        child_code = """
import fcntl, os, struct, termios, tty
tty.setraw(0)
size = struct.unpack('HHHH', fcntl.ioctl(0, termios.TIOCGWINSZ, b'\\0'*8))
os.write(1, b'READY ' + str(size[:2]).encode() + b'\\n' + b'\\x1b[200~match\\x1b[201~')
data = b''
while not data.endswith(b'DONE'):
    data += os.read(0, 4096)
size = struct.unpack('HHHH', fcntl.ioctl(0, termios.TIOCGWINSZ, b'\\0'*8))
os.write(1, b'\\nRECEIVED ' + data.hex().encode() + b' SIZE ' + str(size[:2]).encode() + b'\\n')
raise SystemExit(7)
"""
        pid, master = pty.fork()
        if pid == 0:
            try:
                fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
                old = termios.tcgetattr(0)
                def replace(payload, active):
                    if payload == b"match" and active():
                        return GUEST
                    return None
                status = relay.run_pty([sys.executable, "-c", child_code],
                                       {"cwd": str(ROOT), "env": dict(os.environ)}, replace)
                if sys.platform == "darwin":
                    # XNU sets the transient PENDIN state when returning from
                    # raw to canonical mode without flushing the input queue.
                    # A normal input-readiness check processes that state
                    # (ttnread/ttypend) without discarding pending characters.
                    # Then compare *all* restored attributes, not a masked set.
                    select.select([0], [], [], 0)
                restored = termios.tcgetattr(0)
                os.write(1, b"RESTORED " + str(restored == old).encode() + b"\n")
                if restored != old:
                    os.write(1, f"Expected termios: {old!r}\nActual termios: {restored!r}\n".encode())
                os._exit(status)
            except BaseException:
                os._exit(99)
        output = bytearray()
        def read_until(marker):
            deadline = time.monotonic() + 8
            while marker not in output and time.monotonic() < deadline:
                if select.select([master], [], [], 0.1)[0]:
                    try:
                        data = os.read(master, 65536)
                    except OSError as exc:
                        if exc.errno == errno.EIO:
                            break
                        raise
                    if not data:
                        break
                    output.extend(data)
            self.assertIn(marker, output)
        try:
            read_until(frame(b"match"))
            self.assertIn(b"READY (24, 80)", output)
            fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", 35, 100, 0, 0))
            # Explicitly notify the relay as well as the terminal's own SIGWINCH.
            os.kill(pid, signal.SIGWINCH)
            time.sleep(0.1)
            data = b"hello" + frame(b"match") + b"\x03DONE"
            os.write(master, data)
            read_until(b"RESTORED True")
            expected = b"hello" + frame(GUEST) + b"\x03DONE"
            self.assertIn(b"RECEIVED " + expected.hex().encode() + b" SIZE (35, 100)", output)
            _, status = os.waitpid(pid, 0)
            pid = None
            self.assertEqual(os.WEXITSTATUS(status), 7)
        finally:
            os.close(master)
            if pid is not None:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)


if __name__ == "__main__":
    unittest.main()
