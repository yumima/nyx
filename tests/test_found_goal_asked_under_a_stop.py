# SPDX-License-Identifier: AGPL-3.0-only
"""A stop that is put on while a goal's tests run does not hold the rest of its check: `goal.checked` looks for a stop before the tests alone, and asks the chief's engine after them all the same."""
import pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import goal, run, service
import test_goal


class StoppedMeanwhile(test_goal.Goal):
    def test_a_stop_put_on_while_the_tests_run_keeps_the_chief_from_being_asked(self):
        self.asked(); self.merged(); measured, ran = goal.measured, []
        def stopped_meanwhile(*given):
            """The tests end as they do, and the owner stops Nyx before they are over."""
            came = measured(*given); service.stop(self.home, "the-owner"); ran.append(came["came"]); return came
        with unittest.mock.patch.object(goal, "measured", stopped_meanwhile): self.check()
        self.assertEqual(len(ran), 1)   # the check had begun, and got as far as the tests
        self.assertIsNotNone(run.stopped(self.home, "example"))
        self.assertEqual(len(self.judge.asked), 0, "the chief's engine was asked although Nyx was stopped")
        self.assertIsNone(self.kept())   # not checked is not an answer: it is looked at again once Nyx may run


for name in [name for name in dir(StoppedMeanwhile) if name.startswith("test") and name not in vars(StoppedMeanwhile)]: setattr(StoppedMeanwhile, name, None)   # those of the class it stands on run there
if __name__ == "__main__": unittest.main()
