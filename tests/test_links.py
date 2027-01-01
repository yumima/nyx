# SPDX-License-Identifier: AGPL-3.0-only
"""Connecting an application's accounts on the page: by the owner alone, and what is typed is on no page and in no record."""
import pathlib, sys, time, tomllib, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, keys, links, nyx, opening, run, service, signin, ui
import test_opening

HERE, REAL = "https://social.example/@shop", connect.signed_in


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
    def test_a_key_is_typed_unseen_and_no_browser_offers_to_keep_it(self):
        drawn = self.view(); self.assertIn('class=secret name="key"', drawn); self.assertNotIn('type="password"', drawn); self.assertIn("input.secret { -webkit-text-security: disc; }", ui.STYLE)   # a browser keeps what it takes for a password, at times outside this computer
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
    def settled(self, *pairs):
        place = opening.place(self.home, "shop"); path = place / ".nyx/app.toml"; text = path.read_text()
        for old, new in pairs: self.assertIn(old, text); text = text.replace(old, new, 1)
        path.write_text(text); self.at(place, "commit", "-qam", "by hand"); self.assertIsNotNone(self.config())
    def test_a_key_in_the_wrong_field_is_not_repeated(self):
        for network, more in (("mastodon", {}), ("facebook", {}), ("x", {"client": "c"})): self.assertEqual(self.begin(network, address="the-secret-in-here", **more), service.answer(run.REFUSED, "the first field is no account's address"))
        self.assertNotIn("the-secret", self.ask("POST", "/link", {"token": self.token(), "app": "shop", "network": "mastodon", "address": "the-secret", "key": "k"})[2])
    def test_each_network_goes_on_where_it_was(self):
        for network, address, signs in (("facebook", "12345", "12345"), ("bluesky", "@shop.bsky.social", "shop.bsky.social")):
            self.signs = signs; self.begin(network, address=address); before = self.config(); self.assertEqual(self.row(network)["going"], {}); self.assertEqual(links.off(self.home, "shop", network, self.owner)["result"], run.DONE)
            self.begin(network, address=address, key="another"); self.assertEqual(self.row(network)["going"], {}); self.assertEqual((self.config(), self.kept[f"{network}-key"]), (before, "another"))
    def test_one_account_is_connected_at_a_time(self):
        later = []; links.begin(self.home, "shop", "mastodon", {"address": HERE, "key": "k"}, self.owner, go=later.append)
        for network in ("mastodon", "bluesky", "reddit"): self.assertIn("is being connected for shop now", self.begin(network)["reason"])
        later[0](); self.assertEqual(self.begin("reddit")["result"], run.DONE); self.assertEqual(self.kept, {"mastodon-key": "k"})
    def test_what_was_being_tried_when_nyx_ended_stands_in_no_ones_way(self):
        with unittest.mock.patch.object(connect, "signed_in", side_effect=SystemExit), unittest.mock.patch.object(keys, "drop", lambda *args, **more: None):
            with self.assertRaises(SystemExit): self.begin()
        (left,) = self.kept; self.assertRegex(left, "^mastodon-key-new-"); links.UNDER_WAY.clear(); self.begin(); self.assertEqual(set(self.kept), {"mastodon-key", left})   # a young one may be tried in a terminal now
        self.settled(("[secrets]\n", '[secrets]\nsite-new-0123456789abcdef = "a key like any other"\n')); self.kept["site-new-0123456789abcdef"] = "theirs"
        with unittest.mock.patch.object(keys, "kept_at", return_value=time.time() - 2 * links.OLD): self.begin("bluesky", address="@shop")
        with unittest.mock.patch.object(keys, "kept_at", return_value=time.time() - 2 * links.OLD): links.swept(self.home, "shop")
        self.assertEqual(self.kept, {"mastodon-key": "the-secret", "site-new-0123456789abcdef": "theirs"}); self.assertEqual(self.row("mastodon")["accounts"][0]["ok"], True)
    def test_disconnecting_ends_the_older_leave_too(self):
        self.begin(); self.settled(('disclosure = "Drafted with AI, approved by a person."', 'disclosure = "Written with AI."\nalone = true')); self.host.write_text(connect.setting(self.host.read_text(), tomllib.loads(self.host.read_text()), "shop", "alone", "open"))
        self.assertEqual(links.off(self.home, "shop", "mastodon", self.owner)["result"], run.DONE); st = self.home.state(); self.assertEqual(run.autopost(self.home, st, "shop"), {"mastodon": {"off": True}}); st.db.close()
    def test_an_output_and_a_source_of_one_name_are_told_apart(self):
        self.begin(); self.settled(("[secrets]\n", '[secrets]\nother-key = "of another account"\n')); place = opening.place(self.home, "shop") / ".nyx/app.toml"; place.write_text(place.read_text() + '\n[sources.mastodon]\nconnector = "mastodon"\nlocation = "https://social.example/@rival"\nsecret = "other-key"\npersonal_data = true\n'); self.at(place.parents[1], "commit", "-qam", "one more"); self.assertIsNotNone(self.config()); self.kept["other-key"] = "theirs"
        self.assertEqual([(one["kind"], one["place"]) for one in self.row("mastodon")["accounts"]][:1], [("outputs", HERE)]); links.off(self.home, "shop", "mastodon", self.owner, "sources"); self.assertEqual(self.kept, {"mastodon-key": "the-secret"}); self.assertEqual(links.off(self.home, "shop", "mastodon", self.owner, "jobs")["result"], run.REFUSED)
    def test_a_key_store_that_is_busy_is_told_and_leaves_nothing(self):
        self.begin()
        with unittest.mock.patch.object(connect, "signed_in", REAL), unittest.mock.patch.object(connect.connectors, "call", return_value={"as": "@shop"}), unittest.mock.patch.object(keys, "fetch", side_effect=keys.Unavailable("busy")):
            result = links.tried(self.home, "shop", "mastodon", self.owner); self.assertEqual(result["result"], run.REFUSED); self.assertIn("can't be read now", result["reason"])
    def test_taking_out_an_output_moves_no_line_into_another(self):
        self.begin("reddit"); place = opening.place(self.home, "shop") / ".nyx/app.toml"; text = place.read_text(); head = text.index("[outputs.reddit]"); end = text.find("\n[", head); block = text[head:end if end > 0 else len(text)]
        bare = "\n".join(line for line in block.split("\n") if not line.startswith("disclosure")).rstrip(); self.settled((block, '[outputs.log]\nconnector = "file"\nlocation = "log.jsonl"\nmax_a_day = 1\n\n' + bare + '\n\n# what is said\ndisclosure = "Posted from Reddit."\n\n# of the next table\n'))
        before = self.config()["outputs"]["log"]; self.assertEqual(links.off(self.home, "shop", "reddit", self.owner)["result"], run.DONE); self.assertEqual(self.config()["outputs"]["log"], before); self.assertNotIn("reddit", self.config()["outputs"]); self.assertNotIn("Posted from Reddit", place.read_text())
    def test_a_key_that_may_still_be_there_is_not_called_deleted(self):
        self.begin()
        def drop(home, app, name, sure=False):
            if sure: raise keys.Unavailable("the keychain still holds it")
        with unittest.mock.patch.object(keys, "drop", drop): result = links.off(self.home, "shop", "mastodon", self.owner)
        self.assertEqual(result["result"], run.REFUSED); self.assertIn("still holds it", result["reason"])
    def test_a_name_that_was_mistyped_does_not_stay_in_the_settings(self):
        place = opening.place(self.home, "shop") / ".nyx/app.toml"; before = tomllib.loads(place.read_text())
        def fails(*args, **more): self.assertIn("tiktok-figures", self.config()["sources"]); raise signin.Failed("it was not allowed")
        with unittest.mock.patch.object(signin, "sign_in", fails): self.begin("tiktok", address="https://www.tiktok.com/@shopp", client="c", own="o")
        self.assertIn("not allowed", self.row("tiktok")["going"]["said"]); after = tomllib.loads(place.read_text()); self.assertEqual({name: value for name, value in after.items() if value}, {name: value for name, value in before.items() if value})
    def test_what_the_network_says_of_a_key_is_what_the_page_says(self):
        self.begin(); self.signs = "@other"; result = links.tried(self.home, "shop", "mastodon", self.owner); self.assertIn("another account", result["reason"]); self.assertEqual(self.row("mastodon")["accounts"][0]["ok"], False); self.assertIn("Connect it again", self.view()); self.assertIn("Disconnect", self.view())
        self.signs = "@shop"; self.assertEqual(links.tried(self.home, "shop", "mastodon", self.owner)["result"], run.DONE); self.assertTrue(self.row("mastodon")["accounts"][0]["ok"])
    def test_a_source_read_without_a_key_has_none_to_delete(self):
        place = opening.place(self.home, "shop") / ".nyx/app.toml"; place.write_text(place.read_text() + '\n[sources.news]\nconnector = "mastodon"\nlocation = "https://social.example/tags/news"\npersonal_data = true\n'); self.at(place.parents[1], "commit", "-qam", "news"); self.assertIsNotNone(self.config())
        self.assertEqual(self.row("mastodon")["accounts"][0]["said"], "read without a key"); self.assertNotIn("link-off", self.view()); self.assertEqual(links.off(self.home, "shop", "news", self.owner, "sources")["result"], run.REFUSED)
    def test_the_owners_own_mode_and_comments_stay(self):
        self.begin("reddit"); place = opening.place(self.home, "shop") / ".nyx/app.toml"; text = opening.in_job(place.read_text(), "marketing", "mode", "shadow"); self.assertEqual(text.count('mode = "shadow"'), 1); self.settled((place.read_text(), text.replace('mode = "shadow"', 'mode = "shadow"   # not yet').replace("[jobs.marketing]\n", "# mine, above\n[jobs.marketing]\n")))
        self.begin(); job = self.config()["jobs"]["marketing"]; self.assertEqual((job["mode"], job["makes"]), ("shadow", ["reddit", "mastodon"])); self.assertIn("sends nothing", self.row("mastodon")["note"]); self.assertIn("The marketing job stays in the mode you gave it, shadow", self.view())
        links.off(self.home, "shop", "reddit", self.owner); text = (opening.place(self.home, "shop") / ".nyx/app.toml").read_text(); self.assertIn("# mine, above\n[jobs.marketing]", text); self.assertIn('mode = "shadow"   # not yet', text)
    def test_a_server_that_answers_with_the_key_is_not_repeated(self):
        self.kept["k"] = "the-secret"; where = run.applications(self.home)["shop"].where(self.home)
        with unittest.mock.patch.object(connect.connectors, "call", return_value={"as": "me the-secret"}), self.assertRaises(connect.Refused) as raised: REAL(where, {"connector": "mastodon", "location": HERE, "secret": "k"})
        self.assertNotIn("the-secret", str(raised.exception))
    def test_the_pages_forms_need_its_token(self):
        for path in ("/link", "/links", "/link-try", "/link-off", "/market-ask"): self.assertEqual(self.ask("POST", path, {"app": "shop", "network": "reddit", "output": "x"})[0], 403)
        self.assertEqual(self.config().get("outputs", {}), {}); status, _, where = self.ask("POST", "/link", {"token": self.token(), "app": "shop", "network": "reddit"}); self.assertEqual(status, 303); self.assertIn("view=links", where); self.assertIn("reddit", self.config()["outputs"])


for name in dir(test_opening.Opening):   # its stand-ins are wanted here, not its tests
    if name.startswith("test_"): setattr(Links, name, None)


if __name__ == "__main__": unittest.main()
