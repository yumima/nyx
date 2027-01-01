# SPDX-License-Identifier: AGPL-3.0-only
"""A private key that begins on the line where another ends, as `cat a.pem b.pem` prints them where the first file has no last newline, is not seen by `goal.unkeyed`: it takes that whole line for the end of the first key, and where the second has no end, its lines stay."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import goal

KIND = "PRIV" + "ATE KEY-----"
BEGINS, ENDS = f"-----BEGIN {KIND}", f"-----END {KIND}"


class KeyOnTheLineOfAnother(unittest.TestCase):
    def test_a_key_without_its_end_is_left_out_also_where_it_begins_on_the_last_line_of_another(self):
        words = f"the log begins\n{BEGINS}\nfirstbody\n{ENDS}{BEGINS}\nsecondbody\nsecondbody"
        kept = goal.unkeyed(f"$ sh says.sh\nresult: failed (exit 1)\n{goal.SAID}{words}")
        self.assertIn("the log begins", kept)
        self.assertNotIn("firstbody", kept)
        self.assertNotIn("secondbody", kept, "lines of the second private key were left in what the chief is given")


if __name__ == "__main__": unittest.main()
