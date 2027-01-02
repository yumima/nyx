# SPDX-License-Identifier: AGPL-3.0-only
"""What grades a job counts what is there: words with quotation marks, answers without paths, notes and files shown once."""
import json, pathlib, sys, tempfile, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import cases, coder
import test_lesson_needed


class NeverWithAQuotationMark(unittest.TestCase):
    def test_words_with_a_quotation_mark_are_found_in_what_a_job_made(self):
        made = [{"kind": "draft", "content": {"text": 'Our export is the "best" one.'}}]
        self.assertEqual(cases.problems({"never": ["the best"]}, made), [])   # these words are not there
        self.assertEqual(len(cases.problems({"never": ['the "best" one']}, made)), 1, "words that must not be there are there, and nothing is said")

    def test_they_are_found_however_deep_they_stand_and_across_a_line(self):
        made = [{"kind": "item", "content": {"notes": [{"why": 'It is\n"free"'}], "count": 3}}]
        self.assertEqual(cases.problems({"contains": ['is\n"free"', '"count": 3']}, made), [])
        self.assertEqual(len(cases.problems({"never": ['"free"']}, made)), 1)


class AnAnswerWithNullPaths(unittest.TestCase):
    def test_a_run_that_answered_is_not_counted_as_unanswered(self):
        job, listed = {"makes": ["item"]}, [{"input": "the export is slow", "makes": 1}]

        def silent(text, number, case):
            raise TimeoutError

        def answers(text, number, case):
            return cases.made(job, [{"kind": "item", "content": {"summary": "a slow export", "paths": None}}])

        self.assertEqual(len(answers("", 1, listed[0])), 1)   # it counts as something the job made
        self.assertEqual(cases.counted(silent, listed, "", 2), ([0], 2))   # this is what no answer at all looks like
        self.assertEqual(cases.counted(answers, listed, "", 2)[1], 0, "a run that gave an answer was counted as one that gave none")


CONFIG = {"name": "app", "notes": {"trial": {"when": ["free trial"]}}}
FILES = {"notes/trial.md": b"A trial lasts fourteen days."}


class NoteWordsAcrossTwoInputs(unittest.TestCase):
    def test_words_that_no_one_input_holds_bring_no_note(self):
        self.assertIn("A trial lasts fourteen days.", cases.known(CONFIG, FILES, [{"id": "a", "text": "how long is the free trial?"}]))   # one input holds them
        apart = [{"id": "a", "text": "the disk has no space free"}, {"id": "b", "text": "trial balance is wrong in the report"}]
        self.assertEqual(cases.known(CONFIG, FILES, apart), "")


class Shown(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.folder = pathlib.Path(self.tmp.name) / "work"; self.folder.mkdir()
        (self.folder / "limits.py").write_text("def allowed(done, most):\n    \"\"\"May one more be sent?\"\"\"\n    return done <= most\n")

    def test_one_file_asked_for_six_times_is_shown_once(self):
        asked = [{"path": "limits.py", "find": "def allowed"}] * 6   # six parts of one answer, all the same file
        shown = coder.shown(self.folder, asked, 4000)
        self.assertEqual(shown.count("1: def allowed(done, most):"), 1)   # its lines are shown once, not six times over
        self.assertIn("limits.py", shown)   # the file it asked for is there, and only once


class WithoutItsLessons(type("Needed", (test_lesson_needed.Reach,), {name: value for name, value in vars(test_lesson_needed.LessonNeeded).items() if not name.startswith("test_")})):
    def test_a_grading_sends_no_lesson_outside_and_says_so(self):
        self.settings("[build]\n", "[data]\ncode_may_leave = true\nbusiness_data_may_leave = true\n[build]\n"); said = "graded without the 1 lesson(s) its engine is told as it works: a grading sends none outside this computer"
        st = self.home.state(); st.add_item(test_lesson_needed.ID, "example", "notes", "item", {"text": "a note"}, ""); st.lesson_decided(test_lesson_needed.ID, "told", "the-owner"); st.db.close()
        for host, line in ((test_lesson_needed.engine(runs="outside") + '[applications.example]\nlessons = ["plain"]\n', True), (test_lesson_needed.engine(runs="outside"), False), (test_lesson_needed.engine(), False)):
            self.host(host); _, shown = self.nyx("cases", str(self.app)); self.assertEqual(said in shown, line, shown); self.assertEqual(len(self.briefs), 8)
            self.assertEqual({test_lesson_needed.WORDS in brief for brief in self.briefs}, {'"local"' in host})
        self.assertNotIn('"lessons"', self.home.ledger.read_text() if self.home.ledger.exists() else "")


if __name__ == "__main__":
    unittest.main()
