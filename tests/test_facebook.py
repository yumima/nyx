# SPDX-License-Identifier: AGPL-3.0-only
"""A Facebook Page as a source: its comments and figures are read, its token is checked, and the token stands in no address."""
import json, pathlib, re, sys, time, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, nyx
import test_network

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_network.Network).items() if not name.startswith("test_")})

V = "/" + re.search(r'^VERSION = "(v\d+\.0)"', (connectors.NETWORK / "facebook.py").read_text(encoding="utf-8"), re.M).group(1)
POSTS = ("GET", f"{V}/1000/published_posts")
RIGHTS = ["pages_read_engagement", "pages_read_user_content"]
ENDS = 1893578400   # 2030-01-02 10:00, by the world's clock


def no(number, status=400, words="no"):
    return status, {"error": {"message": words, "code": number}}, {}


def stamp(ago=0):
    return time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime(time.time() - ago))


def comment(id, who="7", **more):
    return {"id": id, "message": "does it run offline?", "created_time": stamp(60), "from": {"id": who, "name": "Sam"}, "permalink_url": f"https://www.facebook.com/{id}", **more}


class Facebook(Fixture):
    def page(self, do, fails=False, at="/1000", **more):
        return self.ask("facebook", {"do": do, "location": self.root + at, **more}, fails=fails)
    def token(self, **more):
        self.answers[("GET", f"{V}/me")] = {"id": "1000", "name": "Example Page"}
        self.answers[("POST", "/")] = [{"code": 200, "body": json.dumps({"data": {"type": "PAGE", "is_valid": True, "scopes": RIGHTS, "expires_at": ENDS, **more}})}]
    def tearDown(self):
        for _, path, _, headers in self.asked:
            self.assertNotIn("the-key", path); self.assertEqual(headers.get("Authorization"), "Bearer the-key")

    def test_the_comments_on_the_latest_posts_are_items_but_for_the_pages_own(self):
        under = {"data": [comment("122_3"), comment("122_4", "1000")]}
        self.answers[POSTS] = {"data": [{"id": "1000_122", "created_time": stamp(3600), "comments": {"data": [comment("122_2", comments=under)]}},
                                        {"id": "1000_100", "created_time": stamp(15 * 86400), "comments": {"data": [comment("100_1")]}}]}
        told = self.page("read")
        self.assertEqual([one["id"] for one in told["items"]], ["122_2", "122_3"]); self.assertNotIn("more", told)
        self.assertTrue(told["items"][1]["text"].startswith("comment 122_2 on post 1000_122 by Sam, "), told["items"][1]["text"])   # answered under the comment it stands under
        (since,) = urllib.parse.parse_qs(urllib.parse.urlsplit(self.asked[0][1]).query)["since"]
        self.assertAlmostEqual(int(since), time.time() - 14 * 86400, delta=60)
    def test_what_is_left_unread_is_said(self):
        more = {"paging": {"next": "https://example.com/next", "cursors": {"after": "c1"}}}
        full = {"data": [{"id": "1000_122", "created_time": stamp(3600), "comments": {"data": [comment("122_2", comments={"data": [], **more})], **more}}], **more}
        self.answers[POSTS] = full
        told = self.page("read")
        self.assertEqual(len(self.asked), 4); self.assertEqual(urllib.parse.parse_qs(urllib.parse.urlsplit(self.asked[-1][1]).query)["after"], ["c1"])
        for words in ("older answers under a comment were not read", "older comments on a post were not read", "posts older than the newest 100 were not read"): self.assertIn(words, told["more"])
        self.answers[POSTS] = lambda body: no(2, 500) if "after=c1" in self.asked[-1][1] else full
        told = self.page("read")
        self.assertEqual([one["id"] for one in told["items"]], ["122_2"]); self.assertIn("older posts could not be read", told["more"])   # a later page that fails loses nothing that was read
    def test_a_busy_page_is_asked_for_fewer_posts_at_once(self):
        def busy(body):
            most = int(urllib.parse.parse_qs(urllib.parse.urlsplit(self.asked[-1][1]).query)["limit"][0])
            return no(1, 500, "Please reduce the amount of data") if most == 25 else {"data": [{"id": "1", "x": "x" * 9_000_000}]} if most == 5 else {"data": [{"id": "1000_122", "created_time": stamp(3600), "comments": {"data": [comment("122_2")]}}]}
        self.answers[POSTS] = busy; told = self.page("read")
        self.assertEqual([one["id"] for one in told["items"]], ["122_2"]); self.assertNotIn("more", told); self.assertEqual(len(self.asked), 3)
        self.answers[POSTS] = no(1, 500); self.assertIn("too much at once", self.page("read", fails=True)); self.assertEqual(len(self.asked), 6)   # and it ends
    def test_a_refused_read_ends_with_the_networks_words_and_never_the_key(self):
        self.answers[POSTS] = no(190)
        self.assertIn("the network answered 400, number 190: no", self.page("read", fails=True))
        self.answers[POSTS] = no(190, words="bad token the-key")
        said = self.page("read", fails=True)
        self.assertIn("the network answered 400, number 190", said); self.assertNotIn("the-key", said); self.assertNotIn("bad token", said)
    def test_only_a_pages_number_is_a_location(self):
        for at in ("/example", "/groups/1000", "/1000/feed"):
            with self.subTest(at): self.assertIn("a Page is named by its number", self.page("read", fails=True, at=at))
        self.assertEqual(self.asked, [])
    def test_the_figures_are_one_item_a_day(self):
        self.answers[("GET", f"{V}/1000")] = {"name": "Example Page", "followers_count": 12}
        self.answers[POSTS] = {"data": [{"id": "1000_122", "message": "It is out.", "created_time": stamp(3600), "reactions": {"summary": {"total_count": 3}}, "comments": {"summary": {"total_count": 0}}}]}
        (one,) = self.page("read", at="/1000/figures")["items"]
        self.assertTrue(one["id"].startswith("figures@"))
        self.assertIn("12 followers", one["text"]); self.assertIn("3 reactions, 0 comments", one["text"]); self.assertNotIn("shares", one["text"])   # not given is left out, never 0
    def test_check_says_which_page_and_when_the_token_runs_out(self):
        self.token()
        self.assertEqual(self.page("check"), {"as": "1000", "note": "Example Page; its token runs out on 2030-01-02"})
        self.assertEqual([(method, path.split("?")[0]) for method, path, _, _ in self.asked], [("GET", f"{V}/me"), ("POST", "/")])
        (one,) = self.asked[1][2]["batch"]
        self.assertEqual(one["method"], "GET"); self.assertTrue(one["relative_url"].startswith(f"{V[1:]}/debug_token?"), one["relative_url"])
        self.token(expires_at=0); self.assertIn("its token has no end date", self.page("check")["note"])
        self.token(expires_at=None); self.assertIn("is not known", self.page("check")["note"])
        self.token(data_access_expires_at=ENDS); self.assertIn("it reads what people wrote until 2030-01-02", self.page("check")["note"])
    def test_a_token_whose_access_to_peoples_words_is_over_is_refused(self):
        self.token(expires_at=0, data_access_expires_at=1500000000); self.assertIn("ended on 2017-07-14", self.page("check", fails=True))
    def test_a_token_of_another_page_is_refused(self):
        self.token(); self.assertIn("the token is for 1000, not for the Page 2000", self.page("check", fails=True, at="/2000"))
    def test_a_token_that_is_no_valid_page_token_is_refused(self):
        for odd in ({"type": "USER"}, {"is_valid": False}):
            with self.subTest(odd): self.token(**odd); self.assertIn("no valid Page access token", self.page("check", fails=True))
    def test_each_right_the_token_lacks_is_named(self):
        lacks = lambda: self.page("check", fails=True).strip().splitlines()[-1].partition("the token lacks ")[2]
        for right in RIGHTS:
            with self.subTest(right):
                self.token(scopes=[one for one in RIGHTS if one != right]); self.assertEqual(lacks(), right)
        self.token(scopes=[]); self.assertEqual(lacks(), ", ".join(RIGHTS))
        self.token(granular_scopes=[{"scope": RIGHTS[0], "target_ids": ["2000"]}, {"scope": RIGHTS[1], "target_ids": ["1000"]}]); self.assertEqual(lacks(), RIGHTS[0])   # given, but for another Page
    def test_without_word_of_its_rights_a_token_is_refused(self):
        for answer in ([{"code": 400, "body": "{}"}], [None], [{"code": 200, "body": "{}"}]):
            with self.subTest(answer):
                self.token(); self.answers[("POST", "/")] = answer
                self.assertIn("did not say what the token may do", self.page("check", fails=True))
    def test_the_note_of_nyxs_own_connector_is_told_and_no_others(self):
        with unittest.mock.patch.object(connectors, "call", return_value={"as": "1000", "note": "Example\nPage"}):
            for connector, told in (("facebook", "1000 (Example Page)"), ("./connectors/own.py", "1000")):
                self.assertEqual(connectors.check(None, {"connector": connector, "location": "https://graph.facebook.com/1000"}), told)
        self.assertIn("facebook", nyx.SOURCE_CONNECTORS); self.assertIn("facebook", connectors.CHECKS)


if __name__ == "__main__":
    unittest.main()
