# SPDX-License-Identifier: AGPL-3.0-only
"""A pull request a person turned to another branch is not found when an earlier change's pull request, for a branch of the same name, went into the main one."""
import pathlib, sys, types, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost

MADE = 1_700_000_000   # 2023-11-14T22:13:20Z
BRANCH = "nyx/finder-0123456789"
EARLIER = {"html_url": "https://code.example/owner/example/pull/1", "state": "closed", "merged_at": None, "created_at": "2023-01-01T00:00:00Z", "base": "main"}
TURNED = {"html_url": "https://code.example/owner/example/pull/2", "state": "closed", "merged_at": "2023-11-16T00:00:00Z", "created_at": "2023-11-15T00:00:00Z", "base": "release"}


class RetargetedAfterEarlier(unittest.TestCase):
    def standing(self, *there):
        """How the proposal stands, with these pull requests at the code host, the newest first as it lists them."""
        def ask(table, token, method, path, body=None):
            into = urllib.parse.parse_qs(urllib.parse.urlsplit(path).query).get("base")
            return 200, [one for one in there if into is None or one["base"] == into[0]]
        config = {"name": "example", "repo": "owner/example", "code_host": {"connector": "github"}}
        application = types.SimpleNamespace(config=config, ref="origin/main", path=pathlib.Path("/nowhere"))
        home = types.SimpleNamespace(host=lambda: {})
        item = {"kind": "pull-request", "id": "a1", "made": MADE, "ref": TURNED["html_url"], "content": {"branch": BRANCH}}
        with unittest.mock.patch.object(codehost, "ask", ask):
            return codehost.standing(home, application, item)

    def test_a_pull_request_turned_to_another_branch_tells_how_it_stands(self):
        self.assertEqual(self.standing(TURNED), "merged")

    def test_an_earlier_changes_pull_request_does_not_hide_it(self):
        self.assertEqual(self.standing(TURNED, EARLIER), "merged", "an earlier change's pull request into the main branch hid this item's own")


if __name__ == "__main__":
    unittest.main()
