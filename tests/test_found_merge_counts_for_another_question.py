# SPDX-License-Identifier: AGPL-3.0-only
"""A merge is counted against a suggestion that was made to another question: what was suggested while a change could not be opened yet is taken as the advice on merging it, once it is open and merged."""
import json, pathlib, sys, types, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service, suggest
import test_needs, test_path


class MergeCountsForAnotherQuestion(test_needs.Kept):
    def test_a_merge_is_no_answer_to_what_was_asked_before_the_change_was_open(self):
        (self.home.config / "host.toml").write_text(test_path.HOST + '[engines.wise]\nkind = "model"\nruns = "local"\nstrong = true\n')
        self.settings(more='[code_host]\nconnector = "github"\n'); self.pull("1")
        commit = run.git(self.app, "rev-parse", "nyx/fix-1")
        self.record(lambda st: st.db.execute("update items set content = json_set(content, '$.commit', ?) where id = '1'", (commit,)))

        # it can't be opened until a setting is written, and to that question a no is suggested
        item = service.item(self.home, "1"); before = self.need_as(item)
        self.assertIn("can't be opened at the code host until", before["ask"]); self.assertEqual(self.labels(before), ["In host.toml", "Reject"])
        words = json.dumps({"answer": "2", "why": "It can't be opened.", "wrong_if": "the setting is written", "missing": ""})
        row = suggest.make(self.home, item, run.applications(self.home), {"wise": types.SimpleNamespace(ask=lambda system, turns: words)})
        self.assertEqual((row["came"], row["label"]), ("suggested", "Reject"))

        # it is opened: the question is another one now, and nothing was suggested for it
        self.record(lambda st: st.set_item("1", run.HELD, "open for the authority", test_needs.PULL))
        item = service.item(self.home, "1"); after = self.need_as(item)
        self.assertIn("Review this change and merge it at", after["ask"])
        self.assertIsNone(self.record(lambda st: st.suggestion("1", suggest.mark(st, item, after))))

        # the owner merges it
        self.git("merge", "-q", "--ff-only", "nyx/fix-1"); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.assertEqual(self.record(lambda st: run.carry(self.home, st, run.applications(self.home)["example"], st.item("1"))[0]), run.DONE)
        self.assertEqual(self.record(suggest.agreement), {}, "the merge was counted as the owner's answer to another question")


if __name__ == "__main__":
    unittest.main()
