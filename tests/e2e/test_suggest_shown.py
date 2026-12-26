# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx's own look has a strong engine suggest an answer to a plan that waits; the inbox and the page lead with it, and only the owner's yes takes it."""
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
    if '{"proposals"' in words:
        price = "15" if "should be 15" in words else "12"
        return {"proposals": [{"kind": "item", "content": {"title": f"Make the price {price}", "spec": f"Write {price} into price.txt."}}]}
    return {"ok": True}


class SuggestShown(world.World):
    def test_what_waits_leads_with_a_suggestion_and_only_a_yes_takes_it(self):
        settings = self.app / ".nyx/app.toml"; settings.write_text(world.APP.replace('reads = ["owner"]', 'reads = ["owner", "planner"]') + PLANNER)
        (self.app / ".nyx/jobs/planner.md").write_text("Plan what is asked.\n"); (self.app / ".nyx/cases/planner.toml").write_text('[[case]]\ninput = "Make the price 12."\nmakes = 1\n'); self.merge()
        self.grok.says = says; self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        with open(self.config / "host.toml", "a") as host: host.write('\n[applications.shop]\nplans = "ask"\n')
        self.nyx("ask", "shop", "planner", "the price should be 12")
        (item,) = self.items("item"); short = item["id"][:8]; self.assertIn("it is asked for at Nyx's next look", self.nyx("inbox"))
        asked = len(self.grok.asked); self.assertIn(f"suggestion for {short}: suggested", self.nyx("suggest", "--due", "shop")); self.assertEqual(len(self.grok.asked), asked + 1)
        said = self.nyx("inbox")
        for words in ("suggested by grok: Approve", "its reason: “It is small and was asked for.”", f"to take it: nyx approve {short}", "It names no files"): self.assertIn(words, said)
        _, ask = self.page(); status, body = ask("GET", "/?view=needs"); self.assertEqual(status, 200); self.assertIn("Suggested: Approve", body)
        (after,) = self.items("item"); self.assertEqual((after["id"], after["status"], self.git("branch", "--list", "nyx/*")), (item["id"], "waiting", ""))
        with open(self.config / "host.toml", "a") as host: host.write("suggestions = 0\n")   # under the application's table, the last one there
        self.nyx("ask", "shop", "planner", "the price should be 15"); second = next(one for one in self.items("item") if one["id"] != item["id"])
        self.assertIn("switched off", second["suggestion"]["missing"]); asked = len(self.grok.asked)
        self.nyx("suggest", "--due", "shop"); self.assertEqual(len(self.grok.asked), asked)
        self.nyx("approve", short, typed=["y"]); self.assertEqual([one["id"] for one in self.items("item")], [second["id"]])


if __name__ == "__main__":
    unittest.main()
