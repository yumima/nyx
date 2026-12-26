# SPDX-License-Identifier: AGPL-3.0-only
"""What is wrong with host.toml is said also while no application is listed, by nyx check and after an update."""
import contextlib, io, json, os, pathlib, sys, tempfile, unittest, unittest.mock
REPOSITORY = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY))
import nyx, ops, run


class CheckHostAlone(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name)
        self.home = run.Home(root / "config", root / "data")
        self.home.config.mkdir()
        named = unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)})
        named.start(); self.addCleanup(named.stop)
        self.host = self.home.config / "host.toml"
    def check(self, *words):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): code = nyx.main(["check", *words])
        return code, out.getvalue()

    def test_what_is_wrong_with_it_is_shown_with_no_application(self):
        for text, expected in (('owner = ""\n', "owner must name the owner's account"), ("owner = \n", "can't be read: ")):
            with self.subTest(text):
                self.host.write_text(text)
                code, said = self.check()
                self.assertEqual(code, 1); self.assertIn(f"host.toml: {expected}", said); self.assertIn("No applications listed in ", said)
                code, said = self.check("--json")
                found = json.loads(said)["host"]
                self.assertEqual(code, 1); self.assertTrue(found and found[0].startswith(expected), found)
                self.assertIn(f"  host.toml: {expected}", "\n".join(ops.refused_settings(self.home, REPOSITORY / "nyx.py")))
    def test_a_usable_one_and_none_at_all_are_no_mistake(self):
        for text in (None, 'owner = "me"\n', 'owner = "me"\n\n[applications.shop.engines]\nbuilder = "other"\n'):
            with self.subTest(text):
                if text is not None: self.host.write_text(text)
                self.assertEqual(nyx.checked([], self.home)["host"], [])
                self.assertEqual(ops.refused_settings(self.home, REPOSITORY / "nyx.py"), [])


if __name__ == "__main__":
    unittest.main()
