# SPDX-License-Identifier: AGPL-3.0-only
"""A plan that is built again: its job is told why nothing came of it before, and the engine's own words go only where they may."""
import json, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, run, service, state
import test_again, test_flow

Base = type("Base", (test_again.Base,), {name: value for name, value in vars(test_again.Again).items() if not name.startswith("test_")})
WORDS = "SECRET WORDS: the file is not there"
CAUSE = "What Nyx measured then: it changed no file."
BEFORE = "before, and no change came of it"


class TriedBefore(Base):
    def setUp(self):
        Base.setUp(self); self.told = []
    def says(self, words=WORDS):
        """A coding engine that keeps what it was given and changes no file."""
        def engine(app, job, brief, inputs, folder): self.told.append((brief, inputs)); return words
        return engine
    def tried(self, words=WORDS):
        """One attempt that comes to nothing: what the engine was given."""
        count = len(self.told); self.build(self.says(words)); self.assertEqual(len(self.told), count + 1); return self.told[-1]
    def once_more(self, plan): self.assertEqual(self.again(plan)["result"], "done")
    def first(self):
        (plan,) = self.planned(); self.tried(); self.once_more(plan); return plan
    def record(self, do):
        st = self.home.state()
        try: return do(st)
        finally: st.db.close()
    def kept(self, plan): return self.record(lambda st: st.said_of(f"earlier/build/{plan}"))
    def earlier(self, inputs): return [one["text"] for one in inputs if one["id"] == "earlier"]
    def outside(self, name="coder", model="one"):
        """From now on the coding engine is this one, outside this computer."""
        old = '[engines.coder]\nkind = "coding"\nruns = "local"\ncommand = ["true"]'; self.assertIn(old, test_flow.HOST)
        (self.home.config / "host.toml").write_text(test_flow.HOST.replace(old, f'[engines.{name}]\nkind = "coding"\nruns = "outside"\nmonthly_cap = 50\ncommand = ["true", "--model", "{model}"]'))
    def may_leave(self): self.settings("[build]", "[data]\ncode_may_leave = true\nbusiness_data_may_leave = true\n[build]")

    def test_the_next_attempt_is_told_the_cause_and_handed_the_words_as_data(self):
        self.first(); brief, inputs = self.tried()
        self.assertIn(CAUSE, brief); self.assertIn("under the id earlier", brief); self.assertNotIn("SECRET", brief)
        self.assertEqual(inputs[0], {"id": "earlier", "text": WORDS}); self.assertNotIn("SECRET", self.home.ledger.read_text())
    def test_a_first_attempt_is_told_nothing_more(self):
        given, coded = [], run.coded
        def seen(home, st, application, job_name, engine, brief, new, *more, **named): given.append((brief, list(new))); return coded(home, st, application, job_name, engine, brief, new, *more, **named)
        self.planned()
        with unittest.mock.patch.object(run, "coded", seen): brief, inputs = self.tried()
        self.assertEqual([(brief, inputs)], given)
    def test_the_finish_line_stays_the_last_input(self):
        def plans(app, job, brief, inputs): return [{"kind": "item", "content": {"title": "add fixed.txt", "done": ["fixed.txt is there"]}}]
        service.ask(self.home, "example", "plan", "add the file", "the-owner"); run.cycle(self.home, {"plain": plans}, only=("example", "plan"))
        (plan,) = [one["id"] for one in self.state_items() if one["job"] == "plan"]
        self.tried(); self.once_more(plan); brief, inputs = self.tried()
        self.assertEqual([one["id"] for one in inputs][::2], ["earlier", "done"]); self.assertEqual(len(inputs), 3); self.assertTrue(brief.endswith(run.FINISH)); self.assertIn(CAUSE, brief)

    def test_words_said_on_this_computer_go_to_no_engine_outside_it(self):
        self.may_leave(); plan = self.first(); self.outside()
        brief, inputs = self.tried("OUTSIDE WORDS"); self.assertIn(CAUSE, brief); self.assertNotIn("under the id earlier", brief)
        self.assertEqual(self.earlier(inputs), []); self.assertNotIn("SECRET", brief + str(inputs))
        self.once_more(plan); self.assertEqual(self.earlier(self.tried("OUTSIDE WORDS")[1]), ["OUTSIDE WORDS"])   # its own words come back to it
    def test_words_of_an_engine_outside_go_to_no_other_model_or_engine_outside(self):
        self.may_leave(); self.outside(); plan = self.first()
        self.outside(model="two"); brief, inputs = self.tried(); self.assertIn(CAUSE, brief); self.assertEqual(self.earlier(inputs), [])
        self.once_more(plan); self.outside(name="other", model="two")
        run.cycle(self.home, {"other": self.says()}, only=("example", "build")); self.assertEqual(len(self.told), 3)
        brief, inputs = self.told[-1]; self.assertIn(CAUSE, brief); self.assertEqual(self.earlier(inputs), [])
    def test_another_program_under_the_same_name_is_handed_no_words(self):
        self.may_leave(); self.outside(); path = self.home.config / "host.toml"; path.write_text(path.read_text().replace(', "--model", "one"', "")); plan = self.first()
        self.assertEqual(self.earlier(self.tried()[1]), [WORDS])   # the same one, though its command names no model
        self.once_more(plan); path.write_text(path.read_text().replace('command = ["true"]\n', 'command = ["true", "--other"]\n').replace('command = ["true"]', 'command = ["true", "--other"]'))
        self.assertIn("--other", path.read_text()); brief, inputs = self.tried(); self.assertIn(CAUSE, brief); self.assertNotIn("under the id earlier", brief); self.assertEqual(self.earlier(inputs), [])
    def test_the_words_and_who_said_them_are_kept_together_or_not_at_all(self):
        self.may_leave(); self.outside(); self.first(); (self.home.config / "host.toml").write_text(test_flow.HOST); real = state.State.say
        def say(st, about, what):
            if about.startswith("nothing/"): raise KeyboardInterrupt   # as if ended right there
            return real(st, about, what)
        with unittest.mock.patch.object(state.State, "say", say), self.assertRaises(KeyboardInterrupt): self.build(self.says("NEAR WORDS"))
        self.assertEqual([one["said"] for one in self.record(lambda st: st.nothings("example", "build", -1))], [WORDS])
    def test_with_a_long_plan_the_words_are_still_handed_over(self):
        def plans(app, job, brief, inputs): return [{"kind": "item", "content": {"title": "add fixed.txt", "spec": "long " * 3000}}]
        service.ask(self.home, "example", "plan", "add the file", "the-owner"); run.cycle(self.home, {"plain": plans}, only=("example", "plan"))
        (plan,) = [one["id"] for one in self.state_items() if one["job"] == "plan"]
        self.tried(); self.once_more(plan); self.assertIn(WORDS, json.dumps({"inputs": self.tried()[1]})[:engines.ROOM])   # an engine is handed the start of it
    def test_words_of_an_engine_outside_go_to_one_on_this_computer(self):
        self.may_leave(); self.outside(); self.first(); (self.home.config / "host.toml").write_text(test_flow.HOST)
        self.assertEqual(self.earlier(self.tried()[1]), [WORDS])

    def test_after_two_attempts_only_the_newer_is_told(self):
        self.settings('"echo all good"', '"test ! -f broken.txt"'); plan = self.first()
        def breaks(app, job, brief, inputs, folder): (pathlib.Path(folder) / "broken.txt").write_text("x"); return "THE NEWER WORDS"
        self.build(breaks); self.assertIsNone(self.kept(plan)); self.once_more(plan); brief, inputs = self.tried()
        self.assertIn("What Nyx measured then: its change was not taken: it breaks tests that pass without it.", brief); self.assertNotIn(CAUSE, brief)
        self.assertEqual(self.earlier(inputs), ["THE NEWER WORDS"])
    def test_an_attempt_that_fails_leaves_the_cause_for_the_one_after_it(self):
        plan, asked = self.first(), []
        def fails(app, job, brief, inputs, folder): asked.append(brief); raise engines.Failed("it gave up")
        self.build(fails); self.assertTrue(asked); self.assertIn(CAUSE, asked[0]); self.assertTrue(self.kept(plan))
        self.record(lambda st: st.db.execute("delete from ran"))   # no wait after the failure
        brief, inputs = self.tried(); self.assertIn(CAUSE, brief); self.assertEqual(self.earlier(inputs), [WORDS])
    def test_what_is_no_longer_kept_is_not_told(self):
        plan = self.first(); self.record(lambda st: st.forget(9e12))
        brief, inputs = self.tried(); self.assertIn(CAUSE, brief); self.assertNotIn("under the id earlier", brief); self.assertEqual(len(inputs), 1)
        self.once_more(plan); self.record(lambda st: st.unsay(f"earlier/build/{plan}"))
        brief, inputs = self.tried(); self.assertNotIn(BEFORE, brief); self.assertEqual(len(inputs), 1)
    def test_a_record_that_names_no_engine_gives_the_words_on_this_computer_alone(self):
        self.may_leave(); plan = self.first(); short = json.dumps(json.loads(self.kept(plan))[:3])
        self.record(lambda st: st.say(f"earlier/build/{plan}", short)); brief, inputs = self.tried(); self.assertIn(CAUSE, brief); self.assertEqual(self.earlier(inputs), [WORDS])
        self.once_more(plan); self.record(lambda st: st.say(f"earlier/build/{plan}", short)); self.outside()
        brief, inputs = self.tried(); self.assertIn(CAUSE, brief); self.assertEqual(self.earlier(inputs), [])
    def test_another_jobs_attempt_is_not_told_as_its_own(self):
        plan = self.first(); other = json.dumps(["other", *json.loads(self.kept(plan))[1:]]); self.record(lambda st: st.say(f"earlier/build/{plan}", other))
        brief, inputs = self.tried(); self.assertNotIn(BEFORE, brief); self.assertEqual(len(inputs), 1)
    def test_another_job_that_came_to_nothing_in_between_takes_nothing_away(self):
        plan = self.first(); self.record(lambda st: st.say(f"nothing/{plan}", json.dumps(["other", "it did something else", 1.0, "", True])))
        brief, inputs = self.tried(); self.assertIn(CAUSE, brief); self.assertNotIn("something else", brief); self.assertEqual(self.earlier(inputs), [WORDS])
    def test_a_record_of_the_job_and_the_cause_alone_is_read(self):
        plan = self.first(); self.record(lambda st: st.say(f"earlier/build/{plan}", json.dumps(json.loads(self.kept(plan))[:2])))
        brief, inputs = self.tried(); self.assertIn(CAUSE, brief); self.assertEqual(self.earlier(inputs), [WORDS])
    def test_a_stop_in_between_loses_nothing(self):
        plan = self.first(); service.stop(self.home, "the-owner"); self.build(self.says()); self.assertEqual(len(self.told), 1); self.assertTrue(self.kept(plan))
        service.resume(self.home, "the-owner"); self.assertIn(CAUSE, self.tried()[0])
    def test_once_a_pull_request_is_made_the_cause_is_gone(self):
        plan = self.first(); self.assertTrue(self.kept(plan)); self.build(); self.assertEqual(len(self.pulls()), 1); self.assertIsNone(self.kept(plan))


if __name__ == "__main__":
    unittest.main()
