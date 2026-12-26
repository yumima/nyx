# SPDX-License-Identifier: AGPL-3.0-only
"""`run.end` says it stops a process and everything it started, and waits until it is gone. When the process ends on
being asked and something it started doesn't listen, `end` returns after the asking, and that one runs on."""
import os, pathlib, signal, subprocess, sys, tempfile, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run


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


if __name__ == "__main__":
    unittest.main()
