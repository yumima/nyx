# SPDX-License-Identifier: AGPL-3.0-only
"""A change while the main branch's own tests fail, end to end: it is proposed and waits, the owner mends the main branch, and it is tested again together with it."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

FAILS = "printf 'FAIL: test_old (m.A.test_old)\\n\\nFAILED (failures=1)\\n'\nexit 1\n"


class SameFail(world.World):
    def test_a_change_waits_for_the_main_branchs_tests_and_is_tested_with_them_once_they_pass(self):
        mended = (self.app / "test.sh").read_text(); (self.app / "test.sh").write_text(FAILS); self.merge()
        self.begin(); self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nproposals = "open"\nreview_rule = "waived"\n')
        plain = lambda text: " ".join(text.split())
        self.nyx("ask", "shop", "builder", "Make the price 12."); (change,) = self.items("pull-request"); id = change["id"][:8]
        self.assertIn("it waits until the main branch's tests pass", plain(self.nyx("show", id))); self.assertIn("The main branch's own tests fail, and the same ones fail with this change", plain(self.nyx("inbox")))
        (self.app / "test.sh").write_text(mended); self.merge()
        self.assertIn("passed together with the main branch", plain(self.nyx("suggest", "--goals", "shop")))
        shown = plain(self.nyx("show", id)); self.assertIn("passed together with the main branch: Totals: 1 passed, 0 failed", shown); self.assertEqual(self.git("show", "origin/main:price.txt"), "10")


if __name__ == "__main__":
    unittest.main()
