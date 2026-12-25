"""Unified setup: one selection model, resolved configuration, remembered choices, setup flow."""
import contextlib
import importlib.util
import io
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


def plan(selected="developer", tools="", machine="personal", skip="", configs="", installed=None,
         approved=False, detect=False):
    return profiles.resolve(profiles.catalogue(), machine, selected.split(), tools.split(), approved,
                            skip.split(), configs.split(), installed, detect)


class Home(unittest.TestCase):
    """An isolated HOME so a developer's real remembered selection never leaks in."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        patcher = patch.dict(os.environ, {"HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / ".config")})
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ["PLAIN_PROMPTS"] = "1"  # never open curses, even when the test run has a terminal
        for name in ("PROFILE", "PROFILES", "SKIP", "CONFIGS", "ADD", "FRESH", "YES",
                     "TOOLS", "CAPABILITIES", "MACOS_SKIP", "MACOS_APPLY", "WORK_APPROVED", "XDG_STATE_HOME"):
            os.environ.pop(name, None)


class CatalogueTests(unittest.TestCase):
    data = profiles.catalogue()

    def test_every_tool_in_a_category_exists_once_and_is_not_internal(self):
        listed = [name for items in self.data["categories"].values() for name in items]
        self.assertEqual(sorted(listed), sorted(set(listed)))
        self.assertLessEqual(set(listed), set(self.data["modules"]))
        self.assertFalse(set(listed) & {"base", "git-ssh", "developer-tools"})

    def test_configs_are_real_stow_packages_with_known_requirements(self):
        known = {p for m in self.data["modules"].values() for f in ("packages", "personal", "work")
                 for p in m.get(f, [])}
        for name, entry in self.data["configs"].items():
            self.assertTrue((ROOT / "stow" / name).is_dir(), name)
            self.assertLessEqual(set(profiles.requires(entry)) - {"brew:stow"}, known, name)
            self.assertLessEqual(set(entry.get("needs", [])), set(self.data["configs"]), name)
            self.assertLessEqual(set(entry.get("modules", [])), set(self.data["modules"]), name)
            self.assertTrue(entry.get("modules") or entry.get("tools") or name == "ssh", name)  # ssh is opt-in

    def test_every_module_is_reachable_by_a_category_or_profile(self):
        listed = {name for items in self.data["categories"].values() for name in items}
        presets = {t for e in self.data["profiles"].values() for t in e.get("tools", [])}
        for module in self.data["modules"]:
            self.assertIn(module, listed | presets | {"base"}, module)

    def test_tap_with_a_custom_url_is_rendered_for_homebrew(self):
        self.assertEqual(profiles.package_line("tap:mahboobmonnamd/lock-my-keyboard"),
                         'tap "mahboobmonnamd/lock-my-keyboard", "https://github.com/mahboobmonnamd/lock-my-keyboard"')

    def test_foundation_components_can_each_be_excluded(self):
        base = plan()
        for token in self.data["foundation"]:
            if token in profiles.FOUNDATION_MANDATORY:
                with self.assertRaises(ValueError, msg=token):
                    plan(skip=token)
                continue
            excluded = plan(skip=token)
            self.assertNotEqual((excluded["packages"], excluded["configs"], excluded["macos"]),
                                (base["packages"], base["configs"], base["macos"]), token)

    def test_git_config_has_no_developer_tool_dependency(self):
        config = (ROOT / "stow/git/.gitconfig").read_text()
        self.assertNotIn("pager =", config)
        self.assertNotIn("editor =", config)
        self.assertIn("pager = delta", (ROOT / "stow/git-delta/.config/git-delta/delta.gitconfig").read_text())


class ResolutionTests(unittest.TestCase):
    def test_minimal_is_small_but_has_working_git_configuration_and_ssh_is_opt_in(self):
        result = plan("minimal")
        self.assertEqual(set(result["packages"]), {"brew:git", "brew:jq", "brew:ripgrep", "brew:stow"})
        self.assertEqual(result["configs"], ["git"])
        self.assertEqual(plan("minimal", configs="ssh")["configs"], ["git", "ssh"])
        self.assertFalse(result["macos"])
        self.assertEqual(result["runtimes"], [])

    def test_developer_foundation_is_preselected_for_personal_and_work(self):
        personal = plan()
        self.assertTrue({"brew:mise", "brew:neovim"} <= set(personal["packages"]))
        self.assertNotIn(profiles.SEYAL, personal["packages"])
        self.assertIn(profiles.SEYAL, plan(tools="seyal")["packages"])
        self.assertTrue(personal["macos"])
        self.assertEqual(personal["configs"][:2], ["git", "git-delta"])
        work = plan(machine="work")
        self.assertNotIn(profiles.SEYAL, work["packages"])
        self.assertIn("zsh", work["configs"])

    def test_multiple_profiles_and_tools_combine_without_restriction(self):
        result = plan("web mobile cloud", "containers lima go", skip="android")
        self.assertTrue({"web", "mobile", "cloud", "developer"} <= set(result["profiles"]))
        self.assertTrue({"cask:orbstack", "brew:lima", "brew:awscli"} <= set(result["packages"]))
        self.assertIn("go", result["runtimes"])
        self.assertIn("flutter", result["runtimes"])
        self.assertNotIn("cask:android-studio", result["packages"])

    def test_foundation_exclusions_are_respected_by_configuration_and_dependents(self):
        result = plan(skip="seyal git-ssh macos")
        self.assertFalse({profiles.SEYAL} & set(result["packages"]))
        for name in ("git", "ssh", "git-delta", "lazygit"):
            self.assertNotIn(name, result["configs"])
        self.assertTrue(any("git-delta" in n and "config:git" in n for n in result["config_notes"]))
        self.assertFalse(result["macos"])

    def test_minimal_ignores_installed_tools_unless_detection_is_requested(self):
        installed = {"brew:stow", "brew:lazygit", "brew:git-delta", "brew:starship"}
        self.assertEqual(plan("minimal", installed=installed)["configs"], ["git"])
        detected = plan("minimal", installed=installed, detect=True)
        self.assertEqual(detected["configs"], ["git", "git-delta", "starship", "lazygit"])
        self.assertNotIn("brew:lazygit", detected["packages"])
        self.assertEqual(plan("minimal", installed=installed, detect=True, skip="config:starship")["configs"],
                         ["git", "git-delta", "lazygit"])

    def test_tool_exclusions_beat_installed_tool_detection(self):
        installed = {"brew:stow", "brew:atuin", "brew:starship", "brew:lazygit", "brew:git-delta"}
        result = plan("minimal", installed=installed, detect=True, skip="atuin")
        self.assertEqual(result["configs"], ["git", "git-delta", "starship", "lazygit"])
        # Excluding a tool a configuration needs excludes that configuration too.
        result = plan("minimal", installed=installed, detect=True, skip="git-delta")
        self.assertEqual(result["configs"], ["git", "starship", "atuin"])
        # The same holds when the tool is already installed and the selection plans it.
        self.assertNotIn("atuin", plan("developer", installed=installed, skip="atuin")["configs"])

    def test_minimal_exclusions_apply_to_git_and_ssh_configuration(self):
        self.assertEqual(plan("minimal", skip="config:ssh")["configs"], ["git"])
        self.assertEqual(plan("minimal", skip="git-ssh")["configs"], [])

    def test_configuration_missing_a_prerequisite_is_reported_not_half_applied(self):
        result = plan("minimal", installed={"brew:stow", "brew:lazygit"}, detect=True)
        self.assertNotIn("lazygit", result["configs"])
        self.assertTrue(any("lazygit" in note and "git-delta" in note for note in result["config_notes"]))

    def test_explicit_configuration_adds_its_dependencies(self):
        result = plan("minimal", configs="lazygit")
        self.assertEqual(result["configs"], ["git", "git-delta", "lazygit"])
        self.assertTrue({"brew:lazygit", "brew:git-delta"} <= set(result["packages"]))

    def test_configuration_conflicts_in_selection_are_refused(self):
        for configs, skip in (("lazygit", "config:lazygit"), ("lazygit", "config:git-delta"),
                              ("lazygit", "git-delta"), ("nonsense", ""), ("", "config:nonsense")):
            with self.assertRaises(ValueError, msg=(configs, skip)):
                plan("minimal", configs=configs, skip=skip)

    def test_desktop_applications_need_employer_approval_on_a_work_mac(self):
        for capability in ("bitwarden", "brave", "obsidian", "loop", "claude-desktop", "chatgpt", "finicky"):
            self.assertTrue(plan("minimal", capability, machine="work")["blockers"], capability)
            self.assertFalse(plan("minimal", capability, machine="work", approved=True)["blockers"], capability)
            self.assertFalse(plan("minimal", capability)["blockers"], capability)
        self.assertEqual(plan("minimal", "finicky")["configs"], ["git", "finicky"])

    def test_macos_floor_blocks_an_unsupported_system(self):
        with patch.object(profiles, "native_mac", return_value=True), \
                patch.object(profiles.platform, "mac_ver", return_value=("15.1", ("", "", ""), "")):
            self.assertTrue(plan("minimal", "lock-my-keyboard")["blockers"])
        with patch.object(profiles, "native_mac", return_value=True), \
                patch.object(profiles.platform, "mac_ver", return_value=("26.0", ("", "", ""), "")):
            self.assertFalse(plan("minimal", "lock-my-keyboard")["blockers"])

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
        sel.update(machine="personal", profiles=["web"], tools=["aws"])
        path = profiles.save_selection(sel)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertTrue(str(path).startswith(str(self.home)))
        again, inherited = profiles.build_selection(self.data, {"PROFILES": "backend", "TOOLS": ""})
        self.assertTrue(inherited)
        self.assertEqual((again["machine"], again["profiles"], again["tools"]),
                         ("personal", ["backend"], ["aws"]))
        cleared, _ = profiles.build_selection(self.data, {"TOOLS": "none"})
        self.assertEqual(cleared["tools"], [])
        fresh, inherited = profiles.build_selection(self.data, {"FRESH": "1"})
        self.assertEqual((fresh["machine"], inherited), ("", False))

    def test_add_extends_the_saved_selection_by_kind_and_lifts_exclusions(self):
        profiles.save_selection({**profiles.DEFAULTS, "machine": "personal", "skip": ["aws", "config:nvim"]})
        sel, _ = profiles.build_selection(self.data, {"ADD": "mobile aws nvim containers"})
        self.assertEqual(sel["profiles"], ["developer", "mobile"])
        self.assertEqual(sel["tools"], ["aws", "containers"])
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

    def test_old_saved_skip_of_foundation_is_dropped_but_explicit_skip_is_refused(self):
        profiles.save_selection({**profiles.DEFAULTS, "machine": "personal", "skip": ["mise", "shell", "aws"]})
        sel, _ = profiles.build_selection(self.data, {})
        self.assertEqual(sel["skip"], ["aws"])
        plan_from = profiles.plan_from(self.data, sel)
        self.assertIn("brew:mise", plan_from["packages"])
        with self.assertRaisesRegex(ValueError, "mandatory foundation"):
            profiles.plan_from(self.data, profiles.build_selection(self.data, {"SKIP": "mise"})[0])

    def test_skipping_the_package_that_supplies_mise_is_refused_on_developer_profiles(self):
        with self.assertRaisesRegex(ValueError, "mandatory foundation"):
            plan(skip="developer-tools")
        self.assertIn("brew:ripgrep", plan("minimal", skip="developer-tools")["packages"])

    def test_mandatory_foundation_is_not_an_optional_tool_row(self):
        for names in self.data["categories"].values():
            self.assertFalse(set(names) & set(profiles.FOUNDATION_MANDATORY))

    def test_cancelling_a_checklist_reports_and_exits_130(self):
        with patch.object(profiles, "setup", side_effect=KeyboardInterrupt), \
                patch.object(profiles.sys, "argv", ["profiles.py", "setup"]):
            self.assertEqual(profiles.main(), 130)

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
            failed = profiles.run_configuration(result, None)
        return calls, profiles.not_applied(failed) if failed else None

    def test_dependencies_first_and_one_conflict_does_not_block_unrelated_packages(self):
        calls, error = self.run_config(["git", "ssh", "git-delta", "zsh"], failing=("git",))
        self.assertEqual(calls[:3], ["git", "ssh", "zsh"])
        self.assertIn("git-delta", error)
        self.assertNotIn("zsh", error)
        self.assertIn("install_fzf_git.sh", calls[-1])

    def test_fzf_git_failure_is_reported_at_the_end(self):
        calls, error = self.run_config(["zsh"], failing=())
        self.assertIsNone(error)
        def fake(cmd, **kwargs):
            return MagicMock(returncode=1 if "install_fzf_git.sh" in cmd[-1] else 0)
        result = plan("developer")
        result["configs"] = ["zsh"]
        with patch.object(profiles, "stow_bin", return_value="/x/stow"), patch.object(profiles.subprocess, "run", fake):
            failed = profiles.run_configuration(result, None)
        self.assertEqual(failed, ["fzf-git"])
        message = profiles.not_applied(failed)
        self.assertIn("fzf-git", message)
        self.assertNotIn("Move aside", message)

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
        self.config_failed = []
        self.identity_failed = False
        self.media_problem = ""
        results = {"run_configuration": lambda: self.config_failed, "identity_step": lambda: self.identity_failed,
                   "install": lambda: self.media_problem}
        for name in ("install", "run_configuration", "identity_step", "macos_step"):
            patcher = patch.object(profiles, name, side_effect=lambda *a, _n=name, **k: (
                self.order.append(_n), results.get(_n, lambda: None)())[1])
            patcher.start()
            self.addCleanup(patcher.stop)
        for name, value in (("brew_inventory", None), ("describe", ([], [])), ("identity_consent", False),
                            ("apply_remote_defaults", False),
                            ("macos_consent", False)):
            patcher = patch.object(profiles, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def interactive(self, answers):
        feed = iter(answers)
        shown = []
        return shown, patch("builtins.input", lambda prompt="": shown.append(prompt) or next(feed, ""))

    def test_noninteractive_order_and_remembered_selection(self):
        env = {"YES": "1", "PROFILE": "personal", "PROFILES": "web mobile", "TOOLS": "aws"}
        with patch.dict(os.environ, env):
            profiles.setup(self.data, os.environ)
        self.assertEqual(self.order, ["install", "run_configuration", "identity_step", "macos_step"])
        saved = profiles.load_selection()
        self.assertEqual((saved["machine"], saved["profiles"], saved["tools"]),
                         ("personal", ["mobile", "web"], ["aws"]))

    def test_confirmed_setup_applies_native_remote_defaults(self):
        env = {"YES": "1", "PROFILE": "personal", "PROFILES": "developer"}
        with patch.dict(os.environ, env):
            self.assertEqual(profiles.setup(self.data, os.environ), 0)
        profiles.apply_remote_defaults.assert_called_once()
        self.assertEqual(profiles.remote_default_agents(profiles.apply_remote_defaults.call_args.args[0]),
                         ["Claude Code", "Codex"])

    def test_setup_requires_a_terminal_unless_explicitly_noninteractive(self):
        with patch.object(profiles.sys.stdin, "isatty", return_value=False), \
                self.assertRaisesRegex(ValueError, "interactive"):
            profiles.setup(self.data, {})
        self.assertEqual(self.order, [])

    def test_blocked_work_plan_changes_and_saves_nothing(self):
        env = {"YES": "1", "PROFILE": "work", "PROFILES": "developer", "TOOLS": "lima"}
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

    def test_interactive_choices_are_resolved_and_confirmed(self):
        answers = ["work", "web backend", "-python go", "y", "macos", "y"]
        shown, patched = self.interactive(answers)
        with patch.object(profiles.sys.stdin, "isatty", return_value=True), patched:
            profiles.setup(self.data, {})
        saved = profiles.load_selection()
        self.assertEqual((saved["machine"], saved["profiles"], saved["tools"]), ("work", ["backend", "web"], ["go"]))
        self.assertEqual(saved["skip"], ["macos", "python"])
        self.assertEqual(saved["configs"], [])  # configurations follow the choices; no separate prompt
        self.assertEqual(sum("Add by number" in prompt for prompt in shown), 1)  # tools only
        self.assertEqual(self.order[0], "install")

    def test_menu_numbers_and_names_are_interchangeable(self):
        with patch("builtins.input", return_value="2 -1 c"):
            self.assertEqual(profiles.ask_names("x", {"a": 1, "b": 2, "c": 3}), ["-a", "b", "c"])
        _, patched = self.interactive(["2", "2 3", "", "n", "y"])  # work; the 2nd and 3rd profiles
        with patch.object(profiles.sys.stdin, "isatty", return_value=True), patched:
            profiles.setup(self.data, {})
        names = [n for n in self.data["profiles"] if n != "minimal"]
        saved = profiles.load_selection()
        self.assertEqual((saved["machine"], saved["profiles"]), ("work", sorted(names[1:3])))

    def test_additions_extend_recommendations_and_removals_stick(self):
        _, patched = self.interactive(["personal", "backend", "node go rust", "n", "y"])
        with patch.object(profiles.sys.stdin, "isatty", return_value=True), patched:
            profiles.setup(self.data, {})
        saved = profiles.load_selection()
        self.assertEqual(saved["tools"], ["go", "node", "rust"])
        result = profiles.plan_from(self.data, saved, True)
        self.assertEqual(result["runtimes"], ["rust", "node", "go", "python"])  # python stays recommended
        # Removing a recommended tool, and one that was both added and recommended, sticks.
        _, patched = self.interactive(["", "", "-python -rust", "n", "y"])
        with patch.object(profiles.sys.stdin, "isatty", return_value=True), patched:
            profiles.setup(self.data, {})
        result = profiles.plan_from(self.data, profiles.load_selection(), True)
        self.assertEqual(result["runtimes"], ["node", "go"])

    def test_minimal_and_default_users_answer_four_questions(self):
        shown, patched = self.interactive(["minimal", "personal", "", "", "y"])
        with patch.object(profiles.sys.stdin, "isatty", return_value=True), patched:
            profiles.setup(self.data, {})
        saved = profiles.load_selection()
        self.assertEqual((saved["profiles"], saved["tools"], saved["skip"], saved["configs"]), (["minimal"], [], [], []))
        self.assertEqual(len(shown), 5)  # machine, policy, tools, advanced, confirm
        shown, patched = self.interactive(["personal", "", "", "", "y"])
        with patch.object(profiles.sys.stdin, "isatty", return_value=True), patched:
            profiles.setup(self.data, {})
        self.assertEqual(len(shown), 5)  # machine, profiles, tools, advanced, confirm
        self.assertEqual(profiles.load_selection()["profiles"], ["developer"])

    def test_work_user_is_asked_about_employer_approval_inside_the_flow(self):
        # Work + Cloud needs approval for infrastructure as code: yes keeps it for this run only.
        _, patched = self.interactive(["work", "cloud", "", "", "y", "y"])
        with patch.object(profiles.sys.stdin, "isatty", return_value=True), patched:
            profiles.setup(self.data, {})
        saved = profiles.load_selection()
        self.assertIn("cloud", saved["profiles"])
        self.assertNotIn("iac", saved["skip"])
        self.assertEqual(self.order[0], "install")
        self.assertNotIn("approved", json.dumps(saved))
        # No: the gated tools are left out, so nothing blocks and the rest installs.
        self.order.clear()
        _, patched = self.interactive(["work", "cloud", "lima", "", "n", "y"])
        with patch.object(profiles.sys.stdin, "isatty", return_value=True), patched:
            profiles.setup(self.data, {})
        saved = profiles.load_selection()
        self.assertIn("iac", saved["skip"])
        self.assertNotIn("lima", saved["tools"])
        self.assertEqual(self.order[0], "install")

    def test_a_blocker_saves_the_answers_for_the_rerun(self):
        _, patched = self.interactive(["work", "developer", "", "", "y"])
        with patch.object(profiles.sys.stdin, "isatty", return_value=True), patched, \
                patch.object(profiles, "engine_conflicts", return_value=["engine conflict"]):
            with self.assertRaisesRegex(ValueError, "choices were saved"):
                profiles.setup(self.data, {})
        self.assertEqual(profiles.load_selection()["machine"], "work")
        self.assertEqual(self.order, [])

    def test_signed_profile_answers_modify_the_current_profiles(self):
        profiles.save_selection({**profiles.DEFAULTS, "machine": "personal", "profiles": ["web", "backend"]})
        _, patched = self.interactive(["", "-web", "", "", "y"])
        with patch.object(profiles.sys.stdin, "isatty", return_value=True), patched:
            profiles.setup(self.data, {})
        self.assertEqual(profiles.load_selection()["profiles"], ["backend"])

    def test_checklist_falls_back_to_numbers_without_a_terminal(self):
        self.assertIsNone(profiles.checklist("t", [("a", "A")], []))

    def test_plan_without_a_machine_explains_what_to_do(self):
        with self.assertRaisesRegex(ValueError, "make plan PROFILE=personal"):
            plan(machine="")

    def test_summary_is_concise_and_links_the_profile_tables(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            profiles.summary(self.data, plan("backend", "lima seyal"), True, False, [])
        text = out.getvalue()
        self.assertIn("Lima", text)
        self.assertIn("Seyal terminal", text)
        self.assertIn("Git identity and SSH: set up after installation", text)
        self.assertIn("macOS preferences: not changed", text)
        self.assertIn(profiles.DOCS_URL, text)
        self.assertNotIn("brew:", text)

    def test_declining_the_plan_changes_nothing(self):
        answers = ["personal", "", "", "", "n"]
        _, patched = self.interactive(answers)
        with patch.object(profiles.sys.stdin, "isatty", return_value=True), patched:
            profiles.setup(self.data, {})
        self.assertEqual(self.order, [])
        self.assertFalse(profiles.selection_path().exists())

    def run_setup(self):
        env = {"YES": "1", "PROFILE": "personal", "PROFILES": "backend"}
        with patch.dict(os.environ, env):
            return profiles.setup(self.data, os.environ)

    def test_a_configuration_conflict_does_not_skip_identity_or_macos_but_fails_at_the_end(self):
        self.config_failed = ["zsh"]
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = self.run_setup()
        self.assertEqual(code, 1)
        self.assertEqual(self.order[-3:], ["run_configuration", "identity_step", "macos_step"])
        self.assertIn("Not applied: zsh", err.getvalue())

    def test_a_failed_git_configuration_skips_only_the_identity_step(self):
        self.config_failed = ["git"]
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.run_setup(), 1)
        self.assertNotIn("identity_step", self.order)
        self.assertEqual(self.order[-1], "macos_step")

    def test_a_failed_identity_step_still_reaches_macos_and_fails_at_the_end(self):
        self.identity_failed = True
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.run_setup(), 1)
        self.assertEqual(self.order[-1], "macos_step")

    def test_a_failed_media_step_still_configures_and_reaches_macos_but_fails_at_the_end(self):
        self.media_problem = "AI video setup did not finish; rerun: bash scripts/media_setup.sh video voice"
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(self.run_setup(), 1)
        self.assertEqual(self.order, ["install", "run_configuration", "identity_step", "macos_step"])
        self.assertIn("rerun: bash scripts/media_setup.sh video voice", err.getvalue())

    def test_clean_run_succeeds(self):
        self.assertEqual(self.run_setup(), 0)


class RemovedOptionTests(Home):
    data = profiles.catalogue()

    def test_removed_options_fail_with_replacement_guidance(self):
        for name, hint in (("DEV_TERMINAL", "TOOLS=seyal"), ("DEV_EDITOR", "SKIP=neovim"), ("CAPABILITIES", "TOOLS")):
            with self.assertRaisesRegex(ValueError, f"{name} was removed.*{hint}"):
                profiles.build_selection(self.data, {name: "auto" if name != "CAPABILITIES" else "go"})
        with patch.dict(os.environ, {"DEV_EDITOR": "vscode", "PROFILE": "personal"}), \
                patch.object(profiles.sys, "argv", ["profiles.py", "plan"]):
            self.assertEqual(profiles.main(), 1)

    def test_old_saved_selection_fields_explain_the_rename(self):
        profiles.selection_path().parent.mkdir(parents=True)
        profiles.selection_path().write_text('{"machine": "personal", "capabilities": ["go"], "terminal": "auto"}')
        with self.assertRaisesRegex(ValueError, "capabilities/add became tools"):
            profiles.load_selection()

    def test_macos_script_rejects_removed_options_instead_of_ignoring_them(self):
        for name in ("DEV_TERMINAL", "DEV_EDITOR", "CAPABILITIES"):
            result = subprocess.run(["bash", str(ROOT / "scripts/macos.sh"), "--plan"], capture_output=True,
                                    text=True, env={**os.environ, name: "x"})
            self.assertEqual(result.returncode, 2, name)
            self.assertIn("was removed", result.stderr)


class IndividualToolTests(Home):
    data = profiles.catalogue()

    def test_one_package_can_be_chosen_without_its_bundle(self):
        result = plan("minimal", "lazygit")
        self.assertEqual(set(result["packages"]), {"brew:git", "brew:jq", "brew:ripgrep", "brew:stow", "brew:lazygit"})
        self.assertNotIn("lazygit", result["configs"])  # its delta prerequisite was not requested
        self.assertEqual(plan("minimal", "brew:lazygit")["packages"], result["packages"])

    def test_individual_package_keeps_bundle_policy_and_its_tap(self):
        for package in ("codex", "obsidian", "terraform"):
            self.assertTrue(plan("minimal", package, machine="work")["blockers"], package)
            self.assertFalse(plan("minimal", package, machine="work", approved=True)["blockers"], package)
        work = plan("minimal", "terraform", machine="work", approved=True)
        self.assertIn("tap:hashicorp/tap", work["packages"])
        self.assertNotIn("brew:opentofu", work["packages"])

    def test_unknown_ambiguous_and_skipped_single_packages(self):
        with self.assertRaises(ValueError):
            plan("minimal", "not-a-tool")
        self.assertNotIn("brew:lazygit", plan("minimal", "lazygit", skip="lazygit")["packages"])

    def test_add_accepts_a_single_package_but_prefers_configurations(self):
        sel, _ = profiles.build_selection(self.data, {"ADD": "lazygit", "PROFILE": "personal"})
        self.assertEqual((sel["tools"], sel["configs"]), ([], ["lazygit"]))
        sel, _ = profiles.build_selection(self.data, {"ADD": "gitleaks"})
        self.assertEqual(sel["tools"], ["gitleaks"])


class FreshVersusRememberedTests(Home):
    data = profiles.catalogue()

    def remember(self, **fields):
        profiles.save_selection({**profiles.DEFAULTS, "machine": "personal", **fields})

    def test_minimal_does_not_silently_inherit_remembered_extras(self):
        self.remember(profiles=["developer"], tools=["aws"], skip=["atuin"])
        with self.assertRaisesRegex(ValueError, "FRESH=1"):
            profiles.build_selection(self.data, {"PROFILES": "minimal"})
        fresh, inherited = profiles.build_selection(self.data, {"PROFILES": "minimal", "FRESH": "1", "PROFILE": "personal"})
        self.assertEqual((fresh["tools"], fresh["skip"], inherited), ([], [], False))
        kept, _ = profiles.build_selection(self.data, {"PROFILES": "minimal", "TOOLS": "aws", "SKIP": "none"})
        self.assertEqual((kept["tools"], kept["skip"]), (["aws"], []))
        cleared, _ = profiles.build_selection(self.data, {"PROFILES": "minimal", "TOOLS": "none", "SKIP": "none",
                                                           "CONFIGS": "none"})
        self.assertEqual((cleared["tools"], cleared["skip"], cleared["configs"]), ([], [], []))

    def test_remembered_minimal_and_non_minimal_requests_are_unaffected(self):
        self.remember(profiles=["minimal"])
        self.assertEqual(profiles.build_selection(self.data, {"PROFILES": "minimal"})[0]["profiles"], ["minimal"])
        self.remember(profiles=["developer"], tools=["aws"])
        self.assertEqual(profiles.build_selection(self.data, {"PROFILES": "web"})[0]["tools"], ["aws"])

    def test_setup_states_what_it_inherited(self):
        self.remember(profiles=["backend"], tools=["aws"])
        out = io.StringIO()
        with patch.dict(os.environ, {"YES": "1"}), patch.object(profiles, "describe", return_value=([], [])), \
                patch.object(profiles, "brew_inventory", return_value=None), \
                patch.object(profiles, "install"), patch.object(profiles, "run_configuration"), \
                patch.object(profiles, "identity_step"), patch.object(profiles, "macos_step"), \
                contextlib.redirect_stdout(out):
            profiles.setup(self.data, os.environ)
        self.assertIn("Using remembered selection", out.getvalue())
        self.assertIn("tools: aws", out.getvalue())
        self.assertIn("FRESH=1", out.getvalue())


class MacosConsentTests(Home):
    def test_preview_always_and_apply_only_with_consent(self):
        sel = {**profiles.DEFAULTS, "machine": "personal"}
        runs = []

        def fake(cmd, **kwargs):
            runs.append(cmd[2:])
            return MagicMock(returncode=0)

        with patch.object(profiles, "native_mac", return_value=True), patch.object(profiles.subprocess, "run", fake):
            without_override = {k: v for k, v in os.environ.items() if k != "MACOS_APPLY"}
            with patch.dict(os.environ, without_override, clear=True):
                self.assertTrue(profiles.macos_consent(plan(), sel, interactive=False))  # applied by default
            self.assertEqual(runs, [["--plan"]])
            runs.clear()
            with patch.dict(os.environ, {"MACOS_APPLY": "0"}):
                self.assertFalse(profiles.macos_consent(plan(), sel, interactive=False))
            self.assertEqual(runs, [["--plan"]])
            runs.clear()
            with patch.dict(os.environ, {"MACOS_APPLY": "1"}):
                self.assertTrue(profiles.macos_consent(plan(), sel, interactive=False))
            self.assertEqual(runs, [["--plan"]])
            runs.clear()
            with patch("builtins.input", return_value="n"):
                self.assertFalse(profiles.macos_consent(plan(), sel, interactive=True))
            with patch("builtins.input", return_value="y"):
                self.assertTrue(profiles.macos_consent(plan(), sel, interactive=True))
            runs.clear()
            profiles.macos_step(plan(), sel, True)
            self.assertEqual(runs, [[]])
            runs.clear()
            profiles.macos_step(plan(), sel, False)
            self.assertFalse(profiles.macos_consent(plan("minimal"), sel, interactive=True))
            self.assertFalse(profiles.macos_consent(plan(skip="macos"), sel, interactive=True))
            self.assertEqual(runs, [])


class MacosFirstApplyTests(Home):
    def consent(self, interactive, marker, answer="", **env):
        if marker:
            profiles.macos_marker().parent.mkdir(parents=True, exist_ok=True)
            profiles.macos_marker().touch()
        sel = {**profiles.DEFAULTS, "machine": "personal"}
        shown = []
        with patch.object(profiles, "native_mac", return_value=True), \
                patch.object(profiles.subprocess, "run", return_value=MagicMock(returncode=0)), \
                patch.dict(os.environ, env), \
                patch("builtins.input", lambda prompt="": shown.append(prompt) or answer):
            return profiles.macos_consent(plan(), sel, interactive), shown

    def test_first_setup_applies_by_default(self):
        self.assertTrue(self.consent(False, marker=False)[0])
        self.assertFalse(self.consent(False, marker=False, MACOS_APPLY="0")[0])

    def test_first_interactive_question_defaults_to_yes(self):
        result, shown = self.consent(True, marker=False)
        self.assertTrue(result)
        self.assertIn("(Y/n)", shown[0])

    def test_rerun_does_not_reapply_unless_asked(self):
        self.assertFalse(self.consent(False, marker=True)[0])
        self.assertFalse(self.consent(False, marker=True, MACOS_APPLY="0")[0])
        self.assertTrue(self.consent(False, marker=True, MACOS_APPLY="1")[0])
        result, shown = self.consent(True, marker=True)
        self.assertFalse(result)
        self.assertIn("(y/N)", shown[0])
        self.assertTrue(self.consent(True, marker=True, answer="y")[0])

    def test_earlier_apply_backup_counts_as_applied(self):
        # Macs set up before the marker existed have a preferences.* backup from that apply.
        (profiles.macos_marker().parent / "preferences.abc12345").mkdir(parents=True)
        self.assertFalse(self.consent(False, marker=False)[0])

    def test_marker_lives_in_the_macos_state_directory(self):
        self.assertEqual(profiles.macos_marker(), self.home / ".local/state/system-setup/macos/preferences-applied")
        with patch.dict(os.environ, {"XDG_STATE_HOME": str(self.home / "state")}):
            self.assertEqual(profiles.macos_marker(), self.home / "state/system-setup/macos/preferences-applied")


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


class TargetedConfigureTests(Home):
    data = profiles.catalogue()
    stowed = {"brew:stow"}

    def test_only_the_named_tool_is_configured_without_an_install_plan(self):
        installed = self.stowed | {"brew:starship"}
        result = profiles.targeted_configs(self.data, ["starship"], installed)
        self.assertEqual(result["configs"], ["starship"])

    def test_dependencies_come_with_the_config_but_nothing_unrelated(self):
        installed = self.stowed | {"brew:git-delta"}
        self.assertEqual(profiles.targeted_configs(self.data, ["git-delta"], installed)["configs"],
                         ["git", "git-delta"])

    def test_missing_tool_is_an_error_not_an_install(self):
        with self.assertRaisesRegex(ValueError, "install or select"):
            profiles.targeted_configs(self.data, ["lazygit"], self.stowed)

    def test_exclusions_win_over_a_targeted_request(self):
        installed = self.stowed | {"brew:git-delta"}
        with self.assertRaises(ValueError):
            profiles.targeted_configs(self.data, ["git-delta"], installed, ["config:git"])
        with self.assertRaises(ValueError):
            profiles.targeted_configs(self.data, ["starship"], self.stowed | {"brew:starship"}, ["config:starship"])

    def test_installed_keyword_configures_every_installed_tool_except_exclusions(self):
        installed = self.stowed | {"brew:starship", "brew:atuin", "brew:neovim"}
        result = profiles.targeted_configs(self.data, ["installed"], installed, ["config:nvim"])
        self.assertEqual(result["configs"], ["starship", "atuin"])

    def test_installed_keyword_respects_explicit_tool_exclusions(self):
        installed = self.stowed | {"brew:starship", "brew:atuin"}
        result = profiles.targeted_configs(self.data, ["installed"], installed, ["atuin"])
        self.assertEqual(result["configs"], ["starship"])
        applied = []
        with patch.object(profiles, "brew_inventory", return_value=installed), \
                patch.object(profiles, "config_status", return_value="will link"), \
                patch.object(profiles, "run_configuration", lambda plan, inv: applied.append(plan)):
            profiles.configure(self.data, {"CONFIGS": "installed", "SKIP": "atuin"})
        self.assertEqual(applied[0]["configs"], ["starship"])

    def test_configure_ignores_unrelated_policy_blockers_and_selection_packages(self):
        profiles.save_selection({**profiles.DEFAULTS, "machine": "work", "profiles": ["developer"],
                                 "tools": ["lima"]})
        applied = []
        installed = self.stowed | {"brew:starship"}
        with patch.object(profiles, "brew_inventory", return_value=installed), \
                patch.object(profiles, "config_status", return_value="will link"), \
                patch.object(profiles, "run_configuration", lambda plan, inv: applied.append(plan)):
            profiles.configure(self.data, {"CONFIGS": "starship"})
        self.assertEqual((applied[0]["configs"], applied[0]["packages"]), (["starship"], []))

    def test_selection_based_configure_does_not_need_a_machine_policy(self):
        applied = []
        with patch.object(profiles, "brew_inventory", return_value=None), \
                patch.object(profiles, "config_status", return_value="will link"), \
                patch.object(profiles, "run_configuration", lambda plan, inv: applied.append(plan)):
            profiles.configure(self.data, {"PROFILES": "minimal"})
        self.assertEqual(applied[0]["configs"], ["git"])


class UpdateSelectionTests(Home):
    def main(self, **env):
        calls = []

        def fake(cmd, **kwargs):
            calls.append([str(c) for c in cmd])
            return MagicMock(returncode=0, stdout="")

        with patch.dict(os.environ, env), patch.object(profiles.sys, "argv", ["profiles.py", "update"]), \
                patch.object(profiles.subprocess, "run", fake), patch.object(profiles, "native_mac", return_value=False):
            status = profiles.main()
        return status, calls

    def test_explicit_profile_never_falls_back_to_a_global_upgrade(self):
        for env in ({"PROFILE": "personal", "PROFILES": "minimal"}, {"PROFILES": "web"}, {"TOOLS": "aws"},
                    {"ADD": "aws"}):
            status, calls = self.main(**env)
            self.assertFalse(any("upgrade" in c for c in calls), env)
            self.assertEqual(status, 1, env)  # fails closed (here: not a native Mac, or no machine policy)

    def test_remembered_selection_never_falls_back_either(self):
        profiles.save_selection({**profiles.DEFAULTS, "machine": "personal", "profiles": ["minimal"]})
        status, calls = self.main()
        self.assertFalse(any("upgrade" in c for c in calls))
        self.assertEqual(status, 1)

    def test_fresh_without_a_selection_is_refused(self):
        profiles.save_selection({**profiles.DEFAULTS, "machine": "personal"})
        status, calls = self.main(FRESH="1")
        self.assertEqual((status, calls), (1, []))

    def test_no_selection_at_all_keeps_the_original_behavior(self):
        status, calls = self.main()
        self.assertEqual(status, 0)
        self.assertEqual([c[:2] for c in calls], [["brew", "update"], ["brew", "upgrade"]])


class VerifyOutcomeTests(Home):
    def verdict(self, identity, described=([], [])):
        installed = {"brew:git", "brew:jq", "brew:ripgrep", "brew:stow"}
        with patch.object(profiles, "git_check", return_value=identity), \
                patch.object(profiles, "describe", return_value=described):
            return profiles.verify(plan("minimal"), installed)

    def test_missing_identity_is_incomplete_not_success(self):
        self.assertEqual(self.verdict(0), 0)
        self.assertEqual(self.verdict(3), 2)
        self.assertEqual(self.verdict(1), 1)
        self.assertEqual(self.verdict(0, ([], ["git"])), 1)

    def test_git_setup_receives_only_the_applied_git_configuration(self):
        env = profiles.git_setup_env(plan("minimal", skip="config:ssh"))
        self.assertEqual(env["GIT_SETUP_CONFIGS"], "git")
        self.assertEqual(profiles.git_setup_env(plan("minimal", skip="git-ssh"))["GIT_SETUP_CONFIGS"], "")


class IdentityEnvironmentTests(Home):
    def test_git_setup_finds_homebrew_tools_on_a_fresh_mac(self):
        with patch.dict(os.environ, {"PATH": "/usr/bin:/bin"}):
            env = profiles.git_setup_env(plan("minimal"))
        self.assertEqual(env["PATH"].split(":")[0], str(profiles.BREW.parent))

    def test_the_curated_ssh_config_is_linked_only_by_identity_setup(self):
        self.assertEqual(profiles.git_setup_env(plan("minimal"))["GIT_SETUP_CONFIGS"], "git")
        self.assertEqual(profiles.git_setup_env(plan("minimal"), link_ssh=True)["GIT_SETUP_CONFIGS"], "git ssh")
        excluded = plan("minimal", skip="config:ssh")
        self.assertEqual(profiles.git_setup_env(excluded, link_ssh=True)["GIT_SETUP_CONFIGS"], "git")

    def test_failed_identity_setup_is_reported_not_raised(self):
        with patch.object(profiles, "git_check", return_value=3), \
                patch.object(profiles.subprocess, "run", return_value=MagicMock(returncode=1)) as run:
            self.assertTrue(profiles.identity_step(plan("minimal"), True))
        self.assertEqual(run.call_args.kwargs["env"]["GIT_SETUP_CONFIGS"], "git ssh")


class SummaryConflictTests(Home):
    def test_summary_shows_configuration_conflicts(self):
        out = io.StringIO()
        with patch.object(profiles, "config_status",
                          side_effect=lambda n: "CONFLICT, nothing will be replaced: ~/.gitconfig" if n == "git" else "will link"), \
                contextlib.redirect_stdout(out):
            profiles.summary(profiles.catalogue(), plan("developer"), False, False, [])
        self.assertIn("CONFLICT: git: nothing will be replaced", out.getvalue())
        self.assertNotIn("CONFLICT: zsh", out.getvalue())


class MinimalMachineTests(Home):
    data = profiles.catalogue()

    def test_profile_minimal_is_the_minimal_machine(self):
        sel, _ = profiles.build_selection(self.data, {"PROFILE": "minimal"})
        self.assertEqual((sel["machine"], sel["profiles"]), ("personal", ["minimal"]))
        resolved = profiles.plan_from(self.data, sel)
        self.assertEqual(set(resolved["packages"]), {"brew:git", "brew:jq", "brew:ripgrep", "brew:stow"})
        with self.assertRaisesRegex(ValueError, "cannot be combined"):
            profiles.build_selection(self.data, {"PROFILE": "minimal", "PROFILES": "web"})

    def test_make_plan_accepts_profile_minimal(self):
        result = subprocess.run(["make", "plan", "PROFILE=minimal"], cwd=ROOT, env=os.environ, capture_output=True,
                                text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Profiles: minimal", result.stdout)
        self.assertNotIn("brew:mise", result.stdout)


class CancelTests(Home):
    def main(self, error):
        err = io.StringIO()
        with patch.object(profiles, "setup", side_effect=error), \
                patch.object(profiles.sys, "argv", ["profiles.py", "setup"]), contextlib.redirect_stderr(err):
            return profiles.main(), err.getvalue()

    def test_ctrl_d_and_ctrl_c_cancel_cleanly(self):
        for error in (EOFError, KeyboardInterrupt):
            code, text = self.main(error)
            self.assertEqual(code, 130)
            self.assertIn("nothing changed", text)

    def test_cancel_after_installation_started_says_it_may_be_incomplete(self):
        with patch.object(profiles, "INSTALLING", [True]):
            code, text = self.main(KeyboardInterrupt)
        self.assertEqual(code, 130)
        self.assertIn("installation may be incomplete. Re-run make setup", text)
        self.assertNotIn("nothing changed", text)

    def test_install_reports_a_failing_media_script_instead_of_raising(self):
        plan_ = profiles.resolve(profiles.catalogue(), "personal", ["video"], [])

        def run(args, **kwargs):
            return subprocess.CompletedProcess(args, 3 if args[1].endswith("media_setup.sh") else 0)

        with patch.object(profiles, "native_mac", return_value=True), patch.object(profiles.os, "geteuid", return_value=501), \
                patch.object(profiles, "brew_config_blockers", return_value=[]), patch.object(profiles.os, "access", return_value=True), \
                patch.object(profiles, "brew_inventory", return_value=set()), patch.object(profiles, "engine_conflicts", return_value=[]), \
                patch.object(profiles.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()):
            problem = profiles.install(plan_, set())
        self.assertEqual(problem, "AI video setup did not finish; rerun: bash scripts/media_setup.sh video voice")

    def test_install_marks_that_installation_began(self):
        calls = []
        with patch.object(profiles, "INSTALLING", []) as started, \
                patch.object(profiles, "native_mac", return_value=True), patch.object(profiles.os, "geteuid", return_value=501), \
                patch.object(profiles, "brew_config_blockers", return_value=[]), \
                patch.object(profiles.os, "access", return_value=True), \
                patch.object(profiles.subprocess, "run", side_effect=lambda *a, **k: calls.append(a) or (_ for _ in ()).throw(KeyboardInterrupt)):
            with self.assertRaises(KeyboardInterrupt):
                profiles.install(plan("minimal"), set())
        self.assertEqual(started, [True])


class MacosTargetTests(Home):
    data = profiles.catalogue()

    def run_macos(self, preview=True, **env):
        with patch.object(profiles.subprocess, "run", return_value=MagicMock(returncode=0)) as run, \
                patch.dict(os.environ, env):
            code = profiles.macos_action(self.data, os.environ, preview)
        return code, run.call_args.args[0], run.call_args.kwargs["env"]

    def test_saved_selection_is_used(self):
        profiles.save_selection({**profiles.DEFAULTS, "machine": "work", "profiles": ["backend"],
                                 "macos_skip": ["dock", "text"]})
        code, cmd, env = self.run_macos()
        self.assertEqual(cmd[1:], [str(ROOT / "scripts/macos.sh"), "--plan"])
        self.assertEqual((env["PROFILE"], env["PROFILES"], env["MACOS_SKIP"]), ("work", "backend", "dock text"))
        self.assertEqual(self.run_macos(preview=False)[1][1:], [str(ROOT / "scripts/macos.sh")])
        self.assertEqual(self.run_macos(MACOS_SKIP="finder")[2]["MACOS_SKIP"], "finder")

    def test_without_a_saved_selection_the_defaults_are_unchanged(self):
        env = self.run_macos()[2]
        self.assertIn(env["PROFILE"], ("", "personal"))
        self.assertEqual((env["PROFILES"], env["MACOS_SKIP"]), ("developer", ""))

    def test_work_mac_gets_no_curated_dock_through_make(self):
        profiles.save_selection({**profiles.DEFAULTS, "machine": "work"})
        result = subprocess.run(["make", "macos-plan"], cwd=ROOT, env=os.environ, capture_output=True,
                                text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Dock pins: preserved", result.stdout)
        self.assertNotIn("persistent-apps", result.stdout)
        self.assertFalse((self.home / ".local/state").exists())  # a preview never writes the first-apply marker
        personal = subprocess.run(["make", "macos-plan", "PROFILE=personal"], cwd=ROOT, env=os.environ,
                                  capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(personal.returncode, 0, personal.stderr)
        if Path("/System/Applications").is_dir():  # pins need installed apps; Linux CI has none
            self.assertIn("Dock pins: curated installed apps", personal.stdout)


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


class ScopeTests(unittest.TestCase):
    def test_removed_integrations_stay_removed(self):
        for path in ("docs/paperclip.md", "scripts/paperclip-vm.sh", "scripts/obsidian_vault_sync.sh",
                     "scripts/obsidian_sync_install.sh"):
            self.assertFalse((ROOT / path).exists(), path)
        makefile = (ROOT / "Makefile").read_text().lower()
        self.assertNotIn("paperclip", makefile)
        self.assertNotIn("obsidian-sync", makefile)
        self.assertNotIn("obsync", (ROOT / "stow/zsh/.config/zsh/functions.zsh").read_text())

    def test_profile_documentation_comes_from_the_catalogue(self):
        spec = importlib.util.spec_from_file_location("prepare", ROOT / "site/scripts/prepare.py")
        prepare = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(prepare)
        with tempfile.TemporaryDirectory() as temp:
            prepare.PROFILE_PAGE = Path(temp) / "page.md"
            prepare.profile_contents()
            page = prepare.PROFILE_PAGE.read_text()
        data = profiles.catalogue()
        for heading in ("Personal", "Work", "Minimal"):
            self.assertIn(f"## {heading}\n", page)
        for info in data["profiles"].values():
            if info["title"] not in ("Developer", "Minimal"):
                self.assertIn(f"### {info['title']}\n", page)
        self.assertEqual(page.count("| Software / tool | Purpose |"), 3 + len(data["profiles"]) - 1)
        work = page.split("## Work")[1].split("## Minimal")[0]
        for agent in ("Claude Code", "Codex", "Lima", "UTM"):
            self.assertNotIn(agent, work)
        for agent in ("Lima", "UTM"):
            self.assertIn(f"| {agent} (optional) |", page)
        self.assertNotIn("brew:", page)
        self.assertIn("Seyal terminal", page)
        self.assertTrue(profiles.DOCS_URL.endswith("/mac-setup/profile-contents/"))
        self.assertEqual({m for m, i in data["modules"].items() if "title" not in i or "purpose" not in i}, set())

    def test_personal_includes_a_browser_and_work_and_minimal_do_not(self):
        personal = plan("developer")["packages"]
        self.assertTrue({"cask:brave-browser", "cask:bitwarden", "cask:google-chrome", "cask:discord",
                         "cask:google-drive", "cask:claude-code", "cask:codex"} <= set(personal))
        self.assertFalse({"brew:lima", "cask:utm"} & set(personal))
        work = plan("developer", machine="work")
        self.assertFalse({"cask:brave-browser", "cask:google-chrome", "cask:discord", "cask:google-drive",
                          "cask:claude-code", "cask:codex"} & set(work["packages"]))
        self.assertEqual(work["blockers"], [])
        self.assertFalse(set(plan("minimal")["packages"]) & {"cask:brave-browser", "cask:bitwarden"})


class GuestSeparationTests(unittest.TestCase):
    def test_workstation_entry_points_do_not_depend_on_the_guest_tooling(self):
        for path in ("scripts/profiles.py", "scripts/bootstrap.sh", "scripts/macos.sh", "scripts/stow_dotfiles.sh",
                     "scripts/git_setup.sh", "scripts/install_fzf_git.sh"):
            text = (ROOT / path).read_text()
            for guest in ("devctl", "vm/provision", "ai_toolkit", "agent_sandbox", "github_credentials"):
                self.assertNotIn(guest, text, f"{path} mentions {guest}")

    def test_default_selections_install_no_guest_or_agent_software(self):
        for machine in ("personal", "work"):
            packages = set(plan("developer", machine=machine)["packages"])
            self.assertFalse(packages & {"brew:lima", "cask:utm"}, machine)
        # Host agents are Personal defaults (owner's choice), never on a work Mac by default.
        self.assertFalse({"cask:claude-code", "cask:codex"} & set(plan("developer", machine="work")["packages"]))

    def test_help_keeps_guest_commands_in_their_own_section(self):
        def make(target):
            return subprocess.run(["make", "-s", target], cwd=ROOT, capture_output=True, text=True).stdout
        general, guest = make("help"), make("help-guest")
        for command in ("devctl", "ai-toolkit", "agent-sandbox", "TOOLS=lima"):
            self.assertIn(command, guest)
            self.assertNotIn(command, general.replace("make help-guest", ""))


class ValidationMatrixTests(unittest.TestCase):
    data = profiles.catalogue()

    def test_every_machine_profile_and_tool_resolves(self):
        for machine in ("personal", "work"):
            for name in self.data["profiles"]:
                for tool in [None, *(m for m in self.data["modules"] if m != "base")]:
                    with self.subTest(machine=machine, profile=name, tool=tool):
                        result = profiles.resolve(self.data, machine, [name], [tool] if tool else [], True)
                        self.assertTrue(result["packages"])

    def test_work_defaults_need_approval_only_for_infrastructure_as_code_and_ai_video(self):
        blocked = {}
        for name in self.data["profiles"]:
            result = profiles.resolve(self.data, "work", [name], [], False)
            self.assertFalse({"cask:claude-code", "cask:codex", "brew:lima", "cask:utm"} & set(result["packages"]), name)
            if result["blockers"]:
                blocked[name] = result["blockers"]
        self.assertEqual(list(blocked), ["cloud", "video"])
        self.assertIn("iac", blocked["cloud"][0])
        self.assertIn("video-tools", blocked["video"][0])
