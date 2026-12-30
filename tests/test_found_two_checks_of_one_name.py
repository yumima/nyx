# SPDX-License-Identifier: AGPL-3.0-only
"""Two checks of one commit can have the same name, as the same job in two workflows has: `codehost.checks` keeps only the last of them, so one that failed is hidden by one that passed and the change may be merged."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost
import test_decide_host


class TwoOfOneName(test_decide_host.AtHost):
    def test_one_that_failed_is_not_hidden_by_one_of_its_name_that_passed(self):
        item, passed, failed = self.opened(), ("tests", "completed", "success"), ("tests", "completed", "failure")
        self.runs = [passed, passed]; self.assertEqual(codehost.mergeable(self.home, self.there(), item)[0], "yes")
        for runs in ([passed, failed], [failed, passed]):
            with self.subTest(runs=runs):
                self.runs = runs; word, why = codehost.mergeable(self.home, self.there(), item)
                self.assertEqual(word, "back", "a check that failed is hidden by another of its name that passed"); self.assertIn("tests", why)


for _name in [name for name in dir(test_decide_host.AtHost) if name.startswith("test_")]:
    setattr(TwoOfOneName, _name, None)   # its own file runs these

if __name__ == "__main__":
    unittest.main()
