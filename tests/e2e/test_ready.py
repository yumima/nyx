# SPDX-License-Identifier: AGPL-3.0-only
"""From an application that was just added to one that is built: `nyx ready` names each next step until a change was merged."""
import html, json, pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class Ready(world.World):
    def test_building_works_once_a_pull_request_was_merged_and_until_then_the_next_step_is_said(self):
        self.begin(); said = self.nyx("ready", "shop")
        for line in ("  build    not yet\n", "  market   not asked for\n", "  operate  not asked for\n"): self.assertIn(line, said)
        self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nproposals = "open"\nreview_rule = "waived"\n')
        self.nyx("cases", str(self.app)); said = self.nyx("ready", "shop")
        self.assertEqual([line for line in said.splitlines() if line.startswith("    - ")], ["    - a merged pull request: never tried for real"], said); self.assertIn('nyx ask shop builder "<words>"', said)
        self.nyx("ask", "shop", "builder", "Make the price 12."); (change,) = self.items("pull-request")
        said = self.nyx("ready", "shop"); self.assertIn("  build    not yet\n", said); self.assertIn(f"      nyx show {change['id'][:8]}\n", said)
        self.merge(change["content"]["branch"]); self.nyx("run", "--once")
        self.assertIn("  build    works: a pull request was merged on", self.nyx("ready", "shop"))
    def test_the_applications_page_says_the_same(self):
        self.begin(); page, ask = self.page()
        status, body = ask("GET", "/?view=applications&only=shop"); self.assertEqual(status, 200)
        for words in ("Is it ready?", "never tried for real"): self.assertIn(words, body)
        (one,) = json.loads(self.nyx("ready", "shop", "--json")); lacks = [lack["what"] for kind in one["kinds"] for lack in kind["missing"]]
        self.assertTrue(lacks)
        for what in lacks: self.assertIn(what, html.unescape(body))


if __name__ == "__main__":
    unittest.main()
