import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


navigation = load("herdr_navigation")
clipboard = load("cmux_clipboard")
SURFACE = "12345678-1234-1234-1234-123456789abc"
OTHER = "12345678-1234-1234-1234-123456789abd"
IMAGE = "/tmp/devbox-images-1001/image-" + "a" * 32 + ".png"


class NavigationTests(unittest.TestCase):
    def test_inventory_keeps_stable_ids_without_conversation_metadata_or_private_fields(self):
        def query(*args, **kwargs):
            if args == ("session", "list", "--json"):
                return {"sessions": [{"name": n, "running": True} for n in ("_review", ".local", "-dash", "..")]}
            return {"result": {"agents": [{"agent": "claude", "pane_id": "w1:p1",
                    "terminal_id": "term_ab" if args[0] == "--session=_review" else "term_cd",
                    "agent_session": None, "cwd": "/PRIVATE", "title": "PRIVATE"}]}}
        with patch.object(navigation, "query", side_effect=query):
            rows = navigation.targets()
        self.assertEqual([r["session"] for r in rows], ["_review", ".local", "-dash"])
        self.assertEqual(rows[0]["terminal"], "term_ab")
        self.assertNotIn("PRIVATE", str(rows))
        self.assertEqual(navigation.clean_targets(rows), rows)

    def test_attach_never_uses_takeover_or_starts_missing_session(self):
        with patch.object(navigation, "running_sessions", return_value=["-dash"]), \
                patch.object(navigation.os, "execv") as execute:
            navigation.attach("-dash", "term_ab")
            execute.assert_called_once_with(navigation.HERDR, [
                navigation.HERDR, "--session=-dash", "terminal", "attach", "term_ab"])
            execute.reset_mock()
            with self.assertRaises(ValueError):
                navigation.attach("gone", "term_ab")
            execute.assert_not_called()


class ClipboardTests(unittest.TestCase):
    def test_direct_lease_and_focus_are_required_for_paste(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            owner = dict(pid=1, group=1, leader=1, parent=2)
            with patch.object(clipboard, "focused", return_value=SURFACE), \
                    patch.object(clipboard, "foreground_connection", return_value=owner), \
                    patch.object(clipboard, "still_foreground", return_value=True):
                with self.assertRaises(ValueError):
                    clipboard.capture(root)
                with clipboard.direct_connection(root, SURFACE):
                    target = clipboard.capture(root)
                    with patch.object(clipboard, "query") as query:
                        clipboard.deliver(root, target, IMAGE)
                        query.assert_called_once_with(clipboard.PASTE, SURFACE, IMAGE)
                        with self.assertRaises(ValueError):
                            clipboard.deliver(root, target, "/etc/passwd")
                    with patch.object(clipboard, "focused", return_value=OTHER), \
                            patch.object(clipboard, "query") as query:
                        with self.assertRaises(ValueError):
                            clipboard.deliver(root, target, IMAGE)
                        query.assert_not_called()
                with self.assertRaises(ValueError):
                    clipboard.capture(root)
                # Reuse of the same surface is a different connection.
                with clipboard.direct_connection(root, SURFACE), patch.object(clipboard, "query") as query:
                    with self.assertRaises(ValueError):
                        clipboard.deliver(root, target, IMAGE)
                    query.assert_not_called()

    def test_nested_tty_and_background_jobs_cannot_register(self):
        with patch.object(clipboard.os, "isatty", return_value=True), \
                patch.object(clipboard.os, "ttyname", return_value="/dev/ttys001"), \
                patch.object(clipboard.os, "getpgrp", return_value=99), \
                patch.object(clipboard.os, "tcgetpgrp", return_value=98) as foreground, \
                patch.object(clipboard.os, "getsid", return_value=50), \
                patch.object(clipboard, "ps", return_value="100"), \
                patch.object(clipboard, "application_pids", return_value=[42]) as apps, \
                patch.object(clipboard, "focused", return_value=SURFACE):
            self.assertIsNone(clipboard.foreground_connection(SURFACE))
            foreground.return_value = 99
            self.assertIsNone(clipboard.foreground_connection(SURFACE))
            apps.return_value = [100]
            self.assertEqual(clipboard.foreground_connection(SURFACE)["group"], 99)

    def test_suspended_or_backgrounded_connection_fails_revalidation(self):
        owner = dict(pid=33, group=33, leader=22, parent=11)
        with patch.object(clipboard.os, "getsid", return_value=22), \
                patch.object(clipboard, "ps", side_effect=["11", "33 33 T+"]):
            self.assertFalse(clipboard.still_foreground(owner))
        with patch.object(clipboard.os, "getsid", return_value=22), \
                patch.object(clipboard, "ps", side_effect=["11", "33 99 S"]):
            self.assertFalse(clipboard.still_foreground(owner))

    def test_target_script_contains_no_enter_or_clipboard_replacement(self):
        self.assertIn("terminal id targetID", clipboard.PASTE)
        self.assertIn("currentID is not targetID", clipboard.PASTE)
        self.assertNotIn("keystroke", clipboard.PASTE)
        self.assertNotIn("activate", clipboard.PASTE)
