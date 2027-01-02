#!/usr/bin/env python3
"""Nyx being stopped, or a program's time being up, ends all that program started, also what went into a session of its own; a stranger is left alone."""
import os, pathlib, signal, subprocess, sys, tempfile, time, unittest, unittest.mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import engines, run

INNER = "import signal, sys, time, pathlib, os\n{deaf}pathlib.Path(sys.argv[1]).write_text(str(os.getpid()))\ntime.sleep(60)"
OUTER = "import subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', {inner!r}, {note!r}], start_new_session=True)\ntime.sleep(60)"


class EndReachesAll(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory(); self.addCleanup(held.cleanup); self.note = pathlib.Path(held.name) / "pid"
        for patch in (unittest.mock.patch.object(engines, "STARTED", set()), unittest.mock.patch.object(run, "LEAVING", 1)): patch.start(); self.addCleanup(patch.stop)
        self.addCleanup(engines.OVER.clear)
    def begun(self, deaf=False):
        """A program of Nyx's that started another in a session of its own: (it, the other's number)."""
        inner = INNER.format(deaf="signal.signal(signal.SIGTERM, signal.SIG_IGN)\n" if deaf else "")
        process = engines.started([sys.executable, "-c", OUTER.format(inner=inner, note=str(self.note))]); end = time.monotonic() + 20
        while not (self.note.exists() and self.note.read_text()) and time.monotonic() < end: time.sleep(.01)
        other = int(self.note.read_text()); self.addCleanup(self.last, other); self.assertNotEqual(os.getpgid(other), process.pid); return process, other
    def last(self, pid):
        if pid in engines.running(): os.kill(pid, signal.SIGKILL)
    def gone(self, pid, within=5):
        end = time.monotonic() + within
        while pid in engines.running() and time.monotonic() < end: time.sleep(.01)
        return pid not in engines.running()

    def test_what_is_ended_takes_what_went_into_a_session_of_its_own(self):
        process, other = self.begun(); run.end(process); self.assertNotIn(other, engines.running())
    def test_one_that_does_not_listen_is_made_to(self):
        process, other = self.begun(deaf=True); run.end(process); self.assertTrue(self.gone(other))
    def test_a_coding_engine_takes_it_too(self):
        process, other = self.begun(deaf=True); engines.ended(process); self.assertTrue(self.gone(other))
    def test_nyx_being_stopped_ends_it_and_later_makes_it(self):
        process, other = self.begun(); engines.over().cancel(); self.assertTrue(self.gone(other)); engines.awaited(process, 5)
    def test_nyx_being_stopped_makes_one_that_does_not_listen(self):
        process, other = self.begun(deaf=True); engines.over().cancel(); engines.awaited(process, 5); self.assertIn(other, engines.running())
        engines.stopped(signal.SIGKILL, [process]); self.assertTrue(self.gone(other))
    def test_it_has_its_time_to_finish_though_its_starter_is_gone(self):
        with unittest.mock.patch.object(sys.modules[__name__], "INNER", INNER.replace("time.sleep(60)", "signal.signal(signal.SIGTERM, lambda *_: (time.sleep(1), pathlib.Path(sys.argv[1] + '.end').write_text('whole'), sys.exit()))\ntime.sleep(60)")):
            process, other = self.begun(); time.sleep(.3); engines.ended(process)
        self.assertEqual(pathlib.Path(str(self.note) + ".end").read_text(), "whole"); self.assertNotIn(other, engines.running())
    def test_an_engine_that_ended_with_nyx_leaves_nothing(self):
        process, other = self.begun(deaf=True); engines.over().cancel(); self.assertTrue(engines.awaited(process, 5)); self.assertIn(other, engines.running()); engines.ended(process); self.assertTrue(self.gone(other))
    def test_a_window_that_closes_waits_until_that_is_gone_too(self):
        import types, ui
        process, other = self.begun(deaf=True); beside = ui.Beside.__new__(ui.Beside); beside.home, beside.pressed, beside.started, beside.ending = None, 0, [], engines.threading.Event(); busy = iter([True])
        real = engines.threading.Timer
        with unittest.mock.patch("preview.over", lambda home: None), unittest.mock.patch.object(ui.Beside, "busy", lambda self: next(busy, False)), unittest.mock.patch.object(engines.threading, "Timer", lambda wait, *more: real(1, *more)): beside.end()
        self.assertNotIn(other, engines.running())
    def test_the_number_of_one_that_ended_is_nobodys(self):
        process, other = self.begun(); fake = unittest.mock.Mock(pid=process.pid, returncode=0, strays={}); self.assertEqual(engines.strays(fake), {}); run.end(process)
    def test_a_number_that_came_to_be_another_programs_is_left_alone(self):
        stranger = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True); self.addCleanup(stranger.wait); self.addCleanup(stranger.kill)
        process, other = self.begun(); process.strays = {stranger.pid: "another time"}; run.end(process); self.assertIn(stranger.pid, engines.running()); self.assertNotIn(other, engines.running())


if __name__ == "__main__": unittest.main()
