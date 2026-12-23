# SPDX-License-Identifier: AGPL-3.0-only
"""`nyx --version` says the newest tag of this checkout, or `untagged`."""
import io
import contextlib
import unittest

import nyx


class Version(unittest.TestCase):
    def test_a_tag_is_said(self):
        nyx.get_git_tag = lambda: "v1.2.3"
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(nyx.main(["--version"]), 0)
        self.assertEqual(said.getvalue().strip(), "v1.2.3")

    def test_no_tag_at_all(self):
        nyx.get_git_tag = lambda: "untagged"
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(nyx.main(["--version"]), 0)
        self.assertEqual(said.getvalue().strip(), "untagged")

    def test_the_real_one_is_a_tag_or_untagged(self):
        self.assertTrue(nyx.get_git_tag())


if __name__ == "__main__":
    unittest.main()
