# SPDX-License-Identifier: AGPL-3.0-only
"""A model on this computer builds for a shop and reads, for a study, what was said of its changes: the fault that came back is named, and a lesson against it is proposed; and a told lesson is counted in what reviews found."""
import json, pathlib, re, sys, unittest, unittest.mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_engines, world
from test_reviewed_before import CRITIC, FINDING

FAULT, LESSON = "a price without its reason", "Write beside each price why it is that one."


def says(words):
    """What the model answers: the changes it is shown have one fault, and one lesson prevents it; else a change or its trial's word."""
    if "You look for faults that come back" in words: return {"proposals": [{"kind": "item", "content": {"kinds": [{"name": FAULT, "changes": re.findall(r'"id": "([0-9a-f]{8})"', words)}]}}]}
    if "You read what reviews found" in words: return {"proposals": [{"kind": "item", "content": {"has": [id for id, text in re.findall(r'"id": "([0-9a-f]{8})", "text": "([^"]*)"', words) if "nothing says why" in text]}}]}
    if "You study the mistakes" in words: return {"proposals": [{"kind": "item", "content": {"text": LESSON}}]}
    return test_engines.CHANGE if '{"write"' in words else {"ok": True}


class Study(world.World):
    def setUp(self):
        super().setUp(); held = unittest.mock.patch.object(test_engines, "says", says); held.start(); self.addCleanup(held.stop); self.here = test_engines.Here(self)
        self.begin(); host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\n' + self.here.table); self.nyx("connect", "engine", test_engines.HERE)
    def built(self, words):
        """The owner asks for a change, and it waits: its id."""
        self.nyx("ask", "shop", "builder", words); (change,) = self.items("pull-request"); return change["id"]
    def test_a_fault_that_came_back_in_three_changes_gives_a_lesson_that_waits(self):
        ids = []
        for n in range(3):
            if n: self.assertIn("no fault that returns", self.nyx("study", "shop", "builder"))
            id = self.built(f"Make the price 12, number {n}."); self.nyx("judge", id[:8], "wrong", f"it does not say why, number {n}"); self.nyx("reject", id[:8]); ids.append(id[:8])
        said = self.nyx("study", "shop", "builder"); (line,) = [line for line in said.splitlines() if line.startswith("came back in 3 changes")]; self.assertIn(FAULT, line)
        for id in ids: self.assertIn(id, line)
        source = re.search(rf"proposed (nyx-\w+): {re.escape(LESSON)}", said)[1]; self.assertIn("not tested: each try of one of its cases is a coding task", said)
        listed = self.nyx("lessons"); self.assertIn(f"for a fault that came back in 3 changes: {FAULT}", listed); (one,) = [line for line in listed.splitlines() if LESSON in line]; self.assertIn("proposed", one); self.assertIn("on its cases: not tested", listed)
        self.assertIn("told only after a clear win", self.nyx("lesson", source, "tell", code=None)); self.assertIn("proposed", [line for line in self.nyx("lessons").splitlines() if LESSON in line][0]); self.assertNotIn(FAULT, self.nyx("log", "--json"))

    def test_a_told_lesson_is_counted_in_the_reviewed_changes_and_stays_told(self):
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('makes = ["pull-request"]\n', 'makes = ["pull-request"]\nreviewed_by = "critic"\n') + CRITIC)
        (self.app / ".nyx/jobs/critic.md").write_text("Look closely.\n"); (self.app / ".nyx/cases/critic.toml").write_text('[[case]]\ninput = "A change."\nmakes = 1\n'); self.merge()
        self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); studied = []
        def reads(words): studied.append("You read what reviews found" in words or "You look for faults" in words); return {"proposals": [{"kind": "report", "content": {"findings": [FINDING]}}]}
        self.grok.says = reads; first = self.built("Make the price 12."); self.nyx("judge", first[:8], "wrong", "nobody can tell why it is 12"); self.nyx("lesson", first[:8], "tell", code=None); self.nyx("reject", first[:8])
        self.assertIn("no reviewed change was counted yet", self.nyx("lessons")); self.built("Make the price 12, once more."); said = self.nyx("study", "shop", "builder")
        words = "its fault: 1 of 1 changes before it, 1 of 1 since; with fewer than 10 since, too few to tell"; self.assertIn(f"counted {first[:8]}: {words}", said); listed = self.nyx("lessons"); self.assertIn(words, listed); self.assertIn("told", next(line for line in listed.splitlines() if line.startswith(first[:8])))
        self.assertTrue(studied); self.assertFalse(any(studied))   # the engine outside read the changes, and was asked nothing for the study


if __name__ == "__main__":
    unittest.main()
