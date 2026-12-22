# SPDX-License-Identifier: AGPL-3.0-only
"""run.told() sends a told lesson to any engine engine whose host table says runs = "local", without checking it is the
engine the cycle chose: DESIGN says a lesson goes to no engine outside this computer, but told() only asks the engine's
name, so naming an engine that is not in use hands a person's reason to an engine that never did the work."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service
import test_path


Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class LessonGoesOnlyToItsOwnEngine(Fixture):
    def test_a_told_lesson_reaches_only_the_engine_the_cycle_chose(self):
        heard = []
        engines = {"plain": lambda app, job, brief, inputs: heard.append(brief) or []}
        run.cycle(self.home, engines, only=("example", "notes"))                       # only notes runs; the lesson is for notes
        note = next(one for one in service.recent(self.home) if one["job"] == "notes")
        self.assertEqual(service.judge(self.home, note["id"], "wrong", "one commit is not news", "the-owner")["result"], "wrong")
        self.assertEqual(service.lesson(self.home, note["id"][:8], "tell", "the-owner")["result"], "told")

        st = self.home.state()
        application = run.applications(self.home)["example"]
        # A table for an engine that is not in use, and never runs a cycle: its runs value must not matter.
        not_in_use = {"engines": {"plain": {"kind": "model", "runs": "local"}, "ghost": {"kind": "model", "runs": "local"}}}
        self.assertIn("one commit is not news", run.told(st, application, "notes", not_in_use, "plain"))   # notes' own engine is told
        self.assertEqual(run.told(st, application, "notes", not_in_use, "ghost"), "")                     # an engine that did not do the work is told nothing
        self.assertEqual(run.told(st, application, "post", not_in_use, "plain"), "")                      # and the lesson is for notes alone
        st.db.close()


if __name__ == "__main__":
    unittest.main()
