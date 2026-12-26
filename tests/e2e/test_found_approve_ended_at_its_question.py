# SPDX-License-Identifier: AGPL-3.0-only
"""`nyx approve <id>` asks first, and an owner who ends the input there (Ctrl-D) is shown a Python traceback and the code 1, not that nothing was approved."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

PLANNER = '''[jobs.planner]
enabled = true
purpose = "plan what the owner asks"
reads = ["owner"]
makes = ["item"]
mode = "draft"
schedule = "on_new"
'''


class ApproveEndedAtItsQuestion(world.World):
    def test_ending_the_input_at_the_question_is_a_no_that_is_said(self):
        settings = self.app / ".nyx/app.toml"; settings.write_text(world.APP.replace('reads = ["owner"]', 'reads = ["owner", "planner"]') + PLANNER)
        (self.app / ".nyx/jobs/planner.md").write_text("Plan what is asked.\n"); (self.app / ".nyx/cases/planner.toml").write_text('[[case]]\ninput = "Make the price 12."\nmakes = 1\n'); self.merge()
        self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        with open(self.config / "host.toml", "a") as host: host.write('\n[applications.shop]\nplans = "ask"\n')
        self.grok.says = lambda words: {"proposals": [{"kind": "item", "content": {"title": "Make the price 12", "spec": "Write 12 into price.txt."}}]}
        self.nyx("ask", "shop", "planner", "the price should be 12"); (item,) = self.items("item"); id = item["id"][:8]
        self.assertIn("waiting: not approved", self.nyx("approve", id, typed=["n"], code=3))
        self.assertIn("waiting: not approved", self.nyx("approve", id, typed=["\x04"], code=3))   # Ctrl-D at the same question: no yes either, said the same way with the code for what is held
        (after,) = self.items("item"); self.assertEqual((after["id"], after["status"]), (item["id"], "waiting"))


if __name__ == "__main__":
    unittest.main()
