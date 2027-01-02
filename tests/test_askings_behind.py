# SPDX-License-Identifier: AGPL-3.0-only
"""An asking that runs out of time keeps none of those behind it waiting; and a program that reads the files has as long as one that codes."""
import pathlib, sys, tempfile, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, run, service
import test_again


class Behind(test_again.Base):
    def setUp(self):
        super().setUp(); self.asked = []
        for words in ("the long one", "the second", "the third"): self.assertEqual(service.ask(self.home, "example", "plan", words, "the-owner")["result"], "asked")
    def plans(self, error=None, on="the long one"):
        def engine(app, job, brief, inputs):
            (words,) = [one for one in ("the long one", "the second", "the third") if one in brief]; self.asked.append(words)
            if error and words == on: raise error
            return [{"kind": "item", "content": {"title": f"plan of {words}"}}]
        return engine
    def look(self, engine):
        self.asked.clear(); st = self.home.state(); st.db.execute("delete from ran"); st.db.close()   # no wait after a failure
        return run.cycle(self.home, {"plain": engine}, only=("example", "plan"))
    def titles(self): return sorted(one["content"]["title"] for one in self.state_items() if one["job"] == "plan")
    def states(self): return {one["text"]: one["state"] for one in service.asks(self.home)}

    def test_one_that_runs_out_of_time_keeps_no_other_waiting_and_is_tried_last(self):
        for error in (engines.Late("the coding engine was stopped after its time, 45 minutes"), engines.TooLong("what this job is told leaves no room")):
            with self.subTest(type(error)):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.look(self.plans(error)); self.assertEqual(self.asked, ["the long one", "the second", "the third"]); self.assertEqual(self.titles(), ["plan of the second", "plan of the third"])
                self.assertEqual(self.states(), {"the long one": "waiting", "the second": "done", "the third": "done"})
                (line,) = [line for line in service.log(self.home, limit=None) if line.get("stage") == "decide" and "the long one: " in str(line.get("reason"))]; self.assertEqual(line["result"], "skipped")
                service.ask(self.home, "example", "plan", "the second", "the-owner"); self.look(self.plans()); self.assertEqual(self.asked, ["the second", "the long one"])
                self.assertEqual(set(self.states().values()), {"done"})
    def test_a_stop_put_on_while_one_is_answered_holds_the_others_until_nyx_may_run_again(self):
        answers = self.plans()
        def engine(*given): self.home.stop_file.write_text(""); return answers(*given)
        self.look(engine); self.assertEqual(self.asked, ["the long one"]); self.home.stop_file.unlink()
        self.look(answers); self.assertEqual(self.asked, ["the second", "the third"]); self.assertEqual(set(self.states().values()), {"done"})
    def test_after_a_second_one_out_of_time_no_other_asking_is_begun(self):
        def engine(app, job, brief, inputs): self.asked.append(1); raise engines.Late("its time was up")
        self.look(engine); self.assertEqual(len(self.asked), 2)
    def test_one_that_was_too_long_does_not_hide_that_two_ran_out_of_time(self):
        service.ask(self.home, "example", "plan", "the fourth", "the-owner"); ends = [engines.TooLong("no room"), *[engines.Late("its time was up")] * 3]
        def engine(app, job, brief, inputs): self.asked.append(1); raise ends[len(self.asked) - 1]
        self.look(engine); self.assertEqual(len(self.asked), 3)
    def test_askings_that_always_run_out_of_time_keep_the_ordinary_work_from_nothing(self):
        self.settings('reads = ["owner"]\nmakes = ["item"]', 'reads = ["owner", "code"]\nmakes = ["item"]'); read = []
        def engine(app, job, brief, inputs):
            if any(one in brief for one in ("the long one", "the second", "the third")): raise engines.Late("its time was up")
            read.extend(one["id"] for one in inputs); return []
        self.look(engine); self.assertTrue(read)
    def test_what_was_read_beside_a_late_one_is_not_read_again(self):
        self.settings('reads = ["owner"]\nmakes = ["item"]', 'reads = ["owner", "code"]\nmakes = ["item"]'); read = []
        def engine(app, job, brief, inputs):
            if "the long one" in brief: raise engines.Late("its time was up")
            read.extend(one["id"] for one in inputs if "commit" in one or "@" in one["id"]); return []
        self.look(engine); self.assertTrue(read); read.clear(); self.look(engine); self.assertEqual(read, [])
    def test_other_work_that_always_fails_keeps_no_late_asking_from_its_turn(self):
        self.settings('reads = ["owner"]\nmakes = ["item"]', 'reads = ["owner", "code"]\nmakes = ["item"]'); turns = []
        def engine(app, job, brief, inputs):
            turns.append("asked" if "the long one" in brief else "other")
            if "the second" in brief or "the third" in brief: return []
            raise engines.Late("its time was up")
        self.look(engine); turns.clear(); self.look(engine); self.assertEqual(turns, ["other", "asked"])
    def test_what_was_read_stays_read_when_a_late_asking_then_fails_otherwise(self):
        self.settings('reads = ["owner"]\nmakes = ["item"]', 'reads = ["owner", "code"]\nmakes = ["item"]'); self.look(self.plans(engines.Late("its time was up"))); read = []
        (self.app / "more.py").write_text("x = 1\n"); self.commit("more")
        def engine(app, job, brief, inputs):
            if "the long one" in brief: raise engines.Failed("the model answered 503")
            read.extend(one["id"] for one in inputs); return []
        self.look(engine); self.assertTrue(read); read.clear(); self.look(engine); self.assertEqual(read, [])
    def test_a_second_cause_in_one_run_is_said_too(self):
        self.look(self.plans(engines.Late("its time was up"))); service.ask(self.home, "example", "plan", "the second", "the-owner")
        def engine(app, job, brief, inputs): raise engines.Late("its time was up") if "the second" in brief else engines.Failed("the sign-in is over")
        self.look(engine); self.assertTrue([line for line in service.log(self.home, limit=None) if line.get("stage") == "decide" and "the long one: the sign-in is over" in str(line.get("reason"))])
    def test_the_run_ends_as_one_that_failed(self):
        ((app, job, said),) = self.look(self.plans(engines.Late("its time was up"))); self.assertIn("its time was up", said)
        st = self.home.state(); self.assertFalse(st.last_ran("example", "plan")[1]); st.db.close()
    def test_an_engine_that_can_not_be_asked_is_not_asked_for_each_of_them(self):
        self.look(self.plans(engines.Failed("the model answered 503"))); self.assertEqual(self.asked, ["the long one"]); self.assertEqual(self.titles(), [])


class Time(unittest.TestCase):
    def test_a_program_that_reads_the_files_has_as_long_as_one_that_codes_and_an_answer_alone_has_less(self):
        given = []
        def coding(setting, longest=None):
            class Program:
                def say(self, task, folder, more=(), begun=None): given.append(longest); return "[]"
            return Program()
        with unittest.mock.patch.object(engines, "coding", coding), tempfile.TemporaryDirectory() as folder:
            once = engines.spoken({"kind": "model", "command": ["true", "{task}"], "looks": ["--read"]}, folder).once
            once("told", [{"role": "user", "content": "x"}]); once("told", [{"role": "user", "content": "x"}], folder=pathlib.Path(folder) / "copy")
        self.assertEqual(given, [engines.LONGEST_ANSWER, engines.LONGEST_CODING]); self.assertLess(engines.LONGEST_ANSWER, engines.LONGEST_CODING)


if __name__ == "__main__":
    unittest.main()
