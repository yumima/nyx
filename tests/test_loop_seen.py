# SPDX-License-Identifier: AGPL-3.0-only
"""The loop is seen as it is: what the heartbeat says of the cycles, and a clock that was wrong."""
import ast, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import ops, run
import test_ops, test_path

HOUR = 3600


class Seen(test_ops.Fixture):
    def setUp(self):
        super().setUp()
        self.bodies = []
        (self.home.config / "host.toml").write_text('heartbeat = "https://watch.example.com/nyx"\n' + test_path.HOST)
    def pulse(self, ahead=0, **more):
        then = time.time() + ahead   # worked out before the patch: ops.time is the one time module
        with unittest.mock.patch.object(ops.time, "time", lambda: then):
            return ops.pulse(self.home, lambda url, body: self.bodies.append(body), **more)
    def ended(self):
        st = self.home.state()
        try: return st.said_of("cycle")
        finally: st.db.close()

    def test_the_watcher_hears_when_the_last_cycle_ended_and_nothing_after_26_hours_without_one(self):
        self.assertEqual(self.pulse(), ""); self.assertIsNone(self.bodies[-1]["cycle"])
        self.assertIn("no cycle", self.pulse(27 * HOUR)); self.assertEqual(len(self.bodies), 1)   # none ever ended: counted from the first time it was asked
        before = int(time.time())
        run.cycle(self.home, test_path.ENGINES, due_only=True, app="example")
        self.assertEqual(self.pulse(25 * HOUR), ""); body = self.bodies[-1]
        self.assertEqual(sorted(body), ["at", "cycle", "head"]); self.assertTrue(before <= body["cycle"] <= time.time())
        self.assertIn("no cycle", self.pulse(27 * HOUR)); self.assertEqual(len(self.bodies), 2)
        start = int(time.time()) + 60 * HOUR   # the computer was off, and the loop began just now
        self.assertEqual(self.pulse(62 * HOUR, started=start), ""); self.assertIn("no cycle", self.pulse(67 * HOUR, started=start)); self.assertEqual(self.bodies.pop()["cycle"], body["cycle"])
        listed = self.home.config / "apps"; text = listed.read_text(); listed.write_text(""); self.assertEqual(self.pulse(27 * HOUR), ""); self.bodies.pop(); listed.write_text(text)   # nothing listed: no cycle to wait for
        (self.home.config / "host.toml").write_text(test_path.HOST)
        self.assertEqual(self.pulse(27 * HOUR), ""); self.assertEqual(len(self.bodies), 2)        # no watcher named: nothing to say
    def test_only_a_whole_cycle_that_came_to_its_end_counts_and_a_job_that_fails_does_not_hinder_it(self):
        run.cycle(self.home, test_path.ENGINES, only=("example", "notes")); self.assertIsNone(self.ended())
        with unittest.mock.patch.object(run, "attended", side_effect=OSError), self.assertRaises(OSError): run.cycle(self.home, test_path.ENGINES)
        self.assertIsNone(self.ended())
        def failing(*args): raise TimeoutError
        happened = run.cycle(self.home, {"plain": failing}); self.assertTrue(any(what.startswith("skipped") for app, job, what in happened), happened)
        self.assertIsNotNone(self.ended())
    def test_a_record_that_cant_be_read_is_not_said_to_be_well(self):
        with unittest.mock.patch.object(run.Home, "state", side_effect=OSError): self.assertIn("can't be read", self.pulse())
        self.assertEqual(self.bodies, [])
    def test_a_list_that_cant_be_read_is_said_after_26_hours_and_a_mended_one_is_read_again(self):
        st = self.home.state()
        try: st.say("cycle", str(int(time.time())))
        finally: st.db.close()
        listed = self.home.config / "apps"; kept = listed.read_bytes(); listed.write_bytes(b"/srv/caf\xe9\n")
        self.assertEqual(self.pulse(25 * HOUR), ""); self.assertEqual(len(self.bodies), 1)   # a cycle ended lately: the list is not asked for
        for _ in range(2): self.assertIn("the list of applications can't be read (UnicodeDecodeError)", self.pulse(27 * HOUR))
        listed.write_bytes(kept); self.assertIn("no cycle", self.pulse(27 * HOUR)); self.assertEqual(len(self.bodies), 1)
        listed.write_text(""); self.assertEqual(self.pulse(27 * HOUR), ""); self.assertEqual(len(self.bodies), 2)
    def test_a_last_run_that_lies_ahead_was_a_wrong_clock_and_the_job_is_due(self):
        now = time.time()
        for schedule in ("every_5_minutes", "hourly", "nightly", "weekly", "on_new"):
            self.assertTrue(run.due(schedule, now + 86400, now, ok=False), schedule)
        self.assertFalse(run.due("hourly", now, now)); self.assertFalse(run.due("nightly", now + 60, now))   # run beside this cycle, a moment after it began
    def test_no_class_of_the_state_defines_a_function_twice(self):
        tree = ast.parse((pathlib.Path(run.__file__).resolve().with_name("state.py")).read_text(encoding="utf-8"))
        for one in ast.walk(tree):
            if isinstance(one, ast.ClassDef):
                names = [part.name for part in one.body if isinstance(part, ast.FunctionDef)]
                self.assertEqual(sorted(names), sorted(set(names)), one.name)


if __name__ == "__main__":
    unittest.main()
