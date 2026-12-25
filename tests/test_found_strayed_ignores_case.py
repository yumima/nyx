# SPDX-License-Identifier: AGPL-3.0-only
"""A changed file whose name differs from the one a task names only in its capitals is another file, and run.strayed doesn't say it."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import run


class StrayedIgnoresCase(unittest.TestCase):
    def test_a_file_named_in_other_capitals_is_not_the_one_the_task_names(self):
        changed = ["docs/Guide.md", "docs/guide.md", "other.txt"]   # git keeps the first two as two files
        self.assertEqual(run.strayed(changed, [], ["docs/guide.md"]), ["docs/Guide.md", "other.txt"],
                         "a file the task doesn't name was taken for the one it names")


if __name__ == "__main__":
    unittest.main()
