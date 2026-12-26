#!/usr/bin/env python3
"""Opt-in native code-intelligence pilot. No global client configuration or rollout."""
import argparse
import hashlib
import fcntl
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading

SERENA_VERSION = "2.1.0"
CBM_VERSION = "0.13.0"
CLIENTS = {
    "claude": (".mcp.json", "claude"),
    "codex": (".codex/config.toml", "codex"),
    "cursor": (".cursor/mcp.json", "cursor"),
    "copilot": (".mcp.json", "copilot"),
    "bob-ide": (".bob/mcp.json", "ibm-bob"),
    "bob-shell": (".bob/mcp.json", "bob"),
}
PROFILES = ("native", "serena", "cbm", "combined-cli", "both")
SERENA_TOOLS = {"find_symbol", "find_referencing_symbols", "get_symbols_overview",
                "find_implementations", "find_declaration"}
CBM_TOOLS = {"search_graph", "trace_path", "get_architecture",
             "get_graph_schema", "get_file_outline", "index_status", "check_index_coverage"}
CBM_PARAMETERS = {
    "search_graph": {"name_pattern", "qn_pattern", "file_pattern", "label", "limit", "offset"},
    "trace_path": {"function_name", "direction", "depth", "mode"},
    "get_architecture": set(), "get_graph_schema": set(),
    "get_file_outline": {"file_path", "labels", "limit", "offset"},
    "index_status": set(), "check_index_coverage": {"paths"},
}



def git_env():
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.DEVNULL,
                                   env=git_env())



def checkout(path):
    return Path(os.fsdecode(git(path, "rev-parse", "--show-toplevel").strip())).resolve()


def linked_root(path):
    root = checkout(path)
    common = Path(os.fsdecode(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())).resolve()
    git_dir = Path(os.fsdecode(git(root, "rev-parse", "--absolute-git-dir").strip())).resolve()
    listed = git(root, "worktree", "list", "--porcelain", "-z").split(b"\0")
    if common == git_dir or not (root / ".git").is_file() or (
            b"worktree " + os.fsencode(root)) not in listed:
        raise ValueError("pilot requires a linked, disposable Git worktree (not the primary checkout)")
    registry = state_dir() / "fixtures" / key(common)
    if registry.is_symlink() or not registry.is_file() or registry.read_text() != str(common):
        raise ValueError("worktree not in a toolkit-created disposable fixture; use fixture first")
    return root


def state_dir():
    return Path.home() / ".local/share/ai-toolkit/pilot"


def key(root):
    return hashlib.sha256(os.fsencode(root)).hexdigest()[:24]


def private_dir(path):
    if path.is_symlink():
        raise ValueError(f"refusing symlink: {path}")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.stat().st_mode & 0o077:
        raise ValueError(f"private directory required: {path}")


def state(root):
    path = state_dir()
    private_dir(path)
    path = path / key(root)
    private_dir(path)
    return path


def versioned_binary(name, version):
    binary = shutil.which(name)
    if not binary:
        raise ValueError(f"{name} not installed; use pilot install {name}")
    binary = str(Path(binary).absolute())
    output = subprocess.check_output([binary, "--version"], text=True, stderr=subprocess.STDOUT)
    import re
    if not re.search(r"(?<![\d.])" + re.escape(version) + r"(?![\d.])", output):
        raise ValueError(f"{name}: expected version {version}; found {output.strip()}")
    return binary


def fingerprint(root):
    """Hash source state, including unignored untracked files; never follow symlinks."""
    digest = hashlib.sha256(git(root, "rev-parse", "HEAD"))
    for name in sorted(set(git(root, "ls-files", "-z", "--cached", "--others",
                               "--exclude-standard").split(b"\0")) - {b""}):
        path = root / os.fsdecode(name)
        digest.update(name + b"\0")
        if path.is_symlink():
            digest.update(b"link\0" + os.fsencode(os.readlink(path)))
        elif path.is_file():
            if not path.resolve().is_relative_to(root):
                raise ValueError("source path resolves outside checkout")
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
        elif path.exists():
            raise ValueError(f"unsupported source entry (submodule/directory): {path}")
        else:
            digest.update(b"missing")
        digest.update(b"\0")
    return digest.hexdigest()


def cbm_environment(root):
    env = dict(os.environ)
    cache = state_dir() / "cbm-cache"
    private_dir(state_dir())
    private_dir(cache)
    env.update(CBM_CACHE_DIR=str(cache), CBM_ALLOWED_ROOT=str(root))
    return env


def cbm_daemon_preflight(root, binary):
    """Tagged daemon status is observation-only; never ask CBM to retire an older daemon."""
    result = subprocess.run([binary, "daemon", "status"], cwd=root, env=cbm_environment(root),
                            capture_output=True, text=True, timeout=10)
    lines = result.stdout.splitlines()
    if result.returncode == 1 and lines and lines[0] == "daemon: not running":
        return
    # Same-release session-managed daemons cannot be auto-drained by the tagged
    # binary. Upstream admission still checks exact build and canonical cache.
    if result.returncode == 0 and lines and lines[0] == "daemon: active (session-managed)" and any(
            line.startswith(f"  build: {CBM_VERSION} (") for line in lines) and "  state: stopping" not in lines:
        return
    raise ValueError("CBM daemon status is active, incompatible, or unverifiable; pilot refuses to start/retire it")


def configure_cbm_policy(root):
    binary = versioned_binary("codebase-memory-mcp", CBM_VERSION)
    cbm_daemon_preflight(root, binary)
    for key_, value in (("auto_index", "false"), ("auto_watch", "false"),
                        ("watcher_enabled", "false"), ("ignore_worktrees", "true"), ("ui_enabled", "false")):
        subprocess.run([binary, "config", "set", key_, value], cwd=root,
                       env=cbm_environment(root), check=True, stdout=subprocess.DEVNULL)


def cbm_call(root, tool, args):
    binary = versioned_binary("codebase-memory-mcp", CBM_VERSION)
    cbm_daemon_preflight(root, binary)
    if tool in CBM_TOOLS:
        args = {**args, "format": "json"}
    out = subprocess.check_output([binary, "cli", tool, json.dumps(args)],
                                  cwd=root, env=cbm_environment(root), text=True)
    result = json.loads(out)
    if not isinstance(result, dict) or result.get("error") or result.get("isError") or result.get("status") in ("error", "failed", "cancelled"):
        raise ValueError(f"CBM {tool} failed: {result}")
    return result


@contextmanager
def graph_lock(root):
    lock = state(root) / "graph.lock"
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def project_name(root):
    return "pilot-" + key(root)


def check_index(root):
    result = cbm_call(root, "index_status", {"project": project_name(root)})
    if (result.get("project") != project_name(root) or result.get("status") != "ready"
            or result.get("root_path") != str(root)):
        raise ValueError("CBM did not confirm the expected ready worktree index")
    return result


def require_fresh(root):
    manifest = state_dir() / key(root) / "graph.json"
    if not manifest.is_file() or manifest.is_symlink():
        raise ValueError("no pilot graph: explicitly run cbm index")
    data = json.loads(manifest.read_text())
    if data != {"root": str(root), "project": project_name(root),
                "fingerprint": fingerprint(root), "version": CBM_VERSION}:
        raise ValueError("stale or wrong-checkout graph: explicitly reindex")
    return data["project"]


def atomic_new(path, content):
    """Create only; never overwrite a user-owned file or follow a symlink."""
    if path.is_symlink():
        raise ValueError(f"refusing symlink: {path}")
    if path.exists():
        if path.is_file() and path.read_text() == content:
            return
        raise ValueError(f"existing configuration differs; left unchanged: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(content)


def local_ignore(root, relative):
    if git(root, "ls-files", "--", relative):
        raise ValueError(f"tracked configuration: {relative}")
    path = Path(os.fsdecode(git(root, "rev-parse", "--path-format=absolute",
                                "--git-path", "info/exclude").strip()))
    if path.is_symlink():
        raise ValueError("refusing symlinked Git exclude")
    existing = path.read_text() if path.exists() else ""
    line = "/" + relative
    if line not in existing.splitlines():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as stream:
            stream.write("\n" + line + "\n")
    subprocess.run(["git", "-C", str(root), "check-ignore", "-q", relative], check=True, env=git_env())


def client_config(root, relative, servers):
    if root.joinpath(relative).parent.resolve() != root.joinpath(relative).parent:
        raise ValueError("refusing symlinked configuration directory")
    if relative.endswith(".toml"):
        return "".join(f"[mcp_servers.{name}]\ncommand = {json.dumps(entry['command'])}\n"
                       f"args = {json.dumps(entry['args'])}\n\n"
                       for name, entry in servers.items())
    return json.dumps({"mcpServers": servers}, indent=2) + "\n"


def servers_for(root, profile):
    servers = {}
    script = str(Path(__file__).resolve())
    for server, enabled in (("serena", profile in ("serena", "combined-cli", "both")),
                            ("cbm", profile in ("cbm", "both"))):
        if enabled:
            servers["toolkit_" + server] = {"command": sys.executable,
                "args": ["-I", script, "serve", server, "--root", str(root)]}
    return servers


def configure(root, clients, profile):
    files = {}
    servers = servers_for(root, profile)
    if profile == "native":
        raise ValueError("native baseline: use an unconfigured worktree; no files to create")
    if "toolkit_cbm" in servers:
        require_fresh(root)
    # All conflicts checked before writing any config.
    for client in clients:
        relative = CLIENTS[client][0]
        content = client_config(root, relative, servers)
        path = root / relative
        if git(root, "ls-files", "--", relative) or path.is_symlink() or (
                path.exists() and (not path.is_file() or path.read_text() != content)):
            raise ValueError(f"configuration conflict (unchanged): {path}")
        files[relative] = content
    for relative, content in files.items():
        local_ignore(root, relative)
        atomic_new(root / relative, content)
    print(json.dumps({"root": str(root), "profile": profile, "clients": clients,
                      "files": list(files), "rollout": "not authorized"}, indent=2))


def scoped_cbm_args(root, tool, arguments):
    if not isinstance(arguments, dict) or set(arguments) - CBM_PARAMETERS[tool] - {"project"}:
        raise ValueError("unsupported CBM parameters in pilot")
    expected = require_fresh(root)
    if arguments.get("project", expected) != expected:
        raise ValueError("wrong worktree graph")
    if tool == "trace_path" and arguments.get("mode", "calls") != "calls":
        raise ValueError("cross-service and deployment traces are disabled in pilot")
    checked_args(root, arguments)
    paths = arguments.get("paths", [])
    if not isinstance(paths, list) or any(not isinstance(path, str) for path in paths):
        raise ValueError("paths must be a list of checkout-relative paths")
    for path in paths:
        checked_args(root, {"path": path})
    return {**arguments, "project": expected, "format": "json"}


def checked_args(root, arguments):
    # Navigation path parameters are checkout-relative; never accept traversal.
    if not isinstance(arguments, dict):
        raise ValueError("tool arguments must be an object")
    for field, value in arguments.items():
        if field in ("relative_path", "file_path", "path", "repo_path", "root") and value:
            if not isinstance(value, str) or Path(value).is_absolute() or not (
                    root / value).resolve().is_relative_to(root):
                raise ValueError("path outside bound checkout")


def visible_tools(tools, server):
    allowed = SERENA_TOOLS if server == "serena" else CBM_TOOLS
    result = []
    for tool in tools:
        name = tool.get("name")
        if name not in allowed:
            continue
        if server == "cbm" and isinstance(tool.get("inputSchema"), dict):
            schema = dict(tool["inputSchema"])
            properties = schema.get("properties", {})
            permitted = CBM_PARAMETERS[name]
            properties = {k: v for k, v in properties.items() if k in permitted}
            schema["properties"] = properties
            schema["required"] = [k for k in schema.get("required", []) if k in permitted]
            schema["additionalProperties"] = False
            tool = {**tool, "inputSchema": schema}
        result.append(tool)
    return result


def proxy(root, server, argv, env):
    """Minimal stdio MCP tool allowlist, not an OS sandbox; deny unknown calls."""
    allowed = SERENA_TOOLS if server == "serena" else CBM_TOOLS
    child = subprocess.Popen(argv, cwd=root, env=env, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, text=True, bufsize=1)
    lock = threading.Lock()
    pending = {}
    output_lock = threading.Lock()

    def emit(message):
        with output_lock:
            print(json.dumps(message, separators=(",", ":")), flush=True)

    def read_child():
        for line in child.stdout:
            try:
                message = json.loads(line)
                if not isinstance(message, dict):
                    continue
                # Refuse server-initiated requests (sampling, roots, etc).
                if "method" in message:
                    if "id" in message:
                        with lock:
                            child.stdin.write(json.dumps({"jsonrpc": "2.0", "id": message["id"],
                                "error": {"code": -32601, "message": "pilot does not permit server requests"}}) + "\n")
                            child.stdin.flush()
                    continue
                with lock:
                    kind = pending.pop(message.get("id"), None)
                    if kind == "tools/list":
                        result = message.get("result", {})
                        if isinstance(result.get("tools"), list):
                            result["tools"] = visible_tools(result["tools"], server)
                    if kind == "cbm-query":
                        try:
                            require_fresh(root)
                        except (ValueError, OSError, subprocess.SubprocessError) as exc:
                            message = {"jsonrpc": "2.0", "id": message["id"], "error":
                                       {"code": -32602, "message": str(exc)}}
                emit(message)
            except (ValueError, BrokenPipeError, TypeError, AttributeError):
                continue

    reader = threading.Thread(target=read_child, daemon=True)
    reader.start()
    try:
        for line in sys.stdin:
            request = json.loads(line)
            if not isinstance(request, dict):
                raise ValueError("MCP batches not supported by pilot")
            method = request.get("method")
            params = request.get("params", {})
            try:
                if not isinstance(params, dict):
                    raise ValueError("invalid MCP parameters")
                if method == "tools/call":
                    if params.get("name") not in allowed:
                        raise ValueError("tool is not in the pilot read-only allowlist")
                    arguments = params.setdefault("arguments", {})
                    checked_args(root, arguments)
                    if server == "cbm":
                        params["arguments"] = scoped_cbm_args(root, params["name"], arguments)
                elif method not in ("initialize", "ping", "notifications/initialized",
                                     "notifications/cancelled", "tools/list"):
                    raise ValueError("MCP method not allowed")
                with lock:
                    if method == "tools/list":
                        if "id" not in request:
                            raise ValueError("tools/list needs an id")
                        pending[request["id"]] = "tools/list"
                    if method == "tools/call" and server == "cbm" and "id" in request:
                        pending[request["id"]] = "cbm-query"
                    child.stdin.write(json.dumps(request) + "\n")
                    child.stdin.flush()
            except ValueError as exc:
                if "id" in request:
                    emit({"jsonrpc": "2.0", "id": request["id"], "error":
                          {"code": -32602, "message": str(exc)}})
    finally:
        child.stdin.close()
        try:
            child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            child.terminate()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        reader.join(timeout=1)
    return child.returncode


def serve(root, server):
    # GUI clients sometimes launch from HOME; refuse ambiguous or sibling checkout CWD.
    if checkout(Path.cwd()) != root:
        raise ValueError("client launch CWD does not match the configured worktree")
    if server == "serena":
        binary = versioned_binary("serena", SERENA_VERSION)
        # Do not activate in unreviewed project settings; a live client test is still required.
        settings = root / ".serena"
        if settings.is_symlink() or (settings / "project.local.yml").exists():
            raise ValueError("review local Serena settings before pilot")
        return proxy(root, server, [binary, "start-mcp-server", "--project", str(root),
                     "--context", "ide", "--language-backend", "LSP", "--agent-interface", "tools",
                     "--enable-web-dashboard", "false"], dict(os.environ))
    with graph_lock(root):
        require_fresh(root)
        configure_cbm_policy(root)
        check_index(root)
        binary = versioned_binary("codebase-memory-mcp", CBM_VERSION)
        cbm_daemon_preflight(root, binary)
        return proxy(root, server, [binary, "--ui=false"], cbm_environment(root))


def create_fixture(directory, source=None, revision=None):
    directory = directory.absolute()
    if directory.exists() or directory.is_symlink():
        raise ValueError("fixture directory must not exist")
    if source is not None:
        import re
        if revision is None or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", revision):
            raise ValueError("source fixture needs an exact commit SHA")
        source = checkout(source)
        actual = git(source, "rev-parse", "--verify", revision + "^{commit}").decode().strip()
        if actual != revision:
            raise ValueError("revision did not resolve to the requested commit")
        subprocess.run(["git", "clone", "--no-local", "--no-checkout", str(source),
                        str(directory)], check=True, env=git_env())
        subprocess.run(["git", "-C", str(directory), "checkout", "--detach", revision],
                       check=True, env=git_env())
        subprocess.run(["git", "-C", str(directory), "remote", "remove", "origin"],
                       check=True, env=git_env())
    else:
        if revision is not None:
            raise ValueError("--revision requires --source")
        directory.mkdir(mode=0o700, parents=False, exist_ok=False)
        subprocess.run(["git", "init", "-q", str(directory)], check=True, env=git_env())
        (directory / "example.py").write_text("def checkout_identity():\n    return 'main'\n")
        (directory / "consumer.py").write_text("from example import checkout_identity\n\ndef report():\n    return checkout_identity()\n")
        subprocess.run(["git", "-C", str(directory), "add", "example.py", "consumer.py"], check=True, env=git_env())
        subprocess.run(["git", "-C", str(directory), "-c", "user.name=AI pilot",
                        "-c", "user.email=pilot@example.invalid", "commit", "-qm", "Fixture"],
                       check=True, env=git_env())
    directory = directory.resolve()
    if (directory / "worktrees").exists() or (directory / "worktrees").is_symlink():
        raise ValueError("fixture source already has a worktrees directory")
    local_ignore(directory, "worktrees/")
    for name in ("alpha", "beta"):
        target = directory / "worktrees" / name
        subprocess.run(["git", "-C", str(directory), "worktree", "add", "-q", "-b",
                        "pilot-" + name, str(target)], check=True, env=git_env())
        if source is None:
            (target / "example.py").write_text(f"def checkout_identity():\n    return '{name}'\n")
    common = Path(os.fsdecode(git(directory, "rev-parse", "--path-format=absolute",
                                  "--git-common-dir").strip())).resolve()
    private_dir(state_dir())
    private_dir(state_dir() / "fixtures")
    atomic_new(state_dir() / "fixtures" / key(common), str(common))
    print(json.dumps({"fixture": str(directory), "worktrees": ["alpha", "beta"],
                      "revision": git(directory, "rev-parse", "HEAD").decode().strip(),
                      "expected": {"alpha": "alpha", "beta": "beta"} if source is None else None}, indent=2))


def rollback_configs(root, clients, profile):
    servers = servers_for(root, profile)
    for relative in {CLIENTS[client][0] for client in clients}:
        path = root / relative
        expected = client_config(root, relative, servers)
        if path.parent.resolve() != path.parent or path.is_symlink() or git(root, "ls-files", "--", relative):
            raise ValueError("refusing tracked or linked configuration")
        if path.exists():
            if not path.is_file() or path.read_text() != expected:
                raise ValueError(f"kept modified configuration: {path}")
            path.unlink()
    print("Removed matching pilot configuration only; Git local excludes are retained.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("plan")
    inspect = subs.add_parser("inspect")
    inspect.add_argument("--root", required=True)
    fixture = subs.add_parser("fixture")
    fixture.add_argument("--directory", required=True, type=Path)
    fixture.add_argument("--source", type=Path)
    fixture.add_argument("--revision")
    rollback = subs.add_parser("rollback")
    rollback.add_argument("--root", required=True)
    rollback.add_argument("--clients", default="all")
    rollback.add_argument("--profile", choices=PROFILES, required=True)
    rollback.add_argument("--pilot", action="store_true", required=True)

    install = subs.add_parser("install")
    install.add_argument("tool", choices=("serena", "codebase-memory-mcp"))
    config = subs.add_parser("configure")
    config.add_argument("--root", required=True)
    config.add_argument("--clients", default="all")
    config.add_argument("--profile", choices=PROFILES, default="serena")
    config.add_argument("--pilot", action="store_true", required=True)
    server = subs.add_parser("serve")
    server.add_argument("server", choices=("serena", "cbm"))
    server.add_argument("--root", required=True)
    cbm = subs.add_parser("cbm")
    cbm.add_argument("operation", choices=("index", "query", "delete"))
    cbm.add_argument("--root", required=True)
    cbm.add_argument("--pilot", action="store_true", required=True)
    cbm.add_argument("--tool", choices=sorted(CBM_TOOLS))
    cbm.add_argument("--arguments", default="{}")
    args = parser.parse_args()
    if args.command == "plan":
        print(json.dumps({"rollout": "disabled", "versions": {"serena": SERENA_VERSION,
            "codebase-memory-mcp": CBM_VERSION}, "clients": {name: {"executable_probe": shutil.which(exe),
            "config": path} for name, (path, exe) in CLIENTS.items()}}, indent=2))
        return 0
    if args.command == "fixture":
        create_fixture(args.directory, args.source, args.revision)
        return 0
    if args.command == "install":
        package, version = ("serena-agent", SERENA_VERSION) if args.tool == "serena" else (
            "codebase-memory-mcp", CBM_VERSION)
        # Avoid replacing an installed version. No native CBM install command:
        # that would register clients and hooks.
        binary_name = "serena" if args.tool == "serena" else args.tool
        if shutil.which(binary_name):
            versioned_binary(binary_name, version)
            print(f"{binary_name} {version} already available; unchanged")
            return 0
        return subprocess.call(["uv", "tool", "install", f"{package}=={version}"])
    root = linked_root(args.root)
    if args.command == "inspect":
        print(json.dumps({"root": str(root), "revision": git(root, "rev-parse", "HEAD").decode().strip(),
                          "snapshot": fingerprint(root)}, indent=2))
        return 0
    if args.command in ("configure", "rollback"):
        clients = list(CLIENTS) if args.clients == "all" else args.clients.split(",")
        if not clients or any(client not in CLIENTS for client in clients):
            raise ValueError("unknown client")
        if args.command == "configure":
            configure(root, clients, args.profile)
        else:
            rollback_configs(root, clients, args.profile)
    elif args.command == "serve":
        return serve(root, args.server)
    else:
        if checkout(Path.cwd()) != root:
            raise ValueError("run CBM inside the selected worktree")
        with graph_lock(root):
            if args.operation == "index":
                configure_cbm_policy(root)
                before = fingerprint(root)
                directory = state(root)
                manifest = directory / "graph.json"
                if manifest.is_symlink():
                    raise ValueError("refusing symlinked manifest")
                manifest.unlink(missing_ok=True)
                result = cbm_call(root, "index_repository", {"repo_path": str(root),
                    "name": project_name(root), "index_worktree": True, "persistence": False})
                if result.get("status") != "indexed" or result.get("project") != project_name(root):
                    raise ValueError("CBM did not confirm a successful index")
                check_index(root)
                if before != fingerprint(root):
                    raise ValueError("checkout changed during indexing; retry when idle")
                atomic_new(manifest, json.dumps({"root": str(root), "project": project_name(root),
                    "fingerprint": before, "version": CBM_VERSION}))
            elif args.operation == "query":
                if args.tool is None:
                    raise ValueError("query requires --tool")
                arguments = json.loads(args.arguments)
                if not isinstance(arguments, dict):
                    raise ValueError("arguments must be an object")
                scoped = scoped_cbm_args(root, args.tool, arguments)
                check_index(root)
                result = cbm_call(root, args.tool, scoped)
                require_fresh(root)
            else:
                # Explicit deletion of this worktree's derived graph only.
                result = cbm_call(root, "delete_project", {"project": project_name(root)})
                if result.get("status") != "deleted" or result.get("project") != project_name(root):
                    raise ValueError("CBM did not confirm deletion of the selected index")
                (state(root) / "graph.json").unlink(missing_ok=True)
        print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"AI pilot: {exc}", file=sys.stderr)
        sys.exit(1)
