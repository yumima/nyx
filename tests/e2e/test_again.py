# SPDX-License-Identifier: AGPL-3.0-only
"""A plan of which no change came, end to end: it is in the inbox with why, and asked for again it becomes a pull request."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

PLANNER = '''[jobs.planner]
enabled = true
purpose = "plan what the owner asks"
reads = ["owner"]
makes = ["item"]
same = ["title"]
mode = "draft"
schedule = "on_new"
'''


class Again(world.World):
    def test_a_plan_whose_first_build_changes_nothing_is_built_when_it_is_asked_for_again(self):
        self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nplans = "ask"\n')
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('reads = ["owner"]', 'reads = ["owner", "planner"]') + PLANNER)
        (self.app / ".nyx/jobs/planner.md").write_text("Plan what is asked.\n"); (self.app / ".nyx/cases/planner.toml").write_text('[[case]]\ninput = "A new price."\nmakes = 1\n')
        self.merge(); self.assertIn("shop: ok", self.nyx("check"))
        self.grok.says = lambda words: {"proposals": [{"kind": "item", "content": {"title": "Make the price 12."}}]}
        self.nyx("ask", "shop", "planner", "Plan a new price."); (plan,) = self.items("item"); id = plan["id"][:8]; self.nyx("approve", id, typed=["y"])
        agent = self.home / ".local/bin/claude"; agent.write_text('#!/usr/bin/env python3\nprint("what this needs is not there yet")\n')   # the first build changes nothing
        self.nyx("run", "--once"); self.assertEqual(self.items("pull-request"), [])
        said = self.nyx("inbox")
        for words in (id, "builder took it up and no change came of it: it changed no file.", "Build it again: ", "Withdraw this plan: "): self.assertIn(words, said)
        agent.write_text(world.AGENT); self.assertIn("done: builder takes it up at its next run", self.nyx("again", id))
        self.nyx("run", "--once"); self.assertEqual(len(self.items("pull-request")), 1); self.assertNotIn("no change came of it", self.nyx("inbox"))
        self.assertIn("it became", self.nyx("again", id, code=4))


if __name__ == "__main__":
    unittest.main()
