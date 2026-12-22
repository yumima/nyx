# SPDX-License-Identifier: AGPL-3.0-only
"""A host setting that can only tighten is accepted when it loosens: nyx.host_problems lets an engine's monthly_cap be 0, a number, or absent, yet an engine that runs outside this computer is asked no more often in a month than the owner's cap, and 0 asks it never."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx


class Cap(unittest.TestCase):
    def outside(self, **extra):
        """An engine that runs outside this computer, with `extra` as its owner's settings."""
        return nyx.host_problems({"owner": "the-owner", "engines": {"cloud": {"kind": "model", "runs": "outside", "monthly_cap": 2, **extra}}})
    def test_an_engine_outside_this_computer_may_not_have_a_monthly_cap_that_asks_it_more_than_once(self):
        self.assertEqual(self.outside(monthly_cap=2), [])                      # a cap of 2 is allowed: it is asked at most twice
        for cap in (0, -1):
            self.assertTrue(nyx.host_problems({"owner": "the-owner", "engines": {"cloud": {"kind": "model", "runs": "outside", "monthly_cap": cap}}}),
                            f"monthly_cap = {cap} asks an engine outside this computer {cap} time(s) in a month, but it is accepted with no problem said")
        self.assertTrue(nyx.host_problems({"owner": "the-owner", "engines": {"cloud": {"kind": "model", "runs": "outside"}}}),
                        "an engine that runs outside this computer with no monthly_cap is accepted, yet the guard refuses every asking of it: what it may cost this month is unknown, which is not 0")


if __name__ == "__main__":
    unittest.main()
