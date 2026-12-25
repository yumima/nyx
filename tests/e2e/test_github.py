# SPDX-License-Identifier: AGPL-3.0-only
"""A repository at GitHub as two sources, end to end: its open issues and its failed CI runs reach a job, with a key it takes and with no other."""
import json, pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

SETTINGS = '''[secrets]
github = "a token that reads the repository's issues and actions"
[sources.issues]
connector = "github-issues"
location = "https://api.github.com/repos/me/shop"
secret = "github"
[sources.runs]
connector = "github-runs"
location = "https://api.github.com/repos/me/shop/actions"
secret = "github"
[jobs.feedback]
enabled = true
purpose = "say what people report and what the CI found"
reads = ["issues", "runs"]
makes = ["item"]
mode = "draft"
schedule = "hourly"
'''


class GitHub(world.World):
    def setUp(self):
        super().setUp()
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text() + SETTINGS)
        (self.app / ".nyx/jobs/feedback.md").write_text("Make one item with a title for what is reported.\n")
        (self.app / ".nyx/cases/feedback.toml").write_text('[[case]]\ninput = "The export button does nothing."\nmakes = 1\n')
        self.merge(); self.begin()
    def test_a_repository_is_connected_with_a_key_it_takes_and_with_no_other(self):
        said = self.nyx("connect", "app", "shop", typed=["a-wrong-key"], code=None)
        for source in ("issues", "runs"): self.assertIn(f"source {source}: not connected", said)
        self.assertNotIn("a-wrong-key", said); self.nyx("key", "drop", "shop", "github")
        said = self.nyx("connect", "app", "shop", typed=[self.github.key], code=None)
        for source in ("issues", "runs"): self.assertIn(f"source {source}: read: 1 item(s)", said)
        self.assertNotIn(self.github.key, said); self.nowhere(self.github.key); self.assertEqual({method for method, _, _ in self.github.asked}, {"GET"})
    def test_an_issue_and_a_failed_run_reach_a_job_once_and_what_is_no_feedback_does_not(self):
        self.github.issues += [self.github.issue(8, "A pull request of ours", "Not feedback.", pull_request={}), self.github.issue(9, "Opened by Nyx", "Known by its mark.\n\n<!-- nyx:shop -->", author_association="OWNER")]
        self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); self.nyx("connect", "app", "shop", typed=[self.github.key], code=None)
        self.grok.asked.clear(); self.grok.says = lambda words: {"proposals": [{"kind": "item", "content": {"title": "The export button does nothing"}}]}
        self.nyx("run", "shop", "feedback"); self.assertRegex(self.nyx("status"), r"items +1 done")
        told = json.dumps([body for _, _, body in self.grok.asked], ensure_ascii=False)
        for words in ("#7 The export button does nothing", "Nothing happens on my phone.", "job ios: failure, at the step(s): Test the cart"): self.assertIn(words, told)
        for words in ("A pull request of ours", "Opened by Nyx", "job android"): self.assertNotIn(words, told)
        self.grok.asked.clear(); self.nyx("run", "shop", "feedback", code=None); self.assertEqual(self.grok.asked, [])


if __name__ == "__main__":
    unittest.main()
