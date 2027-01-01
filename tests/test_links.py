# SPDX-License-Identifier: AGPL-3.0-only
"""Connecting an application's accounts on the page: by the owner alone, and what is typed is on no page and in no record."""
import json, pathlib, sys, tomllib, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, keys, links, nyx, opening, run, service, signin, ui
import test_opening

HERE = "https://social.example/@shop"


class Links(test_opening.Opening):
    def setUp(self):
        super().setUp(); self.open(); self.owner = service.owner(self.home); links.UNDER_WAY.clear(); self.kept, self.signs = {}, "@shop"
        for what, does in (("put", lambda home, app, name, value: self.kept.__setitem__(name, value)), ("drop", lambda home, app, name, sure=False: self.kept.pop(name, None)), ("held", lambda home, app: dict(self.kept)), ("fetch", lambda home, app, name, fully=False: self.kept.get(name))):
            one = unittest.mock.patch.object(keys, what, does); one.start(); self.addCleanup(one.stop)
        for one in (unittest.mock.patch.object(connect, "signed_in", lambda where, table: (self.signs, "")), unittest.mock.patch.object(connect, "network_of", lambda server, open=None: "mastodon"), self.named()): one.start(); self.addCleanup(one.stop)
    def begin(self, network="mastodon", who=None, **given): return links.begin(self.home, "shop", network, {"address": HERE, "key": "the-secret"} | given, self.owner if who is None else who, go=lambda work: work())
    def row(self, network): return next(one for one in links.rows(self.home, "shop") if one["network"] == network)
    def config(self): return run.applications(self.home)["shop"].config
    def view(self): return ui.links_view(self.home, "k", "shop")
    def test_an_account_is_connected_and_every_post_waits(self):
        self.assertEqual(self.begin()["result"], run.DONE); self.assertEqual(self.row("mastodon")["going"], {}); (one,) = self.row("mastodon")["accounts"]
        self.assertEqual((one["place"], one["ok"], self.kept), (HERE, True, {"mastodon-key": "the-secret"})); self.assertEqual((self.config()["jobs"]["marketing"]["makes"], self.config()["jobs"]["marketing"]["mode"]), (["mastodon"], "approve"))
        self.assertFalse(self.config()["outputs"]["mastodon"].get("alone")); self.assertIn("connected", self.view())
    def test_only_the_owner_connects_and_what_was_typed_is_nowhere(self):
        for who in ("", nyx.CHIEF, "sam"):
            for done in (self.begin(who=who), links.off(self.home, "shop", "mastodon", who), links.tried(self.home, "shop", "mastodon", who), links.choose(self.home, "shop", ["x"], who)): self.assertEqual(done["result"], run.REFUSED)
        self.assertEqual(self.kept, {}); self.signs = "@other"; self.begin(); self.assertEqual(self.kept, {}); self.assertIn("signs in as @other", self.view())
        self.signs = "@shop"; self.begin(); self.assertNotIn("the-secret", self.view())
        for place in (self.home.ledger, *pathlib.Path(self.home.config).rglob("*")):
            if place.is_file(): self.assertNotIn(b"the-secret", place.read_bytes(), place)
    def test_an_error_is_told_without_its_words(self):
        with unittest.mock.patch.object(connect, "account", side_effect=ValueError("the-secret")): self.begin()
        self.assertEqual(self.row("mastodon")["going"]["said"], "it ended on ValueError"); self.assertNotIn("the-secret", self.view())
    def test_what_is_missing_or_of_another_network_is_refused(self):
        for given in ({"key": ""}, {"key": "a\nb"}, {"key": "a" * 5000}, {"address": "nowhere"}): self.assertEqual(self.begin(**given)["result"], run.REFUSED, given)
        self.assertEqual(self.begin("x", address="https://graph.facebook.com/12", client="c")["result"], run.REFUSED); self.assertEqual(self.begin("mail")["result"], run.REFUSED); self.assertEqual(self.kept, {})
        service.stop(self.home, self.owner, "shop"); self.assertIn("paused", self.begin()["reason"])
    def test_disconnecting_deletes_the_key_and_ends_what_goes_out_by_itself(self):
        self.begin(); self.assertEqual(opening.by_itself(self.home, "shop", "mastodon", {}, self.owner)["result"], run.DONE)
        self.assertEqual(links.off(self.home, "shop", "mastodon", self.owner)["result"], run.DONE); self.assertEqual(self.kept, {}); self.assertEqual(self.home.host()["applications"]["shop"]["autopost"], {"mastodon": {"off": True}})
        self.assertFalse(self.row("mastodon")["accounts"][0]["ok"]); self.assertIn("Connect it again", self.view())
        self.signs = "@other"; self.begin(key="new"); self.assertEqual(self.kept, {}); self.signs = "@shop"; self.begin(key="new"); self.assertEqual(self.kept, {"mastodon-key": "new"}); self.assertTrue(self.row("mastodon")["accounts"][0]["ok"])
    def test_where_a_person_posts_needs_no_key(self):
        before = self.config()
        for network in ("reddit", "rednote", "youtube"): self.assertEqual(self.begin(network)["result"], run.DONE)
        self.assertEqual(self.config()["jobs"]["marketing"]["makes"], ["reddit", "rednote", "youtube"]); self.assertEqual(self.begin("reddit")["result"], run.REFUSED); self.begin(); self.assertIn("mastodon", self.config()["jobs"]["marketing"]["makes"])
        for network in ("reddit", "rednote", "youtube"): self.assertEqual(links.off(self.home, "shop", network, self.owner)["result"], run.DONE)
        self.assertEqual(self.config()["jobs"]["marketing"]["makes"], ["mastodon"]); self.assertEqual(self.config()["jobs"]["planner"], before["jobs"]["planner"])
    def test_a_sign_in_in_the_browser_shows_the_services_own_page_and_no_other(self):
        seen = []
        def sign_in(name, service_, client, own, ask, say, before): say("https://evil.example/"); self.assertEqual(self.row("x")["going"]["page"], ""); say(service_["authorize"] + "?a=1"); seen.append((client, own, self.row("x")["going"]["page"], self.view())); raise signin.Failed("it was not allowed")
        with unittest.mock.patch.object(signin, "sign_in", sign_in): self.begin("x", address="https://x.com/shop", client="the-client", own="the-own")
        (client, own, page, view), = seen; self.assertEqual((client, own, page), ("the-client", "the-own", "https://x.com/i/oauth2/authorize?a=1")); self.assertIn("Sign in at X", view); self.assertIn('class="dot busy"', view)
        self.assertNotIn("the-own", view); self.assertIn("it was not allowed", self.view()); self.assertEqual(self.kept, {})
    def test_the_owner_chooses_the_networks_and_an_account_stays_in_sight(self):
        self.assertEqual([one["network"] for one in links.rows(self.home, "shop")], list(nyx.NETWORKS_FIRST)); self.assertIn(f"<code>{signin.redirect()}</code>", self.view()); self.begin()
        self.assertEqual(links.choose(self.home, "shop", ["bluesky", "x", "nothing"], self.owner)["result"], run.DONE); self.assertEqual({one["network"] for one in links.rows(self.home, "shop")}, {"bluesky", "x", "mastodon"})
        self.assertEqual(nyx.host_problems(tomllib.loads(self.host.read_text())), [])
    def test_the_pages_forms_need_its_token(self):
        for path in ("/link", "/links", "/link-try", "/link-off", "/market-ask"): self.assertEqual(self.ask("POST", path, {"app": "shop", "network": "reddit", "output": "x"})[0], 403)
        self.assertEqual(self.config().get("outputs", {}), {}); status, _, where = self.ask("POST", "/link", {"token": self.token(), "app": "shop", "network": "reddit"}); self.assertEqual(status, 303); self.assertIn("view=links", where); self.assertIn("reddit", self.config()["outputs"])


for name in dir(test_opening.Opening):   # its stand-ins are wanted here, not its tests
    if name.startswith("test_"): setattr(Links, name, None)


if __name__ == "__main__": unittest.main()
