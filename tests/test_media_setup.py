import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/media_setup.sh"
PARAKEET = ".cache/hyperframes/parakeet/parakeet-tdt-0.6b-v3-int8"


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
        self.python = Path(tmp.name, "fake-python")
        self.python.write_text('#!/bin/sh\ntest -e "$(dirname "$0")/.kokoro"\n')
        self.python.chmod(0o755)
        self.fake("uv", 'echo "uv $*" >> "$LOG"\n'
                        'if [[ $1 == venv ]]; then v="${@: -1}"; mkdir -p "$v/bin"; cp "' + str(self.python) + '" "$v/bin/python"; fi\n'
                        'if [[ $1 == pip ]]; then touch "$VIRTUAL_ENV/bin/.kokoro"; fi')
        self.fake("mise", 'echo "mise $* telemetry=${HYPERFRAMES_NO_TELEMETRY:-}" >> "$LOG"\n'
                          'if [[ "$*" == *"models install parakeet"* ]]; then mkdir -p "$HOME/' + PARAKEET + '"; fi')

    def fake(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/bash\n" + body + "\n")
        path.chmod(0o755)

    def run_script(self, *steps):
        self.log.write_text("") if not self.log.exists() else None
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home), "LOG": str(self.log)}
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
        self.assertIn("venv --python 3.13", calls[0])
        self.assertIn("pip install kokoro-onnx soundfile", calls[1])
        self.log.write_text("")
        second = self.run_script("voice")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(self.calls(), [])

    def test_video_installs_model_and_skills_only_when_an_agent_exists(self):
        self.fake("claude", "true")
        result = self.run_script("video")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls()
        self.assertEqual(len(calls), 2)
        self.assertIn("exec node -- npx --yes hyperframes models install parakeet", calls[0])
        self.assertIn("exec node -- npx --yes hyperframes skills update", calls[1])
        self.assertTrue(all(call.endswith("telemetry=1") for call in calls))
        self.log.write_text("")
        self.run_script("video")  # model present; skills refresh is the only call
        self.assertEqual(len(self.calls()), 1)
        self.assertIn("skills update", self.calls()[0])

    def test_video_without_agents_skips_skills(self):
        result = self.run_script("video")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls()
        self.assertEqual(len(calls), 1)
        self.assertIn("models install parakeet", calls[0])
        self.assertIn("skills update", result.stdout)


if __name__ == "__main__":
    unittest.main()
