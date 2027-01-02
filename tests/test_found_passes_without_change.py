# SPDX-License-Identifier: AGPL-3.0-only
"""A case that wants the application's tests to end in some way with the change is passed by a job that made no change, so that no test ran."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import cases


def change(tests):
    return [{"kind": "pull-request", "content": {"paths": ["price.txt"], "change": "+12", "tests": tests}}]


class PassesWithoutAChange(unittest.TestCase):
    def test_a_case_that_wants_the_tests_to_end_so_is_not_passed_where_none_ran(self):
        for wanted, right, wrong in ((True, "passed", "failed"), (False, "failed", "passed")):
            case = {"input": "Make the price 12.", "passes": wanted}
            with self.subTest(passes=wanted):
                self.assertEqual(cases.problems(case, change(right)), [])
                self.assertEqual(len(cases.problems(case, change(wrong))), 1)
                self.assertNotEqual(cases.problems(case, []), [], "no change was made and no test ran, and the case counts as passed")
                self.assertEqual(cases.problems({**case, "makes": 0}, []), [])   # a case that wants no change gets none
                self.assertEqual(len(cases.problems(case, [{"kind": "pull-request", "content": {"paths": [], "change": ""}}])), 1)   # a change with which no test ran


if __name__ == "__main__":
    unittest.main()
