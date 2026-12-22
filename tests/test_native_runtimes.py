"""Native runtime provisioning control-flow tests; real tools run in macOS CI."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

FAKE = r'''#!/bin/bash
set -eu
name=${0##*/}
printf '%s %s\n' "$name" "$*" >> "$FAKE_LOG"
case "$name" in
  uname)
    case "$1" in
      -s) printf '%s\n' "${FAKE_OS:-Darwin}" ;;
      -m) echo arm64 ;;
    esac ;;
  xcode-select) echo /Library/Developer/CommandLineTools ;;
  brew) printf '%s\n' "$FAKE_PREFIX" ;;
  rustup)
    case "$1" in
      toolchain)
        if [[ $2 == list ]]; then
          if [[ -f "$FAKE_STATE/rust" ]]; then
            printf '%s (active, default)\n' "$(cat "$FAKE_STATE/rust")"
          fi
        elif [[ $2 == install ]]; then
          [[ " $* " == *" --no-self-update "* ]]
          [[ ${FAKE_FAIL_RUST:-0} != 1 ]]
        fi ;;
      default) printf '%s\n' "$2" > "$FAKE_STATE/rust" ;;
      component) ;;
    esac ;;
  mise)
    case "$1" in
      ls)
        for tool in "$@"; do :; done
        [[ " $* " == *" --missing "* ]] && exit 0
        if [[ -f "$FAKE_STATE/$tool" ]]; then
          cat "$FAKE_STATE/$tool"
        fi ;;
      use)
        request=$3
        printf '%s\n' "$request" > "$FAKE_STATE/${request%@*}" ;;
      install) ;;
      *) exit 9 ;;
    esac ;;
esac
'''


class NativeRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.state = self.root / "state"
        self.state.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.log = self.root / "commands"
        for name in ("uname", "xcode-select", "brew", "rustup", "mise"):
            path = self.bin / name
            path.write_text(FAKE)
            path.chmod(0o755)

    def run_script(self, *runtimes, **overrides):
        env = {
            **os.environ,
            "HOME": str(self.root),
            "PATH": f"{self.bin}:/usr/bin:/bin",
            "FAKE_PREFIX": str(self.root),
            "FAKE_STATE": str(self.state),
            "FAKE_LOG": str(self.log),
            **overrides,
        }
        return subprocess.run(
            ["bash", str(ROOT / "scripts/native_runtimes.sh"), "install", *runtimes],
            cwd=self.root, env=env, text=True, capture_output=True, timeout=20,
        )

    def run_check(self):
        env = {**os.environ, "HOME": str(self.root), "PATH": f"{self.bin}:/usr/bin:/bin",
               "FAKE_PREFIX": str(self.root), "FAKE_STATE": str(self.state), "FAKE_LOG": str(self.log),
               "HOMEBREW_PREFIX": str(self.root)}
        return subprocess.run(["bash", str(ROOT / "scripts/native_runtimes.sh"), "check"],
                              cwd=self.root, env=env, text=True, capture_output=True, timeout=20)

    def test_check_skips_unconfigured_zig(self):
        (self.state / "rust").write_text("stable-aarch64-apple-darwin")
        for tool in ("node", "go", "python"):
            (self.state / tool).write_text(f"{tool}@1")
        result = self.run_check()
        self.assertNotIn("zig not configured", result.stderr)
        self.assertNotIn("No mise runtime configured", result.stderr)
        self.assertNotIn("command not found", result.stderr)  # cmake/pkg-config/uv are optional
        self.assertIn("rustup run stable-aarch64-apple-darwin rustc --version", self.calls())  # reached the smoke tests

    def calls(self):
        return self.log.read_text().splitlines()

    def test_fresh_install_and_repeat_preserve_defaults(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        for expected in (
            "rustup default stable",
            "mise use --global node@24",
            "mise use --global go@latest",
            "mise use --global python@3.13",
            "mise use --global zig@latest",
        ):
            self.assertIn(expected, self.calls())
        self.log.unlink()
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any(c.startswith(("rustup default", "mise use"))
                             for c in self.calls()))
        self.assertIn("mise install node", self.calls())

    def test_existing_rust_and_mise_defaults_not_replaced(self):
        (self.state / "rust").write_text("1.85.0-aarch64-apple-darwin")
        (self.state / "node").write_text("node@22")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("rustup component add --toolchain 1.85.0-aarch64-apple-darwin clippy rustfmt",
                      self.calls())
        self.assertNotIn("mise use --global node@24", self.calls())
        self.assertEqual((self.state / "node").read_text(), "node@22")

    def test_selected_go_does_not_touch_other_toolchains(self):
        result = self.run_script("go")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("mise use --global go@latest", self.calls())
        self.assertFalse(any("rustup" in c or "node@" in c or "python@" in c for c in self.calls()))

    def test_selected_zig_is_mise_managed_and_isolated(self):
        result = self.run_script("zig")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("mise use --global zig@latest", self.calls())
        self.assertFalse(any("rustup" in c or "node@" in c or "go@" in c or "python@" in c
                             for c in self.calls()))

    def test_selected_flutter_and_java_are_mise_managed(self):
        result = self.run_script("flutter", "java")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("mise use --global flutter@latest", self.calls())
        self.assertIn("mise use --global java@temurin-25", self.calls())
        self.assertFalse(any("rustup" in c or "node@" in c for c in self.calls()))

    def test_existing_java_default_not_replaced(self):
        (self.state / "java").write_text("java@temurin-21")
        result = self.run_script("java")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("mise use --global java@temurin-25", self.calls())
        self.assertIn("mise install java", self.calls())

    def test_check_with_only_node_and_no_rustup(self):
        (self.bin / "rustup").unlink()
        (self.state / "node").write_text("node@1")
        result = self.run_check()
        self.assertNotIn("No runtime configured", result.stderr)
        self.assertNotIn("No Rust default", result.stderr)
        self.assertNotIn("command not found", result.stderr)  # cmake/pkg-config/uv are optional
        self.assertIn("mise exec -- node --version", self.calls())  # reached the smoke tests
        self.assertFalse(any(c.startswith("rustup") for c in self.calls()))

    def test_check_finds_keg_only_rustup_off_path(self):
        keg = self.root / "opt/rustup/bin"
        keg.mkdir(parents=True)
        (self.bin / "rustup").rename(keg / "rustup")
        (self.state / "rust").write_text("stable-aarch64-apple-darwin")
        result = self.run_check()
        self.assertNotIn("No runtime configured", result.stderr)
        self.assertIn("rustup run stable-aarch64-apple-darwin rustc --version", self.calls())

    def test_check_requires_one_configured_runtime_including_rust(self):
        (self.bin / "rustup").unlink()
        result = self.run_check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No runtime configured", result.stderr)

    def test_unknown_runtime_is_rejected_before_commands(self):
        result = self.run_script("bad")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.log.exists())

    def test_linux_is_rejected_before_installation(self):
        result = self.run_script(FAKE_OS="Linux")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.calls(), ["uname -s"])

    def test_rust_install_failure_stops_provisioning(self):
        result = self.run_script(FAKE_FAIL_RUST="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(c.startswith("mise use") for c in self.calls()))


if __name__ == "__main__":
    unittest.main()
