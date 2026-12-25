# SPDX-License-Identifier: AGPL-3.0-only
"""A plan and its yes, end to end: withdrawn before the builder takes it up it is never built, and once it was built a no says what became of it."""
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


class Withdraw(world.World):
    def planned(self, words):
        """The one plan that waits after this asking, approved."""
        self.nyx("ask", "shop", "planner", words); (one,) = self.items("item"); self.nyx("approve", one["id"][:8], typed=["y"]); return one["id"][:8]
    def test_a_plan_is_withdrawn_before_it_is_built_and_not_after(self):
        self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nplans = "ask"\n')
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('reads = ["owner"]', 'reads = ["owner", "planner"]') + PLANNER)
        (self.app / ".nyx/jobs/planner.md").write_text("Plan what is asked.\n"); (self.app / ".nyx/cases/planner.toml").write_text('[[case]]\ninput = "A new price."\nmakes = 1\n')
        self.merge(); self.assertIn("shop: ok", self.nyx("check"))
        self.grok.says = lambda words: {"proposals": [{"kind": "item", "content": {"title": "Make the price 12."}}]}
        id = self.planned("Plan a new price."); self.assertIn("rejected", self.nyx("reject", id)); self.nyx("run", "--once")
        self.assertEqual(self.items("pull-request"), []); self.assertIn("rejected", self.nyx("show", id))
        again = self.planned("Plan the new price after all."); self.assertNotEqual(again, id); self.nyx("run", "--once")   # planned again, it is a plan of its own
        self.assertEqual(len(self.items("pull-request")), 1); self.assertIn("it became", self.nyx("reject", again, code=4))


if __name__ == "__main__":
    unittest.main()
