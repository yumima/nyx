# SPDX-License-Identifier: AGPL-3.0-only
"""A private key that a failing test printed without its last line reaches the chief where the cut of a long output leaves out its first line: with neither end in what is kept, `goal.unkeyed` finds no key."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run
import test_goal_failing

# 40 lines of a key under its first line and none after them, then 5000 characters of other words: the last run.TAIL characters begin within the key.
SAYS = """#!/bin/sh
echo '-----BEGIN RSA PRIV''ATE KEY-----'
for n in $(seq 40); do echo "MIIEbodyMIIEbodyMIIEbodyMIIEbodyMIIEbodyMIIEbodyMIIEbodyMIIEbody"; done
for n in $(seq 100); do echo "a line of the log that says nothing of any use now"; done
echo 'FAIL: test_a'
exit 1
"""


class KeyWithoutBothItsEnds(test_goal_failing.Failing):
    def test_a_key_without_its_end_is_left_out_also_where_the_cut_took_its_beginning(self):
        self.assertEqual(run.TAIL, 6000)   # what the numbers above are made for
        self.listed("sh says.sh", says=SAYS)
        self.check()
        given = self.given()
        self.assertIn("0 passed, 1 failed", given["measured"])
        self.assertFalse("MIIEbody" in given.get("failing", ""), "lines of a private key were given to the chief")


for name in [name for name in dir(KeyWithoutBothItsEnds) if name.startswith("test") and name not in vars(KeyWithoutBothItsEnds)]: setattr(KeyWithoutBothItsEnds, name, None)   # those of the classes it stands on run there
if __name__ == "__main__": unittest.main()
