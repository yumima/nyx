# SPDX-License-Identifier: AGPL-3.0-only
"""What an engine said of its change is told at the code host without where things are on this computer: an
application's folder outside the home folder, such as below /srv, and Nyx's own, are not told there either."""
import pathlib, sys, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost

PLACE = "/srv/kept-here/shop"   # below nobody's home folder


class FolderOutsideHome(unittest.TestCase):
    def said(self, summary):
        """The text of the comment Nyx writes under the pull request of an application whose checkout is at PLACE."""
        home = types.SimpleNamespace(data=pathlib.Path("/srv/nyx-data"), config=pathlib.Path("/srv/nyx-config"))
        application = types.SimpleNamespace(path=pathlib.Path(PLACE), kept=None, config={"name": "shop", "repo": "o/shop"})
        item = {"id": "a1", "app": "shop", "job": "coder", "ref": "https://example.com/o/shop/pull/7",
                "content": {"commit": "c" * 40, "branch": "nyx/coder-1", "summary": summary, "tests": "passed"}}
        sent = []
        def ask(table, token, method, path, body=None):
            sent.append(body["body"])
            return 201, {}
        with unittest.mock.patch.object(codehost, "table_of", lambda *given: {"connector": "github"}), \
             unittest.mock.patch.object(codehost, "token_of", lambda *given: "the-key"), \
             unittest.mock.patch.object(codehost, "pages", lambda *given: (200, [])), \
             unittest.mock.patch.object(codehost, "ask", ask):
            self.assertTrue(codehost.comment(home, application, item))
        self.assertEqual(len(sent), 1)
        return sent[0]

    def test_where_the_application_is_kept_is_not_told_at_the_code_host(self):
        text = self.said(f"The total is rounded once now, in {PLACE}/total.py.")
        self.assertIn("The total is rounded once now", text)   # the words themselves are told
        self.assertNotIn(PLACE, text); self.assertIn("in shop/total.py.", text)
    def test_a_short_folder_spoils_no_other_path_and_a_home_folder_is_never_told(self):
        home, application = types.SimpleNamespace(data=pathlib.Path("/data"), config=pathlib.Path("/config")), types.SimpleNamespace(path=pathlib.Path("/app"), kept=None)
        told = lambda text: codehost.placeless(home, application, text)
        with unittest.mock.patch.object(pathlib.Path, "home", lambda: pathlib.Path("/people/ann")):
            self.assertEqual(told("src/app/main.py, ./app, https://example.com/app and /app/main.py"), "src/app/main.py, ./app, https://example.com/app and app/main.py")
            self.assertEqual(told("/people/ann/x, /people/ann-old/y and file:///people/ann_backup"), "~/x, ~-old/y and file://~_backup")
    def test_a_folder_is_not_told_whatever_stands_right_before_it(self):
        text = self.said(f"gcc -I{PLACE}/include; a\\n{PLACE}/x.py; \x1b[31m{PLACE}/y.py"); self.assertNotIn(PLACE, text); self.assertIn("-Ishop/include", text)
    def test_neither_are_nyx_s_own_folders(self):
        text = self.said(f"See /srv/nyx-data/work/shop/x.log, /srv/nyx-config/host.toml and {pathlib.Path.home()}/a. It is in {PLACE}.")
        self.assertIn("See <nyx>/work/shop/x.log, <nyx>/host.toml and ~/a. It is in shop.", text)


if __name__ == "__main__":
    unittest.main()
