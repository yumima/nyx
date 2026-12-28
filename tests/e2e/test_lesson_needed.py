# SPDX-License-Identifier: AGPL-3.0-only
"""The owner gives a job another engine, is told that its lesson was not tried with this one, and why it can't be tried there."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class LessonNeeded(world.World):
    def test_a_lesson_of_one_engine_is_said_not_to_be_tried_with_the_next(self):
        self.begin(); self.agent(); host = self.config / "host.toml"
        kept = host.read_text() + '\n[applications.shop]\ntests = "open"\nproposals = "open"\nreview_rule = "waived"\n'; host.write_text(kept)
        self.nyx("connect", "engine", "claude-code"); self.nyx("ask", "shop", "builder", "Make the price 12."); (change,) = self.items("pull-request"); id = change["id"][:8]
        self.nyx("judge", id, "wrong", "the price needs a reason beside it"); self.nyx("lesson", id, "tell", code=None)
        said = self.nyx("lessons"); self.assertIn("which model claude-code asks can't be seen", said); self.assertNotIn("not tried with this one", said)
        host.write_text(kept); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        said = self.nyx("lessons"); self.assertIn("learned from claude-code on ", said); self.assertIn("its job uses grok (grok-e2e) now, and it was not tried with this one", said)
        self.assertIn("engine 'grok' runs outside this computer, and a lesson goes to no such engine", self.nyx("cases", str(self.app), "--lesson", id, code=3))
        after = self.nyx("lessons"); self.assertEqual(after, said); self.assertIn("told", after)


if __name__ == "__main__":
    unittest.main()
