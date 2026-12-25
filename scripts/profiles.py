#!/usr/bin/env python3
"""Compose reviewed top-level Homebrew packages; Homebrew handles dependencies."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BREW = Path("/opt/homebrew/bin/brew")
CATALOGUE = ROOT / "brew/profiles.json"
PACKAGE = re.compile(r"(brew|cask|tap):([a-zA-Z0-9][a-zA-Z0-9_@+./-]*)\Z")
RUNTIME_ORDER = ("rust", "node", "go", "python", "zig", "flutter", "java")
APPROVAL_MODULES = {"containers", "lima", "utm", "claude", "codex", "seyal", "iac", "bitwarden", "brave",
                    "google-chrome", "discord", "google-drive", "obsidian", "loop", "claude-desktop", "chatgpt", "finicky", "lock-my-keyboard",
                    "video-tools", "voice-tools"}
# No downloaded code or arbitrary local Brewfile is interpreted by the resolver.
SEYAL = "cask:seyal-org/tap/seyal"
# What each module setup step does, shown in the plan (scripts/media_setup.sh).
SETUP_LABELS = {
    "video": "video (Parakeet model, about 650 MB; HyperFrames agent skills written to ~/.claude/skills and ~/.agents/skills, "
             "and other installed agents' global skill folders)",
    "voice": "voice (Kokoro environment in ~/.venvs/kokoro; Python packages from PyPI)",
}

# Foundation items every setup installs: runtimes and the curated shell depend on them.
FOUNDATION_MANDATORY = ("mise", "shell")
DOCS_URL = "https://mahboobmonnamd.github.io/system-setup/mac-setup/profile-contents/"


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
    url = catalogue().get("tap_urls", {}).get(name) if kind == "tap" else None
    if url:
        options = f', "{url}"'
    return f'{kind} "{name}"{options}'


def known_packages(data):
    return {package for item in data["modules"].values()
            for field in ("packages", "personal", "work") for package in item.get(field, [])}


def match_package(data, token):
    """Catalogue packages named by an exact identity or an unambiguous short name."""
    return {p for p in known_packages(data) if token in (p, package_identity(p)[1],
                                                         package_identity(p)[1].rsplit("/", 1)[-1])}


def exclusions(data, tokens):
    """Match reviewed module IDs or unambiguous top-level package names."""
    modules, packages = set(), set()
    for token in tokens:
        if token in data["modules"]:
            modules.add(token)
            continue
        if token in ("fzf-git", "macos"):
            continue  # separately handled configuration steps
        if token.startswith("config:"):
            if token[7:] not in data["configs"]:
                raise ValueError(f"Unknown configuration in SKIP: {token}")
            continue
        matches = match_package(data, token)
        if len(matches) != 1:
            raise ValueError(f"Unknown or ambiguous SKIP entry {token!r}; use a tool, module or exact brew:/cask:/tap: item from the plan.")
        packages.update(matches)
    return modules, packages


def resolve(data, machine, profiles, tools, approved=False, skip=(), configs=(), installed=None, detect=False):
    """Profiles are presets of catalogue tools; explicit tools are added to them, SKIP removes."""
    if machine not in ("personal", "work"):
        raise ValueError("Choose PROFILE=personal, work or minimal explicitly (for example make plan PROFILE=personal PROFILES=developer), or run make setup first.")
    if not profiles:
        raise ValueError("Choose at least one profile (e.g. PROFILES=developer).")
    # A tool is a catalogue entry or, to take one package without its bundle, a catalogue package name.
    single = {}
    for token in set(tools) - data["modules"].keys():
        matches = match_package(data, token)
        if len(matches) == 1:
            single[token] = matches.pop()
    unknown = (set(profiles) - data["profiles"].keys()) | (set(tools) - data["modules"].keys() - single.keys())
    if unknown:
        raise ValueError(f"Unknown or ambiguous profiles/tools: {', '.join(sorted(unknown))}")
    if "minimal" in profiles and set(profiles) != {"minimal"}:
        raise ValueError("Minimal is a standalone utility-host profile; choose developer profiles instead of mixing it.")
    modules = {"base"} | (set(tools) - single.keys())
    selected = set()

    def expand(name, active):
        if name in active:
            raise ValueError(f"Profile composition cycle at {name}")
        if name in selected:
            return
        entry = data["profiles"][name]
        for child in entry.get("profiles", []):
            expand(child, active | {name})
        modules.update(entry.get("tools", []) + entry.get(machine, []))
        selected.add(name)

    for name in profiles:
        expand(name, set())
    # Exclude after persona composition so a skip applies to every inherited
    # source; Homebrew itself remains responsible for transitive dependencies.
    skip_modules, skip_packages = exclusions(data, skip)
    if "shell" in skip_modules or "brew:mise" in skip_packages:
        raise ValueError("Mise and curated Zsh are mandatory foundation; remove them from SKIP.")
    requested_runtimes = {r for name in modules for r in data["modules"][name].get("runtimes", [])}
    requested_packages = {p for name in modules for field in ("packages", machine)
                          for p in data["modules"][name].get(field, [])}
    modules -= skip_modules
    packages, runtimes, manual = set(), set(), set()
    setup = []
    effective_modules = set()
    for name in sorted(modules):
        item = data["modules"][name]
        requested = set(item.get("packages", []) + item.get(machine, []))
        retained = requested - skip_packages
        # A tap alone is not useful after its formula/cask was skipped.
        if retained and all(p.startswith("tap:") for p in retained) and retained != requested:
            retained.clear()
        if any(key in item for key in ("packages", "personal", "work")) and not retained:
            continue  # nothing of this tool applies here (excluded, or not for this machine)
        effective_modules.add(name)
        packages.update(retained)
        runtimes.update(item.get("runtimes", []))
        manual.update(item.get("manual", []))
        # A setup step needs all of its module's packages; skipping one drops the step.
        step = item.get("setup")
        if step and step not in setup and not set(item.get("packages", [])) & skip_packages:
            setup.append(step)
    modules = effective_modules
    if "minimal" not in profiles and ("brew:mise" not in packages or "shell" not in modules):
        raise ValueError("Mise and curated Zsh are mandatory foundation; remove them from SKIP.")
    gated = set(modules)
    for package in single.values():
        if package in skip_packages:
            continue
        packages.add(package)
        parts = package_identity(package)[1].split("/")
        if package_identity(package)[0] != "tap" and len(parts) == 3 and f"tap:{parts[0]}/{parts[1]}" in known_packages(data):
            packages.add(f"tap:{parts[0]}/{parts[1]}")
        # A package keeps the policy of every bundle that offers it.
        gated |= {name for name, item in data["modules"].items()
                  if package in item.get("packages", []) + item.get(machine, [])}
    config_plan = resolve_configs(data, modules, packages, installed, set(configs), skip, skip_packages,
                                  skip_modules, detect)
    for package in packages:
        kind, name = package_identity(package)
        parts = name.split("/")
        if kind != "tap" and len(parts) == 3 and f"tap:{parts[0]}/{parts[1]}" in skip_packages:
            raise ValueError(f"SKIP removes the tap required by {package}; omit that package/module as well.")
    # Skipping a manager also excludes its runtime provisioning, even when
    # another selected module still supplies tools such as uv.
    for manager, managed in (("brew:mise", {"node", "go", "python", "zig", "flutter", "java"}), ("brew:rustup", {"rust"})):
        if manager in skip_packages:
            runtimes -= managed
    blockers = []
    mac = platform.mac_ver()[0]
    for name in sorted(gated):
        floor = data["modules"][name].get("min_macos")
        if floor and native_mac() and mac and int(mac.split(".")[0]) < floor:
            blockers.append(f"{name} requires macOS {floor} or later.")
    if machine == "work" and gated & APPROVAL_MODULES and not approved:
        blockers.append("Work policy: " + ", ".join(sorted(gated & APPROVAL_MODULES))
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
        "tools": sorted(set(tools)), "modules": modules,
        "skip": sorted(set(skip)), "skipped_runtimes": sorted(requested_runtimes - runtimes),
        "skipped_packages": sorted(requested_packages - packages),
        "packages": sorted(packages, key=lambda p: (not p.startswith("tap:"), p)),
        "runtimes": [r for r in RUNTIME_ORDER if r in runtimes], "manual": sorted(manual),
        "setup": setup, "blockers": blockers, **config_plan,
        "macos": "macos" not in skip and any(data["profiles"][p].get("macos") for p in selected),
    }


def requires(entry):
    """Packages a configuration needs: its own tools and Stow; other configurations come from `needs`."""
    return [*entry.get("tools", []), "brew:stow"]


def resolve_configs(data, modules, packages, installed, explicit, skip, skip_packages,
                    skip_modules=frozenset(), detect=False, targeted=False):
    """Select curated Stow packages.

    A configuration applies when a selected module or a planned tool calls for it
    (and, with detect, an already installed tool). Configurations it needs follow
    automatically unless excluded; one whose prerequisites are missing is reported
    and dropped, never half-applied. Excluding a foundation module also excludes
    the configuration that module alone provides. In targeted mode (configure only)
    nothing is added to the install plan: missing prerequisites are an error.
    """
    table = data["configs"]
    excluded = {t[7:] for t in skip if t.startswith("config:")}
    excluded |= {name for name, entry in table.items()
                 if entry.get("modules") and not entry.get("tools") and set(entry["modules"]) <= set(skip_modules)}
    # An excluded tool (or one a configuration needs) excludes that configuration, even if installed.
    skipped_tools = set(skip_packages) - {"brew:stow"}
    excluded |= {name for name, entry in table.items() if set(requires(entry)) & skipped_tools}
    unknown = explicit - table.keys()
    if unknown:
        raise ValueError(f"Unknown configuration: {', '.join(sorted(unknown))}")
    if explicit & excluded:
        raise ValueError(f"Configuration both requested and excluded: {', '.join(sorted(explicit & excluded))}")

    def closure(names):
        out = set()
        for name in names:
            if name not in out:
                out.add(name)
                out |= closure(table[name].get("needs", []))
        return out

    wanted = closure(explicit)
    if wanted & excluded:
        raise ValueError("A requested configuration needs an excluded one: " + ", ".join(sorted(wanted & excluded)))

    def has(package):
        if package in packages:
            return True
        return is_present(package, installed) if installed is not None else targeted

    if not targeted:
        for name in wanted:
            packages.update(requires(table[name]))

    def triggered(entry):
        if set(entry.get("modules", [])) & modules:
            return True
        return any(t in packages or (detect and installed is not None and is_present(t, installed))
                   for t in entry.get("tools", []))

    candidates = set(wanted)
    for name, entry in table.items():
        if triggered(entry):
            candidates |= closure([name])
    notes = []
    candidates -= excluded
    if candidates and "brew:stow" in skip_packages:
        raise ValueError("GNU Stow is required to apply configurations; keep it, or exclude them with SKIP='config:NAME'.")
    changed = True
    while changed:
        changed = False
        for name in sorted(candidates):
            entry = table[name]
            missing = [r for r in requires(entry) if not has(r)]
            missing += [f"config:{n}" for n in entry.get("needs", []) if n not in candidates]
            if missing:
                if targeted and name in wanted:
                    raise ValueError(f"Configuration {name} needs {', '.join(missing)}; install or select it first.")
                candidates.discard(name)
                notes.append(f"{name}: skipped, needs {', '.join(missing)}")
                changed = True
    ordered = []

    def visit(name):
        if name in candidates and name not in ordered:
            for dependency in table[name].get("needs", []):
                visit(dependency)
            ordered.append(name)

    for name in table:
        visit(name)
    return {"configs": ordered, "config_notes": sorted(set(notes)), "excluded_configs": sorted(excluded)}


def targeted_configs(data, names, installed, skip=()):
    """Configurations for `make configure CONFIGS=...`: only the named tools, no install plan."""
    detect = "installed" in names
    explicit = set(names) - {"installed"}
    skip_modules, skip_packages = exclusions(data, skip)
    return resolve_configs(data, set(), set(), installed, explicit, skip, skip_packages, skip_modules,
                           detect, targeted=True)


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
    apps = ["seyal" if SEYAL in plan["packages"] else "existing"]
    if "cask:visual-studio-code" in plan["packages"]:
        apps.append("vscode")
    if "ios" in plan["modules"]:
        apps.append("ios")
    if "cask:android-studio" in plan["packages"]:
        apps.append("android")
    return apps


def stow_bin():
    for candidate in (shutil.which("stow"), str(BREW.parent / "stow")):
        if candidate and Path(candidate).exists():
            return candidate
    return None


def config_status(name):
    """Read-only preview of one Stow package: linked, will link or a conflict."""
    stow = stow_bin()
    if not (ROOT / "stow" / name).is_dir():
        return "CONFLICT: package missing from this checkout"
    if not stow:
        return "stow not installed yet"
    # Match scripts/stow_dotfiles.sh: local Git identities/signers are not
    # managed dotfiles, and shared directories must not be folded.
    result = subprocess.run([stow, "-n", "-v", f"--dir={ROOT / 'stow'}", f"--target={Path.home()}",
                             "--no-folding", r"--ignore=(^|/)identity-(personal|work)\.gitconfig$",
                             r"--ignore=(^|/)allowed_signers$", name],
                            capture_output=True, text=True, cwd="/")
    if result.returncode:
        lines = result.stderr.strip().splitlines()
        # Prefer the actual conflicting target to Stow's generic warning.
        detail = next((line.strip() for line in lines if "existing target" in line.lower()), None)
        if detail is None:
            detail = next((line.strip() for line in lines if "conflict" in line.lower()),
                          lines[0] if lines else "")
        return f"CONFLICT, nothing will be replaced: {detail}"
    return "will link" if "LINK:" in result.stdout + result.stderr else "linked"


def remote_default_agents(plan):
    """Only selected native Personal agent packages receive defaults."""
    if plan["machine"] != "personal":
        return []
    return [name for name, package in (("Claude Code", "cask:claude-code"), ("Codex", "cask:codex"))
            if package in plan["packages"]]


def unique_json_object(pairs):
    values = {}
    for key, value in pairs:
        if key in values:
            raise ValueError("duplicate JSON key")
        values[key] = value
    return values


def has_extra_file_protection(path, info):
    # Replacing an inode cannot silently discard metadata beyond POSIX mode.
    if info.st_nlink != 1 or getattr(info, "st_flags", 0) or stat.S_IMODE(info.st_mode) & 0o7000:
        return True
    if sys.platform == "darwin":
        # BSD ls marks extended attributes (@) and ACLs (+) after the mode.
        result = subprocess.run(["/bin/ls", "-ld", str(path.absolute())],
                                env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"},
                                capture_output=True, text=True, check=True)
        fields = result.stdout.split()
        return not fields or len(fields[0]) != 10
    return bool(os.listxattr(path, follow_symlinks=False)) if hasattr(os, "listxattr") else False


def seed_remote_default(path, key):
    """Seed an absent preference without replacing linked or invalid settings."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        info = None
    if info is not None and (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()):
        raise ValueError("settings must be a regular user-owned file")
    original = path.read_bytes() if info is not None else None
    settings = json.loads(original, object_pairs_hook=unique_json_object) if original is not None else {}
    if not isinstance(settings, dict):
        raise ValueError("settings must be a JSON object")
    if key in settings:
        return False  # Includes explicit false and any newer preference value.
    if info is not None and has_extra_file_protection(path, info):
        raise ValueError("settings have extra file protections or hard links")
    settings[key] = True
    content = json.dumps(settings, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".settings.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(content)
            if info is not None:
                if os.fstat(out.fileno()).st_gid != info.st_gid:
                    os.fchown(out.fileno(), -1, info.st_gid)
                os.fchmod(out.fileno(), stat.S_IMODE(info.st_mode) & 0o777)
        if info is None:
            # Do not overwrite a preference created since the initial read.
            os.link(temporary, path)
        else:
            current = path.lstat()
            if (current.st_dev, current.st_ino, current.st_mode, current.st_uid,
                    current.st_gid, current.st_mtime_ns, current.st_size) != (
                    info.st_dev, info.st_ino, info.st_mode, info.st_uid,
                    info.st_gid, info.st_mtime_ns, info.st_size) or (
                    has_extra_file_protection(path, current) or path.read_bytes() != original):
                raise ValueError("settings changed during setup; retry when agents are idle")
            os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return True


def apply_remote_defaults(plan):
    """No invocation of an agent or daemon; apply after confirmed native setup only."""
    agents = remote_default_agents(plan)
    if not agents or not native_mac() or os.geteuid() == 0:
        return False
    home = Path.home()
    targets = {
        "Claude Code": (Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude").expanduser()
                        / "settings.json", "remoteControlAtStartup"),
        "Codex": (Path(os.environ.get("CODEX_HOME") or home / ".codex").expanduser()
                  / "app-server-daemon/settings.json", "remoteControlEnabled"),
    }
    failed = False
    for name in agents:
        path, key = targets[name]
        try:
            changed = seed_remote_default(path, key)
            print(f"{name}: " + ("remote control default enabled for future sessions."
                                 if changed else "existing remote control preference kept."))
        except (OSError, UnicodeError, ValueError, subprocess.CalledProcessError):
            failed = True
            # JSON parse and filesystem errors can contain private data/paths.
            print(f"{name}: remote control preference not applied; check the settings file "
                  "and retry when agents are idle.", file=sys.stderr)
    return failed


def describe_remote_defaults(plan):
    agents = remote_default_agents(plan)
    if agents:
        print("  Remote control defaults (make setup only): " + ", ".join(agents)
              + "; seed missing preferences only. Close active agents and stop Codex daemon before setup; no launch or pairing.")


def config_steps(plan):
    """Configuration actions in dependency order."""
    steps = [f"link Stow packages: {' '.join(plan['configs'])}"] if plan["configs"] else []
    if plan["configs"] and "zsh" in plan["configs"] and "brew:fzf" in plan["packages"] and "fzf-git" not in plan["skip"]:
        steps.append("install the reviewed fzf-git script (only with a Zsh login shell)")
    return steps


def describe(plan, installed):
    print(f"Machine policy: {plan['machine']}")
    if native_mac():
        if not BREW.is_file():
            print("Prerequisite: native Homebrew is missing; explicit install uses the existing pinned bootstrap.")
        if subprocess.run(["/usr/bin/xcode-select", "-p"], capture_output=True).returncode:
            print("Prerequisite: install Xcode Command Line Tools before applying.")
    else:
        print("Preview only: installation requires native Apple Silicon macOS.")
    print("Profiles:", " ".join(plan["profiles"]))
    print("Added tools:", " ".join(plan["tools"]) or "(none)")
    print("Exclusions:", " ".join(plan["skip"]) or "(none)")
    if plan["skip"]:
        print("  Skips omit top-level requests only; already installed tools and Homebrew dependencies are not removed.")
        if plan["skipped_packages"]:
            print("  Omitted package requests:", ", ".join(plan["skipped_packages"]))
    if installed is None:
        print("Homebrew inventory unavailable (native ARM64 Mac/Homebrew required).")
    missing = []
    print("Installation:")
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
    if plan["setup"]:
        print("Setup steps:", ", ".join(SETUP_LABELS[step] for step in plan["setup"]))
    for item in plan["manual"]:
        print("  Manual:", item)
    print("Configuration (existing files are never replaced; conflicts stop that package):")
    unclean = []
    for name in plan["configs"]:
        status = config_status(name)
        if status != "linked":
            unclean.append(name)
        print(f"  {name:10} {status}  - {catalogue()['configs'][name]['description']}")
    for note in plan["config_notes"]:
        print("  Not applied:", note)
    if not plan["configs"]:
        print("  (none)")
    for step in config_steps(plan)[1:]:
        print("  Then:", step)
    print("macOS preferences:", "previewed by make macos-plan; setup applies them the first time only (MACOS_APPLY=0 or 1 overrides)"
          if plan["macos"] else "not selected")
    describe_remote_defaults(plan)
    print("  No package removal, service/VM startup or login.")
    if installed is not None:
        print("  Inventory uses Homebrew installed-package metadata; Homebrew itself may maintain caches.")
    for conflict in plan["blockers"] + engine_conflicts(plan, installed):
        print("  BLOCKED:", conflict)
    return missing, unclean


INSTALLING = []  # set once installation has begun, so a cancel can say it may be incomplete


def install(plan, installed):
    """Returns a problem message when the optional media setup did not finish, else ''."""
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
        return ""
    INSTALLING.append(True)
    # Existing pinned/checksummed prerequisites installer.
    subprocess.run(["/bin/bash", "-p", str(ROOT / "scripts/bootstrap.sh")],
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
    problem = ""
    if plan["setup"] and subprocess.run(["/bin/bash", str(ROOT / "scripts/media_setup.sh"), *plan["setup"]],
                                        env={**os.environ, "PATH": f"{BREW.parent}:{os.environ.get('PATH', '')}"},
                                        cwd=ROOT).returncode:
        problem = "AI video setup did not finish; rerun: bash scripts/media_setup.sh " + " ".join(plan["setup"])
    print("Selected packages/runtime provisioning completed." if not problem else
          "Selected packages/runtime provisioning completed, except the AI video setup.")
    return problem


def run_configuration(plan, installed):
    """Link the resolved Stow packages one at a time, dependencies first.

    Stow never replaces an existing file, so a conflict stops only that package
    and the packages that need it. Returns the names that were not applied.
    """
    if not plan["configs"]:
        print("No configurations selected.")
        return []
    if not stow_bin():
        raise ValueError("GNU Stow is missing; run make setup or make install first.")
    table = catalogue()["configs"]
    if installed is not None:
        for name in plan["configs"]:
            absent = [r for r in requires(table[name]) if not is_present(r, installed)]
            if absent:
                raise ValueError(f"Configuration {name} needs {', '.join(absent)}; run make install or make setup first.")
    env = {**os.environ, "PATH": f"{BREW.parent}:{os.environ.get('PATH', '')}"}
    failed = []
    for name in plan["configs"]:
        if set(table[name].get("needs", [])) & set(failed):
            failed.append(name)
            print(f"Skipped {name}: it needs a configuration that was not applied.")
        elif subprocess.run(["/bin/bash", str(ROOT / "scripts/stow_dotfiles.sh")], env={**env, "PACKAGES": name},
                            cwd=ROOT).returncode:
            failed.append(name)
    if "zsh" in plan["configs"] and "zsh" not in failed and "brew:fzf" in plan["packages"] and "fzf-git" not in plan["skip"]:
        if subprocess.run(["/bin/bash", str(ROOT / "scripts/install_fzf_git.sh")], env=env, cwd=ROOT).returncode:
            failed.append("fzf-git")
    return failed


def not_applied(failed):
    configs = [name for name in failed if name != "fzf-git"]
    parts = []
    if configs:
        parts.append("Not applied: " + ", ".join(configs) + ". Move aside or merge the conflicting existing files "
                     "(a local Git override can live in ~/.gitconfig.local), then rerun make configure. If those "
                     "paths are links into another checkout of this repository, run make setup from that checkout.")
    if "fzf-git" in failed:
        parts.append("The fzf-git script was not installed (it is downloaded); rerun make configure to retry.")
    return " ".join(parts)


# --- Remembered selection -------------------------------------------------------
LISTS = {"PROFILES": "profiles", "TOOLS": "tools", "SKIP": "skip", "CONFIGS": "configs", "MACOS_SKIP": "macos_skip"}
REMOVED = {"DEV_TERMINAL": "Seyal is optional now: add it with TOOLS=seyal",
           "DEV_EDITOR": "keep your editor with SKIP=neovim, or add Visual Studio Code with TOOLS=vscode",
           "CAPABILITIES": "use TOOLS, which adds to a profile (SKIP removes a profile default); it no longer replaces"}


def reject_removed(environ):
    for name, hint in REMOVED.items():
        if environ.get(name, "").strip():
            raise ValueError(f"{name} was removed: {hint}.")
SCALARS = {"PROFILE": "machine"}
DEFAULTS = {"machine": "", "profiles": ["developer"], "tools": [], "skip": [], "configs": [], "macos_skip": []}


def selection_path():
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "system-setup/selection.json"


def load_selection():
    path = selection_path()
    if not path.is_file():
        return {}
    try:
        saved = json.loads(path.read_text())
        if not isinstance(saved, dict) or set(saved) - set(DEFAULTS):
            raise ValueError("unexpected fields; capabilities/add became tools, terminal/editor were removed")
        for key, value in saved.items():
            if not isinstance(value, type(DEFAULTS[key])):
                raise ValueError(f"invalid {key}")
        return saved
    except (OSError, ValueError) as error:
        raise ValueError(f"Cannot read saved selection {path} ({error}); fix or delete it.")


def save_selection(sel):
    """Local, untracked and without anything approved; WORK_APPROVED is never remembered."""
    path = selection_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_suffix(".tmp")
    fd = os.open(scratch, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        json.dump({key: sel[key] for key in DEFAULTS}, handle, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(scratch, path)
    return path


def build_selection(data, environ):
    """Defaults < saved selection < variables given now. `none` clears a list; ADD extends it."""
    reject_removed(environ)
    sel = {key: list(value) if isinstance(value, list) else value for key, value in DEFAULTS.items()}
    inherited = {}
    if environ.get("FRESH") != "1":
        inherited = load_selection()
        sel.update(inherited)
        stale = [t for t in sel["skip"] if t in (*FOUNDATION_MANDATORY, "brew:mise")]
        if stale:
            sel["skip"] = [t for t in sel["skip"] if t not in stale]
            print(f"Ignoring {' '.join(stale)} in the remembered skip list: mise and curated Zsh are always included.")
    for name, key in LISTS.items():
        if environ.get(name, "").strip():
            sel[key] = [] if environ[name].strip() == "none" else words(environ[name])
    for name, key in SCALARS.items():
        if environ.get(name, "").strip():
            sel[key] = environ[name].strip()
    # PROFILE=minimal is the Minimal machine of the interactive choice: personal rules, the minimal profile.
    minimal_machine = environ.get("PROFILE", "").strip() == "minimal"
    if minimal_machine:
        if environ.get("PROFILES", "").strip() not in ("", "minimal"):
            raise ValueError("PROFILE=minimal cannot be combined with PROFILES; choose PROFILE=personal or work for developer profiles.")
        sel["machine"], sel["profiles"] = "personal", ["minimal"]
    # A fresh minimal host must not silently inherit another selection's extras.
    leftovers = {key: sel[key] for key in ("tools", "skip", "configs")
                 if inherited.get(key) and not environ.get(key.upper(), "").strip()}
    if (environ.get("PROFILES", "").strip() or minimal_machine) and sel["profiles"] == ["minimal"] and leftovers:
        raise ValueError(f"The remembered selection also has {leftovers}. For a fresh minimal host use FRESH=1; "
                         "to keep or clear them say so (TOOLS=none SKIP=none CONFIGS=none).")
    for token in words(environ.get("ADD", "")):
        if token in data["profiles"]:
            sel["profiles"] = sorted(set(sel["profiles"]) | {token})
        elif token in data["modules"]:
            sel["tools"] = sorted(set(sel["tools"]) | {token})
        elif token in data["configs"]:
            sel["configs"] = sorted(set(sel["configs"]) | {token})
        elif len(match_package(data, token)) == 1:
            sel["tools"] = sorted(set(sel["tools"]) | {token})
        else:
            raise ValueError(f"ADD: unknown profile, tool or configuration {token!r}")
        sel["skip"] = [t for t in sel["skip"] if t not in (token, f"config:{token}")]
    return sel, bool(inherited)


def plan_from(data, sel, approved=False, installed=None):
    configs = [c for c in sel["configs"] if c != "installed"]
    return resolve(data, sel["machine"], sel["profiles"], sel["tools"], approved, sel["skip"], configs,
                   installed, "installed" in sel["configs"])


# --- Interactive selection ----------------------------------------------------------
def ask(prompt, default=""):
    reply = input(f"{prompt}{f' [{default}]' if default else ''}: ").strip()
    return reply or default


def confirm(prompt, default=False):
    reply = ask(f"{prompt} ({'Y/n' if default else 'y/N'})").lower()
    return default if not reply else reply in ("y", "yes")


def ask_names(prompt, valid, default=""):
    """Names or their menu numbers (1-based, in the order of `valid`), each optionally prefixed + or -."""
    order = list(valid)
    while True:
        names = []
        for token in words(ask(prompt, default)):
            sign, body = (token[0], token[1:]) if token[0] in "+-" else ("", token)
            names.append(sign + (order[int(body) - 1] if body.isdigit() and 0 < int(body) <= len(order) else body))
        bad = [n.lstrip("+-") for n in names if n.lstrip("+-") not in valid]
        if not bad:
            return names
        print(f"  Unknown: {', '.join(bad)}")


def checklist(title, rows, selected, single=False):
    """Arrow keys and Space in a terminal. Rows are (name, label); a name of None is a heading.
    Returns the chosen names, or None when there is no usable terminal (the numbered prompts then apply)."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()) or os.environ.get("TERM", "dumb") == "dumb" \
            or os.environ.get("PLAIN_PROMPTS"):
        return None
    try:
        import curses
    except ImportError:
        return None
    try:
        chosen = curses.wrapper(_checklist, title, rows, set(selected), single)
    except curses.error:
        return None
    labels = {name: label.split("  ")[0].strip() for name, label in rows if name}
    print(f"  {title}:", ", ".join(labels[n] for n in (n for n, _ in rows if n in chosen)) or "(none)")
    return [name for name, _ in rows if name in chosen]


def _checklist(screen, title, rows, chosen, single):
    import curses
    curses.curs_set(0)
    cursor = [i for i, (name, _) in enumerate(rows) if name]
    at, top = 0, 0
    if single:
        at = next((n for n, i in enumerate(cursor) if rows[i][0] in chosen), 0)
    while True:
        height, width = screen.getmaxyx()
        room = max(height - 3, 1)
        row = cursor[at]
        top = min(max(top, row - room + 1), row)
        screen.erase()
        screen.addnstr(0, 0, title, width - 1, curses.A_BOLD)
        screen.addnstr(1, 0, "Up/Down move   Space " + ("choose" if single else "select or clear") + "   Enter confirm",
                       width - 1, curses.A_DIM)
        for line, (name, label) in enumerate(rows[top:top + room]):
            if name is None:
                text, style = f" {label}", curses.A_BOLD
            else:
                mark = ("(*)" if name in chosen else "( )") if single else ("[x]" if name in chosen else "[ ]")
                text = f"  {mark} {label}"
                style = curses.A_REVERSE if top + line == row else curses.A_NORMAL
            screen.addnstr(line + 2, 0, text, width - 1, style)
        screen.addnstr(height - 1, 0, f"Full details: {DOCS_URL}", width - 1, curses.A_DIM)
        screen.refresh()
        key = screen.getch()
        if key in (curses.KEY_UP, ord("k")):
            at = (at - 1) % len(cursor)
        elif key in (curses.KEY_DOWN, ord("j")):
            at = (at + 1) % len(cursor)
        elif key == ord(" "):
            name = rows[row][0]
            if single:
                chosen = {name}
            else:
                chosen ^= {name}
        elif key in (10, 13, curses.KEY_ENTER):
            if single:
                chosen = {rows[row][0]}
            return chosen
        elif key in (27, ord("q")):
            raise KeyboardInterrupt


def menu(items, selected=()):
    for number, (name, text) in enumerate(items.items(), 1):
        print(f"  {number:2}. [{'x' if name in selected else ' '}] {text}")


def prompt_selection(data, sel, installed):
    print(f"What each choice installs: {DOCS_URL}")
    print("==> 1. Machine setup")
    machines = data["machines"]
    current = "minimal" if sel["profiles"] == ["minimal"] else sel["machine"] or "personal"
    picked = checklist("1. Machine setup", [(n, f"{n.capitalize():9} {t}") for n, t in machines.items()],
                       [current], single=True)
    if picked is None:
        for number, (name, text) in enumerate(machines.items(), 1):
            print(f"  {number}. {name.capitalize():9} {text}")
    choice = picked[0] if picked else ask_names("Choose one", machines, current)[0]
    if choice not in machines:
        raise ValueError("Choose personal, work or minimal.")
    if choice == "minimal":
        sel["profiles"] = ["minimal"]
        rules = [("personal", "Personal  your own Mac"), ("work", "Work      an employer's Mac")]
        picked = checklist("Optional tools follow the rules of", rules, [sel["machine"] or "personal"], single=True)
        if picked is None:
            print("  Optional tools follow the rules of:  1. personal   2. work (an employer's Mac)")
        sel["machine"] = picked[0] if picked else ask_names(
            "Choose one", ["personal", "work"], sel["machine"] or "personal")[0]
    else:
        sel["machine"] = choice
        if sel["profiles"] == ["minimal"]:
            sel["profiles"] = ["developer"]
        print("==> 2. Developer profiles (choose any number; each adds to the developer foundation)")
        profiles_ = {n: i["description"] for n, i in data["profiles"].items() if n != "minimal"}
        rows = [(n, f"{data['profiles'][n]['title']:10} {text}") for n, text in profiles_.items()]
        picked = checklist("2. Developer profiles (each adds to the developer foundation)", rows, sel["profiles"])
        if picked is not None:
            sel["profiles"] = picked or ["developer"]
        else:
            menu(dict(rows), sel["profiles"])
            chosen = ask_names("Profiles by number or name (-N removes), Enter to keep", profiles_,
                               " ".join(sel["profiles"]))
            plain = [n for n in chosen if n[0] not in "+-"]
            kept = plain or sel["profiles"]
            kept = [n for n in kept if f"-{n}" not in chosen] + [n[1:] for n in chosen if n[0] == "+"]
            sel["profiles"] = sorted(set(kept)) or ["developer"]
    plan = plan_from(data, sel, True)
    options = [name for names in data["categories"].values() for name in names
               if name not in FOUNDATION_MANDATORY]
    rows = []
    for category, names in data["categories"].items():
        rows.append((None, category))
        rows += [(n, f"{data['modules'][n]['title']:28} {data['modules'][n]['purpose']}")
                 for n in names if n in options]
    picked = checklist("3. Optional tools (your profiles and machine defaults are already ticked; change any)",
                       rows, plan["modules"])
    if picked is not None:
        tokens = [f"-{n}" for n in options if n in plan["modules"] and n not in picked] + \
                 [n for n in picked if n not in plan["modules"]]
    else:
        print("==> 3. Optional tools ([x] is already included by your profiles and machine defaults; change any)")
        number = 0
        for category, names in data["categories"].items():
            print(f" {category}")
            for name in (n for n in names if n in options):
                number += 1
                item = data["modules"][name]
                print(f"  {number:2}. [{'x' if name in plan['modules'] else ' '}] {item['title']:28} {item['purpose']}")
        tokens = ask_names("Add by number or name (several allowed), -N removes, Enter for none", options)
    for token in tokens:
        name = token.lstrip("+-")
        if token.startswith("-"):
            sel["tools"] = [t for t in sel["tools"] if t != name]
            if name in plan_from(data, sel, True)["modules"]:  # still in a profile preset: exclude it
                sel["skip"].append(name)
        else:
            sel["skip"] = [t for t in sel["skip"] if t != name]
            sel["tools"] = sorted(set(sel["tools"]) | {name})
    sel["skip"] = sorted(set(sel["skip"]))
    if confirm("Review foundation and configuration choices (advanced)"):
        prompt_advanced(data, sel, installed)
    return sel, ask_approval(data, sel, installed)


def ask_approval(data, sel, installed):
    """On a work Mac, ask once about the approval-gated choices; the answer lasts for this run only."""
    if sel["machine"] != "work" or approval():
        return approval()
    gated = sorted(set(plan_from(data, sel, True, installed)["modules"]) & APPROVAL_MODULES)
    if not gated:
        return False
    print("==> Employer approval")
    print("These need your employer's approval on a work Mac:",
          ", ".join(data["modules"][m]["title"] for m in gated) + ".")
    if confirm("Has your employer approved all of them (asked every run, never saved)"):
        return True
    for name in gated:
        if name in sel["tools"]:
            sel["tools"] = [t for t in sel["tools"] if t != name]
        else:
            sel["skip"] = sorted(set(sel["skip"]) | {name})
    print("Left out for now. Run make setup again after approval to add them.")
    return False


def prompt_advanced(data, sel, installed):
    foundation = data["foundation"]
    optional = {n: t for n, t in foundation.items() if n not in FOUNDATION_MANDATORY}
    if sel["profiles"] != ["minimal"]:
        print("Always included: " + ", ".join(FOUNDATION_MANDATORY) + " (Mise runs the language runtimes; curated Zsh is the shell)")
    included = [n for n in optional if n not in sel["skip"]]
    rows = [(n, f"{n:8}  {text}") for n, text in optional.items()]
    picked = checklist("Foundation (installed by default; untick to exclude)", rows, included)
    if picked is not None:
        excluded = [n for n in optional if n not in picked]
    else:
        print("==> Foundation (installed by default; [x] is included; exclude by number or name)")
        menu(optional, included)
        excluded = ask_names("Exclude foundation components", optional, " ".join(
            t for t in sel["skip"] if t in optional))
    # Configurations (dotfile packages) follow the foundation and tool choices; no separate prompt.
    kept = [t for t in sel["skip"] if t not in foundation]
    sel["skip"] = sorted(set(kept + excluded))


# --- Setup steps after packages and configuration -----------------------------------------
def selection_env(sel):
    return {**os.environ, "PROFILE": sel["machine"], "PROFILES": " ".join(sel["profiles"]),
            "TOOLS": " ".join(sel["tools"]), "SKIP": " ".join(sel["skip"]),
            "CONFIGS": " ".join(sel["configs"]), "MACOS_SKIP": " ".join(sel["macos_skip"])}


def git_setup_env(plan, link_ssh=False):
    """Only the Git/SSH configuration the plan applies. The curated SSH config is opt-in: it is added
    only when identity setup runs (it creates the key that config selects) and config:ssh is not excluded."""
    configs = [c for c in plan["configs"] if c in ("git", "ssh")]
    if link_ssh and "ssh" not in configs and "config:ssh" not in plan["skip"]:
        configs.append("ssh")
    # git_setup.sh needs Homebrew's stow, which is not on a fresh Mac's PATH.
    return {**os.environ, "PATH": f"{BREW.parent}:{os.environ.get('PATH', '')}",
            "GIT_SETUP_CONFIGS": " ".join(configs)}


def git_check(plan):
    """0 verified, 1 configured but not effective, 3 not set up yet (see scripts/git_setup.sh)."""
    return subprocess.run(["/bin/bash", str(ROOT / "scripts/git_setup.sh"), "--check", plan["machine"]],
                          env=git_setup_env(plan, link_ssh=True)).returncode


def identity_consent(plan, interactive):
    if "git" not in plan["configs"] or git_check(plan) == 0:
        return False
    return interactive and confirm(f"Set up your {plan['machine']} Git identity, SSH key and signing after installation")


def identity_step(plan, consent):
    """Returns True when the identity setup was needed and failed; setup then carries on."""
    if "git" not in plan["configs"] or git_check(plan) == 0:
        return False
    if consent:
        if subprocess.run(["/bin/bash", str(ROOT / "scripts/git_setup.sh"), plan["machine"]],
                          env=git_setup_env(plan, link_ssh=True)).returncode:
            print(f"Git identity setup did not finish. Rerun: bash scripts/git_setup.sh {plan['machine']}", file=sys.stderr)
            return True
    else:
        print(f"Next: bash scripts/git_setup.sh {plan['machine']}  (Git identity, SSH key and signing)")
    return False


def macos_marker():
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local/state")
    return Path(base) / "system-setup/macos/preferences-applied"


def macos_consent(plan, sel, interactive):
    """Preview the macOS preferences and ask separately whether to apply them after installation."""
    if not plan["macos"] or not native_mac():
        return False
    subprocess.run(["/bin/bash", str(ROOT / "scripts/macos.sh"), "--plan"], env=selection_env(sel), check=True)
    # Applied by default only the first time (MACOS_APPLY=0 or 1 overrides); later runs leave them alone
    # so that a preference you changed since is not reset. make macos always applies.
    # A preferences.* backup is written by every real apply, so Macs set up before the marker existed count too.
    marker = macos_marker()
    first = not (marker.exists() or any(marker.parent.glob("preferences.*")))
    if not first:
        print("These preferences were applied before (or an apply was interrupted); setup leaves them as they are "
              "unless you ask: make macos.")
    return confirm("Apply these macOS preferences after installation", default=first) if interactive \
        else os.environ.get("MACOS_APPLY", "1" if first else "0") != "0"


def macos_step(plan, sel, consent):
    if not plan["macos"] or not native_mac():
        return
    if consent:
        subprocess.run(["/bin/bash", str(ROOT / "scripts/macos.sh")], env=selection_env(sel), check=True)
    else:
        print("macOS preferences not changed. Apply later with: make macos")


def skip_label(data, token):
    if token in data["modules"]:
        return data["modules"][token]["title"]
    if token.startswith("config:") and token[7:] in data["configs"]:
        return data["configs"][token[7:]]["description"]
    return data["foundation"].get(token, token).split(" (")[0].split(":")[0]


def summary(data, plan, identity, macos, conflicts):
    print("==> Summary")
    print(f"Machine: {plan['machine'].capitalize()}   Profiles: {', '.join(data['profiles'][n]['title'] for n in plan['profiles'])}")
    print("Software:", "; ".join(data["modules"][m]["title"] for m in plan["modules"]) or "(none)")
    if plan["skip"]:
        print("Left out:", ", ".join(skip_label(data, t) for t in plan["skip"]))
    for note in plan["manual"]:
        print("  Note:", note)
    if plan["setup"]:
        print("Setup steps:", ", ".join(SETUP_LABELS[step] for step in plan["setup"]))
    print("Settings: configuration for", ", ".join(plan["configs"]) or "(none)")
    describe_remote_defaults(plan)
    print("  Git identity and SSH:", "set up after installation" if identity else "not now (bash scripts/git_setup.sh)")
    print("  macOS preferences:", "applied after installation" if macos else "not changed")
    for conflict in conflicts:
        print("  BLOCKED:", conflict)
    for name in plan["configs"]:
        status = config_status(name)
        if status.startswith("CONFLICT"):
            print(f"  CONFLICT: {name}: {status[len('CONFLICT, '):] if status.startswith('CONFLICT, ') else status}")
    for note in plan["config_notes"]:
        print("  Not applied:", note)
    print(f"What each profile includes: {DOCS_URL}")


def setup(data, environ):
    interactive = os.environ.get("YES") != "1"
    if interactive and not sys.stdin.isatty():
        raise ValueError("make setup is interactive. For automation use make setup YES=1 PROFILE=personal "
                         "[PROFILES=...] (add MACOS_APPLY=0 to leave macOS preferences unchanged), or make plan/install.")
    sel, inherited = build_selection(data, environ)
    if inherited:
        print(f"Using remembered selection {selection_path()} (FRESH=1 ignores it); variables given now take precedence.")
        print("  profiles:", " ".join(sel["profiles"]), "| tools:", " ".join(sel["tools"]) or "none",
              "| skip:", " ".join(sel["skip"]) or "none", "| configs:", " ".join(sel["configs"]) or "none")
    installed = brew_inventory()
    if interactive:
        sel, asked = prompt_selection(data, sel, installed)
    else:
        asked = False
    approved = approval() or asked
    plan = plan_from(data, sel, approved, installed)
    identity = identity_consent(plan, interactive)
    macos = macos_consent(plan, sel, interactive)
    conflicts = plan["blockers"] + engine_conflicts(plan, installed)
    if interactive:
        summary(data, plan, identity, macos, conflicts)
    else:
        describe(plan, installed)
    if conflicts:
        if interactive:
            save_selection(sel)
            raise ValueError("Resolve the blocker above, then run make setup again; your choices were saved.")
        raise ValueError("Resolve the blocker above before applying.")
    if interactive and not confirm("Install this selection"):
        print("Nothing changed.")
        return 0
    print("Selection saved:", save_selection(sel))
    media_problem = install(plan, installed)
    after = brew_inventory()
    plan = plan_from(data, sel, approved, after)
    failed = run_configuration(plan, after)
    remote_failed = apply_remote_defaults(plan)
    if "git" in failed:
        print("Skipping Git identity setup: the Git configuration was not applied.")
        identity_failed = False
    else:
        identity_failed = identity_step(plan, identity)
    macos_step(plan, sel, macos)
    if failed or identity_failed or media_problem or remote_failed:
        if media_problem:
            print(media_problem, file=sys.stderr)
        if failed:
            print(not_applied(failed), file=sys.stderr)
        print("==> Finished with problems; fix the items above and rerun make setup.", file=sys.stderr)
        return 1
    print("==> Done. Reapply any time with make setup; add tools with make setup ADD='aws mobile'; check with make verify.")
    return 0


def approval():
    approved = os.environ.get("WORK_APPROVED", "0")
    if approved not in ("0", "1"):
        raise ValueError("WORK_APPROVED must be 0 or 1.")
    return approved == "1"


def verify(plan, installed):
    """0 verified; 1 a check failed; 2 incomplete (Git identity not set up), which is not success."""
    missing, unclean = describe(plan, installed)
    problems = bool(plan["blockers"] or engine_conflicts(plan, installed) or unclean
                    or plan["packages"] and (installed is None or missing))
    identity = git_check(plan) if "git" in plan["configs"] else 0
    if problems or identity == 1:
        print("Verification FAILED; see the lines above.")
        return 1
    if identity:
        print("Verification INCOMPLETE: packages and configuration are fine but your Git identity is not set up.")
        print(f"Next: bash scripts/git_setup.sh {plan['machine']}")
        return 2
    print("Packages, configuration and Git identity verified; not a functional verification.")
    print("Next: docs/install.md#functional-verification")
    return 0


def update(plan, installed):
    """Upgrade only selected, already installed packages after `brew update`; show them first."""
    if plan["blockers"]:
        raise ValueError(" ".join(plan["blockers"]))
    if not native_mac() or not BREW.is_file():
        raise ValueError("Updates require native Apple Silicon macOS with Homebrew.")
    subprocess.run([str(BREW), "update"], check=True, env={**brew_env(), "HOMEBREW_NO_AUTO_UPDATE": ""}, cwd="/")
    chosen = {"formula": [], "cask": []}
    for kind, flag in (("brew", "formula"), ("cask", "cask")):
        outdated = set(subprocess.run([str(BREW), "outdated", f"--{flag}", "--quiet"], check=True, env=brew_env(),
                                      capture_output=True, text=True, cwd="/").stdout.split())
        for package in plan["packages"]:
            package_kind, name = package_identity(package)
            if package_kind == kind and is_present(package, installed) and \
                    {name, name.rsplit("/", 1)[-1]} & outdated:
                chosen[flag].append(name)
    if not any(chosen.values()):
        print("Selected packages are up to date.")
        return
    print("Selected packages with upgrades:", " ".join(chosen["formula"] + chosen["cask"]))
    if os.environ.get("YES") != "1" and not (sys.stdin.isatty() and confirm("Upgrade these now")):
        print("Nothing upgraded. Rerun interactively or with YES=1.")
        return
    for flag, names in chosen.items():
        if names:
            subprocess.run([str(BREW), "upgrade", f"--{flag}", *names], check=True, env=brew_env(), cwd="/")
    print("Upgraded. Run make verify; runtimes follow their own managers (mise, rustup).")


def configure(data, environ):
    """Apply configuration only. CONFIGS=names targets just those tools (no install plan, no policy
    checks, nothing added); otherwise apply what the remembered selection resolves to."""
    installed = brew_inventory()
    named = words(environ.get("CONFIGS", ""))
    sel, _ = build_selection(data, environ)
    if named:
        result = targeted_configs(data, named, installed, sel["skip"])
        plan = {"configs": result["configs"], "config_notes": result["config_notes"], "packages": [],
                "skip": sel["skip"]}
    else:
        sel["machine"] = sel["machine"] or "personal"  # configuration does not depend on the policy
        plan = plan_from(data, sel, True, installed)
    table = data["configs"]
    print("Configuration (existing files are never replaced; conflicts stop that package):")
    for name in plan["configs"]:
        print(f"  {name:10} {config_status(name)}  - {table[name]['description']}")
    for note in plan["config_notes"]:
        print("  Not applied:", note)
    failed = run_configuration(plan, installed)
    if failed:
        raise ValueError(not_applied(failed))


def macos_action(data, environ, preview):
    """make macos / macos-plan: the saved selection (machine, profiles, MACOS_SKIP), then variables given now."""
    sel, _ = build_selection(data, environ)
    result = subprocess.run(["/bin/bash", str(ROOT / "scripts/macos.sh"), *(["--plan"] if preview else [])],
                            env=selection_env(sel))
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("profiles", "plan", "install", "configure", "setup", "verify",
                                           "check-profile", "update", "dock-selection", "macos", "macos-plan"))
    args = parser.parse_args()
    data = catalogue()
    if args.action == "profiles":
        for name, info in data["profiles"].items():
            print(f"{name:12} {info['description']}")
        print("Profiles are presets of tools; combine several with PROFILES='web mobile', add tools with TOOLS='aws'.")
        print("Foundation (preselected; mise and shell are always included, the rest excludable with SKIP): " + " ".join(data["foundation"]))
        for category, items in data["categories"].items():
            print(f"{category}: " + " ".join(items))
        print("Configurations:", " ".join(data["configs"]), "(CONFIGS=name adds, SKIP=config:name excludes)")
        print("Developer profile: Neovim, curated Zsh and developer tools; add Seyal (personal Macs) with TOOLS=seyal.")
        print("SKIP='atuin flutter' omits selected modules or top-level packages; never uninstalls.")
        print(f"Remembered selection: {selection_path()} (make setup writes it; ADD=, FRESH=1 and none adjust it).")
        print("Choose machine policy PROFILE=personal|work (PROFILE=minimal: the small utility host); lists are space separated.")
        return 0
    try:
        if args.action == "setup":
            return setup(data, os.environ) or 0
        if args.action in ("macos", "macos-plan"):
            return macos_action(data, os.environ, args.action == "macos-plan")
        if args.action == "configure":
            configure(data, os.environ)
            return 0
        sel, inherited = build_selection(data, os.environ)
        explicit = any(os.environ.get(k, "").strip() for k in (*LISTS, *SCALARS, "ADD"))
        if args.action == "update" and os.environ.get("FRESH") == "1" and not explicit:
            raise ValueError("FRESH=1 needs an explicit selection (PROFILE=... PROFILES=...); nothing was upgraded.")
        if args.action == "update" and not inherited and not explicit:
            # No selection of any kind: keep the original whole-Homebrew behavior.
            subprocess.run(["brew", "update"], check=True)
            subprocess.run(["brew", "upgrade"], check=True)
            return 0
        plan = plan_from(data, sel, approval())
        if args.action == "dock-selection":
            if plan["blockers"]:
                raise ValueError(" ".join(plan["blockers"]))
            print(" ".join(dock_apps(plan)))
            return 0
        if native_mac():
            plan["blockers"].extend(brew_config_blockers())
        installed = None if plan["blockers"] else brew_inventory()
        plan = plan_from(data, sel, approval(), installed) | {"blockers": plan["blockers"]}
        if inherited:
            print(f"Using remembered selection {selection_path()}; variables given now take precedence.")
        if args.action == "verify":
            return verify(plan, installed)
        if args.action == "update":
            return update(plan, installed)
        missing, _ = describe(plan, installed)
        blocked = bool(plan["blockers"] or engine_conflicts(plan, installed))
        if args.action == "install":
            problem = install(plan, installed)
            if problem:
                print(problem, file=sys.stderr)
                return 1
        elif blocked or args.action == "check-profile" and plan["packages"] and (installed is None or missing):
            return 1
        elif args.action == "check-profile":
            print("Package inventory passed; not a functional verification.")
            print("Next: make verify, then docs/install.md#functional-verification")
        return 0
    except (KeyboardInterrupt, EOFError):
        if INSTALLING:
            print("\nCancelled; installation may be incomplete. Re-run make setup to finish.", file=sys.stderr)
        else:
            print("\nCancelled; nothing changed.", file=sys.stderr)
        return 130
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        print(f"Profile setup: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
