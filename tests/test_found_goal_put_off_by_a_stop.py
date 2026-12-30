# SPDX-License-Identifier: AGPL-3.0-only
"""A stop that is put on while one goal's tests run puts off the next goal: `goal.look` goes on to it, and `goal.checked` keeps the stop as a reason to look later, so it is not checked once Nyx may run again."""
import pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import goal, run, service
import test_goal


class PutOff(test_goal.Goal):
    def test_a_stop_during_one_goals_check_does_not_put_off_the_next_goal(self):
        self.asked(); self.merged(); self.asked("Make the page plainer", "g2"); self.merged("g2", "t2"); measured, ran = goal.measured, []
        def stopped_meanwhile(*given):
            """The tests end as they do, and the owner stops Nyx before they are over."""
            came = measured(*given); service.stop(self.home, "the-owner"); ran.append(came["came"]); return came
        with unittest.mock.patch.object(goal, "measured", stopped_meanwhile): self.check()
        self.assertEqual(len(ran), 1)   # the first goal's check got as far as its tests, and the stop was put on there
        self.assertIsNotNone(run.stopped(self.home, "example")); self.assertEqual(self.judge.asked, [])
        service.resume(self.home, "the-owner"); self.assertIsNone(run.stopped(self.home, "example"))
        self.check()
        self.assertEqual([id for id in ("g1", "g2") if self.kept(id) is None], [], "a goal was put off by the stop, and not checked once Nyx might run again")


for name in [name for name in dir(PutOff) if name.startswith("test") and name not in vars(PutOff)]: setattr(PutOff, name, None)   # those of the class it stands on run there
if __name__ == "__main__": unittest.main()
