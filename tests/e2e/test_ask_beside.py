# SPDX-License-Identifier: AGPL-3.0-only
"""An asking in a terminal while `nyx run` runs, end to end: the terminal shows what was made of it, the engine was asked for it once, and the loop goes on."""
import pathlib, subprocess, sys, time, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world
from test_instead import PLANNER   # the text alone: its class is not named here, or its journey would run again


class AskBeside(world.World):
    def test_the_terminal_shows_what_was_made_while_the_loop_runs(self):
        self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); (self.app / ".nyx/app.toml").write_text((self.app / ".nyx/app.toml").read_text() + PLANNER)
        (self.app / ".nyx/jobs/planner.md").write_text("Plan what is asked.\n"); (self.app / ".nyx/cases/planner.toml").write_text('[[case]]\ninput = "A new price."\nmakes = 1\n'); self.merge(); heard = []
        self.grok.says = lambda words: heard.append(words) or {"proposals": [{"kind": "item", "content": {"title": "Make the price 12."}}]}
        loop = subprocess.Popen([sys.executable, str(world.ROOT / "nyx.py"), "run"], env=self.env, cwd=self.home, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            until = time.monotonic() + 30
            while not list(self.data.glob("loop.*")) and time.monotonic() < until: time.sleep(0.05)
            said = self.nyx("ask", "shop", "planner", "Plan a new price."); self.assertRegex(said, r"(?m)^[0-9a-f]{8}  Make the price 12\.$"); self.assertIsNone(loop.poll())
        finally: loop.terminate(); loop.wait(90)
        self.assertEqual(len([words for words in heard if "Plan a new price." in words]), 1)


if __name__ == "__main__":
    unittest.main()
