"""Real preferences/recovery drill, only on a disposable GitHub-hosted Mac.

Never run on a personal Mac. No UI restart, personal data upload or guest VM.
"""
import os
import math
from pathlib import Path
import plistlib
import shlex
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ALL_GROUPS = "appearance finder text keyboard dock trackpad screenshots saving animations apps battery"
EXPECTED = {
    "NSGlobalDomain": {
        "AppleInterfaceStyleSwitchesAutomatically": False, "AppleReduceDesktopTinting": True,
        "AppleShowAllExtensions": True, "NSAutomaticCapitalizationEnabled": False,
        "NSAutomaticQuoteSubstitutionEnabled": False, "NSAutomaticDashSubstitutionEnabled": False,
        "NSAutomaticSpellingCorrectionEnabled": False, "NSAutomaticPeriodSubstitutionEnabled": False,
        "AppleKeyboardUIMode": 3, "ApplePressAndHoldEnabled": False, "KeyRepeat": 2,
        "InitialKeyRepeat": 15, "com.apple.mouse.tapBehavior": 1,
        "NSNavPanelExpandedStateForSaveMode": True, "NSNavPanelExpandedStateForSaveMode2": True,
        "NSDocumentSaveNewDocumentsToCloud": False, "NSAutomaticWindowAnimationsEnabled": True,
        "NSWindowResizeTime": 0.001,
    },
    "com.apple.finder": {
        "FXEnableExtensionChangeWarning": True, "ShowPathbar": True, "ShowStatusBar": True,
        "FXPreferredViewStyle": "Nlsv", "_FXSortFoldersFirst": True, "FXDefaultSearchScope": "SCcf",
        "NewWindowTarget": "PfLo", "NewWindowTargetPath": f"file://{Path.home()}/Developer/",
        "ShowExternalHardDrivesOnDesktop": True, "ShowRemovableMediaOnDesktop": True,
        "ShowMountedServersOnDesktop": True,
    },
    "com.apple.desktopservices": {"DSDontWriteNetworkStores": True, "DSDontWriteUSBStores": True},
    "com.apple.dock": {
        "show-recents": False, "mru-spaces": False, "show-process-indicators": True,
        "autohide-delay": 0.0, "autohide-time-modifier": 0.4, "showhidden": True,
        "magnification": False, "minimize-to-application": True, "tilesize": 56,
        "orientation": "bottom", "autohide": False,
    },
    "com.apple.driver.AppleBluetoothMultitouch.trackpad": {"Clicking": True, "TrackpadThreeFingerDrag": True},
    "com.apple.AppleMultitouchTrackpad": {"TrackpadThreeFingerDrag": True},
    "com.apple.screencapture": {
        "target": "clipboard", "target-screenshot": "clipboard", "disable-shadow": True,
        "location": str(Path.home() / "Screenshots"),
    },
    "com.apple.ActivityMonitor": {
        "OpenMainWindow": True, "IconType": 5, "ShowCategory": 0,
        "SortColumn": "CPUUsage", "SortDirection": 0,
    },
    "com.apple.print.PrintingPrefs": {"Quit When Finished": True},
    "com.apple.menuextra.battery": {"ShowPercent": "YES"},
}
KEYS = {domain: set(values) for domain, values in EXPECTED.items()}
KEYS["NSGlobalDomain"].add("AppleInterfaceStyle")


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
        # On the runner, just as for real user recovery, remove only introduced
        # keys, not an entire previously absent domain.
        for key in KEYS[domain] & (snapshot(domain) or {}).keys():
            defaults("delete", domain, key)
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
                        if k not in actual or k not in expected or actual[k] != expected[k] or type(actual[k]) is not type(expected[k]))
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
        original_managed = {d: {k: v for k, v in (original[d] or {}).items() if k in KEYS[d]} for d in KEYS}
        new_dirs = [Path.home() / name for name in ("Developer", "Screenshots")
                    if not (Path.home() / name).exists()]
        state = root / "state"
        env = {**os.environ, "XDG_STATE_HOME": str(state)}
        # Explicit neutral fixture settings, not caller preferences.
        for var in ("MACOS_SETTINGS", "MACOS_SKIP", "SCREENSHOT_TARGET", "KEY_REPEAT", "HOT_CORNERS",
                    "TRACKPAD_GESTURES", "CURATED_DOCK", "DOCK_SIZE", "DOCK_POSITION", "DOCK_AUTOHIDE",
                    "RELOAD_UI", "SCREENSHOT_FOLDER", "SCREENSHOT_SHADOW"):
            env.pop(var, None)
        # Defaults are on, but this fixture checks only the keys in EXPECTED.
        env.update({"CURATED_DOCK": "0", "RELOAD_UI": "0"})
        try:
            defaults("write", "NSGlobalDomain", "AppleInterfaceStyle", "-string", "Dark")
            defaults("write", "com.apple.finder", "ShowPathbar", "-bool", "false")
            defaults("write", "com.apple.dock", "show-recents", "-bool", "true")
            defaults("write", "NSGlobalDomain", "NSAutomaticQuoteSubstitutionEnabled", "-bool", "true")
            defaults("write", "com.apple.screencapture", "target", "-string", "file")
            defaults("write", "com.apple.screencapture", "target-screenshot", "-string", "file")
            sentinel = str(root / "original-screenshot-location")
            defaults("write", "com.apple.screencapture", "location", "-string", sentinel)
            before = managed()
            before_domains = {d: snapshot(d) is not None for d in KEYS}
            preview = apply(env, preview=True)
            assert "Screenshot destination: clipboard" in preview
            assert_same(before)
            assert not state.exists(), "Preview must not create backups"
            result = apply(env)
            assert "Screenshot destination: clipboard" in result
            first, = backups(state)
            assert stat.S_IMODE(first.stat().st_mode) == 0o700
            absent_file = first / "absent-domains.txt"
            absent = set(absent_file.read_text().splitlines()) if absent_file.exists() else set()
            assert absent == {d for d in KEYS if not before_domains[d]}
            # Every managed key must be listed as a successful actual command.
            report = result.split("==> All successful setup commands", 1)[1]
            commands = [shlex.split(line.strip()) for line in report.splitlines()
                        if line.strip().startswith("defaults ")]
            assert {tuple(cmd[2:4]) for cmd in commands if cmd[1] == "write"} == {
                (d, k) for d, values in EXPECTED.items() for k in values}
            assert ["defaults", "delete", "NSGlobalDomain", "AppleInterfaceStyle"] in commands
            for domain, expected in EXPECTED.items():
                if domain in absent:
                    assert not (first / f"{domain}.plist").exists()
                    assert not before[domain]
                else:
                    saved = plistlib.loads((first / f"{domain}.plist").read_bytes())
                    assert_domain_same(domain, {k: v for k, v in saved.items() if k in KEYS[domain]}, before[domain])
                current = snapshot(domain)
                for k, v in expected.items():
                    observed = current[k]
                    matches = math.isclose(observed, v, rel_tol=1e-6) if isinstance(v, float) else observed == v
                    assert matches and type(observed) is type(v), f"Unexpected value/type: {domain}/{k}"
            after = managed()
            assert "AppleInterfaceStyle" not in after["NSGlobalDomain"]
            assert after["com.apple.screencapture"]["location"] == str(Path.home() / "Screenshots")
            assert (Path.home() / "Screenshots").is_dir()
            apply(env)
            assert_same(after)
            assert len(backups(state)) == 2
            print("PASS preview, all actual curated preference writes, deletion, summary, private backups and repeat")

            # Override individual recommended values without altering the original file folder.
            defaults("write", "com.apple.screencapture", "location", "-string", sentinel)
            apply(env, "MACOS_SKIP=" + " ".join(group for group in ALL_GROUPS.split() if group != "screenshots"),
                  "SCREENSHOT_FOLDER=preserve", "SCREENSHOT_SHADOW=show")
            assert managed()["com.apple.screencapture"]["location"] == sentinel
            assert managed()["com.apple.screencapture"]["disable-shadow"] is False
            print("PASS clipboard file-folder and shadow overrides")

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
            apply(env, "MACOS_SKIP=" + ALL_GROUPS)
            assert_same(before)
            assert len(backups(state)) == count
            blocked = root / "not-a-directory"
            blocked.touch()
            apply({**env, "XDG_STATE_HOME": str(blocked)}, ok=False)
            assert_same(before)
            print("PASS exclusions, no-op selection, backup failure before writes")

            # Exercise the documented rollback on the first actual script backup.
            for domain in KEYS:
                restore(first, domain, absent=domain in absent)
            assert_same({
                d: {} if d in absent else {k: v for k, v in
                    plistlib.loads((first / f"{d}.plist").read_bytes()).items() if k in KEYS[d]}
                for d in KEYS})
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
            for directory in new_dirs:
                if directory.is_dir() and not directory.is_symlink() and not any(directory.iterdir()):
                    directory.rmdir()
            print("PASS original runner preferences restored")
    print("Live defaults qualification passed; GUI semantics still require manual verification.")


if __name__ == "__main__":
    main()
