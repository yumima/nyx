# SPDX-License-Identifier: AGPL-3.0-only
"""Whose an open pull request is, end to end: the chief's where the application names one as its reviewer, and else the owner's."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_chief

Fixture = type("Fixture", (test_chief.Chief,), {name: None for name in vars(test_chief.Chief) if name.startswith("test_")})   # its set-up and what the chief does, without its tests
ASKS = "Review this change and merge it"


class ChiefsOwn(Fixture):
    def test_one_the_chief_reviews_goes_on_by_itself_until_it_is_merged(self):
        self.ready(); self.nyx("ask", "shop", "builder", "Make the price 12."); pull, id = self.only()
        shown = self.nyx("inbox"); self.assertIn("goes on by itself", shown); own = shown.partition("goes on by itself")[2]
        for text in (id, "chief reviews this change", pull["html_url"]): self.assertIn(text, own)
        self.assertNotIn(ASKS, shown)
        self.chief("merge", pull["number"]); self.nyx("run", "--once"); self.assertNotIn(id, self.nyx("inbox"))

    def test_with_no_reviewer_named_the_owner_is_asked(self):
        self.ready(reviewers=()); self.nyx("ask", "shop", "builder", "Make the price 12."); _, id = self.only()
        shown = self.nyx("inbox"); self.assertIn(id, shown); self.assertIn(ASKS, shown); self.assertNotIn("goes on by itself", shown)


if __name__ == "__main__":
    unittest.main()
