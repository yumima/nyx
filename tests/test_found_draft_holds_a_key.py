# SPDX-License-Identifier: Apache-2.0
"""service.comment_lines promises a line that holds what looks like a key is left out; it keeps one, and the draft's own check lets it through."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "nyx.py"))

import nyx
import service


class CommentLinesHoldsAKey(unittest.TestCase):
    def test_a_line_that_holds_a_key_is_left_out(self):
        # A survey's words that hold a key: one line of it, and nothing else.
        words = "AKIAABCDEFGHIJKLMNOP"
        self.assertTrue(any(pattern.search(words) for pattern in nyx.SECRETS.values()),
                        "the test is wrong: this text holds no key Nyx looks for")

        lines = service.comment_lines(words)

        # What comment_lines promises: a line that holds what looks like a key or an address is left out.
        self.assertFalse(any(pattern.search(line) for line in lines for pattern in nyx.SECRETS.values()),
                         f"comment_lines kept a line that holds a key: {lines!r}")

    def test_a_draft_of_it_is_refused(self):
        # The same words, as the draft of an application's .nyx is made from them.
        files, wrong = service.draft_files("myapp", "owner/name", "AKIAABCDEFGHIJKLMNOP", "0" * 40)

        self.assertIsNone(files, f"draft_files wrote a draft that holds a key: {wrong!r}")
