# SPDX-License-Identifier: AGPL-3.0-only
"""Connecting a social account: its key is kept once it signed in, its settings go on a branch, and what fails changes nothing."""
import contextlib, io, json, pathlib, subprocess, sys, unittest, unittest.mock, urllib.error
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, connectors, keys, nyx, run, service
import test_path
from test_path import APP

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})

AT = "@"   # put together below: written whole, the short form would read as an email address
SHORT = AT + "name" + AT + "social.example.com"
SKY, TOOT = "https://bsky.social/@name.example.com", "https://social.example.com/@name"
ANSWERS = {
    "https://bsky.social/xrpc/com.atproto.server.describeServer": {"did": "did:web:bsky.social"},
    "https://social.example.com/api/v2/instance": {"version": "4.3.0"},
    "https://old.example.com/api/v1/instance": {"version": "3.5.0"},
    "https://other.example.com/api/v2/instance": {"name": "no version"},
}


class Account(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.kept, self.asked, self.said = {}, [], []   # kept: in the place of this computer's own keeping of keys
        self.signs = {"bluesky": "name.example.com", "mastodon": "name"}
        self.notes = {}   # what a network's check says beside the name
        for name, stand_in in (("put", lambda home, app, name, value: self.kept.__setitem__((app, name), value)), ("get", lambda home, app, name: self.kept.get((app, name))), ("fetch", lambda home, app, name, fully=False: self.kept.get((app, name))),
                               ("held", lambda home, app: sorted(name for owner, name in self.kept if owner == app)), ("drop", lambda home, app, name: self.kept.pop((app, name), None) is not None)):
            patch = unittest.mock.patch.object(keys, name, stand_in); patch.start(); self.addCleanup(patch.stop)
        patch = unittest.mock.patch.object(connectors, "call", self.call); patch.start(); self.addCleanup(patch.stop)

    def call(self, where, table, request):
        self.asked.append((table["connector"], table["location"], request)); self.assertIn("max_a_day", table)   # tried as an output, so that the rights to post are looked at
        if keys.get(where.home, where.app, table["secret"]) != "the-key":
            raise connectors.Ended("urllib.error.HTTPError: HTTP Error 401: Unauthorized")   # as connectors.call says it of a program that ended without an answer
        return {"as": self.signs[table["connector"]], **({"note": self.notes[table["connector"]]} if table["connector"] in self.notes else {})}
    def open(self, request, timeout):
        self.asked.append(request.full_url)
        if request.full_url not in ANSWERS: raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, io.BytesIO(b""))
        return io.BytesIO(json.dumps(ANSWERS[request.full_url]).encode())
    def account(self, address, key="the-key", **more):
        return connect.account(self.home, "example", address, say=self.said.append, **{"open": self.open, "secret": lambda question: self.said.append(question) or key, **more})
    def out(self, *args): return subprocess.run(["git", "-C", str(self.app), *args], check=True, capture_output=True, text=True).stdout
    def branches(self): return self.out("branch", "--list", "nyx/*", "--format=%(refname:short)").split()
    def refused(self, *args, **more):
        before = dict(self.kept), self.branches()
        with self.assertRaises(connect.Refused) as raised: self.account(*args, **more)
        self.assertEqual((self.kept, self.branches()), before)   # nothing was changed
        return str(raised.exception)
    def settings(self, branch):
        config, wrong = nyx.load(nyx.read_main(self.app, branch)); self.assertEqual(wrong, [])
        return config

    def test_each_form_of_an_address_ends_with_a_key_and_a_branch(self):
        for address, network, location in ((SKY, "bluesky", SKY), ("@name.example.com", "bluesky", SKY), (TOOT, "mastodon", TOOT), (TOOT + "/", "mastodon", TOOT),
                                           (SHORT, "mastodon", TOOT), ("https://old.example.com/@name", "mastodon", "https://old.example.com/@name")):
            with self.subTest(address):
                self.account(address)
                self.assertEqual(self.asked[-1], (network, location, {"do": "check"}))
                self.assertEqual((self.branches(), self.kept), ([f"nyx/account-{network}"], {("example", f"{network}-key"): "the-key"}))
                self.assertEqual(self.settings(f"nyx/account-{network}")["outputs"][network]["location"], location)
                st = self.home.state(); self.addCleanup(st.db.close)
                self.assertEqual(st.sign_in("example", {"connector": network, "location": location, "secret": f"{network}-key"})[0], self.signs[network])   # and Nyx's record says as whom
            self.kept.clear(); self.asked.clear()
            for branch in self.branches(): self.git("branch", "-D", branch)
    def test_a_facebook_page_is_named_by_its_number_and_its_note_is_told(self):
        page = "https://graph.facebook.com/1000"
        self.signs["facebook"], self.notes["facebook"] = "1000", "Example Page; its token has no end date"
        for address in (page, page + "/"):
            with self.subTest(address):
                lines = self.account(address)
                self.assertEqual(self.asked, [("facebook", page, {"do": "check"})])   # no server was asked which network it is
                self.assertIn("it signs in as 1000 (Example Page; its token has no end date); its key", lines[0])
                self.assertIn("pages_manage_engagement", self.said[0])
                config = self.settings("nyx/account-facebook")
                self.assertEqual((config["outputs"]["facebook"]["location"], config["sources"]["facebook-figures"]["location"]), (page, page + "/figures"))
                self.assertEqual(self.kept, {("example", "facebook-key"): "the-key"})
            self.kept.clear(); self.asked.clear(); self.said.clear()
            for branch in self.branches(): self.git("branch", "-D", branch)
        self.signs["facebook"] = "2000"
        self.assertEqual(self.refused(page), "the key signs in as 2000, not as 1000"); self.assertEqual((self.kept, self.branches()), ({}, []))
        self.asked.clear()
        for address in ("https://graph.facebook.com/example", "https://graph.facebook.com/groups/1000", "https://www.facebook.com/1000", "http://graph.facebook.com/1000"):
            with self.subTest(address): self.assertIn("https://graph.facebook.com/<page id> for a Facebook Page", self.refused(address))
        self.assertEqual(self.asked, [])
    def test_what_is_no_address_is_refused_before_anything_is_asked(self):
        for address in ("name", "@name", "http://bsky.social/@name.example.com", "https://bsky.social/name", "https://social.example.com/@name/109", 'https://social.example.com/@a"b'):
            with self.subTest(address): self.assertIn("is no account's address: https://<server>/@<name>", self.refused(address))
        self.assertEqual(self.asked, [])
        said = self.refused("https://other.example.com/@name")   # a server of another kind
        self.assertIn("neither as Mastodon nor as Bluesky", said); self.assertIn("@<name>@<instance>", said)
        self.assertIn("give the https form", self.refused(AT + "name" + AT + "other.example.com"))   # no more than the end of its accounts' names
        def led(request, timeout): raise urllib.error.HTTPError(request.full_url, 301, "Moved", {"Location": "https://social.example.com/api/v2/instance"}, io.BytesIO(b""))   # as engines.DIRECT, which follows nothing
        self.assertIn("example.com leads on to social.example.com: if the account is there, name it as https://social.example.com/@<name>", self.refused("https://example.com/@name", open=led))
    def test_where_the_key_is_made_is_said_first_and_the_key_never(self):
        before = self.out("rev-parse", "main", "origin/main")
        lines = self.account(SKY)
        self.assertEqual(self.said[0], "an app password: https://bsky.app/settings/app-passwords, never the account's own password")
        for words in ("show nyx/account-bluesky", "run in shadow", 'mode = "approve"', "nothing was pushed"): self.assertIn(words, "\n".join(lines))
        self.git("branch", "-D", "nyx/account-bluesky"); self.kept.clear(); first = len(self.said); lines += self.account(TOOT)
        self.assertEqual(self.said[first], "https://social.example.com/settings/applications, New application, with read:accounts read:statuses read:notifications write:statuses, then Your access token")
        self.assertNotIn("the-key", "\n".join(self.said + lines))
        self.assertEqual((self.out("rev-parse", "main", "origin/main"), self.out("status", "--porcelain")), (before, ""))
    def test_a_key_that_is_not_taken_is_not_kept(self):
        self.assertEqual(self.refused(SKY, "wrong"), "the sign-in failed: HTTP Error 401: Unauthorized"); self.assertEqual(self.kept, {})
        self.kept[("example", "bluesky-key")] = "earlier"
        self.refused(SKY, "wrong"); self.assertEqual(self.kept, {("example", "bluesky-key"): "earlier"})
        self.account(SKY); self.assertEqual(self.kept, {("example", "bluesky-key"): "earlier", ("example", "bluesky-2-key"): "the-key"})   # one that was there stands as it was, also when it went well
        self.git("branch", "-D", "nyx/account-bluesky-2"); self.kept.clear()
        self.assertIn("no key was given", self.refused(SKY, "")); self.assertIn("in a terminal", self.refused(SKY, secret=None))
        self.signs["bluesky"] = "another.example.com"
        self.assertEqual(self.refused(SKY), "the key signs in as another.example.com, not as name.example.com")
        self.signs["bluesky"] = "Name.Example.com"; self.account(SKY); self.assertEqual(self.kept, {("example", "bluesky-key"): "the-key"})
    def test_without_its_branch_the_key_is_not_kept(self):
        with unittest.mock.patch.object(service, "draft_branch", return_value=(None, "nothing was committed: no")): self.assertEqual(self.refused(SKY), "nothing was committed: no")
        self.assertEqual(self.kept, {})
        with unittest.mock.patch.object(service, "draft_branch", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.account(SKY)
        self.assertEqual(self.kept, {})
        with unittest.mock.patch.object(service.ledger, "append", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.account(SKY)
        self.assertEqual((self.kept, self.branches()), ({}, []))
        real = subprocess.run
        def broken(words, *given, **named):
            if "diff" in words: raise KeyboardInterrupt
            return real(words, *given, **named)
        with unittest.mock.patch.object(service.subprocess, "run", broken), self.assertRaises(KeyboardInterrupt): self.account(SKY)
        self.assertEqual((self.kept, self.branches()), ({}, []))
        with unittest.mock.patch.object(keys, "put", side_effect=PermissionError): self.assertIn("can't be kept on this computer", self.refused(SKY))
    def test_a_key_that_could_not_be_kept_at_the_last_step_leaves_no_settings(self):
        put = keys.put
        for error, raised in ((KeyboardInterrupt, KeyboardInterrupt), (keys.Unavailable("full"), connect.Refused)):
            def last(home, app, name, value):
                if "-new-" not in name: put(home, app, name, value); raise error
                put(home, app, name, value)
            with unittest.mock.patch.object(keys, "put", last), self.assertRaises(raised): self.account(SKY)
            self.assertEqual((self.kept, self.branches()), ({}, []))
        def meanwhile(home, app, name, value): put(home, app, name, value); self.kept[("example", "bluesky-key")] = "another"
        with unittest.mock.patch.object(keys, "put", meanwhile), self.assertRaisesRegex(connect.Refused, "kept meanwhile"): self.account(SKY)
        self.assertEqual((self.kept, self.branches()), ({("example", "bluesky-key"): "another"}, []))
    def test_what_another_run_connected_meanwhile_is_left_as_it_is(self):
        def slow(question): self.account(SKY); return "another-key"
        with self.assertRaisesRegex(connect.Refused, "another run connected bluesky"): self.account(SKY, secret=slow)
        self.assertEqual((self.kept, self.branches()), ({("example", "bluesky-key"): "the-key"}, ["nyx/account-bluesky"]))
    def test_a_second_account_waits_for_the_first_ones_merge_and_has_its_own_name(self):
        self.account(SKY); self.said.clear()
        self.assertIn("the branch nyx/account-bluesky is there already", self.refused("@other.example.com")); self.assertEqual(self.said, [])   # no key was asked for
        self.assertIn("the branch nyx/account-bluesky is there already and not merged", self.refused(TOOT))   # the other network's would change the same places of app.toml
        self.git("merge", "-q", "--squash", "nyx/account-bluesky"); self.commit("merged")
        self.assertIn("the output bluesky names", self.refused("@Name.example.com"))
        self.signs["bluesky"] = "other.example.com"; self.account("@other.example.com")
        self.assertIn("nyx/account-bluesky-2", self.branches()); self.assertIn("bluesky-2", self.settings("nyx/account-bluesky-2")["outputs"])
        self.assertEqual(sorted(self.kept), [("example", "bluesky-2-key"), ("example", "bluesky-key")])
    def test_under_a_stop_nothing_is_asked(self):
        self.home.stop_file.write_text("")
        with unittest.mock.patch.object(run, "main_ref", side_effect=AssertionError("git was asked")): self.assertIn("stopped", self.refused(SKY))
        self.assertEqual(self.asked, []); self.home.stop_file.unlink()
        own = self.home.stop_of("example"); own.parent.mkdir(parents=True); own.write_text("")
        self.assertIn("stopped", self.refused(SKY)); self.assertEqual(self.asked, []); own.unlink()
        def stops(question): self.home.stop_file.write_text(""); return "the-key"   # put on while the key is typed; the short form, whose server is asked nothing before
        self.assertIn("stopped", self.refused("@name.example.com", secret=stops)); self.assertEqual(self.asked, [])
    def test_the_command_is_named_until_an_account_is_there(self):
        import ui
        line = lambda: "\n".join(connect.state_of(self.home))
        self.assertIn("nyx connect account example <address>", line())
        self.assertIn("<code>nyx connect app example</code>", ui.unmet(next(one for one in connect.state_of(self.home) if one.startswith("app "))))
        (self.app / ".nyx/app.toml").write_text(APP + f'[outputs.social]\nconnector = "mastodon"\nlocation = "{TOOT}"\nmax_a_day = 1\n'); self.commit("an account")
        self.assertNotIn("nyx connect account", line())
    def test_the_command(self):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), unittest.mock.patch.object(sys, "stdin", io.StringIO("")):
            self.assertEqual(nyx.operate(self.home, "connect", ["account", "example", "@name"]), 4); self.assertIn("Nothing was changed.", said.getvalue())
            self.assertEqual(nyx.operate(self.home, "connect", ["account", "example"]), 2)
            with unittest.mock.patch.object(connect, "account", return_value=["connected: x"]) as account:
                self.assertEqual(nyx.operate(self.home, "connect", ["account", "example", SKY]), 0)
        account.assert_called_once_with(self.home, "example", SKY, ask=None, secret=None); self.assertIn("connected: x", said.getvalue())
        self.assertIn("nyx connect account <application> <address>", nyx.__doc__)
        self.assertIn("nyx connect account", (pathlib.Path(nyx.__file__).resolve().parent / "README.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
