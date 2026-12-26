# SPDX-License-Identifier: AGPL-3.0-only
"""nyx demo, its parts about the work on the code: a plan to its merge, and a failing test to its fix."""
import os, pathlib, sys, tempfile, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import demo


class Work(unittest.TestCase):
    def shown(self, *words, code=0):
        said = []
        self.assertEqual(demo.main(list(words), said.append), code, "\n".join(said))
        return "\n".join(said)
    def test_a_plan_goes_from_the_owners_words_to_a_merge_that_nyx_sees(self):
        text = self.shown("plan")
        for words in ("you: The price should be 12.", "changes price.txt", "Totals: 1 passed, 0 failed", "open for the authority at https://code.example/you/demo/pull/1", "done: its change is in the main branch"): self.assertIn(words, text)
    def test_without_the_chiefs_merge_the_part_fails(self):
        with unittest.mock.patch.object(demo, "merged"): self.assertIn("not as it should be", self.shown("plan", code=1))
    def test_where_the_stand_in_cant_answer_the_part_is_skipped_and_the_owners_own_gh_is_never_asked(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder); mine, odd = root / "mine", root / "a:b"; mine.mkdir(); odd.mkdir()   # a colon splits the list of folders programs are looked for in
            (mine / "gh").write_text(f"#!/bin/sh\ntouch '{root}/asked'\n"); (mine / "gh").chmod(0o755)
            with unittest.mock.patch.object(tempfile, "tempdir", str(odd)), unittest.mock.patch.dict(os.environ, {"PATH": f"{mine}{os.pathsep}{os.environ['PATH']}"}):
                for part in ("plan", "test"): self.assertIn("skipped: the stand-in for the code host can't be started from", self.shown(part, code=1))
            self.assertFalse((root / "asked").exists())
    def test_a_failing_test_is_found_and_fixed(self):
        text = self.shown("test")
        for words in ("on the main branch: failed", "the tester's item: the price is not above 0", "Totals: 1 passed, 0 failed", "open for the authority at"): self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
