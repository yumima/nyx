# SPDX-License-Identifier: AGPL-3.0-only
"""A model that is a file goes by the file's name alone, but `run.called` cuts the path to 80 characters before it takes the name: of a longer path a folder is named, in the commit too, and the file is not."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run

LONG = "/srv/" + "private-folder/" * 6 + "m.gguf"   # 101 characters, the name of the file after the 80th


class LongModelPath(unittest.TestCase):
    def test_a_model_file_in_a_deep_folder_goes_by_its_own_name(self):
        self.assertEqual(run.called("near", LONG), "near (m.gguf)")

    def test_a_commit_does_not_say_where_the_model_lies(self):
        self.assertEqual(run.signed([("near", LONG)]), "Co-Authored-By: near (m.gguf) <near@localhost>")


if __name__ == "__main__":
    unittest.main()
