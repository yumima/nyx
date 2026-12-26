# SPDX-License-Identifier: AGPL-3.0-only
"""The owner lets a job be told a lesson, and is told that the engine its job uses runs elsewhere, so that no one hears it."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class LessonReach(world.World):
    def test_a_lesson_for_a_job_done_outside_this_computer_is_said_to_reach_no_one(self):
        self.begin(); self.agent(); self.nyx("connect", "engine", "claude-code"); host = self.config / "host.toml"
        host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nproposals = "open"\nreview_rule = "waived"\n')
        self.nyx("ask", "shop", "builder", "Make the price 12."); (change,) = self.items("pull-request"); id = change["id"][:8]
        self.assertIn(f"nyx lesson {id} tell", self.nyx("judge", id, "wrong", "the price needs a reason beside it"))
        for said in (self.nyx("lesson", id, "tell", code=None), self.nyx("lessons")):
            self.assertIn("the price needs a reason beside it", said)
            self.assertIn("uses engine claude-code now, outside this computer", said); self.assertIn("told to no one", said)


if __name__ == "__main__":
    unittest.main()
