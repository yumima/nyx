# SPDX-License-Identifier: AGPL-3.0-only
"""A note is told when its words are held by no input, only by the end of one and the start of the next: cases.known says
one of the inputs has to hold them, and joins all the inputs into one text before it looks."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import cases

CONFIG = {"name": "app", "notes": {"trial": {"when": ["free trial"]}}}
FILES = {"notes/trial.md": b"A trial lasts fourteen days."}


class NoteWordsAcrossTwoInputs(unittest.TestCase):
    def test_words_that_no_one_input_holds_bring_no_note(self):
        self.assertIn("A trial lasts fourteen days.", cases.known(CONFIG, FILES, [{"id": "a", "text": "how long is the free trial?"}]))   # one input holds them
        apart = [{"id": "a", "text": "the disk has no space free"}, {"id": "b", "text": "trial balance is wrong in the report"}]
        self.assertEqual(cases.known(CONFIG, FILES, apart), "")


if __name__ == "__main__":
    unittest.main()
