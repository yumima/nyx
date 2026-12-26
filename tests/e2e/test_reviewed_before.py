# SPDX-License-Identifier: AGPL-3.0-only
"""A change read by a strong job before it is proposed, end to end: a coding agent builds, a model finds something, the agent puts it right, and the proposal says so."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import stands, world

CRITIC = '''[jobs.critic]
enabled = true
purpose = "look for what goes wrong with a change"
reads = ["builder"]
makes = ["report"]
strong = true
mode = "draft"
schedule = "on_new"
'''
FINDING = {"file": "price.txt", "line": 1, "wrong": "nothing says why the price is 12", "input": "a price that is asked about"}


class ReviewedBefore(world.World):
    def test_a_finding_is_put_right_before_the_change_is_proposed_and_a_review_that_fails_is_said(self):
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('makes = ["pull-request"]\n', 'makes = ["pull-request"]\nreviewed_by = "critic"\n') + CRITIC)
        (self.app / ".nyx/jobs/critic.md").write_text("Look closely.\n"); (self.app / ".nyx/cases/critic.toml").write_text('[[case]]\ninput = "A change."\nmakes = 1\n'); self.merge(); self.begin()
        self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); self.assertTrue(self.settings()["engines"]["grok"]["strong"])
        self.agent(); self.nyx("connect", "engine", "claude-code"); host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\n')
        text = world.AGENT.replace('if "ok.txt" in task:', 'if "asked for changes" in task:\n    with open("asked.txt", "a") as asked: asked.write("asked\\n")\nelif "ok.txt" in task:', 1); self.assertNotEqual(text, world.AGENT)
        (self.home / ".local/bin/claude").write_text(text)
        asked = []
        def says(words): asked.append(words); return {"proposals": [{"kind": "report", "content": {"findings": [FINDING] if len(asked) == 1 else []}}]}
        self.grok.says = says; self.nyx("ask", "shop", "builder", "Make the price 12.")
        self.assertEqual(len(asked), 2); self.assertIn("Make the price 12.", asked[0]); self.assertIn("+12", asked[0]); self.assertNotIn("asked.txt", asked[0]); self.assertIn("asked.txt", asked[1])
        (first,) = self.items("pull-request"); self.assertTrue(first["content"]["summary"].startswith("Reviewed by critic before it was opened: nothing found, after 1 revision(s)."), first["content"]["summary"])
        self.assertIn("Reviewed by critic before it was opened", self.nyx("show", first["id"][:8])); self.assertEqual(self.git("show", f"{first['content']['branch']}:asked.txt"), "asked")
        def fails(words): raise stands.Refused(401, error="Incorrect API key provided")
        self.grok.says = fails; self.nyx("ask", "shop", "builder", "Add ok.txt beside it.")
        (second,) = [one for one in self.items("pull-request") if one["id"] != first["id"]]; self.assertTrue(second["content"]["summary"].startswith("Not reviewed: the model answered 401"), second["content"]["summary"])
        self.assertIn("Not reviewed", self.nyx("show", second["id"][:8])); self.assertIn("1 review skipped", self.nyx("report")); self.assertNotIn(FINDING["wrong"], (self.data / "ledger.jsonl").read_text())


if __name__ == "__main__":
    unittest.main()
