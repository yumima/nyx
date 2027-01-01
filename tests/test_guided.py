# SPDX-License-Identifier: AGPL-3.0-only
"""Choosing an account to connect from a list: what is listed can be connected, and what is shown to be added is usable."""
import contextlib, io, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, connectors, nyx, run
import test_account
from test_path import APP

PAGE_OUTPUT = '[outputs.facebook]\nconnector = "facebook"\nlocation = "https://graph.facebook.com/1000"\nmax_a_day = 1\nsecret = "facebook-key"\n'
Fixture = type("Fixture", test_account.Account.__bases__, {name: value for name, value in vars(test_account.Account).items() if not name.startswith("test_")})


class Guided(Fixture):
    def setUp(self): Fixture.setUp(self)

    def guided(self, *answers, key="the-key"):
        """Go through it with these answers, each given when it next asks; what was said and asked is kept in self.said."""
        left = list(answers)
        def ask(question): self.said.append(question); return left.pop(0)
        def secret(question): self.said.append(question); return key
        found = connect.guided(self.home, ask, secret, say=self.said.append)
        self.assertEqual(left, [])   # it asked for all of them
        return found
    def shown(self): return "\n".join(self.said)

    def test_every_row_has_its_connector_and_says_what_it_needs(self):
        for network, row in connect.NETWORKS.items():
            with self.subTest(network):
                self.assertTrue(row["connector"] == nyx.BY_HAND or (connectors.NETWORK / (row["connector"] + ".py")).is_file())
                self.assertLessEqual({"title", "does", "needs", "terms"}, set(row)); self.assertIn("https://", row["needs"])
    def test_an_account_at_bluesky_ends_with_its_key_and_a_branch(self):
        self.assertEqual(self.guided("2", "@name.example.com"), 0)
        self.assertEqual((self.kept, self.branches()), ({("example", "bluesky-key"): "the-key"}, ["nyx/account-bluesky"]))
        self.assertIn("connected: it signs in as name.example.com", self.shown()); self.assertNotIn("the-key", self.shown())
    def test_the_lines_shown_for_any_other_are_usable_and_nothing_is_changed(self):
        for network, answers, places in (("mail", ("6", "imap.example.com", "smtp.example.com"), (("sources", "mail-mentions"), ("outputs", "mail"))),
                                         ("rednote", ("7",), (("outputs", "rednote"),)), ("youtube", ("8",), (("outputs", "youtube"),)), ("reddit", ("9",), (("outputs", "reddit"),))):
            with self.subTest(network):
                self.said.clear()
                self.assertEqual(self.guided(*answers), 0)
                self.assertEqual((self.kept, self.branches(), self.asked, (self.app / ".nyx/app.toml").read_text()), ({}, [], [], APP))
                key = [line for line in self.said if line.startswith(f"{network}-key = ")]; self.assertEqual(len(key), "key" in connect.NETWORKS[network])
                tables, = (line for line in self.said if line.startswith("["))
                text = APP + "".join(f"[secrets]\n{line}\n" for line in key) + tables
                config, wrong = nyx.load({**nyx.read_folder(self.app), "app.toml": text.encode()}); self.assertEqual(wrong, [])
                for section, name in places: self.assertEqual(config[section][name]["connector"], connect.NETWORKS[network]["connector"])
                self.assertIn("3. Then: nyx connect app example", self.shown())
    def test_a_page_no_table_names_ends_with_its_key_and_a_branch(self):
        self.signs["facebook"] = "1000"; self.assertEqual(self.guided("3", "1000"), 0)
        self.assertEqual((self.kept, self.branches()), ({("example", "facebook-key"): "the-key"}, ["nyx/account-facebook"])); self.assertIn("pages_manage_posts", self.shown())
    def test_an_account_at_x_is_in_the_list_and_what_is_said_of_its_key_is_to_sign_in(self):
        with unittest.mock.patch.object(connect, "browsed", return_value="the-key") as browsed: self.signs["x"] = "acme"; self.assertEqual(self.guided("4", "acme"), 0)
        browsed.assert_called_once(); self.assertEqual((self.kept, self.branches()), ({("example", "x-key"): "the-key"}, ["nyx/account-x"])); self.assertIn("X charges your app for each use", self.shown())
        (self.app / ".nyx/app.toml").write_text(APP + '[secrets]\nx-key = "a sign-in"\n[sources.x-mentions]\nconnector = "x"\nlocation = "https://api.x.com/@acme"\nsecret = "x-key"\n'); self.commit("read"); self.said.clear(); self.guided("4", "acme")
        self.assertIn("[outputs.", self.shown()); self.assertIn("nyx connect account example https://api.x.com/@acme", self.shown()); self.assertNotIn("nyx key set", self.shown())
        found = lambda: next(row for row in connect.connections(self.home)["accounts"] if row["name"] == "x")["accounts"][0]["command"]
        self.assertEqual(found(), "")   # it stands well: nothing is to be done
        self.kept.clear(); self.assertEqual(found(), "nyx connect account example https://api.x.com/@acme")
    def test_an_account_at_tiktok_is_in_the_list_and_its_source_comes_before_its_sign_in(self):
        self.assertEqual(self.guided("5", "ac.me"), 0); said = self.shown(); again = "nyx connect account example https://open.tiktokapis.com/@ac.me"
        self.assertEqual((self.kept, self.branches(), self.asked), ({}, [], [])); self.assertIn("TikTok must approve your app", said); self.assertIn(f"3. Then: {again}, which signs you in in your browser", said)
        key, = (line for line in self.said if line.startswith("tiktok-key = ")); tables, = (line for line in self.said if line.startswith("["))
        config, wrong = nyx.load({**nyx.read_folder(self.app), "app.toml": (APP + f"[secrets]\n{key}\n{tables}").encode()}); self.assertEqual((wrong, config["sources"]["tiktok-figures"]["location"], config["outputs"]["tiktok"]["location"]), ([], "https://open.tiktokapis.com/@ac.me/figures", "https://open.tiktokapis.com/@ac.me"))
        self.assertIn(tables.strip(), connect.source_first("tiktok", "ac.me", "tiktok"))   # the command with the address says the same
        (self.app / ".nyx/app.toml").write_text(APP + f"[secrets]\n{key}\n{tables}"); self.commit("figures"); row = next(row for row in connect.connections(self.home)["accounts"] if row["name"] == "tiktok")
        self.assertEqual(row["accounts"][0]["command"], again)
        for right in (*connect.renewal.SERVICES["tiktok"]["rights"], "video.upload"):
            for words in (said, connect.renewal.SERVICES["tiktok"]["app"]): self.assertIn(right, words)
        (self.app / ".nyx/app.toml").write_text(APP + f"[secrets]\n{key}\n{tables.partition('[outputs')[0]}"); self.commit("figures alone"); self.said.clear(); self.guided("5", "ac.me")   # who wanted the figures alone is shown the rest
        self.assertIn("[outputs.", self.shown()); self.assertNotIn("[sources.", self.shown())
    def test_signing_in_again_is_offered_only_where_it_mends_something(self):
        table = {"connector": "x", "location": "https://api.x.com/@acme"}; again = "nyx connect account example https://api.x.com/@acme"
        for ok, said, command in ((False, "its key x-key is missing", again), (False, "output x: its key was refused: it answered 401", again), (False, "it can't be used now: not connected: sign in again: nyx", again), (False, "it can't be used now: it answered 503", "nyx connect app example"), (None, "not tried yet", "nyx connect app example")):
            with self.subTest(said): self.assertEqual(connect.mends("example", table, {"ok": ok, "said": said}), command)
        self.assertEqual(connect.mends("example", {**table, "connector": "mastodon"}, {"ok": False, "said": "its key x-key is missing"}), "nyx connect app example")
    def test_a_page_that_is_read_is_shown_what_posting_needs_with_the_key_it_has(self):
        (self.app / ".nyx/app.toml").write_text(APP + '[secrets]\nfacebook-key = "a token"\n' + "".join(f'[sources.{name}]\nconnector = "facebook"\nlocation = "https://graph.facebook.com/1000{end}"\nsecret = "facebook-key"\n' for name, end in (("a", ""), ("b", "/figures")))); self.commit("a page")
        self.guided("3", "1000"); added = self.shown().split("2. Add")[1]
        self.assertIn("[outputs.", added); self.assertNotIn("[sources.", added); self.assertIn('secret = "facebook-key"', added); self.assertEqual((self.kept, self.branches(), self.asked), ({}, [], [])); self.assertIn("asks for the key", self.shown()); self.said.clear()
        self.kept[("example", "facebook-key")] = "a token that reads"; self.guided("3", "1000")   # the key that is here is not asked for again, so the way to replace it is said
        self.assertIn("nyx key set example facebook-key", self.shown()); self.assertIn("4. Then: nyx connect app example, which tries it", self.shown())
        with self.assertRaisesRegex(connect.Refused, "To post there too: nyx connect account, with no address"): self.account("https://graph.facebook.com/1000")
    def test_a_second_page_and_the_missing_half_of_a_mailbox_are_taken_through_it_too(self):
        page = '[sources.facebook-mentions]\nconnector = "facebook"\nlocation = "https://graph.facebook.com/1000"\nsecret = "facebook-key"\n'
        mail = '[outputs.mail]\nconnector = "mail"\nlocation = "smtps://smtp.example.com"\nmax_a_day = 1\nsecret = "mail-key"\n'
        (self.app / ".nyx/app.toml").write_text(APP + '[secrets]\nfacebook-key = "a token"\nmail-key = "a password"\n' + page + mail); self.commit("some")
        self.signs["facebook"] = "2000"; self.guided("3", "2000"); self.assertIn("graph.facebook.com/2000", self.shown()); self.assertNotIn("names it already", self.shown()); self.assertIn(("example", "facebook-2-key"), self.kept); self.said.clear()
        self.guided("6", "imap.example.com", "smtp.example.com", "n"); self.assertIn("smtps://smtp.example.com", self.shown().split("2. Add")[1]); self.assertIn("mail-2-key", self.shown()); self.said.clear()   # another mailbox there, with a key of its own
        self.guided("6", "imap.example.com", "smtp.example.com", "y"); self.assertIn("imaps://imap.example.com", self.shown()); self.assertNotIn("smtps://", self.shown().split("2. Add")[1]); self.assertIn('secret = "mail-key"', self.shown()); self.assertNotIn("[secrets]", self.shown())
    def test_a_key_that_is_kept_can_be_given_anew(self):
        self.kept[("example", "facebook-key")] = "old"
        text = '[secrets]\nfacebook-key = "a token"\n' + "".join(f'[sources.{name}]\nconnector = "facebook"\nlocation = "https://graph.facebook.com/1000{end}"\nsecret = "facebook-key"\n' for name, end in (("a", ""), ("b", "/figures"))) + PAGE_OUTPUT
        (self.app / ".nyx/app.toml").write_text(APP + text); self.commit("a page")
        with unittest.mock.patch.object(connectors, "check", return_value="1000 (Example)"): self.guided("3", "1000")
        self.assertIn("nyx key set example facebook-key", self.shown())
    def test_under_a_stop_nothing_is_asked_of_a_network(self):
        self.home.stop_file.parent.mkdir(parents=True, exist_ok=True); self.home.stop_file.write_text("a test")
        with unittest.mock.patch.object(run, "main_ref", side_effect=lambda path, fetch=False, kept=run.main_ref: self.assertFalse(fetch) or kept(path, fetch)), self.assertRaisesRegex(connect.Refused, "stopped"): self.guided("7")
        with unittest.mock.patch.object(connectors, "check", side_effect=AssertionError("asked")), self.assertRaisesRegex(connect.Refused, "stopped"): connect.application(self.home, "example", lambda line: None)
    def test_the_application_is_said_and_one_left_out_too(self):
        broken = self.root / "broken"; (broken / ".nyx").mkdir(parents=True); apps = self.home.config / "apps"; apps.write_text(apps.read_text() + f"{broken}\n")
        self.guided("7"); self.assertIn("It is connected to example.", self.shown()); self.assertIn("is left out", self.shown())
    def test_two_spellings_of_one_place_are_one(self):
        for one, other in (("https://graph.facebook.com/1000/", "https://Graph.facebook.com:443/1000"), ("imaps://imap.example.com", "imaps://imap.example.com/INBOX")): self.assertEqual(connect.place(one), connect.place(other))
        self.assertNotEqual(connect.place("https://graph.facebook.com/1000"), connect.place("https://graph.facebook.com/1000/figures"))
    def test_one_place_by_hand_is_not_another(self):
        (self.app / ".nyx/app.toml").write_text(APP + '[outputs.rednote]\nconnector = "by-hand"\nlocation = "https://creator.xiaohongshu.com/publish/publish"\nmax_a_day = 1\n'); self.commit("by hand")
        self.guided("9"); self.assertIn("[outputs.reddit]", self.shown()); self.said.clear(); self.guided("7"); self.assertIn("names it already", self.shown())
    def test_an_answer_that_does_not_fit_is_refused(self):
        for answers in (("3", "my page"), ("4", "no server")):
            with self.subTest(answers), self.assertRaisesRegex(connect.Refused, "is not what was asked for"): self.guided(*answers)
    def test_a_choice_that_is_not_in_the_list_is_refused(self):
        for choice in ("0", "10", "x", ""):
            with self.subTest(choice), self.assertRaisesRegex(connect.Refused, "no number of the list"): self.guided(choice)
        self.assertEqual(self.asked, [])
    def test_one_that_is_named_already_has_its_key_asked_for_and_tried(self):
        text = APP + '[secrets]\nfacebook-key = "a token"\n[sources.facebook-mentions]\nconnector = "facebook"\nlocation = "https://graph.facebook.com/1000"\nsecret = "facebook-key"\n[sources.facebook-figures]\nconnector = "facebook"\nlocation = "https://graph.facebook.com/1000/figures"\nsecret = "facebook-key"\n' + PAGE_OUTPUT
        (self.app / ".nyx/app.toml").write_text(text); self.commit("a page")
        with unittest.mock.patch.object(connectors, "check", return_value="1000 (Example)"): self.assertEqual(self.guided("3", "1000"), 0)
        self.assertIn("signs in as 1000 (Example)", self.shown()); self.assertEqual(self.kept, {("example", "facebook-key"): "the-key"}); self.assertNotIn("the-key", self.shown())
    def test_without_an_application_the_way_to_add_one_is_named(self):
        (self.home.config / "apps").write_text("")
        with self.assertRaisesRegex(connect.Refused, "nyx add"): self.guided()
    def test_without_a_terminal_the_command_for_a_script_is_named(self):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), unittest.mock.patch.object(sys, "stdin", io.StringIO("")): self.assertEqual(nyx.operate(self.home, "connect", ["account"]), 4)
        self.assertIn("it asks in a terminal", said.getvalue())


if __name__ == "__main__":
    unittest.main()
