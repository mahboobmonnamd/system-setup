"""Selective setup tests; no real package manager, apps, accounts or VMs."""
import importlib.util
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import contextlib
import io
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("profiles", ROOT / "scripts/profiles.py")
profiles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profiles)


class ResolverTests(unittest.TestCase):
    def plan(self, selected="minimal", tools="", machine="personal", approved=False, skip=""):
        return profiles.resolve(profiles.catalogue(), machine, selected.split(), tools.split(), approved, skip.split())

    def test_minimal_has_no_gui_agents_or_runtimes(self):
        plan = self.plan()
        self.assertEqual(set(plan["packages"]), {"brew:git", "brew:jq", "brew:ripgrep", "brew:stow"})
        self.assertEqual((plan["runtimes"], plan["blockers"]), ([], []))

    def test_every_developer_profile_is_a_preset_on_the_same_foundation(self):
        for selected in ("developer", "web", "backend", "fullstack", "mobile", "systems", "cloud", "devops", "data", "video"):
            plan = self.plan(selected)
            self.assertIn("developer", plan["profiles"])
            self.assertTrue({"brew:neovim", "brew:mise", "brew:fzf", "brew:starship",
                             "brew:atuin"} <= set(plan["packages"]), selected)
            self.assertFalse({"cask:orbstack", "brew:lima"} & set(plan["packages"]))
            self.assertFalse(plan["blockers"], selected)

    def test_ai_video_profile_brings_video_and_voice_tools(self):
        plan = self.plan("video")
        self.assertTrue({"brew:ffmpeg", "brew:yt-dlp", "brew:whisper.cpp", "brew:espeak-ng", "brew:uv",
                         "brew:mise"} <= set(plan["packages"]))
        self.assertNotIn("brew:sox", plan["packages"])
        self.assertEqual(plan["setup"], ["video", "voice"])
        self.assertTrue({"node", "python"} <= set(plan["runtimes"]))
        self.assertFalse(plan["blockers"])

    def test_every_setup_step_has_a_label_and_the_labels_disclose_what_they_write(self):
        for name, module in profiles.catalogue()["modules"].items():
            if "setup" in module:
                self.assertIn(module["setup"], profiles.SETUP_LABELS, name)
        self.assertIn("650 MB", profiles.SETUP_LABELS["video"])
        self.assertIn("~/.claude/skills", profiles.SETUP_LABELS["video"])
        self.assertIn("PyPI", profiles.SETUP_LABELS["voice"])

    def test_ai_video_tools_need_approval_on_a_work_mac(self):
        plan = self.plan("video", machine="work")
        self.assertIn("video-tools", plan["blockers"][0])
        self.assertIn("voice-tools", plan["blockers"][0])
        self.assertFalse(self.plan("video", machine="work", approved=True)["blockers"])

    def test_interactive_summary_shows_the_setup_steps(self):
        plan = self.plan("video")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            profiles.summary(profiles.catalogue(), plan, False, False, [])
        self.assertIn("Setup steps:", out.getvalue())
        self.assertIn("Parakeet", out.getvalue())

    def test_work_mac_keeps_its_terminal_and_seyal_needs_approval(self):
        plan = self.plan("developer", "seyal", machine="work")
        self.assertNotIn(profiles.SEYAL, plan["packages"])
        self.assertIn("brew:neovim", plan["packages"])
        self.assertEqual(plan["blockers"], [])
        self.assertEqual(profiles.dock_apps(plan), ["existing"])

    def test_profiles_are_additive_presets(self):
        self.assertEqual(self.plan("backend")["runtimes"], ["python"])
        self.assertEqual(self.plan("fullstack")["runtimes"], ["node", "python"])
        self.assertEqual(self.plan("backend", "go")["runtimes"], ["go", "python"])
        self.assertEqual(self.plan("backend", "lima")["runtimes"], ["python"])
        self.assertIn("brew:awscli", self.plan("cloud", "azure gcp")["packages"])
        self.assertTrue("cask:android-studio" in self.plan("mobile", "ios")["packages"])

    def test_developer_tools_cover_the_profile_contents(self):
        self.assertTrue({"brew:libpq", "brew:uv", "brew:xh"} <= set(self.plan("backend")["packages"]))
        self.assertTrue({"brew:kubernetes-cli", "brew:helm", "brew:yq", "brew:shellcheck", "brew:shfmt"}
                        <= set(self.plan("devops")["packages"]))
        mobile = self.plan("mobile")
        self.assertTrue({"brew:mise", "cask:android-studio"} <= set(mobile["packages"]))
        self.assertIn("flutter", mobile["runtimes"])
        self.assertNotIn("cask:flutter", mobile["packages"])
        self.assertTrue(any("Xcode" in step for step in mobile["manual"]))

    def test_composition_and_order_are_deterministic(self):
        first = self.plan("systems fullstack data", "node go rust")
        second = self.plan("data fullstack systems systems", "rust node go node")
        self.assertEqual(first, second)
        self.assertEqual(first["runtimes"], ["rust", "node", "go", "python"])
        self.assertEqual(first["packages"].count("brew:mise"), 1)

    def test_every_profile_and_tool_resolves(self):
        data = profiles.catalogue()
        for name in data["profiles"]:
            self.assertFalse(self.plan(name)["blockers"], name)
        for name in data["modules"]:
            self.plan(tools=name)

    def test_work_policy_separates_sensitive_choices(self):
        plan = self.plan("cloud", "containers lima claude", machine="work")
        self.assertTrue(plan["blockers"])
        self.assertIn("brew:hashicorp/tap/terraform", plan["packages"])
        self.assertNotIn("brew:opentofu", plan["packages"])
        self.assertIn("brew:colima", plan["packages"])
        self.assertFalse(self.plan("cloud", "containers lima claude", "work", True)["blockers"])
        self.assertIn("brew:opentofu", self.plan("cloud")["packages"])

    def test_mac_mini_service_host_is_small(self):
        plan = self.plan(tools="containers")
        self.assertEqual(set(plan["packages"]), {"brew:git", "brew:jq", "brew:ripgrep", "brew:stow", "cask:orbstack"})

    def test_unknown_and_conflicting_selections_fail(self):
        for selected, tools, machine in (("bogus", "", "personal"), ("minimal", "bad", "personal"),
                                         ("minimal", "", ""), ("minimal", "containers container-client", "personal"),
                                         ("minimal web", "", "personal")):
            with self.assertRaises(ValueError):
                self.plan(selected, tools, machine)

    def test_skip_applies_after_composition(self):
        plan = self.plan("fullstack systems mobile", skip="atuin starship python ios cask:android-studio")
        self.assertEqual((plan["runtimes"], plan["skipped_runtimes"]), (["rust", "node", "flutter"], ["python"]))
        self.assertTrue({"brew:mise", "brew:rustup"} <= set(plan["packages"]))
        self.assertFalse({"brew:atuin", "brew:starship", "brew:uv", "cask:android-studio"} & set(plan["packages"]))
        self.assertFalse(any("Xcode" in step or "Android Studio" in step for step in plan["manual"]))
        self.assertEqual(profiles.dock_apps(plan), ["existing"])
        self.assertEqual(plan["configs"], ["git", "git-delta", "zsh", "nvim", "lazygit"])
        self.assertEqual(profiles.config_steps(plan)[1:], ["install the reviewed fzf-git script (only with a Zsh login shell)"])

    def test_skip_manager_excludes_managed_runtimes_and_retains_unrelated_tools(self):
        # Mise is mandatory foundation: it cannot be skipped.
        with self.assertRaises(ValueError):
            self.plan("fullstack systems", "go", skip="mise")
        self.assertEqual(self.plan("systems", skip="rustup")["runtimes"], [])

    def test_skip_respects_terminal_editor_and_config_dependencies(self):
        plan = self.plan("developer", skip="neovim cask:seyal-org/tap/seyal fzf-git")
        self.assertNotIn("tap:seyal-org/tap", plan["packages"])
        self.assertNotIn("brew:neovim", plan["packages"])
        self.assertEqual(plan["configs"], ["git", "git-delta", "zsh", "starship", "atuin", "lazygit"])
        self.assertEqual(profiles.dock_apps(plan), ["existing"])
        self.assertEqual(self.plan("developer", skip="git-delta")["configs"], ["git", "zsh", "nvim", "starship", "atuin"])
        with self.assertRaises(ValueError):
            self.plan("developer", skip="stow")
        every = " ".join(f"config:{name}" for name in profiles.catalogue()["configs"])
        self.assertEqual(self.plan("developer", skip=every)["configs"], [])
        self.assertFalse(profiles.config_steps(self.plan("developer", skip="fzf"))[1:])

    def test_skip_filters_sensitive_choices_without_bypassing_other_work_policy(self):
        plan = self.plan("cloud", "lima claude codex", machine="work", skip="iac claude codex")
        self.assertIn("lima", plan["blockers"][0])
        self.assertNotIn("iac", plan["blockers"][0])
        self.assertNotIn("cask:codex", plan["packages"])
        self.assertFalse(self.plan("cloud", "lima claude", machine="work", skip="iac claude lima")["blockers"])
        for token in ("tap:seyal-org/tap", "starrship"):
            with self.assertRaises(ValueError):
                self.plan("developer", "seyal", skip=token)
        self.assertFalse(self.plan("developer", skip="ios")["blockers"])

    def test_skip_engine_uses_actual_remaining_clients(self):
        with patch.object(Path, "exists", return_value=False):
            plan = self.plan("minimal", "containers container-client", skip="orbstack")
            self.assertNotIn("cask:orbstack", plan["packages"])
            self.assertTrue(profiles.engine_conflicts(plan, {"cask:orbstack"}))
            self.assertFalse(profiles.engine_conflicts(plan, {"brew:colima"}))
            plan = self.plan("minimal", "containers", machine="work", approved=True, skip="colima")
            self.assertTrue(profiles.engine_conflicts(plan, {"cask:orbstack"}))

    def test_existing_engine_is_blocked(self):
        with patch.object(Path, "exists", return_value=False):
            self.assertTrue(profiles.engine_conflicts(self.plan(tools="containers"), {"brew:colima"}))
            self.assertTrue(profiles.engine_conflicts(self.plan(tools="containers"), {"brew:docker"}))
            self.assertFalse(profiles.engine_conflicts(self.plan(tools="containers"), {"cask:orbstack"}))
            self.assertTrue(profiles.engine_conflicts(self.plan(tools="container-client"), {"cask:orbstack"}))
            self.assertFalse(profiles.engine_conflicts(self.plan(), {"brew:colima"}))

    def test_exact_tap_and_cask_identities(self):
        self.assertTrue(profiles.is_present("brew:git", {"brew:homebrew/core/git"}))
        self.assertFalse(profiles.is_present("cask:seyal-org/tap/seyal", {"cask:other/tap/seyal"}))
        self.assertEqual(profiles.package_line(profiles.SEYAL), 'cask "seyal-org/tap/seyal", trusted: true')
        with self.assertRaises(ValueError):
            profiles.package_line('brew:foo"; system("anything")')


class ExecutionTests(unittest.TestCase):
    def test_inherited_bundle_cleanup_and_skip_are_not_forwarded(self):
        with patch.dict(os.environ, {"HOMEBREW_BUNDLE_INSTALL_CLEANUP": "1",
                                      "HOMEBREW_BUNDLE_FORCE_INSTALL_CLEANUP": "1",
                                      "HOMEBREW_BUNDLE_BREW_SKIP": "git",
                                      "HOMEBREW_BUNDLE_CASK_SKIP": "orbstack",
                                      "HOMEBREW_BUNDLE_FILE": "/tmp/other"}, clear=False):
            env = profiles.brew_env()
            self.assertEqual({k: v for k, v in env.items() if k.startswith("HOMEBREW_BUNDLE_")},
                             {"HOMEBREW_BUNDLE_NO_UPGRADE": "1"})
            self.assertEqual(os.environ["HOMEBREW_BUNDLE_FORCE_INSTALL_CLEANUP"], "1")

    def test_config_file_cleanup_blocks_before_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "brew.env"
            config.write_text("HOMEBREW_BUNDLE_FORCE_INSTALL_CLEANUP=1\nHOMEBREW_BUNDLE_BREW_SKIP=git\n")
            plan = profiles.resolve(profiles.catalogue(), "personal", ["minimal"], [])
            with patch.object(profiles, "brew_config_paths", return_value=[config]), \
                    patch.object(profiles, "native_mac", return_value=True), patch.object(os, "geteuid", return_value=501), \
                    patch.object(profiles.subprocess, "run") as run, self.assertRaises(ValueError):
                profiles.install(plan, set())
            run.assert_not_called()
            self.assertIn("FORCE_INSTALL_CLEANUP=1", config.read_text())

    def test_inventory_uses_only_read_calls(self):
        result = subprocess.CompletedProcess([], 0, "git\n", "")
        with patch.object(profiles, "native_mac", return_value=True), patch.object(Path, "is_file", return_value=True), \
                patch.object(profiles.subprocess, "run", return_value=result) as run:
            profiles.brew_inventory()
        self.assertEqual([call.args[0][1:] for call in run.call_args_list],
                         [["list", "--formula", "--full-name"], ["list", "--cask", "--full-name"], ["tap"]])
        for call in run.call_args_list:
            self.assertEqual(call.kwargs["env"]["HOMEBREW_NO_AUTO_UPDATE"], "1")

    def test_explicit_install_passes_one_manifest_and_only_selected_runtime(self):
        plan = profiles.resolve(profiles.catalogue(), "personal", ["minimal"], ["go"])
        calls = []

        def run(args, **kwargs):
            calls.append(args)
            if args[1:3] == ["bundle", "install"]:
                manifest = Path(args[-1].split("=", 1)[1])
                self.assertEqual(manifest.read_text().count('brew "mise"'), 1)
                self.assertNotIn("rustup", manifest.read_text())
                self.assertIn("--no-upgrade", args)
                self.assertEqual(kwargs["env"]["HOMEBREW_NO_INSTALL_CLEANUP"], "1")
            return subprocess.CompletedProcess(args, 0)

        with patch.object(profiles, "native_mac", return_value=True), patch.object(os, "geteuid", return_value=501), \
                patch.object(profiles, "brew_inventory", return_value=set()), \
                patch.object(profiles.subprocess, "run", side_effect=run):
            profiles.install(plan, set())
        self.assertEqual(len(calls), 3)
        self.assertTrue(calls[0][-1].endswith("scripts/bootstrap.sh"))
        self.assertEqual(calls[-1][-2:], ["install", "go"])

    def test_skip_is_applied_to_manifest_and_provisioning(self):
        plan = profiles.resolve(profiles.catalogue(), "personal", ["fullstack"], [], skip=["atuin"])
        calls = []

        def run(args, **kwargs):
            calls.append(args)
            if args[1:3] == ["bundle", "install"]:
                manifest = Path(args[-1].split("=", 1)[1]).read_text()
                self.assertIn('brew "mise"', manifest)
                self.assertNotIn('brew "atuin"', manifest)
                self.assertIn('brew "uv"', manifest)
            return subprocess.CompletedProcess(args, 0)

        with patch.object(profiles, "native_mac", return_value=True), patch.object(os, "geteuid", return_value=501), \
                patch.object(profiles, "brew_inventory", return_value=set()), \
                patch.object(profiles.subprocess, "run", side_effect=run):
            profiles.install(plan, set())
        self.assertEqual(len(calls), 3)  # bundle install, then mise runtimes (mise is mandatory)
        self.assertTrue(calls[-1][1].endswith("native_runtimes.sh"))
        self.assertIn("node", calls[-1])

    def test_media_setup_runs_only_for_selected_setup_steps(self):
        for names, expected in ((["video"], ["video", "voice"]), (["minimal"], [])):
            plan = profiles.resolve(profiles.catalogue(), "personal", names, [])
            calls = []

            def run(args, **kwargs):
                calls.append(args)
                return subprocess.CompletedProcess(args, 0)

            with patch.object(profiles, "native_mac", return_value=True), patch.object(os, "geteuid", return_value=501), \
                    patch.object(profiles, "brew_inventory", return_value=set()), \
                    patch.object(profiles.subprocess, "run", side_effect=run):
                profiles.install(plan, set())
            media = [c for c in calls if c[1].endswith("media_setup.sh")]
            if expected:
                self.assertEqual(calls[-1], media[0])
                self.assertEqual(media[0][2:], expected)
            else:
                self.assertEqual(media, [])
        skipped = profiles.resolve(profiles.catalogue(), "personal", ["video"], [], skip=["uv"])
        self.assertEqual(skipped["setup"], ["video"])

    def test_minimal_install_does_not_call_runtime_script(self):
        plan = profiles.resolve(profiles.catalogue(), "personal", ["minimal"], [])
        with patch.object(profiles, "native_mac", return_value=True), patch.object(os, "geteuid", return_value=501), \
                patch.object(profiles, "brew_inventory", return_value=set()), patch.object(profiles.subprocess, "run") as run:
            profiles.install(plan, set())
        self.assertEqual(run.call_count, 2)

    def test_policy_blocks_before_any_install(self):
        plan = profiles.resolve(profiles.catalogue(), "work", ["minimal"], ["lima"])
        with patch.object(profiles, "native_mac", return_value=True), patch.object(os, "geteuid", return_value=501), \
                patch.object(profiles.subprocess, "run") as run, self.assertRaises(ValueError):
            profiles.install(plan, None)
        run.assert_not_called()

    def test_make_plan_does_not_execute_local_manifest_or_write_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            home = base / "home"
            home.mkdir()
            repo = base / "repo"
            (repo / "scripts").mkdir(parents=True)
            (repo / "brew").mkdir()
            shutil.copy(ROOT / "Makefile", repo / "Makefile")
            source = (ROOT / "scripts/profiles.py").read_text()
            # Static preview fixture; never invoke the runner's real Homebrew.
            source = source.replace('return platform.system() == "Darwin" and platform.machine() == "arm64"',
                                    "return False")
            (repo / "scripts/profiles.py").write_text(source)
            shutil.copy(ROOT / "brew/profiles.json", repo / "brew/profiles.json")
            shutil.copytree(ROOT / "stow", repo / "stow")
            before = list(home.iterdir())
            env = {**os.environ, "HOME": str(home)}
            result = subprocess.run(["make", "plan", "PROFILE=personal", "PROFILES=minimal", "CAPABILITIES="],
                                    cwd=repo, env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("brew:git", result.stdout)
            self.assertNotIn("cask:orbstack", result.stdout)
            self.assertEqual(list(home.iterdir()), before)
            default = subprocess.run(["make", "plan", "PROFILE=personal"], cwd=repo,
                                     env={**env, "PROFILES": "developer"},
                                     capture_output=True, text=True, timeout=30)
            self.assertEqual(default.returncode, 0, default.stderr)
            self.assertNotIn(profiles.SEYAL, default.stdout)
            self.assertIn("brew:neovim", default.stdout)
            for name in ("git", "git-delta", "zsh", "nvim", "starship", "atuin", "lazygit"):
                self.assertRegex(default.stdout, rf"\n  {name}\s+(will link|linked|stow not installed yet)")
            self.assertIn("reviewed fzf-git script", default.stdout)
            self.assertIn("the first time only", default.stdout)
            self.assertNotRegex(default.stdout, r"\n  ssh\s")
            self.assertEqual(list(home.iterdir()), before)
            skipped = subprocess.run(["make", "plan", "PROFILE=personal", "PROFILES=fullstack", "SKIP=atuin"],
                                     cwd=repo, env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(skipped.returncode, 0, skipped.stderr)
            self.assertNotIn("unknown brew:atuin", skipped.stdout)
            self.assertIn("Omitted package requests: brew:atuin", skipped.stdout)


if __name__ == "__main__":
    unittest.main()
