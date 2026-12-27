# SPDX-License-Identifier: AGPL-3.0-only
"""A plan done another way, end to end: the owner reads it, says in their own words what they want instead, and only the plan that came back and got their yes is built."""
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


class Instead(world.World):
    def test_the_owner_has_a_plan_made_another_way_and_the_change_is_made_from_the_new_one_alone(self):
        self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nplans = "ask"\n')
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('reads = ["owner"]', 'reads = ["owner", "planner"]') + PLANNER)
        (self.app / ".nyx/jobs/planner.md").write_text("Plan what is asked.\n"); (self.app / ".nyx/cases/planner.toml").write_text('[[case]]\ninput = "A new price."\nmakes = 1\n')
        self.merge(); self.assertIn("shop: ok", self.nyx("check")); heard = []
        def says(words): heard.append(words); return {"proposals": [{"kind": "item", "content": {"title": f"Make the price {14 if 'Make it 14.' in words else 12}."}}]}
        self.grok.says = says
        self.nyx("ask", "shop", "planner", "Plan a new price."); (old,) = self.items("item"); self.assertIn("Make the price 12.", self.nyx("show", old["id"][:8]))
        said = self.nyx("instead", old["id"][:8], "Make it 14."); self.assertIn("took its place", said)
        for words in ("Make it 14.", "Make the price 12.", "Plan a new price."): self.assertIn(words, heard[-1])
        (new,) = [one for one in self.items("item") if one["id"] != old["id"]]; self.assertEqual((new["status"], new["content"]["title"]), ("waiting", "Make the price 14."))
        self.assertIn("replaced", self.nyx("show", old["id"][:8])); self.nyx("run", "--once"); self.assertEqual(self.items("pull-request"), [])
        self.nyx("approve", new["id"][:8], typed=["y"]); self.nyx("run", "--once")
        (pull,) = self.items("pull-request"); self.assertEqual(pull["content"]["for"], new["id"]); self.assertNotIn("Make it 14.", self.nyx("log"))


if __name__ == "__main__":
    unittest.main()
