# SPDX-License-Identifier: AGPL-3.0-only
"""A change whose tests this computer can't run, end to end: it is proposed once, with that said, and the next one is tested."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

COUNTS = 'import pathlib, sys\nwith (pathlib.Path.home() / ".claude/starts").open("a") as starts: starts.write("started\\n")\n'


class NotRun(world.World):
    def test_tests_that_cant_be_run_are_said_not_run_and_the_agent_is_not_asked_again(self):
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace("prepare = []", 'prepare = ["test ! -e $HOME/blocked"]')); self.merge()
        self.begin(); self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\n')
        agent, starts = self.home / ".local/bin/claude", self.home / ".claude/starts"; agent.write_text(world.AGENT.replace("import pathlib, sys\n", COUNTS))
        blocked = self.home / "blocked"; blocked.touch()
        self.nyx("ask", "shop", "builder", "Make the price 12."); (first,) = self.items("pull-request")
        said = " ".join(self.nyx("show", first["id"][:8]).split())
        for words in ("not run on this change: `test ! -e $HOME/blocked` failed (exit 1)", "It was the same on the main branch at that moment"): self.assertIn(words, said)
        self.assertEqual(starts.read_text().splitlines(), ["started"])
        blocked.unlink(); self.nyx("ask", "shop", "builder", "Make the price 12 after all.")
        (second,) = [one for one in self.items("pull-request") if one["id"] != first["id"]]
        self.assertIn("Totals: 1 passed, 0 failed, 0 didn't finish.", " ".join(self.nyx("show", second["id"][:8]).split()))


if __name__ == "__main__":
    unittest.main()
