# SPDX-License-Identifier: AGPL-3.0-only
"""A coding task done again from its own earlier change: one further commit, measured whole, and nothing proposed."""
import pathlib, subprocess, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, state
from test_codehost import Fixture
from test_flow import coder

ASKED = "Add more.txt."


def writes(name):
    def engine(app, job, brief, inputs, folder):
        (pathlib.Path(folder) / name).write_text("x\n")
        return f"added {name}"
    return engine


class Revised(Fixture):
    def earlier(self):
        """The pull request item a first change became."""
        self.flow(coder)
        (item,) = [one for one in self.state_items() if one["kind"] == "pull-request"]
        return item
    def revised(self, item, engine):
        """The task done again by this engine. However it ends, the branch holds the earlier change, no copy is left and no item was made."""
        before, st = [one["id"] for one in self.state_items()], self.home.state()
        try:
            with state.lock(self.home.data):
                return run.coded(self.home, st, run.applications(self.home)["example"], "fix", engine, "what to do", [st.noted(item["id"], "task")], self.home.host(), "coder",
                                 revising={"commit": item["content"]["commit"], "asked": ASKED})
        finally:
            st.db.close()
            self.assertEqual(run.git(self.app, "rev-parse", item["content"]["branch"]), item["content"]["commit"])
            self.assertEqual(len(run.git(self.app, "worktree", "list").splitlines()), 1)
            self.assertEqual([one["id"] for one in self.state_items()], before)
    def parents(self, commit): return run.git(self.app, "log", "-1", "--format=%P", commit).split()

    def test_the_task_a_change_was_made_for_is_kept_with_its_item(self):
        item = self.earlier(); st = self.home.state(); self.addCleanup(st.db.close)
        task = st.noted(item["id"], "task")
        self.assertEqual((task["id"], task["item"]), (f"finder/{item['content']['for']}", item["content"]["for"])); self.assertIn("fixed.txt is missing", task["text"])
        self.assertIsNone(st.noted(item["id"], "nothing")); self.assertIsNone(st.noted("nobody", "task"))
    def test_it_works_on_from_the_earlier_change_with_the_reviewers_words_as_data(self):
        item, seen = self.earlier(), []
        def engine(app, job, brief, inputs, folder):
            seen.append((brief, inputs, (pathlib.Path(folder) / "fixed.txt").exists()))
            return writes("more.txt")(app, job, brief, inputs, folder)
        made = self.revised(item, engine)
        ((brief, inputs, there),) = seen
        self.assertTrue(there); self.assertEqual(inputs[1:], [{"id": "review", "text": ASKED}]); self.assertIn("fixed.txt is missing", inputs[0]["text"])
        self.assertIn(run.REVISE, brief); self.assertNotIn(ASKED, brief)
        self.assertEqual((made["changed"], made["cause"]), (["fixed.txt", "more.txt"], "")); self.assertIn("2 passed", made["checked"])   # the whole change, against the main branch
        self.assertEqual(self.parents(made["commit"]), [item["content"]["commit"]])
        self.assertEqual(run.git(self.app, "show", f"{made['commit']}:more.txt"), "x")
    def test_what_an_engine_committed_and_rewrote_is_one_further_commit(self):
        item = self.earlier()
        def engine(app, job, brief, inputs, folder):
            git = lambda *words: subprocess.run(["git", "-C", str(folder), "-c", "user.name=e", "-c", "user.email=e@example.com", *words], check=True, capture_output=True)
            writes("more.txt")(app, job, brief, inputs, folder); git("add", "-A"); git("commit", "-q", "--amend", "-m", "rewritten")   # the earlier commit itself
            writes("most.txt")(app, job, brief, inputs, folder); git("add", "-A"); git("commit", "-qm", "mine")
            return "committed"
        made = self.revised(item, engine)
        self.assertEqual(made["changed"], ["fixed.txt", "more.txt", "most.txt"]); self.assertEqual(self.parents(made["commit"]), [item["content"]["commit"]])
    def test_an_engine_that_changes_nothing_made_nothing(self):
        made = self.revised(self.earlier(), lambda *told: "nothing to do")
        self.assertEqual((made["changed"], made["cause"], made["commit"]), ([], "it changed no file", ""))
    def test_a_revision_that_breaks_what_the_main_branch_passes_is_not_taken(self):
        self.settings('"echo all good"', '"test ! -f broken.txt"')
        made = self.revised(self.earlier(), writes("broken.txt"))
        self.assertEqual((made["changed"], made["commit"]), ([], "")); self.assertIn("it breaks tests", made["cause"])
    def test_an_engine_that_fails_takes_nothing_of_the_earlier_change(self):
        def fails(*told): raise RuntimeError("it gave up")
        item = self.earlier()
        with self.assertRaisesRegex(RuntimeError, "it gave up"): self.revised(item, fails)


if __name__ == "__main__":
    unittest.main()
