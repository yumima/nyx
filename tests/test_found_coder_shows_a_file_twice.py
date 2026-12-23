# SPDX-License-Identifier: AGPL-3.0-only
"""`coder.shown` promises "at most 6 parts of files shown for one answer": it answers each part it was asked for, so a model that names the same file six times is shown all six lines twice and its room is spent on what it already had.
"""
import json, pathlib, sys, tempfile, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import coder


class Shown(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.folder = pathlib.Path(self.tmp.name) / "work"; self.folder.mkdir()
        (self.folder / "limits.py").write_text("def allowed(done, most):\n    \"\"\"May one more be sent?\"\"\"\n    return done <= most\n")

    def test_one_file_asked_for_six_times_is_shown_once(self):
        asked = [{"path": "limits.py", "find": "def allowed"}] * 6   # six parts of one answer, all the same file
        shown = coder.shown(self.folder, asked, 4000)
        self.assertEqual(shown.count("1: def allowed(done, most):"), 1)   # its lines are shown once, not six times over
        self.assertIn("limits.py", shown)   # the file it asked for is there, and only once


if __name__ == "__main__":
    unittest.main()
