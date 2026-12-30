# SPDX-License-Identifier: AGPL-3.0-only
"""merging.meets says that where it can't be told whether the main branch met a change, it did. Where git can't compare the two commits, as after the main branch's history was rewritten, it raises instead."""
import pathlib, subprocess, sys, tempfile, types, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import merging


class MeetsUntellable(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.path = pathlib.Path(folder.name)
        self.git("init", "-q", "-b", "main")
        (self.path / "one.txt").write_text("one\n")
        self.start = self.commit("two.txt", "two\n")
        self.git("checkout", "-q", "-b", "nyx/fix-1")
        self.item = {"content": {"commit": self.commit("one.txt", "one, changed\n"), "base": self.start}}
        self.git("checkout", "-q", "main")

    def git(self, *words):
        return subprocess.run(["git", "-C", str(self.path), "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false", *words],
                              check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, name, text):
        (self.path / name).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"changes {name}")
        return self.git("rev-parse", "HEAD")

    def meets(self, base, tested):
        try:
            return merging.meets(types.SimpleNamespace(path=self.path), self.item, base, tested)
        except subprocess.CalledProcessError as error:
            self.fail(f"it can't be told, so the answer is yes, and git's error came out instead: {error.stderr}")

    def test_what_git_can_compare_is_told(self):
        self.assertIs(self.meets(self.commit("two.txt", "two, changed\n"), self.start), False)
        self.assertIs(self.meets(self.commit("one.txt", "one, otherwise\n"), self.start), True)

    def test_where_git_can_not_compare_them_it_did(self):
        now = self.commit("two.txt", "two, changed\n")
        with self.subTest("the commit it was tested with is no longer in the repository"):
            self.assertIs(self.meets(now, "a" * 40), True)
        self.git("checkout", "-q", "--orphan", "rewritten")
        rewritten = self.commit("two.txt", "two, in a new history\n")
        with self.subTest("the main branch's history was rewritten and shares no commit with the old one"):
            self.assertIs(self.meets(rewritten, self.start), True)


if __name__ == "__main__":
    unittest.main()
