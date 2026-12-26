# SPDX-License-Identifier: AGPL-3.0-only
"""An open pull request is the chief's where the application names a reviewer, and the owner's where it names none."""
import pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, service
from test_needs import Kept, PULL


class ChiefsOwn(Kept):
    def named(self, who="chief", lacks="", word="key"):
        self.settings('people = ["the-owner"]', f'people = ["the-owner"]\nreviewers = ["{who}"]')
        patch = unittest.mock.patch.object(codehost, "lacking", return_value=(word if lacks else "", lacks)); patch.start(); self.addCleanup(patch.stop)
    def counted(self): told = service.report(self.home); return told["waiting"], told["queued"]

    def test_with_no_reviewer_named_it_is_the_owners(self):
        found = self.need(self.pull("1", ref=PULL))
        self.assertEqual((found["yours"], self.labels(found)[0]), (True, "Open it there")); self.assertEqual(self.counted(), (1, 0))
    def test_with_a_reviewer_named_it_goes_on_by_itself_and_can_still_be_rejected(self):
        item = self.pull("1", ref=PULL); self.named(); found = self.need(item)
        self.assertEqual((found["yours"], found["there"], self.labels(found)), (False, [PULL], ["Reject"])); self.assertIn("chief reviews this change at code.example", found["ask"])
        self.assertEqual(self.counted(), (0, 1))
    def test_a_revision_that_needs_a_yes_and_one_handed_back_stay_the_owners_and_one_that_is_there_the_chiefs(self):
        item = self.pull("1", ref=PULL); self.named(); base = "a" * 40; self.record(lambda st: st.round_asked("1", base, "chief", "chief:\nSay why.")); self.record(lambda st: st.round_pushed("1", base))
        found = self.need(item); self.assertFalse(found["yours"]); self.assertIn("chief asked for changes: “Say why.”. Revisions made: 1; left: 1.", found["note"])
        waits = item | {"status": "waiting"}; self.assertEqual((self.need(waits)["yours"], self.labels(self.need(waits))[0]), (True, "Approve"))
        self.record(lambda st: st.round_handed("1", "b" * 40, "a revision came to nothing")); found = self.need(item); self.assertTrue(found["yours"]); self.assertIn("Nyx hands this back", found["ask"])
    def test_the_owner_who_is_the_reviewer_is_asked(self):
        item = self.pull("1", ref=PULL); self.named("The-Owner"); found = self.need(item); self.assertEqual((found["yours"], self.labels(found)[0]), (True, "Open it there")); self.assertEqual(self.counted(), (1, 0))
    def test_where_the_review_rule_is_waived_it_is_the_owners(self):
        item = self.pull("1", ref=PULL); self.named(); host = self.home.config / "host.toml"; host.write_text(host.read_text() + '[applications.example]\nreview_rule = "waived"\n'); self.assertEqual(self.home.host()["applications"]["example"]["review_rule"], "waived")
        self.assertTrue(self.need(item)["yours"])
    def test_where_nyx_can_not_follow_it_the_owner_is_told_why(self):
        item = self.pull("1", ref=PULL); self.named(lacks="its key is not kept on this computer"); found = self.need(item); self.assertTrue(found["yours"]); self.assertIn("Nyx can't follow it there: its key is not kept on this computer.", found["ask"])
    def test_without_leave_to_push_it_is_still_followed_and_the_chiefs(self):
        item = self.pull("1", ref=PULL); self.named(lacks="the owner hasn't let Nyx push", word="proposals"); found = self.need(item); self.assertFalse(found["yours"]); self.assertIn("chief reviews this change", found["ask"])
    def test_a_no_the_code_host_did_not_hear_is_the_owners_again(self):
        item = self.pull("1", ref=PULL); self.named(); self.record(lambda st: st.say("no/1", "the-owner"))
        found = self.need(item); self.assertTrue(found["yours"]); self.assertIn("You said no", found["ask"])
    def test_one_closed_there_without_a_merge_is_the_owners(self):
        item = self.pull("2"); self.named(); self.record(lambda st: st.say("closed/2", PULL))
        found = self.need(item); self.assertTrue(found["yours"]); self.assertIn("closed at code.example without a merge", found["ask"])


if __name__ == "__main__":
    unittest.main()
