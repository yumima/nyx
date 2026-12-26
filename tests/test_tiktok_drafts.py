# SPDX-License-Identifier: AGPL-3.0-only
"""Photos put in the inbox of the owner's TikTok app as a draft: what doesn't fit is never sent, a refusal is certain, and the draft is asked after by its publish id."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, test_network

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_network.Network).items() if not name.startswith("test_")})   # its set-up, without its tests

ME = ("GET", "/v2/user/info/")
INIT, FETCH = ("POST", "/v2/post/publish/content/init/"), ("POST", "/v2/post/publish/status/fetch/")
FINE = {"code": "ok", "message": "", "log_id": "1"}
PHOTO, LINE = "https://photos.example.com/export.jpg", "Drafted with AI, approved by a person."


class Drafts(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.answers[INIT] = {"data": {"publish_id": "p-1"}, "error": FINE}; self.answers[ME] = {"data": {"user": {"username": "acme"}}, "error": FINE}
    def act(self, fails=False, **more):
        content = {"text": "Export works on phones.", "photos": [PHOTO], "disclosure": LINE, **more}
        return self.ask("tiktok", {"do": "act", "location": self.root + "/@acme", "id": "a", "content": content}, fails=fails)
    def find(self, **more): return self.ask("tiktok", {"do": "find", "location": self.root + "/", "id": "a", "content": {"text": "x"}, "since": 1893578400, **more})
    def refuses(self, place, status, code): self.answers[place] = (status, {"data": {}, "error": {"code": code, "message": "no: the-key", "log_id": "1"}}, {})

    def test_photos_with_their_text_are_taken_as_a_draft(self):
        self.assertEqual(self.act(title=" Export "), {"taken": "p-1"})
        (whose, (method, path, body, headers)) = self.asked; self.assertEqual((whose[0], whose[1].partition("?")[0]), ME)
        self.assertEqual(((method, path), headers["Authorization"]), (INIT, "Bearer the-key"))
        self.assertEqual(body, {"media_type": "PHOTO", "post_mode": "MEDIA_UPLOAD", "post_info": {"title": "Export", "description": f"Export works on phones.\n\n{LINE}"},
                                "source_info": {"source": "PULL_FROM_URL", "photo_images": [PHOTO], "photo_cover_index": 0}})
        self.assertEqual(self.act(photos=[PHOTO] * 35, title="t" * 90), {"taken": "p-1"}); self.act(); self.assertEqual(self.asked[-1][2]["post_info"]["title"], "")   # as much as fits, and no title at all
    def test_what_does_not_fit_is_refused_before_anything_is_asked(self):
        for wrong in ({"photos": []}, {"photos": None}, {"photos": ["http://photos.example.com/export.jpg"]}, {"photos": [PHOTO] * 36}, {"photos": ["https://me:word@example.com/export.jpg"]}, {"photos": PHOTO}, {"photos": [7]},
                      {"title": "t" * 91}, {"title": 7}, {"text": "\U0001F600" * 2000}, {"text": ""}, {"reply_to": "700"}):
            with self.subTest(str(wrong)[:60]):
                said = self.act(**wrong); self.assertIs(said["done"], False); self.assertTrue(said["why"]); self.assertNotIn("later", said)
        self.assertEqual(self.asked, [])
    def test_nothing_is_sent_with_the_sign_in_of_another_account(self):
        for answer in ({"data": {"user": {"username": "other"}}, "error": FINE}, {"data": {}, "error": {"code": "access_token_invalid"}}, (401, {"error": {"code": "access_token_invalid"}}, {}), (500, "", {})):
            with self.subTest(answer):
                self.answers[ME] = answer; said = self.act(); self.assertEqual((said["done"], said["later"]), (False, True))   # certain, and it may go out once the sign-in is mended
        self.assertEqual({path.partition("?")[0] for _, path, *_ in self.asked}, {ME[1]})
    def test_half_an_emoji_leaves_nothing_unknown(self):
        self.refuses(INIT, 400, "invalid_param")
        for more in ({"text": "New export \ud83d"}, {"title": "New \ud83d"}): self.assertEqual(self.act(**more), {"done": False, "why": "TikTok refused it: invalid_param"})
    def test_for_an_output_the_right_to_put_a_draft_there_is_asked_after(self):
        check = lambda fails=False, **more: self.ask("tiktok", {"do": "check", "location": self.root + "/@acme", **more}, fails=fails)
        self.assertEqual(check(), {"as": "acme"}); self.assertEqual(len(self.asked), 1)   # a source needs no such right
        self.refuses(FETCH, 400, "invalid_publish_id"); self.assertEqual(check(acts=True), {"as": "acme"})
        self.refuses(FETCH, 401, "scope_not_authorized"); why = connectors.why({}, connectors.Ended(check(fails=True, acts=True).strip())); self.assertTrue(connectors.key_refused(why))   # so signing in again is what is named
        self.assertNotIn(INIT[1], [path for _, path, *_ in self.asked])
    def test_a_refusal_is_certain_and_says_whether_the_same_draft_may_be_taken_later(self):
        for status, code, later in ((403, "spam_risk_too_many_pending_share", True), (403, "url_ownership_unverified", True), (401, "scope_not_authorized", True), (429, "rate_limit_exceeded", True),
                                    (400, "invalid_param", False), (403, "spam_risk_user_banned_from_posting", False), (200, "invalid_param", False)):
            with self.subTest(code=code, status=status):
                self.refuses(INIT, status, code)
                self.assertEqual(self.act(), {"done": False, "why": f"TikTok refused it: {code}" + (": the photos must lie at a domain you verified for your app there" if code == "url_ownership_unverified" else ""), **({"later": True} if later else {})})   # its message, which holds the key, is not in it
        self.refuses(INIT, 400, "Odd the-key"); self.assertEqual(self.act(), {"done": False, "why": "TikTok refused it: 400"})
        self.answers[INIT] = (429, "slow down", {}); self.assertEqual(self.act(), {"done": False, "why": "TikTok refused it: 429", "later": True})
        self.refuses(INIT, 200, "Odd the-key"); said = self.act(); self.assertIs(said["done"], False); self.assertNotIn("the-key", said["why"])
    def test_a_failure_that_says_nothing_of_the_draft_ends_the_program(self):
        for status in (500, 408):
            self.refuses(INIT, status, "internal_error"); self.assertIn(f"HTTP Error {status}", self.act(fails=True))
        self.answers[INIT] = (303, "", {"Location": self.root + "/elsewhere"}); self.act(fails=True); self.assertEqual(self.asked[-1][:2], ("GET", "/elsewhere"))   # the 404 is another address's
    def test_without_its_publish_id_nothing_is_asked_and_nothing_is_told(self):
        self.assertEqual(self.find(), {}); self.assertEqual(self.asked, [])
    def test_what_became_of_it_is_asked_by_its_publish_id(self):
        there, on_its_way = {"found": True, "ref": "TikTok inbox: p-1", "undo": None}, {"taken": "p-1"}
        for data, answer in (({"status": "SEND_TO_USER_INBOX"}, there), ({"status": "PUBLISH_COMPLETE"}, there), ({"status": "PROCESSING_DOWNLOAD"}, on_its_way), ({"status": "PROCESSING_UPLOAD"}, on_its_way),
                             ({"status": "FAILED", "fail_reason": "picture_size_check_failed"}, {"done": False, "why": "TikTok gave it up: picture_size_check_failed"}),
                             ({"status": "FAILED", "fail_reason": "Odd the-key"}, {"done": False, "why": "TikTok gave it up: no reason given"}), ({"status": "ANOTHER"}, {}), ({}, {})):
            with self.subTest(data):
                self.answers[FETCH] = {"data": data, "error": FINE}
                self.assertEqual(self.find(taken="p-1"), answer); self.assertEqual((self.asked[-1][:2], self.asked[-1][2]), (FETCH, {"publish_id": "p-1"}))
        for code in ("invalid_publish_id", "token_not_authorized_for_specified_publish_id"): self.refuses(FETCH, 400, code); self.assertEqual(self.find(taken="p-1"), {})
        self.refuses(FETCH, 429, "rate_limit_exceeded"); self.assertEqual(self.find(taken="p-1"), {"done": False, "why": "TikTok does not say what became of it: rate_limit_exceeded", "later": True})


if __name__ == "__main__":
    unittest.main()
