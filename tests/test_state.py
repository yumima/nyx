# SPDX-License-Identifier: AGPL-3.0-only
"""State: an action happens once, a saved step isn't run again, one lock, and demotions only tighten."""
import pathlib, sys, tempfile, time, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import state


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.folder = pathlib.Path(self.dir.name)
        self.s = state.State(self.folder / "state.db"); self.calls = []
    def tearDown(self): self.s.db.close(); self.dir.cleanup()
    def do(self):
        self.calls.append(1); return {"url": "pr/1"}
    def crash(self): raise RuntimeError("power cut")


class Once(Base):
    def test_the_same_action_sent_twice_happens_once(self):
        for _ in range(2):
            self.assertEqual(self.s.once("a1", "app", "fix", "pull-request", self.do), {"url": "pr/1"})
        self.assertEqual(len(self.calls), 1)
    def test_it_survives_a_restart(self):
        self.s.once("a1", "app", "fix", "pull-request", self.do)
        again = state.State(self.folder / "state.db")
        self.assertEqual(again.once("a1", "app", "fix", "pull-request", self.do), {"url": "pr/1"}); again.db.close()
        self.assertEqual(len(self.calls), 1)
    def test_after_a_crash_halfway_it_is_unknown_and_never_repeated(self):
        with self.assertRaises(RuntimeError): self.s.once("a1", "app", "fix", "reply", self.crash)
        with self.assertRaises(state.Unknown): self.s.once("a1", "app", "fix", "reply", self.do)
        self.assertEqual(self.calls, []); self.assertEqual(self.s.unknown(), ["a1"])
    def test_after_a_crash_it_looks_outside_first(self):
        with self.assertRaises(RuntimeError): self.s.once("a1", "app", "fix", "reply", self.crash)
        self.assertEqual(self.s.once("a1", "app", "fix", "reply", self.do, find=lambda id: {"url": "found"}), {"url": "found"})
        self.assertEqual(self.calls, []); self.assertEqual(self.s.unknown(), [])
    def test_after_a_crash_it_acts_when_nothing_is_found_outside(self):
        with self.assertRaises(RuntimeError): self.s.once("a1", "app", "fix", "reply", self.crash)
        self.assertEqual(self.s.once("a1", "app", "fix", "reply", self.do, find=lambda id: state.ABSENT), {"url": "pr/1"})
        self.assertEqual(len(self.calls), 1)
    def test_after_a_crash_a_look_that_cant_tell_leaves_it_unknown(self):
        with self.assertRaises(RuntimeError): self.s.once("a1", "app", "fix", "reply", self.crash)
        with self.assertRaises(state.Unknown): self.s.once("a1", "app", "fix", "reply", self.do, find=lambda id: None)
        self.assertEqual(self.calls, [])
    def test_an_id_comes_from_the_inputs(self):
        one = state.action_id("app", "fix", "reply", {"to": 7, "text": "x"})
        self.assertEqual(one, state.action_id("app", "fix", "reply", {"text": "x", "to": 7}))
        self.assertNotEqual(one, state.action_id("app", "fix", "reply", {"to": 8, "text": "x"}))
        self.assertNotEqual(one, state.action_id("other", "fix", "reply", {"to": 7, "text": "x"}))
    def test_started_actions_are_counted_for_the_limits(self):
        start = time.time()
        self.s.once("a1", "app", "fix", "pull-request", self.do); self.s.once("a2", "other", "fix", "pull-request", self.do)
        with self.assertRaises(RuntimeError): self.s.once("a3", "app", "fix", "pull-request", self.crash)
        self.assertEqual(self.s.started_since("pull-request", start), 3)   # the one that may have happened counts
        self.assertEqual(self.s.started_since("pull-request", start, "app"), 2)
        self.assertEqual(self.s.started_since("pull-request", time.time() + 60), 0)
    def test_a_job_is_handed_each_input_once(self):
        self.assertEqual(self.s.unseen("app", "fix", ["a", "b"]), ["a", "b"])
        self.s.saw("app", "fix", ["a"])
        self.assertEqual(self.s.unseen("app", "fix", ["a", "b"]), ["b"]); self.assertEqual(self.s.unseen("app", "other", ["a"]), ["a"])


class Steps(Base):
    def test_a_saved_step_is_not_run_again(self):
        for _ in range(2): self.assertEqual(self.s.step("run1", "sorted", self.do), {"url": "pr/1"})
        self.assertEqual(len(self.calls), 1)
    def test_a_failed_step_is_not_saved(self):
        with self.assertRaises(RuntimeError): self.s.step("run1", "sorted", self.crash)
        self.assertEqual(self.s.step("run1", "sorted", self.do), {"url": "pr/1"})
    def test_runs_are_apart(self):
        self.s.step("run1", "sorted", self.do); self.s.step("run2", "sorted", self.do)
        self.assertEqual(len(self.calls), 2)


class Lock(Base):
    def test_a_second_holder_is_refused(self):
        state.WAIT = 0   # whoever holds it here is this test: nothing is gained by waiting
        with state.lock(self.folder):
            with self.assertRaises(state.Busy):
                with state.lock(self.folder): self.fail("two cycles ran at once")
    def test_a_second_holder_waits_a_little_before_it_is_refused(self):
        import threading, time
        state.WAIT = 2
        try:
            def held(seconds):
                with state.lock(self.folder): ready.set(); time.sleep(seconds)
            ready = threading.Event(); first = threading.Thread(target=held, args=(0.1,)); first.start(); ready.wait()
            with state.lock(self.folder): pass                                   # let go within the wait: taken
            first.join(); state.WAIT = 0.1
            ready = threading.Event(); first = threading.Thread(target=held, args=(0.4,)); first.start(); ready.wait()
            with self.assertRaises(state.Busy):
                with state.lock(self.folder): self.fail("two held it at once")
            first.join()
        finally: state.WAIT = 0
    def test_the_lock_is_let_go_for_long_work_and_taken_again_after(self):
        import threading
        def other(found):
            try:
                with state.lock(self.folder): found.append("taken")
            except state.Busy: found.append("held")
        def ask():
            found = []; thread = threading.Thread(target=other, args=(found,)); thread.start(); thread.join(); return found
        state.WAIT = 0
        with state.away(self.folder): pass                                        # whoever doesn't hold it does the work as they are
        with state.lock(self.folder):
            self.assertEqual(ask(), ["held"])
            with state.away(self.folder):
                self.assertEqual(ask(), ["taken"])
                with state.lock(self.folder): self.assertEqual(ask(), ["held"])    # taken for a moment by the one who is away from it
                self.assertEqual(ask(), ["taken"])
            self.assertEqual(ask(), ["held"])                                     # and held again once the work is done
        self.assertEqual(ask(), ["taken"]); self.assertEqual(state.HELD, {})
    def test_one_cycle_at_a_time_works_on_an_application_and_applications_dont_wait_for_each_other(self):
        with state.working(self.folder, "shop"):
            with self.assertRaises(state.Busy):
                with state.working(self.folder, "shop"): self.fail("two worked on one application at once")
            with state.working(self.folder, "another/shop"): pass                 # any name: it is no part of a path
        with state.working(self.folder, "shop"): pass
    def test_it_is_free_again_afterwards(self):
        with state.lock(self.folder): pass
        with state.lock(self.folder): pass


class Demotions(Base):
    def test_a_demotion_is_what_the_guard_reads(self):
        self.s.demote("app", "fix", "draft", "a reply was undone")
        self.assertEqual(self.s.demoted("app"), {"fix": "draft"}); self.assertEqual(self.s.demoted("other"), {})
    def test_a_demotion_only_tightens(self):
        self.s.demote("app", "fix", "shadow", "harm"); self.s.demote("app", "fix", "approve", "later")
        self.assertEqual(self.s.demoted("app"), {"fix": "shadow"})
        self.s.demote("app", "fix", "shadow", "again")
    def test_an_unknown_mode_is_refused(self):
        with self.assertRaises(ValueError): self.s.demote("app", "fix", "boss", "x")
    def test_only_a_restore_lifts_it(self):
        self.s.demote("app", "fix", "shadow", "harm"); self.s.restore("app", "fix")
        self.assertEqual(self.s.demoted("app"), {})


class Approvals(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.state = state.State(pathlib.Path(self.dir.name) / "state.db")
    def tearDown(self): self.dir.cleanup()

    def test_a_yes_belongs_to_the_content_the_person_saw(self):
        self.state.approve("a1", {"text": "hello", "to": "the account"}, "the-owner")
        self.assertEqual(self.state.approved_by("a1", {"to": "the account", "text": "hello"}), ["the-owner"])
        self.assertEqual(self.state.approved_by("a1", {"text": "hello, and more", "to": "the account"}), [])
    def test_a_second_persons_yes_is_kept_beside_the_first(self):
        for who in ("the-owner", "a-partner", "the-owner"): self.state.approve("a1", "hello", who)
        self.assertEqual(self.state.approved_by("a1", "hello"), ["a-partner", "the-owner"])
    def test_old_steps_are_forgotten_with_what_they_hold(self):
        self.state.step("run1", "sorted", lambda: {"text": "a customer's words"})
        self.assertEqual(self.state.forget(time.time() + 1), 1)
        self.assertEqual(self.state.db.execute("select count(*) from steps").fetchone()[0], 0)
    def test_what_was_counted_is_read_for_the_lessons_asked_about_and_goes_with_a_lesson_that_is_gone(self):
        for source in ("one", "two"): self.state.lesson_proposed(source, "a", "j", "wrong", "why", "w", "m")
        for one in self.state.lessons(): [self.state.lesson_watched(one, item, True, had) for item, had in (("x", True), ("y", False), ("z", None), ("w", None))]
        self.assertEqual((self.state.watched(["one", "gone"]), self.state.watched([])), ({"one": {(True, True): 1, (True, False): 1, (True, None): 2}}, {})); self.assertEqual(self.state.counted("one"), {"x", "y", "z", "w"})
        self.state.db.execute("delete from lessons where source = 'one'"); self.state.forget(0); self.assertEqual({source for (source,) in self.state.db.execute("select source from watched")}, {"two"})
    def test_a_yes_to_one_action_is_not_a_yes_to_another(self):
        self.state.approve("a1", "hello", "the-owner")
        self.assertEqual(self.state.approved_by("a2", "hello"), [])
    def test_nobody_said_yes(self): self.assertEqual(self.state.approved_by("a1", "hello"), [])


if __name__ == "__main__":
    unittest.main()


class Grown(unittest.TestCase):
    def test_a_record_from_before_a_table_gained_a_column_gets_it_empty_and_loses_nothing(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "state.db"
            old = sqlite3.connect(path)
            old.execute("create table runs (app text not null, job text not null, at real not null, ok integer not null)")
            old.execute("create table lessons (source text primary key, app text not null, job text not null, verdict text not null, text text not null, who text not null, at real not null, written text not null, status text not null, decided text not null)")
            old.execute("insert into runs values ('a', 'j', 1, 1)"); old.execute("insert into lessons values ('s', 'a', 'j', 'wrong', 'why', 'w', 1, 'm', 'told', 'w')")
            old.commit(); old.close()
            s = state.State(path)
            self.assertEqual(s.last_runs("a", "j"), [{"at": 1.0, "ok": True, "came": "worked", "took": None}])                 # what wasn't known then is not known now
            self.assertEqual([(one["text"], one["status"], one["tested"]) for one in s.lessons()], [("why", "told", "")])
            self.assertEqual((s.lessons()[0]["told_at"], s.watched(["s"])), (0, {})); self.assertTrue(s.lesson_watched(s.lessons()[0], "one", True, False)); self.assertEqual(s.watched(["s"]), {"s": {(True, False): 1}}); s.lesson_decided("s", "told", "w"); self.assertGreater(s.lessons()[0]["told_at"], 0)
            s.run_ended("a", "j", True, 2.5); self.assertEqual(len(s.last_runs("a", "j")), 2)
            s.db.close(); state.State(path).db.close()                                                        # and opening it again changes nothing
