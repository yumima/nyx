# SPDX-License-Identifier: AGPL-3.0-only
"""An application begun from its owner's words, as they type it: made, listed, at rest, and nothing opened outside."""
import pathlib, subprocess, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class New(world.World):
    def test_from_the_words_to_an_application_that_is_listed_and_at_rest(self):
        dates = self.home / "dates"; self.nyx("init", "me")
        said = self.nyx("new", str(dates), "a page that shows the date", typed=["", "", "?", ""]); self.assertIn(f"made: {dates}", said)
        self.assertIn("a page that shows the date", (dates / ".nyx/notes.md").read_text())
        self.assertIn("dates: ok", self.nyx("check", str(dates))); self.assertIn("dates ", self.nyx("status"))
        ready = self.nyx("ready", "dates"); self.assertIn("  build    not yet\n", ready); self.assertIn("switched off: builder", ready)
        self.assertEqual(subprocess.run(["git", "-C", str(dates), "remote"], check=True, capture_output=True, text=True, env=self.env).stdout, "")
        self.assertEqual(self.strays.read_text(), "")   # gh was never started
        self.assertIn("refused: ", self.nyx("new", str(dates), "another page", code=4)); self.assertIn("a page that shows the date", (dates / ".nyx/notes.md").read_text())


if __name__ == "__main__":
    unittest.main()
