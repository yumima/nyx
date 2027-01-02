# SPDX-License-Identifier: AGPL-3.0-only
"""voice.aloud promises an answer's sentences, no more than an ear can hold, but of a long paragraph in Chinese, whose sentences end in `。` with no space, it keeps none: only ". The rest is on the page." is spoken."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import voice


class LongChineseAnswerNotRead(unittest.TestCase):
    def test_a_long_answer_without_spaces_is_read_up_to_where_it_is_cut(self):
        sentence = "今天有两个任务在等。"
        self.assertTrue(voice.aloud(sentence * 3).startswith(sentence))   # a short one is read
        self.assertTrue(voice.aloud(sentence * voice.LONGEST_SAID).startswith(sentence), "nothing of a long answer without spaces is read, only that the rest is on the page")


if __name__ == "__main__": unittest.main()
