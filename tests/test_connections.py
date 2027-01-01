# SPDX-License-Identifier: AGPL-3.0-only
"""What can be connected and how each stands, told from Nyx's record alone: in every test here a network that is asked, or a key that is read, fails it."""
import os, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, connect, connectors, engines, keys, run, ui
import test_connect
from test_path import APP, HOST

Fixture = type("Fixture", (test_connect.Fixture,), {name: value for name, value in vars(test_connect.Connect).items() if not name.startswith("test_")})   # its set-up, without its tests

SOCIAL = {"connector": "mastodon", "location": "https://social.example/@me", "secret": "social_key"}
SETTINGS = APP + '''[secrets]
social_key = "the token of the account"
[sources.mentions]
connector = "mastodon"
location = "https://social.example/@me"
secret = "social_key"
[sources.numbers]
connector = "mastodon"
location = "https://social.example/@me/figures"
secret = "social_key"
[sources.pages]
connector = "web"
location = "https://pages.example/news?token=hidden-word"
[outputs.social]
connector = "mastodon"
location = "https://social.example/@me"
max_a_day = 1
secret = "social_key"
'''
BY_HAND = '''[outputs.{name}]
connector = "by-hand"
location = "{location}"
max_a_day = 1
'''


class Connections(Fixture):
    def setUp(self):
        Fixture.setUp(self); self.asked = []
        def never(name):
            def asked(*given, **named): self.asked.append(name); raise AssertionError(f"{name} was called")
            return asked
        for where, name in ((connectors, "call"), (connectors, "check"), (connectors, "read"), (codehost, "ask"), (engines.DIRECT, "open"), (keys, "get")):
            patch = unittest.mock.patch.object(where, name, never(name)); patch.start(); self.addCleanup(patch.stop)
        self.settings(SETTINGS)
    def tearDown(self):
        asked = self.asked; Fixture.tearDown(self); self.assertEqual(asked, [])   # also where what it raised was caught on the way
    def settings(self, text): (self.app / ".nyx/app.toml").write_text(text); self.commit("settings")
    def note(self, method, *given):
        st = self.home.state()
        try: return getattr(st, method)(*given)
        finally: st.db.close()
    def failed(self, why): self.note("source_failed", "example", "mentions", why, time.time(), run.LATER); self.note("not_read", "example", "mentions", SOCIAL["location"], why)   # as run.source_read does
    def read(self): self.note("source_read", "example", "mentions"); self.note("was_read", "example", "mentions", SOCIAL["location"])
    def row(self, name): return next(one for one in connect.connections(self.home)["accounts"] if one["name"] == name)
    def account(self): (one,) = self.row("mastodon")["accounts"]; return one
    def engine(self, name): return next(one for one in connect.connections(self.home)["engines"] if one["name"] == name)
    def source(self, name): return next(one for one in connect.connections(self.home)["reads"] if one["name"] == name)
    def page(self): return ui.page(self.home, "token", view="connections").split("</header>")[1]

    def test_a_missing_key_is_named_and_one_that_was_not_tried_is_not_known_to_be_connected(self):
        one = self.account()
        self.assertEqual((one["ok"], one["said"], one["command"]), (False, "its key social_key is missing", "nyx connect app example"))
        self.kept[("example", "social_key")] = "the-value"; one = self.account()
        self.assertEqual((one["ok"], one["said"], one["read"], one["command"]), (None, "not tried yet", None, "nyx connect app example"))
        self.assertEqual((self.source("pages")["ok"], self.source("pages")["said"], self.source("pages")["needs"]), (None, "not tried yet", "no key"))
        self.assertEqual(self.row("bluesky")["accounts"], [])
    def test_an_account_is_one_entry_and_stands_as_what_was_last_found_of_it(self):
        self.kept[("example", "social_key")] = "the-value"
        self.note("signed_in", "example", SOCIAL, "me"); one = self.account()
        self.assertEqual((one["app"], one["place"], one["names"]), ("example", "social.example/@me", ["mentions", "numbers", "social"]))   # two sources and an output of one account
        self.assertEqual((one["ok"], one["said"], one["command"]), (True, "connected as me", ""))
        self.failed("it answered 401"); one = self.account()
        self.assertEqual((one["ok"], one["said"], one["command"]), (False, "source mentions: its key was refused: it answered 401", "nyx connect app example"))
        self.failed("it answered 503"); one = self.account()
        self.assertEqual((one["ok"], one["said"]), (False, "source mentions: it can't be used now: it answered 503"))
        self.assertEqual((self.source("mentions")["ok"], self.source("numbers")["said"]), (False, "connected as me"))   # each source by itself
        self.read(); one = self.account()
        self.assertEqual((one["ok"], one["said"]), (True, "connected as me")); self.assertAlmostEqual(one["read"], time.time(), delta=60)
        self.note("signed_in", "example", SOCIAL, "", "it refused the sign-in"); self.assertEqual(self.account()["said"], "source mentions: its key was refused: it refused the sign-in")
        self.read(); self.assertEqual((self.source("mentions")["ok"], self.source("mentions")["said"]), (True, "connected"))   # read since, though not known as whom
    def test_reading_says_nothing_of_the_right_to_post_nor_an_output_of_reading(self):
        self.kept[("example", "social_key")] = "the-value"
        self.note("signed_in", "example", SOCIAL, "me"); self.note("signed_in", "example", SOCIAL, "", "it refused the sign-in", "social"); self.read()
        self.assertEqual((self.account()["ok"], self.account()["said"]), (False, "output social: its key was refused: it refused the sign-in"))
        for name in ("mentions", "numbers"): self.assertEqual(self.source(name)["said"], "connected as me")
        self.note("signed_in", "example", SOCIAL, "me", "", "social"); self.assertEqual((self.account()["ok"], self.account()["said"]), (True, "connected as me"))
    def test_a_failure_so_soon_after_another_is_the_last_one_and_one_at_an_earlier_address_is_none(self):
        self.kept[("example", "social_key")] = "the-value"
        self.failed("it answered 503"); self.note("signed_in", "example", SOCIAL, "me"); self.failed("it answered 401")   # it counts as the one before
        self.assertEqual(self.source("mentions")["said"], "its key was refused: it answered 401")
        self.settings(SETTINGS.replace("social.example/@me", "social.example/@other")); self.assertEqual(self.source("mentions")["said"], "not tried yet")
    def test_an_output_through_another_connector_is_shown_and_one_on_this_computer_is_not(self):
        self.settings(SETTINGS + '[outputs.tickets]\nconnector = "mcp"\nlocation = "https://tickets.example/mcp"\ntool = "open"\nmax_a_day = 1\nsecret = "social_key"\n')
        (one,) = self.row("elsewhere")["accounts"]; self.assertEqual((one["names"], one["said"]), (["tickets"], "its key social_key is missing"))
    def test_an_engine_the_guard_would_refuse_is_not_said_to_be_ready(self):
        self.kept[("engines", "grok")] = "the-value"; far = {**connect.KNOWN["grok"], "model": "m", "monthly_cap": 1}
        self.host.write_text(self.first + connect.table("far", far)); self.assertEqual(self.engine("far")["said"], "ready")
        self.note("start", "example", "asked far"); self.assertFalse(self.engine("far")["ok"]); self.assertRegex(self.engine("far")["said"], r"^it has used its 1 run for this month\. It starts again on [A-Z][a-z]+ 1$"); self.assertTrue(self.engine("far")["rests"]); self.assertNotIn("nyx connect engine far", ui.page(self.home, "token", view="connections"))
        del far["monthly_cap"]; self.host.write_text(self.first + connect.table("far", far)); self.assertIn("no monthly_cap", self.engine("far")["said"])
    def test_what_was_found_with_an_earlier_key_says_nothing_of_a_newer_one(self):
        self.assertEqual((keys.kept_at(self.home, "example", "social_key"), keys.kept_at(self.home, "no plain word", "x")), (0, 0))
        self.kept[("example", "social_key")] = "the-value"
        self.read(); self.note("signed_in", "example", SOCIAL, "me"); self.failed("it answered 401"); self.assertFalse(self.account()["ok"])
        path, later = keys.place(self.home, "example", "social_key"), int(time.time()) + 60
        path.parent.mkdir(parents=True); path.write_text("not read"); os.utime(path, (later, later))
        self.assertEqual(keys.kept_at(self.home, "example", "social_key"), later)
        self.assertEqual((self.account()["ok"], self.account()["said"]), (None, "not tried yet"))
    def test_what_is_posted_by_hand_needs_no_key_and_has_no_standing(self):
        self.settings(SETTINGS + BY_HAND.format(name="notes_there", location="https://creator.xiaohongshu.com/publish/publish") + BY_HAND.format(name="forum", location="https://forum.example/new"))
        (one,) = self.row("rednote")["accounts"]
        self.assertEqual((one["ok"], one["said"], one["command"], one["place"]), (None, "you post it yourself, and it needs no key", "", "creator.xiaohongshu.com/publish/publish"))
        self.assertEqual(self.row("reddit")["accounts"], []); self.assertEqual(self.row("by-hand")["accounts"][0]["names"], ["forum"])   # a place with no row of its own is not lost
    def test_engines_that_are_listed_and_those_that_could_be(self):
        self.host.write_text(self.first + connect.table("far", {**connect.KNOWN["grok"], "model": "m"}))
        self.assertEqual([one["name"] for one in connect.connections(self.home)["engines"]], ["plain", "far", *connect.KNOWN])
        far, grok, plain = self.engine("far"), self.engine("grok"), self.engine("plain")
        self.assertEqual((far["ok"], far["said"], far["asked"], far["command"]), (False, "not connected: its key is not kept", None, "nyx connect engine far")); self.assertIn("charges", far["terms"])
        self.assertIn("NOT CONNECTED: its key is not kept. nyx connect engine far", "\n".join(connect.state_of(self.home)))   # the same words in the terminal
        self.assertEqual((grok["ok"], grok["said"], grok["needs"], grok["command"]), (None, "not listed", connect.HOW["grok"], "nyx connect engine grok"))
        self.assertEqual((plain["ok"], plain["terms"], plain["counted"]), (True, "", False))
        self.kept[("engines", "grok")] = "the-value"; self.note("start", "example", "asked far"); far = self.engine("far")
        self.assertEqual((far["ok"], far["said"]), (True, "ready")); self.assertAlmostEqual(far["asked"], time.time(), delta=60)
        with unittest.mock.patch.object(connect.shutil, "which", lambda name: "/usr/bin/" + name):
            self.assertEqual((self.engine("claude-code")["said"], self.engine("claude-code")["terms"]), ("not listed; its program is installed", ""))
    def test_one_application_and_one_that_cant_be_used(self):
        self.assertEqual(connect.connections(self.home, "another")["reads"], []); self.assertEqual(len(connect.connections(self.home, "example")["reads"]), 3)
        self.settings(APP); (one,) = connect.connections(self.home)["reads"]; self.assertEqual((one["name"], one["said"]), (None, "it names no source"))
        self.settings(SETTINGS + "odd = 1\n"); (one,) = connect.connections(self.home)["reads"]
        self.assertEqual((one["app"], one["ok"], one["command"]), ("example", False, f"nyx check {self.app}")); self.assertIn("unknown setting", one["said"]); self.assertEqual(self.row("mastodon")["accounts"], [])

    def test_the_page_shows_them_and_takes_nothing(self):
        self.kept[("example", "social_key")] = "the-value"
        self.settings(SETTINGS + '[sources."<b>x</b>"]\nconnector = "feed"\nlocation = "https://feeds.example/all"\n')
        body = self.page()
        for text in ("<h3>Engines</h3>", "<h3>Accounts</h3>", "<h3>What each application reads</h3>", "pages.example", "social.example/@me", "as Nyx last recorded it", "&lt;b&gt;x&lt;/b&gt;",
                     "<code>nyx connect app example</code>", "<code>nyx connect engine grok</code>", "<code>nyx connect account</code>", "https://&lt;server&gt;/settings/applications"): self.assertIn(text, body)
        for text in ("hidden-word", "pages.example/", "feeds.example/", "the-value", "<b>x</b>", "<script"): self.assertNotIn(text, body)
        for text in ("<form", "<button", "<input"): self.assertNotIn(text, ui.connections(connect.connections(self.home)))   # the voice's switch stands above them, and no connection is made here
        self.assertIn('<a class="tab on" href="/?view=connections">Setup</a>', ui.page(self.home, "token", view="connections")); self.assertIn("code { user-select: all; }", ui.STYLE)
    def test_what_is_there_comes_first_and_what_else_could_be_is_folded(self):
        body = self.page(); engines_, accounts = body.split("<h3>Accounts</h3>")[0], body.split("<h3>Accounts</h3>")[1].split("<h3>")[0]
        for part, there, other in ((engines_, "<b>plain</b>", "<b>grok</b>"), (accounts, "<b>Mastodon</b>", "<b>Bluesky</b>")):
            first, folded = part.split("<details>"); self.assertIn(there, first); self.assertNotIn(other, first); self.assertIn(other, folded); self.assertNotIn(there, folded); self.assertIn("<th>What it needs</th>", first)
        self.settings(APP); self.assertIn("No application names an account yet.", self.page())
    def test_with_settings_that_cant_be_used_the_page_says_so_and_holds_no_table(self):
        self.host.write_text(HOST + "odd = 1\n")
        found = connect.connections(self.home); self.assertIn("is not usable", found["problem"]); self.assertEqual((found["engines"], found["accounts"], found["reads"]), ([], [], []))
        body = self.page(); self.assertIn("is not usable", body); self.assertNotIn("<table", body)


if __name__ == "__main__":
    unittest.main()
