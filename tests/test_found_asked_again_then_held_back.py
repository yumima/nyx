# SPDX-License-Identifier: AGPL-3.0-only
"""A plan asked for again, which a job took up once already, is held back for good when the run that made it is forgotten before the job's next run."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service
import test_withdraw

Base = type("Base", (test_withdraw.Base,), {name: value for name, value in vars(test_withdraw.Withdraw).items() if not name.startswith("test_")})


def idle(app, job, brief, inputs, folder): return "nothing to do"


class AskedAgainThenHeldBack(Base):
    def test_one_asked_for_again_is_taken_up_also_when_what_its_run_made_is_forgotten_after_the_asking(self):
        first, second = self.planned(two=True); self.build(); (pull,) = self.pulls()
        st = self.home.state(); self.addCleanup(st.db.close)
        st.set_item(pull["id"], run.DONE, "merged")   # what the second comes after is in the main branch
        self.build(idle)   # so the second is taken up, and no change comes of it
        self.assertEqual([one["id"] for one in service.needs(self.home) if one.get("nothing")], [second])
        self.assertEqual(service.again(self.home, second, "the-owner"), {"result": "done", "reason": "build takes it up at its next run"})
        st.forget(9e12)   # the 90 days of the run that made both end between the asking and the job's next run
        self.build()
        self.assertEqual([one["content"]["for"] for one in self.pulls()], [first, second], "the plan asked for again was not taken up at the job's next run")


if __name__ == "__main__":
    unittest.main()
