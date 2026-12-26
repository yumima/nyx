# SPDX-License-Identifier: AGPL-3.0-only
"""An answer that was cut off at its longest: what it was given is said to be skipped, holds up nothing behind it, and is never taken for an answer that found nothing."""
import json, pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, run, service
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class CutOff(Fixture):
    def notes(self, engine):
        run.cycle(self.home, {"plain": lambda app, job, brief, inputs: engine(inputs) if job == "notes" else []}, only=("example", "notes"))
        st = self.home.state()
        try: return [one["content"]["summary"] for one in st.items(app="example")]
        finally: st.db.close()
    def lines(self, result): return [line for line in service.log(self.home, limit=None) if line.get("job") == "notes" and line.get("stage") == "decide" and line["result"] == result]
    def files(self, *names):
        for name in names: (self.app / f"{name}.txt").write_text(f"about {name} " + "x" * 5000)   # each fills a batch of its own
        self.commit("more files")
    def test_what_is_behind_it_is_worked_on_and_it_is_said_and_not_asked_again(self):
        self.notes(lambda inputs: []); self.files("one", "two", "three"); asked = []
        def engine(inputs):
            words = json.dumps(inputs); asked.append(words)
            if "about two" in words: raise engines.CutOff(engines.CUT)
            return [{"kind": "item", "content": {"summary": name}} for name in ("one", "three") if f"about {name}" in words]
        self.assertEqual(sorted(self.notes(engine)), ["one", "three"]); self.assertEqual([line["reason"] for line in self.lines("skipped")], [f"{engines.CUT}, twice: nothing was made from what it was given"])
        self.assertIn(engines.CUT, next(one["last"] for one in service.jobs(self.home) if one["job"] == "notes"))   # what was left out stands in the job's last word
        before = len(asked); self.notes(engine); self.assertEqual(len(asked), before)
    def test_a_run_of_which_nothing_was_answered_is_skipped_and_not_one_that_made_nothing(self):
        def engine(inputs): raise engines.CutOff(engines.CUT)
        self.assertEqual(self.notes(engine), []); self.assertTrue(self.lines("skipped")); self.assertEqual(self.lines("done"), [])
        (one,) = [one for one in service.jobs(self.home) if one["job"] == "notes"]; self.assertEqual(service.standing(one, ""), "skipped")
    def test_an_interrupted_run_asks_again_only_for_what_was_not_answered(self):
        self.notes(lambda inputs: []); self.files("one", "two", "three"); asked, broken = [], [True]
        def engine(inputs):
            words = json.dumps(inputs)
            if "about three" in words and broken: raise engines.Failed("away")
            asked.append(words)
            if "about two" in words: raise engines.CutOff(engines.CUT)
            return []
        self.notes(engine); broken.clear(); self.notes(engine)
        self.assertEqual([sum(f"about {name}" in words for words in asked) for name in ("one", "two", "three")], [1, 1, 1]); self.assertEqual(sum("twice" in line["reason"] for line in self.lines("skipped")), 1)


if __name__ == "__main__":
    unittest.main()
