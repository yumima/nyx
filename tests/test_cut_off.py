# SPDX-License-Identifier: AGPL-3.0-only
"""An answer that was cut off at its longest: what was asked together is asked apart, and one input that stays too much holds up nothing behind it."""
import json, pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, run, service
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class CutOff(Fixture):
    def test_the_inputs_are_asked_apart_and_the_one_that_is_too_much_is_said_and_not_asked_again(self):
        run.cycle(self.home, {"plain": lambda *a: []}); asked = []
        for name in ("one", "two", "three", "four"): (self.app / f"{name}.txt").write_text(f"about {name}")
        self.commit("four files")
        def engine(app, job, brief, inputs):
            if job != "notes": return []
            words = json.dumps(inputs); asked.append(len(inputs))
            if len(inputs) > 1 or "about three" in words: raise engines.CutOff(engines.CUT)
            return [{"kind": "item", "content": {"summary": words}}]
        run.cycle(self.home, {"plain": engine}, only=("example", "notes"))
        st = self.home.state(); made = " ".join(json.dumps(one["content"]) for one in st.items(app="example")); st.db.close()
        for name in ("one", "two", "four"): self.assertIn(f"about {name}", made)
        self.assertNotIn("about three", made); self.assertGreater(max(asked), 1)
        lines = [line for line in service.log(self.home, limit=None) if line.get("job") == "notes" and line["result"] == "skipped"]
        self.assertEqual([line["reason"] for line in lines], [f"{engines.CUT}, for an input alone: nothing was made from it"])
    def notes(self, engine):
        run.cycle(self.home, {"plain": lambda app, job, brief, inputs: engine(app, job, brief, inputs) if job == "notes" else []}, only=("example", "notes"))
        st = self.home.state()
        try: return [one["content"]["summary"] for one in st.items(app="example")]
        finally: st.db.close()
    def lines(self, result): return [line for line in service.log(self.home, limit=None) if line.get("job") == "notes" and line.get("stage") == "decide" and line["result"] == result]
    def test_a_run_of_which_nothing_was_answered_is_skipped_and_not_one_that_made_nothing(self):
        def engine(app, job, brief, inputs): raise engines.CutOff(engines.CUT)
        self.assertEqual(self.notes(engine), []); self.assertTrue(self.lines("skipped")); self.assertEqual(self.lines("done"), [])
    def test_what_was_answered_is_kept_when_a_later_part_fails(self):
        run.cycle(self.home, {"plain": lambda *a: []}); asked = []
        for name in ("one", "two", "three"): (self.app / f"{name}.txt").write_text(f"about {name}")
        self.commit("three files")
        def engine(app, job, brief, inputs):
            asked.append(len(inputs))
            if len(inputs) == 4: raise engines.CutOff(engines.CUT)
            if len(asked) == 3: raise engines.Failed("the cap is reached")
            return [{"kind": "item", "content": {"summary": f"part {len(asked)}"}}]
        self.assertEqual(self.notes(engine), []); self.assertIn("the cap is reached", [line["reason"] for line in self.lines("skipped")])
        self.assertEqual(self.notes(engine), ["part 2", "part 4"]); self.assertEqual(asked, [4, 2, 2, 2])   # neither the whole nor the half that was answered is asked again


if __name__ == "__main__":
    unittest.main()
