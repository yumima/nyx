# SPDX-License-Identifier: AGPL-3.0-only
"""`nyx add <a bare name>` is refused as "is not a folder on this computer", which says the owner wrote a path wrong; it was written as a repository (owner/name), and nothing was added."""
import contextlib, io, os, pathlib, sys, tempfile, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run


class BareName(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); root = pathlib.Path(self.dir.name)
        self.root = root
        self.home = run.Home(root / "config", root / "data")
        patch = unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}); patch.start(); self.addCleanup(patch.stop)
    def tearDown(self): self.dir.cleanup()

    def command(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): code = nyx.main(list(args))
        return code, out.getvalue()

    def test_nyx_add_of_a_bare_name_is_said_as_a_repository_not_as_a_path(self):
        code, said = self.command("add", "nyx/nyx")
        self.assertEqual(code, 1)
        self.assertIn("nothing was added", said)          # nothing is listed, as the command says
        self.assertFalse((self.home.config / "apps").exists())
        self.assertNotIn("is not a folder on this computer", said)   # it was written as a repository: say what is wrong with it
        self.assertIn("is not a repository", said)


if __name__ == "__main__":
    unittest.main()
