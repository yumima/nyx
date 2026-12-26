# SPDX-License-Identifier: AGPL-3.0-only
"""The owner asks the chief at the page: sealed, answered in the talk, stopped with a button, and nothing of the main branch changed."""
import re, time, unittest
import test_chief_asked, world

SLOW = test_chief_asked.CHIEF.replace('print("the price is"', 'if "TAKE LONG" in sys.argv[2]:\n    import time; time.sleep(120)\nprint("the price is"', 1)


class ChiefPage(world.World):
    def test_the_owner_asks_the_chief_at_the_page_and_stops_it_there(self):
        self.agent(); (self.home / ".local/bin/claude").write_text(SLOW); self.begin(); self.nyx("connect", "engine", "claude-code-strong")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\nchief = "claude-code-strong"\n')
        before = self.git("rev-parse", "origin/main", "HEAD"); _, ask = self.page()
        def until(*words):
            end = time.monotonic() + 60
            while not all(word in (shown := ask("GET", "/chief?only=shop&part=talk")[1]) for word in words):
                self.assertLess(time.monotonic(), end, shown); time.sleep(0.3)
            return shown
        status, shown = ask("GET", "/chief?only=shop"); self.assertEqual(status, 200); token = re.search(r'name="token" value="([^"]+)"', shown)[1]
        self.assertEqual(ask("POST", "/chief-ask", token="made-up", only="shop", text="What is the price?")[0], 403)
        self.assertEqual(ask("POST", "/chief-ask", token=token, only="shop", text="What is the price?")[0], 303)
        self.assertIn("--strict-mcp-config", until("the price is 10", "ready"))
        self.assertEqual(ask("POST", "/chief-ask", token=token, only="shop", text="TAKE LONG")[0], 303); until("Answering", 'content="2"')
        self.assertEqual(ask("POST", "/chief-stop", token=token, only="shop")[0], 303); self.assertNotIn('http-equiv="refresh"', until("it was stopped", "Send again"))
        self.assertEqual(self.git("rev-parse", "origin/main", "HEAD"), before); self.assertEqual(self.git("status", "--porcelain"), ""); self.assertEqual((self.app / "price.txt").read_text(), "10\n")


if __name__ == "__main__":
    unittest.main()
