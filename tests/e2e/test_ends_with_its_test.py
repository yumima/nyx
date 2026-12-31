# SPDX-License-Identifier: AGPL-3.0-only
"""A test that is killed cleans nothing up: what it started in the closed world ends by itself."""
import os, pathlib, subprocess, sys, time, unittest
CLOSED = pathlib.Path(__file__).resolve().parent / "closed"


@unittest.skipUnless(os.path.isdir("/proc/self/ns"), "the closed world is made for Linux")
class EndsWithItsTest(unittest.TestCase):
    def started(self, test):
        one = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], env={"PATH": os.environ["PATH"], "PYTHONPATH": str(CLOSED), "NYX_E2E_TEST": test}, start_new_session=True)
        self.addCleanup(one.wait); self.addCleanup(one.kill); return one
    def test_a_program_ends_once_its_test_is_gone_and_not_before(self):
        test = subprocess.Popen(["sleep", "60"]); self.addCleanup(test.wait); self.addCleanup(test.kill)
        one = self.started(f"{test.pid} {os.readlink('/proc/self/ns/pid')}"); time.sleep(2.5); self.assertIsNone(one.poll())
        test.kill(); test.wait(); self.assertEqual(one.wait(20), 1)
    def test_where_processes_have_other_numbers_nothing_is_ended(self):
        gone = subprocess.Popen(["true"]); gone.wait(); one = self.started(f"{gone.pid} pid:[1]"); time.sleep(2.5); self.assertIsNone(one.poll())


if __name__ == "__main__": unittest.main()
