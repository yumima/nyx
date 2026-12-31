# SPDX-License-Identifier: AGPL-3.0-only
"""`codehost.checks` cuts the name of a check to 80 signs, so two long names can become one: the owner's yes to merge without the one that never ran then covers the other too, though `codehost.mergeable` says "those very checks count for nothing then, and no other"."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost
import test_decide_host

LONG = "tests of the whole application (" + "every engine there is, " * 3   # 101 signs, as a job with many settings has


class CutAlike(test_decide_host.AtHost):
    def test_a_yes_without_one_check_never_covers_another_whose_long_name_begins_alike(self):
        item, mac, linux = self.opened(), LONG + "mac)", LONG + "linux)"
        self.runs = [(mac, "completed", "cancelled"), (linux, "completed", "success")]
        word, without = codehost.mergeable(self.home, self.there(), item); self.assertEqual(word, "unrun")
        self.assertEqual(codehost.mergeable(self.home, self.there(), item, without)[0], "yes")   # the very check that was shown
        self.runs = [(mac, "completed", "success"), (linux, "completed", "cancelled")]
        self.assertEqual(codehost.mergeable(self.home, self.there(), item, without)[0], "unrun", "a yes without the check for mac also passed over the one for linux")


for _name in [name for name in dir(test_decide_host.AtHost) if name.startswith("test_")]:
    setattr(CutAlike, _name, None)   # its own file runs these

if __name__ == "__main__":
    unittest.main()
