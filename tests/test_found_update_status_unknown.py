# SPDX-License-Identifier: AGPL-3.0-only
"""nyx update takes a git status that failed for a copy without changes, and switches a copy that has changes of its own."""
import pathlib, subprocess, sys, tempfile, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import ops, run


class UnknownStatus(unittest.TestCase):
    def test_a_copy_whose_changes_cant_be_asked_for_is_not_updated(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder).resolve()
            repo, far, home = root / "nyx-copy", root / "far", run.Home(root / "config", root / "data")
            (repo / "tests").mkdir(parents=True)
            def git(*args): return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout.strip()
            git("init", "-q", "-b", "main")
            (repo / "mine.txt").write_text("as published\n")
            (repo / "tests/test_x.py").write_text("import unittest\nclass T(unittest.TestCase):\n    def test_x(self): pass\n")
            git("add", "-A"); git("commit", "-qm", "one"); git("tag", "v0.1.0")
            (repo / "new.txt").write_text("new\n"); git("add", "-A"); git("commit", "-qm", "two"); git("tag", "v0.2.0")
            git("checkout", "-q", "--detach", "v0.1.0")
            subprocess.run(["git", "init", "-q", "--bare", str(far)], check=True, capture_output=True); git("remote", "add", "origin", str(far))
            before = git("rev-parse", "HEAD")
            (repo / "mine.txt").write_text("changed by the owner\n")   # a change of its own, in a file both versions have alike: git's checkout carries it along
            git("config", "status.showUntrackedFiles", "nonsense")     # git status ends with an error and prints nothing; every other command works
            with unittest.mock.patch.object(ops, "restarted", lambda home, script, windows=True: ([], True)):   # never the service of the account that runs this test
                what, ok = ops.update(repo, home, lambda line: None)
            self.assertEqual(git("rev-parse", "HEAD"), before, f"a copy with changes of its own was switched: {what}")
            self.assertFalse(ok, what)


if __name__ == "__main__":
    unittest.main()
