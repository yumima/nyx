# SPDX-License-Identifier: AGPL-3.0-only
"""A signal that arrives while Popen has just taken its own lock: what was started is still ended, and at once."""
import os, pathlib, signal, subprocess, sys, threading, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1])]
import engines, run


class Signalled:
    """Popen's lock, which sends this program SIGTERM at the moment `_wait` has first taken it."""
    def __init__(self, lock): self.lock, self.sent = lock, False
    def acquire(self, *how):
        got = self.lock.acquire(*how)
        if got and not self.sent and sys._getframe(1).f_code.co_name == "_wait":
            self.sent = True
            os.kill(os.getpid(), signal.SIGTERM)
        return got
    def release(self): self.lock.release()
    def __enter__(self): return self.lock.__enter__()
    def __exit__(self, *why): return self.lock.__exit__(*why)


class EndedWhileWaiting(unittest.TestCase):
    def test_a_signal_just_after_popen_took_its_lock_doesnt_hold_up_the_ending(self):
        def asked(number, frame): raise SystemExit(128 + number)
        self.addCleanup(signal.signal, signal.SIGTERM, signal.signal(signal.SIGTERM, asked))
        made, real = [], engines.started
        def started(*words, **how):
            process = real(*words, **how); process._waitpid_lock = Signalled(process._waitpid_lock); made.append(process)
            return process
        began = time.monotonic()
        with unittest.mock.patch.object(engines, "started", started), self.assertRaises(SystemExit) as said:
            run.shell("sleep 60", pathlib.Path(__file__).parent, 50)
        self.assertEqual(said.exception.code, 143); self.assertTrue(made[0]._waitpid_lock.sent)
        self.assertLess(time.monotonic() - began, 10); self.assertIsNotNone(made[0].returncode)

    def test_a_coding_engine_whose_lock_stayed_taken_is_ended_too(self):
        process = subprocess.Popen(["sleep", "60"], start_new_session=True)
        self.addCleanup(process.wait); self.addCleanup(lambda: process._waitpid_lock.locked() and process._waitpid_lock.release()); process._waitpid_lock.acquire()
        ending = threading.Thread(target=engines.ended, args=(process,), daemon=True); ending.start(); ending.join(10)
        self.assertFalse(ending.is_alive()); self.assertEqual(process.returncode, -signal.SIGTERM)


if __name__ == "__main__":
    unittest.main()
