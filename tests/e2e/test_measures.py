# SPDX-License-Identifier: AGPL-3.0-only
"""What a merged change was worth and took, as `nyx report --measures` counts it from the record of a real run."""
import json, pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class Measures(world.World):
    def test_a_merged_change_is_counted_with_what_it_took_and_named(self):
        self.begin(); self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nproposals = "open"\nreview_rule = "waived"\n')
        self.nyx("ask", "shop", "builder", "Make the price 12."); (change,) = self.items("pull-request")
        self.merge(change["content"]["branch"]); self.nyx("run", "--once")
        said = self.nyx("report", "--measures", "shop"); self.assertIn("  changes merged (economy.merged): 1 | before: unknown: the record begins later\n", said); self.assertIn("(economy.asked): 1 for 1 merged change |", said); self.assertIn("unknown: Nyx does not record your minutes", said)
        self.assertIn(f"nyx show {change['id'][:8]}", self.nyx("report", "--measures", "shop", "--of", "economy.merged"))
        found = json.loads(self.nyx("report", "--measures", "shop", "--json")); (economy,) = [one for one in found["measures"] if one["key"] == "economy"]; figures = {one["key"]: one["now"] for one in economy["figures"]}
        self.assertEqual((figures["merged"]["count"], [one["item"] for one in figures["merged"]["from"]], figures["asked"]["count"]), (1, [change["id"]], 1))


if __name__ == "__main__":
    unittest.main()
