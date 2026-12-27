# SPDX-License-Identifier: AGPL-3.0-only
"""A planner that is asked again, end to end: it is told that its earlier plan came to nothing, why, and that it was withdrawn."""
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


class PlansBefore(world.World):
    def test_the_planner_is_told_why_nothing_came_of_the_plan_that_was_withdrawn(self):
        self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nplans = "ask"\n')
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('reads = ["owner"]', 'reads = ["owner", "planner"]') + PLANNER)
        (self.app / ".nyx/jobs/planner.md").write_text("Plan what is asked.\n"); (self.app / ".nyx/cases/planner.toml").write_text('[[case]]\ninput = "A new price."\nmakes = 1\n')
        self.merge(); self.assertIn("shop: ok", self.nyx("check")); heard = []
        def says(words): heard.append(words); return {"proposals": [{"kind": "item", "content": {"title": "Make the price 12."}}]}
        self.grok.says = says
        self.nyx("ask", "shop", "planner", "Plan a new price."); (plan,) = self.items("item"); id = plan["id"][:8]; self.nyx("approve", id, typed=["y"])
        self.assertTrue(heard); self.assertNotIn("it changed no file", "".join(heard))
        agent = self.home / ".local/bin/claude"; agent.write_text('#!/usr/bin/env python3\nprint("what this needs is not there yet")\n')   # the build changes nothing
        self.nyx("run", "--once"); self.assertEqual(self.items("pull-request"), [])
        self.nyx("reject", id); heard.clear(); self.nyx("ask", "shop", "planner", "Plan the new price another way.")
        self.assertTrue(heard)
        for words in (id, "it changed no file", "it was withdrawn then"): self.assertIn(words, heard[-1])


if __name__ == "__main__":
    unittest.main()
