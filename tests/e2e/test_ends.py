# SPDX-License-Identifier: AGPL-3.0-only
"""How the work ended and what a merged change cost, end to end: one asking is built and merged, one ends with an agent
that gives up, and one look falls under a stop; the report and the status say so."""
import pathlib, re, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

FAILS = '#!/usr/bin/env python3\nimport sys\nprint("I give up")\nsys.exit(1)\n'


class Ends(world.World):
    def test_the_report_and_the_status_say_how_the_work_ended_and_what_a_merged_change_cost(self):
        self.begin(); self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nproposals = "open"\nreview_rule = "waived"\n')
        self.nyx("ask", "shop", "builder", "Make the price 12."); (one,) = self.items("pull-request"); self.merge(one["content"]["branch"]); self.nyx("run", "--once"); self.assertEqual(self.items("pull-request"), [])
        (self.home / ".local/bin/claude").write_text(FAILS); self.nyx("ask", "shop", "builder", "Make the price 11.", code=None)
        said = " ".join(self.nyx("report", "shop").split()); words = re.search(r"ended: (1 done, \d+ got nowhere)", said); self.assertTrue(words, said)
        self.assertRegex(said, r"\d+ askings? for 1 merged, \d+\.\d for each")
        self.assertIn(f"builder: ended {words[1]} in the last 7 days", " ".join(self.nyx("status").split()))
        self.nyx("stop"); self.nyx("run", "--once", code=None); self.assertIn("ended 1 stopped in the last 7 days", " ".join(self.nyx("status", "shop").split()))


if __name__ == "__main__":
    unittest.main()
