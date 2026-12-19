import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


navigation = load("herdr_navigation")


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

