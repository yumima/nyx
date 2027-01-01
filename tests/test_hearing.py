# SPDX-License-Identifier: AGPL-3.0-only
"""What people write to an account: the delicate is the owner's, one trouble is one report, and who wrote of it hears once it is live."""
import json, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, hearing, nyx, opening, run, service, state, ui
import test_opening

WROTE = [("status 11 by @ann", "The export does nothing on my phone"), ("status 12 by @ben", "Export is dead since Monday"), ("status 13 by @cy", "I want a refund or you hear from my lawyer")]


class Hearing(test_opening.Opening):
    def setUp(self):
        super().setUp(); self.open(market=True); self.owner = service.owner(self.home); self.called = self.account()
        with self.named(): opening.posting(self.home, "shop", self.owner)
        place = opening.place(self.home, "shop"); text = (place / ".nyx/app.toml").read_text()
        (place / ".nyx/app.toml").write_text(text + opening.job("feedback", "sort what users write", [f"{self.called}-mentions"], ["item"], more='same = ["title"]\n')); (place / ".nyx/jobs/feedback.md").write_text(opening.FEEDBACK); (place / ".nyx/cases/feedback.toml").write_text(opening.CASES["feedback"])
        self.at(place, "add", "-A"); self.at(place, "commit", "-qm", "feedback"); self.app = run.applications(self.home)["shop"]; self.assertIsNotNone(self.app.config, self.app)
        self.wrote = WROTE; self.st = self.home.state(); self.addCleanup(self.st.db.close); self.given = []
        reading = unittest.mock.patch.object(connectors, "reading", lambda where, source: ([{"id": f"{head.split()[1]}@1", "text": f"{head}\n\n{words}"} for head, words in self.wrote] if source["connector"] == "mastodon" else [], "")); reading.start(); self.addCleanup(reading.stop)
    def sensed(self, job="feedback"):
        with state.keeping(self.st): return run.sense(self.app, self.home, job, self.st)
    def made(self, job, given, shown, kind, content, status=None):
        """What one run made of one thing, as `run.work` keeps it."""
        step = state.action_id("shop", job, "run", [given]); self.st.step(step, "input", lambda: [shown]); self.st.step(step, "given", lambda: [given])
        run.propose(self.home, self.st, self.app, job, {"kind": kind, "content": content}, step); id = self.st.made_by(step)[-1]; self.st.set_item(id, status or run.DONE, ""); return id
    def story(self):
        """Two people write of one trouble, and it is planned and merged."""
        for one in self.sensed(): report = self.made("feedback", one["id"], one["text"], "item", {"title": "The export does nothing", "report": "x"})
        task = self.made("planner", f"feedback/{report}", "{}", "item", {"title": "Mend the export", "why": "x"}); pull = state.action_id("shop", "builder", "pull-request", task)
        self.st.add_item(pull, "shop", "builder", "pull-request", {"for": task, "branch": "nyx/x"}, ("U",)); self.st.set_item(pull, run.DONE, "merged"); return report, task, pull
    def live(self, at=None, **more): self.st.say("deploys/shop", json.dumps([{"commit": "a" * 40, "at": at or time.time() + 1, "came": "live", "why": "", "by": self.owner, "words": "", "back": False, **more}]))
    def words(self): return [one for one in self.st.items(app="shop") if one["content"].get("text") == hearing.THANKS]
    def test_what_is_delicate_waits_for_the_owner_and_no_job_is_given_it(self):
        for job in ("feedback", f"{self.called}-replies"): self.assertEqual([one["id"].split("/")[1].split("@")[0] for one in self.sensed(job)], ["11", "12"])
        (one,) = self.st.items(run.WAITING, app="shop"); self.assertIn("refund", one["content"]["title"]); self.assertEqual(set(one["marks"]), {"U", "P"}); self.assertIn(one["id"], [each["id"] for each in service.needs(self.home)])
        (shown,) = [each for each in service.needs(self.home) if each["id"] == one["id"]]; self.assertEqual([each["label"] for each in shown["need"]["options"]], [service.MINE, service.HAND_ON])
        page = ui.page(self.home, "k", chosen=one["id"]); self.assertIn("What they wrote", page); self.assertIn("hear from my lawyer", page); self.assertNotIn("Build this task?", page); self.assertNotIn("its engine wrote", page)
        self.assertEqual(service.reject(self.home, one["id"], self.owner)["result"], run.REJECTED); self.assertEqual(len(self.sensed()), 2); self.assertEqual(len([each for each in self.st.items(app="shop") if hearing.kept(self.st, each)]), 1)
    def test_the_owner_may_hand_it_to_the_jobs_and_it_is_no_report_by_itself(self):
        self.sensed(); (one,) = self.st.items(run.WAITING, app="shop"); shown = service.shown(one); self.assertEqual(service.approve(self.home, one["id"], shown["fingerprint"], self.owner)["result"], run.DONE); self.assertEqual(self.st.item(one["id"])["status"], run.DONE); self.assertEqual(len(self.sensed()), 3); self.assertEqual(hearing.reports(self.st, self.app.config), [])
    def test_an_item_that_calls_itself_heard_is_judged_like_any_other(self):
        run.propose(self.home, self.st, self.app, f"{self.called}-replies", {"kind": "item", "content": {"title": "x", "heard": "mentions"}}); one = next(each for each in self.st.items(app="shop") if each["content"].get("title") == "x"); self.assertEqual(one["status"], run.REFUSED)
    def test_each_who_wrote_of_it_hears_once_it_is_live_and_only_after_a_yes(self):
        report, task, pull = self.story(); self.assertEqual(len([one for one in self.st.items(app="shop") if one["content"].get("title") == "The export does nothing"]), 1)
        self.assertEqual(hearing.look(self.home, "shop"), []); self.live(); self.assertEqual(len(hearing.look(self.home, "shop")), 2)
        self.assertEqual({(one["content"]["reply_to"], one["status"], one["kind"]) for one in self.words()}, {("11", run.WAITING, self.called), ("12", run.WAITING, self.called)}); self.assertEqual(hearing.look(self.home, "shop"), [])
        self.assertIn("The export does nothing on my phone", ui.page(self.home, "k", chosen=next(one["id"] for one in self.words() if one["content"]["reply_to"] == "11")))
        for one in self.words(): self.assertIs(run.question(self.home, self.st, self.app, one)[1]["touched"], True); self.assertEqual(run.carry(self.home, self.st, self.app, one)[0], run.WAITING)
        self.st.say("heard/shop", ""); self.assertEqual(hearing.look(self.home, "shop"), [])   # nobody hears twice
    def test_nobody_hears_of_what_is_not_mended_or_not_live(self):
        report, task, pull = self.story(); self.live(at=self.st.item(pull)["changed"] - 1); self.assertEqual(hearing.look(self.home, "shop"), [])
        self.live(back=True); self.assertEqual(hearing.look(self.home, "shop"), []); self.live(came="failed"); self.assertEqual(hearing.look(self.home, "shop"), [])
        other = self.made("planner", f"feedback/{report}#1", "{}", "item", {"title": "And the rest of it", "why": "x"}); self.live(commit="b" * 40); self.assertEqual(hearing.look(self.home, "shop"), [])
    def test_who_writes_of_it_after_the_merge_is_not_told_that_it_is_mended(self):
        self.story(); self.made("feedback", f"{self.called}-mentions/14@1", "status 14 by @di\n\nexport still dead", "item", {"title": "The export does nothing", "report": "y"}); self.live(); hearing.look(self.home, "shop"); self.assertEqual({one["content"]["reply_to"] for one in self.words()}, {"11", "12"})
    def test_each_post_is_sorted_by_itself_beside_the_titles_there_are(self):
        seen = []
        def engine(app, job, brief, inputs): seen.append([one["text"] for one in inputs]); return [{"kind": "item", "content": {"title": "The export does nothing", "report": "x", "kind": "fault"}}] if len(seen) < 9 else []
        host = {"owner": self.owner, "engines": {"hand": {"kind": "model", "runs": "local", "url": "http://127.0.0.1:9", "model": "m"}}, "applications": {"shop": {}}}
        with state.keeping(self.st): run.work(self.home, self.st, self.app, "feedback", {"hand": engine}, host)
        self.assertEqual([len(one) for one in seen], [1, 2]); self.assertIn("The export does nothing", seen[1][1]); self.assertEqual(len([one for one in self.st.items(app="shop") if one["content"].get("title") == "The export does nothing"]), 1)


for name in dir(test_opening.Opening):   # its stand-ins are wanted here, not its tests
    if name.startswith("test_"): setattr(Hearing, name, None)


if __name__ == "__main__": unittest.main()
