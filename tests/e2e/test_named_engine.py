# SPDX-License-Identifier: AGPL-3.0-only
"""The owner names the engine of one job with a command, sees it in the status, has the work done by it, and takes the name back."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class NamedEngine(world.World):
    def test_a_job_is_done_by_the_engine_named_for_it_and_by_no_other(self):
        self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nproposals = "open"\nreview_rule = "waived"\n')
        self.grok.says = lambda words: {"write": [{"path": "price.txt", "content": "11\n"}], "summary": "11 now"} if '{"write"' in words else {"ok": True}
        self.assertIn("builder draft (claude-code, by the order)", self.nyx("status"))

        self.assertIn("builder of shop is done by grok, and by no other engine", self.nyx("connect", "job", "shop", "builder", "grok"))
        self.assertIn("builder draft (grok, named)", self.nyx("status"))
        self.nyx("ask", "shop", "builder", "Make the price 11."); (change,) = self.items("pull-request"); self.git("fetch", "-q")
        self.assertEqual(self.git("show", f"origin/{change['content']['branch']}:price.txt"), "11")   # the coding agent would have made it 12

        before = host.read_text(); self.assertIn("'nobody' is not set up", self.nyx("connect", "job", "shop", "builder", "nobody", code=4)); self.assertEqual(host.read_text(), before)
        host.write_text(before.replace('builder = "grok"', 'builder = "nobody"')); self.assertNotEqual(host.read_text(), before)   # written there by hand
        said = self.nyx("check", code=1); self.assertIn("engine 'nobody', named for it in host.toml, is refused", said); self.assertIn("not set up on this computer", said)
        self.assertIn("skipped: ", self.nyx("ask", "shop", "builder", "Make the price 13.")); self.assertEqual([one["id"] for one in self.items("pull-request")], [change["id"]])   # no other engine takes it

        self.nyx("connect", "job", "shop", "builder", "--order"); self.assertIn("builder draft (claude-code, by the order)", self.nyx("status"))


if __name__ == "__main__":
    unittest.main()
