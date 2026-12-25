# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx's record of how each sign-in ended and of when each source was last read: in Nyx's own words, and on this computer alone."""
import contextlib, io, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, connectors, keys, nyx, run, state
import test_path
from test_path import APP

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
ACCOUNT = "https://social.example/@me"
SETTINGS = APP + f'''[secrets]
post_key = "the token of the account that posts"
[sources.mentions]
connector = "mastodon"
location = "{ACCOUNT}"
secret = "post_key"
[sources.figures]
connector = "mastodon"
location = "{ACCOUNT}/figures"
secret = "post_key"
[sources.inbox]
connector = "folder"
location = "inbox"
[outputs.social]
connector = "mastodon"
location = "{ACCOUNT}"
max_a_day = 1
secret = "post_key"
[jobs.sort]
enabled = true
purpose = "sort"
reads = ["inbox"]
makes = ["item"]
mode = "draft"
schedule = "on_new"
'''
TABLE = {"connector": "mastodon", "location": ACCOUNT, "secret": "post_key"}
FIGURES = {**TABLE, "location": f"{ACCOUNT}/figures"}


class Signed(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.kept = {}   # in the place of this computer's own keeping of keys
        for name, stand_in in (("put", lambda home, app, name, value: self.kept.__setitem__((app, name), value)), ("get", lambda home, app, name, renewed=False: self.kept.get((app, name))),
                               ("held", lambda home, app: sorted(name for owner, name in self.kept if owner == app)), ("drop", lambda home, app, name: self.kept.pop((app, name), None) is not None)):
            self.stand_in(keys, name, stand_in)
        (self.app / ".nyx/jobs/sort.md").write_text("x"); (self.app / ".nyx/cases/sort.toml").write_text("")
        (self.app / ".nyx/app.toml").write_text(SETTINGS); self.commit("settings")
    def stand_in(self, where, name, value):
        patch = unittest.mock.patch.object(where, name, value); patch.start(); self.addCleanup(patch.stop)
    def reached(self, call):
        """A trial reaches the connector, and `call` answers in the network's place."""
        self.kept[("example", "post_key")] = "the-key"
        self.stand_in(connectors, "not_ready", lambda where, table: ""); self.stand_in(connectors, "call", call)
    def connect(self): return connect.application(self.home, "example", lambda line: None)
    def record(self, method, *args):
        st = self.home.state()
        try: return getattr(st, method)("example", *args)
        finally: st.db.close()

    def test_as_whom_a_key_signed_in_is_kept_once_for_an_account_and_its_figures(self):
        self.reached(lambda where, table, request: {"as": "me"})
        self.assertEqual(self.connect(), 0)
        for table in (TABLE, FIGURES): self.assertEqual(self.record("sign_in", table)[:2], ("me", ""))
    def test_a_refused_key_is_kept_in_nyxs_own_words(self):
        def refuses(where, table, request): raise connectors.Ended("urllib.error.HTTPError: HTTP Error 401: secret words")
        self.reached(refuses)
        self.assertEqual(self.connect(), 3)
        row = self.record("sign_in", TABLE)
        self.assertEqual(row[:2], ("", "it answered 401")); self.assertTrue(connectors.key_refused(row[1]))
        self.assertNotIn("secret words", repr(row) + (self.home.ledger.read_text() if self.home.ledger.exists() else ""))
    def test_a_source_that_is_read_again_has_no_refused_sign_in(self):
        def refuses(where, table): raise connectors.NotReady("no") from connectors.Ended("urllib.error.HTTPError: HTTP Error 401: x")
        self.reached(None); self.stand_in(connectors, "check", refuses); self.connect()
        self.assertEqual(self.record("sign_in", TABLE)[1], "it answered 401")
        self.stand_in(connectors, "check", lambda where, table: None); self.stand_in(connectors, "read", lambda where, source: []); self.connect()
        self.assertIsNone(self.record("sign_in", TABLE))
    def test_another_key_has_not_signed_in_yet(self):
        self.reached(lambda where, table, request: {"as": "me"})
        for change in (["key", "drop", "example", "post_key"], ["key", "set", "example", "post_key"]):
            self.connect(); self.assertEqual(self.record("sign_in", TABLE)[0], "me")
            with unittest.mock.patch.object(nyx.sys, "stdin", io.StringIO("another\n")), contextlib.redirect_stdout(io.StringIO()), unittest.mock.patch.object(run.Home, "default", lambda *_: self.home): self.assertEqual(nyx.main(change), 0)
            self.assertIsNone(self.record("sign_in", TABLE)); self.kept[("example", "post_key")] = "the-key"
    def test_a_source_without_a_key_signs_in_nowhere(self):
        def refuses(where, source): raise connectors.Ended("urllib.error.HTTPError: HTTP Error 401: x")
        self.stand_in(connectors, "read", refuses); self.connect()
        self.assertIsNone(self.record("sign_in", {"connector": "folder", "location": "inbox"}))
    def test_a_page_s_own_words_are_not_kept_with_its_name(self):
        self.reached(lambda where, table, request: {"as": "1000", "note": "A name; its token runs out"}); self.stand_in(connectors, "CHECKS", ("mastodon",)); self.connect()
        self.assertEqual(self.record("sign_in", TABLE)[0], "1000")
    def test_an_output_without_a_key_that_can_no_longer_be_asked_is_not_known_as_the_one_that_could(self):
        table = {"connector": "mcp", "location": "https://tickets.example/mcp", "tool": "open"}
        (self.app / ".nyx/app.toml").write_text(SETTINGS + '[outputs.tickets]\nconnector = "mcp"\nlocation = "https://tickets.example/mcp"\ntool = "open"\nmax_a_day = 1\n'); self.commit("a server")
        self.reached(lambda where, one, request: {"as": "me", "there": True}); self.connect()
        self.assertEqual(self.record("sign_in", table, "tickets")[:2], ("its account", "")); self.assertIsNone(self.record("sign_in", table))
        for gone, why in (({"there": False}, "tool"), ({}, "")):
            self.stand_in(connectors, "call", lambda where, one, request: gone); self.assertGreater(self.connect(), 0)
            self.assertEqual(self.record("sign_in", table, "tickets")[0], ""); self.assertIn(why, self.record("sign_in", table, "tickets")[1])
    def test_a_missing_key_is_not_a_refused_one(self):
        self.assertEqual(self.connect(), 3)
        self.assertIsNone(self.record("sign_in", TABLE))
    def test_when_a_source_was_last_read_is_kept_with_where_it_was(self):
        folder = self.home.files("example") / "inbox"; folder.mkdir(parents=True); (folder / "a.txt").write_text("a report")
        self.assertIsNone(self.record("last_read", "inbox", "inbox"))
        before = time.time(); run.cycle(self.home, {"plain": lambda app, job, brief, inputs: []}, only=("example", "sort"))
        self.assertGreaterEqual(self.record("last_read", "inbox", "inbox"), before)
        self.assertIsNone(self.record("last_read", "inbox", "elsewhere"))   # its location was changed: never read there
    def test_a_source_read_by_a_trial_was_read(self):
        self.stand_in(connectors, "check", lambda where, table: None); self.stand_in(connectors, "read", lambda where, source: [])
        self.assertEqual(self.connect(), 0)
        self.assertIsNotNone(self.record("last_read", "mentions", ACCOUNT)); self.assertIsNone(self.record("sign_in", TABLE))   # read, and as whom is not known
    def test_what_a_page_says_of_its_token_is_a_refused_sign_in(self):
        for line in ("Refusal: the network answered 400, number 190: x", "Refusal: the token lacks pages_read_engagement"):
            said = connectors.why({}, connectors.Ended(line))
            self.assertEqual(said, "it refused the sign-in"); self.assertTrue(connectors.key_refused(said))
        for other in ("it answered 503", "it answered 403"): self.assertFalse(connectors.key_refused(other))   # a 403 is said for too many requests too
        self.assertTrue(connectors.key_refused(connectors.why({}, connectors.Ended("smtplib.SMTPAuthenticationError: (535, b'not accepted')"))))
    def test_a_record_in_use_stops_no_trial(self):
        self.reached(lambda where, table, request: {"as": "me"})
        with unittest.mock.patch.object(state, "lock", side_effect=state.Busy("in use")): self.assertEqual(self.connect(), 0)
        self.assertIsNone(self.record("sign_in", TABLE))


if __name__ == "__main__":
    unittest.main()
