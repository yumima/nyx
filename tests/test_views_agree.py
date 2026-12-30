# SPDX-License-Identifier: AGPL-3.0-only
"""One rule for each thing said in several places: what is the owner's, the mode a job works in, who plans, whether an asking is taken up, and what a chief is told of words that are not the owner's."""
import contextlib, io, json, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import chief, goal, nyx, run, service, session, typed, ui
import test_goal


class Agree(test_goal.Goal):
    def short(self):
        self.asked(); self.merged(); self.judge.says = test_goal.FAILS
        with unittest.mock.patch.object(goal, "ROUNDS", 0): self.check()
        self.assertEqual(self.record(goal.open_ones), [("example", "g1")])
    def typed_(self, *words):
        out = io.StringIO()
        with unittest.mock.patch.object(run.Home, "default", return_value=self.home), contextlib.redirect_stdout(out): code = nyx.main(list(words))
        return code, out.getvalue()
    def session_(self):
        said = []; session.overview(self.home, said.append); return "\n".join(said)

    def test_a_goal_that_fell_short_is_the_owners_wherever_what_waits_is_told(self):
        self.short(); (one,) = service.projects(self.home); self.assertEqual((one["state"], one["waiting"]), (service.STATES[0], 1)); self.assertEqual(service.report(self.home)["waiting"], 1)
        self.assertIn("1 waiting for you", self.session_()); self.assertNotIn("Nothing waits", self.session_()); self.assertIn("goals not reached", self.told()); self.assertIn("1 waiting", self.typed_("status")[1])
        inbox = self.typed_("inbox")[1]; self.assertIn("Make the search faster", inbox); self.assertIn("nyx goal g1", inbox)
    def test_it_is_answered_in_a_terminal_too_and_only_the_one_that_waits(self):
        self.short(); code, said = self.typed_("goal", "nothing", "--leave"); self.assertEqual(code, 4); self.assertIn("nyx inbox lists them", said); self.assertEqual(len(service.goals_short(self.home)), 1)
        self.assertEqual(self.typed_("goal", "", "--leave")[0], 4)
        with unittest.mock.patch.object(service, "owner", return_value="the-owner"): self.assertEqual(self.typed_("goal", "g1", "--leave")[0], 0)
        self.assertEqual(service.goals_short(self.home), []); self.assertIn("Nothing waits for you", self.session_())
    def told(self): return json.dumps(chief.stands_now(self.home, "example"), ensure_ascii=False)
    def test_no_question_carries_to_the_chief_what_strangers_wrote_or_the_business_keeps(self):
        asks = {"letter": "Send this letter to SECRET?", "aside": "notes got nowhere with it: SECRET"}
        for marks, seen in ((("U",), False), (("P", "U"), False), ((), True)):
            for id, ask in asks.items(): self.record(lambda st: (st.db.execute("delete from items"), st.db.commit(), st.add_item(id, "example", "notes", "item", {"title": "a title"}, marks), st.set_item(id, run.WAITING, "SECRET")))
            real = service.needs
            def needs(*given, **more): return [one | {"need": one["need"] | {"ask": asks[one["id"]]}} for one in real(*given, **more)]
            with self.subTest(marks), unittest.mock.patch.object(service, "needs", needs): told = self.told(); self.assertIn("aside", told); (self.assertIn if seen else self.assertNotIn)("SECRET", told)
    def test_a_job_that_was_demoted_works_in_the_stricter_mode_and_every_view_says_that_one(self):
        self.assertEqual([nyx.mode_now(*pair) for pair in (("approve", None), ("approve", "shadow"), ("shadow", "draft"), ("approve", "nonsense"))], ["approve", "shadow", "shadow", "approve"])
        job = next(one for one in service.jobs(self.home) if one["mode"] != "shadow")["job"]
        with unittest.mock.patch.object(run.state.State, "demoted", lambda st, app: {job: "shadow"}):
            self.assertEqual(service.status(self.home)["applications"]["example"]["jobs"][job], "shadow"); self.assertEqual(next(one["mode"] for one in service.jobs(self.home) if one["job"] == job), "shadow")
    def test_every_way_to_plan_leads_to_the_job_that_makes_tasks(self):
        takes = [{"app": "example", "job": "digest", "makes": ["report"]}, {"app": "example", "job": "plan", "makes": ["item"]}, {"app": "other", "job": "plans", "makes": ["item"]}]
        with unittest.mock.patch.object(service, "askable", return_value=takes): self.assertEqual((typed.planner(self.home, "example"), ui.planner(self.home, "example"), service.planner(self.home, None, "other")["job"], service.planner(self.home, None)["job"]), ("plan", "plan", "plans", "plan"))
        with unittest.mock.patch.object(service, "askable", return_value=takes[:1]): self.assertEqual((typed.planner(self.home, "example"), ui.planner(self.home, "example")), (None, ""))
    def test_an_asking_nobody_takes_up_says_why_wherever_it_is_listed(self):
        self.asked(); state = lambda: next(one["state"] for one in service.asks(self.home) if one["id"] == "g1"); self.assertEqual(state(), "waiting"); apps = run.applications(self.home); job = apps["example"].config["jobs"]["plan"]
        with unittest.mock.patch.object(run, "applications", return_value=apps):
            for change, why in (({"enabled": False}, "switched off"), ({"reads": []}, "does not read what you ask")):
                with self.subTest(why), unittest.mock.patch.dict(job, change): self.assertIn(why, state())
            with unittest.mock.patch.dict(apps["example"].config["jobs"]): apps["example"].config["jobs"].pop("plan"); self.assertIn("not there", state())


for name in [name for name in dir(test_goal.Goal) if name.startswith("test_")]:
    setattr(Agree, name, None)   # its set-up, without its tests


if __name__ == "__main__":
    unittest.main()
