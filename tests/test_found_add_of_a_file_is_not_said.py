# SPDX-License-Identifier: AGPL-3.0-only
"""`nyx add <a file>` is refused as "is not a repository", which says the owner wrote a repository wrong; it is not one at all, and nothing was added."""
import contextlib, io, os, pathlib, sys, tempfile, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run


class Added(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); root = pathlib.Path(self.dir.name)
        self.root = root
        (root / "notes.txt").write_text("not an application\n")
        self.home = run.Home(root / "config", root / "data")
        patch = unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}); patch.start(); self.addCleanup(patch.stop)
    def tearDown(self): self.dir.cleanup()

    def command(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): code = nyx.main(list(args))
        return code, out.getvalue()

    def test_nyx_add_of_a_file_says_what_is_wrong_with_it_and_lists_nothing(self):
        code, said = self.command("add", str(self.root / "notes.txt"))
        self.assertEqual(code, 1)
        self.assertIn("nothing was added", said)          # nothing is listed, as the command says
        self.assertFalse((self.home.config / "apps").exists())
        self.assertNotIn("is not a repository", said)     # it is not a repository at all: say what it is
        self.assertIn(str(self.root / "notes.txt"), said)


if __name__ == "__main__":
    unittest.main()
