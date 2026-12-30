# SPDX-License-Identifier: AGPL-3.0-only
"""service.commits says it lists the newest commits of the main branch, but run.git strips the end of what git said, and the
separators count as blank: a last listed commit that has no message and no parent loses its empty fields, and is left out."""
import pathlib, subprocess, sys, tempfile, types, unittest, unittest.mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import run, service


class FirstCommitWithoutAMessage(unittest.TestCase):
    def test_a_first_commit_without_a_message_is_listed(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*args):
                return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout.strip()
            git("init", "-q", "-b", "main")
            (pathlib.Path(d) / "code.py").write_text("one = 1\n")
            git("add", "-A"); git("commit", "--no-gpg-sign", "--no-verify", "--allow-empty-message", "-q", "-m", "")
            (pathlib.Path(d) / "code.py").write_text("one = 2\n")
            git("add", "-A"); git("commit", "--no-gpg-sign", "--no-verify", "-q", "-m", "two")
            there = git("rev-list", "main").split()
            self.assertEqual(len(there), 2)   # both were made
            application = types.SimpleNamespace(path=pathlib.Path(d), ref="main", config={"name": "example"})
            with unittest.mock.patch.object(run, "applications", return_value={"example": application}):
                listed = [one["commit"] for one in service.commits(None)]
            self.assertCountEqual(listed, there, "a commit on the main branch is not listed")


if __name__ == "__main__":
    unittest.main()
