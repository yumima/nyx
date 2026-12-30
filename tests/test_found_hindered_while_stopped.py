# SPDX-License-Identifier: AGPL-3.0-only
"""While a stop is on, `service.need` says of a revision that can't be added that Nyx tries again by itself: no cycle tries anything until the owner lets Nyx run again, which the same function says of every other revision it goes on with."""
import pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, run, service
import test_revisions


class HinderedWhileStopped(test_revisions.Fixture):
    def at(self, *words): return test_revisions.Revisions.at(self, *words)
    def head(self): return self.at(self.bare, "rev-parse", self.item["content"]["branch"])
    def record(self, do): return test_revisions.Revisions.record(self, do)
    def need(self): return service.need(self.home, service.item(self.home, self.item["id"]), run.applications(self.home))

    def test_a_hindered_revision_is_not_said_to_be_tried_again_by_itself_while_a_stop_is_on(self):
        self.item = self.proposal(); id, first = self.item["id"], self.item["content"]["commit"]
        def review(home, application, item, host): return {"head": self.head(), "asked": [{"by": "chief", "text": "Say why.", "ids": [1]}]}
        patch = unittest.mock.patch.object(codehost, "review", review); patch.start(); self.addCleanup(patch.stop)
        look = str(self.root / "look"); self.at(self.app, "worktree", "add", "-q", look, self.item["content"]["branch"])   # its branch is checked out, so the revision can't be added
        self.flow(test_revisions.says)
        self.assertEqual((self.head(), self.record(lambda st: st.rounds(id))[-1]["stands"]), (first, "made"))
        commit = service.item(self.home, id)["content"]["commit"]
        self.record(lambda st: st.say(f"hindered/{id}", f"{commit} {time.time() - 2 * run.AGAIN}"))   # for longer than what passes by itself
        need = self.need(); self.assertTrue(need["yours"]); self.assertIn("Nyx tries again by itself", need["ask"])   # true while Nyx runs
        (self.home.config / "STOP").touch(); self.at(self.app, "worktree", "remove", look)   # nothing is in the way any more but the stop
        self.flow(test_revisions.says); self.assertEqual(self.head(), first)   # and it is not tried again
        self.assertIn("let Nyx run again", self.need()["ask"], "Nyx is stopped and tries nothing by itself, and the owner is told that it does")


if __name__ == "__main__":
    unittest.main()
