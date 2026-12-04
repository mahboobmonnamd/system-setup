import io
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest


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

class WorkspaceTests(WorkspaceFixture):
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
        ))
        try:
            for _ in range(100):
                if ready.exists():
                    break
                time.sleep(0.02)
            self.assertTrue(ready.exists())
            self.cli("finish", "task", success=False)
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
        ))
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
            ), stdout=subprocess.PIPE, stderr=subprocess.PIPE))
        results = [worker.communicate(timeout=12) + (worker.returncode,) for worker in workers]
        self.assertTrue(all(result[2] == 0 for result in results), results)
        self.assertEqual(self.git(checkout_a, "branch", "--show-current"), "parallel-a")
        self.assertEqual(self.git(checkout_b, "branch", "--show-current"), "parallel-b")
        self.assertIn('return "parallel-a"', (checkout_a / "src/message.py").read_text())
        self.assertIn('return "parallel-b"', (checkout_b / "src/message.py").read_text())
        self.assertEqual((self.repo / "tracked").read_text(), "baseline")
        self.assertIn('return "baseline"', (self.repo / "src/message.py").read_text())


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
        helpers = {
            "systemd-run": (
                'echo "$*" >> "$FAKE_LOG"\n'
                'while [ "$1" != -- ]; do shift; done; shift; exec "$@"'
            ),
            "systemctl": (
                'echo "$*" >> "$FAKE_LOG"\n'
                'case "$2" in\n'
                'list-units) for a in "$@"; do pattern=$a; done\n'
                '  for u in "$FAKE_UNITS"/*; do n=${u##*/}; case "$n" in $pattern) echo "$n loaded active running x";; esac; done ;;\n'
                'stop) shift 2; for n in "$@"; do rm -f "$FAKE_UNITS/$n"; done ;;\n'
                'esac'
            ),
        }
        for name, body in helpers.items():
            (tools / name).write_text(f"#!/bin/sh\n{body}\n")
            (tools / name).chmod(0o700)
        self.env = {**os.environ, "XDG_RUNTIME_DIR": str(runtime), "FAKE_LOG": str(self.log),
                    "FAKE_UNITS": str(self.units), "PATH": f"{tools}:{os.environ['PATH']}"}

    def test_run_places_the_command_in_a_named_task_scope(self):
        self.start()
        self.assertEqual(self.cli("run", "task", "--", "echo", "inside"), "inside")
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
        self.assertIn("running", self.cli("list"))
        self.cli("stop", "task")
        self.assertEqual([unit.name for unit in self.units.iterdir()], ["agent-task:task-other:42.scope"])
        self.cli("finish", "task")


class RetirementTests(WorkspaceFixture):
    URL = "https://example.invalid/owner/repo.git"

    def setUp(self):
        super().setUp()
        self.remote = self.base / "remote.git"
        subprocess.run(["git", "clone", "--quiet", "--bare", self.repo, self.remote], check=True)
        config = self.base / "gitconfig"
        config.write_text(f'[url "{self.remote}"]\n\tinsteadOf = {self.URL}\n'
                          "[user]\n\tname = Test\n\temail = test@example.invalid\n")
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_NOSYSTEM": "1"}
        self.checkout = Path(self.cli("start", self.URL, "task"))

    def g(self, *args):
        return subprocess.check_output(["git", "-C", self.checkout, *args], text=True,
                                       env=self.env, stderr=subprocess.PIPE).strip()

    def refused(self, reason, *flags):
        result = subprocess.run(self.command("remove", "task", *flags), capture_output=True,
                                text=True, env=self.env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(reason, result.stderr)
        self.assertTrue(self.checkout.exists())

    def test_only_a_released_fully_published_checkout_is_removed(self):
        self.refused("finish")
        self.cli("finish", "task")
        self.cli("remove", "task")
        self.assertFalse(self.checkout.parent.exists())

    def test_every_kind_of_local_only_work_blocks_removal(self):
        self.cli("finish", "task")
        (self.checkout / "new").write_text("untracked")
        self.refused("uncommitted or untracked")
        (self.checkout / "new").unlink()
        (self.checkout / "secret.private").write_text("ignored")
        self.refused("ignored files")
        (self.checkout / "secret.private").unlink()
        (self.checkout / "tracked").write_text("stash me")
        self.g("stash")
        self.refused("stash")
        self.g("stash", "drop")
        self.g("switch", "-qc", "local-only")
        self.g("commit", "-qm", "local", "--allow-empty")
        self.g("switch", "-q", "main")
        self.refused("not on origin")
        self.g("push", "-q", "origin", "local-only")
        self.g("tag", "keep-me")
        self.refused("tag")
        self.g("tag", "-d", "keep-me")
        self.g("update-index", "--assume-unchanged", "tracked")
        (self.checkout / "tracked").write_text("hidden edit")
        self.refused("hidden from status")

    def test_deleted_remote_branch_and_reflog_only_commits_are_detected(self):
        self.g("switch", "-qc", "topic")
        self.g("commit", "-qm", "topic", "--allow-empty")
        self.g("push", "-q", "origin", "topic")
        self.cli("finish", "task")
        subprocess.run(["git", "-C", self.remote, "branch", "-qD", "topic"], check=True)
        self.refused("not on origin")
        self.g("switch", "-q", "main")
        self.g("branch", "-qD", "topic")
        self.refused("reflog")
        self.cli("remove", "task", "--discard-reflog")
        self.assertFalse(self.checkout.exists())

    def test_ignored_files_need_an_explicit_flag(self):
        (self.checkout / "build.private").write_text("ignored")
        self.cli("finish", "task")
        self.cli("remove", "task", "--discard-ignored")
        self.assertFalse(self.checkout.exists())

    def test_local_path_origins_and_unreachable_origins_are_refused(self):
        self.cli("finish", "task")
        self.g("remote", "set-url", "origin", str(self.remote))
        self.refused("HTTPS")
        self.g("remote", "set-url", "origin", "https://127.0.0.1:1/gone.git")
        self.refused("fetch")

    def test_nested_repositories_and_files_beside_the_checkout_block_removal(self):
        nested = self.checkout / "vendor"
        subprocess.run(["git", "init", "-q", nested], check=True, env=self.env)
        subprocess.run(["git", "-C", nested, "commit", "-qm", "only here", "--allow-empty"],
                       check=True, env=self.env)
        self.g("add", "vendor")
        self.g("commit", "-qm", "gitlink")
        self.g("push", "-q", "origin", "main")
        self.cli("finish", "task")
        self.refused("nested repository", "--discard-ignored", "--discard-reflog")
        shutil.rmtree(nested)
        self.g("rm", "-q", "--cached", "vendor")
        self.g("commit", "-qm", "drop gitlink")
        self.g("push", "-q", "origin", "main")
        notes = self.checkout.parent / "notes.md"
        notes.write_text("only copy")
        self.refused("beside the checkout", "--discard-reflog")
        notes.unlink()
        self.cli("remove", "task", "--discard-reflog")

    def test_redirected_worktree_hidden_refs_and_interrupted_operations_block_removal(self):
        self.cli("finish", "task")
        elsewhere = self.base / "elsewhere"
        shutil.copytree(self.checkout, elsewhere, ignore=shutil.ignore_patterns(".git"))
        self.g("config", "core.worktree", str(elsewhere))
        self.refused("core.worktree")
        self.g("config", "--unset", "core.worktree")
        blob = self.g("hash-object", "-w", str(self.base / "repository/tracked"))
        self.g("update-ref", "refs/wip/snapshot", blob)
        self.refused("refs/wip/snapshot")
        self.g("update-ref", "-d", "refs/wip/snapshot")
        (self.checkout / ".git/rebase-merge").mkdir()
        self.refused("in progress")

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

    def test_remove_keeps_a_worktree_that_another_repository_put_in_the_cache(self):
        other = self.base / "elsewhere"
        subprocess.run(["git", "clone", "-q", str(self.repo), str(other)], check=True)
        worktree = self.checkout.parent / "cache/tmp/foreign"
        self.git(other, "worktree", "add", "-q", "-b", "foreign", str(worktree))
        (worktree / "precious").write_text("uncommitted")
        (self.checkout.parent / "released").touch()
        self.refused("disposable storage")
        self.assertTrue((worktree / "precious").exists())

    def test_finish_refuses_a_worktree_that_another_repository_put_in_the_cache(self):
        other = self.base / "elsewhere"
        subprocess.run(["git", "clone", "-q", str(self.repo), str(other)], check=True)
        self.git(other, "worktree", "add", "-q", "-b", "foreign", str(self.checkout.parent / "cache/tmp/foreign"))
        result = subprocess.run(self.command("finish", "task"), capture_output=True, env=self.env)
        self.assertIn(b"disposable", result.stderr)

    def test_a_submodule_checkout_in_the_cache_does_not_block_cleanup(self):
        module = self.checkout.parent / "cache/uv/git/dep/sub"
        module.mkdir(parents=True)
        (module / ".git").write_text("gitdir: ../.git/modules/sub\n")
        subprocess.run(["git", "init", "-q", "--bare", str(module.parent / ".git/modules/sub")], check=True)
        (self.checkout.parent / "released").touch()
        self.cli("clean", "--min-age-days", "0")
        self.assertFalse(module.exists())

    def test_export_refuses_when_git_cannot_read_the_config(self):
        with open(self.checkout / ".git/config", "a") as config:
            config.write("[core\n\tworktree = /elsewhere\n")
        result = subprocess.run(self.command("export", "task"), capture_output=True, env=self.env)
        self.assertNotEqual(result.returncode, 0)

    def test_list_shows_interrupted_removals_and_unmanaged_entries(self):
        (self.root / ".removing-old-123").mkdir()
        (self.root / "notes.txt").write_text("mine")
        listing = self.cli("list")
        self.assertIn(".removing-old-123\tinterrupted-removal", listing)
        self.assertIn("notes.txt\tunmanaged", listing)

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

    def test_finishing_an_old_removal_keeps_the_temporary_files_of_a_task_reusing_its_name(self):
        temporary = Path(self.cli("run", "task", "--", sys.executable, "-c",
                                  "import tempfile; print(tempfile.gettempdir())"))
        (temporary / "live").write_text("in use")
        (self.root / ".removing-task-99" / "checkout").mkdir(parents=True)
        self.cli("clean", "--min-age-days", "0")
        self.assertFalse((self.root / ".removing-task-99").exists())
        self.assertTrue((temporary / "live").exists())

    def test_cleanup_finishes_an_interrupted_removal_and_nothing_else(self):
        leftover = self.root / ".removing-old-123"
        (leftover / "checkout").mkdir(parents=True)
        (leftover / "checkout/file").write_text("already verified on origin")
        (self.root / "notes.txt").write_text("mine")
        self.cli("clean", "--min-age-days", "0")
        self.assertFalse(leftover.exists())
        self.assertTrue((self.root / "notes.txt").exists())
        self.assertTrue((self.checkout / "tracked").exists())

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
