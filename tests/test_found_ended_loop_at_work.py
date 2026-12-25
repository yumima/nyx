# SPDX-License-Identifier: AGPL-3.0-only
"""The window says closing it would end a cycle when its own loop has already ended and the only cycle at work is another program's."""
import os, pathlib, signal, subprocess, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import desktop, ops, state
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})

# A program that this one is no parent of, as one started in a terminal: it carries out a yes, so it holds the
# application's lock and names no job.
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
