# SPDX-License-Identifier: AGPL-3.0-only
"""An account at TikTok: its figures are read, only as the account itself, and it is signed in to once a source names it."""
import pathlib, re, sys, tomllib, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, connectors, nyx, renewal
import test_network, test_signin
from test_path import APP

plain = lambda case: {name: value for name, value in vars(case).items() if not name.startswith("test_")}   # a set-up, without its tests
Fixture = type("Fixture", (unittest.TestCase,), plain(test_network.Network))
SignIn = type("SignIn", test_signin.Account.__bases__, plain(test_signin.Account))

SERVICE = renewal.SERVICES["tiktok"]
ME, VIDEOS = ("GET", "/v2/user/info/"), ("POST", "/v2/video/list/")
FINE = {"code": "ok", "message": "", "log_id": "1"}
USER = {"username": "Acme", "follower_count": 12, "following_count": 3, "likes_count": 40, "video_count": 2}   # a name counts in any case
VIDEO = {"id": "700", "create_time": 1893578400, "title": "Version 2 is out" + "!" * 300, "share_url": "https://www.tiktok.com/@acme/video/700", "view_count": 90, "like_count": 7, "comment_count": 0, "share_count": 1}
TYPED, HERE = "https://www.tiktok.com/@name", "https://open.tiktokapis.com/@name"
KEY = '[secrets]\ntiktok-key = "the sign-in"\n'
SOURCE = f'[sources.tiktok-figures]\nconnector = "tiktok"\nlocation = "{HERE}/figures"\nsecret = "tiktok-key"\n'
JOB = '[jobs.numbers]\nenabled = true\npurpose = "say what the videos brought"\nreads = ["tiktok-figures"]\nmakes = ["item"]\nmode = "shadow"\nschedule = "hourly"\n'


class TikTok(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.answers[ME] = {"data": {"user": USER}, "error": FINE}; self.videos(VIDEO)
    def tearDown(self):
        for _, path, _, headers in self.asked:
            self.assertNotIn("the-key", path); self.assertEqual(headers.get("Authorization"), "Bearer the-key")
    def videos(self, *videos, more=False): self.answers[VIDEOS] = {"data": {"videos": list(videos), "cursor": 1, "has_more": more}, "error": FINE}
    def tiktok(self, do="read", fails=False, at="/@acme/figures"): return self.ask("tiktok", {"do": do, "location": self.root + at}, fails=fails)

    def test_the_figures_are_one_item_a_day(self):
        told = self.tiktok(); (one,) = told["items"]
        self.assertRegex(one["id"], r"^figures@\d{4}-\d\d-\d\d$"); self.assertNotIn("more", told)
        self.assertIn("12 followers, 3 following, 40 likes, 2 videos", one["text"])
        self.assertIn("video 700 of 2030-01-02, https://www.tiktok.com/@acme/video/700: 90 views, 7 likes, 0 comments, 1 shares\nVersion 2 is out!", one["text"])
        self.assertEqual(len(one["text"].splitlines()[-1]), 200)
        self.assertEqual([(method, body) for method, _, body, _ in self.asked], [("GET", None), ("POST", {"max_count": 20})])
        self.assertTrue(self.asked[1][1].endswith("?fields=id,create_time,title,share_url,view_count,like_count,comment_count,share_count"))
    def test_a_count_that_was_not_given_is_left_out(self):
        self.answers[ME] = {"data": {"user": {name: value for name, value in USER.items() if name != "likes_count"}}, "error": FINE}
        self.videos({name: value for name, value in VIDEO.items() if name != "view_count"})
        (one,) = self.tiktok()["items"]
        self.assertIn("\n12 followers, 3 following, 2 videos\n", one["text"]); self.assertIn("/700: 7 likes, 0 comments, 1 shares\n", one["text"]); self.assertNotIn("views", one["text"])
    def test_what_was_left_unread_is_said(self):
        self.videos(VIDEO, more=True); self.assertEqual(self.tiktok()["more"], "videos older than the newest 20 were not read"); self.assertEqual(len(self.asked), 2)
    def test_an_error_answered_with_200_ends_it_and_an_odd_code_is_not_repeated(self):
        for place in (ME, VIDEOS):
            for error, said in (({"code": "access_token_invalid"}, "the network answered with the error access_token_invalid"), ({"code": "Odd the-words"}, "the network answered with an error"),
                                ({"code": "a" * 61}, "the network answered with an error"), ({"code": 7}, "the network answered with an error"), (None, "the network answered with an error")):
                with self.subTest(place=place, error=error):
                    before = self.answers[place]; self.answers[place] = {**before, "error": error}
                    self.assertEqual(self.tiktok(fails=True).strip(), said); self.answers[place] = before
    def test_a_sign_in_refused_in_a_200_is_mended_by_signing_in_again(self):
        table = {"connector": "tiktok", "location": HERE + "/figures"}
        for code, words in (("access_token_invalid", "it refused the sign-in"), ("scope_not_authorized", "it refused the sign-in"), ("internal_error", None)):
            with self.subTest(code):
                self.answers[ME] = {"data": {}, "error": {"code": code}}
                why = connectors.why(table, connectors.Ended(self.tiktok(fails=True).strip())); self.assertEqual(connectors.key_refused(why), words is not None)
                command = connect.mends("example", table, {"ok": False, "said": f"its key was refused: {why}" if connectors.key_refused(why) else f"it can't be used now: {why}"})
                self.assertEqual(command, f"nyx connect account example {HERE}" if words else "nyx connect app example")
    def test_another_account_and_another_place_are_refused(self):
        for do in ("read", "check"): self.assertIn("the sign-in is for another account", self.tiktok(do, fails=True, at="/@other/figures"))
        self.assertEqual({path.partition("?")[0] for _, path, _, _ in self.asked}, {ME[1]}); self.asked.clear()
        self.assertIn("only the figures of an account are read there", self.tiktok(fails=True, at="/@acme")); self.assertEqual(self.asked, [])
    def test_check_asks_for_nothing_but_the_user(self):
        for at in ("/@acme", "/@acme/figures"): self.assertEqual(self.tiktok("check", at=at), {"as": "Acme"})
        self.assertEqual([(method, path.partition("?")[0]) for method, path, _, _ in self.asked], [ME, ME])
    def test_nothing_is_taken_back_there(self):
        self.assertIn("doesn't undo", self.tiktok("undo", fails=True)); self.assertEqual(self.asked, [])


class Settings(unittest.TestCase):
    def wrong(self, text): return nyx.shape(tomllib.loads(APP + KEY + text))

    def test_it_is_a_source_at_its_own_host_read_hourly_at_most(self):
        self.assertEqual(self.wrong(SOURCE + JOB), []); self.assertIn("tiktok", connectors.CHECKS)
        (wrong,) = self.wrong((SOURCE + JOB).replace("open.tiktokapis.com", "www.tiktok.com")); self.assertIn("sources.tiktok-figures.location must be an address that begins with https://open.tiktokapis.com/", wrong)
        (wrong,) = self.wrong((SOURCE + JOB).replace('"hourly"', '"every_5_minutes"')); self.assertIn("jobs.numbers: tiktok-figures is read hourly at most: its network", wrong)
    def test_a_place_other_than_the_figures_is_refused_before_anything_is_read(self):
        (wrong,) = self.wrong((SOURCE + JOB).replace("/figures", "")); self.assertIn("sources.tiktok-figures.location must end in /figures", wrong)
        self.assertEqual(self.wrong((SOURCE + JOB).replace("/figures", "/figures/")), [])
    def test_it_is_an_output_at_the_same_place_with_the_same_key(self):
        output = f'[outputs.tiktok]\nconnector = "tiktok"\nlocation = "{HERE}/figures"\nsecret = "tiktok-key"\nmax_a_day = 1\n'; self.assertEqual(self.wrong(SOURCE + JOB + output), [])
        (wrong,) = self.wrong(output.replace('secret = "tiktok-key"\n', "")); self.assertIn("outputs.tiktok.secret is needed", wrong)
    def test_each_form_of_an_accounts_address_is_taken(self):
        for address in (TYPED, TYPED + "/", TYPED.replace("www.", ""), HERE): self.assertEqual(connect.account_at(address), ("tiktok", "open.tiktokapis.com", "name"))


class Account(SignIn):
    def setUp(self):
        SignIn.setUp(self)
        patch = unittest.mock.patch.object(renewal, "SERVICES", {"tiktok": SERVICE}); patch.start(); self.addCleanup(patch.stop)
        self.answer = 200, test_signin.GIVEN | {"scope": ",".join(SERVICE["rights"])}
    def hear(self, line):
        self.said.append(line)
        if line.startswith(SERVICE["authorize"]): self.browser(line)
    def merge_settings(self, text): (self.app / ".nyx/app.toml").write_text(APP + text); self.commit("figures")

    def test_one_no_source_names_is_refused_with_the_settings_to_add_and_they_are_right(self):
        never = unittest.mock.Mock(side_effect=AssertionError("something was asked"))
        said = self.refused(TYPED, ask=never, secret=never); never.assert_not_called(); self.assertEqual((self.said, self.forms, self.asked), ([], [], []))
        self.assertIn(".nyx/app.toml", said); self.assertIn("run the same command again", said)
        key = re.search(r'^tiktok-key = "the sign-in of the account at TikTok, renewed by Nyx"$', said, re.M)[0]; table = said[said.index("[sources."):]
        self.assertEqual(tomllib.loads(table), {"sources": {"tiktok-figures": {"connector": "tiktok", "location": HERE + "/figures", "secret": "tiktok-key"}},
                                                "outputs": {"tiktok": {"connector": "tiktok", "location": HERE, "secret": "tiktok-key", "max_a_day": 3, "disclosure": "Drafted with AI, approved by a person."}}})
        self.answer = 200, test_signin.GIVEN | {"scope": ",".join((*SERVICE["rights"], *SERVICE["to_post"]))}
        self.merge_settings(f"[secrets]\n{key}\n{table}"); self.assertIn("connected: it signs in as name", self.account(TYPED)[0])
        second = self.refused(TYPED.replace("name", "second"), ask=never, secret=never)   # its settings can stand beside the first one's
        self.assertIn("[sources.tiktok-2-figures]", second); self.assertIn('secret = "tiktok-2-key"', second)
    def test_one_a_source_names_is_signed_in_to_and_no_branch_is_made(self):
        for address in (TYPED, HERE):
            with self.subTest(address):
                self.merge_settings(KEY + SOURCE); self.kept.clear(); self.forms.clear(); self.pages.clear()
                self.assertEqual(self.account(address), ["connected: it signs in as name; its key tiktok-key is kept, encrypted for this computer and this account"])
                self.assertEqual((list(self.kept), self.branches()), ([("example", "tiktok-key")], [])); self.assertEqual(self.now("tiktok-key")["service"], "tiktok")
                (page,), (form,) = self.pages, self.forms
                self.assertEqual((page["client_key"], page["scope"], page["code_challenge_method"]), ("the-client", "user.info.basic,user.info.profile,user.info.stats,video.list", "S256"))
                self.assertRegex(page["code_challenge"], r"^[0-9a-f]{64}$"); self.assertNotIn("client_id", page)
                self.assertEqual((form["client_key"], form["client_secret"]), ("the-client", "the-client-secret"))
    def test_the_right_to_put_photos_there_is_asked_for_only_where_an_output_needs_it(self):
        self.merge_settings(KEY + SOURCE + f'[outputs.tiktok]\nconnector = "tiktok"\nlocation = "{HERE}"\nsecret = "tiktok-key"\nmax_a_day = 1\n')
        self.assertIn("the service did not give: video.upload", self.refused(TYPED)); self.assertTrue(self.pages[0]["scope"].endswith(",video.list,video.upload"))
        self.answer = 200, test_signin.GIVEN | {"scope": ",".join((*SERVICE["rights"], *SERVICE["to_post"]))}; self.assertIn("connected: it signs in as name", self.account(TYPED)[0])
    def test_an_app_without_its_secret_is_refused(self):
        self.merge_settings(KEY + SOURCE); self.assertIn("no client secret was given", self.refused(TYPED, typed=("the-client", ""))); self.assertEqual(self.forms, [])


if __name__ == "__main__":
    unittest.main()
