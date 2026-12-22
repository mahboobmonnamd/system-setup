import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/media_setup.sh"


class MediaSetupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name, "home")
        self.home.mkdir()
        self.bin = Path(tmp.name, "bin")
        self.bin.mkdir()
        self.log = Path(tmp.name, "calls.log")
        # Fakes record each call with the telemetry variable; the others must stay on PATH for bash itself.
        self.fake("uname", 'case "$1" in -s) echo Darwin ;; -m) echo arm64 ;; esac')
        # Fake venv python: "-c ''" works unless .broken exists; the import check needs .kokoro.
        self.python = Path(tmp.name, "fake-python")
        self.python.write_text('#!/bin/sh\nd=$(dirname "$0")\ntest ! -e "$d/.broken" || exit 1\n'
                               'case "$2" in import*) test -e "$d/.kokoro" ;; esac\n')
        self.python.chmod(0o755)
        self.fake("uv", 'echo "uv $*" >> "$LOG"\n'
                        'if [[ $1 == venv ]]; then v="${@: -1}"; rm -rf "$v"; mkdir -p "$v/bin"; cp "' + str(self.python) + '" "$v/bin/python"; fi\n'
                        'if [[ $1 == pip ]]; then touch "$VIRTUAL_ENV/bin/.kokoro"; fi')
        self.fake("mise", 'echo "mise $* telemetry=${HYPERFRAMES_NO_TELEMETRY:-}${DO_NOT_TRACK:-}" >> "$LOG"\n'
                          '[[ -z ${FAIL_MISE:-} ]] || exit 7')

    def fake(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/bash\n" + body + "\n")
        path.chmod(0o755)

    def run_script(self, *steps, **extra):
        self.log.write_text("") if not self.log.exists() else None
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home), "LOG": str(self.log), **extra}
        return subprocess.run(["/bin/bash", str(SCRIPT), *steps], env=env, capture_output=True, text=True)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_unknown_step_fails_before_doing_anything(self):
        result = self.run_script("voice", "bogus")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.calls(), [])
        self.assertFalse((self.home / ".venvs").exists())

    def test_no_step_is_a_usage_error(self):
        self.assertEqual(self.run_script().returncode, 2)

    def test_voice_creates_environment_once(self):
        first = self.run_script("voice")
        self.assertEqual(first.returncode, 0, first.stderr)
        calls = self.calls()
        self.assertEqual(len(calls), 2)
        self.assertIn("venv --managed-python --python 3.13 --clear", calls[0])
        self.assertIn("pip install kokoro-onnx soundfile", calls[1])
        self.log.write_text("")
        second = self.run_script("voice")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(self.calls(), [])

    def test_broken_environment_is_rebuilt(self):
        self.run_script("voice")
        (self.home / ".venvs/kokoro/bin/.broken").touch()
        self.log.write_text("")
        result = self.run_script("voice")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("venv --managed-python --python 3.13 --clear", self.calls()[0])
        self.assertIn("pip install", self.calls()[1])

    def test_video_always_runs_the_idempotent_model_install_with_pinned_node_and_version(self):
        for _ in range(2):
            result = self.run_script("video")
            self.assertEqual(result.returncode, 0, result.stderr)
        models = [c for c in self.calls() if "models install parakeet" in c]
        self.assertEqual(len(models), 2)
        for call in models:
            self.assertIn("exec node@24 -- npx --yes hyperframes@0.10.60 models install parakeet", call)
            self.assertTrue(call.endswith("telemetry=11"))

    def test_skills_installed_only_when_missing_and_an_agent_folder_exists(self):
        (self.home / ".claude").mkdir()
        self.run_script("video")
        skills = [c for c in self.calls() if "skills update" in c]
        self.assertEqual(len(skills), 1)
        self.assertIn("hyperframes@0.10.60 skills update", skills[0])
        self.log.write_text("")
        (self.home / ".claude/skills/hyperframes").mkdir(parents=True)
        (self.home / ".claude/skills/hyperframes/SKILL.md").write_text("x")
        result = self.run_script("video")
        self.assertEqual([c for c in self.calls() if "skills" in c], [])
        self.assertIn("npx hyperframes skills update", result.stdout)

    def test_codex_folder_or_universal_store_counts(self):
        (self.home / ".codex").mkdir()
        self.run_script("video")
        self.assertEqual(len([c for c in self.calls() if "skills update" in c]), 1)
        self.log.write_text("")
        (self.home / ".agents/skills/hyperframes").mkdir(parents=True)
        (self.home / ".agents/skills/hyperframes/SKILL.md").write_text("x")
        self.run_script("video")
        self.assertEqual([c for c in self.calls() if "skills" in c], [])

    def test_no_agent_folder_prints_how_to_add_skills_later(self):
        result = self.run_script("video")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([c for c in self.calls() if "skills" in c], [])
        self.assertIn("Open Claude Code (or Codex) once, then run: npx hyperframes skills update", result.stdout)

    def test_skills_skipped_when_managed_externally(self):
        (self.home / ".claude").mkdir()
        self.run_script("video", HYPERFRAMES_SKIP_SKILLS="1")
        self.assertEqual([c for c in self.calls() if "skills update" in c], [])

    def test_failing_tool_call_propagates_the_exit_code(self):
        self.assertEqual(self.run_script("video", FAIL_MISE="1").returncode, 7)


if __name__ == "__main__":
    unittest.main()
