# SPDX-License-Identifier: AGPL-3.0-only
"""How much review changed of a merged pull request: read with git, kept with its item, and unknown where it can't be told."""
import contextlib, io, os, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, nyx, run, service
from test_codehost import Fixture

REF = "https://code.example/owner/example/pull/1"
UNKNOWN = {"proposed": None, "went": None, "added": None}


def three(app, job, brief, inputs, folder):
    (pathlib.Path(folder) / "fixed.txt").write_text("one\ntwo\nthree\n")
    return "added fixed.txt"


class ReviewMeasured(Fixture):
    def proposal(self):
        """A pull request of three lines, open at the code host."""
        self.settings("[jobs.finder]", '[code_host]\nconnector = "github"\n[jobs.finder]'); self.flow(three)
        (item,) = [one for one in self.state_items() if one["kind"] == "pull-request"]
        self.record(lambda st: st.set_item(item["id"], run.HELD, "open for the authority", REF))
        return item
    def record(self, do):
        st = self.home.state()
        try: return do(st)
        finally: st.db.close()
    def rows(self): return self.record(lambda st: st.merges())
    def main(self): return run.git(self.app, "rev-parse", "origin/main")
    def landing(self): self.git("checkout", "-q", "-B", "landing", "origin/main")
    def squash(self, item, review=lambda: None):
        """The branch is squashed onto the main branch, with what review changed in the same commit. Returns that commit."""
        self.landing(); self.git("merge", "-q", "--squash", item["content"]["branch"]); review(); self.commit("squashed")
        return self.main()
    def cycle(self, sha=""):
        """One cycle in which the code host says it is merged, with this commit. Returns what asked for that commit, and what happened."""
        with unittest.mock.patch.object(codehost, "merge_commit", return_value=sha) as asked, unittest.mock.patch.object(codehost, "standing", return_value="merged"), unittest.mock.patch.object(codehost, "not_ready", return_value=""):
            happened = run.cycle(self.home, {})
        return asked, happened
    def numbers(self, item, proposed, went, added): self.assertEqual(self.rows(), {item["id"]: {"proposed": proposed, "went": went, "added": added, "why": ""}})
    def unknown(self, item, why):
        row = self.rows()[item["id"]]; self.assertIn(why, row["why"]); self.assertEqual(row, UNKNOWN | {"why": row["why"]})
        self.assertTrue(service.merge_words(service.item(self.home, item["id"])).startswith("How much review changed is not known: " + row["why"]))

    def test_a_squash_of_exactly_the_change_went_in_whole(self):
        item = self.proposal(); self.assertNotIn("merge", service.item(self.home, item["id"])); self.assertEqual(service.merge_words(item), "")
        self.cycle(self.squash(item)); self.numbers(item, 3, 3, 0)
    def test_what_review_altered_and_added_is_counted_and_shown(self):
        item = self.proposal()
        def review(): (self.app / "fixed.txt").write_text("one\nTWO\nthree\n"); (self.app / "note.txt").write_text("a note\n")
        self.cycle(self.squash(item, review)); self.numbers(item, 3, 2, 2)
        said, found = io.StringIO(), service.item(self.home, item["id"])
        with contextlib.redirect_stdout(said): nyx.show(self.home, found)
        words = "Of 3 lines proposed, 2 went in; 2 were added at review."
        self.assertIn(f"\n  {words}\n", said.getvalue())
        import ui
        self.assertIn(f"<p>{words}</p>", ui.whole(self.home, "t", found))
    def test_what_the_main_branch_got_in_between_is_not_counted(self):
        item = self.proposal(); self.landing(); (self.app / "other.txt").write_text("somebody else's\n"); self.commit("beside")
        self.cycle(self.squash(item)); self.numbers(item, 3, 3, 0)
    def test_a_merge_commit_is_read_with_git_alone(self):
        item = self.proposal(); self.git("checkout", "-q", item["content"]["branch"]); (self.app / "note.txt").write_text("a note\n"); self.git("add", "-A"); self.git("commit", "-qm", "review")
        self.landing(); self.git("merge", "-q", "--no-ff", "--no-edit", item["content"]["branch"]); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        (self.app / "later.txt").write_text("later\n"); self.commit("the main branch goes on")
        asked, _ = self.cycle(); asked.assert_not_called(); self.numbers(item, 3, 3, 1)
    def test_a_fast_forward_is_unknown(self):
        item = self.proposal(); self.landing(); self.git("merge", "-q", "--ff-only", item["content"]["branch"]); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.cycle(); self.unknown(item, "the main branch was moved onto it")
    def test_a_rebased_change_is_unknown(self):
        item = self.proposal()
        with unittest.mock.patch.dict(os.environ, {"GIT_AUTHOR_DATE": "2020-01-01T00:00:00Z"}): sha = self.squash(item)
        self.cycle(sha); self.unknown(item, "it was rebased")
    def test_a_change_whose_commit_is_gone_is_unknown(self):
        item = self.proposal(); sha = self.squash(item)
        self.record(lambda st: st.edit_item(item["id"], {**item["content"], "commit": "a" * 40}))
        self.cycle(sha); self.unknown(item, "its commit is no longer in the checkout")
    def test_what_cant_be_told_now_is_asked_again_later(self):
        item = self.proposal(); sha = self.squash(item)
        asked, _ = self.cycle(None); asked.assert_called_once(); self.assertEqual(self.rows(), {})
        asked, _ = self.cycle(sha); asked.assert_not_called(); self.assertEqual(self.rows(), {})   # not again so soon
        with unittest.mock.patch.object(run, "AGAIN", 0): self.cycle(sha)
        self.numbers(item, 3, 3, 0); self.assertIsNone(self.record(lambda st: st.said_of(f"compare/{item['id']}")))
    def test_what_nobody_said_in_a_week_is_kept_as_unknown(self):
        item = self.proposal(); self.squash(item); self.cycle(None); self.assertEqual(self.rows(), {})
        with unittest.mock.patch.object(run, "AGAIN", 0), unittest.mock.patch.object(run, "COMPARED_FOR", 0): self.cycle(None)
        self.unknown(item, "did not say in a week")
    def test_one_that_fails_stops_neither_the_next_nor_the_cycle(self):
        item = self.proposal(); sha, real = self.squash(item), run.went_in
        self.record(lambda st: (st.add_item("other", "example", "fix", "pull-request", item["content"], ()), st.set_item("other", run.DONE, "merged at the code host", REF)))
        def fails(home, application, one):
            if one["id"] == item["id"]: raise OSError("no answer")
            return real(home, application, one)
        with unittest.mock.patch.object(run, "went_in", fails): _, happened = self.cycle(sha)
        self.assertEqual(self.rows(), {"other": {"proposed": 3, "went": 3, "added": 0, "why": ""}}); self.assertIn("fix", [job for _, job, _ in happened])
    def test_the_code_host_only_names_a_commit(self):
        item = self.proposal() | {"ref": REF}; application, sha = run.applications(self.home)["example"], "b" * 40
        for answer, said in (((200, {"merged": True, "merge_commit_sha": sha}), sha), ((200, {"merged": False, "merge_commit_sha": sha}), ""), ((500, None), None), ((200, []), None),
                             ((200, {"merged": True, "merge_commit_sha": "main; true"}), ""), ((200, {"merged": True}), "")):
            with self.subTest(answer), unittest.mock.patch.object(codehost, "ask", return_value=answer) as ask:
                self.assertEqual(codehost.merge_commit(self.home, application, item), said); self.assertEqual(ask.call_args.args[2:], ("GET", "/repos/owner/example/pulls/1"))
        with unittest.mock.patch.object(codehost, "ask") as ask:
            self.assertEqual(codehost.merge_commit(self.home, application, item | {"ref": None}), "")
            self.settings('connector = "github"', 'connector = "git"'); self.assertEqual(codehost.merge_commit(self.home, run.applications(self.home)["example"], item), ""); ask.assert_not_called()
    def test_one_a_person_took_over_is_not_compared(self):
        item = self.proposal(); sha = self.squash(item); self.record(lambda st: st.set_item(item["id"], run.DONE, run.TAKEN_OVER, REF))
        asked, _ = self.cycle(sha); asked.assert_not_called(); self.assertEqual(self.rows(), {})


if __name__ == "__main__":
    unittest.main()
