# SPDX-License-Identifier: AGPL-3.0-only
"""One occasion at every account: a post for each, each with its own yes and its time, and none at a bad moment."""
import pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import campaign, connectors, nyx, opening, run, service, state, ui
import test_opening


class Campaign(test_opening.Opening):
    def setUp(self):
        super().setUp(); self.open(); self.owner = service.owner(self.home); self.called = self.account()
        with self.named(): opening.posting(self.home, "shop", self.owner)
        self.assertEqual(opening.handed(self.home, "shop", "reddit", self.owner), ""); self.app = run.applications(self.home)["shop"]; self.starts = time.time() + 9000
        for one in (unittest.mock.patch.object(connectors, "not_ready", lambda *args: ""), unittest.mock.patch.object(connectors, "act", side_effect=lambda *args: {"ref": "https://social.example/1", "undo": {"status": "1"}})): self.act = one.start(); self.addCleanup(one.stop)
    def plan(self, about="It is out", starts=None, who=None): return campaign.plan(self.home, "shop", about, self.starts if starts is None else starts, self.owner if who is None else who)
    def written(self):
        """What the marketing job makes of the asking, as its run notes it."""
        asked = self.plan()["reason"]; st = self.home.state(); self.addCleanup(st.db.close); step = state.action_id("shop", "marketing", "run", [f"owner/{asked}"])
        for kind in (self.called, "reddit"): run.propose(self.home, st, self.app, "marketing", {"kind": kind, "content": {"text": f"Out now, {kind}."}}, step)
        (one,) = campaign.found(self.home, st, "shop"); return st, one
    def yes(self, st, item, at=None): st.approve(item["id"], run.agreed(self.app.config, item), self.owner, later=self.starts if at is None else at)
    def taken_back(self, item):
        """Its owner presses it, and the network gives no answer: what they want holds all the same."""
        st = self.home.state(); self.addCleanup(st.db.close); st.once(item["id"], "shop", "marketing", item["kind"], lambda: {"ref": "x", "undo": {"status": "1"}})
        with unittest.mock.patch.dict(run.applications(self.home)["shop"].config["outputs"][item["kind"]]), unittest.mock.patch.object(connectors, "undo", side_effect=TimeoutError): self.assertEqual(service.undo(self.home, item["id"], self.owner)["result"], run.UNKNOWN)
    def carry(self, st, item, now=None):
        with unittest.mock.patch.object(time, "time", lambda real=time.time: (now or real())): return run.carry(self.home, st, self.app, st.item(item["id"]))
    def test_only_the_owner_plans_one_with_something_to_say_and_a_time_ahead(self):
        for more in ({"who": ""}, {"who": nyx.CHIEF}, {"about": " "}, {"about": "x" * 1001}, {"starts": time.time() - 5}, {"starts": time.time() + 40 * 86400}): self.assertEqual(self.plan(**more)["result"], run.REFUSED, more)
        result = self.plan(); self.assertEqual(result["result"], "asked"); one = next(each for each in service.asks(self.home, app="shop") if each["id"] == result["reason"]); self.assertEqual(one["job"], "marketing")
        for words in ("It is out", f"`{self.called}`", "`reddit`", "2 in all"): self.assertIn(words, one["text"])
    def test_each_account_has_a_post_of_its_own_that_waits(self):
        st, one = self.written(); self.assertEqual([(item["kind"], item["status"], at) for item, at in one["posts"]], [(self.called, run.WAITING, self.starts), ("reddit", run.WAITING, self.starts)]); self.assertEqual(one["missing"], []); self.act.assert_not_called()
        page = ui.launch(self.home, "k", "shop"); self.assertIn("Launch day", page); self.assertIn("2 waiting for you", page); self.assertIn(f"Out now, {self.called}.", page); self.assertIn("Approve for this time", page)
    def test_it_goes_out_at_its_time_and_not_before(self):
        st, one = self.written(); item = one["posts"][0][0]; self.yes(st, item); self.assertEqual(self.carry(st, item)[0], run.HELD); self.act.assert_not_called()
        self.assertEqual(self.carry(st, item, self.starts + 60)[0], run.DONE); self.act.assert_called_once()
    def test_a_post_with_its_yes_is_not_said_to_go_out_while_its_job_is_demoted(self):
        st, one = self.written(); item = one["posts"][0][0]; self.yes(st, item); self.carry(st, item); self.assertIn("<small>goes out", ui.launch(self.home, "k", "shop"))
        service.demote(self.home, "shop", "marketing", "draft", "", self.owner); self.assertEqual(self.carry(st, item)[0], run.HELD)
        page = ui.launch(self.home, "k", "shop"); self.assertIn("kept while its job is in draft", page); self.assertNotIn("<small>goes out", page)
        service.restore(self.home, "shop", "marketing", self.owner); self.carry(st, item); self.assertIn("<small>goes out", ui.launch(self.home, "k", "shop")); self.act.assert_not_called()
    def test_an_account_that_posts_by_itself_has_the_posts_of_an_occasion_wait(self):
        alone = {"autopost": {}, "alone": True, "earned": 99, "down": False}
        with unittest.mock.patch.object(run, "situation", lambda *args, real=run.situation: real(*args) | alone), unittest.mock.patch.dict(self.app.config["outputs"][self.called], alone=True, disclosure="Drafted with AI."), unittest.mock.patch.dict(self.app.config["jobs"]["marketing"], mode="alone"):
            st, one = self.written(); self.assertEqual({item["status"] for item, _ in one["posts"]}, {run.WAITING}); self.act.assert_not_called()
            run.propose(self.home, st, self.app, "marketing", {"kind": self.called, "content": {"text": "An ordinary one."}}); self.act.assert_called_once()   # any other goes, so it is the occasion that holds them
            run.propose(self.home, st, self.app, "marketing", {"kind": self.called, "content": {"text": "With one.", "picture": "x.png", "shows": "x"}}); self.act.assert_called_once()
    def test_a_yes_that_names_no_time_is_for_the_time_of_the_occasion(self):
        st, one = self.written(); item = service.shown(one["posts"][0][0]); result = service.approve(self.home, item["id"], item["fingerprint"], self.owner); self.assertEqual(result["result"], run.HELD); self.act.assert_not_called()
        self.assertEqual(st.not_before(item["id"], run.agreed(self.app.config, item)), self.starts)
    def test_a_post_whose_words_are_not_plain_is_shown_in_full_and_has_no_yes_there(self):
        asked = self.plan()["reason"]; st = self.home.state(); self.addCleanup(st.db.close)
        run.propose(self.home, st, self.app, "marketing", {"kind": self.called, "content": {"title": "x", "body": "hidden words"}}, state.action_id("shop", "marketing", "run", [f"owner/{asked}"])); page = ui.launch(self.home, "k", "shop"); self.assertIn("hidden words", page); self.assertNotIn("Approve for this time", page)
    def test_it_waits_while_the_application_is_down_and_is_asked_anew_once_that_was_long(self):
        st, one = self.written(); item = one["posts"][0][0]; self.yes(st, item)
        with unittest.mock.patch.object(run, "fallen", return_value=True):
            told = self.carry(st, item, self.starts + 60); self.assertEqual(told[0], run.HELD); self.assertIn("is down", told[1]); self.act.assert_not_called()
        self.assertEqual(self.carry(st, item, self.starts + 120)[0], run.DONE); st.db.close()
    def test_one_taken_back_has_the_others_asked_anew_and_never_sent_alone(self):
        st, one = self.written(); other, item = (each for each, _ in one["posts"]); self.yes(st, item); st.set_item(other["id"], run.DONE, ""); self.taken_back(other); told = self.carry(st, item, self.starts + 60)
        self.assertEqual(told[0], run.WAITING); self.assertIn("was taken back", told[1]); self.act.assert_not_called(); self.assertIn("was taken back", self.carry(st, item, self.starts + 120)[1])
        action, now = run.question(self.home, st, self.app, st.item(item["id"])); self.assertIs(now["touched"], True)
        self.yes(st, item, self.starts + 200); self.assertEqual(self.carry(st, item, self.starts + 300)[0], run.YOURS)   # a new yes stands: this one is posted by hand
    def test_one_long_past_is_asked_anew_and_any_other_post_is_not(self):
        st, one = self.written(); item = one["posts"][0][0]; self.yes(st, item); told = self.carry(st, item, self.starts + campaign.LATE + 60); self.assertEqual(told[0], run.WAITING); self.assertIn("long past", told[1])
        run.propose(self.home, st, self.app, "marketing", {"kind": self.called, "content": {"text": "Another."}}); lone = next(each for each in st.items(app="shop") if each["content"].get("text") == "Another."); self.yes(st, lone); self.assertEqual(self.carry(st, lone, self.starts + campaign.LATE + 60)[0], run.DONE)
    def test_the_page_plans_and_approves_with_its_token_alone(self):
        when = time.strftime("%Y-%m-%dT%H:%M", time.localtime(self.starts)); self.assertEqual(self.ask("POST", "/occasion", {"app": "shop", "about": "x", "at": when})[0], 403)
        status, _, where = self.ask("POST", "/occasion", {"token": self.token(), "app": "shop", "about": "It is out", "at": "never"})
        self.assertEqual(status, 303); self.assertIn("Not+planned", where)
        st, one = self.written(); item = service.shown(one["posts"][0][0]); status, _, where = self.ask("POST", "/approve", {"token": self.token(), "id": item["id"], "fingerprint": item["fingerprint"], "timed": "yes", "at": when, "view": "launch", "of": "shop"}); self.assertIn("view=launch", where); self.assertEqual(st.item(item["id"])["status"], run.HELD); self.assertIn("goes out", ui.launch(self.home, "k", "shop"))


for name in dir(test_opening.Opening):   # its stand-ins are wanted here, not its tests
    if name.startswith("test_"): setattr(Campaign, name, None)


if __name__ == "__main__": unittest.main()
