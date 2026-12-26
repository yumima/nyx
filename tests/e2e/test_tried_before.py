# SPDX-License-Identifier: AGPL-3.0-only
"""A plan that is built again, end to end: the agent is told why nothing came of it before, and what was said then."""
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
SAID = "what this needs is not there yet"
KEEPS = '''#!/usr/bin/env python3
"""A stand-in for a coding agent: it writes the task it was given into its change."""
import pathlib, sys
pathlib.Path("task.txt").write_text(sys.argv[sys.argv.index("-p") + 1])
print("done")
'''


class TriedBefore(world.World):
    def test_the_second_agent_is_told_why_the_first_came_to_nothing_and_what_it_said(self):
        self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nplans = "ask"\n')
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('reads = ["owner"]', 'reads = ["owner", "planner"]') + PLANNER)
        (self.app / ".nyx/jobs/planner.md").write_text("Plan what is asked.\n"); (self.app / ".nyx/cases/planner.toml").write_text('[[case]]\ninput = "A new price."\nmakes = 1\n')
        self.merge(); self.assertIn("shop: ok", self.nyx("check"))
        self.grok.says = lambda words: {"proposals": [{"kind": "item", "content": {"title": "Make the price 12."}}]}
        self.nyx("ask", "shop", "planner", "Plan a new price."); (plan,) = self.items("item"); id = plan["id"][:8]; self.nyx("approve", id, typed=["y"])
        agent = self.home / ".local/bin/claude"; agent.write_text(f'#!/usr/bin/env python3\nprint("{SAID}")\n')   # the first build changes nothing
        self.nyx("run", "--once"); self.assertEqual(self.items("pull-request"), [])
        agent.write_text(KEEPS); self.assertIn("done: builder takes it up at its next run", self.nyx("again", id))
        self.nyx("run", "--once"); self.assertEqual(len(self.items("pull-request")), 1)
        (branch,) = self.git("branch", "--list", "nyx/*", "--format=%(refname:short)").splitlines(); task = self.git("show", f"{branch}:task.txt")
        self.assertIn("it changed no file", task); self.assertIn(SAID, task)


if __name__ == "__main__":
    unittest.main()
