# SPDX-License-Identifier: AGPL-3.0-only
"""An agent's record, end to end: a change is merged with one commit more from its review, and the status, the report and the page say that it did not go in as proposed."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class ReviewRecord(world.World):
    def test_the_record_says_that_a_merged_change_was_changed_at_review(self):
        self.begin(); self.agent(); host = self.config / "host.toml"
        host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nproposals = "open"\nreview_rule = "waived"\n')
        self.nyx("connect", "engine", "claude-code"); self.nyx("ask", "shop", "builder", "Make the price 12.")
        (one,) = self.items("pull-request"); branch = one["content"]["branch"]; self.assertNotIn("went in as proposed", self.nyx("status"))
        (self.app / "other.txt").write_text("somebody else's\n"); self.merge()   # the main branch moves meanwhile
        self.git("checkout", "-q", branch); (self.app / "note.txt").write_text("a note\n"); self.git("add", "-A"); self.git("commit", "-qm", "review")
        self.git("checkout", "-q", "main"); self.git("merge", "-q", "--no-ff", "--no-edit", branch); self.git("push", "-q", "origin", "HEAD:main"); self.git("fetch", "-q")
        self.nyx("run", "--once"); self.assertEqual(self.items("pull-request"), [])
        words = "0 of 1 merged went in as proposed; in the median 25% of the merged lines were added at review"   # three lines proposed, and the note's one
        for command in (("status",), ("status", "shop"), ("report",)): self.assertIn(words, self.nyx(*command))
        _, ask = self.page(); code, text = ask("GET", "/?view=agents"); self.assertEqual(code, 200); self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
