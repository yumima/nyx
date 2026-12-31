# SPDX-License-Identifier: AGPL-3.0-only
"""`nyx demote <app> <job> <mode>` with a mode looser than the one the job's settings give says that the job is in that looser mode now, while it goes on in its stricter one."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class DemotedToALooserMode(world.World):
    def test_a_job_is_never_said_to_be_in_a_looser_mode_than_it_works_in(self):
        self.begin(); self.assertIn("builder draft", self.nyx("status", "shop"))   # the mode its settings give
        for looser in ("approve", "alone"):
            with self.subTest(mode=looser):
                said = self.nyx("demote", "shop", "builder", looser, code=None)   # refused or not, the owner is told the mode the job works in
                self.assertIn("builder draft", self.nyx("status", "shop"))        # nothing was loosened
                self.assertNotIn(f"is in {looser}", said); self.assertIn("draft", said)
        self.assertIn("is in shadow", self.nyx("demote", "shop", "builder", "shadow")); self.assertIn("builder shadow", self.nyx("status", "shop"))   # a stricter one is taken, and said


if __name__ == "__main__":
    unittest.main()
