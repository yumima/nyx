# SPDX-License-Identifier: AGPL-3.0-only
"""What an engine said of its change is told at the code host "without where things are on this computer", but only the
home folder is taken out of it. Of an application that is kept anywhere else, such as below /srv, the comment under its
pull request tells everyone who reads it the whole path of its checkout."""
import pathlib, sys, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost

PLACE = "/srv/kept-here/shop"   # below nobody's home folder


class FolderOutsideHome(unittest.TestCase):
    def said(self, summary):
        """The text of the comment Nyx writes under the pull request of an application whose checkout is at PLACE."""
        home = types.SimpleNamespace(data=pathlib.Path("/srv/nyx-data"), config=pathlib.Path("/srv/nyx-config"))
        application = types.SimpleNamespace(path=pathlib.Path(PLACE), config={"name": "shop", "repo": "o/shop"})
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
        self.assertNotIn(PLACE, text)


if __name__ == "__main__":
    unittest.main()
