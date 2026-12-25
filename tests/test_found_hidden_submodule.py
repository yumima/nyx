# SPDX-License-Identifier: AGPL-3.0-only
"""guard.changed_paths says it gives the paths a change touches, but it leaves out a submodule that the change's own
.gitmodules asks git to ignore: a change can put one on a guarded path and the guard never hears of that path."""
import pathlib, subprocess, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import guard


class HiddenSubmodule(unittest.TestCase):
    def test_a_submodule_the_change_asks_to_ignore_is_still_a_changed_path(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*args):
                return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout
            git("init", "-q", "-b", "main")
            (pathlib.Path(d) / "code.py").write_text("one = 1\n")
            git("add", "-A"); git("commit", "--no-gpg-sign", "--no-verify", "-qm", "one")
            linked = git("rev-parse", "HEAD").strip()   # any commit does: git keeps only its name
            git("checkout", "-qb", "nyx/x")
            (pathlib.Path(d) / ".gitmodules").write_text('[submodule "extra"]\n\tpath = .nyx/extra\n\turl = https://example.com/extra.git\n\tignore = all\n')
            git("add", ".gitmodules"); git("update-index", "--add", "--cacheinfo", f"160000,{linked},.nyx/extra")
            git("commit", "--no-gpg-sign", "--no-verify", "-qm", "two")
            self.assertEqual(git("ls-tree", "-r", "--name-only", "HEAD").split(), [".gitmodules", ".nyx/extra", "code.py"])   # the commit does hold it
            self.assertEqual(sorted(guard.changed_paths(d, "main", "nyx/x")), [".gitmodules", ".nyx/extra"])


if __name__ == "__main__":
    unittest.main()
