# SPDX-License-Identifier: AGPL-3.0-only
"""The owner names an engine outside this computer in host.toml or by a tick on the page, and from the next asking on it is told the lesson they had told."""
import pathlib, re, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

REASON = "the price needs a reason beside it"


class LessonSent(world.World):
    def built(self, words):
        """The owner asks for a change: its id, and the files its branch holds."""
        self.nyx("ask", "shop", "builder", words); (change,) = self.items("pull-request"); return change["id"], self.git("ls-tree", "--name-only", change["content"]["branch"]).splitlines()
    def taught(self):
        """A shop whose work an agent outside this computer does, and one lesson the owner had told: its id."""
        self.begin(); self.agent(); self.nyx("connect", "engine", "claude-code"); self.host = self.config / "host.toml"; self.host.write_text(self.host.read_text() + '\n[applications.shop]\ntests = "open"\n')
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('visibility = "private"', 'visibility = "public"')); self.merge()
        agent = self.home / ".local/bin/claude"; agent.write_text(world.AGENT.removesuffix('print("done")\n') + f'if "{REASON}" in task: pathlib.Path("told.txt").write_text("told\\n")\nprint("done")\n')
        id, files = self.built("Make the price 12."); self.assertNotIn("told.txt", files)
        self.nyx("judge", id[:8], "wrong", REASON); self.nyx("lesson", id[:8], "tell", code=None); self.nyx("reject", id[:8]); return id
    def test_an_engine_is_told_a_lesson_once_the_owner_names_it(self):
        id = self.taught()
        second, files = self.built("Make the price 12, once more."); self.assertNotIn("told.txt", files); self.assertIn("told to no one", self.nyx("lessons")); self.nyx("reject", second[:8])
        self.host.write_text(self.host.read_text().replace('tests = "open"\n', 'tests = "open"\nlessons = ["claude-code"]\n'))
        _, files = self.built("Make the price 12, a third time."); self.assertIn("told.txt", files)
        self.assertIn("it reaches claude-code now", self.nyx("lessons"))
        (line,) = [line for line in self.nyx("log").splitlines() if re.search(r" lesson +sent ", line)]   # the log shows six letters of a stage
        self.assertIn(id, line); self.assertNotIn(REASON, line)
    def test_the_owner_ticks_it_on_the_team_view_and_takes_it_back(self):
        self.taught(); _, ask = self.page()
        def saved(ticked):
            """The owner opens the Team view and sends its form, as a browser does."""
            _, page = ask("GET", "/?only=shop&view=team"); form = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)">', page)); self.assertIn("offered.claude-code", form)
            self.assertEqual(ask("POST", "/team", **form, **({"lessons.claude-code": "yes"} if ticked else {}))[0], 303)
        saved(True); self.assertEqual(self.settings()["applications"]["shop"]["lessons"], ["claude-code"])
        id, files = self.built("Make the price 12, once more."); self.assertIn("told.txt", files); self.assertIn("it reaches claude-code now", self.nyx("lessons")); self.nyx("reject", id[:8])
        saved(False); self.assertEqual(self.settings()["applications"]["shop"]["lessons"], [])
        _, files = self.built("Make the price 12, a third time."); self.assertNotIn("told.txt", files); self.assertIn("told to no one", self.nyx("lessons"))


if __name__ == "__main__":
    unittest.main()
