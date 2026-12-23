# SPDX-License-Identifier: AGPL-3.0-only
"""`coder.shown` promises "what a model asked to read": it was asked for the line that begins `def allowed`, and the file holds only `Def Allowed`, so it is told "not found" -- its own search is case-blind, this one is not.
"""
import pathlib, sys, tempfile, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import coder


class Find(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.folder = pathlib.Path(self.tmp.name) / "work"; self.folder.mkdir()
        (self.folder / "limits.py").write_text("Def Allowed(done, most):\n    \"\"\"May one more be sent?\"\"\"\n    return done <= most\n")

    def test_a_find_that_names_the_line_asking_for_it_is_shown(self):
        asked = [{"path": "limits.py", "find": "def allowed"}]
        shown = coder.shown(self.folder, asked, 4000)
        self.assertIn("1: Def Allowed(done, most):", shown)   # the line it was asked for is there
        self.assertNotIn("not found", shown)                   # and it is not told the file holds nothing of the sort


if __name__ == "__main__":
    unittest.main()