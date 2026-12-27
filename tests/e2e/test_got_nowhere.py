# SPDX-License-Identifier: AGPL-3.0-only
"""A task its coding agent fails on three times, end to end: it is started no more, the inbox says why, and asked for again it becomes a pull request."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

FAILS = '''#!/usr/bin/env python3
import pathlib, sys
with (pathlib.Path.home() / ".claude/starts").open("a") as starts: starts.write("started\\n")
print("I give up")
sys.exit(1)
'''


class GotNowhere(world.World):
    def test_a_task_that_failed_three_times_waits_for_the_owner_and_is_built_when_it_is_asked_for_again(self):
        self.begin(); self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\n')
        agent, starts = self.home / ".local/bin/claude", self.home / ".claude/starts"; agent.write_text(FAILS)
        tried = lambda: len(starts.read_text().splitlines()) if starts.exists() else 0
        self.nyx("ask", "shop", "builder", "Make the price 12.", code=None)
        for _ in range(3):
            if tried() < 3: self.nyx("run", "shop", "builder", code=None)
        self.assertEqual(tried(), 3); self.nyx("run", "shop", "builder", code=None); self.assertEqual(tried(), 3)
        (one,) = self.items("item"); id = one["id"][:8]; said = " ".join(self.nyx("inbox").split())
        for words in (id, "builder got nowhere with it: the coding engine ended with 1: I give up", "3 times in a row", "Build it again: ", "nyx connect job shop builder <engine>", "Withdraw this plan: "): self.assertIn(words, said)
        agent.write_text(world.AGENT); self.assertIn("done: builder takes it up at its next run", self.nyx("again", id))
        self.nyx("run", "shop", "builder"); self.assertEqual(len(self.items("pull-request")), 1); self.assertNotIn("got nowhere", self.nyx("inbox"))


if __name__ == "__main__":
    unittest.main()
