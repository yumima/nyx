# SPDX-License-Identifier: AGPL-3.0-only
"""A job with proof while the main branch's own tests fail, end to end: they run once, every view says why it waits, and they run again when a person runs it or the main branch moves."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

WORDS = "the main branch's own tests don't all pass on commit "


class MainFails(world.World):
    def test_a_job_with_proof_waits_and_runs_no_test_until_something_changes(self):
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('["sh test.sh"]', '["echo ran >> $HOME/count; sh test.sh"]').replace("[jobs.builder]", "[jobs.builder]\nproof = true"))
        (self.app / "price.txt").write_text("0\n"); self.merge()
        self.begin(); self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\n')
        count = self.home / "count"; count.unlink(missing_ok=True); ran = lambda: len(count.read_text().splitlines()) if count.exists() else 0
        plain = lambda text: " ".join(text.split())
        self.assertIn(WORDS, plain(self.nyx("ask", "shop", "builder", "Make the price 12.", code=None))); self.assertEqual(ran(), 1)
        for _ in range(2): self.assertIn(WORDS, plain(self.nyx("run", "--once"))); self.assertEqual(ran(), 1)
        self.assertIn(f"builder waits: {WORDS}", plain(self.nyx("status")))
        _, ask = self.page(); code, text = ask("GET", "/?only=shop&view=agents"); self.assertEqual(code, 200); self.assertIn(WORDS.replace("'", "&#x27;"), text)
        self.assertIn(WORDS, plain(self.nyx("run", "shop", "builder"))); self.assertEqual(ran(), 2); self.assertEqual(self.items("pull-request"), [])
        (self.app / "price.txt").write_text("10\n"); self.merge(); self.nyx("run", "--once")
        self.assertGreater(ran(), 2); self.assertNotIn("builder waits:", self.nyx("status"))


if __name__ == "__main__":
    unittest.main()
