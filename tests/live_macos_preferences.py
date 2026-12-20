"""Real preferences/recovery drill, only on a disposable GitHub-hosted Mac.

Never run on a personal Mac. No UI restart, personal data upload or guest VM.
"""
import os
from pathlib import Path
import plistlib
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "NSGlobalDomain": {
        "AppleShowAllExtensions": True, "NSAutomaticCapitalizationEnabled": False,
        "NSAutomaticQuoteSubstitutionEnabled": False, "NSAutomaticDashSubstitutionEnabled": False,
        "NSAutomaticSpellingCorrectionEnabled": False, "NSAutomaticPeriodSubstitutionEnabled": False,
        "AppleKeyboardUIMode": 3,
    },
    "com.apple.finder": {
        "FXEnableExtensionChangeWarning": True, "ShowPathbar": True, "ShowStatusBar": True,
        "FXPreferredViewStyle": "Nlsv", "_FXSortFoldersFirst": True, "FXDefaultSearchScope": "SCcf",
    },
    "com.apple.dock": {"show-recents": False, "mru-spaces": False, "show-process-indicators": True},
    "com.apple.screencapture": {"target": "clipboard", "target-screenshot": "clipboard"},
}
KEYS = {domain: set(values) for domain, values in EXPECTED.items()}
KEYS["com.apple.screencapture"].add("location")


def defaults(*args, check=True):
    return subprocess.run(["/usr/bin/defaults", *args], capture_output=True, check=check,
                          env={**os.environ, "LC_ALL": "C"})


def snapshot(domain):
    result = defaults("read", domain, check=False)
    if result.returncode:
        if b"does not exist" in result.stderr.lower():
            return None
        raise RuntimeError(f"Cannot read preference domain {domain}")
    return plistlib.loads(defaults("export", domain, "-").stdout)


def managed():
    return {d: {k: v for k, v in (snapshot(d) or {}).items() if k in keys}
            for d, keys in KEYS.items()}


def restore(directory, domain, absent):
    if absent:
        if snapshot(domain) is not None:
            defaults("delete", domain)
    else:
        path = directory / f"{domain}.plist"
        saved = plistlib.loads(path.read_bytes())
        defaults("import", domain, str(path))
        # Import can leave keys that were not present in the saved domain
        # (observed in the live runner). Remove only known fixture-owned keys
        # that were originally absent; never delete unrelated preferences.
        current = snapshot(domain) or {}
        for key in KEYS[domain] - saved.keys():
            if key in current:
                defaults("delete", domain, key)


def apply(env, *options, preview=False, ok=True):
    target = "macos-plan" if preview else "macos"
    result = subprocess.run(["make", target, *options], cwd=ROOT, env=env,
                            capture_output=True, text=True)
    if (result.returncode == 0) != ok:
        raise RuntimeError(f"{target} unexpectedly {'failed' if ok else 'succeeded'}:\n"
                           + result.stdout + result.stderr)
    return result.stdout


def backups(state):
    return set((state / "system-setup/macos").glob("preferences.*"))


def assert_same(before):
    current = managed()
    for domain in KEYS:
        assert_domain_same(domain, current[domain], before[domain])


def assert_domain_same(domain, actual, expected):
    mismatched = sorted(k for k in actual.keys() | expected.keys()
                        if k not in actual or k not in expected or actual[k] != expected[k])
    assert not mismatched, f"Managed preference mismatch: {domain}: {', '.join(mismatched)}"


def main():
    if (sys.platform != "darwin" or os.geteuid() == 0 or
            os.environ.get("GITHUB_ACTIONS") != "true" or
            os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"):
        sys.exit("Requires a disposable non-root GitHub-hosted macOS runner.")
    with tempfile.TemporaryDirectory(prefix="macos-preferences-") as temp:
        root = Path(temp)
        originals = root / "original"
        originals.mkdir(mode=0o700)
        original = {d: snapshot(d) for d in KEYS}
        for d, data in original.items():
            if data is not None:
                (originals / f"{d}.plist").write_bytes(plistlib.dumps(data))
        original_managed = managed()
        state = root / "state"
        env = {**os.environ, "XDG_STATE_HOME": str(state)}
        # Explicit neutral fixture settings, not caller preferences.
        for var in ("MACOS_SETTINGS", "MACOS_SKIP", "SCREENSHOT_TARGET", "KEY_REPEAT", "HOT_CORNERS",
                    "TRACKPAD_GESTURES", "CURATED_DOCK", "DOCK_SIZE", "DOCK_POSITION", "DOCK_AUTOHIDE",
                    "RELOAD_UI"):
            env.pop(var, None)
        try:
            defaults("write", "com.apple.finder", "ShowPathbar", "-bool", "false")
            defaults("write", "com.apple.dock", "show-recents", "-bool", "true")
            defaults("write", "NSGlobalDomain", "NSAutomaticQuoteSubstitutionEnabled", "-bool", "true")
            defaults("write", "com.apple.screencapture", "target", "-string", "file")
            defaults("write", "com.apple.screencapture", "target-screenshot", "-string", "file")
            sentinel = str(root / "original-screenshot-location")
            defaults("write", "com.apple.screencapture", "location", "-string", sentinel)
            before = managed()
            preview = apply(env, preview=True)
            assert "Screenshot destination: clipboard" in preview
            assert_same(before)
            assert not state.exists(), "Preview must not create backups"
            result = apply(env)
            assert "Screenshot destination: clipboard" in result
            first, = backups(state)
            assert stat.S_IMODE(first.stat().st_mode) == 0o700
            for domain, expected in EXPECTED.items():
                saved = plistlib.loads((first / f"{domain}.plist").read_bytes())
                assert {k: v for k, v in saved.items() if k in KEYS[domain]} == before[domain]
                current = snapshot(domain)
                for k, v in expected.items():
                    assert current[k] == v and type(current[k]) is type(v), f"Unexpected value/type: {domain}/{k}"
            after = managed()
            assert after["com.apple.screencapture"]["location"] == sentinel
            apply(env)
            assert_same(after)
            assert len(backups(state)) == 2
            print("PASS preview, actual preference application, private backups, repeat, clipboard and original file location")

            # Seed contradictory values in each excluded group; verify they stay.
            defaults("write", "com.apple.dock", "show-recents", "-bool", "true")
            defaults("write", "NSGlobalDomain", "NSAutomaticQuoteSubstitutionEnabled", "-bool", "true")
            defaults("write", "com.apple.screencapture", "target", "-string", "file")
            defaults("write", "com.apple.screencapture", "target-screenshot", "-string", "file")
            skipped = managed()
            apply(env, "MACOS_SKIP=dock text screenshots", "SCREENSHOT_TARGET=clipboard")
            assert managed()["com.apple.dock"] == skipped["com.apple.dock"]
            assert managed()["com.apple.screencapture"] == skipped["com.apple.screencapture"]
            assert managed()["NSGlobalDomain"]["NSAutomaticQuoteSubstitutionEnabled"] is True
            before = managed()
            count = len(backups(state))
            apply(env, "MACOS_SKIP=finder text keyboard dock trackpad screenshots")
            assert_same(before)
            assert len(backups(state)) == count
            blocked = root / "not-a-directory"
            blocked.touch()
            apply({**env, "XDG_STATE_HOME": str(blocked)}, ok=False)
            assert_same(before)
            print("PASS exclusions, no-op selection, backup failure before writes")

            # Exercise the documented rollback on the first actual script backup.
            for domain in KEYS:
                restore(first, domain, absent=False)
            for domain in KEYS:
                saved = plistlib.loads((first / f"{domain}.plist").read_bytes())
                assert_domain_same(domain, managed()[domain],
                                   {k: v for k, v in saved.items() if k in KEYS[domain]})
            print("PASS restore from the actual script backup")
        finally:
            errors = []
            for domain, data in original.items():
                try:
                    restore(originals, domain, absent=data is None)
                except (RuntimeError, subprocess.CalledProcessError) as error:
                    errors.append(f"{domain}: {error}")
            if errors:
                raise RuntimeError("Runner preference restore failed: " + "; ".join(errors))
            assert_same(original_managed)
            print("PASS original runner preferences restored")
    print("Live defaults qualification passed; GUI semantics still require manual verification.")


if __name__ == "__main__":
    main()
