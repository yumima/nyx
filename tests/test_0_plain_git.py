# SPDX-License-Identifier: AGPL-3.0-only
"""The tests go by no git setting of this computer or its owner: a signature asked for on each commit, a hook, or no name
to commit under must not decide whether a version passes, since `nyx update` moves only to one that does. Discovery loads
every module before it runs any, so what is set here holds for them all."""
import os, subprocess, sys, threading, time, unittest, unittest.mock

os.environ.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
# Nor do they reach the person's live session, whose settings and services are the person's own whatever HOME a test names.
LIVE, NO_BUS = ("DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "SSH_AUTH_SOCK"), "unix:path=/nonexistent"
for name in LIVE: os.environ.pop(name, None)
os.environ["DBUS_SESSION_BUS_ADDRESS"] = NO_BUS

GRACE = 5   # seconds a thread is given to end once its test is over


def none_left(before):
    """Fail the test that leaves a thread running: it would go on working in the middle of whatever test comes next."""
    until, left = time.monotonic() + GRACE, []
    while (left := [one for one in threading.enumerate() if one not in before]) and time.monotonic() < until: time.sleep(0.01)
    if left: raise AssertionError(f"this test left running: {', '.join(one.name for one in left)}")


def run(self, result=None, plain=unittest.TestCase.run):
    self.addCleanup(none_left, set(threading.enumerate()))   # the first that is added is done last, after every other cleanup
    return plain(self, result)


unittest.TestCase.run = run


class PlainGit(unittest.TestCase):
    def test_no_setting_of_the_owner_is_seen(self):
        said = subprocess.run(["git", "config", "--list", "--show-scope"], cwd=os.path.abspath(os.sep), capture_output=True, text=True)
        self.assertEqual([line for line in said.stdout.splitlines() if line.startswith(("global", "system"))], [])


class NoneLeft(unittest.TestCase):
    def test_a_test_that_leaves_a_thread_running_fails_and_one_that_ends_it_does_not(self):
        go = threading.Event(); self.addCleanup(go.set)
        class Tries(unittest.TestCase):
            def test_leaves(self): threading.Thread(target=go.wait, name="astray", daemon=True).start()
            def test_ends(self):
                mine = threading.Event(); threading.Thread(target=mine.wait, daemon=True).start(); self.addCleanup(mine.set)
        with unittest.mock.patch.object(sys.modules[__name__], "GRACE", 0.2):
            for name, failures in (("test_ends", 0), ("test_leaves", 1)):
                told = unittest.TestResult(); Tries(name).run(told); self.assertEqual((len(told.failures), told.errors), (failures, []), name)
        self.assertIn("this test left running: astray", told.failures[0][1])


if __name__ == "__main__":
    unittest.main()
