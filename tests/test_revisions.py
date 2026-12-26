# SPDX-License-Identifier: AGPL-3.0-only
"""A pull request is revised as its reviewer asks, by one further commit on its branch and twice at most, and is then handed back with the reason."""
import pathlib, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, run, service
import test_codehost
from test_flow import analyst, coder

Fixture = type("Fixture", (test_codehost.Fixture,), {name: value for name, value in vars(test_codehost.CodeHost).items() if not name.startswith("test_") and name not in ("__dict__", "__weakref__")})   # its code host and its set-up, without its tests


def says(app, job, brief, inputs, folder):
    """A coding engine that does the task, and adds a line for each revision it is asked for."""
    if "A reviewer of the application asked for changes" not in brief: return coder(app, job, brief, inputs, folder)
    with (pathlib.Path(folder) / "fixed.txt").open("a") as file: file.write("and why\n")
    return "said why"


class Revisions(Fixture):
    def setUp(self):
        super().setUp()
        self.words, self.shows = {}, None   # what is asked for of each commit; another head than the branch's, where the code host tells one
        def review(home, application, item, host):
            head = self.shows or self.head()
            return {"head": head, "asked": [{"by": "chief", "text": self.words[head]}] if head in self.words else []}
        patch = unittest.mock.patch.object(codehost, "review", review); patch.start(); self.addCleanup(patch.stop)
        self.started = []
    def engine(self, does=says):
        def works(*given): self.started.append(given[1]); return does(*given)
        return works
    def at(self, folder, *words): return subprocess.run(["git", "-C", str(folder), *words], check=True, capture_output=True, text=True).stdout.strip()
    def head(self): return self.at(self.bare, "rev-parse", self.item["content"]["branch"])
    def local(self): return self.at(self.app, "rev-parse", self.item["content"]["branch"])
    def now(self): return service.item(self.home, self.item["id"])
    def record(self, do):
        st = self.home.state()
        try: return do(st)
        finally: st.db.close()
    def rounds(self): return self.record(lambda st: st.rounds(self.item["id"]))
    def need(self): return service.need(self.home, self.now(), run.applications(self.home))
    def begun(self):
        """One pull request that is open at the code host, and of whose commit changes are asked for: that commit."""
        self.item = self.proposal(); self.assertIn("open for the authority", self.item["reason"]); first = self.item["content"]["commit"]; self.assertEqual(self.head(), first); self.ask(); return first
    def ask(self): self.words[self.head()] = "Say why."
    def revised(self, first, count=1):
        head = self.head(); self.assertEqual((self.at(self.bare, "rev-parse", f"{head}~1"), self.at(self.bare, "rev-list", "--count", f"{first}..{head}")), (first, "1"))
        found = self.now(); self.assertEqual((found["status"], found["content"]["commit"], self.local()), ("held", head, head)); self.assertIn(f"revised as chief asked, {count} of 2", found["reason"])
    def as_before(self, first):
        """The item, its local branch and the branch at the code host are what they were before a revision."""
        self.assertEqual((self.now()["content"], self.local(), self.head()), (self.item["content"], first, first))

    def test_asked_once_it_is_one_further_commit_on_the_same_branch(self):
        first = self.begun(); told = []
        def looks(app, job, brief, inputs, folder): told.append((brief, inputs)); return says(app, job, brief, inputs, folder)
        self.flow(looks); self.revised(first); self.assertEqual(len(self.host.made("POST")), 1)
        ((brief, inputs),) = told; self.assertNotIn("Say why.", brief); self.assertIn("fixed.txt is missing", inputs[0]["text"]); self.assertEqual(inputs[1], {"id": "review", "text": "chief:\nSay why."})   # its task, and the reviewer's words as data
        head = self.head(); self.flow(self.engine()); self.assertEqual((self.head(), self.started), (head, [])); self.assertIn("1 of 2", self.now()["reason"])
        self.assertEqual(self.record(lambda st: st.edited()), set())   # no person changed it
    def test_a_push_whose_answer_was_lost_is_found_and_not_made_again(self):
        first = self.begun(); push, calls = codehost.push, []
        def lost(*given): calls.append(given[3:]); done = push(*given); done.returncode = 1; return done
        with unittest.mock.patch.object(codehost, "push", lost):
            self.flow(says); self.assertIn("it can't be told whether the revision arrived", self.now()["reason"]); self.assertEqual(self.rounds()[-1]["stands"], "made"); self.assertFalse(self.need()["yours"])
            self.flow(says)
        self.assertEqual(len(calls), 1); self.assertFalse(any(word.startswith(("+", "--force", "-f")) for word in calls[0])); self.revised(first)
    def test_what_stands_in_the_way_leaves_it_as_it_was_and_once_lifted_it_is_revised(self):
        first = self.begun(); run.cycle(self.home, {"plain": analyst}); (kept,) = self.rounds()   # no engine is there
        self.assertEqual(kept["stands"], "asked"); self.assertIn("chief asked for changes; not revised yet: no coding engine", self.now()["reason"])
        def left():
            self.flow(self.engine()); self.assertEqual((self.started, self.rounds()), ([], [kept])); self.as_before(first)
        left_to_itself = lambda: (self.assertFalse(self.need()["yours"]), self.assertIn("fix revises it by itself", self.need()["ask"]))
        left_to_itself()
        with self.subTest("a stop"): (self.home.config / "STOP").touch(); left(); self.assertIn("once you let Nyx run again", self.need()["ask"]); (self.home.config / "STOP").unlink()
        with self.subTest("the day's coding tasks"):
            self.settings("[jobs.finder]", "[limits]\ncoding_tasks_a_day = 1\n[jobs.finder]"); left(); self.assertIn("not revised yet: coding tasks a day: 1 of 1", self.now()["reason"]); left_to_itself()
            left(); self.assertEqual(sum("not revised yet: coding tasks" in line.get("reason", "") for line in service.timeline(self.home, self.item["id"])), 1)   # said once
            self.settings("coding_tasks_a_day = 1", "coding_tasks_a_day = 9")
        with self.subTest("the job switched off"):
            self.settings("[jobs.fix]\nenabled = true", "[jobs.fix]\nenabled = false"); left(); need = self.need(); self.assertTrue(need["yours"]); self.assertIn("fix is switched off", need["ask"])
            self.settings("[jobs.fix]\nenabled = false", "[jobs.fix]\nenabled = true")
        self.flow(self.engine()); self.assertEqual(self.started, ["fix"]); self.revised(first)
    def test_an_engine_that_fails_is_asked_again_only_after_a_while(self):
        first = self.begun()
        def broken(*given): raise RuntimeError
        for _ in range(2): self.flow(self.engine(broken)); self.assertEqual((self.started, self.rounds()[-1]["stands"]), (["fix"], "asked")); self.assertIn("not revised yet: RuntimeError", self.now()["reason"]); self.as_before(first)
        self.record(lambda st: st.say(f"revise/{self.item['id']}", "0")); self.flow(self.engine()); self.assertEqual(len(self.started), 2); self.revised(first)
    def test_a_revision_that_comes_to_nothing_or_is_refused_is_handed_back_and_nothing_is_pushed(self):
        def writes(name):
            def engine(app, job, brief, inputs, folder): (pathlib.Path(folder) / name).write_text("x\n"); return "done"
            return engine
        for does, why in ((lambda *given: "nothing to do", "a revision came to nothing: it changed no file"), (writes("broken.txt"), "it breaks tests that pass without it"), (writes("guarded.txt"), "the guard refused the revision: changes guarded paths: guarded.txt")):
            with self.subTest(why):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.settings('"echo all good"', '"test ! -f broken.txt"'); self.settings("refused = []", 'refused = ["guarded.txt"]'); first = self.begun()
                self.flow(does); self.as_before(first); found = self.now(); self.assertEqual(found["status"], "held"); self.assertIn(why, found["reason"]); self.assertIn("so Nyx hands it back", found["reason"])
                self.assertEqual(self.rounds()[-1]["stands"], "handed"); need = self.need(); self.assertTrue(need["yours"]); self.assertIn("Nyx hands this back: ", need["ask"]); self.assertIn(why, need["ask"])
                self.flow(self.engine()); self.assertEqual(self.started, []); self.as_before(first); self.assertEqual(self.now()["reason"], found["reason"])   # for good
    def test_a_request_taken_back_while_the_engine_works_pushes_nothing(self):
        first = self.begun()
        def meanwhile(*given): self.words.clear(); return says(*given)
        self.flow(meanwhile); self.as_before(first); self.assertEqual(self.rounds(), []); self.assertIn("review and merge are theirs", self.now()["reason"])
    def test_one_that_needed_a_yes_waits_for_a_new_one(self):
        first = self.begun(); self.record(lambda st: (st.db.execute("update items set marks = 'U' where id = ?", (self.item["id"],)), st.approve(self.item["id"], self.item["content"], "the-owner")))
        self.flow(says); self.assertEqual((self.now()["status"], self.head()), ("waiting", first)); need = self.need(); self.assertTrue(need["yours"]); self.assertIn("Put this revised change into its pull request at code.example?", need["ask"])
        self.flow(self.engine()); self.assertEqual((self.now()["status"], self.head(), self.started), ("waiting", first, []))
        found = self.now(); self.assertEqual(service.approve(self.home, found["id"], found["fingerprint"], "the-owner")["result"], "held"); self.revised(first)
    def test_a_third_request_is_handed_back(self):
        first = self.begun()
        for count in (1, 2): self.flow(says); self.revised(first, count); first = self.head(); self.ask()
        self.flow(self.engine()); self.assertEqual((self.head(), self.started), (first, [])); self.assertIn("after 2 revisions, the most Nyx makes", self.now()["reason"]); self.assertTrue(self.need()["yours"])
    def test_a_code_host_that_still_shows_the_earlier_commit_after_a_push_hands_nothing_back(self):
        first = self.begun(); self.flow(says); self.shows = first; self.flow(self.engine()); self.assertEqual(self.started, []); self.revised(first)
    def test_a_merge_after_a_revision_counts_one_right(self):
        first = self.begun(); self.flow(says); self.revised(first); self.host.pulls[0].update(state="closed", merged_at="2030-01-01T00:00:00Z")
        self.flow(says); self.assertEqual(self.now()["status"], "done"); self.assertEqual(service.records(self.home)[("example", "fix")]["right"], 1)


if __name__ == "__main__":
    unittest.main()
