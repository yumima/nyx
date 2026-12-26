# SPDX-License-Identifier: AGPL-3.0-only
"""The circled M, an emoji written as U+24C2 and U+FE0F, is counted as 4 at X, though common.weighed promises 2 for an emoji
however it is put together: a post that fits is refused as too long."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import service

METRO = "\u24C2\uFE0F"   # the circled M, drawn as an emoji


class AnEmojiCountedTwice(unittest.TestCase):
    def test_the_circled_m_counts_as_any_other_emoji(self):
        weighed = service.shared().weighed
        self.assertEqual(weighed("\u2764\uFE0F"), 2)   # a heart, put together the same way
        self.assertEqual(weighed(METRO), 2, "an emoji is 2, however it is put together")
        self.assertEqual(weighed("x" * 278 + METRO), 280, "a post of just the length X takes is counted as longer")


if __name__ == "__main__":
    unittest.main()
