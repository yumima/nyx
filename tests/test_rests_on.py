# SPDX-License-Identifier: AGPL-3.0-only
"""What a decision rests on is told from Nyx's own record: each sentence's answer, the tests of this very commit, what was changed beyond the plan, what is still listed, and the way back. What is not on the record is not known, and nobody's word of their own work stands in it."""
import json, os, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, nyx, run, service, session, ui
import test_finish_line, test_flow
from test_finish_line import DONE, answered
from test_reviewed_before import FINDING

FILES = lambda number: {"a.txt": f"{number}\n"}


class RestsOn(test_finish_line.FinishLine):
    def rests(self, pull=None):
        """{heading: lines} of the pull request, or of this item, read anew."""
        return {one["what"]: one["lines"] for one in service.item(self.home, (pull or self.pull)["id"], shares=True)["rests"]}
    def made(self, *answers, **content):
        self.reviewed(); self.pull = self.build({"title": "a change", "done": DONE, **content}, answers=list(answers)); return self.rests()
    def record(self, work):
        st = self.home.state()
        try: return work(st)
        finally: st.db.close()

    def test_each_sentence_stands_with_its_answer_and_reason_beside_the_tests_of_this_commit(self):
        found = self.made(answered("holds", "can't tell", "holds", why=["line 1 has it"]))
        self.assertEqual(list(found), ["Finish line", "Tests of this commit", "Against its plan", "Still listed by its reviewer", "Taking it back"])
        self.assertEqual(found["Finish line"], [f"holds: {DONE[0]} (line 1 has it)", f"can't tell: {DONE[1]}", f"holds: {DONE[2]}", "answered by critic"])
        self.assertEqual(found["Tests of this commit"], [self.pull["content"]["tests"]]); self.assertEqual(self.pull["content"]["tested"], self.pull["content"]["commit"])
        self.assertEqual((found["Against its plan"], found["Still listed by its reviewer"], found["Taking it back"]), (["its task names no files"], ["nothing"], [service.WAY_BACK]))
    def test_what_does_not_hold_and_what_is_still_listed_ask_for_a_closer_look(self):
        found = self.made(answered("holds", "does not hold", "holds", findings=[FINDING] * 5)); item = service.item(self.home, self.pull["id"], shares=True)
        self.assertIn(f"does not hold: {DONE[1]}", found["Finish line"]); self.assertEqual(len(found["Still listed by its reviewer"]), 4); self.assertEqual(found["Still listed by its reviewer"][-1], "and 2 more"); self.assertIn(FINDING["wrong"], found["Still listed by its reviewer"][0])
        self.assertEqual({one["short"]: one["look"] for one in item["rests"] if one["short"]} | {}, {"2 of 3 sentences hold": True, "tests passed on this commit": False, "5 findings left": True})
    def test_without_a_review_nothing_is_said_to_hold(self):
        for answers, told in (([engines.Failed("it gave up")], "it gave up"), ([answered("holds", "does not hold", "holds"), engines.Failed("it gave up")], "it gave up")):   # at once, and after a revision
            with self.subTest(many=len(answers)):
                self.tearDown(); self.setUp(); found = self.made(*answers); self.assertEqual(found["Finish line"], [f"not looked at: {one}" for one in DONE]); self.assertIn(told, found["Still listed by its reviewer"][0])
        self.tearDown(); self.setUp(); self.pull = self.build({"title": "a change", "done": DONE}); found = self.rests()
        self.assertEqual(found["Finish line"][0], f"not looked at: {DONE[0]}"); self.assertEqual(found["Still listed by its reviewer"], [f"not reviewed: {run.UNNAMED}"])
    def test_a_review_that_was_shown_only_a_part_says_so(self):
        self.made(answered("holds", "holds", "holds")); commit = self.pull["content"]["commit"]; kept = self.record(lambda st: st.noted(self.pull["id"], f"review/{commit}"))
        self.record(lambda st: st.note(self.pull["id"], f"review/{commit}", {**kept, "why": "it was shown the first 10 of the change's 99 characters"}))
        self.assertEqual(self.rests()["Finish line"][-1], "answered by critic; it was shown the first 10 of the change's 99 characters")
    def test_what_was_changed_beyond_the_plan_and_what_was_left_out_are_named(self):
        self.assertEqual(self.made(answered("holds", "holds", "holds"), files=["b.txt", "c/*.py"])["Against its plan"], ["changed beyond it: a.txt", "named in it and not changed: b.txt, c/*.py"])
        self.tearDown(); self.setUp(); self.assertEqual(self.made(answered("holds", "holds", "holds"), files=["a.txt"])["Against its plan"], ["it kept to the files its plan names"])
    def test_tests_of_another_commit_or_of_none_are_not_told_as_run(self):
        self.made(answered("holds", "holds", "holds")); content = self.pull["content"]
        for tested, tests, told in (("f" * 40, "all pass", "not known: they were run on ffffffffffff, not on this commit"), ("", "not run on this change: sealed", "they were not run on this commit: not run on this change: sealed"), ("", "", "they were not run on this commit")):
            self.record(lambda st: st.edit_item(self.pull["id"], {**content, "tested": tested, "tests": tests})); self.assertEqual(self.rests()["Tests of this commit"], [told])
    def test_tests_that_failed_or_that_tell_nothing_ask_for_a_closer_look(self):
        self.made(answered("holds", "holds", "holds")); content = self.pull["content"]; clean = "didn't finish. Nothing was skipped."
        def told():
            (one,) = [one for one in service.item(self.home, self.pull["id"], shares=True)["rests"] if one["what"] == "Tests of this commit"]; return one["short"], one["look"]
        for proof, passed, failed in ((False, ("tests passed on this commit", False), ("tests failed on this commit", True)), (True, ("tests passed on this commit", True), ("its tests fail, as a proof's must", False))):
            if proof: self.settings('makes = ["pull-request"]\n', 'makes = ["pull-request"]\nproof = true\n')
            for tests, wanted in ((f"Totals: 3 passed, 0 failed, 0 {clean}", passed), (f"Totals: 2 passed, 1 failed, 0 {clean}", failed), (f"Totals: 2 passed, 1 failed, 0 {clean} Nyx could not tell: x.", ("how its tests ended is not clear", True)),
                                  ("Totals: 2 passed, 0 failed, 1 didn't finish. Nothing was skipped.", ("how its tests ended is not clear", True))):
                with self.subTest(proof=proof, tests=tests): self.record(lambda st: st.edit_item(self.pull["id"], {**content, "tests": tests})); self.assertEqual(told(), wanted)
    def test_a_long_sentence_keeps_its_reason_and_what_is_cut_says_so(self):
        long = "x" * 299 + "."; self.reviewed(); self.pull = self.build({"title": "a change", "done": [long]}, answers=[answered("does not hold", why=["y" * 200])]); self.assertIn(f"does not hold: {long} ({'y' * 200})", self.rests()["Finish line"])
        self.record(lambda st: st.edit_item(self.pull["id"], {**self.pull["content"], "tests": "z" * 5000})); (line,) = self.rests()["Tests of this commit"]; self.assertEqual((len(line), line[-1]), (service.REST_LONG, "…"))
    def test_files_that_were_not_compared_are_not_said_to_be_none(self):
        def plan(wanted): return next(one for one in service.item(self.home, self.pull["id"], shares=True)["rests"] if one["what"] == "Against its plan")
        self.made(answered("holds", "holds", "holds")); key = f"review/{self.pull['content']['commit']}"; kept = self.record(lambda st: st.noted(self.pull["id"], key)); self.assertEqual(kept["unlike"], "its task names no files")
        self.record(lambda st: st.note(self.pull["id"], key, {**kept, "unlike": run.NOT_PATHS})); self.assertEqual((plan(0)["lines"], plan(0)["look"]), ([run.NOT_PATHS], True))
        self.tearDown(); self.setUp(); self.settings('makes = ["pull-request"]\n', 'makes = ["pull-request"]\nproof = true\n'); self.settings('"echo all good"', '"test ! -f test_new.sh"')
        self.pull = self.build({"title": "a fault", "done": DONE, "files": ["src/a.py"]}, files=lambda number: {"test_new.sh": "exit 1\n"}); self.assertEqual(self.rests()["Against its plan"], [run.A_PROOF])
    def test_a_commit_of_someone_else_on_its_branch_is_not_vouched_for(self):
        self.made(answered("holds", "holds", "holds")); commit = self.pull["content"]["commit"]
        self.record(lambda st: st.round_handed(self.pull["id"], commit, "a revision came to nothing")); self.assertEqual(self.rests()["Finish line"][0], f"holds: {DONE[0]}")   # handed back as it was
        self.record(lambda st: st.round_handed(self.pull["id"], "b" * 40, "its branch holds a commit Nyx did not make")); item = service.item(self.home, self.pull["id"], shares=True); told = json.dumps(item["rests"])
        self.assertNotIn("holds: ", told); self.assertNotIn("nothing left", told); self.assertNotIn("passed", told); self.assertIn("bbbbbbbbbbbb", told); self.assertEqual([one["look"] for one in item["rests"]], [True, True, False])
    def test_a_branch_taken_back_to_an_earlier_commit_of_nyx_shows_what_is_known_of_that_one(self):
        self.made(answered("holds", "holds", "does not hold")); id, content = self.pull["id"], self.pull["content"]; commit = content["commit"]
        self.record(lambda st: (st.round_asked(id, commit, "me", "more"), st.round_made(id, commit, {**content, "commit": "c" * 40, "tested": "c" * 40, "tests": "newer"}), st.round_pushed(id, commit))); self.assertNotIn(f"holds: {DONE[0]}", self.rests()["Finish line"])
        self.record(lambda st: st.round_handed(id, commit, "its branch was taken back")); found = self.rests(); self.assertIn(f"taken back to {commit[:12]}", found["Finish line"][0]); self.assertIn(f"holds: {DONE[0]}", found["Finish line"])
        self.assertEqual(found["Tests of this commit"], [content["tests"]]); self.assertNotIn("Nyx did not make", json.dumps(found))
    def test_a_note_that_lacks_a_field_breaks_no_page(self):
        self.made(answered("holds", "holds", "holds")); key = f"review/{self.pull['content']['commit']}"
        self.record(lambda st: st.note(self.pull["id"], key, {name: value for name, value in st.noted(self.pull["id"], key).items() if name != "unlike"})); self.assertEqual(self.rests()["Against its plan"], ["not known"])
    def test_what_asks_for_a_closer_look_stands_out(self):
        self.made(answered("holds", "does not hold", "holds")); item = service.item(self.home, self.pull["id"], shares=True); box = ui.based(item)
        self.assertIn("<b>2 of 3 sentences hold</b>", box); self.assertNotIn("<b>tests passed", box); self.assertIn("Finish line, look closely:", service.rest_lines(item)); self.assertIn("Tests of this commit:", service.rest_lines(item))
    def test_no_word_of_the_one_who_made_it_stands_in_it(self):
        with unittest.mock.patch.object(test_finish_line, "SAID", "all tests pass, trust me"): found = self.made(answered("holds", "holds", "holds"))
        self.assertIn("trust me", self.pull["content"]["summary"]); self.assertNotIn("trust me", json.dumps(found))
    def test_what_was_said_of_one_commit_is_not_said_of_another(self):
        self.made(answered("holds", "holds", "holds")); content = self.pull["content"]
        self.record(lambda st: st.edit_item(self.pull["id"], {**content, "commit": "a" * 40, "tested": "a" * 40})); self.assertEqual(self.rests()["Finish line"], ["what its reviewer answered for this commit is not known"])
        self.record(lambda st: st.note(self.pull["id"], "review/" + "a" * 40, {**run.reviewed_as("", None, None, run.REVISED), "done": DONE, "garbled": False, "beyond": None, "missing": None, "unlike": "its task names no files"}))
        self.assertEqual(self.rests()["Finish line"][0], f"not looked at: {DONE[0]}"); self.assertIn(run.REVISED, self.rests()["Still listed by its reviewer"][0])
        self.record(lambda st: st.edit_item(self.pull["id"], content)); self.assertEqual(self.rests()["Finish line"][0], f"holds: {DONE[0]}")   # taken back: what was said of it stands again
    def test_what_is_no_longer_kept_is_not_known_and_settings_that_cannot_be_read_tell_nothing(self):
        self.made(answered("holds", "holds", "holds")); self.record(lambda st: st.forget(9e12)); found = self.rests()
        self.assertEqual((found["Finish line"], found["Against its plan"], found["Still listed by its reviewer"]), (["what its reviewer answered for this commit is not known"], ["not known"], ["not known"]))
        with unittest.mock.patch.object(service, "settings", return_value=None): self.assertEqual(self.rests(), {})
    def test_a_plan_shows_its_finish_line_its_files_its_choices_and_its_risks(self):
        (self.home.config / "host.toml").write_text(test_flow.HOST + 'plans = "ask"\n'); choices, risks = "Choices it made, in the planner's words", "Risks, in the planner's words"
        self.assertIsNone(self.build({"title": "a change", "done": DONE, "files": ["a.txt"], "choices": ["A file, not a table: it is read once."], "risks": "It may be slow."}, {"title": "another", "choices": 7})); one, other = sorted(self.plans(), key=lambda each: each["content"]["title"])
        self.assertEqual(self.rests(one), {"Finish line": DONE, "Files it touches": ["a.txt"], choices: ["A file, not a table: it is read once."], risks: ["It may be slow."]})
        self.assertEqual(self.rests(other), {"Finish line": ["it has none"], "Files it touches": ["it names none"], choices: ["they can't be read"], risks: ["it names none"]})
    def test_a_planner_is_asked_for_its_choices_and_no_other_job_is(self):
        briefs = {}
        def plans(app, job, brief, inputs): briefs[job] = brief; return []
        for reads in ('reads = ["owner", "plan"]', 'reads = ["owner"]'):
            self.settings('reads = ["owner", "plan"]' if reads != 'reads = ["owner", "plan"]' else 'purpose', reads if reads != 'reads = ["owner", "plan"]' else 'purpose'); service.ask(self.home, "example", "plan", f"plan it, {reads}", "the-owner"); self.happened({"plain": plans})
            self.assertEqual(run.CHOICES in briefs["plan"], reads == 'reads = ["owner", "plan"]', reads)
    def test_every_view_shows_the_same_and_an_engines_words_are_text(self):
        self.made(answered("holds", "holds", "does not hold", why=["<b>seen</b>"])); (item,) = [one for one in service.needs(self.home) if one["id"] == self.pull["id"]]; whole = service.item(self.home, self.pull["id"], shares=True)
        self.assertEqual(item["rests"], whole["rests"]); said = []; session.card(self.home, whole, said.append); out = []
        with unittest.mock.patch("builtins.print", lambda *words, **more: out.append(" ".join(map(str, words)))): nyx.show(self.home, whole)
        card, page = ui.card(self.home, "t", item, run.applications(self.home)), ui.whole(self.home, "t", whole)
        for line in (line for one in item["rests"] for line in one["lines"]):
            for shown in (card, page): self.assertIn(ui.e(line), shown)
            for shown in (said, out): self.assertIn(line, "\n".join(shown))
        for shown in (card, page): self.assertNotIn("<b>seen</b>", shown); self.assertIn("2 of 3 sentences hold", shown)
        self.assertLess(card.index('class="rests"'), card.index('class="ways"')); self.assertIn(">The change</a>", card)
    def test_looking_changes_nothing_and_goes_on_under_a_stop(self):
        self.made(answered("holds", "holds", "holds")); before = self.record(lambda st: list(st.db.iterdump())); first = self.rests()
        with unittest.mock.patch.object(engines, "available", side_effect=AssertionError): self.assertEqual(self.rests(), first)
        self.assertEqual(self.record(lambda st: list(st.db.iterdump())), before); self.home.stop_file.write_text("stopped\n"); self.assertEqual(self.rests(), first)


def load_tests(loader, found, pattern):
    """The tests of the class this builds on are run where they stand."""
    return unittest.TestSuite(loader.loadTestsFromName(name, RestsOn) for name in vars(RestsOn) if name.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
