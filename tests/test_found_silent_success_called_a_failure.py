# SPDX-License-Identifier: AGPL-3.0-only
"""`desktop.asked` says "gsettings failed" of a program that did it and complained of nothing, so where the dock's list
stays as it was, `redock` gives that made-up complaint as the reason, and never that the list did not change."""
import pathlib, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import desktop


def deaf(words, **_):
    """A gsettings that ends well and says nothing on its error stream, and whose list never changes."""
    return subprocess.CompletedProcess(words, 0, stdout="['files.desktop']\n" if words[1] == "get" else "", stderr="")


class SilentSuccess(unittest.TestCase):
    def setUp(self):
        for one in (unittest.mock.patch.object(desktop, "MAC", False), unittest.mock.patch.object(desktop, "elsewhere", lambda: ""), unittest.mock.patch.object(desktop.subprocess, "run", deaf)):
            one.start(); self.addCleanup(one.stop)

    def test_a_list_that_did_not_change_is_said_to_be_that(self):
        self.assertEqual(desktop.in_dock(), ("not put in the dock: gsettings did not change its list", True))


if __name__ == "__main__":
    unittest.main()
