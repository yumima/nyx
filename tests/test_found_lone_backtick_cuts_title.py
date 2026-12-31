# SPDX-License-Identifier: AGPL-3.0-only
"""A backtick that stands alone, as one typed for an apostrophe, is no pair: `ui.shortly` cuts a long title in the middle of that word, and drops every whole word behind it that has room."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import ui

TITLE = "The owner`s answer is lost when the page is loaded again while it is on its way"


class LoneBacktick(unittest.TestCase):
    def test_a_long_title_with_a_lone_backtick_still_ends_behind_a_whole_word(self):
        short = ui.shortly(TITLE, 56)
        self.assertLessEqual(len(short), 56)
        self.assertTrue(short.endswith("…"))
        kept = short[:-1]
        self.assertTrue(TITLE.startswith(kept))
        self.assertEqual(TITLE[len(kept)], " ", f"cut inside a word, though no pair of backticks is parted: {short}")


if __name__ == "__main__":
    unittest.main()
