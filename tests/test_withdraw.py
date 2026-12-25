# SPDX-License-Identifier: AGPL-3.0-only
"""A plan that has its yes can be withdrawn until a job takes it up, and what comes after it is asked about again."""
import pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service, state, ui
import test_flow, test_plans

Base = type("Base", (test_flow.Fixture,), {name: value for one in (test_flow.Flow, test_plans.Plans) for name, value in vars(one).items() if not name.startswith("test_")})
BUTTON = "Withdraw this plan"


class Withdraw(Base):
    def planned(self, two=False, after=True):
        """The ids of the plans one asking made, in their order. The builder has not looked yet."""
        more = [{"kind": "item", "content": {"title": "then use it", **({"after": "add fixed.txt"} if after else {})}}] if two else []
        def plans(app, job, brief, inputs): return [{"kind": "item", "content": {"title": "add fixed.txt"}}, *more]
        self.assertEqual(service.ask(self.home, "example", "plan", "add the file", "the-owner")["result"], "asked")
        run.cycle(self.home, {"plain": plans}, only=("example", "plan"))
        made = {one["content"]["title"]: one["id"] for one in self.state_items() if one["job"] == "plan"}
        return [made[title] for title in ("add fixed.txt", "then use it") if title in made]
    def build(self, engine=test_flow.coder): return run.cycle(self.home, {"coder": engine}, only=("example", "build"))
    def pulls(self): return [one for one in self.state_items() if one["kind"] == "pull-request"]
    def status(self, id): return service.item(self.home, id)["status"]
    def page(self, id): return ui.whole(self.home, "token", service.item(self.home, id))
    def no(self, id, who="the-owner"): return service.reject(self.home, id, who)
    def say_yes(self, id): return service.approve(self.home, id, service.item(self.home, id)["fingerprint"], "the-owner")["result"]
    def lines(self, id, stage): return [line for line in service.timeline(self.home, id) if line["stage"] == stage]

    def test_a_plan_no_job_took_up_is_withdrawn_by_a_person_the_application_names_and_never_built(self):
        (plan,) = self.planned(); self.assertEqual(self.status(plan), "done")
        self.assertEqual(self.no(plan, "a-stranger")["result"], "refused"); self.assertEqual(self.status(plan), "done")
        self.assertIn(BUTTON, self.page(plan))
        self.assertEqual(self.no(plan)["result"], "rejected"); self.assertEqual(self.status(plan), "rejected"); self.assertNotIn(BUTTON, self.page(plan))
        (line,) = self.lines(plan, "no"); self.assertEqual(line["by"], "the-owner"); self.assertIn("ts", line)
        self.cycle(); self.cycle(); self.assertEqual(self.built, [])

    def test_a_plan_that_was_built_is_not_withdrawn_and_the_refusal_says_what_became_of_it(self):
        (plan,) = self.planned(); self.cycle(); self.assertEqual(self.built, ["build"]); (pull,) = self.pulls()
        said = self.no(plan); self.assertEqual(said["result"], "refused"); self.assertIn(pull["content"]["branch"], said["reason"]); self.assertIn(pull["id"][:8], said["reason"])
        self.assertEqual(self.status(plan), "done"); self.assertNotIn(BUTTON, self.page(plan))

    def test_while_one_plan_is_built_it_is_refused_and_the_next_one_can_still_be_withdrawn(self):
        first, second = self.planned(two=True, after=False); handed, said = [], {}
        def engine(app, job, brief, inputs, folder):
            handed.append(inputs[0]["item"])
            for id in (first, second): said[id] = self.no(id)
            return test_flow.coder(app, job, brief, inputs, folder)
        self.build(engine)
        self.assertEqual(said[first], {"result": "refused", "reason": "it was taken up already: build is at work on it now"})
        self.assertEqual(said[second]["result"], "rejected"); self.assertEqual(handed, [first])   # the job had read it already, and leaves it out
        self.assertEqual([one["content"]["for"] for one in self.pulls()], [first])

    def test_what_comes_after_a_withdrawn_plan_waits_for_a_person_and_is_built_alone_after_a_yes(self):
        first, second = self.planned(two=True); self.assertEqual(self.no(first)["result"], "rejected")
        (asked,) = [one for one in service.needs(self.home) if one["id"] == second]
        self.assertEqual(asked["status"], "waiting"); self.assertTrue(asked["need"]["yours"]); self.assertIn(first[:8], asked["reason"]); self.assertIn("got a no", asked["need"]["ask"])
        self.assertEqual(service.waits(self.home), [])
        self.build(); self.assertEqual(self.pulls(), [])
        self.assertEqual(self.say_yes(second), "done"); self.build()
        self.assertEqual([one["content"]["for"] for one in self.pulls()], [second])

    def test_an_earlier_yes_to_what_comes_after_a_withdrawn_plan_no_longer_counts(self):
        (self.home.config / "host.toml").write_text(test_flow.HOST + 'plans = "ask"\n')
        first, second = self.planned(two=True)
        for id in (first, second): self.assertEqual(self.say_yes(id), "done")
        self.assertEqual(self.no(first)["result"], "rejected"); self.assertEqual(self.status(second), "waiting")
        self.cycle(); self.assertEqual(self.built, [])
        self.assertEqual(self.say_yes(second), "done"); self.assertEqual(len(self.lines(second, "yes")), 2)
        self.cycle(); self.assertEqual(self.built, ["build"])

    def test_it_is_refused_while_it_is_built_even_when_the_note_for_show_is_missing_and_not_after_the_cycle_died(self):
        (plan,) = self.planned(); said = []
        def engine(app, job, brief, inputs, folder): said.append(self.no(plan)["result"]); return test_flow.coder(app, job, brief, inputs, folder)
        with unittest.mock.patch.object(service, "doing", return_value=[]): self.build(engine)
        self.assertEqual(said, ["refused"])
        st = self.home.state(); self.assertEqual(st.said_of("taken/example/build"), "[]")   # and it is no longer said to be at work
        other = "0" * 8 + "aa"; st.add_item(other, "example", "plan", "item", {"title": "another"}, []); st.set_item(other, run.DONE, "allowed"); st.say("taken/example/build", f'["{other}"]'); st.db.close()
        self.assertEqual(self.no(other)["result"], "rejected")
    def test_a_plan_found_again_beside_a_later_one_still_has_that_one_asked_about(self):
        (first,) = self.planned()
        def plans(app, job, brief, inputs): return [{"kind": "item", "content": {"title": "add fixed.txt"}}, {"kind": "item", "content": {"title": "then use it", "after": "add fixed.txt"}}]
        self.assertEqual(service.ask(self.home, "example", "plan", "and use it", "the-owner")["result"], "asked"); run.cycle(self.home, {"plain": plans}, only=("example", "plan"))
        (second,) = [one["id"] for one in self.state_items() if one["content"].get("title") == "then use it"]
        self.assertEqual(self.no(first)["result"], "rejected"); self.assertEqual(self.status(second), "waiting")
    def test_with_the_middle_one_of_three_withdrawn_the_last_still_waits_for_the_first(self):
        def plans(app, job, brief, inputs): return [{"kind": "item", "content": {"title": title, **({"after": after} if after else {})}} for title, after in (("one", ""), ("two", "one"), ("three", "two"))]
        self.assertEqual(service.ask(self.home, "example", "plan", "three things", "the-owner")["result"], "asked"); run.cycle(self.home, {"plain": plans}, only=("example", "plan"))
        made = {one["content"]["title"]: one["id"] for one in self.state_items() if one["job"] == "plan"}
        self.no(made["two"]); self.assertEqual(self.say_yes(made["three"]), "done")
        st = self.home.state(); held = run.held_back(st, "example", st.item(made["three"])); self.assertEqual((held[0], held[1]["id"]), ("waits", made["one"]))
        st.set_item(made["one"], run.REJECTED, "a test"); self.assertEqual(run.held_back(st, "example", st.item(made["three"]))[0], ""); st.db.close()
    def test_a_yes_to_go_on_without_it_counts_after_the_run_is_forgotten_too(self):
        first, second = self.planned(two=True); self.no(first); self.assertEqual(self.say_yes(second), "done")
        st = self.home.state(); st.forget(9e12); self.assertIsNone(st.made_from(second)); self.assertEqual(run.held_back(st, "example", st.item(second))[0], ""); st.db.close()
        self.build(); self.assertEqual([one["content"]["for"] for one in self.pulls()], [second])
    def test_a_no_that_is_cut_short_changes_nothing(self):
        first, second = self.planned(two=True)
        with unittest.mock.patch.object(state.State, "unapprove", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.no(first)
        self.assertEqual((self.status(first), self.status(second)), ("done", "done")); self.assertEqual(self.no(first)["result"], "rejected"); self.assertEqual(self.status(second), "waiting")
    def test_what_a_job_found_by_itself_stays_withdrawn_when_it_is_found_again(self):
        st = self.home.state(); config = run.applications(self.home)["example"].config; config["jobs"]["plan"]["reads"] = ["tests"]; config["jobs"]["plan"]["same"] = ["title"]; app = unittest.mock.Mock(config=config)
        st.add_item("found1", "example", "plan", "item", {"title": "it fails"}, []); st.set_item("found1", run.DONE, "allowed"); st.found("example", "plan", run.same(config["jobs"]["plan"], {"title": "it fails"}, "item"), "found1", "")
        with unittest.mock.patch.object(service, "settings", return_value=config): self.assertEqual(self.no("found1")["result"], "rejected")
        with state.lock(self.home.data): self.assertEqual(run.propose(self.home, st, app, "plan", {"kind": "item", "content": {"title": "it fails"}}), "seen again")
        st.db.close(); self.assertEqual(self.status("found1"), "rejected")


if __name__ == "__main__":
    unittest.main()
