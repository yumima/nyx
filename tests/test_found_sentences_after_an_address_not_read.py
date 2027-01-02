# SPDX-License-Identifier: AGPL-3.0-only
"""voice.aloud promises an answer's sentences without its addresses, but in Chinese, where no space follows an address or a `。`, it takes every sentence after the address for a part of it and leaves them all unread."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import voice


class SentencesAfterAnAddressNotRead(unittest.TestCase):
    def test_what_follows_an_address_in_chinese_is_read(self):
        before, after = "计划在 ", "今天有两个任务在等。"
        self.assertIn(after, voice.aloud(before + after))   # without an address it is read
        said = voice.aloud(before + "https://example.com/plan。" + after)
        self.assertNotIn("example.com", said)
        self.assertIn(after, said, "the sentence after an address was left out with it")


if __name__ == "__main__": unittest.main()
