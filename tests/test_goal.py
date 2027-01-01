# SPDX-License-Identifier: AGPL-3.0-only
"""A goal is looked at once more when its tasks are over: reached only on evidence, what is missing planned by itself a few times, and then its owner asked."""
import json, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import goal, nyx, run, service, state, suggest, ui
import test_decide

HOLDS = {"parts": [{"part": "a faster search", "answer": "holds", "why": "search.py answers in 3 ms"}], "see": "Run the search.", "next": ""}
FAILS = {"parts": [{"part": "a faster search", "answer": "fails", "why": "nothing calls it"}], "see": "", "next": "Call the new search from the page."}


class Judge:
    room = 100000
    def __init__(self): self.says, self.asked, self.does = HOLDS, [], None
    def ask(self, system, turns, folder=None, **more):
        self.asked.append((system, json.loads(turns[0]["content"])["inputs"], folder)); (self.does or (lambda folder: None))(pathlib.Path(folder)); return self.says if isinstance(self.says, str) else json.dumps(self.says)


class Goal(test_decide.Decide):
    def setUp(self):
        super().setUp(); self.judge = Judge(); self.sealed()
        held = unittest.mock.patch.object(goal.engines, "available", lambda host, home: {"wise": self.judge}); held.start(); self.addCleanup(held.stop)
    def sealed(self):
        """The chief is a program that only reads, started in a room: the only kind that may look at a copy."""
        path = self.home.config / "host.toml"; path.write_text(path.read_text().replace('model = "m"\nurl = "http://127.0.0.1:9"', 'command = ["wise", "{task}"]\nsealed = true\nonly_reads = ["--read"]')); self.assertEqual(nyx.host_problems(nyx.tomllib.loads(path.read_text())), [])
    def asked(self, text="Make the search faster", id="g1"):
        self.record(lambda st: st.ask(id, "example", "plan", text, "the-owner")); return id
    def merged(self, ask="g1", plan="t1", status=run.DONE, marks=("P",), **more):
        """A task of this asking whose change was merged, as the record holds it."""
        key = state.action_id("example", "plan", "run", [f"owner/{ask}"]); commit = self.at()
        def keep(st):
            st.add_item(plan, "example", "plan", "item", {"title": f"task {plan}", "done": ["it is fast"]}, marks); st.set_item(plan, run.DONE, ""); st.note(key, f"made/{plan}", 1); st.saw("example", "plan", [f"owner/{ask}"]); st.saw("example", "fix", [f"plan/{plan}"])
            st.add_item(f"c-{plan}", "example", "fix", "pull-request", {"title": "x", "for": plan, "branch": f"nyx/fix-{plan}", "commit": commit, "tested": commit, "tests": "Totals: 1 passed, 0 failed, 0 didn't finish. Nothing was skipped.", **more}, marks); st.set_item(f"c-{plan}", status, "")
        self.record(keep)
    def check(self): return goal.look(self.home, "example")
    def kept(self, id="g1"): return self.record(lambda st: goal.kept(st, id))
    def piece(self): return next(one for one in ui.pieces(self.home, "example", service.needs(self.home)) if one.ask)

    def test_a_long_text_without_spaces_keeps_its_words(self):
        found = goal.parsed(json.dumps({"parts": [{"part": "地" * 300, "answer": goal.FAILS, "why": "图" * 900}], "see": "看" * 900, "next": ""})); self.assertEqual((len(found["parts"][0][0]), len(found["parts"][0][2]), len(found["see"])), (200, 400, 400))
    def test_a_long_answer_ends_behind_a_whole_word(self):
        part, _, why = goal.parsed(json.dumps({"parts": [{"part": "colours " * 60, "answer": "holds", "why": "seen " * 200}]}))["parts"][0]
        self.assertTrue(part.endswith("colours…") and why.endswith("seen…"), (part, why)); self.assertLessEqual(len(part), 200); self.assertLessEqual(len(why), 400)
    def test_a_goal_is_reached_only_where_every_part_holds_and_it_is_said_once(self):
        self.asked(); self.merged(); before = self.at(); self.check(); found = self.kept(); self.assertEqual((found["came"], found["tests"]["came"], found["commit"]), (goal.REACHED, "passed" if run.applications(self.home)["example"].config["tests"].get("on_commit") else "none", before))
        system, inputs, folder = self.judge.asked[0]; self.assertIn("Make the search faster", inputs[0]["text"]); self.assertIn("it is fast", inputs[1]["text"]); self.assertFalse(pathlib.Path(folder).exists()); self.check(); self.assertEqual(len(self.judge.asked), 1); self.assertEqual(self.at(), before)
        self.assertEqual((self.piece().group, self.piece().dot), ("done", "fine"))
    def test_it_is_not_looked_at_while_something_of_it_is_left_to_do(self):
        self.asked(); self.merged(status=run.HELD); self.assertEqual(self.check(), []); self.record(lambda st: st.set_item("c-t1", run.DONE, "")); self.plan("t2"); self.record(lambda st: st.note(state.action_id("example", "plan", "run", ["owner/g1"]), "made/t2", 1)); self.assertEqual(self.check(), [])
        self.record(lambda st: st.set_item("t2", run.DONE, "")); self.assertEqual(self.check(), []); self.record(lambda st: st.set_item("t2", run.REJECTED, "")); self.assertEqual(len(self.check()), 1)   # approved and not built yet is left to do; turned down is not
    def test_nothing_is_looked_at_without_a_chief_when_nyx_is_stopped_or_where_no_copy_may_be_read(self):
        self.asked(); self.merged(); self.host_is(""); self.assertEqual(self.check(), []); self.host_is(); self.assertIn("may not read", self.check()[0]); self.assertIsNone(self.kept())
        self.sealed(); service.stop(self.home, "the-owner"); self.assertEqual(self.check(), []); self.assertEqual(self.judge.asked, [])
    def test_a_goal_whose_check_a_stop_cut_short_is_checked_at_once_when_nyx_may_run_again(self):
        self.asked(); self.merged(); measured = goal.measured
        for app in (None, "example"):   # a stop of everything, and one of this application alone
            def stopped_meanwhile(*given): came = measured(*given); service.stop(self.home, "the-owner", app); return came
            with unittest.mock.patch.object(goal, "measured", stopped_meanwhile): self.assertIn("not checked yet: stopped", self.check()[0])
            self.assertEqual((self.judge.asked, self.kept(), self.record(lambda st: st.said_of("goal later/g1"))), ([], None, None)); self.assertFalse((self.home.data / "work" / "example" / "goal").exists()); service.resume(self.home, "the-owner", app)
        self.assertEqual(len(self.check()), 1); self.assertEqual((len(self.judge.asked), self.kept()["came"]), (1, goal.REACHED))
    def test_an_engine_that_fails_puts_a_goal_off_but_not_under_a_stop(self):
        self.asked(); self.merged(); put_off = lambda: self.record(lambda st: (st.said_of("goal later/g1"), st.said_of("goal why/g1")))
        def fails(folder): raise goal.engines.Failed("it broke off")
        for app in (None, "example"):   # a stop of everything, and one of this application alone
            def stopped_meanwhile(folder): service.stop(self.home, "the-owner", app); fails(folder)
            self.judge.does = stopped_meanwhile; self.assertIn("not checked yet: stopped", self.check()[0]); self.assertEqual((self.kept(), put_off()), (None, (None, None))); service.resume(self.home, "the-owner", app)
        self.judge.does = fails; self.assertIn("it broke off", self.check()[0]); self.assertGreater(float(put_off()[0]), time.time()); self.assertIn("it broke off", put_off()[1]); self.assertEqual(self.check(), []); self.assertEqual(len(self.judge.asked), 3)
    def test_what_is_missing_is_planned_by_itself_twice_and_then_the_owner_is_asked(self):
        self.asked(); self.merged(); self.judge.says = FAILS; id = "g1"
        for number in range(goal.ROUNDS):
            self.assertIn("is planned", self.check()[0]); new = self.kept(id)["goes on"]; ask = self.record(lambda st: st.asks(app="example")[0]); self.assertEqual((ask["id"], ask["job"], ask["who"]), (new, "plan", nyx.CHIEF)); self.assertIn("Call the new search", ask["text"]); self.assertIn("Make the search faster", ask["text"])
            self.assertEqual(self.piece().title, "Make the search faster"); self.merged(new, f"r{number}"); id = new   # one goal, one piece of work
        self.check(); self.assertEqual((self.kept(id)["came"], self.kept(id)["goes on"]), (goal.SHORT, "")); self.assertEqual(len(self.judge.asked), goal.ROUNDS + 1)
        self.assertEqual((self.piece().group, self.record(goal.open_ones)), ("needs", [("example", id)])); self.assertEqual(service.status(self.home)["goals"], ["example"])
        self.assertEqual(goal.answered(self.home, id, "", "someone")["result"], run.REFUSED); self.assertEqual(goal.answered(self.home, id, "Call it from the menu", "the-owner")["result"], "asked"); self.assertEqual(self.record(goal.open_ones), []); self.assertEqual(goal.answered(self.home, id, "again", "the-owner")["result"], run.REFUSED); self.assertEqual(self.piece().title, "Make the search faster")
    def test_a_goal_that_fell_short_can_be_left_as_it_is(self):
        self.asked(); self.merged(marks=("U",)); self.judge.says = FAILS; self.check(); self.assertEqual(self.kept()["goes on"], "")   # made from a stranger's text: nothing of it is asked for by itself
        self.assertEqual(goal.answered(self.home, "g1", " ", "the-owner")["result"], run.DONE); self.assertEqual(self.piece().group, "done")
    def test_a_part_that_can_not_be_told_or_tests_that_did_not_run_are_never_passed_over(self):
        part = lambda said: {"parts": [["x", said, ""]]}
        for tests, said, came in (("passed", "holds", goal.REACHED), ("none", "holds", goal.REACHED), ("unknown", "holds", goal.UNTOLD), ("passed", "unknown", goal.UNTOLD), ("failed", "holds", goal.SHORT), ("passed", "fails", goal.SHORT)): self.assertEqual(goal.came_to({"came": tests}, part(said)), came)
    def test_an_answer_that_can_not_be_used_is_never_a_yes_and_is_not_asked_for_without_end(self):
        for bad in ("yes, all good", "{}", '{"parts": []}', '{"parts": [{"part": "x", "answer": "yes"}]}', '{"parts": [{"part": "", "answer": "holds"}]}'): self.assertIsNone(goal.parsed(bad))
        self.asked(); self.merged(); self.judge.says = "all good"
        for _ in range(goal.TRIES): self.check(); self.record(lambda st: st.say("goal later/g1", "0"))
        self.check(); self.assertEqual((self.kept()["came"], len(self.judge.asked)), (goal.UNTOLD, goal.TRIES))
    def test_what_the_chief_changes_in_its_copy_is_thrown_away(self):
        self.asked(); self.merged(); before = self.at(); self.judge.does = lambda folder: (folder / "left.txt").write_text("x"); self.check(); self.assertEqual(self.at(), before); self.assertEqual(run.git(self.app, "status", "--porcelain"), ""); self.assertNotIn("work/example/goal", run.git(self.app, "worktree", "list"))
    def test_the_page_says_what_was_reached_and_asks_what_to_do_about_the_rest(self):
        self.asked(); self.merged(marks=("U",)); self.judge.says = FAILS; self.check(); one = self.piece(); shown = ui.worked(self.home, "k", one, None, service.needs(self.home))
        for words in ("Not reached yet", "a faster search", "nothing calls it", "Call the new search from the page.", "Go on", "Leave it as it is"): self.assertIn(words, shown)
        self.assertIn("Make the search faster", ui.needing(self.home, "k", []))


for name in [name for name in dir(Goal) if name.startswith("test") and name not in vars(Goal)]: setattr(Goal, name, None)   # those of the class it stands on run there
if __name__ == "__main__": unittest.main()
