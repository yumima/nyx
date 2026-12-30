# SPDX-License-Identifier: AGPL-3.0-only
"""Whether a revision that can't be added is the owner's hangs on the words of its reason, which `service.need` says it never reads: the same item with the same record is the owner's or not by its wording."""
import pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, run, service
import test_revisions


class NeedReadsTheReason(test_revisions.Fixture):
    def head(self): return test_revisions.Revisions.at(self, self.bare, "rev-parse", self.item["content"]["branch"])
    def record(self, do): return test_revisions.Revisions.record(self, do)
    def need(self): return service.need(self.home, service.item(self.home, self.item["id"]), run.applications(self.home))

    def test_what_a_revision_needs_is_told_from_the_record_and_not_from_the_words_of_its_reason(self):
        self.item = self.proposal(); id, commit = self.item["id"], self.item["content"]["commit"]
        def review(home, application, item, host): return {"head": self.head(), "asked": [{"by": "chief", "text": "Say why.", "ids": [1]}]}
        patch = unittest.mock.patch.object(codehost, "review", review); patch.start(); self.addCleanup(patch.stop)
        test_revisions.Revisions.at(self, self.app, "worktree", "add", "-q", str(self.root / "look"), self.item["content"]["branch"])   # its branch is checked out, so the revision can't be added
        self.flow(test_revisions.says)
        self.assertEqual((self.head(), self.record(lambda st: st.rounds(id))[-1]["stands"]), (commit, "made"))
        made = service.item(self.home, id)
        self.record(lambda st: st.say(f"hindered/{id}", f"{made['content']['commit']} {time.time() - 2 * run.AGAIN}"))   # Nyx's own record: it has stood in the way for longer than what passes by itself
        self.assertTrue(self.need()["yours"])
        self.record(lambda st: st.set_item(id, made["status"], "its branch is checked out, so the revision is not in its pull request"))   # the same said in other words, and nothing else changed
        self.assertTrue(self.need()["yours"], "the record says that the revision is still hindered, and only the words of the reason are others")


if __name__ == "__main__":
    unittest.main()
