# SPDX-License-Identifier: AGPL-3.0-only
"""An answer whose `paths` is null is counted by cases.counted as a run that gave no answer at all: grading it raises."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import cases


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


if __name__ == "__main__":
    unittest.main()
