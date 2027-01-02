# SPDX-License-Identifier: AGPL-3.0-only
"""ops.own_checkout says why the program's folder is not the installer's to remove, commits that are on no remote among it, but
it takes every tag that begins with a v for a version of Nyx's: the owner's own commit under a tag such as "vacation" goes unsaid."""
import os, pathlib, subprocess, sys, tempfile, types, unittest, unittest.mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import ops


class OwnTagTakenForAVersion(unittest.TestCase):
    def test_a_commit_that_only_the_owners_own_tag_holds_keeps_the_folder(self):
        with tempfile.TemporaryDirectory() as d:
            top = pathlib.Path(d).resolve(); here = top / "nyx"; here.mkdir()
            home = types.SimpleNamespace(config=top / "config", data=top / "data")
            def git(*args):
                return subprocess.run(["git", "-C", str(here), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout.strip()
            with unittest.mock.patch.dict(os.environ, {"NYX_HOME": str(here), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}):
                git("init", "-q", "-b", "main"); git("remote", "add", "origin", "https://github.com/hanlexon/nyx")
                (here / "nyx.py").write_text("one = 1\n")
                git("add", "-A"); git("commit", "-q", "-m", "published"); git("update-ref", "refs/remotes/origin/main", "HEAD")
                self.assertEqual(ops.own_checkout(here, home, []), "")   # as the installer left it
                (here / "nyx.py").write_text("one = 2\n")
                git("commit", "-q", "-a", "-m", "the owner's own")
                self.assertEqual(ops.own_checkout(here, home, []), "it has commits that are on no remote")
                self.assertIsNone(ops.VERSION.fullmatch("vacation"))   # no version of Nyx's is called so
                git("tag", "vacation")
                self.assertEqual(ops.own_checkout(here, home, []), "it has commits that are on no remote", "the owner's own commit would be removed unsaid, for the name of its tag")


if __name__ == "__main__":
    unittest.main()
