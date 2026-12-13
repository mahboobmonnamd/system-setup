"""Credential lifetimes and owner routing using synthetic credentials only."""
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("github_credentials", ROOT / "scripts/github_credentials.py")
credentials = importlib.util.module_from_spec(spec)
spec.loader.exec_module(credentials)


class CredentialLifetimeTests(unittest.TestCase):
    def test_gh_metadata_does_not_look_up_a_profile_or_credential(self):
        for flag in ("--version", "--help", "-h"):
            with self.subTest(flag=flag), patch.object(credentials.os, "execv") as launch, \
                    patch.object(credentials.subprocess, "run") as routing, \
                    patch.object(credentials, "cache") as cache:
                credentials.gh([flag])
                launch.assert_called_once_with("/usr/bin/gh", ["gh", flag])
                routing.assert_not_called()
                cache.assert_not_called()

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
                self.assertEqual(cache.call_count, 4)
                for erase, call, owner in zip(cache.call_args_list[::2], cache.call_args_list[1::2], profiles):
                    self.assertEqual(erase.args[:2], (owner, "erase"))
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


    @unittest.skipUnless(shutil.which("git"), "git is required")
    def test_repeated_refresh_does_not_rewrite_active_git_helper(self):
        with tempfile.TemporaryDirectory(prefix="dc-") as temp, \
                patch.object(credentials, "RUNTIME", Path(temp)), \
                patch.object(credentials, "GIT", shutil.which("git")), \
                patch.dict(os.environ, {"HOME": temp, "GIT_CONFIG_GLOBAL": str(Path(temp) / "gitconfig")}):
            profiles = {"first": {"username": "fixture", "token": "github_pat_SYNTHETIC_ONLY"}}
            try:
                with patch.object(credentials.sys, "stdin", io.StringIO(json.dumps(profiles))):
                    credentials.provision()
                with patch.object(credentials.subprocess, "run", wraps=subprocess.run) as run, \
                        patch.object(credentials.sys, "stdin", io.StringIO(json.dumps(profiles))):
                    credentials.provision(24)
                mutations = [call for call in run.call_args_list
                             if "--replace-all" in call.args[0] or "--add" in call.args[0]]
                self.assertEqual(mutations, [])
            finally:
                credentials.clear()

    @unittest.skipUnless(shutil.which("git"), "git is required")
    def test_real_refresh_replaces_old_username_without_cross_owner_routing(self):
        with tempfile.TemporaryDirectory(prefix="dc-") as temp, \
                patch.object(credentials, "RUNTIME", Path(temp)), \
                patch.object(credentials, "GIT", shutil.which("git")), \
                patch.dict(os.environ, {"HOME": temp, "GIT_CONFIG_GLOBAL": str(Path(temp) / "gitconfig")}):
            query = b"protocol=https\nhost=github.com\n\n"
            profiles = {
                "first": {"username": "old-login", "token": "github_pat_SYNTHETIC_OLD"},
                "second": {"username": "other-login", "token": "github_pat_SYNTHETIC_OTHER"},
            }
            try:
                for username, token in (("old-login", "github_pat_SYNTHETIC_OLD"),
                                        ("new-login", "github_pat_SYNTHETIC_NEW")):
                    profiles["first"].update(username=username, token=token)
                    with credentials.credential_lock(exclusive=True), \
                            patch.object(credentials.sys, "stdin", io.StringIO(json.dumps(profiles))):
                        credentials.provision()
                result = credentials.cache("first", "get", query)
                self.assertIn(b"username=new-login", result)
                self.assertIn(b"github_pat_SYNTHETIC_NEW", result)
                self.assertEqual(credentials.cache("first", "get", query[:-1] + b"username=old-login\n\n"), b"")
                self.assertIn(b"github_pat_SYNTHETIC_OTHER", credentials.cache("second", "get", query))
            finally:
                credentials.clear()
