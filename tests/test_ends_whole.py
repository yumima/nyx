# SPDX-License-Identifier: AGPL-3.0-only
"""A program that is ended is ended with all it started, and no other one is."""
import os, pathlib, signal, subprocess, sys, tempfile, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import desktop, engines, ops, run, state
import test_path


def runs(pid):
    """Is this process still running a sleep? One that has ended and waits to be collected has no command line, and
    neither has one that is just turning from the shell into the sleep: that one is looked at again."""
    try:
        if os.path.isdir("/proc/self"):
            while not (line := pathlib.Path(f"/proc/{pid}/cmdline").read_bytes()):
                if pathlib.Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] in "ZX":
                    return False
            return b"sleep" in line
        return "sleep" in subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True).stdout
    except OSError:
        return False


class End(unittest.TestCase):
    def test_what_a_stopped_process_started_is_gone_though_it_ignores_being_asked(self):
        with tempfile.TemporaryDirectory() as folder:
            note = pathlib.Path(folder) / "child"
            # the sleep is started while being asked to end is ignored, so it ignores it too; the shell itself ends when asked
            started = subprocess.Popen(["bash", "-c", f"trap '' TERM; sleep 60 & trap - TERM; echo $! > {note}; wait"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)
            try:
                until = time.time() + 10
                while not (note.exists() and note.read_text().strip()) and time.time() < until:
                    time.sleep(0.01)
                child = int(note.read_text())
                while not runs(child) and time.time() < until:   # just started: it is a moment before it is the sleep
                    time.sleep(0.01)
                self.assertTrue(runs(child))                    # the test's own ground: there is something to stop
                with unittest.mock.patch.object(run, "LEAVING", 0.3): run.end(started)
                self.assertIsNotNone(started.poll())            # the process itself is gone
                self.assertFalse(runs(child), "run.end returned, and what the process started is still running")
            finally:
                try:
                    os.killpg(started.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass


ORDERLY = "trap 'sleep 1; exit 7' TERM; echo; while :; do sleep 0.1; done"   # asked to end, it needs a second for it, and says 7


class OneComeBetween(unittest.TestCase):
    def test_what_was_asked_to_end_keeps_its_time_when_another_comes_between(self):
        self.addCleanup(engines.OVER.clear)
        orderly = engines.started(["bash", "-c", ORDERLY], stdout=subprocess.PIPE)
        self.addCleanup(orderly.stdout.close); self.addCleanup(orderly.wait); self.addCleanup(orderly.kill)
        orderly.stdout.readline()   # its trap is set
        real, made = subprocess.Popen, []

        def between(*words, **how):
            """Nyx is ended just as this program was made, before it is noted as started."""
            if made:   # what is started to end the others, such as `ps` where there is no /proc
                return real(*words, **how)
            made.append(real(*words, **how))
            self.addCleanup(made[0].wait); self.addCleanup(made[0].kill)
            self.addCleanup(engines.over().cancel)
            return made[0]

        with unittest.mock.patch.object(engines.subprocess, "Popen", between):
            engines.started(["sleep", "60"])
        self.assertEqual(made[0].wait(5), -signal.SIGKILL)   # the one that came between is ended where it is started
        self.assertEqual(orderly.wait(5), 7, "it was killed at once, while it was ending as it was asked to")


Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
ELSEWHERE = ("import os, pathlib, sys, time; sys.path.insert(0, sys.argv[1]); import state\n"
             "if os.fork(): os._exit(0)\n"
             "with state.working(pathlib.Path(sys.argv[2]), 'example'):\n"
             "    print(os.getpid(), flush=True); time.sleep(60)\n")


class EndedLoop(Fixture):
    def test_a_cycle_of_another_program_is_not_this_windows_work_once_its_own_loop_has_ended(self):
        starter = subprocess.Popen([sys.executable, "-c", ELSEWHERE, str(pathlib.Path(desktop.__file__).parent), str(self.home.data)], stdout=subprocess.PIPE, text=True)
        self.addCleanup(starter.stdout.close)
        other = int(starter.stdout.readline()); self.addCleanup(os.kill, other, signal.SIGKILL)
        starter.wait()
        self.assertFalse(desktop.within(other))                                # another program's, by Nyx's own measure
        self.assertEqual(ops.held(self.home), {state.lock_of("example")})      # and the only thing at work
        shown = desktop.Shown(self.home)
        self.assertEqual(shown.work(), "")                                     # a window that never had a loop says so
        shown.cycles = subprocess.Popen([sys.executable, "-c", "raise SystemExit(1)"])   # a loop that failed, and is not started again yet
        self.assertEqual(shown.cycles.wait(), 1)
        self.assertEqual(shown.work(), "", "closing the window would end nothing: its loop has ended, and the cycle is another program's")


if __name__ == "__main__":
    unittest.main()
