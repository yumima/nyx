# SPDX-License-Identifier: AGPL-3.0-only
"""voice.aloud promises an answer's sentences without signs, but the line `---` between two parts of an answer is kept, given a full stop and sent to be spoken as "---."."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import voice


class RuleLineReadAloud(unittest.TestCase):
    def test_a_line_drawn_between_two_parts_is_not_read(self):
        said = "The tests pass. Two tasks wait."
        self.assertEqual(voice.aloud("The tests pass.\n\n***\n\nTwo tasks wait."), said)   # the same line drawn with other signs is left out
        self.assertEqual(voice.aloud("The tests pass.\n\n---\n\nTwo tasks wait."), said, "a line of signs alone is read as if it were a sentence")


if __name__ == "__main__": unittest.main()
