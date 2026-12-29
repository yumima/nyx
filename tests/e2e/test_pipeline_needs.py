# SPDX-License-Identifier: AGPL-3.0-only
"""A plan that waits is the owner's in the terminal, on the cards and first in the Pipeline's list, and after its yes in none of them."""
import unittest
import world
from test_suggest_shown import PLANNER, says


class PipelineNeeds(world.World):
    def test_a_plan_that_waits_needs_the_owner_everywhere_until_its_yes(self):
        settings = self.app / ".nyx/app.toml"; settings.write_text(world.APP.replace('reads = ["owner"]', 'reads = ["owner", "planner"]') + PLANNER)
        (self.app / ".nyx/jobs/planner.md").write_text("Plan what is asked.\n"); (self.app / ".nyx/cases/planner.toml").write_text('[[case]]\ninput = "Make the price 12."\nmakes = 1\n'); self.merge()
        self.grok.says = says; self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        with open(self.config / "host.toml", "a") as host: host.write('\n[applications.shop]\nplans = "ask"\n')
        self.nyx("ask", "shop", "planner", "the price should be 12"); (item,) = self.items("item"); id = item["id"]
        _, ask = self.page()
        def first():
            """The first group of the Pipeline's list."""
            status, body = ask("GET", "/?view=pipeline"); self.assertEqual(status, 200); return body.partition("<nav>")[2].split("<h3>")[1]
        said = self.nyx("inbox"); self.assertIn("needs you:", said); self.assertIn(id[:8], said.partition("goes on by itself")[0])
        body = ask("GET", "/?view=needs")[1]; self.assertEqual(body.count('class="wanted"'), 1); self.assertIn(f"item={id}", body.partition('class="wanted"')[2])
        self.assertTrue(first().startswith("Needs you</h3>")); self.assertIn(f"item={id}", first()); self.assertIn("<small>Build this task?", first())
        self.nyx("approve", id[:8], typed=["y"])
        self.assertNotIn(f"item={id}", ask("GET", "/?view=needs")[1].partition('class="wanted"')[2].partition("</section>")[0])
        left = first(); self.assertFalse(left.startswith("Needs you</h3>") and f"item={id}" in left)


if __name__ == "__main__":
    unittest.main()
