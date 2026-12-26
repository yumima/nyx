# SPDX-License-Identifier: AGPL-3.0-only
"""How much review changed, end to end: a change is merged with one line more, while the main branch moved, and `nyx show` says both numbers."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class ReviewMeasured(world.World):
    def test_a_merged_change_says_what_went_in_and_what_review_added(self):
        self.begin(); self.agent(); host = self.config / "host.toml"
        host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nproposals = "open"\nreview_rule = "waived"\n')
        self.nyx("connect", "engine", "claude-code"); self.nyx("ask", "shop", "builder", "Make the price 12.")
        (one,) = self.items("pull-request"); branch = one["content"]["branch"]
        (self.app / "other.txt").write_text("somebody else's\n"); self.merge()   # the main branch moves meanwhile
        self.git("checkout", "-q", branch); (self.app / "note.txt").write_text("a note\n"); self.git("add", "-A"); self.git("commit", "-qm", "review")
        self.git("checkout", "-q", "main"); self.git("merge", "-q", "--no-ff", "--no-edit", branch); self.git("push", "-q", "origin", "HEAD:main"); self.git("fetch", "-q")
        self.nyx("run", "--once"); self.assertEqual(self.items("pull-request"), [])
        self.assertIn("Of 3 lines proposed, 3 went in; 1 were added at review.", self.nyx("show", one["id"][:8]))   # the price taken away and added, and the test's one line


if __name__ == "__main__":
    unittest.main()
