# SPDX-License-Identifier: AGPL-3.0-only
"""An account at X: what mentions it and its figures are read, posts and replies are sent, found again and undone, only as the account itself, and the token stands in no address."""
import calendar, copy, pathlib, sys, time, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, connectors, nyx, service
import test_account_files, test_network
from test_path import APP

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_network.Network).items() if not name.startswith("test_")})

ME, MENTIONS, POSTS, SEND = ("GET", "/2/users/me"), ("GET", "/2/users/100/mentions"), ("GET", "/2/users/100/tweets"), ("POST", "/2/tweets")
FOUND = {"found": True, "ref": "https://x.com/Acme/status/500", "undo": {"post": "500"}}


def stamp(ago=0): return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - ago))


def no(status, detail="no"): return status, {"title": "No", "status": status, "detail": detail}, {}


class X(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.answers[ME] = {"data": {"id": "100", "username": "Acme", "public_metrics": {"followers_count": 12, "following_count": 3, "post_count": 40}}}   # a name counts in any case
        self.answers[SEND] = {"data": {"id": "500", "text": "x"}}
    def tearDown(self):
        for _, path, _, headers in self.asked:
            self.assertNotIn("the-key", path); self.assertEqual(headers.get("Authorization"), "Bearer the-key")
    def x(self, do, fails=False, at="/@acme", **more): return self.ask("x", {"do": do, "location": self.root + at, **more}, fails=fails)
    def act(self, fails=False, **content): return self.x("act", fails=fails, id="action-1", content=content)
    def find(self, since=60, **content): return self.x("find", id="action-1", content=content, since=since and time.time() - since)
    def query(self, place):
        (path,) = [path for method, path, _, _ in self.asked if (method, path.partition("?")[0]) == place]
        return {name: value for name, (value,) in urllib.parse.parse_qs(urllib.parse.urlsplit(path).query).items()}
    def sent(self): return [body for method, _, body, _ in self.asked if method == "POST"]

    def test_what_mentions_the_account_is_read_but_for_its_own_and_one_page_of_it(self):
        page = {"data": [{"id": "1", "author_id": "7", "created_at": stamp(60), "text": "the first wor…", "note_post": {"text": "the first words and all the others"}},
                         {"id": "2", "author_id": "100", "created_at": stamp(60), "text": "its own"}, {"id": "3", "author_id": "9", "created_at": stamp(60), "text": "hello"}],
                "includes": {"users": [{"id": "7", "username": "sam"}]}}
        self.answers[MENTIONS] = {**page, "meta": {"next_token": "n1"}}
        told = self.x("read"); first, second = told["items"]
        self.assertEqual((first["id"], first["at"]), ("1", page["data"][0]["created_at"]))
        self.assertEqual(first["text"], "post 1 by sam, https://x.com/sam/status/1\n\nthe first words and all the others")
        self.assertEqual(second["text"], "post 3 by someone, https://x.com/i/status/3\n\nhello")
        self.assertEqual(told["more"], "mentions older than the newest 50 were not read"); self.assertEqual(len(self.asked), 2)   # whose sign-in it is, and one page
        asked = self.query(MENTIONS); since = calendar.timegm(time.strptime(asked.pop("start_time"), "%Y-%m-%dT%H:%M:%SZ")); self.assertAlmostEqual(since, time.time() - 14 * 86400, delta=60)
        self.assertEqual(asked, {"max_results": "50", "post.fields": "created_at,entities,note_post", "expansions": "author_id", "user.fields": "username"})
        self.answers[MENTIONS] = {**page, "meta": {}}; self.assertNotIn("more", self.x("read"))
        self.answers[MENTIONS] = {"meta": {"result_count": 0}}; self.assertEqual(self.x("read"), {"items": []})
        self.answers[MENTIONS] = {"errors": [{"title": "Not Found Error"}]}; self.assertIn("errors and no posts", self.x("read", fails=True))   # never said to be none
    def test_the_figures_are_one_item_a_day(self):
        self.answers[POSTS] = {"data": [{"id": "500", "created_at": "2030-01-02T10:00:00.000Z", "text": "Version 2 is out", "public_metrics": {"reply_count": 1, "repost_count": 2, "quote_count": 0, "like_count": 7}}]}
        (one,) = self.x("read", at="/@acme/figures")["items"]
        self.assertRegex(one["id"], r"^figures@\d{4}-\d\d-\d\d$"); self.assertIn("12 followers, 3 following, 40 posts", one["text"])
        self.assertIn("post 500 of 2030-01-02, https://x.com/Acme/status/500: 1 replies, 2 reposts, 0 quotes, 7 likes\nVersion 2 is out", one["text"])
        self.assertEqual(self.query(POSTS), {"max_results": "50", "exclude": "retweets", "post.fields": "created_at,entities,note_post,public_metrics"})
    def test_a_post_and_a_reply_are_sent_as_they_were_approved(self):
        self.assertEqual(self.act(text="Out now.", disclosure="Drafted with AI."), {"done": True, "ref": "https://x.com/Acme/status/500", "undo": {"post": "500"}})
        self.assertTrue(self.act(text="Yes.", reply_to="1890000000000000000")["done"])
        self.assertEqual(self.sent(), [{"text": "Out now.\n\nDrafted with AI."}, {"text": "Yes.", "reply": {"in_reply_to_tweet_id": "1890000000000000000"}}])
        self.assertEqual(self.asked[-1][3]["Idempotency-Key"], "action-1")
    def test_a_text_is_counted_as_x_counts_it_and_one_too_long_is_refused_with_nothing_asked(self):
        link = "https://example.com/" + "a" * 300
        for text in ("x" * 281, f"{link} " + "x" * 257, "\u6c49" * 140 + "x"):
            with self.subTest(text[:30]):
                told = self.act(text=text); self.assertIs(told["done"], False); self.assertNotIn("later", told); self.assertIn("at most 280", told["why"]); self.assertIn("this one has 281", told["why"])
        self.assertEqual(self.asked, [])
        for text in ("x" * 280, f"{link} " + "x" * 256, "\u6c49" * 140, "\u201c" * 280): self.assertTrue(self.act(text=text)["done"], text[:30])
    def test_a_refusal_is_certain_and_one_that_may_pass_is_taken_later(self):
        for status, later in ((400, False), (401, True), (402, True), (403, False), (429, True)):
            with self.subTest(status):
                self.answers[SEND] = no(status, "not now"); self.assertEqual(self.act(text="x"), {"done": False, "why": f"the network answered {status}: not now", **({"later": True} if later else {})})
        for count, status in enumerate((408, 409, 500, 503), 6):   # it may be there, or still come: unknown, and sent once
            with self.subTest(status): self.answers[SEND] = no(status); self.act(fails=True, text="x"); self.assertEqual(len(self.sent()), count)
    def test_a_403_is_of_the_post_unless_x_names_the_app_or_the_account(self):
        for kind, later in (("missing-scopes", True), ("client-forbidden", True), ("spend-cap-reached", True), ("not-authorized-for-resource", False), ("about:blank", False)):
            with self.subTest(kind): self.answers[SEND] = 403, {"type": f"https://api.x.com/2/problems/{kind}", "status": 403, "detail": "no"}, {}; self.assertEqual(self.act(text="x"), {"done": False, "why": "the network answered 403: no", **({"later": True} if later else {})})
        for kind in ("idempotency-conflict", "idempotency-key-mismatch", "idempotency-response-unavailable"):   # it may be there already
            with self.subTest(kind): self.answers[SEND] = 422, {"type": f"https://api.x.com/2/problems/{kind}", "detail": "no"}, {}; self.act(fails=True, text="x")
    def test_a_text_is_as_long_as_x_says(self):
        family, link = "\U0001F468\u200D\U0001F469\u200D\U0001F467\u200D\U0001F466", "https://example.com/a?b=c"
        for text, long in ((family, 2), ("\U0001F44D\U0001F3FD", 2), ("\U0001F1E9\U0001F1EA\U0001F1EB\U0001F1F7", 4), ("\u2764\uFE0F", 2), ("1\uFE0F\u20E3", 2), ("\u00A9\uFE0F", 2), ("\u00A9", 1), ("\u24C2\uFE0F", 2), ("a\uFE0F", 3), ("5\uFE0F", 3), ("\u6c49\uFE0F", 4), ("123 #1", 6), ("cafe\u0301", 4), ("\u6c49\u5b57", 4), (link, 23), (f"({link}).", 26), (f"{link}\uff0c" + "\u6c49" * 10, 45), (f"{link}\u6c49", 25),
                           ("see example.com/new now", 31), ("example.com", 23), ("Node.js and main.py", 19), ("a@example.com", 13), ("x" * 270 + family, 272)):
            with self.subTest(text): self.assertEqual(service.shared().weighed(text), long)
    def test_what_is_read_is_what_was_written(self):
        self.answers[MENTIONS] = {"data": [{"id": "1", "author_id": "7", "created_at": stamp(60), "text": "is a &lt; b &amp;&amp; c? https://t.co/a", "entities": {"urls": [{"url": "https://t.co/a", "expanded_url": "https://example.com/12"}]}}]}
        self.assertTrue(self.x("read")["items"][0]["text"].endswith("\n\nis a < b && c? https://example.com/12"))
    def test_what_fails_before_the_post_is_sent_is_certain(self):
        for status in (401, 402, 429, 500):
            with self.subTest(status): self.answers[ME] = no(status); told = self.act(text="x"); self.assertEqual((told["done"], told["later"]), (False, True))
        self.assertEqual(self.sent(), [])
    def test_a_sign_in_for_another_account_is_refused(self):
        self.assertEqual(self.x("check"), {"as": "Acme"}); self.assertEqual([path.partition("?")[0] for _, path, _, _ in self.asked], ["/2/users/me"])
        words = "the sign-in is for another account"
        for do, more in (("check", {}), ("read", {}), ("find", {"content": {"text": "x"}, "since": time.time()})):
            with self.subTest(do): self.assertIn(words, self.x(do, fails=True, at="/@other", **more))
        self.assertEqual(self.x("act", at="/@other", id="a", content={"text": "x"}), {"done": False, "why": words, "later": True}); self.assertEqual({path.partition("?")[0] for _, path, _, _ in self.asked}, {"/2/users/me"})
    def test_a_post_is_found_again_as_x_wrote_it(self):
        def there(text, ago=0, meta={}, **more): self.answers[POSTS] = {"data": [{"id": "500", "created_at": stamp(ago), "text": text, **more}], "meta": meta}
        link = "https://example.com/new?a=1&copy=2"
        there("New &amp; out: https://t.co/a", entities={"urls": [{"url": "https://t.co/a", "expanded_url": link}]})
        self.assertEqual(self.find(text=f"New & out: {link}"), FOUND)
        self.assertEqual(self.query(POSTS), {"max_results": "50", "exclude": "retweets", "post.fields": "created_at,entities,note_post", "expansions": "referenced_posts"})
        for text in ("Another: https://example.com/other", "See example.com for more", "Thanks @kim"): self.assertEqual(self.find(text=text), {}, text)   # X may write these its own way
        self.assertEqual(self.find(text="never sent"), {"found": False})
        there("caf\u00e9"); self.assertEqual(self.find(text="cafe\u0301"), FOUND)   # X joins an accent to its letter
        under = [{"type": "replied_to", "id": "1"}]
        there("@sam @kim Yes, @sam it does.", referenced_posts=under); self.assertEqual(self.find(text="Yes, @sam it does.", reply_to="1"), FOUND)
        self.assertEqual(self.find(text="Yes, @sam it does.", reply_to="2"), {})
        there("@sam Yes.", referenced_posts=under); self.assertEqual(self.find(text="Yes.", reply_to="1"), FOUND); self.assertEqual(self.find(text="Yes.", reply_to="2"), {"found": False})
        there("Yes.", referenced_posts=under); self.assertEqual(self.find(text="Yes."), {"found": False})   # a reply is no post of its own
        there("Yes.", referenced_posts=[{"type": "quoted", "id": "1"}]); self.assertEqual(self.find(text="Yes."), FOUND)
        self.assertEqual(self.find(since=None, text="Yes."), {})
        there("Yes.", ago=86400); self.assertEqual(self.find(text="Yes."), {"found": False})   # the same words from the day before are another effect
        there("Other.", meta={"next_token": "n1"}); self.assertEqual(self.find(text="Yes."), {})   # a short page that is not the last: not every post was looked at
    def test_undoing_is_done_only_when_x_says_so(self):
        for deleted in (True, False):
            self.answers[("DELETE", "/2/tweets/500")] = {"data": {"deleted": deleted}}; self.assertEqual(self.x("undo", undo={"post": "500"}), {"done": deleted})
    def test_what_a_post_brought_is_told_and_one_that_is_missing_is_not_known(self):
        self.answers[("GET", "/2/tweets")] = {"data": [{"id": "500", "public_metrics": {"reply_count": 1, "repost_count": 2, "quote_count": 0, "like_count": 7}}], "errors": [{"resource_id": "501"}]}
        self.assertEqual(self.x("figures", of=[{"post": "501"}, {"post": "500"}]), {"figures": [None, {"replies": 1, "reposts": 2, "quotes": 0, "likes": 7}]})
        self.assertEqual(self.query(("GET", "/2/tweets")), {"ids": "501,500", "post.fields": "public_metrics"})
        self.asked.clear(); self.x("figures", of=[{"post": "500"}] * 120); self.assertEqual(len(self.asked), 2)


class Settings(unittest.TestCase):
    def setUp(self):
        files = test_account_files.files_of(APP); self.name, made, self.why = service.account_files(files, "x", "https://api.x.com/@acme")
        self.made, self.config = made, nyx.load({**files, **made})[0]
    def test_an_account_has_usable_settings_made_for_it(self):
        self.assertEqual((self.name, self.why), ("x", "")); self.assertEqual(nyx.shape(self.config), [])
        self.assertEqual((self.config["outputs"]["x"]["location"], self.config["sources"]["x-figures"]["location"], self.config["jobs"]["x-replies"]["schedule"]), ("https://api.x.com/@acme", "https://api.x.com/@acme/figures", "hourly"))
        self.assertIn("at most 230 (each Chinese, Japanese or Korean letter and each emoji counts as two) characters", self.made["jobs/x-posts.md"].decode()); self.assertIn("x", connectors.CHECKS); self.assertIn("x", service.WORDS_ALONE)
    def test_it_is_read_hourly_at_most_and_at_its_own_host_alone(self):
        for schedule in ("on_new", "every_5_minutes"):
            config = copy.deepcopy(self.config); config["jobs"]["x-replies"]["schedule"] = schedule
            (wrong,) = nyx.shape(config); self.assertIn("jobs.x-replies: x-mentions is read hourly at most: its network", wrong)
        for section, name in (("outputs", "x"), ("sources", "x-mentions")):
            config = copy.deepcopy(self.config); config[section][name]["location"] = "https://x.com/@acme"
            (wrong,) = nyx.shape(config); self.assertIn(f"{section}.{name}.location must be an address that begins with https://api.x.com/", wrong)
    def test_each_form_of_an_accounts_address_is_taken(self):
        for address in ("https://x.com/acme", "https://x.com/@acme/", "https://www.x.com/acme", "https://api.x.com/@acme"):
            with self.subTest(address): self.assertEqual(connect.account_at(address), ("x", "api.x.com", "acme"))
        for address in ("http://x.com/acme", "https://x.com/acme/status/1", "https://x.com/a-name", "https://x.com/" + "a" * 16):
            with self.subTest(address), self.assertRaisesRegex(connect.Refused, "https://x.com/<name> for X"): connect.account_at(address)
    def test_the_owner_sees_before_the_yes_what_x_will_count(self):
        item = lambda text: {"id": "a", "app": "example", "kind": "x", "content": {"text": text}}; apps = {"example": unittest.mock.Mock(config=self.config)}
        line = len(self.config["outputs"]["x"]["disclosure"]) + 2; sent = service.sending(None, item("\u6c49" * 130), apps); self.assertEqual((sent["length"], sent["most"]), (260 + line, 280)); self.assertIn("as X counts them", sent["problem"])
        self.assertEqual(service.sending(None, item("\u6c49" * 100), apps)["problem"], "")
    def test_whom_a_reply_goes_to_is_named(self):
        st = unittest.mock.Mock(); st.made_from.return_value = (["post 1 by sam, https://x.com/sam/status/1\n\nhello"], [])
        self.assertEqual(service.answered_name(st, {"id": "a"}, {"connector": "x"}, "1"), "sam")


if __name__ == "__main__":
    unittest.main()
