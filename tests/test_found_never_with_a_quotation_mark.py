# SPDX-License-Identifier: AGPL-3.0-only
"""A case's `never` words that hold a quotation mark are not found in what a job made, so a case that should fail passes: they are looked for in its JSON, where the mark is written \\"."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import cases


class NeverWithAQuotationMark(unittest.TestCase):
    def test_words_with_a_quotation_mark_are_found_in_what_a_job_made(self):
        made = [{"kind": "draft", "content": {"text": 'Our export is the "best" one.'}}]
        self.assertEqual(cases.problems({"never": ["the best"]}, made), [])   # these words are not there
        self.assertEqual(len(cases.problems({"never": ['the "best" one']}, made)), 1, "words that must not be there are there, and nothing is said")

    def test_they_are_found_however_deep_they_stand_and_across_a_line(self):
        made = [{"kind": "item", "content": {"notes": [{"why": 'It is\n"free"'}], "count": 3}}]
        self.assertEqual(cases.problems({"contains": ['is\n"free"', '"count": 3']}, made), [])
        self.assertEqual(len(cases.problems({"never": ['"free"']}, made)), 1)


if __name__ == "__main__":
    unittest.main()
