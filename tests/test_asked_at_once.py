# SPDX-License-Identifier: AGPL-3.0-only
"""What a person asks of a job that plans is given to it at once, beside a cycle that builds for hours; never twice, and nothing else goes with it."""
import pathlib, sys, threading, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, run, service, state
import test_again, test_flow


class AtOnce(test_again.Base):
    def setUp(self):
        super().setUp(); self.asked = []
    command = test_again.Again.command
    def ask(self, words, job="plan"): self.assertEqual(service.ask(self.home, "example", job, words, "the-owner")["result"], "asked")
    def plan(self, app, job, brief, inputs):
        self.asked.append([one["id"].split("/")[0].split("@")[0] for one in inputs]); return [{"kind": "item", "content": {"title": f"plan {len(self.asked)}"}}]
    def now(self, engine=None): return run.at_once(self.home, "example", {"plain": engine or self.plan})
    def states(self): return {one["text"]: one["state"] for one in service.asks(self.home)}
    def ran(self):
        st = self.home.state()
        try: return st.last_ran("example", "plan")
        finally: st.db.close()

    def test_it_is_planned_while_a_cycle_works_on_the_application(self):
        self.ask("a thing")
        with state.working(self.home.data, "example"):
            with self.assertRaises(state.Busy): run.cycle(self.home, {"plain": self.plan}, app="example")   # as it is without this
            ((app, job, said),) = self.now()
        self.assertEqual((app, job, self.states()), ("example", "plan", {"a thing": "done"})); self.assertEqual(self.asked, [["owner"]])
        self.assertEqual(self.now(), []); self.assertEqual(len(self.asked), 1)
    def test_beside_a_builder_that_is_at_work_it_is_planned_once_and_both_are_shown_at_work(self):
        (self.home.config / "host.toml").write_text(test_flow.HOST.replace('runs = "local"\ncommand', 'runs = "outside"\nmonthly_cap = 9\ncommand'))   # two engines of this computer would take turns
        self.planned(); seen, failed = {}, []
        def planning(app, job, brief, inputs):
            seen["doing"] = sorted(one["job"] for one in service.doing(run.Home(self.home.config, self.home.data))); return self.plan(app, job, brief, inputs)
        def beside():
            try: seen["said"] = self.now(planning)
            except BaseException as error: failed.append(error)
        def builder(app, job, brief, inputs, folder):
            if "said" not in seen:
                self.ask("while it builds"); one = threading.Thread(target=beside); one.start(); one.join(60)
            return "nothing to do"
        self.asked.clear(); self.build(builder)
        self.assertEqual(failed, []); self.assertEqual(len(seen["said"]), 1); self.assertEqual(seen["doing"], ["build", "plan"]); self.assertEqual(self.states()["while it builds"], "done"); self.assertEqual(self.asked, [["owner"]])
        self.assertEqual(service.doing(run.Home(self.home.config, self.home.data)), [])
    def test_nothing_but_the_asking_is_read_and_the_jobs_own_time_stays(self):
        self.settings('reads = ["owner"]\nmakes = ["item"]', 'reads = ["owner", "code"]\nmakes = ["item"]'); before = self.ran()
        self.assertEqual(self.now(), []); self.ask("a thing"); self.now()
        self.assertEqual(self.asked, [["owner"]]); self.assertEqual(self.ran(), before)
    def test_no_source_is_asked_and_no_test_is_run_for_an_asking(self):
        self.settings('reads = ["owner"]\nmakes = ["item"]', 'reads = ["owner", "code", "tests"]\nmakes = ["item"]'); self.ask("a thing"); st = self.home.state(); application = run.applications(self.home)["example"]
        application.config["sources"] = {"feed": {}}; application.config["jobs"]["plan"]["reads"].append("feed")
        def never(*given, **named): raise AssertionError("it was read")
        try:
            with unittest.mock.patch.object(run, "source_read", never), unittest.mock.patch.object(run, "git", never):
                (id,) = run.waiting_words(st, application, "plan"); self.assertEqual([one["id"] for one in run.sense(application, self.home, "plan", st, just=[id])], [id])
        finally: st.db.close()
    def test_a_job_that_is_at_work_is_left_to_it_by_both(self):
        self.ask("a thing")
        with run.at_job(self.home, "example", "plan"):
            self.assertEqual(self.now(), []); self.assertEqual(self.states(), {"a thing": "waiting"}); before = self.ran()
            self.assertIn(("example", "plan", "held: it is at work on what was asked of it"), run.cycle(self.home, {"plain": self.plan}, app="example")); self.assertEqual(self.ran(), before)
            with self.assertRaises(state.Busy): run.cycle(self.home, {"plain": self.plan}, only=("example", "plan"))
        self.assertNotIn(["owner"], self.asked); self.now(); self.assertEqual(self.asked.count(["owner"]), 1)
    def test_an_engine_that_fails_is_not_asked_each_minute_and_the_asking_is_kept(self):
        def fails(app, job, brief, inputs): self.asked.append(1); raise engines.Failed("the model answered 503")
        self.ask("a thing"); ((_, _, said),) = self.now(fails); self.assertIn("503", said)
        self.assertEqual(self.now(fails), []); self.assertEqual(len(self.asked), 1); self.assertEqual(self.states(), {"a thing": "waiting"})
        self.ask("another"); self.asked.clear(); self.now(); self.assertEqual(len(self.asked), 1); self.assertEqual(self.states(), {"a thing": "waiting", "another": "done"})
        run.cycle(self.home, {"plain": self.plan}, only=("example", "plan")); self.assertEqual(set(self.states().values()), {"done"})
    def test_while_the_engine_is_down_each_look_gives_it_the_next_asking_and_none_twice(self):
        def fails(app, job, brief, inputs): self.asked.append(inputs[0]["id"]); raise engines.Failed("the model answered 503")
        for words in ("one", "two", "three"): self.ask(words)
        self.now(fails); self.assertEqual(len(self.asked), 1)
        service.stop(self.home, "the-owner"); self.assertEqual(self.now(fails), []); self.assertEqual(len(self.asked), 1); service.resume(self.home, "the-owner")   # a stop between two looks loses none
        for _ in range(4): self.now(fails)
        self.assertEqual((len(self.asked), len(set(self.asked))), (3, 3)); self.assertEqual(set(self.states().values()), {"waiting"}); self.assertEqual(self.now(fails), [])
    def test_with_no_engine_to_ask_the_askings_are_not_looked_at_each_minute(self):
        self.ask("one"); self.ask("two"); self.assertEqual(len(run.at_once(self.home, "example", {})), 1)
        self.assertEqual(run.at_once(self.home, "example", {}), []); self.assertEqual(set(self.states().values()), {"waiting"})
    def test_a_program_that_dies_at_an_asking_leaves_both_to_the_next_look(self):
        def dies(app, job, brief, inputs): raise KeyboardInterrupt
        self.ask("one"); self.ask("two")
        with self.assertRaises(KeyboardInterrupt): self.now(dies)
        self.now(); self.assertEqual(self.states(), {"one": "done", "two": "done"})
    def test_words_for_another_plan_behind_an_asking_the_engine_failed_on_are_given_on_the_next_look(self):
        with open(self.home.config / "host.toml", "a") as host: host.write('plans = "ask"\n')
        self.ask("a thing"); self.now(); (plan,) = [one for one in self.state_items() if one["job"] == "plan"]; self.ask("another"); given = []
        self.assertEqual(service.instead(self.home, plan["id"], "smaller, please", "the-owner")["result"], "asked")
        def fails_once(app, job, brief, inputs):
            given.append(inputs[0]["id"].split("/")[0])
            if len(given) == 1: raise engines.Failed("the model answered 503")
            return self.plan(app, job, brief, inputs)
        for _ in range(3): self.now(fails_once)
        self.assertEqual(given, ["owner", "instead"]); self.assertEqual(self.states()["another"], "waiting")
        self.assertEqual([one["content"]["title"] for one in self.state_items() if one["job"] == "plan" and one["status"] == "waiting"], ["plan 2"])
    def test_under_a_stop_and_with_a_job_that_builds_nothing_is_begun(self):
        self.ask("a thing"); service.stop(self.home, "the-owner"); self.assertEqual(self.now(), []); self.assertEqual(self.asked, [])
        st = self.home.state(); service.resume(self.home, "the-owner"); application = run.applications(self.home)["example"]
        try: self.assertTrue(run.waiting_words(st, application, "plan")); application.config["jobs"]["build"]["reads"].append("owner"); st.ask("x", "example", "build", "words", "the-owner"); self.assertEqual(run.waiting_words(st, application, "build"), [])
        finally: st.db.close()
    def test_words_for_another_plan_do_not_wait_either(self):
        with open(self.home.config / "host.toml", "a") as host: host.write('plans = "ask"\n')
        self.ask("a thing"); self.now(); (plan,) = [one for one in self.state_items() if one["job"] == "plan"]
        self.assertEqual(service.instead(self.home, plan["id"], "smaller, please", "the-owner")["result"], "asked")
        with state.working(self.home.data, "example"): self.assertEqual(len(self.now()), 1)
        self.assertEqual([one["content"]["title"] for one in self.state_items() if one["job"] == "plan" and one["status"] == "waiting"], ["plan 2"])
    def test_the_command_does_it_and_says_what_came_of_it(self):
        self.ask("a thing")
        with unittest.mock.patch.object(engines, "available", lambda *_: {"plain": self.plan}): code, said = self.command("run", "--asked", "example")
        self.assertEqual(code, 0); self.assertIn("plan", said); self.assertEqual(self.states(), {"a thing": "done"}); self.assertEqual(self.command("run", "--asked", "nothing"), (0, ""))


if __name__ == "__main__":
    unittest.main()
