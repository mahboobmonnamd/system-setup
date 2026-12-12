"""Read-only Linux workspace dashboard behind `ws top` and `ws metrics`.

Loaded by workspace.py, which is passed in as `ws`. It reads systemd, cgroup v2 and
/proc, and never takes a task lease: lock state comes from /proc/locks, so watching
cannot make `ws run` fail. It runs no Git command inside a checkout.
"""

import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import stat
import subprocess
import sys
import termios
import threading
import time
import tty


SCOPE = re.compile(r"agent-task:([A-Za-z0-9][A-Za-z0-9_.-]{0,79}):(\d+)\.scope")
CONTAINER = re.compile(r"^(.*?/(?:libpod|docker)-(?!conmon-)([0-9a-f]{12})[0-9a-f]*\.scope)(?:/|$)")
CONTAINER_HELPER = re.compile(r"/libpod-conmon-")
STORAGE_INTERVAL = 300
USAGE_INTERVAL = 30
NAME_RETRY = 60  # seconds before asking Podman again about a container it did not name
GIT_FILE_LIMIT = 64 * 1024
BAR = re.compile(r"\[([█░]+)\] (\d+)%( left)?")
HEADINGS = ("Linux workspace monitor", "WORKSPACES", "LEASED PROCESSES", "OUTSIDE TASK LEASES", "PROVIDER USAGE")
PROVIDER_COLORS = {"Claude": "38;5;208", "Codex": "38;5;39"}


class System:
    """Where the kernel interfaces are, so tests can substitute fixture trees."""

    def __init__(self, proc=Path("/proc"), cgroup=Path("/sys/fs/cgroup")):
        self.proc, self.cgroup = Path(proc), Path(cgroup)
        self.ticks = os.sysconf("SC_CLK_TCK")
        self.page = os.sysconf("SC_PAGE_SIZE")

    def monotonic(self):
        return time.clock_gettime(time.CLOCK_MONOTONIC)

    def container_names(self):
        """Short ID to name from rootless Podman, or None when it cannot be asked."""
        try:
            result = subprocess.run(["podman", "ps", "--no-trunc", "--format", "{{.ID}} {{.Names}}"],
                                    capture_output=True, text=True, timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if result.returncode:
            return None
        pairs = (line.split(None, 1) for line in result.stdout.splitlines())
        return {pair[0][:12]: clean(pair[1])[:40] for pair in pairs if len(pair) == 2}

    def systemctl(self, ws):
        """Properties of live task scopes, or None when systemd cannot be asked."""
        if not ws.user_manager():
            return None
        try:
            result = subprocess.run(
                ["systemctl", "--user", "show", "agent-task:*.scope", "-p", "Id", "-p", "ControlGroup",
                 "-p", "ActiveState", "-p", "ActiveEnterTimestampMonotonic"],
                capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return result.stdout if result.returncode == 0 else None


def read(path):
    try:
        with open(path, "rb") as stream:
            return stream.read().decode("utf-8", "replace")
    except OSError:
        return None


def read_checkout_file(path):
    """A bounded prefix of a file a task controls: never a link, never a blocking pipe."""
    handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            raise OSError(f"Not a regular file: {path}")
        return os.read(handle, GIT_FILE_LIMIT).decode("utf-8", "replace")
    finally:
        os.close(handle)


def integer(text):
    try:
        return int(text.strip())
    except (AttributeError, ValueError):
        return None


def fields(text):
    result = {}
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) >= 2:
            result[parts[0].rstrip(":")] = integer(parts[1])
    return result


def clean(text):
    """Names come from processes and directories: no terminal control sequences."""
    return "".join(character if character.isprintable() else "?" for character in str(text))


# --- Collection ------------------------------------------------------------

def vm_sample(system, disk_path):
    stat_text = read(system.proc / "stat") or ""
    first = stat_text.split("\n", 1)[0].split()
    cpu = None
    if first[:1] == ["cpu"]:
        values = [int(value) for value in first[1:9]]  # guest time is already inside user
        cpu = (sum(values), sum(values[3:5]))  # total, idle + iowait
    cpus = sum(1 for line in stat_text.splitlines() if re.match(r"cpu\d", line)) or None
    memory = fields(read(system.proc / "meminfo"))
    total, available = memory.get("MemTotal"), memory.get("MemAvailable")
    result = {
        "cpu_ticks": cpu, "cpus": cpus,
        "memory_total": None if total is None else total * 1024,
        "memory_used": None if total is None or available is None else (total - available) * 1024,
        "disk_total": None, "disk_used": None,
    }
    try:
        usage = shutil.disk_usage(disk_path)
        result["disk_total"], result["disk_used"] = usage.total, usage.used
    except OSError:
        pass
    return result


def cpu_percent(before, after):
    if not before or not after or after[0] <= before[0]:
        return None
    total = after[0] - before[0]
    return max(0.0, min(100.0, 100.0 * (total - (after[1] - before[1])) / total))


def parse_scopes(text):
    found = []
    for block in text.split("\n\n"):
        values = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        match = SCOPE.fullmatch(values.get("Id", ""))
        if match and values.get("ActiveState") == "active" and values.get("ControlGroup", "").startswith("/"):
            entered = integer(values.get("ActiveEnterTimestampMonotonic"))
            found.append({"task": match[1], "unit": values["Id"], "cgroup": values["ControlGroup"],
                          "entered": entered / 1e6 if entered else None})
    return found


def cgroup_sample(system, path):
    base = system.cgroup / path.lstrip("/")
    current = integer(read(base / "memory.current"))
    inactive = fields(read(base / "memory.stat")).get("inactive_file")
    limit = (read(base / "memory.max") or "").strip()
    return {
        "cpu_usec": fields(read(base / "cpu.stat")).get("usage_usec"),
        "memory": current,
        # What the kernel cannot simply drop: current minus inactive file cache.
        "working_set": None if current is None or inactive is None else max(0, current - inactive),
        "memory_limit": integer(limit),
        "unlimited": limit == "max",
    }


def process_samples(system):
    found = {}
    try:
        names = os.listdir(system.proc)
    except OSError:
        return found
    for name in names:
        if not name.isdigit():
            continue
        base = system.proc / name
        text = read(base / "stat")
        group = read(base / "cgroup")
        if not text or group is None or ")" not in text:
            continue
        comm = text[text.find("(") + 1:text.rfind(")")]
        rest = text[text.rfind(")") + 2:].split()
        statm = (read(base / "statm") or "").split()
        try:
            owner = os.stat(base).st_uid
            ticks = int(rest[11]) + int(rest[12])
            started = int(rest[19])
        except (OSError, IndexError, ValueError):
            continue
        unified = next((line[3:] for line in group.splitlines() if line.startswith("0::")), "")
        found[(int(name), started)] = {
            "pid": int(name), "name": clean(comm), "ticks": ticks, "uid": owner, "cgroup": unified,
            "rss": int(statm[1]) * system.page if len(statm) > 1 else 0, "state": rest[0],
        }
    return found


def classify(process, uid):
    for part in process["cgroup"].split("/"):
        match = SCOPE.fullmatch(part)
        if match:
            return "lease", match[1]
    match = CONTAINER.match(process["cgroup"])
    if match:
        return "container", match[1]
    if CONTAINER_HELPER.search(process["cgroup"]):
        return "containers-helper", None
    return ("user", None) if process["uid"] == uid else ("system", None)


def held_locks(system):
    """(major, minor, inode) of files under an exclusive flock, without touching them."""
    text = read(system.proc / "locks")
    if text is None:
        return None
    found = set()
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 6 and parts[1] == "FLOCK" and parts[3] == "WRITE":
            try:
                major, minor, inode = parts[5].split(":")
                found.add((int(major, 16), int(minor, 16), int(inode)))
            except ValueError:
                continue
    return found


def project_of(checkout, repositories):
    """The registered repository a worktree belongs to, or a clone's repository name."""
    git = checkout / ".git"
    try:
        info = git.lstat()
        if stat.S_ISREG(info.st_mode):
            target = Path(read_checkout_file(git).split(":", 1)[1].strip())
            if target.is_relative_to(repositories):
                return target.relative_to(repositories).parts[0], "worktree"
            return None, "worktree"
        if not stat.S_ISDIR(info.st_mode):
            return None, None
        match = re.search(r'\[remote "origin"\][^\[]*?\n\s*url\s*=\s*(\S+)', read_checkout_file(git / "config"))
    except (OSError, IndexError, ValueError):
        return None, None
    if not match:
        return None, "clone"
    # Only the last path component: a URL may carry credentials.
    name = re.split(r"[/:]", match[1].rstrip("/"))[-1]
    if "@" in name:
        return None, "clone"
    return name[:-4] if name.endswith(".git") else name, "clone"


def task_inventory(ws, system, root):
    projects, tasks = [], []
    repositories = root / ".repositories"
    try:
        with ws.directory(root) as root_fd:
            names = ws.task_names(root_fd)
            locks = held_locks(system)
            for name in names:
                record = {"name": name, "state": "invalid", "leased": None, "project": None, "kind": None}
                try:
                    with ws.directory(name, root_fd) as task:
                        if not ({"checkout", "lease", "active", "released"} & set(os.listdir(task))):
                            record["state"] = "unmanaged"
                        else:
                            record["state"] = ("released" if ws.marker("released", task) else
                                               "active" if ws.marker("active", task) else "incomplete")
                            lease = ws.lease_stat(task)
                            if locks is not None:
                                record["leased"] = bool(lease) and (
                                    os.major(lease.st_dev), os.minor(lease.st_dev), lease.st_ino) in locks
                            record["project"], record["kind"] = project_of(
                                root / name / "checkout", repositories)
                except (OSError, ws.WorkspaceError):
                    pass
                tasks.append(record)
    except FileNotFoundError:
        pass  # no workspace has been created yet
    try:
        projects = sorted(path.name for path in repositories.iterdir()
                          if ws.TASK_ID.fullmatch(path.name) and path.is_dir() and not path.is_symlink())
    except OSError:
        pass
    return projects, tasks


class Collector:
    """Successive samples; CPU figures are the difference between the last two."""

    def __init__(self, ws, root, system=None, with_names=False):
        self.ws, self.root, self.system = ws, root, system or System()
        self.previous = None
        self.with_names, self.names, self.asked, self.asked_at = with_names, {}, set(), 0.0

    def name_containers(self, boxes, at):
        """Ask Podman when a new container appears, and only occasionally about unnamed ones."""
        ids = {box["id"] for box in boxes}
        if self.with_names and (ids - self.asked or
                                (ids - set(self.names) and at - self.asked_at >= NAME_RETRY)):
            found = self.system.container_names()
            self.asked, self.asked_at = ids, at
            if found is not None:
                self.names = found
        for box in boxes:
            box["name"] = self.names.get(box["id"])

    def sample(self):
        system = self.system
        at = system.monotonic()
        vm = vm_sample(system, Path.home() if self.root == getattr(self.ws, "SHARED_ROOT", None) else (self.root if self.root.exists() else self.root.anchor))
        projects, tasks = task_inventory(self.ws, system, self.root)
        text = system.systemctl(self.ws)
        scopes = None if text is None else parse_scopes(text)
        groups = {scope["cgroup"]: cgroup_sample(system, scope["cgroup"]) for scope in scopes or []}
        processes = process_samples(system)
        uid = os.getuid()
        containers = {}
        for key, process in processes.items():
            process["class"], process["owner"] = classify(process, uid)
            if process["class"] == "container" and process["owner"] not in containers:
                containers[process["owner"]] = cgroup_sample(system, process["owner"])
        current = {"at": at, "vm": vm, "groups": {**groups, **containers}, "processes": processes}
        previous, self.previous = self.previous, current
        elapsed = at - previous["at"] if previous else 0
        vm["cpu_percent"] = cpu_percent(previous["vm"]["cpu_ticks"] if previous else None, vm["cpu_ticks"])

        def group_cpu(path):
            """Percent of one CPU; unknown until the same cgroup has been seen twice."""
            before = previous["groups"].get(path) if previous else None
            now = current["groups"][path]["cpu_usec"]
            if not before or elapsed <= 0 or now is None or before["cpu_usec"] is None:
                return None
            return max(0.0, (now - before["cpu_usec"]) / (elapsed * 1e6) * 100)

        for key, process in processes.items():
            before = previous["processes"].get(key) if previous else None
            process["cpu"] = None if not before or elapsed <= 0 else max(
                0.0, (process["ticks"] - before["ticks"]) / system.ticks / elapsed * 100)

        names = {task["name"] for task in tasks}
        for scope in scopes or []:
            if scope["task"] not in names:  # a scope whose directory is gone is still running
                names.add(scope["task"])
                tasks.append({"name": scope["task"], "state": "missing", "leased": None,
                              "project": None, "kind": None})
        for task in tasks:
            mine = [scope for scope in scopes or [] if scope["task"] == task["name"]]
            members = sorted((p for p in processes.values()
                              if p["class"] == "lease" and p["owner"] == task["name"]),
                             key=lambda p: p["rss"], reverse=True)
            task["scopes"] = None if scopes is None else len(mine)
            task["members"] = members
            samples = [groups[scope["cgroup"]] for scope in mine]
            task["processes"] = len(members) if mine else None
            task["cpu"] = total([group_cpu(scope["cgroup"]) for scope in mine])
            task["memory"] = total([sample["memory"] for sample in samples])
            task["working_set"] = total([sample["working_set"] for sample in samples])
            task["memory_limit"] = total([sample["memory_limit"] for sample in samples])
            task["unlimited"] = any(sample["unlimited"] for sample in samples)
            started = [scope["entered"] for scope in mine if scope["entered"] is not None]
            task["duration"] = max(0.0, at - min(started)) if started else None

        boxes = []
        for path, sample in containers.items():
            members = [p for p in processes.values() if p["class"] == "container" and p["owner"] == path]
            boxes.append({"id": CONTAINER.match(path + "/")[2], "processes": len(members),
                          "cpu": group_cpu(path), "memory": sample["memory"],
                          "working_set": sample["working_set"], "memory_limit": sample["memory_limit"],
                          "unlimited": sample["unlimited"]})
        self.name_containers(boxes, at)
        outside = {}
        for name in ("user", "system", "containers-helper"):
            members = [p for p in processes.values() if p["class"] == name]
            outside[name] = {
                "processes": len(members), "rss": sum(p["rss"] for p in members),
                "cpu": None if not previous else sum(p["cpu"] or 0 for p in members),
                "top": sorted(members, key=lambda p: (p["cpu"] or 0, p["rss"]), reverse=True)[:5],
            }
        return {"workspace_mode": "shared" if self.root == getattr(self.ws, "SHARED_ROOT", None) else "isolated", "vm": vm, "projects": projects, "tasks": tasks, "scopes_known": scopes is not None,
                "containers": sorted(boxes, key=lambda box: box["id"]), "outside": outside}


def total(values):
    """A sum only when every part is known; a partial total would understate."""
    return sum(values) if values and all(value is not None for value in values) else None


class Storage:
    """Disk use via du at low priority, away from the refresh loop."""

    def __init__(self, ws, root):
        self.ws, self.root = ws, root
        self.sizes, self.measured_at = {}, None
        self.child = None
        self.wake = threading.Event()
        self.stopped = False

    def targets(self):
        try:
            names = os.listdir(self.root)
        except OSError:
            return
        for name in sorted(names):
            if self.ws.TASK_ID.fullmatch(name):
                yield (name, "checkout"), [self.root / name / "checkout"]
                yield (name, "cache"), [self.ws.cache_path(self.root, name), self.ws.short_temporary(self.root, name)]
        try:
            repositories = sorted((self.root / ".repositories").iterdir())
        except OSError:
            return
        for path in repositories:
            if self.ws.TASK_ID.fullmatch(path.name):
                yield ("project:" + path.name, "objects"), [path]

    def du(self, paths):
        """(bytes allocated, complete), or None when nothing could be measured.

        du still totals what it saw when files vanish mid-build or a directory is
        unreadable, such as a rootless container's, so a failed run is retried once and
        then reported as a lower bound.
        """
        present = [str(path) for path in paths if os.path.isdir(path) and not os.path.islink(path)]
        if not present:
            return 0, True
        command = ["du", "-sxc", "-B1", "--", *present]
        if shutil.which("nice"):
            command = ["nice", "-n", "19", *command]
        result = None
        for _ in range(2):
            try:
                self.child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
                output, _errors = self.child.communicate(timeout=600)
            except (OSError, subprocess.TimeoutExpired):
                self.close_child()
                return None
            lines = output.strip().splitlines()
            total_bytes = integer(lines[-1].split()[0]) if lines else None
            result = None if total_bytes is None else (total_bytes, self.child.returncode == 0)
            if self.stopped or (result and result[1]):
                break
        return result

    def measure(self):
        keys = set()
        for key, paths in self.targets():
            if self.stopped:
                return
            keys.add(key)
            self.sizes[key] = self.du(paths)
        for key in set(self.sizes) - keys:
            del self.sizes[key]
        self.measured_at = time.time()

    def run(self):
        while not self.stopped:
            self.measure()
            self.wake.wait(STORAGE_INTERVAL)
            self.wake.clear()

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def close_child(self):
        child = self.child
        if child and child.poll() is None:
            child.kill()
            child.wait()

    def stop(self):
        self.stopped = True
        self.wake.set()
        self.close_child()


# --- Rendering -------------------------------------------------------------

def size(value):
    if value is None:
        return "-"
    for unit, scale in (("G", 1 << 30), ("M", 1 << 20), ("K", 1 << 10)):
        if value >= scale:
            return f"{value / scale:.1f}{unit}"
    return f"{value}B"


def percent(value):
    return "-" if value is None else f"{value:.0f}%"


def duration(seconds):
    if seconds is None:
        return "-"
    seconds = int(seconds)
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    if days:
        return f"{days}d{hours:02}h"
    return f"{hours}h{minutes:02}m" if hours else f"{minutes}m{seconds:02}s"


def tokens(value):
    for unit, scale in (("B", 10 ** 9), ("M", 10 ** 6), ("k", 10 ** 3)):
        if value >= scale:
            return f"{value / scale:.1f}{unit}"
    return str(value)


def table(headings, rows, right):
    widths = [max(len(str(row[i])) for row in [headings, *rows]) for i in range(len(headings))]
    return ["  ".join(str(cell).rjust(widths[i]) if i in right else str(cell).ljust(widths[i])
                      for i, cell in enumerate(row)).rstrip() for row in [headings, *rows]]


def bar(value, width=10):
    """A plain-text meter; colour is added afterwards so truncation stays exact."""
    if value is None:
        return "[" + "·" * width + "]"
    filled = max(0, min(width, int(value * width / 100 + 0.5)))
    return "[" + "█" * filled + "░" * (width - filled) + "]"


def warning(remaining):
    for threshold in (5, 20):
        if remaining <= threshold:
            return f"  ! at or below {threshold}%"
    return ""


def usage_lines(devmon, found, now):
    if found is None:
        return ["  reading…"]
    if not found:
        return ["  No Claude Code or Codex reading on this machine."]
    lines = []
    for provider in found:
        title = provider["id"].title()
        for name, label in (("five_hour", "5h"), ("weekly", "week")):
            value = provider["limits"][name]
            state = devmon.window_state(value, now)
            start = f"  {title:<8}{label:<6}"
            title = ""
            if state == "unavailable":
                lines.append(start + "unavailable")
                continue
            seen = duration(max(0, now - value["observed_at"]))
            if state == "expired":
                lines.append(start + f"unknown (reset since seen {seen} ago)")
                continue
            left = int(devmon.remaining_percent(value))  # one figure for text, warning and colour
            reset = time.strftime("%a %H:%M", time.localtime(value["resets_at"]))
            mark = ", STALE" if state == "stale" else ""
            lines.append(start + f"{bar(left)} {left}% left  resets {reset}  "
                         f"seen {seen} ago{mark}{warning(left)}")
        today = provider["tokens_today"]
        lines.append("          today, observed here: " + (
            "no tokens" if not today else
            f"input {tokens(today['input'])} · output {tokens(today['output'])} · "
            f"cache read {tokens(today['cache_read'])} · cache write {tokens(today['cache_write'])}"))
    return lines


def colorize(lines):
    """Colour meters and headings of already fitted lines. Meaning never depends on it."""
    painted, provider = [], None
    for line in lines:
        words = line.split()
        if line.startswith("  ") and words and words[0] in PROVIDER_COLORS:
            provider = words[0]
        elif not line.startswith("  "):
            provider = None

        def meter(match, base=PROVIDER_COLORS.get(provider, "32")):
            value, left = int(match[2]), bool(match[3])
            if (left and value <= 5) or (not left and value >= 95):
                color = "31"
            elif (left and value <= 20) or (not left and value >= 80):
                color = "33"
            else:
                color = base if left else "32"
            return f"\x1b[{color}m[{match[1]}] {match[2]}%{match[3] or ''}\x1b[0m"

        line = BAR.sub(meter, line)
        if line.startswith(HEADINGS):
            line = f"\x1b[1m{line}\x1b[0m"
        painted.append(line)
    return painted


def use_color():
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ and os.environ.get("TERM") != "dumb"


def render(snapshot, storage, usage, devmon, now, interval=None):
    vm = snapshot["vm"]
    head = "Linux workspace monitor · " + time.strftime("%H:%M:%S", time.localtime(now))
    if snapshot.get("workspace_mode") == "shared":
        head += " · Mac-shared source"
    if interval:
        head += f" · every {interval:g}s · q quit · r remeasure disk"
    share = lambda used, whole: None if used is None or not whole else 100 * used / whole
    meter = lambda value: f"{bar(value, 8)} {percent(value)}"
    lines = [head,
             f"VM  CPU {meter(vm.get('cpu_percent'))} of {vm['cpus'] or '?'} · "
             f"MEM {meter(share(vm['memory_used'], vm['memory_total']))} "
             f"{size(vm['memory_used'])}/{size(vm['memory_total'])} · "
             f"DISK {meter(share(vm['disk_used'], vm['disk_total']))} "
             f"{size(vm['disk_used'])}/{size(vm['disk_total'])}", ""]
    sizes = storage.sizes if storage else {}

    def disk(key):
        if storage is None:
            return "-"
        measured = sizes.get(key, "pending")  # the storage thread may drop keys meanwhile
        if measured == "pending":
            return "…"
        if measured is None:
            return "-"
        return ("" if measured[1] else "≥") + size(measured[0])

    projects = [f"{clean(name)} (objects {disk(('project:' + name, 'objects'))})" for name in snapshot["projects"]]
    lines.append("Registered projects: " + (", ".join(projects) or "none"))
    leased = sum(1 for task in snapshot["tasks"] if task["leased"] or task["scopes"])
    lines += ["", f"WORKSPACES  {len(snapshot['tasks'])} total, {leased} with a live lease or processes"]
    if not snapshot["scopes_known"]:
        lines.append("  systemd user manager unavailable: lease processes cannot be measured")
    rows = []
    for task in snapshot["tasks"]:
        lease = "?" if task["leased"] is None else "held" if task["leased"] else "-"
        if task["scopes"] and task["leased"] is False:
            lease = "orphan"  # processes still running after the lease was dropped
        limit = "none" if task["unlimited"] else size(task["memory_limit"])
        project = task["project"] or "-"
        if task["kind"] == "clone":
            project += " (clone)"
        rows.append([task["name"], clean(project), task["state"], lease,
                     "-" if task["processes"] is None else task["processes"], percent(task["cpu"]),
                     size(task["working_set"]), size(task["memory"]), limit, duration(task["duration"]),
                     disk((task["name"], "checkout")), disk((task["name"], "cache"))])
    if rows:
        lines += ["  " + line for line in table(
            ["TASK", "PROJECT", "STATE", "LEASE", "PROCS", "CPU", "WSET", "MEM", "LIMIT", "RUN", "CHECKOUT", "CACHE"],
            rows, {4, 5, 6, 7, 8, 9, 10, 11})]
    else:
        lines.append("  No tasks. Create one with: ws start <project> <task>")
    lines.append("  CPU: 100% is one CPU. MEM counts against LIMIT and includes file cache; WSET excludes inactive cache.")

    members = [(task["name"], process) for task in snapshot["tasks"] for process in task["members"][:5]]
    if members:
        lines += ["", "LEASED PROCESSES  largest five per task, by resident memory"]
        lines += ["  " + line for line in table(
            ["TASK", "PID", "NAME", "CPU", "RSS"],
            [[name, p["pid"], p["name"], percent(p["cpu"]), size(p["rss"])] for name, p in members], {1, 3, 4})]

    lines += ["", "OUTSIDE TASK LEASES  not covered by task limits"]
    if snapshot["containers"]:
        lines += ["  " + line for line in table(
            ["CONTAINER", "ID", "PROCS", "CPU", "WSET", "MEM", "LIMIT"],
            [[box["name"] or "-", box["id"], box["processes"], percent(box["cpu"]), size(box["working_set"]), size(box["memory"]),
              "none" if box["unlimited"] else size(box["memory_limit"])] for box in snapshot["containers"]],
            {2, 3, 4, 5, 6})]
    else:
        lines.append("  Containers: none running")
    for key, label in (("user", "Your other processes"), ("containers-helper", "Container monitors"),
                       ("system", "System processes")):
        group = snapshot["outside"][key]
        if not group["processes"]:
            continue
        line = f"  {label}: {group['processes']}, CPU {percent(group['cpu'])}, RSS sum {size(group['rss'])}"
        if key == "user":
            line += " · " + ", ".join(f"{p['name']} {size(p['rss'])}" for p in group["top"])
        lines.append(line)

    lines += ["", "PROVIDER USAGE  this guest only"]
    lines += usage_lines(devmon, usage, now)
    if storage is not None:
        age = "measuring…" if storage.measured_at is None else f"measured {duration(now - storage.measured_at)} ago"
        lines += ["", f"Checkout and cache sizes: {age}"]
    return lines


def fit(lines, width, height):
    if len(lines) > height:
        lines = lines[:height - 1] + [f"… {len(lines) - height + 1} more lines; enlarge the pane or use --once"]
    return [line[:width] for line in lines]


# --- Entry points ----------------------------------------------------------

class Usage:
    def __init__(self, devmon):
        self.devmon, self.cache = devmon, devmon.LineCache()
        self.value, self.at = None, 0.0

    def get(self, now):
        if now - self.at >= USAGE_INTERVAL:
            self.value, self.at = self.devmon.providers(now=now, cache=self.cache), now
        return self.value


def once(ws, devmon, root, with_storage):
    collector = Collector(ws, root, with_names=True)
    collector.sample()
    time.sleep(1)
    snapshot = collector.sample()
    storage = None
    if with_storage:
        storage = Storage(ws, root)
        storage.measure()
    now = time.time()
    lines = render(snapshot, storage, devmon.providers(now=now), devmon, now)
    print("\n".join(colorize(lines) if use_color() else lines))
    return 0


class Interrupted(Exception):
    pass


def interrupt(*_):
    raise Interrupted()


def live(ws, devmon, root, interval, with_storage):
    collector, usage = Collector(ws, root, with_names=True), Usage(devmon)
    storage = Storage(ws, root) if with_storage else None
    keyboard = sys.stdin.fileno()
    saved = termios.tcgetattr(keyboard)
    numbers = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
    previous = {number: signal.getsignal(number) for number in numbers}
    try:
        # Raising ends a long wait at once; a flag would wait out the whole interval.
        for number in numbers:
            signal.signal(number, interrupt)
        tty.setcbreak(keyboard)
        sys.stdout.write("\x1b[?1049h\x1b[?25l")
        collector.sample()
        if storage:
            storage.start()
        due = time.monotonic() + min(1.0, interval)
        while True:
            if select.select([keyboard], [], [], max(0.0, due - time.monotonic()))[0]:
                key = os.read(keyboard, 1)
                if key in (b"q", b"Q", b""):
                    break
                if key == b"r" and storage:
                    storage.wake.set()
            # Keys never shorten the interval: rates over a few milliseconds are noise.
            if time.monotonic() < due:
                continue
            now = time.time()
            snapshot = collector.sample()
            terminal = shutil.get_terminal_size()
            lines = fit(render(snapshot, storage, usage.get(now), devmon, now, interval),
                        terminal.columns, terminal.lines)
            if use_color():
                lines = colorize(lines)
            sys.stdout.write("\x1b[H" + "\x1b[K\n".join(lines) + "\x1b[K\x1b[J")
            sys.stdout.flush()
            due = time.monotonic() + interval
    except Interrupted:
        pass
    finally:
        for number in numbers:
            signal.signal(number, signal.SIG_IGN)
        if storage:
            storage.stop()
        try:
            sys.stdout.write("\x1b[?25h\x1b[?1049l")
            sys.stdout.flush()
            termios.tcsetattr(keyboard, termios.TCSADRAIN, saved)
        except (OSError, termios.error):
            pass  # the terminal is gone after a hangup
        for number, handler in previous.items():
            signal.signal(number, handler)
    return 0


def aggregate(ws, devmon, root, since=None, system=None, pause=0.5, task_names=False):
    """Totals only: no project, process, path or container names leave the guest.

    Active task names and their usage are added only when explicitly asked for.
    """
    collector = Collector(ws, root, system)
    collector.sample()
    time.sleep(pause)
    snapshot = collector.sample()
    now = time.time()
    vm = snapshot["vm"]
    known = snapshot["scopes_known"]
    busy = [task for task in snapshot["tasks"] if task["leased"] or task["scopes"]]
    extra = {} if not task_names else {"active_tasks": [
        {"name": task["name"], "cpu_percent": task["cpu"], "memory": task["memory"],
         "memory_limit": task["memory_limit"], "processes": task["processes"],
         "duration": None if task["duration"] is None else int(task["duration"])}
        for task in busy[:devmon.TASK_LIMIT]]}
    return devmon.document(
        "linux-vm", devmon.providers(now=now, since=since), now,
        vm={key: vm.get(key) for key in
            ("cpu_percent", "cpus", "memory_used", "memory_total", "disk_used", "disk_total")},
        **extra,
        workspaces={
            "projects": len(snapshot["projects"]),
            "tasks": len(snapshot["tasks"]),
            "active": len(busy) if known else None,
            "containers": len(snapshot["containers"]),
        })


def top(ws, devmon, args, root):
    if args.once or not (sys.stdin.isatty() and sys.stdout.isatty()):
        return once(ws, devmon, root, not args.no_storage)
    return live(ws, devmon, root, args.interval, not args.no_storage)


def metrics(ws, devmon, args, root):
    report = aggregate(ws, devmon, root, since=args.since, task_names=args.task_names)
    json.dump(report, sys.stdout, allow_nan=False)
    print()
    return 0
