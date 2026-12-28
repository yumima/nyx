# SPDX-License-Identifier: AGPL-3.0-only
"""A task may carry its finish line: the builder is told it last, the reviewer answers each sentence, and the pull request lists them."""
import contextlib, io, json, os, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, coder, engines, nyx, run, service
import test_flow
from test_reviewed_before import CRITIC, FINDING, WISE

SAID = "I only did what was asked"
DONE = ["The price is 12.", "When the answer is lost, it says \"unknown\".", "A stop leaves nothing behind."]
LINES = f"1. {DONE[0]}\n2. {DONE[1]}\n3. {DONE[2]}"


def answered(*answers, findings=(), why=()):
    """A review whose nth answer is about the nth sentence, with the nth of the reasons where there is one."""
    return [{"kind": "report", "content": {"findings": list(findings), "done": [{"number": number, "answer": one, **({"why": why[number - 1]} if len(why) >= number and why[number - 1] is not None else {})} for number, one in enumerate(answers, 1)]}}]


class FinishLine(test_flow.Fixture):
    settings, happened, asking, state_items = (vars(test_flow.Flow)[name] for name in ("settings", "happened", "asking", "state_items"))
    def setUp(self):
        test_flow.Flow.setUp(self); self.coded, self.given = [], []
        self.asking(); self.settings('"test -f fixed.txt", ', ""); self.settings('reads = ["owner"]\nmakes = ["pull-request"]', 'reads = ["owner", "plan"]\nmakes = ["pull-request"]')
    def reviewed(self):
        settings = self.app / ".nyx/app.toml"
        settings.write_text(settings.read_text().replace('reads = ["owner", "plan"]\nmakes = ["pull-request"]\n', 'reads = ["owner", "plan"]\nmakes = ["pull-request"]\nreviewed_by = "critic"\n') + CRITIC.replace('reads = ["fix"]', 'reads = ["build"]'))
        (self.app / ".nyx/jobs/critic.md").write_text("look closely\n"); (self.app / ".nyx/cases/critic.toml").write_text("")
        (self.home.config / "host.toml").write_text(test_flow.HOST + WISE); self.commit("a critic")
    def build(self, *contents, answers=(), files=lambda number: {"a.txt": f"{number}\n"}, between=None):
        """The pull request made for these items of one planner's answer, or None. The coder's nth call writes files(n); the reviewer answers by turn, the last answer again and again."""
        self.assertEqual(service.ask(self.home, "example", "plan", "plan it", "the-owner")["result"], "asked")
        def plans(app, job, brief, inputs): return [{"kind": "item", "content": content} for content in contents] if job == "plan" else []
        def builds(app, job, brief, inputs, folder):
            self.coded.append((brief, inputs))
            for name, text in files(len(self.coded)).items(): (pathlib.Path(folder) / name).write_text(text)
            return SAID
        def wise(app, job, brief, inputs):
            if job != "critic": return plans(app, job, brief, inputs)
            self.given.append((brief, inputs)); answer = answers[min(len(self.given), len(answers)) - 1]
            if isinstance(answer, Exception): raise answer
            return answer
        able = {"plain": plans, "coder": builds, "wise": wise}
        self.happened(able)
        if between: between()
        self.happened(able)
        return next((one for one in self.state_items() if one["kind"] == "pull-request"), None)
    def refusals(self): return [line["reason"] for line in service.log(self.home, limit=None) if line.get("job") == "plan" and line.get("result") == "refused"]
    def plans(self): return [one for one in self.state_items() if one["job"] == "plan"]

    def test_only_one_to_eight_plain_sentences_are_a_finish_line(self):
        for wrong in ("It holds.", [], None, [1], [""], [f"It holds {number}." for number in range(9)], ["x" * 301], ["It\nholds."], ["It holds. "], ["It\u2028holds."], ["It\x07holds."], ["It holds.", "It holds."]):
            with self.subTest(wrong=wrong): self.assertIs(run.plain_done(wrong), False)
        for right in (["It holds."], [f"It holds {number}." for number in range(8)], ["x" * 300], ["The fee is 12\u202f%, in\u00a0all."]): self.assertIs(run.plain_done(right), True)

    def test_an_item_with_no_such_list_is_refused_where_it_is_made_with_the_one_that_comes_after_it(self):
        self.assertIsNone(self.build({"title": "A", "done": "It holds."}, {"title": "B", "after": "A"}, {"title": "C", "files": "a.txt", "done": []}))
        self.assertEqual((self.plans(), self.coded), ([], [])); self.assertEqual(sorted(self.refusals()), sorted([run.NO_DONE, run.NO_FILES, run.UNORDERED]))

    def test_an_item_no_job_builds_from_keeps_whatever_it_calls_done(self):
        self.settings('reads = ["owner", "plan"]', 'reads = ["owner"]')
        self.assertIsNone(self.build({"title": "A", "done": "yesterday"})); self.assertEqual([one["content"]["done"] for one in self.plans()], ["yesterday"]); self.assertEqual(self.refusals(), [])

    def test_the_builder_is_told_it_last_on_a_second_try_too(self):
        self.settings('"echo all good"', '"test ! -f broken.txt"')
        def files(number):
            if number == 2: (self.home.data / "work/example").joinpath(next(one.name for one in (self.home.data / "work/example").iterdir() if one.name.startswith("build-") and one.is_dir()), "broken.txt").unlink()
            return {"a.txt": "x\n", **({"broken.txt": "x\n"} if number == 1 else {})}
        self.assertIsNotNone(self.build({"title": "a change", "done": DONE}, files=files))
        self.assertEqual([[one["id"] for one in inputs][1:] for _, inputs in self.coded], [["done"], ["tests", "done"]])
        for brief, inputs in self.coded:
            self.assertEqual(inputs[-1], {"id": "done", "text": LINES}); self.assertTrue(brief.endswith(run.FINISH)); self.assertNotIn(DONE[0], brief)

    def test_an_item_without_one_is_treated_as_before(self):
        self.reviewed(); pull = self.build({"title": "a change", "files": ["b.txt"]}, answers=[answered()])
        ((brief, inputs),), ((asked, shown),) = self.coded, self.given
        self.assertNotIn(run.FINISH, brief); self.assertNotIn(run.FINISH_ASKED, asked); self.assertNotIn("done", [one["id"] for one in inputs + shown])
        self.assertEqual(pull["content"]["summary"], f"Changed beyond the files its task names: \"a.txt\".\n\nReviewed by critic before it was opened: nothing found.\n\n{SAID}")

    def test_a_sentence_that_does_not_hold_goes_back_and_the_summary_lists_the_answers_for_what_is_proposed(self):
        self.reviewed(); pull = self.build({"title": "a change", "done": DONE, "files": ["b.txt"]}, answers=[answered("holds", "does not hold", "can't tell"), answered("holds", "holds", "can't tell")])
        self.assertEqual((len(self.coded), len(self.given)), (2, 2))
        brief, inputs = self.coded[1]; self.assertEqual([one["id"] for one in inputs][1:], ["review", "done"]); self.assertEqual(inputs[1]["text"], f"- the finish line is not met: {DONE[1]}")
        self.assertEqual(inputs[-1]["text"], LINES); self.assertTrue(brief.endswith(run.FINISH))
        for asked, shown in self.given: self.assertIn(run.FINISH_ASKED, asked); self.assertEqual(shown[-1], {"id": "done", "text": LINES})
        self.assertTrue(pull["content"]["summary"].startswith("Changed beyond the files its task names: \"a.txt\".\n\nReviewed by critic before it was opened: nothing found, after 1 revision(s).\n\n"
            f"The task's finish line:\n- holds: {DONE[0]}\n- holds: {DONE[1]}\n- can't tell: {DONE[2]}\n\n{SAID}"), pull["content"]["summary"])

    def test_what_never_holds_is_proposed_with_the_sentence_in_the_lead(self):
        self.reviewed(); pull = self.build({"title": "a change", "done": DONE}, answers=[answered("holds", "does not hold", "holds")]); summary = pull["content"]["summary"]
        self.assertEqual((len(self.coded), len(self.given)), (1 + nyx.REVISIONS, 1 + nyx.REVISIONS)); self.assertNotIn("nothing found", summary)
        self.assertTrue(summary.startswith(f"critic reviewed this before it was opened, and 1 sentence(s) of the task's finish line do not hold after {nyx.REVISIONS} revision(s).\n\n- the finish line is not met: {DONE[1]}\n\nThe task's finish line:\n- holds: "), summary)
        self.assertIn(f"- does not hold: {DONE[1]}\n", summary); self.assertNotIn("0 finding(s)", summary)

    def test_an_answer_that_does_not_fit_takes_nothing_from_the_others_and_is_never_holds(self):
        one, three = {"number": 1, "answer": "holds"}, {"number": 3, "answer": "does not hold"}
        for wrong in ([], [{"number": 2, "answer": "yes"}], [{"number": 2, "answer": ["holds"]}], [{"number": 2}], ["holds"], [{"number": "2", "answer": "holds"}], [{"number": 2.0, "answer": "holds"}], [{"number": 4, "answer": "holds"}], [{"number": 0, "answer": "holds"}],
                      [{"number": 2, "answer": "holds"}] * 2, [{"number": 2, "answer": "holds"}, {"number": 2, "answer": "can't tell"}], [None]):
            with self.subTest(wrong=wrong): self.assertEqual([each.said for each in run.done_answers([{"kind": "report", "content": {"findings": [], "done": [three, *wrong, one]}}], DONE)], ["holds", "can't tell", "does not hold"])
        self.assertEqual([each.said for each in run.done_answers([{"kind": "report", "content": {"findings": [], "done": [{"number": True, "answer": "holds"}]}}], DONE)], ["can't tell"] * 3)   # True is no number
        for given in ({}, {"done": None}, {"done": "holds"}, {"done": ["holds", "holds", "holds"]}): self.assertEqual(run.done_answers([{"kind": "report", "content": {"findings": [], **given}}], DONE), [("can't tell", "")] * 3, given)
        self.reviewed(); summary = self.build({"title": "a change", "done": DONE}, answers=[answered("holds", findings=[FINDING]), answered("holds", "holds", "Holds")])["content"]["summary"]
        self.assertEqual(len(self.coded), 2); self.assertIn(FINDING["wrong"], self.coded[1][1][1]["text"])
        for line in (f"- holds: {DONE[0]}\n", f"- holds: {DONE[1]}\n", f"- can't tell: {DONE[2]}\n"): self.assertIn(line, summary)

    def test_a_reason_is_one_short_plain_line_and_an_answer_without_one_counts(self):
        read = lambda why: run.done_answers([{"kind": "report", "content": {"findings": [], "done": [{"number": 1, "answer": "holds", "why": why}]}}], DONE[:1])[0]
        for why, kept in (("a\nb\x1b[31m  c", "a b c"), ("x" * 500, "x" * 200), (None, ""), (["seen"], ""), ("  ", "")):
            with self.subTest(why=why): self.assertEqual(read(why), ("holds", kept))

    def test_the_reasons_go_back_to_the_builder_and_stand_last_and_the_ledger_has_none(self):
        self.reviewed(); pull = self.build({"title": "a change", "done": DONE}, answers=[answered("holds", "does not hold", "holds", why=[None, "it says nothing at all"]), answered("holds", "holds", "can't tell", findings=[FINDING], why=["line 3 has it", None, "no test stops it"])])
        summary = pull["content"]["summary"]; self.assertEqual(self.coded[1][1][1]["text"], f"- the finish line is not met: {DONE[1]} The reviewer's reason: it says nothing at all")
        self.assertTrue(summary.endswith("\n\nWhat critic said of the finish line:\n- sentence 1, holds: line 3 has it\n- sentence 3, can't tell: no test stops it"), summary)
        self.assertLess(summary.index(SAID), summary.index("line 3 has it")); self.assertLess(summary.index(f"What critic found"), summary.index("What critic said of the finish line"))
        for line in service.log(self.home, limit=None): self.assertNotIn("nothing at all", json.dumps(line)); self.assertNotIn("line 3 has it", json.dumps(line))

    def test_a_reason_that_is_left_out_at_a_code_host_takes_no_answer_and_no_sentence_with_it(self):
        self.reviewed(); pull = self.build({"title": "a change", "done": DONE}, answers=[answered("holds", "holds", "holds", why=["it writes to help" + "@" + "shop.org"])])
        there = codehost.told_outside(self.home, run.applications(self.home)["example"], pull["content"]); self.assertNotIn("shop.org", there); self.assertIn(SAID, there)
        for sentence in DONE: self.assertIn(f"- holds: {sentence}", there)

    def test_without_a_review_each_sentence_is_listed_as_not_reviewed(self):
        lines = "The task's finish line:\n" + "".join(f"- not reviewed: {sentence}\n" for sentence in DONE)
        self.assertEqual(self.build({"title": "a change", "done": DONE})["content"]["summary"], f"{lines}\n{SAID}")
        for answers, tried in (([engines.Failed("it gave up")], 1), ([answered("holds", "does not hold", "holds"), engines.Failed("it gave up")], 2)):   # at once, and after a revision: what was said of the commit before is not said of this one
            with self.subTest(tried=tried):
                self.tearDown(); self.setUp(); self.reviewed(); summary = self.build({"title": "a change", "done": DONE}, answers=answers)["content"]["summary"]
                self.assertEqual(len(self.coded), tried); self.assertTrue(summary.startswith("Not reviewed")); self.assertIn("it gave up", summary); self.assertIn(lines, summary); self.assertNotIn("- holds", summary)
                if tried == 2: self.assertTrue(summary.endswith(f"What critic found before the last revision:\n- the finish line is not met: {DONE[1]}"), summary)

    def test_one_that_was_changed_past_the_check_is_said_to_be_unchecked(self):
        def spoils():
            (item,) = self.plans(); st = self.home.state(); st.edit_item(item["id"], {"title": "a change", "done": "It holds."}); st.set_item(item["id"], run.DONE, ""); st.db.close()
        (self.home.config / "host.toml").write_text(test_flow.HOST + 'plans = "ask"\n'); pull =self.build({"title": "a change", "done": DONE}, between=spoils)
        self.assertEqual(pull["content"]["summary"], f"The task's finish line can't be read as a list of sentences, so it was not checked.\n\n{SAID}"); self.assertNotIn(run.FINISH, self.coded[0][0])

    def test_an_engine_that_must_cut_its_task_cuts_the_rest_and_never_the_finish_line(self):
        line, long = run.finish_line(DONE), [{"id": "plan/1", "text": "a long spec " * 900}, {"id": "review", "text": "found " * 900}]
        folder = pathlib.Path(self.home.data) / "work-here"; folder.mkdir(parents=True)
        said = engines.coding({"command": ["printf", "%s", "{task}"], "room": 4000})("example", "build", "Do it.", long + line, folder)
        self.assertIn("(cut here:", said); self.assertTrue(said.endswith(json.dumps(line[0], ensure_ascii=False)), said[-300:]); self.assertIn("a long spec", said)
        turns = []
        def ask(system, given): turns.extend(given); return '{"nothing": "no"}'
        coder.hand(engines.asking(ask, 4000))("example", "build", "Do it.", long + line, self.app)
        self.assertIn(json.dumps(line[0], ensure_ascii=False) + "\n\nThe files of the folder:", turns[0]["content"]); self.assertIn("(cut here:", turns[0]["content"])
        with self.assertRaises(engines.TooLong): engines.coding({"command": ["printf", "%s", "{task}"], "room": 1200})("example", "build", "Do it.", long + run.finish_line(["x" * 300]), folder)

    def test_a_sentence_that_is_left_out_at_a_code_host_takes_nothing_else_with_it(self):
        self.reviewed(); done = ["A mail to help" + "@" + "shop.org is answered.", "It holds."]
        pull = self.build({"title": "a change", "done": done, "files": ["b.txt"]}, answers=[answered("does not hold", "holds")])
        there = codehost.told_outside(self.home, run.applications(self.home)["example"], pull["content"])
        for words in ('"a.txt"', "- does not hold: sentence 1 of the task, left out here: it holds what looks like", "- holds: It holds.", SAID): self.assertIn(words, there)
        self.assertNotIn("shop.org", there); self.assertIn(done[0], self.coded[1][1][1]["text"])   # the builder is told it as it is

    def test_a_file_name_that_looks_like_an_address_takes_nothing_else_with_it(self):
        icon = "icon" + "@" + "2x.png"; self.reviewed()
        pull = self.build({"title": "a change", "done": DONE, "files": ["b.txt"]}, answers=[answered("holds", "holds", "holds")], files=lambda number: {"a.txt": "1\n", icon: "x\n"})
        there = codehost.told_outside(self.home, run.applications(self.home)["example"], pull["content"]); self.assertEqual(there, pull["content"]["summary"].strip())
        self.assertIn('names: "a.txt", one whose name holds what looks like an email address.', there); self.assertIn(icon, pull["content"]["paths"])   # which one is kept with the item
    def test_what_does_not_hold_is_counted_with_the_findings(self):
        self.reviewed(); self.build({"title": "a change", "done": DONE}, answers=[answered("does not hold", "does not hold", "holds", findings=[FINDING]), answered("holds", "holds", "can't tell")])
        self.assertEqual(sorted(line["count"] for line in service.log(self.home, limit=None) if line.get("stage") == "review"), [0, 3])

    def test_a_job_that_proves_a_fault_is_held_to_it_too(self):
        self.settings('reads = ["owner", "plan"]\nmakes = ["pull-request"]', 'reads = ["owner", "plan"]\nmakes = ["pull-request"]\nproof = true')
        self.settings('"echo all good"', '"test ! -f test_new.sh"')
        pull = self.build({"title": "a fault", "done": DONE}, files=lambda number: {"test_new.sh": "exit 1\n"})
        self.assertTrue(self.coded[0][0].endswith(run.FINISH)); self.assertIn(f"- not reviewed: {DONE[0]}\n", pull["content"]["summary"])

    def test_an_edit_is_held_to_the_same_rule(self):
        (self.home.config / "host.toml").write_text(test_flow.HOST + 'plans = "ask"\n')
        self.assertIsNone(self.build({"title": "a change", "done": DONE})); (item,) = self.plans()
        self.assertEqual(service.edit(self.home, item["id"], {"title": "a change", "done": []}, "the-owner"), {"result": "refused", "reason": run.NO_DONE})
        for typed, done in (('["It holds."]', ["It holds."]), ("It holds not.", ["It holds."]), ('["It holds.", "It holds."]', ["It holds."])):   # as the owner types it
            with unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), unittest.mock.patch("getpass.getuser", return_value="the-owner"), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
                nyx.main(["edit", item["id"], "done", typed])
            self.assertEqual(service.item(self.home, item["id"])["content"]["done"], done, out.getvalue())


if __name__ == "__main__":
    unittest.main()
