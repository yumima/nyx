# SPDX-License-Identifier: AGPL-3.0-only
"""A yes without one check counts for that very check and no other, but `codehost.mergeable` compares the sorted names joined by a comma: a yes without the one check "linux, mac" also covers the two checks "linux" and "mac"."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost
import test_decide_host


class JoinedNames(test_decide_host.AtHost):
    def test_without_a_check_with_a_comma_in_its_name_never_covers_two_others(self):
        item = self.opened()
        ends = lambda both, each: [("linux, mac", "completed", both), ("linux", "completed", each), ("mac", "completed", each)]
        self.runs = ends("cancelled", "success")
        word, without = codehost.mergeable(self.home, self.there(), item)
        self.assertEqual(word, "unrun")
        self.assertEqual(codehost.mergeable(self.home, self.there(), item, without)[0], "yes")   # the very check the owner was shown
        self.runs = ends("success", "cancelled")   # run again: that one passed, and two the owner was never shown did not run
        self.assertEqual(codehost.mergeable(self.home, self.there(), item, without)[0], "unrun")


for name in [name for name in dir(test_decide_host.AtHost) if name.startswith("test_")]:
    setattr(JoinedNames, name, None)   # its set-up, without its tests


if __name__ == "__main__":
    unittest.main()
