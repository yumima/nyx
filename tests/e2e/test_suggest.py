# SPDX-License-Identifier: AGPL-3.0-only
"""A plan waits for the owner, a strong engine outside suggests the answer, and the plan waits as before."""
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
    if "The answers offered" in words: return {"answer": "1", "why": "It is small and was asked for.", "wrong_if": "the price was agreed with a customer", "missing": ""}
    if '{"proposals"' in words: return {"proposals": [{"kind": "item", "content": {"title": "Make the price 12", "spec": "Write 12 into price.txt."}}]}
    return {"ok": True}


class Suggest(world.World):
    def test_a_waiting_plan_gets_a_suggestion_once_and_still_waits(self):
        settings = self.app / ".nyx/app.toml"; settings.write_text(world.APP.replace('reads = ["owner"]', 'reads = ["owner", "planner"]') + PLANNER)
        (self.app / ".nyx/jobs/planner.md").write_text("Plan what is asked.\n"); (self.app / ".nyx/cases/planner.toml").write_text('[[case]]\ninput = "Make the price 12."\nmakes = 1\n'); self.merge()
        self.grok.says = says; self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        with open(self.config / "host.toml", "a") as host: host.write('\n[applications.shop]\nplans = "ask"\n')
        self.nyx("ask", "shop", "planner", "the price should be 12")
        (item,) = self.items("item"); self.assertEqual(item["status"], "waiting")
        said = self.nyx("suggest", item["id"][:8]); self.assertIn("suggested by grok: Approve\nits reason: “It is small and was asked for.”\nnone of this kind is answered yet, so how good it is is not known\nwrong if, it says: “the price was agreed with a customer”", said)
        (after,) = self.items("item"); self.assertEqual((after["id"], after["status"]), (item["id"], "waiting"))
        asked = len(self.grok.asked); self.assertIn("suggested by grok: Approve", self.nyx("suggest", item["id"][:8])); self.assertEqual(len(self.grok.asked), asked)


if __name__ == "__main__":
    unittest.main()
