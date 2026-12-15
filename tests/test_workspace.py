from contextlib import redirect_stderr
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "workspace.py"


class WorkspaceFixture(unittest.TestCase):
    env = None

    def setUp(self):
        # Never reach a real systemd user manager from the developer or CI account.
        self.env = {**os.environ, "XDG_RUNTIME_DIR": "/nonexistent"}
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "managed"
        self.repo = self.base / "repository"
        self.repo.mkdir()
        self.git(self.repo, "init", "-b", "main")
        self.git(self.repo, "config", "user.name", "Test")
        self.git(self.repo, "config", "user.email", "test@example.invalid")
        (self.repo / ".gitignore").write_text("*.private\n")
        (self.repo / "tracked").write_text("baseline")
        self.git(self.repo, "add", ".")
        self.git(self.repo, "commit", "-m", "Initial")

    def git(self, directory, *args):
        return subprocess.check_output(
            ["git", "-C", directory, *args], text=True, stderr=subprocess.PIPE,
        ).strip()

    def command(self, *args):
        return [sys.executable, SCRIPT, "--root", self.root, *args]

    def cli(self, *args, success=True):
        result = subprocess.run(self.command(*args), capture_output=True, text=True, env=self.env)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stdout.strip()

    def start(self, task="task"):
        return Path(self.cli("start", self.repo, task))

@unittest.skipUnless(sys.platform.startswith("linux"), "shared leases use Linux /proc/self/fd")
class SharedWorkspaceFixture(WorkspaceFixture):
    def command(self, *args):
        # Substitute only the physical mount in this fixture; use real Git and guest-local locks.
        shim = """
import runpy, sys
from pathlib import Path
script, root, local = sys.argv[1:4]
scope = runpy.run_path(script)
main = scope["main"]
env = main.__globals__
env["SHARED_ROOT"] = env["DEFAULT_ROOT"] = Path(root)
env["SHARED_CACHE"] = Path(local) / "cache"
env["SHARED_LOCKS"] = Path(local) / "locks"
env["check_shared_root"] = lambda root: None
sys.argv = [script, *sys.argv[4:]]
raise SystemExit(main())
"""
        return [sys.executable, "-c", shim, str(SCRIPT), str(self.root), str(self.base / "local"), *map(str, args)]

    def test_shared_clone_cache_lease_and_export(self):
        self.cli("register", "project", self.repo)
        commit = self.git(self.repo, "rev-parse", "HEAD")
        checkout = Path(self.cli("start", "project", "task", "--ref", commit))
        self.assertTrue((checkout / ".git").is_dir())
        self.assertEqual(self.git(checkout, "branch", "--show-current"), "workspace/task")
        self.assertEqual(self.git(checkout, "rev-parse", "HEAD"), commit)
        self.assertEqual((checkout / "tracked").read_text(), "baseline")
        cache = self.base / "local/cache/task"
        locks = self.base / "local/locks"
        self.assertTrue((locks / "lease-task").is_file())
        self.assertFalse((checkout.parent / "lease").exists())
        code = ('import os; print(os.getcwd()); print(os.environ["PWD"]); '
                'print(os.environ["UV_PROJECT_ENVIRONMENT"]); print(os.environ["CARGO_TARGET_DIR"])')
        self.assertEqual(self.cli("run", "task", "--", sys.executable, "-c", code).splitlines(),
                         [str(checkout), str(checkout), str(cache / "venv"), str(cache / "cargo-target")])
        self.assertFalse((checkout.parent / "cache").exists())
        import fcntl
        with (locks / "lease-task").open("r+") as lease:
            fcntl.flock(lease, fcntl.LOCK_EX)
            self.cli("run", "task", "--", "true", success=False)
        (checkout / "untracked").write_text("unsaved")
        result = subprocess.run(self.command("export-all"), env=self.env, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        with tarfile.open(fileobj=io.BytesIO(result.stdout), mode="r:gz") as archive:
            self.assertEqual(archive.extractfile("./task/checkout/untracked").read(), b"unsaved")
        self.cli("finish", "task")
        self.cli("clean", "--min-age-days", "0")
        self.assertFalse(cache.exists())
        self.assertEqual((checkout / "untracked").read_text(), "unsaved")

    def test_case_collisions_refused_before_shared_checkout(self):
        (self.repo / "Case").mkdir()
        (self.repo / "case").mkdir()
        (self.repo / "Case/one").write_text("upper")
        (self.repo / "case/two").write_text("lower")
        self.git(self.repo, "add", ".")
        self.git(self.repo, "commit", "-m", "case collision")
        self.cli("register", "project", self.repo)
        result = subprocess.run(self.command("start", "project", "collision"),
                                env=self.env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("case/Unicode-colliding paths", result.stderr)
        self.assertFalse((self.root / "collision/active").exists())
        self.assertFalse((self.root / "collision/checkout/Case").exists())


class WorkspaceTests(WorkspaceFixture):
    def test_explicit_root_rejects_shared_root_case_alias_before_creating_it(self):
        main = runpy.run_path(str(SCRIPT))["main"]
        main.__globals__["SHARED_ROOT"] = self.base.resolve() / ".devbox-workspaces"
        alias = self.base / ".DEVBOX-WORKSPACES"
        with patch.object(sys, "argv", [str(SCRIPT), "--root", str(alias), "list"]), \
                redirect_stderr(io.StringIO()) as error:
            self.assertEqual(main(), 1)
        self.assertIn("Use the exact shared workspace directory", error.getvalue())
        self.assertFalse(alias.exists())

    def test_path_resolves_existing_checkout_only(self):
        checkout = self.start()
        self.assertEqual(self.cli('path', 'task'), str(checkout))
        self.cli('path', 'missing', success=False)
        self.cli('path', '../escape', success=False)


    def test_export_all_preserves_shared_objects_and_dirty_worktrees(self):
        self.cli("register", "project", self.repo)
        first = Path(self.cli("start", "project", "first"))
        second = Path(self.cli("start", "project", "second"))
        self.git(first, "config", "user.name", "Test")
        self.git(first, "config", "user.email", "test@example.invalid")
        (first / "tracked").write_text("unpublished")
        self.git(first, "commit", "-am", "Unpublished")
        commit = self.git(first, "rev-parse", "HEAD")
        self.git(second, "config", "user.name", "Test")
        self.git(second, "config", "user.email", "test@example.invalid")
        (second / "tracked").write_text("stash")
        self.git(second, "stash", "push", "-m", "keep this")
        (second / "keep.private").write_text("ignored")
        (second / "untracked").write_text("untracked")
        (second / "tracked").write_text("staged")
        self.git(second, "add", "tracked")
        (second / "tracked").write_text("dirty")
        snapshot = lambda checkout: self.git(checkout, "status", "--porcelain=v1", "--ignored")
        source_state = snapshot(second)
        original_pointers = {path: path.read_bytes() for path in
                             (first / ".git", second / ".git", *(
                                 self.root / ".repositories/project/.git/worktrees").glob("*/gitdir"))}
        result = subprocess.run(self.command("export-all"), env=self.env,
                                capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        restored = self.base / "restored"
        archive_path = self.base / "workspaces.tgz"
        archive_path.write_bytes(result.stdout)
        restore_command = [sys.executable, SCRIPT, "--root", restored]
        subprocess.run([*restore_command, "restore", archive_path, "--sha256",
                        hashlib.sha256(result.stdout).hexdigest()], env=self.env, check=True,
                       capture_output=True)
        repaired = subprocess.run([*restore_command, "repair-all"], env=self.env, capture_output=True)
        self.assertEqual(repaired.returncode, 0, repaired.stderr)
        self.assertEqual(self.git(restored / "first/checkout", "rev-parse", "HEAD"), commit)
        self.assertEqual((restored / "second/checkout/keep.private").read_text(), "ignored")
        self.assertEqual((restored / "second/checkout/tracked").read_text(), "dirty")
        self.assertFalse((restored / "first/cache").exists())
        relocated = restored / "second/checkout"
        self.assertEqual(snapshot(relocated), source_state)
        self.assertEqual(self.git(relocated, "show", ":tracked"), "staged")
        self.assertEqual(self.git(relocated, "show", "stash@{0}:tracked"), "stash")
        self.assertEqual(self.git(relocated, "reflog", "--format=%H"),
                         self.git(second, "reflog", "--format=%H"))
        self.assertEqual({path: path.read_bytes() for path in original_pointers}, original_pointers)

    def test_archives_refuse_object_store_in_excluded_cache(self):
        checkout = self.start()
        cache = checkout.parent / "cache"
        cache.mkdir()
        (cache / "borrowed").mkdir()
        alternates = checkout / ".git/objects/info/alternates"
        alternates.write_text(str(cache / "borrowed") + "\n")
        self.cli("export", "task", success=False)
        self.cli("export-all", success=False)
        alternates.unlink()
        objects = checkout / ".git/objects"
        objects.rename(cache / "objects")
        objects.symlink_to("../.." + "/cache/objects")
        self.cli("export", "task", success=False)
        self.cli("export-all", success=False)

    def test_archives_refuse_nested_repo_with_external_git_directory(self):
        checkout = self.start()
        nested = checkout / "nested"
        nested.mkdir()
        (nested / ".git").write_text(f"gitdir: {self.repo / '.git'}\n")
        for args in (("export", "task"), ("export-all",)):
            result = subprocess.run(self.command(*args), env=self.env, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"Nested Git checkout", result.stderr)
            self.assertFalse(result.stdout)

    def test_archives_refuse_worktree_beside_checkout(self):
        checkout = self.start()
        self.git(checkout, "worktree", "add", "-b", "side", str(checkout.parent / "second"))
        for args in (("export", "task"), ("export-all",)):
            result = subprocess.run(self.command(*args), env=self.env, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)

    def test_restore_rejects_invalid_archive_members_and_checksums(self):
        def make_tar(entries):
            result = io.BytesIO()
            with tarfile.open(fileobj=result, mode="w:gz") as stream:
                for name, kind, target in entries:
                    member = tarfile.TarInfo(name)
                    member.type, member.linkname = kind, target
                    stream.addfile(member)
            return result.getvalue()
        for entries in (
            [("../escape", tarfile.REGTYPE, "")],
            [("/absolute", tarfile.REGTYPE, "")],
            [("pipe", tarfile.FIFOTYPE, "")],
            [("link", tarfile.SYMTYPE, "../escape")],
            [("link", tarfile.LNKTYPE, "../escape")],
            [("dir", tarfile.SYMTYPE, "unrelated"), ("dir/file", tarfile.REGTYPE, "")],
            [("duplicate", tarfile.REGTYPE, ""), ("duplicate", tarfile.REGTYPE, "")],
        ):
            with self.subTest(entries=entries):
                data = make_tar(entries)
                archive = self.base / "bad.tar.gz"
                archive.write_bytes(data)
                self.cli("restore", archive, "--sha256", hashlib.sha256(data).hexdigest(), success=False)
                self.assertFalse(self.root.exists())
                self.assertFalse((self.base / "escape").exists())
        output = self.cli("restore", archive, "--sha256", "0" * 64, success=False)
        self.assertFalse(output)
        self.assertFalse(self.root.exists())

    def test_sessions_match_recorded_ids_only_and_never_print_payloads(self):
        first = self.start("claude-task")
        second = self.start("codex-task")
        claude_id = "6e2944bb-5dc5-475e-917a-74c10a5bff62"
        codex_id = "4ea8d66a-bed3-487e-b3c0-696eeab14cb1"
        self.env.update(CLAUDE_CONFIG_DIR=str(self.base / "claude"),
                        CODEX_HOME=str(self.base / "codex"))
        for state, event in (
            ("claude/projects/project/log.jsonl",
             {"sessionId": claude_id, "cwd": str(first), "message": "PRIVATE_PAYLOAD"}),
            ("codex/sessions/rollout-fixture.jsonl",
             {"type": "session_meta", "payload": {"id": codex_id, "cwd": str(second),
                                                  "instructions": "PRIVATE_PAYLOAD"}}),
        ):
            path = self.base / state
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(event) + "\n")
        tools = self.base / "tools"
        tools.mkdir()
        herdr = tools / "herdr"
        herdr.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = session ]; then\n"
            "  echo '{\"sessions\":[{\"name\":\"design\",\"running\":true},{\"name\":\"_review\",\"running\":false},{\"name\":\".local\",\"running\":false,\"connection_error\":\"error\"}]}'; exit; fi\n"
            + "echo '" + json.dumps({"result": {"agents": [{
                "pane_id": "w1:p1", "terminal_id": "term_ab", "foreground_cwd": str(second),
                "agent_session": {"agent": "codex", "kind": "id", "value": codex_id},
                "title": "PRIVATE_PAYLOAD",
            }]}}) + "'\n")
        herdr.chmod(0o755)
        self.env["PATH"] = f"{tools}:{self.env['PATH']}"
        output = self.cli("sessions")
        self.assertIn("design\trunning", output)
        self.assertIn("_review\tstopped", output)
        self.assertIn(".local\tunreachable", output)
        self.assertIn(f"claude-task\tclaude\t{claude_id}\tsaved", output)
        self.assertIn(f"codex-task\tcodex\t{codex_id}\treported by Herdr", output)
        self.assertNotIn("PRIVATE_PAYLOAD", output)
        self.assertIn("terminal term_ab", output)

    def test_help_shows_workflow_without_creating_workspace_root(self):
        self.assertIn("Typical workflow:", subprocess.check_output(
            [sys.executable, SCRIPT, "help"], env=self.env, text=True))
        self.assertIn("Reactivate a released task", subprocess.check_output(
            [sys.executable, SCRIPT, "help", "reopen"], env=self.env, text=True))
        self.assertFalse(self.root.exists())

    def test_reopen_preserves_dirty_checkout(self):
        checkout = self.start()
        (checkout / "tracked").write_text("pending change")
        self.cli("finish", "task")
        self.cli("reopen", "task")
        self.cli("reopen", "task")
        self.assertEqual(self.cli("run", "task", "--", "cat", "tracked"), "pending change")
        self.assertIn("active", self.cli("list"))
        self.assertNotIn("released", self.cli("list"))

    def test_run_uses_checkout_as_working_directory_and_pwd(self):
        checkout = self.start()
        self.env["PWD"] = str(self.repo)
        code = 'import os; print(os.getcwd()); print(os.environ["PWD"])'
        self.assertEqual(self.cli("run", "task", "--", sys.executable, "-c", code).splitlines(),
                         [str(checkout), str(checkout)])

    def test_clean_accepts_a_task_whose_scratch_storage_was_never_created(self):
        # Short task paths keep temporary files under the cache, so /tmp/aw-* may never exist.
        self.start()
        temporary = Path(self.cli("run", "task", "--", sys.executable, "-c",
                                  "import tempfile; print(tempfile.gettempdir())"))
        shutil.rmtree(temporary)
        self.cli("finish", "task")
        self.cli("clean", "--min-age-days", "0")

    def test_released_cleanup_preserves_git_and_all_checkout_data(self):
        checkout = self.start()
        self.assertEqual(self.git(checkout, "rev-parse", "HEAD"), self.git(self.repo, "rev-parse", "HEAD"))
        self.assertFalse((checkout / ".git/objects/info/alternates").exists())
        self.git(checkout, "config", "user.name", "Test")
        self.git(checkout, "config", "user.email", "test@example.invalid")
        (checkout / "tracked").write_text("unpublished")
        self.git(checkout, "commit", "-am", "Unpublished")
        unpublished = self.git(checkout, "rev-parse", "HEAD")
        (checkout / "tracked").write_text("stash")
        self.git(checkout, "stash")
        (checkout / "keep.private").write_text("ignored")
        (checkout / "untracked").write_text("untracked")
        cache = Path(self.cli(
            "run", "task", "--", sys.executable, "-c",
            "import os; from pathlib import Path; p = Path(os.environ['CARGO_TARGET_DIR']); "
            "(p / 'output').write_text('disposable'); print(p)",
        ))
        self.assertFalse(cache.is_relative_to(checkout))
        self.cli("clean", "--min-age-days", "0")
        self.assertTrue((cache / "output").exists())
        self.cli("finish", "task")
        self.cli("finish", "task")
        self.cli("clean")
        self.assertTrue((cache / "output").exists())
        self.cli("clean", "--min-age-days", "0")
        self.assertFalse(cache.exists())
        self.assertEqual(self.git(checkout, "rev-parse", "HEAD"), unpublished)
        self.assertIn("stash@{0}", self.git(checkout, "stash", "list"))
        self.assertEqual((checkout / "keep.private").read_text(), "ignored")
        self.assertEqual((checkout / "untracked").read_text(), "untracked")
        self.cli("run", "task", "--", "true", success=False)
        self.assertIn("released", self.cli("list"))

    def test_active_lease_blocks_finish_and_releases_after_command_exits(self):
        self.start()
        ready = self.base / "ready"
        waiter = subprocess.Popen(self.command(
            "run", "task", "--", sys.executable, "-c",
            "import pathlib, sys, time; pathlib.Path(sys.argv[1]).touch(); time.sleep(2)",
            ready,
        ), env=self.env)
        try:
            for _ in range(100):
                if ready.exists():
                    break
                time.sleep(0.02)
            self.assertTrue(ready.exists())
            self.assertIn("running", self.cli("list"))
            self.cli("finish", "task", success=False)
            self.cli("export-all", success=False)
            self.cli("start", self.repo, "other")
            self.cli("clean", "--min-age-days", "0")
            self.assertEqual(waiter.wait(timeout=5), 0)
            self.cli("finish", "task")
        finally:
            if waiter.poll() is None:
                waiter.terminate()
                waiter.wait()

    def test_rejects_invalid_and_duplicate_ids_and_preserves_incomplete_attempt(self):
        self.cli("start", self.repo, "../escape", success=False)
        checkout = self.start()
        self.cli("start", self.repo, "task", success=False)
        self.assertTrue(checkout.exists())
        self.cli("start", self.base / "missing", "broken", success=False)
        self.assertIn("incomplete", self.cli("list"))
        self.cli("clean", "--min-age-days", "0")
        self.assertIn("broken", self.cli("list"))

    def test_cache_cleanup_unlinks_nested_symlink_without_following_it(self):
        self.start()
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "keep").touch()
        cache = Path(self.cli(
            "run", "task", "--", sys.executable, "-c",
            "import os; print(os.environ['XDG_CACHE_HOME'])",
        ))
        os.symlink(outside, cache / "link")
        read_only = cache / "read-only"
        read_only.mkdir()
        (read_only / "output").touch()
        read_only.chmod(0o500)
        self.addCleanup(lambda: read_only.chmod(0o700) if read_only.exists() else None)
        outside.chmod(0o500)
        self.addCleanup(outside.chmod, 0o700)
        self.cli("finish", "task")
        self.cli("clean", "--min-age-days", "0")
        self.assertTrue((outside / "keep").exists())
        self.assertEqual(outside.stat().st_mode & 0o777, 0o500)
        self.assertFalse(cache.exists())

    def test_cache_root_symlink_is_never_used_or_cleaned(self):
        checkout = self.start()
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "keep").touch()
        cache = checkout.parent / "cache"
        cache.symlink_to(outside)
        self.cli("run", "task", "--", "true", success=False)
        self.cli("finish", "task")
        self.cli("clean", "--min-age-days", "0")
        self.assertTrue(cache.is_symlink())
        self.assertEqual(list(outside.iterdir()), [outside / "keep"])

    def test_interrupt_reaches_the_command_and_lets_it_clean_up(self):
        self.start()
        ready, cleaned = self.base / "ready", self.base / "cleaned"
        script = ("import pathlib, sys, time\n"
                  "try:\n    pathlib.Path(sys.argv[1]).touch(); time.sleep(10)\n"
                  "except KeyboardInterrupt:\n    time.sleep(0.6); pathlib.Path(sys.argv[2]).touch(); sys.exit(7)\n")
        process = subprocess.Popen(self.command("run", "task", "--", sys.executable, "-c", script, ready, cleaned),
                                   env=self.env, start_new_session=True, stderr=subprocess.PIPE)
        for _ in range(200):
            if ready.exists():
                break
            time.sleep(0.02)
        time.sleep(0.1)
        os.killpg(process.pid, signal.SIGINT)
        _, errors = process.communicate(timeout=10)
        self.assertEqual(process.returncode, 7, errors)
        self.assertTrue(cleaned.exists())

    def test_long_task_names_keep_a_temporary_directory_short_enough_for_sockets(self):
        task = "t" * 60
        self.cli("start", self.repo, task)
        temporary = Path(self.cli("run", task, "--", sys.executable, "-c",
                                  "import os; print(os.environ['TMPDIR'])"))
        self.addCleanup(shutil.rmtree, temporary, True)
        self.assertLessEqual(len(str(temporary)), 60)
        self.assertEqual(temporary.stat().st_mode & 0o777, 0o700)
        self.cli("finish", task)
        self.cli("clean", "--min-age-days", "0")
        self.assertFalse(temporary.exists())

    def test_one_damaged_task_does_not_hide_the_others(self):
        checkout = self.start()
        self.start("damaged")
        active = checkout.parents[1] / "damaged/active"
        active.unlink()
        active.symlink_to("/dev/null")
        self.assertIn("invalid", self.cli("list"))
        self.assertIn("task\tactive", self.cli("list"))

    def test_branch_ref_and_command_exit_status(self):
        self.git(self.repo, "branch", "topic")
        checkout = Path(self.cli("start", self.repo, "task", "--ref", "topic"))
        self.assertEqual(self.git(checkout, "branch", "--show-current"), "topic")
        result = subprocess.run(self.command(
            "run", "task", "--", sys.executable, "-c",
            "from pathlib import Path; assert Path('tracked').exists(); raise SystemExit(19)",
        ), env=self.env)
        self.assertEqual(result.returncode, 19)

    def test_independent_tasks_run_concurrently_with_isolated_source(self):
        (self.repo / "src").mkdir()
        (self.repo / "tests").mkdir()
        (self.repo / "src/message.py").write_text(
            'def message():\n    return "baseline"\n'
        )
        (self.repo / "tests/test_message.py").write_text(
            "import unittest\n\nfrom src.message import message\n\n\n"
            "class MessageTests(unittest.TestCase):\n"
            "    def test_message(self):\n"
            "        self.assertEqual(message(), \"baseline\")\n"
        )
        (self.repo / "Makefile").write_text(
            ".PHONY: test\n"
            "test:\n"
            '\t@PYTHONPYCACHEPREFIX="$(XDG_CACHE_HOME)/python" python3 -m compileall -q src tests\n'
            '\t@PYTHONPYCACHEPREFIX="$(XDG_CACHE_HOME)/python" python3 -m unittest discover -s tests -v\n'
        )
        self.git(self.repo, "add", ".")
        self.git(self.repo, "commit", "-m", "Add tiny project test")
        checkout_a = self.start("parallel-a")
        checkout_b = Path(self.cli("start", self.repo, "parallel-b"))
        gate = self.base / "gate"
        gate.mkdir()
        workers = []
        for task, checkout in (("parallel-a", checkout_a), ("parallel-b", checkout_b)):
            ready = gate / task
            script = """
import pathlib, subprocess, sys, time
ready = pathlib.Path(sys.argv[1])
task = sys.argv[2]
ready.touch()
deadline = time.monotonic() + 8
while len(list(ready.parent.glob("parallel-*"))) < 2 and time.monotonic() < deadline:
    time.sleep(.02)
assert len(list(ready.parent.glob("parallel-*"))) == 2
subprocess.run(["git", "switch", "-c", task], check=True)
pathlib.Path("src/message.py").write_text('def message():\\n    return "' + task + '"\\n')
pathlib.Path("tests/test_message.py").write_text(
    'import unittest\\n\\nfrom src.message import message\\n\\n\\n'
    'class MessageTests(unittest.TestCase):\\n    def test_message(self):\\n'
    '        self.assertEqual(message(), "' + task + '")\\n'
)
subprocess.run(["make", "test"], check=True)
subprocess.run(["git", "diff", "--check"], check=True)
"""
            workers.append(subprocess.Popen(self.command(
                "run", task, "--", sys.executable, "-c", script, ready, task,
            ), stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env))
        results = [worker.communicate(timeout=12) + (worker.returncode,) for worker in workers]
        self.assertTrue(all(result[2] == 0 for result in results), results)
        self.assertEqual(self.git(checkout_a, "branch", "--show-current"), "parallel-a")
        self.assertEqual(self.git(checkout_b, "branch", "--show-current"), "parallel-b")
        self.assertIn('return "parallel-a"', (checkout_a / "src/message.py").read_text())
        self.assertIn('return "parallel-b"', (checkout_b / "src/message.py").read_text())
        self.assertEqual((self.repo / "tracked").read_text(), "baseline")
        self.assertIn('return "baseline"', (self.repo / "src/message.py").read_text())


class RegisteredRepositoryTests(WorkspaceFixture):
    def test_registered_tasks_share_objects_but_not_working_files(self):
        self.cli("register", "project", self.repo)
        self.assertIn("project", self.cli("repos"))
        a = Path(self.cli("start", "project", "one"))
        b = Path(self.cli("start", "project", "two"))
        self.assertTrue((a / ".git").is_file())
        self.assertEqual(self.git(a, "rev-parse", "--git-common-dir"),
                         self.git(b, "rev-parse", "--git-common-dir"))
        self.assertEqual(self.git(a, "branch", "--show-current"), "workspace/one")
        (a / "tracked").write_text("changed")
        self.assertEqual((b / "tracked").read_text(), "baseline")
        self.cli("run", "one", "--", "true")
        self.cli("finish", "one")
        self.cli("clean", "--min-age-days", "0")
        self.assertEqual((a / "tracked").read_text(), "changed")
        self.assertEqual(self.git(b, "status", "--porcelain"), "")
        self.assertNotIn(".repositories", self.cli("list"))

    def test_clone_option_and_legacy_checkout_are_preserved(self):
        old = self.start("old")
        self.cli("register", "project", self.repo)
        clone = Path(self.cli("start", "project", "independent", "--clone"))
        self.assertTrue((clone / ".git").is_dir())
        self.assertTrue((old / ".git").is_dir())
        self.cli("run", "old", "--", "true")
        self.cli("register", "project", self.repo, success=False)
        self.cli("start", "unknown", "missing", success=False)

    def test_fetch_picks_latest_remote_branch_and_export_refuses_linked_tree(self):
        self.cli("register", "project", self.repo)
        self.git(self.repo, "switch", "-c", "topic")
        (self.repo / "tracked").write_text("new")
        self.git(self.repo, "commit", "-am", "Update")
        checkout = Path(self.cli("start", "project", "fresh", "--ref", "topic"))
        self.assertEqual((checkout / "tracked").read_text(), "new")
        self.cli("export", "fresh", success=False)


class ProcessControlTests(WorkspaceFixture):
    """Fake systemd user manager: records scope launches and tracks unit state files."""

    def setUp(self):
        super().setUp()
        self.units = self.base / "units"
        self.units.mkdir()
        runtime = self.base / "runtime"
        (runtime / "systemd").mkdir(parents=True)
        (runtime / "systemd/private").touch()
        tools = self.base / "tools"
        tools.mkdir()
        self.log = self.base / "systemd.log"
        (tools / "systemd-run").write_text(f"""#!{sys.executable}
import os, sys
with open(os.environ["FAKE_LOG"], "a") as log:
    print(*sys.argv[1:], file=log)
command = sys.argv[sys.argv.index("--") + 1:]
os.execvp(command[0], command)
""")
        (tools / "systemctl").write_text(
            '#!/bin/sh\n'
            'echo "$*" >> "$FAKE_LOG"\n'
            'case "$2" in\n'
            'list-units) for a in "$@"; do pattern=$a; done\n'
            '  for u in "$FAKE_UNITS"/*; do n=${u##*/}; case "$n" in $pattern) echo "$n loaded active running x";; esac; done ;;\n'
            'stop) shift 2; for n in "$@"; do rm -f "$FAKE_UNITS/$n"; done ;;\n'
            'esac\n'
        )
        for tool in tools.iterdir():
            tool.chmod(0o700)
        self.env = {**os.environ, "XDG_RUNTIME_DIR": str(runtime), "FAKE_LOG": str(self.log),
                    "FAKE_UNITS": str(self.units), "PATH": f"{tools}:{os.environ['PATH']}"}

    def test_run_places_the_command_in_a_named_task_scope(self):
        checkout = self.start()
        self.env["PWD"] = str(self.repo)
        code = 'import os; print(os.getcwd()); print(os.environ["PWD"])'
        self.assertEqual(self.cli("run", "task", "--", sys.executable, "-c", code).splitlines(),
                         [str(checkout), str(checkout)])
        launch = self.log.read_text()
        self.assertIn("--user --scope", launch)
        self.assertRegex(launch, r"--unit=agent-task:task:\d+\.scope")

    def test_scope_launch_receives_a_runtime_directory_even_when_the_caller_has_none(self):
        self.start()
        source = SCRIPT.read_text()
        self.assertLess(source.index("scoped = user_manager()"), source.index("env = os.environ.copy()\n    with directory"))

    def test_leftover_processes_block_finish_until_the_task_is_stopped(self):
        self.start()
        (self.units / "agent-task:task:41.scope").touch()
        (self.units / "agent-task:task-other:42.scope").touch()
        self.cli("finish", "task", success=False)
        self.cli("run", "task", "--", "true", success=False)
        self.assertIn("running", self.cli("list"))
        self.cli("stop", "task")
        self.assertEqual([unit.name for unit in self.units.iterdir()], ["agent-task:task-other:42.scope"])
        self.cli("finish", "task")

    def test_task_spelling_must_match_scope_identity(self):
        checkout = self.start("Task")
        unit = self.units / "agent-task:Task:41.scope"
        unit.touch()
        for command in (("run", "task", "--", "true"), ("stop", "task"), ("path", "task")):
            with self.subTest(command=command):
                result = subprocess.run(self.command(*command), env=self.env, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Use the exact ID shown by ws list.", result.stderr)
        self.assertTrue(unit.exists())
        self.assertEqual(self.cli("path", "Task"), str(checkout))
        self.cli("run", "Task", "--", "true", success=False)
        self.cli("stop", "Task")
        self.assertFalse(unit.exists())
        self.cli("run", "Task", "--", "true")


class RetirementTests(WorkspaceFixture):
    URL = "https://example.invalid/owner/repo.git"

    def setUp(self):
        super().setUp()
        self.remote = self.base / "remote.git"
        subprocess.run(["git", "clone", "--quiet", "--bare", self.repo, self.remote], check=True)
        config = self.base / "gitconfig"
        config.write_text(f'[url "{self.remote}"]\n\tinsteadOf = {self.URL}\n'
                          "[user]\n\tname = Test\n\temail = test@example.invalid\n")
        self.env = {**self.env, "GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_NOSYSTEM": "1"}
        self.checkout = Path(self.cli("start", self.URL, "task"))

    def g(self, *args):
        return subprocess.check_output(["git", "-C", self.checkout, *args], text=True,
                                       env=self.env, stderr=subprocess.PIPE).strip()

    def test_export_includes_files_beside_the_checkout_but_not_caches(self):
        (self.checkout.parent / "notes.md").write_text("beside")
        self.cli("run", "task", "--", "sh", "-c", 'echo junk > "$XDG_CACHE_HOME/junk"')
        data = subprocess.run(self.command("export", "task"), capture_output=True, check=True, env=self.env).stdout
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            names = archive.getnames()
        self.assertIn("notes.md", names)
        self.assertFalse([name for name in names if name.startswith("cache")])

    def test_export_refuses_when_a_linked_worktree_lives_outside_the_task(self):
        self.g("worktree", "add", "-q", "-b", "side", str(self.base / "outside-worktree"))
        result = subprocess.run(self.command("export", "task"), capture_output=True, env=self.env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"linked worktree", result.stderr)

    def test_a_worktree_inside_disposable_storage_blocks_finish_export_and_cleanup(self):
        self.g("worktree", "add", "-q", "-b", "side", str(self.checkout.parent / "cache/tmp/experiment"))
        for command in (["export", "task"], ["finish", "task"]):
            result = subprocess.run(self.command(*command), capture_output=True, env=self.env)
            self.assertNotEqual(result.returncode, 0, command)
            self.assertIn(b"disposable", result.stderr)
        (self.checkout.parent / "released").touch()
        subprocess.run(self.command("clean", "--min-age-days", "0"), capture_output=True, env=self.env)
        self.assertTrue((self.checkout.parent / "cache/tmp/experiment/tracked").exists())

    def test_cleanup_keeps_a_scratch_worktree_when_git_cannot_read_the_checkout(self):
        worktree = self.checkout.parent / "cache/tmp/experiment"
        self.g("worktree", "add", "-q", "-b", "side", str(worktree))
        (self.checkout.parent / "released").touch()
        # A damaged repository: every git command in the checkout now fails.
        (self.checkout / ".git/HEAD").write_text("garbage\n")
        result = subprocess.run(self.command("clean", "--min-age-days", "0"), capture_output=True, env=self.env)
        self.assertTrue((worktree / "tracked").exists())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"disposable", result.stderr)

    def test_a_relative_worktree_record_still_blocks_finish_and_cleanup(self):
        worktree = self.checkout.parent / "cache/tmp/experiment"
        self.g("worktree", "add", "-q", "-b", "side", str(worktree))
        # Newer Git (worktree.useRelativePaths) stores the record relative to itself.
        record = next((self.checkout / ".git/worktrees").iterdir()) / "gitdir"
        record.write_text(os.path.relpath(worktree / ".git", record.parent) + "\n")
        result = subprocess.run(self.command("finish", "task"), capture_output=True, env=self.env)
        self.assertIn(b"disposable", result.stderr)
        (self.checkout.parent / "released").touch()
        subprocess.run(self.command("clean", "--min-age-days", "0"), capture_output=True, env=self.env)
        self.assertTrue((worktree / "tracked").exists())

    def test_cleanup_keeps_a_worktree_that_another_repository_put_in_the_cache(self):
        other = self.base / "elsewhere"
        subprocess.run(["git", "clone", "-q", str(self.repo), str(other)], check=True)
        worktree = self.checkout.parent / "cache/tmp/foreign"
        self.git(other, "worktree", "add", "-q", "-b", "foreign", str(worktree))
        (self.checkout.parent / "released").touch()
        result = subprocess.run(self.command("clean", "--min-age-days", "0"), capture_output=True, env=self.env)
        self.assertTrue((worktree / "tracked").exists())
        self.assertIn(b"worktree", result.stderr)

    def test_finish_refuses_a_worktree_that_another_repository_put_in_the_cache(self):
        other = self.base / "elsewhere"
        subprocess.run(["git", "clone", "-q", str(self.repo), str(other)], check=True)
        self.git(other, "worktree", "add", "-q", "-b", "foreign", str(self.checkout.parent / "cache/tmp/foreign"))
        result = subprocess.run(self.command("finish", "task"), capture_output=True, env=self.env)
        self.assertIn(b"disposable", result.stderr)

    def test_export_refuses_when_git_cannot_read_the_config(self):
        with open(self.checkout / ".git/config", "a") as config:
            config.write("[core\n\tworktree = /elsewhere\n")
        result = subprocess.run(self.command("export", "task"), capture_output=True, env=self.env)
        self.assertNotEqual(result.returncode, 0)

    def test_a_worktree_of_a_repository_under_a_modules_folder_still_blocks_cleanup(self):
        other = self.base / "modules" / "app"
        subprocess.run(["git", "clone", "-q", str(self.repo), str(other)], check=True)
        worktree = self.checkout.parent / "cache/tmp/foreign"
        self.git(other, "worktree", "add", "-q", "-b", "foreign", str(worktree))
        (self.checkout.parent / "released").touch()
        result = subprocess.run(self.command("clean", "--min-age-days", "0"), capture_output=True, env=self.env)
        self.assertTrue((worktree / "tracked").exists())
        self.assertIn(b"worktree", result.stderr)

    def test_a_worktree_added_from_inside_a_submodule_still_blocks_cleanup(self):
        superproject = self.base / "super"
        subprocess.run(["git", "clone", "-q", str(self.repo), str(superproject)], check=True)
        subprocess.run(["git", "-C", str(superproject), "-c", "protocol.file.allow=always", "submodule",
                        "add", "-q", str(self.repo), "sub"], check=True, env=self.env)
        worktree = self.checkout.parent / "cache/tmp/wt"
        self.git(superproject / "sub", "worktree", "add", "-q", "-b", "f2", str(worktree))
        (worktree / "precious").write_text("uncommitted")
        result = subprocess.run(self.command("finish", "task"), capture_output=True, env=self.env)
        self.assertIn(b"disposable", result.stderr)
        (self.checkout.parent / "released").touch()
        subprocess.run(self.command("clean", "--min-age-days", "0"), capture_output=True, env=self.env)
        self.assertTrue((worktree / "precious").exists())

    def test_a_checkout_in_the_cache_with_its_git_directory_elsewhere_is_kept(self):
        worktree = self.checkout.parent / "cache/tmp/wt"
        subprocess.run(["git", "clone", "-q", "--separate-git-dir", str(self.base / "elsewhere.git"),
                        str(self.repo), str(worktree)], check=True)
        (worktree / "precious").write_text("uncommitted")
        result = subprocess.run(self.command("finish", "task"), capture_output=True, env=self.env)
        self.assertIn(b"disposable", result.stderr)
        (self.checkout.parent / "released").touch()
        subprocess.run(self.command("clean", "--min-age-days", "0"), capture_output=True, env=self.env)
        self.assertTrue((worktree / "precious").exists())

    @unittest.skipIf(os.geteuid() == 0, "root ignores directory permissions")
    def test_an_unreadable_cache_directory_names_the_remedy(self):
        locked = self.checkout.parent / "cache/tool/locked"
        locked.mkdir(parents=True)
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o700)
        result = subprocess.run(self.command("finish", "task"), capture_output=True, env=self.env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"chmod -R u+rX", result.stderr)

    def test_list_does_not_call_a_hand_made_directory_a_reservation(self):
        (self.root / "hand-made").mkdir()
        subprocess.run(["git", "init", "-q", str(self.root / "hand-made")], check=True)
        self.assertRegex(self.cli("list"), r"(?m)^hand-made\tunmanaged\t\S*/managed/hand-made$")

    def test_export_refuses_a_repository_that_borrows_objects_from_outside(self):
        alternates = self.checkout / ".git/objects/info/alternates"
        alternates.parent.mkdir(parents=True, exist_ok=True)
        alternates.write_text(str(self.base / "repository/.git/objects") + "\n")
        result = subprocess.run(self.command("export", "task"), capture_output=True, env=self.env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"outside the task", result.stderr)

    def test_export_streams_the_whole_checkout_including_local_only_files(self):
        (self.checkout / "keep.private").write_text("ignored")
        data = subprocess.run(self.command("export", "task"), capture_output=True, check=True, env=self.env).stdout
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            names = archive.getnames()
        self.assertIn("checkout/keep.private", names)
        self.assertIn("checkout/.git/HEAD", names)


if __name__ == "__main__":
    unittest.main()
