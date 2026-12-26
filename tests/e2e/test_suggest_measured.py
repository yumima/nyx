# SPDX-License-Identifier: AGPL-3.0-only
"""The owner takes one suggestion and not the other: the report says how often they agreed, and a trial on the past says how often the engine is right."""
import unittest
import world

PLANNER = '''[jobs.planner]
enabled = true
purpose = "plan what the owner asks"
reads = ["owner"]
makes = ["item"]
mode = "draft"
schedule = "on_new"
'''


def says(words):
    if "The answers offered" in words: return {"answer": "1", "why": "It is small and was asked for.", "wrong_if": "the colour was agreed with a customer", "missing": ""}
    if '{"proposals"' in words: return {"proposals": [{"kind": "item", "content": {"title": f"Paint the sign {'azure' if 'azure' in words else 'scarlet'}", "spec": "Write the colour into sign.txt."}}]}
    return {"ok": True}


class Measured(world.World):
    def test_suggestions_are_held_against_the_owners_answers_and_tried_on_the_past(self):
        settings = self.app / ".nyx/app.toml"; settings.write_text(world.APP.replace('reads = ["owner"]', 'reads = ["owner", "planner"]') + PLANNER)
        (self.app / ".nyx/jobs/planner.md").write_text("Plan what is asked.\n"); (self.app / ".nyx/cases/planner.toml").write_text('[[case]]\ninput = "Make the price 12."\nmakes = 1\n'); self.merge()
        self.grok.says = says; self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        with open(self.config / "host.toml", "a") as host: host.write('\n[applications.shop]\nplans = "ask"\n')
        for colour in ("azure", "scarlet"): self.nyx("ask", "shop", "planner", f"the sign should be {colour}")
        plans = {item["content"]["title"].split()[-1]: item["id"][:8] for item in self.items("item")}; self.assertEqual(set(plans), {"azure", "scarlet"})
        for id in plans.values(): self.assertIn("suggested by grok: Approve", self.nyx("suggest", id))
        self.nyx("approve", plans["azure"], typed=["y"]); self.nyx("reject", plans["scarlet"])
        self.assertIn("agreed with you in 1 of 2", self.nyx("report"))
        said = self.nyx("suggest", "--past", "shop", "item", typed=["no"], code=3); self.assertIn("nothing was asked", said); said = self.nyx("suggest", "--past", "shop", "item", typed=["grok"]); self.assertIn("right in 1 of 2", said); self.assertIn(f"{plans['scarlet']} Paint the sign scarlet: suggested Approve, and the answer was no", said); self.assertNotIn(plans["azure"], said)


if __name__ == "__main__":
    unittest.main()
