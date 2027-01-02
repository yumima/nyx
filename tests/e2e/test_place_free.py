# SPDX-License-Identifier: AGPL-3.0-only
"""A finished change that waits for a place, end to end: the owner merges the one that is open, and `nyx run --places` opens the next; before that it opens nothing."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class PlaceFree(world.World):
    def test_the_second_is_opened_once_the_first_is_merged(self):
        text = (self.app / ".nyx/app.toml").read_text()
        (self.app / ".nyx/app.toml").write_text(text.replace("[limits]", "[limits]\nopen_pull_requests = 1") if "[limits]" in text else text + "\n[limits]\nopen_pull_requests = 1\n"); self.merge()
        self.begin(); self.agent(); host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nproposals = "open"\nreview_rule = "waived"\n')
        self.nyx("connect", "engine", "claude-code"); self.nyx("ask", "shop", "builder", "Make the price 12."); (one,) = self.items("pull-request"); self.nyx("ask", "shop", "builder", "Say ok in ok.txt.")
        (two,) = [each for each in self.items("pull-request") if each["id"] != one["id"]]; self.assertIn("open pull requests: 1 of 1", two["reason"])
        there = lambda: self.git("ls-remote", "--heads", "origin", f"refs/heads/{two['content']['branch']}"); self.assertEqual(self.nyx("run", "--places", "shop"), ""); self.assertEqual(there(), "")
        self.git("fetch", "-q", "origin", one["content"]["branch"]); self.git("checkout", "-q", "main"); self.merge("FETCH_HEAD"); self.assertIn("held: open for the authority", self.nyx("run", "--places", "shop")); self.assertIn(two["content"]["commit"], there())
        self.assertEqual([each["id"] for each in self.items("pull-request")], [two["id"]]); self.assertEqual(self.nyx("run", "--places", "shop"), "")


if __name__ == "__main__":
    unittest.main()
