"""Selective setup tests; no real package manager, apps, accounts or VMs."""
import importlib.util
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("profiles", ROOT / "scripts/profiles.py")
profiles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profiles)


class ResolverTests(unittest.TestCase):
    def plan(self, selected="minimal", capabilities="", machine="personal", approved=False,
             terminal="auto", editor="auto", skip=""):
        return profiles.resolve(profiles.catalogue(), machine, selected.split(), capabilities.split(), approved, terminal, editor, skip.split())

    def test_minimal_has_no_gui_agents_or_runtimes(self):
        plan = self.plan()
        self.assertEqual(set(plan["packages"]), {"brew:git", "brew:jq", "brew:ripgrep", "brew:stow"})
        self.assertEqual(plan["runtimes"], [])
        self.assertEqual(plan["blockers"], [])

    def test_developer_personas_inherit_terminal_editor_and_daily_tools(self):
        for selected in ("developer", "web", "backend", "fullstack", "mobile",
                         "systems", "cloud", "devops", "data"):
            plan = self.plan(selected)
            self.assertIn("developer", plan["profiles"])
            self.assertIn(profiles.SEYAL, plan["packages"])
            self.assertIn("brew:neovim", plan["packages"])
            for package in ("brew:fzf", "brew:fzf-tab", "brew:zsh-you-should-use",
                            "brew:zsh-syntax-highlighting", "brew:starship", "brew:atuin"):
                self.assertIn(package, plan["packages"])
            self.assertNotIn("cask:orbstack", plan["packages"])
            self.assertNotIn("brew:lima", plan["packages"])
            self.assertNotIn("cask:codex", plan["packages"])
            self.assertFalse(plan["blockers"], selected)

    def test_terminal_editor_choices_replace_defaults_not_accumulate(self):
        plan = self.plan("web", terminal="existing", editor="vscode")
        self.assertNotIn(profiles.SEYAL, plan["packages"])
        self.assertNotIn("tap:seyal-org/tap", plan["packages"])
        self.assertNotIn("brew:neovim", plan["packages"])
        self.assertIn("cask:visual-studio-code", plan["packages"])
        existing = self.plan("developer", terminal="existing", editor="existing")
        self.assertEqual([p for p in existing["packages"] if p.startswith("cask:")],
                         ["cask:font-jetbrains-mono-nerd-font"])
        self.assertNotIn("brew:neovim", existing["packages"])

    def test_work_default_keeps_approved_existing_terminal(self):
        plan = self.plan("developer", machine="work")
        self.assertEqual(plan["terminal"], "existing")
        self.assertIn("brew:neovim", plan["packages"])
        self.assertFalse(plan["blockers"])
        self.assertNotIn(profiles.SEYAL, plan["packages"])
        self.assertTrue(self.plan("developer", machine="work", terminal="seyal")["blockers"])
        self.assertFalse(self.plan("developer", machine="work", terminal="seyal", approved=True)["blockers"])

    def test_backend_and_fullstack_have_complete_recommended_defaults(self):
        backend = self.plan("backend")
        self.assertFalse(backend["blockers"])
        self.assertEqual(backend["runtimes"], ["python"])
        self.assertTrue({"brew:uv", "brew:xh", "brew:libpq"} <= set(backend["packages"]))
        fullstack = self.plan("fullstack")
        self.assertEqual(fullstack["runtimes"], ["node", "python"])
        self.assertIn("brew:libpq", fullstack["packages"])
        self.assertFalse(fullstack["blockers"])
        self.assertEqual(self.plan("fullstack", "go")["runtimes"], ["node", "go"])
        self.assertEqual(self.plan("backend data", "go")["runtimes"], ["go", "python"])
        # Unrelated add-ons do not disable recommended language choices.
        self.assertEqual(self.plan("backend", "lima")["runtimes"], ["python"])

    def test_cloud_provider_recommendation_and_explicit_override(self):
        self.assertIn("brew:awscli", self.plan("cloud")["packages"])
        explicit = self.plan("cloud", "azure gcp")
        self.assertNotIn("brew:awscli", explicit["packages"])
        self.assertTrue({"cask:azure-cli", "cask:gcloud-cli", "brew:opentofu", "brew:yq"} <= set(explicit["packages"]))

    def test_devops_has_shell_quality_tools(self):
        self.assertTrue({"brew:kubernetes-cli", "brew:helm", "brew:yq", "brew:shellcheck", "brew:shfmt"}
                        <= set(self.plan("devops")["packages"]))

    def test_composition_and_order_are_deterministic(self):
        first = self.plan("systems fullstack data", "node go rust")
        second = self.plan("data fullstack systems systems", "rust node go node")
        self.assertEqual(first, second)
        self.assertEqual(first["runtimes"], ["rust", "node", "go", "python"])
        self.assertEqual(first["packages"].count("brew:mise"), 1)
        self.assertEqual(first["packages"].count("brew:git"), 1)
        self.assertNotIn("cask:orbstack", first["packages"])
        self.assertNotIn("cask:visual-studio-code", first["packages"])

    def test_backend_can_select_one_runtime(self):
        plan = self.plan("backend", "go")
        self.assertEqual(plan["runtimes"], ["go"])
        self.assertNotIn("brew:rustup", plan["packages"])
        self.assertNotIn("brew:uv", plan["packages"])

    def test_all_catalogue_profiles_and_capabilities_resolve(self):
        data = profiles.catalogue()
        for name in data["profiles"]:
            self.assertFalse(self.plan(name)["blockers"], name)
        for name in data["capabilities"]:
            self.plan(capabilities=name)

    def test_mobile_recommends_complete_platform_stack_but_allows_override(self):
        default = self.plan("mobile")
        self.assertFalse(default["blockers"])
        self.assertTrue({"ios", "android", "flutter"} <= default["modules"])
        self.assertTrue({"cask:flutter", "cask:android-studio"} <= set(default["packages"]))
        self.assertTrue(any("Xcode" in step for step in default["manual"]))
        self.assertEqual(self.plan("mobile", "lima")["recommended"], default["recommended"])
        ios = self.plan("mobile", "ios")
        self.assertFalse(ios["blockers"])
        self.assertNotIn("cask:android-studio", ios["packages"])
        self.assertNotIn("cask:flutter", ios["packages"])
        self.assertIn(profiles.SEYAL, ios["packages"])
        android = self.plan("mobile", "android")
        self.assertIn("cask:android-studio", android["packages"])
        self.assertNotIn("cask:flutter", android["packages"])
        self.assertEqual(self.plan("mobile", "flutter")["modules"] & {"ios", "android", "flutter"}, {"flutter"})

    def test_work_policy_separates_sensitive_choices(self):
        plan = self.plan("cloud", "containers lima ai", machine="work")
        self.assertTrue(plan["blockers"])
        self.assertIn("brew:hashicorp/tap/terraform", plan["packages"])
        self.assertNotIn("brew:opentofu", plan["packages"])
        self.assertNotIn("cask:orbstack", plan["packages"])
        self.assertIn("brew:colima", plan["packages"])
        self.assertFalse(self.plan("cloud", "containers lima ai", "work", True)["blockers"])
        self.assertIn("brew:opentofu", self.plan("cloud")["packages"])

    def test_mac_mini_service_host_is_small(self):
        plan = self.plan(capabilities="containers")
        self.assertEqual(set(plan["packages"]), {"brew:git", "brew:jq", "brew:ripgrep", "brew:stow", "cask:orbstack"})
        self.assertEqual(plan["runtimes"], [])

    def test_unknown_and_conflicting_selections_fail(self):
        for selected, capabilities, machine in (("bogus", "", "personal"), ("minimal", "bad", "personal"),
                                                 ("minimal", "", ""), ("minimal", "containers container-client", "personal"),
                                                 ("minimal web", "", "personal")):
            with self.assertRaises(ValueError):
                self.plan(selected, capabilities, machine)

    def test_skip_applies_after_composition_and_to_config_guidance(self):
        plan = self.plan("fullstack systems mobile", skip="atuin starship python ios cask:android-studio")
        self.assertEqual(plan["runtimes"], ["rust", "node"])
        self.assertEqual(plan["skipped_runtimes"], ["python"])
        self.assertTrue({"brew:mise", "brew:rustup", "cask:flutter"} <= set(plan["packages"]))
        self.assertFalse({"brew:atuin", "brew:starship", "brew:uv", "cask:android-studio"} & set(plan["packages"]))
        self.assertFalse(any("Xcode" in step or "Android Studio" in step for step in plan["manual"]))
        self.assertEqual(profiles.dock_apps(plan), ["seyal"])
        self.assertEqual(plan["configs"], ["git", "ssh", "git-delta", "zsh", "nvim", "lazygit"])
        self.assertEqual(profiles.config_steps(plan)[1:], ["install the reviewed fzf-git script (only with a Zsh login shell)"])

    def test_skip_manager_excludes_managed_runtimes_and_retains_unrelated_tools(self):
        plan = self.plan("fullstack systems", "go", skip="mise")
        self.assertEqual(plan["runtimes"], ["rust"])
        self.assertEqual(plan["skipped_runtimes"], ["go", "node"])
        self.assertNotIn("brew:mise", plan["packages"])
        self.assertEqual(self.plan("fullstack", skip="mise")["runtimes"], [])
        self.assertIn("brew:uv", self.plan("fullstack", skip="mise")["packages"])
        self.assertEqual(self.plan("systems", skip="rustup")["runtimes"], [])

    def test_skip_respects_editor_terminal_and_config_dependencies(self):
        plan = self.plan("developer", skip="neovim cask:seyal-org/tap/seyal fzf-git")
        self.assertEqual((plan["terminal"], plan["editor"]), ("existing", "existing"))
        self.assertNotIn("tap:seyal-org/tap", plan["packages"])
        self.assertEqual(plan["configs"], ["git", "ssh", "git-delta", "zsh", "starship", "atuin", "lazygit"])
        self.assertEqual(profiles.dock_apps(plan), ["existing"])
        no_delta = self.plan("developer", skip="git-delta")
        self.assertEqual(no_delta["configs"], ["git", "ssh", "zsh", "nvim", "starship", "atuin"])
        self.assertTrue(any("lazygit" in n for n in no_delta["config_notes"]))
        with self.assertRaises(ValueError):
            self.plan("developer", skip="stow")
        every = " ".join(f"config:{name}" for name in profiles.catalogue()["configs"])
        self.assertEqual(self.plan("developer", skip=every)["configs"], [])
        self.assertFalse(profiles.config_steps(self.plan("developer", skip="fzf"))[1:])

    def test_skip_filters_sensitive_choices_without_bypassing_other_work_policy(self):
        plan = self.plan("cloud", "lima ai", machine="work", skip="iac ai")
        self.assertTrue(plan["blockers"])
        self.assertIn("lima", plan["blockers"][0])
        self.assertNotIn("iac", plan["blockers"][0])
        self.assertNotIn("cask:codex", plan["packages"])
        self.assertFalse(self.plan("cloud", "lima ai", machine="work", skip="iac ai lima")["blockers"])
        with self.assertRaises(ValueError):
            self.plan("developer", skip="tap:seyal-org/tap")
        with self.assertRaises(ValueError):
            self.plan("developer", skip="starrship")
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
            self.assertTrue(profiles.engine_conflicts(self.plan(capabilities="containers"), {"brew:colima"}))
            self.assertTrue(profiles.engine_conflicts(self.plan(capabilities="containers"), {"brew:docker"}))
            self.assertFalse(profiles.engine_conflicts(self.plan(capabilities="containers"), {"cask:orbstack"}))
            self.assertTrue(profiles.engine_conflicts(self.plan(capabilities="container-client"), {"cask:orbstack"}))
            self.assertFalse(profiles.engine_conflicts(self.plan(), {"brew:colima"}))

    def test_shared_legacy_declarations_still_match(self):
        # Catalogue intentionally selects a subset of legacy declarations, not arbitrary Ruby.
        mapping = {
            "minimal": ("", ("shell",)),
            "developer": ("", ("host", "shell", "dev")),
            "systems": ("", ("host", "shell", "dev")),
            "devops": ("", ("host", "shell", "dev")),
            "minimal:containers": ("containers", ("shell", "personal")),
            "minimal:lima": ("lima", ("shell", "vm")),
            "minimal:utm": ("utm", ("shell", "utm")),
            "minimal:seyal": ("seyal", ("shell", "host")),
        }
        for key, (capability, manifests) in mapping.items():
            result = self.plan(key.split(":")[0], capability)
            lines = {line.split(" #", 1)[0].strip() for manifest in manifests
                     for line in (ROOT / "brew" / f"Brewfile.{manifest}").read_text().splitlines()}
            for package in result["packages"]:
                self.assertIn(profiles.package_line(package), lines, (key, package))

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
        plan = profiles.resolve(profiles.catalogue(), "personal", ["backend"], ["go"])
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
        self.assertEqual(calls[0][-1], "--prerequisites-only")
        self.assertEqual(calls[-1][-2:], ["install", "go"])

    def test_skip_is_applied_to_manifest_and_provisioning(self):
        plan = profiles.resolve(profiles.catalogue(), "personal", ["fullstack"], [], skip=["mise", "atuin"])
        calls = []

        def run(args, **kwargs):
            calls.append(args)
            if args[1:3] == ["bundle", "install"]:
                manifest = Path(args[-1].split("=", 1)[1]).read_text()
                self.assertNotIn('brew "mise"', manifest)
                self.assertNotIn('brew "atuin"', manifest)
                self.assertIn('brew "uv"', manifest)
            return subprocess.CompletedProcess(args, 0)

        with patch.object(profiles, "native_mac", return_value=True), patch.object(os, "geteuid", return_value=501), \
                patch.object(profiles, "brew_inventory", return_value=set()), \
                patch.object(profiles.subprocess, "run", side_effect=run):
            profiles.install(plan, set())
        self.assertEqual(len(calls), 2)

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
            local = repo / "brew/Brewfile.local"
            local.write_text('raise "local manifest must not run"\n')
            before = list(home.iterdir())
            env = {**os.environ, "HOME": str(home)}
            result = subprocess.run(["make", "plan", "PROFILE=personal", "PROFILES=minimal", "CAPABILITIES="],
                                    cwd=repo, env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("brew:git", result.stdout)
            self.assertNotIn("cask:orbstack", result.stdout)
            self.assertEqual(list(home.iterdir()), before)
            self.assertEqual(local.read_text(), 'raise "local manifest must not run"\n')
            default = subprocess.run(["make", "plan", "PROFILE=personal"], cwd=repo,
                                     env={**env, "PROFILES": "developer", "DEV_TERMINAL": "auto", "DEV_EDITOR": "auto"},
                                     capture_output=True, text=True, timeout=30)
            self.assertEqual(default.returncode, 0, default.stderr)
            self.assertIn(profiles.SEYAL, default.stdout)
            self.assertIn("brew:neovim", default.stdout)
            for name in ("git", "ssh", "git-delta", "zsh", "nvim", "starship", "atuin", "lazygit"):
                self.assertRegex(default.stdout, rf"\n  {name}\s+(will link|linked|stow not installed yet)")
            self.assertIn("reviewed fzf-git script", default.stdout)
            self.assertIn("applied only after explicit consent", default.stdout)
            self.assertEqual(list(home.iterdir()), before)
            skipped = subprocess.run(["make", "plan", "PROFILE=personal", "PROFILES=fullstack", "SKIP=atuin mise"],
                                     cwd=repo, env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(skipped.returncode, 0, skipped.stderr)
            self.assertNotIn("unknown brew:atuin", skipped.stdout)
            self.assertNotIn("unknown brew:mise", skipped.stdout)
            self.assertIn("Omitted package requests: brew:atuin, brew:mise", skipped.stdout)
            self.assertIn("Runtime provisioning skipped: node, python", skipped.stdout)
            legacy = subprocess.run(["make", "-n", "dev", "SKIP=mise"], cwd=repo, env=env,
                                    capture_output=True, text=True, timeout=30)
            self.assertNotEqual(legacy.returncode, 0)
            self.assertIn("SKIP is supported by", legacy.stderr)


if __name__ == "__main__":
    unittest.main()
