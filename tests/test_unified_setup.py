"""Unified setup: one selection model, resolved configuration, remembered choices, setup flow."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("profiles", ROOT / "scripts/profiles.py")
profiles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profiles)


def plan(selected="developer", capabilities="", machine="personal", skip="", configs="", installed=None,
         approved=False):
    return profiles.resolve(profiles.catalogue(), machine, selected.split(), capabilities.split(), approved,
                            "auto", "auto", skip.split(), configs.split(), installed)


class Home(unittest.TestCase):
    """An isolated HOME so a developer's real remembered selection never leaks in."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        patcher = patch.dict(os.environ, {"HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / ".config")})
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("PROFILE", "PROFILES", "CAPABILITIES", "SKIP", "CONFIGS", "ADD", "FRESH", "YES",
                     "DEV_TERMINAL", "DEV_EDITOR", "MACOS_SKIP", "MACOS_APPLY", "WORK_APPROVED"):
            os.environ.pop(name, None)


class CatalogueTests(unittest.TestCase):
    data = profiles.catalogue()

    def test_every_capability_is_in_exactly_one_category(self):
        listed = [name for items in self.data["categories"].values() for name in items]
        self.assertEqual(sorted(listed), sorted(set(listed)))
        self.assertEqual(set(listed), set(self.data["capabilities"]))

    def test_configs_are_real_stow_packages_with_known_requirements(self):
        known = {p for m in self.data["modules"].values() for f in ("packages", "personal", "work")
                 for p in m.get(f, [])}
        for name, entry in self.data["configs"].items():
            self.assertTrue((ROOT / "stow" / name).is_dir(), name)
            self.assertLessEqual(set(entry["requires"]), known, name)
            self.assertLessEqual(set(entry.get("needs", [])), set(self.data["configs"]), name)
            self.assertLessEqual(set(entry.get("modules", [])), set(self.data["modules"]), name)
            self.assertTrue(entry.get("modules") or entry.get("tools"), name)

    def test_foundation_components_can_each_be_excluded(self):
        base = plan()
        for token in self.data["foundation"]:
            excluded = plan(skip=token)
            self.assertNotEqual((excluded["packages"], excluded["configs"], excluded["macos"]),
                                (base["packages"], base["configs"], base["macos"]), token)

    def test_git_config_has_no_developer_tool_dependency(self):
        config = (ROOT / "stow/git/.gitconfig").read_text()
        self.assertNotIn("pager =", config)
        self.assertNotIn("editor =", config)
        self.assertIn("pager = delta", (ROOT / "stow/git-delta/.config/git-delta/delta.gitconfig").read_text())


class ResolutionTests(unittest.TestCase):
    def test_minimal_is_small_but_has_working_git_and_ssh_configuration(self):
        result = plan("minimal")
        self.assertEqual(set(result["packages"]), {"brew:git", "brew:jq", "brew:ripgrep", "brew:stow"})
        self.assertEqual(result["configs"], ["git", "ssh"])
        self.assertFalse(result["macos"])
        self.assertEqual(result["runtimes"], [])

    def test_developer_foundation_is_preselected_for_personal_and_work(self):
        personal = plan()
        self.assertTrue({"brew:mise", profiles.SEYAL, "brew:neovim"} <= set(personal["packages"]))
        self.assertTrue(personal["macos"])
        self.assertEqual(personal["configs"][:3], ["git", "ssh", "git-delta"])
        work = plan(machine="work")
        self.assertEqual(work["terminal"], "existing")
        self.assertNotIn(profiles.SEYAL, work["packages"])
        self.assertIn("zsh", work["configs"])

    def test_multiple_profiles_and_tools_combine_without_restriction(self):
        result = plan("web mobile cloud", "containers lima go", skip="android")
        self.assertTrue({"web", "mobile", "cloud", "developer"} <= set(result["profiles"]))
        self.assertTrue({"cask:orbstack", "brew:lima", "cask:flutter", "brew:awscli"} <= set(result["packages"]))
        self.assertIn("go", result["runtimes"])
        self.assertNotIn("cask:android-studio", result["packages"])

    def test_foundation_exclusions_remove_their_configuration(self):
        result = plan(skip="mise seyal shell git-ssh macos")
        self.assertFalse({"brew:mise", profiles.SEYAL, "brew:starship"} & set(result["packages"]))
        self.assertNotIn("zsh", result["configs"])
        self.assertNotIn("ssh", result["configs"])
        self.assertIn("git", result["configs"])  # still needed by git-delta
        self.assertFalse(result["macos"])
        self.assertEqual(result["terminal"], "existing")

    def test_configuration_follows_installed_tools_without_installing_them(self):
        installed = {"brew:stow", "brew:lazygit", "brew:git-delta", "brew:starship"}
        result = plan("minimal", installed=installed)
        self.assertEqual(result["configs"], ["git", "ssh", "git-delta", "starship", "lazygit"])
        self.assertNotIn("brew:lazygit", result["packages"])

    def test_configuration_missing_a_prerequisite_is_reported_not_half_applied(self):
        result = plan("minimal", installed={"brew:stow", "brew:lazygit"})
        self.assertNotIn("lazygit", result["configs"])
        self.assertTrue(any("lazygit" in note and "git-delta" in note for note in result["config_notes"]))

    def test_explicit_configuration_adds_its_dependencies(self):
        result = plan("minimal", configs="lazygit")
        self.assertEqual(result["configs"], ["git", "ssh", "git-delta", "lazygit"])
        self.assertTrue({"brew:lazygit", "brew:git-delta"} <= set(result["packages"]))

    def test_configuration_conflicts_in_selection_are_refused(self):
        for configs, skip in (("lazygit", "config:lazygit"), ("lazygit", "config:git-delta"),
                              ("lazygit", "git-delta"), ("nonsense", ""), ("", "config:nonsense")):
            with self.assertRaises(ValueError, msg=(configs, skip)):
                plan("minimal", configs=configs, skip=skip)

    def test_work_policy_is_unchanged_by_configuration_choices(self):
        self.assertTrue(plan("developer", "lima", machine="work")["blockers"])
        self.assertFalse(plan("developer", "lima", machine="work", approved=True)["blockers"])
        self.assertFalse(plan("minimal", configs="lazygit", machine="work")["blockers"])


class SelectionTests(Home):
    data = profiles.catalogue()

    def test_defaults_then_saved_then_variables(self):
        sel, inherited = profiles.build_selection(self.data, {})
        self.assertFalse(inherited)
        self.assertEqual((sel["profiles"], sel["machine"]), (["developer"], ""))
        sel.update(machine="personal", profiles=["web"], capabilities=["aws"])
        path = profiles.save_selection(sel)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertTrue(str(path).startswith(str(self.home)))
        again, inherited = profiles.build_selection(self.data, {"PROFILES": "backend", "CAPABILITIES": ""})
        self.assertTrue(inherited)
        self.assertEqual((again["machine"], again["profiles"], again["capabilities"]),
                         ("personal", ["backend"], ["aws"]))
        cleared, _ = profiles.build_selection(self.data, {"CAPABILITIES": "none"})
        self.assertEqual(cleared["capabilities"], [])
        fresh, inherited = profiles.build_selection(self.data, {"FRESH": "1"})
        self.assertEqual((fresh["machine"], inherited), ("", False))

    def test_add_extends_the_saved_selection_by_kind_and_lifts_exclusions(self):
        profiles.save_selection({**profiles.DEFAULTS, "machine": "personal", "skip": ["aws", "config:nvim"]})
        sel, _ = profiles.build_selection(self.data, {"ADD": "mobile aws nvim containers"})
        self.assertEqual(sel["profiles"], ["developer", "mobile"])
        self.assertEqual(sel["capabilities"], ["aws", "containers"])
        self.assertEqual(sel["configs"], ["nvim"])
        self.assertEqual(sel["skip"], [])
        with self.assertRaises(ValueError):
            profiles.build_selection(self.data, {"ADD": "bogus"})

    def test_saved_selection_never_holds_approval_and_bad_files_fail_clearly(self):
        path = profiles.save_selection({**profiles.DEFAULTS, "machine": "work"})
        self.assertNotIn("approv", path.read_text().lower())
        path.write_text('{"machine": "work", "WORK_APPROVED": "1"}')
        with self.assertRaises(ValueError):
            profiles.load_selection()
        path.write_text("not json")
        with self.assertRaises(ValueError):
            profiles.load_selection()

    def test_save_replaces_previous_content_without_leftovers(self):
        profiles.save_selection({**profiles.DEFAULTS, "machine": "personal"})
        path = profiles.save_selection({**profiles.DEFAULTS, "machine": "work", "profiles": ["minimal"]})
        self.assertEqual(json.loads(path.read_text())["machine"], "work")
        self.assertEqual(sorted(p.name for p in path.parent.iterdir()), ["selection.json"])


class ConfigurationRunTests(Home):
    def run_config(self, names, failing=()):
        calls = []

        def fake(cmd, **kwargs):
            package = kwargs.get("env", {}).get("PACKAGES")
            calls.append(package or Path(cmd[-1]).name)
            return MagicMock(returncode=1 if package in failing else 0)

        result = plan("developer")
        result["configs"] = names
        with patch.object(profiles, "stow_bin", return_value="/x/stow"), \
                patch.object(profiles.subprocess, "run", fake):
            try:
                profiles.run_configuration(result, None)
                error = None
            except ValueError as raised:
                error = str(raised)
        return calls, error

    def test_dependencies_first_and_one_conflict_does_not_block_unrelated_packages(self):
        calls, error = self.run_config(["git", "ssh", "git-delta", "zsh"], failing=("git",))
        self.assertEqual(calls[:3], ["git", "ssh", "zsh"])
        self.assertIn("git-delta", error)
        self.assertNotIn("zsh", error)
        self.assertIn("install_fzf_git.sh", calls[-1])

    def test_requires_stow_and_installed_prerequisites(self):
        result = plan("minimal", configs="lazygit")
        with patch.object(profiles, "stow_bin", return_value=None), self.assertRaises(ValueError):
            profiles.run_configuration(result, None)
        with patch.object(profiles, "stow_bin", return_value="/x/stow"), \
                self.assertRaisesRegex(ValueError, "make install"):
            profiles.run_configuration(result, {"brew:stow", "brew:git"})

    @unittest.skipUnless(shutil.which("stow"), "GNU Stow not installed")
    def test_real_stow_preserves_existing_files_and_is_repeatable(self):
        self.assertEqual(profiles.config_status("git"), "will link")
        (self.home / ".gitconfig").write_text("[user]\n\tname = Mine\n")
        before = (self.home / ".gitconfig").read_text()
        self.assertTrue(profiles.config_status("git").startswith("CONFLICT"))
        script = ROOT / "scripts/stow_dotfiles.sh"
        env = {**os.environ, "PACKAGES": "git"}
        self.assertNotEqual(subprocess.run(["bash", str(script)], env=env, capture_output=True).returncode, 0)
        self.assertEqual((self.home / ".gitconfig").read_text(), before)
        (self.home / ".gitconfig").rename(self.home / ".gitconfig.local")
        for _ in range(2):
            self.assertEqual(subprocess.run(["bash", str(script)], env=env, capture_output=True).returncode, 0)
        self.assertEqual(profiles.config_status("git"), "linked")
        name = subprocess.run(["git", "config", "user.name"], env=os.environ, capture_output=True,
                              text=True, cwd=self.home).stdout
        self.assertIn("Mine", name)


class SetupFlowTests(Home):
    def setUp(self):
        super().setUp()
        self.order = []
        self.data = profiles.catalogue()
        for name in ("install", "run_configuration", "identity_step", "macos_step"):
            patcher = patch.object(profiles, name, side_effect=lambda *a, _n=name, **k: self.order.append(_n))
            patcher.start()
            self.addCleanup(patcher.stop)
        for name, value in (("brew_inventory", None), ("describe", ([], []))):
            patcher = patch.object(profiles, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def interactive(self, answers):
        feed = iter(answers)
        shown = []
        return shown, patch("builtins.input", lambda prompt="": shown.append(prompt) or next(feed, ""))

    def test_noninteractive_order_and_remembered_selection(self):
        env = {"YES": "1", "PROFILE": "personal", "PROFILES": "web mobile", "CAPABILITIES": "aws"}
        with patch.dict(os.environ, env):
            profiles.setup(self.data, os.environ)
        self.assertEqual(self.order, ["install", "run_configuration", "identity_step", "macos_step"])
        saved = profiles.load_selection()
        self.assertEqual((saved["machine"], saved["profiles"], saved["capabilities"]),
                         ("personal", ["mobile", "web"], ["aws"]))

    def test_setup_requires_a_terminal_unless_explicitly_noninteractive(self):
        with patch.object(profiles.sys.stdin, "isatty", return_value=False), \
                self.assertRaisesRegex(ValueError, "interactive"):
            profiles.setup(self.data, {})
        self.assertEqual(self.order, [])

    def test_blocked_work_plan_changes_and_saves_nothing(self):
        env = {"YES": "1", "PROFILE": "work", "PROFILES": "developer", "CAPABILITIES": "lima"}
        with patch.dict(os.environ, env), self.assertRaisesRegex(ValueError, "blocker"):
            profiles.setup(self.data, os.environ)
        self.assertEqual(self.order, [])
        self.assertFalse(profiles.selection_path().exists())

    def test_interrupted_install_keeps_the_selection_and_reruns_are_repeatable(self):
        env = {"YES": "1", "PROFILE": "personal", "PROFILES": "backend"}
        with patch.dict(os.environ, env), patch.object(profiles, "install", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                profiles.setup(self.data, os.environ)
        self.assertEqual(profiles.load_selection()["profiles"], ["backend"])
        with patch.dict(os.environ, {"YES": "1"}):  # everything else is remembered
            profiles.setup(self.data, os.environ)
            profiles.setup(self.data, os.environ)
        self.assertEqual(self.order.count("run_configuration"), 2)
        self.assertEqual(profiles.load_selection()["profiles"], ["backend"])

    def test_interactive_choices_are_grouped_resolved_and_confirmed(self):
        categories = len(self.data["categories"])
        answers = ["work", "web backend", "mise macos", "-node"] + [""] * (categories - 1) + ["-nvim lazygit", "y"]
        shown, patched = self.interactive(answers)
        with patch.object(profiles.sys.stdin, "isatty", return_value=True), patched:
            profiles.setup(self.data, {})
        saved = profiles.load_selection()
        self.assertEqual((saved["machine"], saved["profiles"]), ("work", ["backend", "web"]))
        self.assertEqual(saved["skip"], ["config:nvim", "macos", "mise", "node"])
        self.assertEqual(saved["configs"], ["lazygit"])
        self.assertEqual(sum("Add NAME" in prompt for prompt in shown), categories + 1)
        self.assertEqual(self.order[0], "install")

    def test_declining_the_plan_changes_nothing(self):
        answers = ["personal"] + [""] * (2 + len(self.data["categories"]) + 1) + ["n"]
        _, patched = self.interactive(answers)
        with patch.object(profiles.sys.stdin, "isatty", return_value=True), patched:
            profiles.setup(self.data, {})
        self.assertEqual(self.order, [])
        self.assertFalse(profiles.selection_path().exists())


class MacosConsentTests(Home):
    def test_preview_always_and_apply_only_with_consent(self):
        sel = {**profiles.DEFAULTS, "machine": "personal"}
        runs = []

        def fake(cmd, **kwargs):
            runs.append(cmd[2:])
            return MagicMock(returncode=0)

        with patch.object(profiles, "native_mac", return_value=True), patch.object(profiles.subprocess, "run", fake):
            profiles.macos_step(plan(), sel, interactive=False)
            self.assertEqual(runs, [["--plan"]])
            runs.clear()
            with patch.dict(os.environ, {"MACOS_APPLY": "1"}):
                profiles.macos_step(plan(), sel, interactive=False)
            self.assertEqual(runs, [["--plan"], []])
            runs.clear()
            with patch("builtins.input", return_value="n"):
                profiles.macos_step(plan(), sel, interactive=True)
            self.assertEqual(runs, [["--plan"]])
            runs.clear()
            profiles.macos_step(plan("minimal"), sel, interactive=True)
            profiles.macos_step(plan(skip="macos"), sel, interactive=True)
            self.assertEqual(runs, [])


class UpdateTests(Home):
    def run_update(self, outdated, installed, **env):
        calls = []

        def fake(cmd, **kwargs):
            calls.append(cmd[1:])
            stdout = outdated if cmd[1] == "outdated" and "--formula" in cmd else ""
            return MagicMock(returncode=0, stdout=stdout)

        with patch.object(profiles, "native_mac", return_value=True), \
                patch.object(profiles.Path, "is_file", return_value=True), \
                patch.object(profiles.subprocess, "run", fake), patch.dict(os.environ, env):
            profiles.update(plan("minimal"), installed)
        return calls

    def test_only_selected_installed_outdated_packages_are_upgraded(self):
        installed = {"brew:git", "brew:jq", "brew:ripgrep", "brew:stow"}
        calls = self.run_update("git jq unrelated-tool\n", installed, YES="1")
        self.assertIn(["upgrade", "--formula", "git", "jq"], calls)
        self.assertFalse(any("unrelated-tool" in call for call in calls))

    def test_nothing_is_upgraded_without_confirmation(self):
        with patch.object(profiles.sys.stdin, "isatty", return_value=False):
            calls = self.run_update("git\n", {"brew:git"})
        self.assertFalse(any(call[0] == "upgrade" for call in calls))


class VerifyTests(Home):
    def verdict(self, described, check=0):
        installed = {"brew:git", "brew:jq", "brew:ripgrep", "brew:stow"}
        with patch.object(profiles.subprocess, "run", return_value=MagicMock(returncode=check)), \
                patch.object(profiles, "describe", return_value=described):
            return profiles.verify(plan("minimal"), installed)

    def test_verify_covers_packages_configuration_and_identity(self):
        self.assertEqual(self.verdict(([], [])), 0)
        self.assertEqual(self.verdict(([], ["git"])), 1)
        self.assertEqual(self.verdict((["brew:jq"], [])), 1)
        self.assertEqual(self.verdict(([], []), check=1), 1)


class MakeInterfaceTests(Home):
    def make(self, *args):
        return subprocess.run(["make", *args], cwd=ROOT, env=os.environ, capture_output=True,
                              text=True, timeout=60, stdin=subprocess.DEVNULL)

    def test_make_plan_uses_saved_selection_and_variables_override_it(self):
        profiles.save_selection({**profiles.DEFAULTS, "machine": "personal", "profiles": ["minimal"]})
        saved = self.make("plan")
        self.assertEqual(saved.returncode, 0, saved.stderr)
        self.assertIn("remembered selection", saved.stdout)
        self.assertNotIn("brew:mise", saved.stdout)
        self.assertIn("brew:mise", self.make("plan", "PROFILES=developer").stdout)
        fresh = self.make("plan", "FRESH=1")
        self.assertNotEqual(fresh.returncode, 0)
        self.assertIn("PROFILE=personal", fresh.stderr)

    def test_make_setup_without_terminal_explains_automation_and_changes_nothing(self):
        result = self.make("setup", "PROFILE=personal")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("YES=1", result.stderr)
        self.assertFalse(profiles.selection_path().exists())

    def test_noninteractive_setup_stops_before_applying_when_not_a_native_mac(self):
        if profiles.native_mac():
            self.skipTest("would apply to this Mac")
        result = self.make("setup", "YES=1", "PROFILE=personal", "PROFILES=minimal")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("native Apple Silicon", result.stderr)
        self.assertEqual(profiles.load_selection()["profiles"], ["minimal"])
        self.assertFalse((self.home / ".gitconfig").exists())

    def test_help_and_profiles_describe_the_workflow(self):
        helped = self.make("help").stdout
        for command in ("make setup", "make configure", "make verify", "make plan"):
            self.assertIn(command, helped)
        listing = self.make("profiles").stdout
        for text in ("Languages and runtimes", "Foundation", "selection.json"):
            self.assertIn(text, listing)


if __name__ == "__main__":
    unittest.main()
