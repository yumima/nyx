# SPDX-License-Identifier: AGPL-3.0-only
"""The loop is seen as it is: what the heartbeat says of the cycles, a clock that was wrong, the PATH the service carries, and a service that waits for a login."""
import ast, contextlib, io, os, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, ops, run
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
    def test_a_last_run_that_lies_ahead_was_a_wrong_clock_and_the_job_is_due(self):
        now = time.time()
        for schedule in ("every_5_minutes", "hourly", "nightly", "weekly", "on_new"):
            self.assertTrue(run.due(schedule, now + 86400, now, ok=False), schedule)
        self.assertFalse(run.due("hourly", now, now)); self.assertFalse(run.due("nightly", now + 60, now))   # run beside this cycle, a moment after it began
    def test_the_service_carries_the_path_it_was_written_with_quoted_for_systemd(self):
        with unittest.mock.patch.object(ops, "MAC", False), unittest.mock.patch.dict(os.environ, {"PATH": '/opt/my tools/bin:/50%/"q"/a\\b:/usr/bin'}):
            lines = ops.service(self.home)[1].splitlines()
        with unittest.mock.patch.object(ops, "MAC", False), unittest.mock.patch.dict(os.environ, {"PATH": "/a:/caf\udce9/bin:/b\nExecStart=x:/c"}): self.assertIn('Environment="PATH=/a:/c"', ops.service(self.home)[1].splitlines())
        line = 'Environment="PATH=/opt/my tools/bin:/50%%/\\"q\\"/a\\\\b:/usr/bin"'
        self.assertIn(line, lines); self.assertTrue(lines.index("[Service]") < lines.index(line) < lines.index("[Install]"))
    def test_init_says_when_the_service_waits_for_a_login_and_only_asks(self):
        folder, noted = self.root / "bin", self.root / "noted"; folder.mkdir()
        def said(script, mac=False):
            (folder / "loginctl").unlink(missing_ok=True)
            if script is not None:
                (folder / "loginctl").write_text(f"#!/bin/sh\necho \"$1\" >> '{noted}'\n{script}\n"); (folder / "loginctl").chmod(0o755)
            out = io.StringIO()
            with unittest.mock.patch.object(ops, "MAC", mac), contextlib.redirect_stdout(out), \
                    unittest.mock.patch.dict(os.environ, {"PATH": str(folder), "NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}):
                self.assertEqual(nyx.main(["init", "the-owner"]), 0)
            self.assertIn("To keep Nyx running: ", out.getvalue())
            return "It starts when you log in. To start it with the computer: loginctl enable-linger\n" in out.getvalue()
        self.assertTrue(said("echo Linger=no"))
        for script in ("echo Linger=yes", "exit 1", None): self.assertFalse(said(script), script)
        self.assertFalse(said("echo Linger=no", mac=True))
        self.assertEqual(set(noted.read_text().split()), {"show-user"})
    def test_no_class_of_the_state_defines_a_function_twice(self):
        tree = ast.parse((pathlib.Path(run.__file__).resolve().with_name("state.py")).read_text(encoding="utf-8"))
        for one in ast.walk(tree):
            if isinstance(one, ast.ClassDef):
                names = [part.name for part in one.body if isinstance(part, ast.FunctionDef)]
                self.assertEqual(sorted(names), sorted(set(names)), one.name)


if __name__ == "__main__":
    unittest.main()
