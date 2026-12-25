# SPDX-License-Identifier: AGPL-3.0-only
"""service.commit says it gives one commit in full, and run.changed the patch of what was committed, but both read git
through run.git, which takes every byte for UTF-8: a commit that touches a file in another encoding raises instead."""
import pathlib, subprocess, sys, tempfile, types, unittest, unittest.mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import run, service


class CommitNotUtf8(unittest.TestCase):
    def test_a_commit_of_a_file_that_is_not_utf8_is_still_read(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*args):
                return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout.strip()
            git("init", "-q", "-b", "main")
            (pathlib.Path(d) / "code.py").write_text("one = 1\n")
            git("add", "-A"); git("commit", "--no-gpg-sign", "--no-verify", "-qm", "one")
            (pathlib.Path(d) / "names.txt").write_bytes(b"name = caf\xe9\n")   # Latin-1; without a NUL byte git shows it as text
            git("add", "-A"); git("commit", "--no-gpg-sign", "--no-verify", "-qm", "two")
            head = git("rev-parse", "HEAD")
            application = types.SimpleNamespace(path=pathlib.Path(d), ref="main", config={"name": "example"})
            never = types.SimpleNamespace(last_seen=lambda *asked: None)
            readers = {"service.commit": lambda: service.commit(None, "example", head)["text"],
                       "run.changed": lambda: run.changed(application, never, "reviewer", {"commit": head})[1]}
            with unittest.mock.patch.object(run, "applications", return_value={"example": application}):
                for name, read in readers.items():
                    with self.subTest(reader=name):
                        try:
                            text = read()
                        except UnicodeDecodeError as error:
                            self.fail(f"{name} can't read a commit whose file is not UTF-8: {error}")
                        self.assertIn("+name = caf", text)   # how the odd byte itself is shown is left open


if __name__ == "__main__":
    unittest.main()
