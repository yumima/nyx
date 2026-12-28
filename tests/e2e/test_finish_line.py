# SPDX-License-Identifier: AGPL-3.0-only
"""A task's finish line, end to end: a planner writes it, a coding agent builds to it, a model answers each sentence, and the proposal lists the answers."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

JOBS = '''[jobs.planner]
enabled = true
purpose = "plan what the owner asks"
reads = ["owner"]
makes = ["item"]
same = ["title"]
mode = "draft"
schedule = "on_new"
[jobs.critic]
enabled = true
purpose = "look for what goes wrong with a change"
reads = ["builder"]
makes = ["report"]
strong = true
mode = "draft"
schedule = "on_new"
'''
DONE = ["The price is 12.", "When the price can't be read, that is said."]


class FinishLine(world.World):
    def test_a_plans_sentences_are_answered_by_the_review_and_listed_with_the_change(self):
        settings = self.app / ".nyx/app.toml"
        settings.write_text(settings.read_text().replace('reads = ["owner"]\nmakes = ["pull-request"]\n', 'reads = ["owner", "planner"]\nmakes = ["pull-request"]\nreviewed_by = "critic"\n') + JOBS)
        for job in ("planner", "critic"): (self.app / f".nyx/jobs/{job}.md").write_text("Do it well.\n"); (self.app / f".nyx/cases/{job}.toml").write_text('[[case]]\ninput = "A new price."\nmakes = 1\n')
        self.merge(); self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\n')
        reviews = []
        def says(words):
            if "You review one change" not in words: return {"proposals": [{"kind": "item", "content": {"title": "Make the price 12.", "done": DONE}}]}
            reviews.append(words); return {"proposals": [{"kind": "report", "content": {"findings": [], "done": [{"number": 1, "answer": "holds", "why": "price.txt says 12"}, {"number": 2, "answer": "can't tell", "why": "no test takes it away"}]}}]}
        self.grok.says = says; self.nyx("ask", "shop", "planner", "Plan a new price."); self.nyx("run", "--once")
        self.assertEqual(len(reviews), 1)
        for sentence in DONE: self.assertIn(sentence, reviews[0])
        (pull,) = self.items("pull-request"); shown = self.nyx("show", pull["id"][:8])
        for line in (f"- holds: {DONE[0]}", f"- can't tell: {DONE[1]}", "- sentence 2, can't tell: no test takes it away"): self.assertIn(line, shown)
        for line in (f"holds: {DONE[0]} (price.txt says 12)", "Tests of this commit:", "Taking it back:"): self.assertIn(line, shown)   # what the decision rests on, for whoever decides


if __name__ == "__main__":
    unittest.main()
