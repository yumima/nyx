# SPDX-License-Identifier: AGPL-3.0-only
"""An account, a mailbox or a server is known however its address is written, and nothing else is taken for one."""
import contextlib, http.client, io, json, os, pathlib, re, sys, tempfile, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, connectors, keys, nyx, renewal, seal, service, state
import test_connect, test_renewal, test_signin
from test_path import APP

TOOT = "https://social.example.com/@name"
WITH_PORT = "https://social.example.com:443/@name"   # the same place: 443 is where https goes when no port is named


class AccountAddedTwiceWithItsPort(unittest.TestCase):
    def test_an_account_that_is_there_with_its_port_is_not_added_again(self):
        files = {"app.toml": APP.encode(), "jobs/notes.md": b"what to do\n", "jobs/post.md": b"what to do\n", "cases/notes.toml": b"", "cases/post.toml": b""}
        name, made, why = service.account_files(files, "mastodon", TOOT)
        self.assertEqual((name, why), ("mastodon", ""))
        files |= made
        self.assertIn("is there already", service.account_files(files, "mastodon", TOOT)[2])   # written the same way, it is found
        files["app.toml"] = files["app.toml"].replace(TOOT.encode(), WITH_PORT.encode())
        config, wrong = nyx.load(files)
        self.assertEqual(wrong, [])   # settings Nyx takes as they are
        self.assertEqual(config["sources"]["mastodon-mentions"]["location"], WITH_PORT)
        name, made, why = service.account_files(files, "mastodon", TOOT)
        self.assertIsNone(made, f"one account stands in the settings twice, the second time as {name}")
        self.assertIn("is there already", why)


def answering(found):
    """In the place of the network: every path is answered with 200 and this."""
    return lambda request, timeout: io.BytesIO(json.dumps(found).encode())


class AnyJsonTakenAsBluesky(unittest.TestCase):
    def test_a_server_that_only_says_not_found_in_json_is_of_neither_network(self):
        real = {"did": "did:web:pds.example.com", "availableUserDomains": [".pds.example.com"]}   # what describeServer answers
        self.assertEqual(connect.network_of("pds.example.com", answering(real)), "bluesky")
        for found in ({"error": "not found"}, {}):
            with self.subTest(found), self.assertRaises(connect.Refused):
                connect.network_of("shop.example.com", answering(found))


class CapitalsInAServerName(unittest.TestCase):
    def at(self, address):
        try: return connect.account_at(address)
        except connect.Refused as error: return f"refused: {error}"

    def test_a_server_is_the_same_whatever_the_case_of_its_name(self):
        self.assertEqual(self.at("https://Social.Example/@acme"), (None, "social.example", "acme"))   # any other server's name is read so
        x, tiktok = ("x", "api.x.com", "acme"), ("tiktok", "open.tiktokapis.com", "acme")
        for small, typed, account in (("https://x.com/acme", "https://X.com/acme", x), ("https://x.com/@acme", "https://X.com/@acme", x),
                                      ("https://www.tiktok.com/@acme", "https://www.TikTok.com/@acme", tiktok), ("https://x.com/acme", "Https://x.com/acme", x),
                                      ("https://graph.facebook.com/1000", "Https://Graph.Facebook.com/1000", ("facebook", "graph.facebook.com", "1000"))):
            with self.subTest(typed):
                self.assertEqual(self.at(small), account)
                self.assertEqual(self.at(typed), account, "a capital in the server's name makes it another account, or none")


class InboxInSmallLetters(unittest.TestCase):
    def test_inbox_is_one_place_however_its_letters_are_written(self):
        inbox = connect.place("imaps://imap.example.com/INBOX")
        self.assertNotEqual(connect.place("imaps://imap.example.com/Archive"), inbox)   # another mailbox stays another place
        for location in ("imaps://imap.example.com/inbox", "imaps://imap.example.com/Inbox/"):
            with self.subTest(location):
                self.assertEqual(connect.place(location), inbox, "the same mailbox is found to be two places")


Fixture = type("Fixture", test_signin.Account.__bases__, {name: value for name, value in vars(test_signin.Account).items() if not name.startswith("test_")})   # its set-up, without its tests
PLACE = test_signin.TOOT + "/tagged/news"


class PlaceBelowAnAccount(Fixture):
    def test_the_right_account_signs_in_again_for_a_place_below_its_page(self):
        with self.assertRaises(connect.Refused): connect.account_at(PLACE)   # it names no account, as a search does
        self.merged("[sources.social]\n", PLACE)
        try:
            self.account(PLACE, ask=lambda question: "y" if "signs in as name" in question else "n")   # the owner says it is the right one
        except connect.Refused as error:
            self.fail(f"the right account was refused: {error}")
        self.assertEqual((self.now()["refresh"], self.now()["why"]), ("refresh-new", ""))


ROW = connect.NETWORKS["tiktok"]


class LeadingDot(unittest.TestCase):
    def at(self, address):
        try: return connect.account_at(address)
        except connect.Refused as error: return f"refused: {error}"

    def test_the_address_nyx_writes_names_the_account_that_was_typed(self):
        ((_, _, allowed),) = ROW["asks"]
        for name in ("acme", "ac.me", ".acme"):
            with self.subTest(name):
                self.assertTrue(re.fullmatch(allowed, name))   # the list of accounts takes this name
                account = ("tiktok", "open.tiktokapis.com", name)
                self.assertEqual(self.at(f"https://www.tiktok.com/@{name}"), account)
                self.assertEqual(self.at(ROW["address"].format(handle=name)), account)   # as `sign in again` and the list's last step name it


SOCIAL = {"connector": "mastodon", "location": "https://social.example/@me", "secret": "social_key"}
REFUSED, KEPT, SIGNED_IN = 100.0, 200.0, 300.0   # the output's trial with the earlier key, the new key kept, the account's sign-in with it


class OldKeyHidesSignIn(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.st = state.State(pathlib.Path(folder.name) / "state.db"); self.addCleanup(self.st.db.close)
    def signed_in(self, at, *given):
        with unittest.mock.patch.object(state.time, "time", return_value=at):
            self.st.signed_in("example", SOCIAL, *given)
    def output(self):
        with unittest.mock.patch.object(keys, "kept_at", return_value=KEPT):
            stands = connect.standing(None, self.st, "example", [("outputs", "social", SOCIAL)], {"social_key"})
        return stands["ok"], stands["said"]

    def test_a_trial_with_the_earlier_key_does_not_hide_a_sign_in_with_the_new_one(self):
        self.signed_in(SIGNED_IN, "me")
        self.assertEqual(self.output(), (True, "connected as me"))   # the account's sign-in tells of an output that was not tried itself
        self.signed_in(REFUSED, "", "it answered 401", "social")   # the output's own trial, from before the key was kept
        self.assertEqual(self.output(), (True, "connected as me"), "a trial with the earlier key hides the sign-in with the new one")


TWO_KEYS = '''[secrets]
first_key = "the token of the first account"
second_key = "the token of the second account"
[outputs.first]
connector = "mastodon"
location = "https://social.example/@me"
max_a_day = 1
secret = "first_key"
[outputs.second]
connector = "mastodon"
location = "https://other.example/@me"
max_a_day = 1
secret = "second_key"
'''


class LeftAfterAKeyWasKept(test_connect.Fixture):
    setUp = test_connect.Connect.setUp   # keys are kept in self.kept, not on this computer

    def test_a_key_that_was_kept_is_not_said_to_be_no_change(self):
        (self.app / ".nyx/app.toml").write_text(APP + TWO_KEYS); self.commit("two accounts")
        for left in (EOFError, KeyboardInterrupt):
            self.kept.clear(); out = io.StringIO()
            with contextlib.redirect_stdout(out), unittest.mock.patch.object(sys, "stdin", unittest.mock.Mock(isatty=lambda: True)), \
                    unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), \
                    unittest.mock.patch("getpass.getpass", side_effect=["a value", left]):   # the first key is typed, the second question is left
                nyx.main(["connect", "app", "example"])
            self.assertEqual(self.kept, {("example", "first_key"): "a value"})   # the first key was kept, and stays so
            self.assertIn("key first_key: kept", out.getvalue())
            self.assertNotIn("nothing was changed", out.getvalue())
            self.assertIn("what was typed stays kept (first_key): nyx connect app example goes on", out.getvalue())
    @unittest.skipUnless(seal.available(), "a sign-in is tried by a sealed program, and this computer can't seal")
    def test_what_was_tried_is_noted_once_also_when_it_is_left_at_the_end(self):
        (self.app / ".nyx/app.toml").write_text(APP + TWO_KEYS); self.commit("two accounts")
        with unittest.mock.patch.object(connect, "given", side_effect=KeyboardInterrupt), unittest.mock.patch.object(connect, "noted") as noted, self.assertRaises(connect.Left):
            connect.application(self.home, "example", say=lambda line: None, secret=lambda prompt: "a value")
        (call,) = noted.call_args_list; self.assertEqual([one[0] for one in call.args[2]].count("key_changed"), 2); self.assertEqual([one[0] for one in call.args[2]].count("signed_in"), 2)
    def test_leaving_at_the_first_question_changes_nothing(self):
        (self.app / ".nyx/app.toml").write_text(APP + TWO_KEYS); self.commit("two accounts"); out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.object(sys, "stdin", unittest.mock.Mock(isatty=lambda: True)), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), \
                unittest.mock.patch("getpass.getpass", side_effect=EOFError): self.assertEqual(nyx.main(["connect", "app", "example"]), 4)
        self.assertEqual(self.kept, {}); self.assertIn("left as it was; nothing was changed", out.getvalue())


class LeftAfterATrialWasNoted(test_connect.Fixture):
    setUp = test_connect.Connect.setUp   # keys are kept in self.kept, not on this computer

    def signed(self):
        st = self.home.state()
        try:
            return st.db.execute("select connector, location, who, why from signed order by connector, location").fetchall()
        finally:
            st.db.close()

    def test_a_record_that_changed_is_not_said_to_be_no_change(self):
        (self.app / ".nyx/app.toml").write_text(APP + TWO_KEYS); self.commit("two accounts")
        self.kept.update({("example", "first_key"): "a value", ("example", "second_key"): "a value"})   # both are held already, so nothing is asked for
        before, out = self.signed(), io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.object(sys, "stdin", unittest.mock.Mock(isatty=lambda: True)), \
                unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), \
                unittest.mock.patch.object(connectors, "check", side_effect=["@me", KeyboardInterrupt]):   # the first account answers, the second trial is left
            self.assertEqual(nyx.main(["connect", "app", "example"]), 4)
        self.assertIn("output first: signs in as @me", out.getvalue())   # the first trial was done
        changed = self.signed() != before
        self.assertFalse(changed and "nothing was changed" in out.getvalue(), "the record of the sign-ins changed, and the owner was told that nothing was changed")


Renewing = type("Renewing", (test_renewal.Fixture,), {name: value for name, value in vars(test_renewal.Renewal).items() if not name.startswith("test_")})   # its set-up, without its tests
BROKEN = b'HTTP/1.1 429 Too Many Requests\r\nTransfer-Encoding: chunked\r\n\r\n20\r\n{"error'   # a part of 32 bytes is named, and 7 come


def answered():
    """The answer as http.client reads it: its status is whole, its body is not."""
    answer = http.client.HTTPResponse(types.SimpleNamespace(makefile=lambda mode: io.BytesIO(BROKEN)), method="POST")
    answer.begin()
    return answer


class BrokenBody(Renewing):
    def test_a_429_whose_body_breaks_off_leaves_the_sign_in_as_it_was(self):
        before = self.kept()
        line = unittest.mock.Mock(getresponse=answered)
        with unittest.mock.patch.object(renewal, "connection", lambda host: line):
            said = self.refused()
        line.request.assert_called_once()
        self.assertEqual(self.kept(), before, "the service answered 429, so the refresh token is not spent and the sign-in stays")
        self.assertNotIn("sign in again", said)


if __name__ == "__main__":
    unittest.main()
