"""Credential lifetimes and owner routing using synthetic credentials only."""
import importlib.util
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("github_credentials", ROOT / "scripts/github_credentials.py")
credentials = importlib.util.module_from_spec(spec)
spec.loader.exec_module(credentials)


class CredentialLifetimeTests(unittest.TestCase):
    def test_default_and_override_set_only_store_lifetime(self):
        profiles = {
            "first": {"username": "fixture", "token": "github_pat_SYNTHETIC_A"},
            "second": {"username": "fixture", "token": "github_pat_SYNTHETIC_B"},
        }
        for hours, expected in ((None, 604800), (24, 86400), (720, 2592000)):
            with self.subTest(hours=hours), patch.object(credentials, "clear"), \
                    patch.object(credentials.subprocess, "run"), \
                    patch.object(credentials, "cache") as cache, \
                    patch.object(credentials.sys, "stdin", io.StringIO(json.dumps(profiles))):
                credentials.provision() if hours is None else credentials.provision(hours)
                self.assertEqual(cache.call_count, 2)
                for call, (owner, _) in zip(cache.call_args_list, profiles.items()):
                    self.assertEqual(call.args[:2], (owner, "store"))
                    self.assertEqual(call.kwargs["timeout"], expected)

    def test_invalid_override_does_not_touch_cache(self):
        for hours in (True, 0, 721, -1, "24"):
            with patch.object(credentials, "cache") as cache, patch.object(credentials, "clear") as clear:
                with self.assertRaises(ValueError):
                    credentials.provision(hours)
                cache.assert_not_called()
                clear.assert_not_called()

    @unittest.skipUnless(shutil.which("git"), "git is required")
    def test_real_memory_cache_isolates_owner_and_clears(self):
        # Never touch the operator's runtime or existing cache sockets.
        with tempfile.TemporaryDirectory(prefix="dc-") as temp, \
                patch.object(credentials, "RUNTIME", Path(temp)), \
                patch.object(credentials, "GIT", shutil.which("git")):
            query = b"protocol=https\nhost=github.com\n\n"
            try:
                credentials.cache("first", "store", b"protocol=https\nhost=github.com\nusername=fixture\npassword=fixture-only\n\n",
                                  timeout=60)
                self.assertIn(b"password=fixture-only", credentials.cache("first", "get", query))
                self.assertEqual(credentials.cache("second", "get", query), b"")
            finally:
                credentials.clear()
            self.assertEqual(credentials.cache("first", "get", query), b"")
            self.assertFalse(list(Path(temp).glob("*.sock")))
