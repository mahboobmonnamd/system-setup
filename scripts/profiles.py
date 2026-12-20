#!/usr/bin/env python3
"""Compose reviewed top-level Homebrew packages; Homebrew handles dependencies."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BREW = Path("/opt/homebrew/bin/brew")
CATALOGUE = ROOT / "brew/profiles.json"
PACKAGE = re.compile(r"(brew|cask|tap):([a-zA-Z0-9][a-zA-Z0-9_@+./-]*)\Z")
RUNTIME_ORDER = ("rust", "node", "go", "python")
APPROVAL_MODULES = {"containers", "lima", "utm", "claude", "codex", "seyal", "iac"}
# No downloaded code or arbitrary local Brewfile is interpreted by the resolver.
SEYAL = "cask:seyal-org/tap/seyal"


def catalogue():
    return json.loads(CATALOGUE.read_text())


def words(value):
    return sorted(set(value.split()))


def package_identity(value):
    match = PACKAGE.fullmatch(value)
    if not match or ".." in match[2].split("/"):
        raise ValueError(f"Invalid catalogue package: {value!r}")
    return match[1], match[2]


def package_line(value):
    kind, name = package_identity(value)
    options = ", trusted: true" if value == SEYAL else ""
    return f'{kind} "{name}"{options}'


def exclusions(data, tokens):
    """Match reviewed module IDs or unambiguous top-level package names."""
    modules, packages = set(), set()
    known = {package for item in data["modules"].values()
             for field in ("packages", "personal", "work") for package in item.get(field, [])}
    for token in tokens:
        if token in data["modules"]:
            modules.add(token)
            continue
        if token in data["capabilities"]:
            modules.update(data["capabilities"][token])
            continue
        if token == "fzf-git":
            continue  # separately downloaded configuration helper
        matches = {p for p in known if token in (p, package_identity(p)[1],
                                                package_identity(p)[1].rsplit("/", 1)[-1])}
        if len(matches) != 1:
            raise ValueError(f"Unknown or ambiguous SKIP entry {token!r}; use a module, capability or exact brew:/cask:/tap: item from the plan.")
        packages.update(matches)
    return modules, packages


def resolve(data, machine, profiles, capabilities, approved=False, terminal='auto', editor='auto', skip=()):
    if machine not in ("personal", "work"):
        raise ValueError("Choose PROFILE=personal or PROFILE=work explicitly.")
    if not profiles:
        raise ValueError("Choose at least one developer persona (e.g. PROFILES=developer).")
    unknown = set(profiles) - data["profiles"].keys()
    unknown_caps = set(capabilities) - data["capabilities"].keys()
    if unknown or unknown_caps:
        raise ValueError(f"Unknown profiles/capabilities: {', '.join(sorted(unknown | unknown_caps))}")
    if "minimal" in profiles and set(profiles) != {"minimal"}:
        raise ValueError("Minimal is a standalone utility-host profile; choose developer personas instead of mixing it.")
    if terminal not in ("auto", "seyal", "existing"):
        raise ValueError("DEV_TERMINAL must be auto, seyal or existing.")
    if editor not in ("auto", "neovim", "vscode", "existing"):
        raise ValueError("DEV_EDITOR must be auto, neovim, vscode or existing.")
    modules = {"base"}
    selected = set()

    def expand(name, active):
        if name in active:
            raise ValueError(f"Profile composition cycle at {name}")
        if name in selected:
            return
        entry = data["profiles"][name]
        for child in entry.get("profiles", []):
            expand(child, active | {name})
        modules.update(entry.get("modules", []))
        selected.add(name)

    for name in profiles:
        expand(name, set())
    # A persona is a complete recommendation, not an empty checklist.
    # Explicit choices from a persona's alternative group replace that group's
    # recommendations; all other capabilities remain additive.
    recommended = set()
    for name in selected:
        entry = data["profiles"][name]
        if not set(capabilities) & set(entry.get("alternatives", [])):
            recommended.update(entry.get("recommended", []))
    for capability in recommended | set(capabilities):
        modules.update(data["capabilities"][capability])
    # A developer persona has a terminal/editor baseline. Existing tools are
    # a valid choice; a corporate Mac is never implicitly opted into a trusted
    # third-party cask, and minimal is the explicit service-host exception.
    if terminal == "auto":
        terminal = "seyal" if "developer" in selected and machine == "personal" else "existing"
    if editor == "auto":
        editor = "neovim" if "developer" in selected else "existing"
    for tool in (terminal, editor):
        if tool != "existing":
            modules.update(data["capabilities"][tool])
    # Exclude after persona composition so a skip applies to every inherited
    # source; Homebrew itself remains responsible for transitive dependencies.
    skip_modules, skip_packages = exclusions(data, skip)
    requested_runtimes = {r for name in modules for r in data["modules"][name].get("runtimes", [])}
    requested_packages = {p for name in modules for field in ("packages", machine)
                          for p in data["modules"][name].get(field, [])}
    modules -= skip_modules
    packages, runtimes, manual = set(), set(), set()
    effective_modules = set()
    for name in sorted(modules):
        item = data["modules"][name]
        requested = set(item.get("packages", []) + item.get(machine, []))
        retained = requested - skip_packages
        # A tap alone is not useful after its formula/cask was skipped.
        if retained and all(p.startswith("tap:") for p in retained) and retained != requested:
            retained.clear()
        if requested and not retained:
            continue
        effective_modules.add(name)
        packages.update(retained)
        runtimes.update(item.get("runtimes", []))
        manual.update(item.get("manual", []))
    modules = effective_modules
    for package in packages:
        kind, name = package_identity(package)
        parts = name.split("/")
        if kind != "tap" and len(parts) == 3 and f"tap:{parts[0]}/{parts[1]}" in skip_packages:
            raise ValueError(f"SKIP removes the tap required by {package}; omit that package/module as well.")
    # Skipping a manager also excludes its runtime provisioning, even when
    # another selected module still supplies tools such as uv.
    for manager, managed in (("brew:mise", {"node", "go", "python"}), ("brew:rustup", {"rust"})):
        if manager in skip_packages:
            runtimes -= managed
    if terminal == "seyal" and SEYAL not in packages:
        terminal = "existing"
    editor_package = {"neovim": "brew:neovim", "vscode": "cask:visual-studio-code"}.get(editor)
    if editor_package and editor_package not in packages:
        editor = "existing"
    blockers = []
    if machine == "work" and modules & APPROVAL_MODULES and not approved:
        blockers.append("Work policy: " + ", ".join(sorted(modules & APPROVAL_MODULES))
                        + " require employer approval; set WORK_APPROVED=1 only after approval.")
    if "cask:orbstack" in packages and packages & {"brew:docker", "brew:docker-compose", "brew:docker-buildx"}:
        raise ValueError("Choose OrbStack or independent Docker clients, not both.")
    # Refuse ambiguous short names from different taps for the same package kind.
    names = {}
    for package in sorted(packages):
        kind, name = package_identity(package)
        key = (kind, name.rsplit("/", 1)[-1]) if kind != "tap" else (kind, name)
        if key in names and names[key] != name:
            raise ValueError(f"Conflicting package declarations: {names[key]} and {name}")
        names[key] = name
    if runtimes - set(RUNTIME_ORDER):
        raise ValueError("Unknown runtime in catalogue.")
    return {
        "machine": machine, "profiles": sorted(selected),
        "terminal": terminal, "editor": editor,
        "capabilities": sorted(set(capabilities)), "recommended": sorted(recommended), "modules": modules,
        "skip": sorted(set(skip)), "skipped_runtimes": sorted(requested_runtimes - runtimes),
        "skipped_packages": sorted(requested_packages - packages),
        "packages": sorted(packages, key=lambda p: (not p.startswith("tap:"), p)),
        "runtimes": [r for r in RUNTIME_ORDER if r in runtimes], "manual": sorted(manual),
        "blockers": blockers,
    }


def native_mac():
    return platform.system() == "Darwin" and platform.machine() == "arm64"


def brew_env():
    # Bundle's inherited cleanup/skip options can remove packages or silently
    # omit a requested dependency. Never forward any inherited Bundle settings.
    env = {key: value for key, value in os.environ.items()
           if not key.startswith("HOMEBREW_BUNDLE_")}
    return {**env, "HOMEBREW_NO_AUTO_UPDATE": "1", "HOMEBREW_NO_ANALYTICS": "1",
            "HOMEBREW_NO_INSTALL_CLEANUP": "1", "HOMEBREW_BUNDLE_NO_UPGRADE": "1"}


def brew_config_paths():
    # Homebrew's bin/brew reloads these files AFTER reading the process
    # environment. Inspect, do not source or rewrite them.
    if os.environ.get("XDG_CONFIG_HOME"):
        user = Path(os.environ["XDG_CONFIG_HOME"]) / "homebrew"
    elif os.environ.get("HOMEBREW_XDG_CONFIG_HOME"):
        user = Path(os.environ["HOMEBREW_XDG_CONFIG_HOME"]) / "homebrew"
    else:
        user = Path.home() / ".homebrew"
    if not user.is_absolute():
        raise ValueError("Homebrew configuration home must be an absolute path for selective setup.")
    return [Path("/etc/homebrew/brew.env"), BREW.parent.parent / "etc/homebrew/brew.env",
            user / "brew.env"]


def brew_config_blockers():
    blockers = []
    for path in brew_config_paths():
        if not path.exists():
            continue
        if not path.is_file():
            blockers.append(f"Cannot safely inspect Homebrew configuration: {path}")
            continue
        try:
            lines = path.read_text().splitlines()
        except (OSError, UnicodeError):
            blockers.append(f"Cannot safely inspect Homebrew configuration: {path}")
            continue
        for line in lines:
            key, sep, value = line.strip().partition("=")
            if not sep:
                continue
            # Be conservative: older Homebrew may regard any nonempty boolean
            # value as enabled. Config may also redirect the next config file.
            if (key.startswith("HOMEBREW_BUNDLE_") and key != "HOMEBREW_BUNDLE_NO_UPGRADE" and value
                    or key == "HOMEBREW_XDG_CONFIG_HOME" and value
                    or key in {"HOMEBREW_NO_AUTO_UPDATE", "HOMEBREW_NO_INSTALL_CLEANUP",
                               "HOMEBREW_NO_ANALYTICS"} and value.lower() not in {"1", "true", "yes", "on"}):
                blockers.append(f"Review {key} in {path} before selective setup. Configuration was not changed.")
    return blockers


def brew_inventory():
    """Query installed inventory without requesting update, install or cleanup."""
    if not native_mac() or not BREW.is_file():
        return None
    installed = set()
    for kind, args in (("brew", ["list", "--formula", "--full-name"]),
                       ("cask", ["list", "--cask", "--full-name"]), ("tap", ["tap"])):
        result = subprocess.run([str(BREW), *args], env=brew_env(), check=True,
                                capture_output=True, text=True, cwd="/")
        for name in result.stdout.splitlines():
            installed.add(f"{kind}:{name.strip()}")
    return installed


def is_present(package, installed):
    if package in installed:
        return True
    kind, name = package_identity(package)
    # Homebrew can print an official core/cask item qualified or unqualified.
    prefix = {"brew": "homebrew/core/", "cask": "homebrew/cask/"}.get(kind)
    if prefix and f"{kind}:{prefix}{name}" in installed:
        return True
    return False


def engine_conflicts(plan, installed):
    # Existing manual GUI installs count too; never replace/remove an engine.
    packages = set(plan["packages"])
    planned_engine = ("orbstack" if "cask:orbstack" in packages else
                      "colima" if "brew:colima" in packages else None)
    clients = packages & {"brew:docker", "brew:docker-compose", "brew:docker-buildx"}
    if not planned_engine and not clients:
        return []
    apps = {"orbstack": "OrbStack.app", "docker-desktop": "Docker.app",
            "rancher": "Rancher Desktop.app", "podman-desktop": "Podman Desktop.app"}
    engines = set()
    manual_apps = set()
    for engine, app in apps.items():
        if any((base / app).exists() for base in (Path("/Applications"), Path.home() / "Applications")):
            engines.add(engine)
            manual_apps.add(engine)
    for package in installed or ():
        name = package.rsplit("/", 1)[-1].split(":")[-1]
        if name in set(apps) | {"colima", "docker", "podman"}:
            if name == "docker" and package.startswith("brew:"):
                continue  # CLI, not an engine.
            engines.add("docker-desktop" if name == "docker" else name)
    if planned_engine:
        chosen = planned_engine
        conflicts = engines - {chosen}
        if chosen == "orbstack" and chosen in manual_apps and not is_present("cask:orbstack", installed or set()):
            conflicts.add("manually installed OrbStack (not managed by Homebrew)")
        if chosen == "orbstack" and any(is_present(p, installed or set()) for p in
                                        ("brew:docker", "brew:docker-compose", "brew:docker-buildx")):
            conflicts.add("standalone Docker CLI")
        if conflicts:
            return ["Existing engine/client conflicts with " + chosen + ": " + ", ".join(sorted(conflicts))
                    + ". Resolve manually or omit containers; nothing will be removed."]
    if clients and "orbstack" in engines:
        return ["OrbStack already supplies Docker CLI tools; omit container-client."]
    return []


def dock_apps(plan):
    """Logical app IDs for the opt-in Dock; the settings script checks paths."""
    apps = [plan["terminal"]]
    if "cask:visual-studio-code" in plan["packages"]:
        apps.append("vscode")
    if "ios" in plan["modules"]:
        apps.append("ios")
    if "cask:android-studio" in plan["packages"]:
        apps.append("android")
    return apps


def configuration_commands(plan):
    packages = set(plan["packages"])
    if "shell" not in plan["modules"] or "brew:stow" not in packages:
        return []
    configs = ["zsh"]
    if plan["editor"] == "neovim" and {"brew:neovim", "brew:git", "brew:git-delta", "brew:gitleaks"} <= packages:
        configs.append("git")
    if plan["editor"] == "neovim" and "brew:neovim" in packages:
        configs.append("nvim")
    for tool in ("starship", "atuin"):
        if f"brew:{tool}" in packages:
            configs.append(tool)
    if {"brew:lazygit", "brew:git-delta"} <= packages:
        configs.append("lazygit")
    commands = [f"make stow PACKAGES='{' '.join(configs)}'"]
    if "brew:fzf" in packages and "fzf-git" not in plan["skip"]:
        commands.append("bash scripts/install_fzf_git.sh")
    return commands


def describe(plan, installed):
    print(f"Machine policy: {plan['machine']}")
    if native_mac():
        if not BREW.is_file():
            print("Prerequisite: native Homebrew is missing; explicit install uses the existing pinned bootstrap.")
        if subprocess.run(["/usr/bin/xcode-select", "-p"], capture_output=True).returncode:
            print("Prerequisite: install Xcode Command Line Tools before applying.")
    else:
        print("Preview only: installation requires native Apple Silicon macOS.")
    print("Workloads:", " ".join(plan["profiles"]))
    print("Terminal:", plan["terminal"], "| Editor:", plan["editor"])
    print("Curated defaults before exclusions:", " ".join(plan["recommended"]) or "(included in workload)")
    print("Explicit capability overrides/additions:", " ".join(plan["capabilities"]) or "(none)")
    print("Exclusions:", " ".join(plan["skip"]) or "(none)")
    if plan["skip"]:
        print("  Skips omit top-level requests only; already installed tools and Homebrew dependencies are not removed.")
        if plan["skipped_packages"]:
            print("  Omitted package requests:", ", ".join(plan["skipped_packages"]))
    if installed is None:
        print("Homebrew inventory unavailable (native ARM64 Mac/Homebrew required).")
    missing = []
    for package in plan["packages"]:
        status = "unknown" if installed is None else "present" if is_present(package, installed) else "missing"
        if status != "present":
            missing.append(package)
        print(f"  {status:7} {package}")
    print("Selected runtime provisioning:", ", ".join(plan["runtimes"]) or "(none)")
    if plan["skipped_runtimes"]:
        print("  Runtime provisioning skipped:", ", ".join(plan["skipped_runtimes"]))
    if plan["runtimes"]:
        print("  Existing defaults preserved; missing defaults may be configured on explicit install.")
        print("  Package check is not a runtime or SDK smoke test; check project versions separately.")
    for item in plan["manual"]:
        print("  Manual:", item)
    commands = configuration_commands(plan)
    if commands:
        print("  Recommended configuration (separate, review existing files first):")
        for command in commands:
            print("   ", command)
    if "developer" in plan["profiles"]:
        print("  Review make macos-plan; then make macos if the preview is suitable.")
    print("  No dotfile linking, local Brewfile execution, package removal, service/VM startup or login.")
    if installed is not None:
        print("  Inventory uses Homebrew installed-package metadata; Homebrew itself may maintain caches.")
    for conflict in plan["blockers"] + engine_conflicts(plan, installed):
        print("  BLOCKED:", conflict)
    return missing


def install(plan, installed):
    if not native_mac() or os.geteuid() == 0:
        raise ValueError("Installation requires a non-root native Apple Silicon macOS shell.")
    config_blockers = brew_config_blockers()
    if plan["blockers"] or config_blockers or engine_conflicts(plan, installed):
        raise ValueError("Resolve the reported policy, configuration or engine blocker before installation. "
                         + " ".join(config_blockers))
    if BREW.is_file() and not os.access(BREW.parent.parent, os.W_OK):
        raise ValueError("Native Homebrew prefix is not writable by this account. "
                         "Use the authorized Homebrew-owning account; never sudo brew or change ownership automatically.")
    if not plan["packages"]:
        print("No packages selected; no bootstrap or installation needed.")
        return
    # Existing pinned/checksummed installer; never call legacy full bootstrap.
    subprocess.run(["/bin/bash", "-p", str(ROOT / "scripts/bootstrap.sh"), "--prerequisites-only"],
                   check=True, cwd=ROOT)
    config_blockers = brew_config_blockers()
    if config_blockers:
        raise ValueError("Homebrew configuration blocker after prerequisites: " + " ".join(config_blockers))
    actual = brew_inventory()
    if actual is None or engine_conflicts(plan, actual):
        raise ValueError("Inventory unavailable or engine conflict after prerequisites; nothing else installed.")
    with tempfile.TemporaryDirectory(prefix="system-setup-profile-") as tmp:
        manifest = Path(tmp) / "Brewfile"
        manifest.write_text("\n".join(map(package_line, plan["packages"])) + "\n")
        subprocess.run([str(BREW), "bundle", "install", "--no-upgrade", f"--file={manifest}"],
                       check=True, env=brew_env(), cwd="/")
    if plan["runtimes"]:
        subprocess.run(["/bin/bash", str(ROOT / "scripts/native_runtimes.sh"), "install", *plan["runtimes"]],
                       check=True, env={**os.environ, "PATH": f"{BREW.parent}:{os.environ.get('PATH', '')}"},
                       cwd=ROOT)
    print("Selected packages/runtime provisioning completed.")
    print("==> Setup choices")
    print("  Workloads:", " ".join(plan["profiles"]))
    print("  Terminal:", plan["terminal"], "| Editor:", plan["editor"])
    print("  Runtimes:", ", ".join(plan["runtimes"]) or "none (baseline or skipped)")
    print("  Optional choices:", " ".join(plan["capabilities"]) or "none")
    print("  Exclusions:", " ".join(plan["skip"]) or "none")
    print("  Review configuration/manual steps above; package installation does not apply macOS settings.")
    print("  Customize: docs/development-modes.md#selective-development-profiles")
    print("  Verify: repeat the same selectors with make check-profile; then follow docs/install.md#functional-verification.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("profiles", "plan", "install", "check-profile", "dock-selection"))
    args = parser.parse_args()
    data = catalogue()
    if args.action == "profiles":
        for name, info in data["profiles"].items():
            print(f"{name:12} {info['description']}")
        print("Each persona includes a recommended bundle; no capability selection is required.")
        print("Advanced overrides: backend language (node/go/rust/python), mobile platform")
        print("(ios/android/flutter), cloud provider (aws/azure/gcp) replace those defaults.")
        print("Optional additions:", " ".join(sorted(data["capabilities"])))
        print("Default developer persona: Seyal on personal Macs, existing terminal on work Macs; Neovim.")
        print("DEV_TERMINAL=auto|seyal|existing; DEV_EDITOR=auto|neovim|vscode|existing.")
        print("SKIP='atuin flutter' omits selected modules or top-level packages; never uninstalls.")
        print("Module IDs:", " ".join(sorted(data["modules"])))
        print("Choose machine policy PROFILE=personal|work; PROFILES, CAPABILITIES and SKIP are space separated.")
        return 0
    try:
        approved = os.environ.get("WORK_APPROVED", "0")
        if approved not in ("0", "1"):
            raise ValueError("WORK_APPROVED must be 0 or 1.")
        plan = resolve(data, os.environ.get("PROFILE", ""), words(os.environ.get("PROFILES", "developer")),
                       words(os.environ.get("CAPABILITIES", "")), approved == "1",
                       os.environ.get("DEV_TERMINAL", "auto"), os.environ.get("DEV_EDITOR", "auto"),
                       words(os.environ.get("SKIP", "")))
        if args.action == "dock-selection":
            if plan["blockers"]:
                raise ValueError(" ".join(plan["blockers"]))
            print(" ".join(dock_apps(plan)))
            return 0
        if native_mac():
            plan["blockers"].extend(brew_config_blockers())
        installed = None if plan["blockers"] else brew_inventory()
        missing = describe(plan, installed)
        blocked = bool(plan["blockers"] or engine_conflicts(plan, installed))
        if args.action == "install":
            install(plan, installed)
        elif blocked or args.action == "check-profile" and plan["packages"] and (installed is None or missing):
            return 1
        elif args.action == "check-profile":
            print("Package inventory passed; not a functional verification.")
            print("Next: docs/install.md#functional-verification")
        return 0
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        print(f"Profile setup: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
