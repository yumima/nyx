# SPDX-License-Identifier: AGPL-3.0-only
"""A planner that is asked again is told what became of its latest items of which nothing was merged, in Nyx's own words."""
import json, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, run, service
import test_again

Base = type("Base", (test_again.Base,), {name: value for name, value in vars(test_again.Again).items() if not name.startswith("test_")})
NOTHING = "build took it up and no change came of it: it changed no file"


def silent(app, job, brief, inputs, folder): return "SECRET"


class PlansBefore(Base):
    def setUp(self):
        Base.setUp(self); self.count = 0
    def record(self, do):
        st = self.home.state()
        try: return do(st)
        finally: st.db.close()
    def asks(self, *titles, job="plan"):
        """Ask the job something new, which it answers with items of these titles: the (brief, inputs) its engine was given."""
        told = []; self.count += 1
        def plans(app, job, brief, inputs): told.append((brief, inputs)); return [{"kind": "item", "content": {"title": title}} for title in titles]
        self.assertEqual(service.ask(self.home, "example", job, f"asking number {self.count}", "the-owner")["result"], "asked")
        run.cycle(self.home, {"plain": plans}, only=("example", job)); (one,) = told; return one
    def lines(self, given):
        """What the planner was told of its earlier items, line by line."""
        brief, inputs = given; found = [one["text"] for one in inputs if one["id"] == "earlier"]
        self.assertEqual(run.PLANNED in brief, bool(found)); return found[0].splitlines() if found else []
    def told(self): return self.lines(self.asks())
    def failed(self):
        (plan,) = self.planned(); self.build(silent); return plan
    def line(self, plan, why, title='"add fixed.txt"'): return f"- item {plan[:8]}, {title}: {why}"
    def pulled(self):
        """A plan and the pull request that was made of it, which waits for the authority."""
        (plan,) = self.planned(); self.build(); (pull,) = self.pulls(); self.assertEqual(pull["status"], "held"); return plan, pull["id"]

    def test_with_no_earlier_plan_the_planner_is_given_the_asking_alone(self):
        brief, inputs = self.asks(); self.assertEqual(len(inputs), 1); self.assertNotIn(run.PLANNED, brief)
    def test_a_plan_of_which_no_change_came_is_told_as_data(self):
        plan = self.failed(); brief, inputs = self.asks()
        self.assertEqual(inputs[1:], [{"id": "earlier", "text": self.line(plan, NOTHING)}]); self.assertTrue(brief.endswith(run.PLANNED))
        self.assertNotIn("add fixed.txt", brief); self.assertNotIn("SECRET", brief + str(inputs))
    def test_one_asked_for_again_is_told_of_once_it_ended_and_says_that_it_was_withdrawn(self):
        plan = self.failed(); self.assertEqual(self.again(plan)["result"], "done"); self.assertEqual(self.told(), [])
        self.build(silent); self.assertEqual(self.told(), [self.line(plan, NOTHING)])
        self.assertEqual(self.no(plan)["result"], "rejected"); self.assertIsNone(self.entry(plan)); ended = [self.line(plan, NOTHING + "; it was withdrawn then")]; self.assertEqual(self.told(), ended)
        self.assertEqual(self.no(plan)["result"], "refused"); self.assertEqual(self.told(), ended)
    def test_one_withdrawn_before_its_second_build_keeps_the_cause_of_the_first(self):
        plan = self.failed(); self.again(plan); self.assertEqual(self.no(plan)["result"], "rejected"); self.assertEqual(self.told(), [self.line(plan, NOTHING + "; it was withdrawn then")])
    def test_one_withdrawn_before_any_job_took_it_up_is_not_told_of(self):
        (plan,) = self.planned(); self.assertEqual(self.no(plan)["result"], "rejected"); self.assertEqual(self.told(), [])

    def test_a_pull_request_is_told_of_once_it_ended_without_a_merge_and_names_nobody(self):
        plan, pull = self.pulled(); self.assertEqual(self.told(), [])
        self.record(lambda st: st.set_item(pull, run.WAITING, "waits")); self.assertEqual(self.told(), [])
        self.assertEqual(service.reject(self.home, pull, "the-owner")["result"], "rejected")
        given = self.asks(); self.assertEqual(self.lines(given), [self.line(plan, "a person said no to its pull request")]); self.assertNotIn("the-owner", str(given[1]))
        self.record(lambda st: st.set_item(pull, run.REJECTED, run.CLOSED)); closed = "its pull request was closed at the code host without a merge"; self.assertEqual(self.told(), [self.line(plan, closed)])
        self.record(lambda st: (st.round_asked(pull, "abc", "a-reviewer", "their words"), st.round_handed(pull, "abc", "its branch holds a commit Nyx did not make")))
        self.assertEqual(self.told(), [self.line(plan, closed + "; Nyx had handed it back: its branch holds a commit Nyx did not make")])
    def test_what_an_engine_ended_with_is_left_out(self):
        plan, pull = self.pulled(); self.record(lambda st: (st.set_item(pull, run.REJECTED, run.CLOSED), st.round_handed(pull, "abc", f"{run.NOWHERE}: SECRET")))
        self.assertTrue(self.told()[0].endswith("; Nyx had handed it back: a revision got nowhere 3 times in a row"))
    def test_a_plan_that_was_set_aside_is_told_of_without_the_engines_words(self):
        (plan,) = self.planned()
        def fails(app, job, brief, inputs, folder): raise engines.Failed("SECRET")
        for _ in range(run.IN_A_ROW): self.record(lambda st: st.db.execute("delete from ran")); self.build(fails)
        self.assertIn("SECRET", self.entry(plan)["need"]["ask"]); (line,) = self.told(); self.assertNotIn("SECRET", line); self.assertIn("its engine failed on it 3 times in a row", line)

    def test_one_that_was_planned_anew_is_left_out_whatever_became_of_it(self):
        first = self.failed(); self.no(first); self.assertEqual(len(self.told()), 1); self.asks("add  fixed.txt")
        self.assertEqual(self.told(), [])   # planned anew, and not yet built
        self.build(); (pull,) = self.pulls(); self.assertNotEqual(pull["content"]["for"], first); self.record(lambda st: st.set_item(pull["id"], run.DONE, "merged")); self.assertEqual(self.told(), [])
    def before(self, runs="local", maker="outside", **settings):
        """What a planner whose engine runs there is told of its items, made by an engine that runs there; `maker` None: one that host.toml no longer lists."""
        host = {"engines": {"asked": {"runs": runs}, **({"maker": {"runs": maker}} if maker else {})}}
        return self.record(lambda st: (st.db.execute("update makers set engine = 'maker'"), run.plans_before(self.home, st, run.applications(self.home)["example"].config | settings, "plan", host, "asked"))[1])
    def test_a_title_goes_only_to_an_engine_that_may_know_it(self):
        plan = self.failed(); hidden, shown = [self.line(plan, NOTHING, "whose title is not told here")], [self.line(plan, NOTHING)]
        def marked(marks): self.record(lambda st: st.db.execute("update items set marks = ? where id = ?", (marks, plan)))
        public, private, lets = {"visibility": "public"}, {"visibility": "private", "data": {}}, {"visibility": "private", "data": {"business_data_may_leave": True}}
        marked(""); self.assertEqual(self.before(**public), shown); self.assertEqual(self.before("outside", **public), shown)
        for maker in ("local", None): self.assertEqual(self.before("outside", maker, **public), hidden); self.assertEqual(self.before("local", maker, **public), shown)   # made where the owner's notes are told, or where is not known
        marked("P"); self.assertEqual(self.before(**private), shown); self.assertEqual(self.before("outside", **private), hidden); self.assertEqual(self.before("outside", **lets), shown); self.assertEqual(self.before(**public), hidden)   # there what the job makes now would lose the mark
        for marks in ("U", "PU"): marked(marks); self.assertEqual(self.before(**private), hidden); self.assertEqual(self.before("outside", **lets), hidden)
        marked(""); self.record(lambda st: st.db.execute("insert into edited (id) values (?)", (plan,))); self.assertEqual(self.before("outside", **public), hidden); self.assertEqual(self.before(**public), shown)   # the owner's own words
    def test_one_that_another_job_has_yet_to_take_up_has_not_ended(self):
        plan = self.failed()
        for word, told in (("to come", []), ("at work", []), ("nothing", [self.line(plan, NOTHING)])):
            with unittest.mock.patch.object(service, "taker", lambda *given: (word, "build", "")): self.assertEqual(self.before(), told)
    def test_one_found_again_and_kept_as_the_item_it_was_is_told_by_what_came_last(self):
        plan, pull = self.pulled(); self.record(lambda st: st.set_item(pull, run.REJECTED, run.CLOSED)); self.assertIn("its pull request was closed", self.before()[0])
        self.record(lambda st: st.found("example", "plan", st.db.execute("select key from same where item = ?", (plan,)).fetchone()[0], plan, "a later run")); self.assertEqual(self.before(), [])   # planned anew, and not yet built
        self.record(lambda st: st.say(f"nothing/{plan}", json.dumps(["build", "it changed no file", time.time()])))
        for word, told in (("nothing", [self.line(plan, NOTHING)]), ("became", [])):   # and what came of it then; the second where another job than the one whose pull request was closed made nothing of it, and it isn't known whether the first is at it again
            with unittest.mock.patch.object(service, "taker", lambda *given: (word, "build", "")): self.assertEqual(self.before(), told)
        self.record(lambda st: service.keep_cause(st, plan)); self.assertEqual(self.before(), [])   # to be built again
    def test_a_finding_that_still_stands_after_nothing_came_of_it_is_told_of(self):
        plan = self.failed(); self.record(lambda st: st.found("example", "plan", st.db.execute("select key from same where item = ?", (plan,)).fetchone()[0], plan, "a later run")); self.assertEqual(self.before(), [self.line(plan, NOTHING)])
    def test_five_are_told_of_the_newest_first(self):
        titles = [f"plan {number}" for number in range(7)]
        for title in titles: self.asks(title)
        self.build(silent); told = self.told(); self.assertEqual([line.split('"')[1] for line in told], titles[:1:-1])
    def test_what_is_too_old_or_no_longer_kept_is_not_told(self):
        plan = self.failed(); kept = self.record(lambda st: st.said_of(f"nothing/{plan}")); job, cause, at, *more = json.loads(kept)
        self.record(lambda st: st.say(f"nothing/{plan}", json.dumps([job, cause, time.time() - (run.KEEP_DAYS + 1) * 86400, *more]))); self.assertEqual(self.told(), [])
        self.record(lambda st: (st.say(f"nothing/{plan}", kept), st.db.execute("update items set content = ? where id = ?", (json.dumps({"forgotten": True}), plan))))
        self.assertEqual(self.told(), [self.line(plan, NOTHING, "whose title is not kept")])
        self.record(lambda st: st.unsay(f"nothing/{plan}")); self.assertEqual(self.told(), [])

    def test_a_program_that_dies_after_the_answer_was_saved_asks_nothing_again(self):
        self.failed(); asked, real = [], run.propose
        def plans(app, job, brief, inputs): asked.append(inputs); return [{"kind": "item", "content": {"title": "another way"}}]
        service.ask(self.home, "example", "plan", "another way", "the-owner")
        def dies(*given, **named): raise KeyboardInterrupt
        with unittest.mock.patch.object(run, "propose", dies), self.assertRaises(KeyboardInterrupt): run.cycle(self.home, {"plain": plans}, only=("example", "plan"))
        self.assertIs(run.propose, real); self.record(lambda st: st.db.execute("delete from ran")); run.cycle(self.home, {"plain": plans}, only=("example", "plan"))
        self.assertEqual(len(asked), 1); self.assertEqual(len(asked[0]), 2); self.assertIn("another way", [one["content"].get("title") for one in self.state_items()])
    def test_under_a_stop_nothing_is_asked_and_nothing_is_lost(self):
        plan, asked = self.failed(), []
        def plans(app, job, brief, inputs): asked.append((brief, inputs)); return []
        service.ask(self.home, "example", "plan", "another way", "the-owner"); service.stop(self.home, "the-owner")
        run.cycle(self.home, {"plain": plans}, only=("example", "plan")); self.assertEqual(asked, [])
        service.resume(self.home, "the-owner"); run.cycle(self.home, {"plain": plans}, only=("example", "plan")); (given,) = asked; self.assertEqual(self.lines(given), [self.line(plan, NOTHING)])
    def test_a_builder_that_is_asked_itself_is_told_of_no_plans(self):
        self.failed(); self.settings('reads = ["plan"]', 'reads = ["plan", "owner"]'); told = []
        def builds(app, job, brief, inputs, folder): told.append((brief, inputs)); return "nothing"
        self.assertEqual(service.ask(self.home, "example", "build", "add it yourself", "the-owner")["result"], "asked"); self.build(builds)
        (given,) = told; self.assertEqual(self.lines(given), [])


if __name__ == "__main__":
    unittest.main()
