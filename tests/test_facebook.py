# SPDX-License-Identifier: AGPL-3.0-only
"""A Facebook Page: its comments and figures are read, posts and answers are sent, found again and undone, its token is checked, and the token stands in no address."""
import json, pathlib, re, sys, time, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, nyx, service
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

    def test_an_output_needs_the_rights_to_post_and_to_answer_too(self):
        lacks = lambda **more: self.page("check", fails=True, **more).strip().splitlines()[-1].partition("the token lacks ")[2]
        self.token(); self.assertEqual(lacks(acts=True), "pages_manage_posts, pages_manage_engagement"); self.assertIn("as", self.page("check"))
        self.token(scopes=[*RIGHTS, "pages_manage_posts", "pages_manage_engagement"]); self.assertIn("as", self.page("check", acts=True))
        output = {"connector": "facebook", "location": "https://graph.facebook.com/1000", "max_a_day": 1}
        for table, do, told in ((output, "check", True), (output, "act", None), ({name: value for name, value in output.items() if name != "max_a_day"}, "check", None)):
            with unittest.mock.patch.object(connectors, "not_ready", lambda *args: ""), unittest.mock.patch.object(connectors.seal, "run", return_value=b"{}") as run:
                connectors.call(type("Where", (), {"home": None, "app": "example", "files": {}})(), table, {"do": do})
            self.assertEqual(json.loads(run.call_args[0][1]).get("acts"), told)
    def act(self, fails=False, **content):
        return self.page("act", fails=fails, id="a", content=content)
    def posts(self):
        return [(path, body) for method, path, body, _ in self.asked if method == "POST"]
    def refused(self, told, later=False):
        self.assertIs(told["done"], False); self.assertEqual(told.get("later"), True if later else None, told)
    def test_a_post_carries_its_link_and_disclosure_and_is_undone(self):
        self.answers[("POST", f"{V}/1000/feed")] = {"id": "1000_122"}
        self.assertEqual(self.act(text="Out now.", link="https://example.com/new", disclosure="Drafted with AI."),
                         {"done": True, "ref": "https://www.facebook.com/1000_122", "undo": {"post": "1000_122"}})
        self.assertEqual(self.posts(), [(f"{V}/1000/feed", {"message": "Out now.\n\nDrafted with AI.", "link": "https://example.com/new"})])
        for success in (True, False):
            self.answers[("DELETE", f"{V}/1000_122")] = {"success": success}
            self.assertEqual(self.page("undo", undo={"post": "1000_122"}), {"done": success}); self.assertEqual(self.asked[-1][:2], ("DELETE", f"{V}/1000_122"))
    def test_an_answer_goes_under_its_comment_and_is_undone(self):
        self.answers[("GET", f"{V}/122_2")] = {"id": "122_2", "can_comment": True}
        self.answers[("POST", f"{V}/122_2/comments")] = {"id": "122_9"}
        self.assertEqual(self.act(text="Yes.", reply_to="122_2"), {"done": True, "ref": "https://www.facebook.com/122_9", "undo": {"comment": "122_9"}})
        self.assertEqual(self.posts(), [(f"{V}/122_2/comments", {"message": "Yes."})])
        self.answers[("DELETE", f"{V}/122_9")] = {"success": True}
        self.assertEqual(self.page("undo", undo={"comment": "122_9"}), {"done": True}); self.assertEqual(self.asked[-1][:2], ("DELETE", f"{V}/122_9"))
    def test_what_is_unfit_is_refused_with_nothing_asked(self):
        for content in ({"text": " "}, {"text": "x", "link": "https://example.com", "reply_to": "122_2"}, {"text": "x", "link": "javascript:x"},
                        {"text": "x", "link": 7}, {"text": "x", "reply_to": "122_2/../me"}):
            with self.subTest(content): self.refused(self.act(**content))
        self.refused(self.page("act", at="/groups/1000", id="a", content={"text": "x"}))
        self.assertEqual(self.asked, [])
    def test_a_comment_that_cant_be_answered_gets_no_answer(self):
        for answer in ({"id": "122_2", "can_comment": False}, {"id": "122_2"}, no(100)):
            with self.subTest(answer): self.answers[("GET", f"{V}/122_2")] = answer; self.refused(self.act(text="x", reply_to="122_2"))
        self.assertEqual(self.posts(), [])
    def test_a_refusal_that_may_pass_is_taken_later(self):
        for number in (190, 4, 10, 17, 32, 200, 299, 368, 613, 80001):   # a right that is lacking too: the post itself is not at fault
            for status in (400, 403):
                with self.subTest(number=number, status=status):
                    self.answers[("POST", f"{V}/1000/feed")] = self.answers[("GET", f"{V}/122_2")] = no(number, status)
                    told = self.act(text="x"); self.refused(told, later=True); self.assertIn(f"number {number}", told["why"])
                    self.refused(self.act(text="x", reply_to="122_2"), later=True)
    def test_a_refusal_of_the_post_itself_is_certain(self):
        for answer in (no(506), no(100)):
            with self.subTest(answer): self.answers[("POST", f"{V}/1000/feed")] = answer; self.refused(self.act(text="x"))
    def test_what_may_have_been_posted_is_unknown_and_sent_once(self):
        unknown = (no(1), no(2), no(2, 500), no(None, 503), no(100, 408), {"error": "x"}, "no JSON")
        for count, answer in enumerate(unknown, 1):
            with self.subTest(answer): self.answers[("POST", f"{V}/1000/feed")] = answer; self.act(fails=True, text="x"); self.assertEqual(len(self.posts()), count)
        self.assertEqual(len(self.posts()), 7)
    def test_a_refusal_by_an_address_it_was_led_on_to_is_unknown(self):
        self.answers[("POST", f"{V}/1000/feed")] = (303, "", {"Location": self.root + "/elsewhere"})
        self.answers[("GET", "/elsewhere")] = no(190)   # not even by a number that would have it sent again
        self.act(fails=True, text="x"); self.assertEqual(self.asked[-1][:2], ("GET", "/elsewhere"))   # the refusal is another address's: it says nothing of the post
    def test_the_networks_own_trouble_before_an_answer_is_taken_later(self):
        self.answers[("GET", f"{V}/122_2")] = no(2, 500)
        self.refused(self.act(text="x", reply_to="122_2"), later=True); self.assertEqual(self.posts(), [])
    def test_a_post_is_found_again_by_its_words_and_link(self):
        link, since = "https://example.com/new", time.time() - 60
        find = lambda since=since, **content: self.page("find", id="a", content=content, since=since)
        def listed(ago=0, **more):
            self.answers[POSTS] = {"data": [{"id": "1000_122", "message": "Out now.\n\nIt is fast.", "created_time": stamp(ago), "attachments": {"data": [{"unshimmed_url": link}]}}], **more}
        found = {"found": True, "ref": "https://www.facebook.com/1000_122", "undo": {"post": "1000_122"}}
        listed()
        for content in ({"text": "Out now.\n\nIt is fast."}, {"text": "Out now. It is  fast."}, {"text": "Out now.\n\nIt is fast.", "link": link}):
            with self.subTest(content): self.assertEqual(find(**content), found if "link" in content else {})   # a post that leads somewhere the effect doesn't name may be another
        self.assertEqual(find(text="Out now.\n\nIt is fast.", link=link), found)
        other = {"id": "1000_123", "message": "Out now.\n\nIt is fast.", "created_time": stamp(), "attachments": {"data": [{"unshimmed_url": "https://example.com/other"}]}}
        self.answers[POSTS]["data"].insert(0, other); self.assertEqual(find(text="Out now.\n\nIt is fast.", link=link), found)   # a newer one with other links hides nothing
        self.answers[POSTS]["data"] = [{**other, "attachments": {"data": []}}]; self.assertEqual(find(text="Out now. It is fast."), {**found, "ref": "https://www.facebook.com/1000_123", "undo": {"post": "1000_123"}}); listed()
        same = "Out now.\n\nIt is fast."
        self.assertEqual(find(text=same, link="https://example.com/other"), {})
        self.assertEqual(find(text="Other words."), {"found": False})
        self.assertEqual(find(since=None, text=same), {})
        listed(86400); self.assertEqual(find(text=same), {"found": False})   # the same words from the day before are another effect
        listed(paging={"next": "https://example.com/next"}); self.assertEqual(find(text="Other words."), {})   # not every post was looked at
        listed(); del self.answers[POSTS]["data"][0]["created_time"]; self.assertEqual(find(text=same), {})
    def test_an_answer_is_found_again_when_the_page_wrote_it(self):
        for who, told in (({"from": {"id": "1000"}}, {"found": True, "ref": "https://www.facebook.com/122_9", "undo": {"comment": "122_9"}}), ({"from": {"id": "7"}}, {"found": False}), ({}, {})):
            with self.subTest(who):
                self.answers[("GET", f"{V}/122_2/comments")] = {"data": [{"id": "122_9", "message": "Yes.", "created_time": stamp(), **who}]}
                self.assertEqual(self.page("find", id="a", content={"text": "Yes.", "reply_to": "122_2"}, since=time.time() - 60), told)
    def test_what_a_post_and_an_answer_brought_is_told(self):
        there = {f"{V}/1000_122": {"id": "1000_122", "reactions": {"summary": {"total_count": 3}}, "comments": {"summary": {"total_count": 1}}, "shares": {"count": 2}}, f"{V}/122_9": {"id": "122_9", "like_count": 4, "comment_count": 0}}
        def batch(body):
            found = [there.get("/" + one["relative_url"].partition("?")[0]) for one in body["batch"]]
            return [{"code": 200, "body": json.dumps(one)} if one else {"code": 404, "body": "{}"} for one in found]
        self.answers[("POST", "/")] = batch
        self.assertEqual(self.page("figures", of=[{"post": "1000_122"}, {"comment": "122_9"}, {"post": "1000_1"}]),
                         {"figures": [{"reactions": 3, "comments": 1, "shares": 2}, {"likes": 4, "replies": 0}, None]})
        self.asked.clear(); told = self.page("figures", of=[{"post": "1000_122"}] * 120)["figures"]; self.assertEqual((len(told), told.count(None), len(self.asked)), (120, 0, 3))   # many in one request
        for broken in ({"error": "x"}, [], no(2, 500)): self.answers[("POST", "/")] = broken; self.assertEqual(self.page("figures", of=[{"post": "1000_122"}]), {"figures": [None]})
        self.assertIn("facebook", nyx.OUTPUT_CONNECTORS)
    def test_whom_an_answer_goes_to_is_named_only_when_it_can_be_told(self):
        line = lambda who: f"comment 122_2 on post 1000_122 by {who}, https://www.facebook.com/122_2\n\nhello"
        for shown, told in (([line("Sam Smith")], "Sam Smith"), ([line("Sam Smith"), line("Kim")], "122_2"), ([], "122_2")):
            st = unittest.mock.Mock(); st.made_from.return_value = (shown, [])
            self.assertEqual(service.answered_name(st, {"id": "a"}, {"connector": "facebook"}, "122_2"), told)
    def test_an_answer_itself_is_not_answered(self):
        self.answers[("GET", f"{V}/122_3")] = {"id": "122_3", "can_comment": True, "parent": {"id": "122_2"}}
        told = self.act(text="x", reply_to="122_3"); self.refused(told); self.assertIn("the comment it stands under is 122_2", told["why"]); self.assertEqual(self.posts(), [])


if __name__ == "__main__":
    unittest.main()
