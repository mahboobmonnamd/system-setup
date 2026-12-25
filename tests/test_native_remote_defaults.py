"""Native remote-control defaults use disposable homes; no provider processes."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("profiles", ROOT / "scripts/profiles.py")
profiles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profiles)


class NativeRemoteDefaultsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.claude = self.home / ".claude/settings.json"
        self.codex = self.home / ".codex/app-server-daemon/settings.json"
        self.env = {"HOME": str(self.home), "PATH": os.environ["PATH"]}
        for mock in (patch.dict(os.environ, self.env, clear=True),
                     patch.object(profiles, "native_mac", return_value=True),
                     patch.object(profiles.os, "geteuid", return_value=501)):
            mock.start()
            self.addCleanup(mock.stop)

    def plan(self, machine="personal", tools=(), skip=(), profile="developer"):
        return profiles.resolve(profiles.catalogue(), machine, [profile], list(tools),
                                approved=True, skip=list(skip))

    def apply(self, plan):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            result = profiles.apply_remote_defaults(plan)
        return result

    def write(self, path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        path.chmod(0o600)

    def test_personal_defaults_and_repeat_is_byte_for_byte_noop(self):
        plan = self.plan()
        self.assertFalse(self.apply(plan))
        self.assertEqual(json.loads(self.claude.read_text()), {"remoteControlAtStartup": True})
        self.assertEqual(json.loads(self.codex.read_text()), {"remoteControlEnabled": True})
        for path in (self.claude, self.codex):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        before = [(p.read_bytes(), p.stat().st_mtime_ns) for p in (self.claude, self.codex)]
        self.assertFalse(self.apply(plan))
        self.assertEqual(before, [(p.read_bytes(), p.stat().st_mtime_ns) for p in (self.claude, self.codex)])

    def test_preserve_explicit_opt_out_and_existing_settings(self):
        claude = '{"remoteControlAtStartup": false, "sandbox": {"enabled": true}}\n'
        self.write(self.claude, claude)
        other = {"updater": {"autoUpdateEnabled": False}, "shutdownGraceSeconds": 120}
        self.write(self.codex, json.dumps(other))
        self.assertFalse(self.apply(self.plan()))
        self.assertEqual(self.claude.read_text(), claude)
        self.assertEqual(json.loads(self.codex.read_text()), other | {"remoteControlEnabled": True})
        self.write(self.codex, '{"remoteControlEnabled": false, "updater": {}}')
        before = self.codex.read_bytes()
        self.assertFalse(self.apply(self.plan()))
        self.assertEqual(self.codex.read_bytes(), before)

    def test_merge_claude_sandbox_and_leave_codex_toml_unchanged(self):
        policy = {"permissions": {"deny": ["Read(~/.ssh/**)"]}, "sandbox": {"enabled": True}}
        self.write(self.claude, json.dumps(policy))
        config = self.home / ".codex/config.toml"
        self.write(config, 'sandbox_mode = "workspace-write"\n[sandbox_workspace_write]\nnetwork_access = false\n')
        before = config.read_bytes()
        self.assertFalse(self.apply(self.plan()))
        self.assertEqual(json.loads(self.claude.read_text()), policy | {"remoteControlAtStartup": True})
        self.assertEqual(config.read_bytes(), before)

    def test_work_minimal_skipped_and_non_native_do_not_seed(self):
        for plan in (self.plan("work", ("claude", "codex")), self.plan(profile="minimal"),
                     self.plan(skip=("claude", "cask:codex"))):
            self.assertFalse(self.apply(plan))
            self.assertFalse(self.claude.exists())
            self.assertFalse(self.codex.exists())
        with patch.object(profiles, "native_mac", return_value=False):
            self.assertFalse(self.apply(self.plan()))
        self.assertFalse(self.claude.exists())
        self.assertFalse(self.codex.exists())

    def test_only_selected_agent_and_custom_config_directory(self):
        with patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.home / "custom")}):
            self.assertFalse(self.apply(self.plan(skip=("codex",))))
        self.assertTrue((self.home / "custom/settings.json").exists())
        self.assertFalse(self.claude.exists())
        self.assertFalse(self.codex.exists())
        with patch.dict(os.environ, {"CODEX_HOME": str(self.home / "other")}):
            self.assertFalse(self.apply(self.plan(skip=("claude",))))
        self.assertTrue((self.home / "other/app-server-daemon/settings.json").exists())
        self.assertFalse(self.codex.exists())

    def test_invalid_and_linked_settings_are_never_replaced(self):
        for invalid in ("broken", "[]", '{"x":1,"x":2}', '{"x":NaN}'):
            self.write(self.claude, invalid)
            self.assertTrue(self.apply(self.plan()))
            self.assertEqual(self.claude.read_text(), invalid)
        self.claude.unlink()
        target = self.home / "linked.json"
        target.write_text("{}")
        self.claude.symlink_to(target)
        self.assertTrue(self.apply(self.plan()))
        self.assertTrue(self.claude.is_symlink())
        self.assertEqual(target.read_text(), "{}")
        self.assertTrue(self.codex.exists())  # Other selected agent still configured.

    def test_hardlinked_settings_untouched(self):
        self.write(self.claude, "{}")
        alias = self.home / "alias.json"
        os.link(self.claude, alias)
        self.assertTrue(self.apply(self.plan()))
        self.assertEqual(self.claude.read_text(), "{}")
        self.assertTrue(os.path.samefile(self.claude, alias))

    def test_extra_metadata_untouched(self):
        self.write(self.claude, "{}")
        if sys.platform == "darwin":
            with patch.object(profiles.subprocess, "run") as run:
                run.return_value.stdout = "-rw-------+ 1 user staff 2 Dec 25 settings.json"
                self.assertTrue(self.apply(self.plan()))
        elif hasattr(os, "setxattr"):
            try:
                os.setxattr(self.claude, "user.test", b"fixture")
            except OSError:
                self.skipTest("filesystem does not support extended attributes")
            self.assertTrue(self.apply(self.plan()))
            self.assertEqual(os.getxattr(self.claude, "user.test"), b"fixture")
        else:
            self.skipTest("extended attribute inspection is unavailable")
        self.assertEqual(self.claude.read_text(), "{}")

    def test_plan_discloses_defaults_without_writes(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            profiles.describe_remote_defaults(self.plan())
            profiles.describe_remote_defaults(self.plan("work", ("claude",)))
        self.assertIn("make setup only", out.getvalue())
        self.assertEqual(out.getvalue().count("Remote control defaults"), 1)
        self.assertFalse(self.claude.exists())
        self.assertFalse(self.codex.exists())
