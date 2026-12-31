# SPDX-License-Identifier: AGPL-3.0-only
"""A stop that is put on while the chief judges a goal ends the goal's own rounds: `goal.checked` keeps that it fell short with nothing that goes on, so what is missing is never planned by itself once Nyx may run again."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import goal, run, service
import test_goal


class NeverPlanned(test_goal.Goal):
    def test_what_is_missing_is_planned_once_nyx_may_run_again_after_a_stop(self):
        self.asked(); self.merged(); self.judge.says = test_goal.FAILS
        def stopped_meanwhile(folder):
            """The owner stops Nyx while the chief reads, once, and the chief answers all the same."""
            self.judge.does = None; service.stop(self.home, "the-owner")
        self.judge.does = stopped_meanwhile; self.check()
        self.assertEqual(len(self.judge.asked), 1); self.assertIsNotNone(run.stopped(self.home, "example"))   # the chief was asked, and the stop was put on there
        service.resume(self.home, "the-owner"); self.assertIsNone(run.stopped(self.home, "example"))
        self.check(); found = self.kept()
        self.assertIsNotNone(found); self.assertEqual(found["came"], goal.SHORT)
        self.assertTrue(found["goes on"], "what is missing of the goal was not planned by itself, for a stop that is over")


for name in [name for name in dir(NeverPlanned) if name.startswith("test") and name not in vars(NeverPlanned)]: setattr(NeverPlanned, name, None)   # those of the class it stands on run there
if __name__ == "__main__": unittest.main()
