# SPDX-License-Identifier: AGPL-3.0-only
"""`answerable` with "before its merge" tells of a merged change as it stood before, and a change that still waited for a yes is told of as one that had it: its question was "Go on with this change?", and it is told as "Review this change and merge it yourself"."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service
import test_needs


class WaitingChangeToldAsHeldAfterItsMerge(test_needs.Kept):
    def before_its_merge(self):
        """The question and the labels of its answers, as `run.answered` asks for them when a change was merged."""
        apps = run.applications(self.home)
        found = self.record(lambda st: service.answerable(self.home, st, st.item("1"), apps, {"before its merge": True}))
        return found["ask"], self.labels(found)

    def test_a_change_that_waited_for_a_yes_is_told_of_as_it_stood(self):
        self.pull("1", run.WAITING)   # no code host is named, and it has no yes yet
        commit = run.git(self.app, "rev-parse", "nyx/fix-1")
        self.record(lambda st: st.db.execute("update items set content = json_set(content, '$.commit', ?) where id = '1'", (commit,)))
        stood = self.before_its_merge()
        self.assertEqual(stood, ("Go on with this change? No code host is named for it.", ["Approve", "Reject"]))

        # the owner merges it by hand, and nothing else changes: its item still waits
        self.git("merge", "-q", "--ff-only", "nyx/fix-1"); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.assertTrue(run.merged(run.applications(self.home)["example"], commit))
        self.assertEqual(self.record(lambda st: st.item("1")["status"]), run.WAITING)
        self.assertEqual(self.before_its_merge(), stood, "a merged change is told of with another question than the one that stood before its merge")


if __name__ == "__main__":
    unittest.main()
