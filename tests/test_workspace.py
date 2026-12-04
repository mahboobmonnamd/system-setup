import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "workspace.py"


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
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
        result = subprocess.run(self.command(*args), capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stdout.strip()

    def start(self, task="task"):
        return Path(self.cli("start", self.repo, task))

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
        checkout_a = self.start("parallel-a")
        checkout_b = Path(self.cli("start", self.repo, "parallel-b"))
        gate = self.base / "gate"
        gate.mkdir()
        workers = []
        for task, checkout in (("parallel-a", checkout_a), ("parallel-b", checkout_b)):
            ready = gate / task
            script = (
                "import pathlib, sys, time; ready=pathlib.Path(sys.argv[1]); "
                "ready.touch(); deadline=time.monotonic()+8; "
                "peers=list(ready.parent.glob('parallel-*')); "
                "exec('while len(list(ready.parent.glob(\\\"parallel-*\\\"))) < 2 and time.monotonic() < deadline: time.sleep(.02)'); "
                "assert len(list(ready.parent.glob('parallel-*'))) == 2; "
                "pathlib.Path('tracked').write_text(sys.argv[2])"
            )
            workers.append(subprocess.Popen(self.command(
                "run", task, "--", sys.executable, "-c", script, ready, task,
            ), stdout=subprocess.PIPE, stderr=subprocess.PIPE))
        results = [worker.communicate(timeout=12) + (worker.returncode,) for worker in workers]
        self.assertTrue(all(result[2] == 0 for result in results), results)
        self.assertEqual((checkout_a / "tracked").read_text(), "parallel-a")
        self.assertEqual((checkout_b / "tracked").read_text(), "parallel-b")
        self.assertEqual((self.repo / "tracked").read_text(), "baseline")


if __name__ == "__main__":
    unittest.main()
