# SPDX-License-Identifier: AGPL-3.0-only
"""A server that speaks MCP as a source, end to end: the one tool the settings name is called with their arguments, and what it answers reaches a job once."""
import json, pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

SETTINGS = '''[secrets]
reviews = "the key of the reviews server"
[sources.reviews]
connector = "mcp"
location = "https://mcp.example.com/mcp"
secret = "reviews"
tool = "list_reviews"
arguments = { stars = 1 }
[jobs.feedback]
enabled = true
purpose = "say what people report"
reads = ["reviews"]
makes = ["item"]
mode = "draft"
schedule = "hourly"
'''


class Mcp(world.World):
    def setUp(self):
        super().setUp()
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text() + SETTINGS)
        (self.app / ".nyx/jobs/feedback.md").write_text("Make one item with a title for what is reported.\n")
        (self.app / ".nyx/cases/feedback.toml").write_text('[[case]]\ninput = "The export button does nothing."\nmakes = 1\n')
        self.merge(); self.begin()
    def test_a_server_is_connected_with_a_key_it_takes_and_with_no_other(self):
        said = self.nyx("connect", "app", "shop", typed=["a-wrong-key"], code=None); self.assertIn("source reviews: not connected", said); self.assertEqual(self.mcp.called, [])
        self.nyx("key", "drop", "shop", "reviews")
        said = self.nyx("connect", "app", "shop", typed=[self.mcp.key], code=None); self.assertIn("source reviews: read: 2 item(s)", said); self.assertNotIn(self.mcp.key, said); self.nowhere(self.mcp.key)
        self.assertEqual(self.mcp.called, [("list_reviews", {"stars": 1})])
    def test_what_the_tool_answers_reaches_a_job_once_and_a_tool_that_fails_is_said(self):
        self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); self.nyx("connect", "app", "shop", typed=[self.mcp.key], code=None)
        self.grok.asked.clear(); self.grok.says = lambda words: {"proposals": [{"kind": "item", "content": {"title": "The export button does nothing"}}]}
        self.nyx("run", "shop", "feedback"); self.assertRegex(self.nyx("status"), r"items +1 done")
        told = json.dumps([body for _, _, body in self.grok.asked])
        for words in ("The export button does nothing on my phone.", "Does it work offline?"): self.assertIn(words, told)
        self.grok.asked.clear(); self.nyx("run", "shop", "feedback", code=None); self.assertEqual(self.grok.asked, [])
        self.mcp.failing = True; said = self.nyx("run", "shop", "feedback", code=None); self.assertIn("its tool answered with an error", said); self.assertEqual(self.grok.asked, []); self.assertRegex(self.nyx("status"), r"items +1 done")
        self.assertEqual({call for call in map(json.dumps, self.mcp.called)}, {json.dumps(["list_reviews", {"stars": 1}])})


if __name__ == "__main__":
    unittest.main()
