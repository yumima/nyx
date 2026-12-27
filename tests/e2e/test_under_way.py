# SPDX-License-Identifier: AGPL-3.0-only
"""What else is under way in a pull request's files, end to end: `nyx show` of the first names the second, until that one is rejected."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class UnderWay(world.World):
    def test_the_first_names_the_second_until_it_is_rejected(self):
        self.begin(); self.agent(); host = self.config / "host.toml"
        host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nproposals = "open"\nreview_rule = "waived"\n')
        self.nyx("connect", "engine", "claude-code"); self.nyx("ask", "shop", "builder", "Make the price 12."); (one,) = self.items("pull-request")
        self.assertNotIn("Also under way", self.nyx("show", one["id"][:8]))
        self.nyx("ask", "shop", "builder", "Make the price 12."); (two,) = [each for each in self.items("pull-request") if each["id"] != one["id"]]
        self.assertRegex(self.nyx("show", one["id"][:8]), r'Also under way: .*"price\.txt"')
        self.nyx("reject", two["id"][:8]); self.assertNotIn("Also under way", self.nyx("show", one["id"][:8]))


if __name__ == "__main__":
    unittest.main()
