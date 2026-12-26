# SPDX-License-Identifier: AGPL-3.0-only
"""Which engine does well, end to end: two engines do the same job one after the other, one change is merged and one gets
a no, and the report counts each for the engine that made it."""
import pathlib, re, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class EngineRecord(world.World):
    def test_the_report_counts_what_each_engine_made_apart(self):
        self.begin(); self.agent(); host = self.config / "host.toml"
        kept = host.read_text() + '\n[applications.shop]\ntests = "open"\nproposals = "open"\nreview_rule = "waived"\n'; host.write_text(kept)
        self.nyx("connect", "engine", "claude-code"); self.nyx("ask", "shop", "builder", "Make the price 12.")
        (one,) = self.items("pull-request"); self.assertIn("made with claude-code (claude -p", self.nyx("show", one["id"][:8]))
        self.merge(one["content"]["branch"]); self.nyx("run", "--once"); self.assertEqual(self.items("pull-request"), [])
        host.write_text(kept); self.grok.says = lambda words: {"write": [{"path": "price.txt", "content": "11\n"}], "summary": "The price is 11 now."} if '{"write"' in words else {"ok": True}
        self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); self.nyx("ask", "shop", "builder", "Make the price 11.")
        (two,) = self.items("pull-request"); self.assertIn("made with grok (grok-e2e)", self.nyx("show", two["id"][:8])); self.nyx("reject", two["id"][:8])
        said = self.nyx("report"); self.assertRegex(said, r"shop · builder: 1 right, 1 wrong; .*too few")
        for name, word in (("claude-code", "1 right"), ("grok", "1 wrong")):
            (line,) = re.findall(rf"^  with {name} \(.*$", said, re.M); self.assertIn(f": {word}; ", line); self.assertIn("too few", line)


if __name__ == "__main__":
    unittest.main()
