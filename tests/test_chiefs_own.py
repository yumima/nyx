# SPDX-License-Identifier: AGPL-3.0-only
"""An open pull request is the chief's where the application names a reviewer, and the owner's where it names none."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import service
from test_needs import Kept, PULL


class ChiefsOwn(Kept):
    def named(self): self.settings('people = ["the-owner"]', 'people = ["the-owner"]\nreviewers = ["chief"]')
    def counted(self): told = service.report(self.home); return told["waiting"], told["queued"]

    def test_with_no_reviewer_named_it_is_the_owners(self):
        found = self.need(self.pull("1", ref=PULL))
        self.assertEqual((found["yours"], self.labels(found)[0]), (True, "Open it there")); self.assertEqual(self.counted(), (1, 0))
    def test_with_a_reviewer_named_it_goes_on_by_itself_and_can_still_be_rejected(self):
        item = self.pull("1", ref=PULL); self.named(); found = self.need(item)
        self.assertEqual((found["yours"], found["there"], self.labels(found)), (False, [PULL], ["Reject"])); self.assertIn("chief reviews this change at code.example", found["ask"])
        self.assertEqual(self.counted(), (0, 1))
    def test_a_no_the_code_host_did_not_hear_is_the_owners_again(self):
        item = self.pull("1", ref=PULL); self.named(); self.record(lambda st: st.say("no/1", "the-owner"))
        found = self.need(item); self.assertTrue(found["yours"]); self.assertIn("You said no", found["ask"])
    def test_one_closed_there_without_a_merge_is_the_owners(self):
        item = self.pull("2"); self.named(); self.record(lambda st: st.say("closed/2", PULL))
        found = self.need(item); self.assertTrue(found["yours"]); self.assertIn("closed at code.example without a merge", found["ask"])


if __name__ == "__main__":
    unittest.main()
