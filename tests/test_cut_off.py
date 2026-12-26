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
        self.assertEqual([line["reason"] for line in lines], [f"{engines.CUT}, for one input alone: nothing was made from it"])


if __name__ == "__main__":
    unittest.main()
