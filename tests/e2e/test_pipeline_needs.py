# SPDX-License-Identifier: AGPL-3.0-only
"""A plan that waits for its owner is theirs in the terminal, on the cards and in the Pipeline's list alike, and in none of them once it has its yes."""
import re, unittest
import world
from test_suggest_shown import PLANNER, says


class PipelineNeeds(world.World):
    def due(self, ask):
        """The ids of what needs the owner, as the cards show them and as the Pipeline's first group does."""
        cards, listed = ask("GET", "/?view=needs"), ask("GET", "/?view=pipeline"); self.assertEqual((cards[0], listed[0]), (200, 200))
        first = re.search(r"<main><nav><h3>(.*?)</h3>(.*?)(?:<h3>|</nav>)", listed[1], re.S); shown = re.findall(r'item=([^"&]+)"', first[2])
        self.assertEqual(first[1], "Needs you" if shown else "Nothing needs you")
        return re.findall(r'item=([^"&]+)" aria-label="Details: ', cards[1]), shown
    def test_a_plan_that_waits_is_the_owners_in_every_view_until_its_yes(self):
        settings = self.app / ".nyx/app.toml"; settings.write_text(world.APP.replace('reads = ["owner"]', 'reads = ["owner", "planner"]') + PLANNER)
        (self.app / ".nyx/jobs/planner.md").write_text("Plan what is asked.\n"); (self.app / ".nyx/cases/planner.toml").write_text('[[case]]\ninput = "Make the price 12."\nmakes = 1\n'); self.merge()
        self.grok.says = says; self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        with open(self.config / "host.toml", "a") as host: host.write('\n[applications.shop]\nplans = "ask"\n')
        self.nyx("ask", "shop", "planner", "the price should be 12"); (item,) = self.items("item"); short = item["id"][:8]
        said = self.nyx("inbox"); self.assertIn("needs you:", said); self.assertIn(short, said)
        _, ask = self.page(); self.assertEqual(self.due(ask), ([item["id"]], [item["id"]]))
        self.assertIn('<span class="tag open">1 needs you</span>', ask("GET", "/?view=agents")[1].split("<h3>Agents</h3>")[1])
        self.nyx("approve", short, typed=["y"])
        for shown in self.due(ask): self.assertNotIn(item["id"], shown)


if __name__ == "__main__":
    unittest.main()
