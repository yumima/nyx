# SPDX-License-Identifier: AGPL-3.0-only
"""The first thing a new owner runs: nyx demo, before anything is set up."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class Demo(world.World):
    def test_the_walk_its_list_and_one_part_before_anything_is_set_up(self):
        names = [line.split()[0] for line in self.nyx("demo", "--list").splitlines()]; self.assertIn("cycle", names)
        whole = self.nyx("demo"); self.assertNotIn("not as it should be", whole); self.assertIn("Every step that ran went as it should.", whole); self.assertNotIn("skipped:", whole)
        for name in names: self.assertIn(f"== {name}: ", whole)
        self.assertIn("chain verified", self.nyx("demo", "cycle")); self.assertIn("cycle", self.nyx("demo", "everything", code=4))
        self.assertFalse(self.config.exists()); self.assertFalse(self.data.exists())   # this computer's own settings and record were not begun


if __name__ == "__main__":
    unittest.main()
