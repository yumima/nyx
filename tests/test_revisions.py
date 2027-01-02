# SPDX-License-Identifier: AGPL-3.0-only
"""A pull request is revised as its reviewer asks, by one further commit on its branch and twice at most, and is then handed back with the reason."""
import contextlib, html, io, pathlib, shutil, subprocess, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, codehost, nyx, run, service, session, state, ui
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
        self.ids, self.words, self.shows = [1], {}, None   # what is asked for of each commit; another head than the branch's, where the code host tells one
        def review(home, application, item, host):
            head = self.shows or self.head()
            return {"head": head, "asked": [{"by": "chief", "text": self.words[head], "ids": self.ids}] if head in self.words else []}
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
        self.flow(looks); self.revised(first); self.assertEqual([path.rsplit("/", 1)[1] for _, path, _, _ in self.host.made("POST")], ["pulls", "comments"])
        ((brief, inputs),) = told; self.assertNotIn("Say why.", brief); self.assertIn("fixed.txt is missing", inputs[0]["text"]); self.assertEqual(inputs[1], {"id": "review", "text": "chief:\nSay why."})   # its task, and the reviewer's words as data
        head = self.head(); self.flow(self.engine()); self.assertEqual((self.head(), self.started), (head, [])); self.assertIn("1 of 2", self.now()["reason"])
        self.assertEqual(self.record(lambda st: st.edited()), set())   # no person changed it
    def test_the_finish_line_is_listed_as_not_reviewed_for_a_commit_no_job_reviewed(self):
        self.begun(); plan = service.item(self.home, self.item["content"]["for"])
        self.record(lambda st: st.edit_item(plan["id"], {**plan["content"], "done": ["It holds."]})); self.flow(says)
        self.assertIn("The task's finish line:\n- not reviewed: It holds.\n", self.now()["content"]["summary"])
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
    def test_a_crash_while_it_is_written_down_leaves_the_revision_to_be_found_again(self):
        first = self.begun(); real = state.State.set_item
        def dies(st, id, status, reason, ref=None):
            if "revised as" in reason: raise RuntimeError("the power went")
            return real(st, id, status, reason, ref)
        with unittest.mock.patch.object(state.State, "set_item", dies): self.flow(says)
        self.assertEqual(self.rounds()[-1]["stands"], "made"); self.flow(self.engine()); self.assertEqual(self.started, []); self.revised(first)
    def test_what_is_asked_for_while_a_revision_is_made_is_part_of_it(self):
        first, told = self.begun(), []
        def more(app, job, brief, inputs, folder): told.append(inputs[1]["text"]); self.words[first], self.ids = "Say why. And when.", [1, 2]; return says(app, job, brief, inputs, folder)
        self.flow(more); self.as_before(first); self.assertEqual(self.rounds()[-1]["asked"], "chief:\nSay why. And when.")   # the one made of half of it goes nowhere
        self.flow(more); self.assertEqual(told, ["chief:\nSay why.", "chief:\nSay why. And when."]); self.revised(first)
    def test_a_request_taken_back_while_the_engine_finds_nothing_to_do_hands_nothing_back(self):
        first = self.begun()
        def meanwhile(*given): self.words.clear(); return "nothing to do"
        self.flow(meanwhile); self.as_before(first); self.assertEqual(self.rounds(), []); self.ask(); self.flow(says); self.revised(first)   # and a later one is heard
    def test_a_branch_taken_back_after_a_revision_is_the_authoritys_once_a_slow_code_host_is_ruled_out(self):
        first = self.begun(); self.flow(says); self.revised(first); self.at(self.bare, "update-ref", f"refs/heads/{self.item['content']['branch']}", first)
        self.flow(self.engine()); self.assertIn("1 of 2", self.now()["reason"])
        with unittest.mock.patch.object(run, "LAG", 0): self.flow(self.engine())
        self.assertIn("taken back to the commit before the revision, so Nyx hands it back", self.now()["reason"]); self.assertTrue(self.need()["yours"]); self.assertEqual((self.started, self.head()), ([], first))
    def test_what_a_revision_changed_and_what_its_tests_said_is_a_comment_and_a_persons_words_stay(self):
        self.begun(); self.host.pulls[0]["body"] += "\nCloses #12"; before = self.host.pulls[0]["body"]
        self.settings('"echo all good"', '"echo all good", "echo once more"'); host = self.home.config / "host.toml"; kept = host.read_text()
        with unittest.mock.patch.object(codehost, "pages", return_value=(500, None)): self.flow(says)   # the code host doesn't say what is there
        host.write_text(kept.replace('proposals = "open"', 'proposals = "no"')); self.flow(self.engine()); self.assertEqual(self.host.said, [])   # nothing is said there without the owner's leave
        host.write_text(kept)
        for _ in range(2): self.flow(self.engine())
        (said,) = self.host.said; self.assertIn("3 passed", said); self.assertIn("said why", said); self.assertIn(self.head()[:12], said); self.assertEqual((self.host.pulls[0]["body"], self.started), (before, []))
    def test_a_comment_whose_answer_was_lost_is_not_written_twice(self):
        self.begun(); self.host.lost = True; self.flow(says)
        for _ in range(3): self.flow(self.engine())
        self.assertEqual(len(self.host.said), 1)
    def test_neither_a_key_nor_this_computers_folders_are_told_at_the_code_host(self):
        key = "gh" + "p_" + "a1B2" * 9; told = lambda text: codehost.told_outside(self.home, run.applications(self.home)["example"], {"summary": text})
        self.assertNotIn(key, told(f"It printed {key}.")); self.assertIn("left out", told(f"It printed {key}.")); self.assertRegex(told(f"Changed beyond its files.\n\nIt works.\n\nIt printed {key}.\n\nMore of it."), r"^Changed beyond its files\.\n\nIt works\.\n\nThe rest of what the engine said is left out: it holds what looks like [^\n]*\.$"); self.assertEqual(told(f"In {pathlib.Path.home()}/x."), "In ~/x.")
    def test_remarks_that_can_be_read_after_all_have_it_made_again(self):
        self.ids = ["1?"]; first = self.begun(); branch = self.item["content"]["branch"]; self.at(self.app, "worktree", "add", "-q", str(self.root / "look"), branch); self.flow(says)
        self.at(self.app, "worktree", "remove", str(self.root / "look")); self.ids = [1]; self.words[first] = "Say why.\na.py, line 3: Here."; self.flow(self.engine())
        self.assertEqual((len(self.started), self.rounds()[-1]["asked"]), (1, "chief:\nSay why.\na.py, line 3: Here.")); self.revised(first)
    def test_nyx_ended_in_the_middle_of_a_push_waits_for_what_may_have_arrived(self):
        first = self.begun()
        with unittest.mock.patch.object(codehost, "revise", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.flow(says)
        self.words[first], self.ids = "And when.", [1, 2]; self.flow(self.engine()); self.assertEqual((self.started, self.rounds()[-1]["stands"]), ([], "made"))
        with unittest.mock.patch.object(run, "LAG", 0): self.flow(self.engine())
        self.assertEqual((len(self.started), self.rounds()[-1]["asked"]), (1, "chief:\nAnd when.")); self.revised(first)
    def test_a_hindrance_told_in_other_words_each_time_is_the_owners_after_a_while_too(self):
        self.begun(); tries = iter(range(9))
        with unittest.mock.patch.object(codehost, "revise", side_effect=lambda *given: (_ for _ in ()).throw(codehost.NotReady(f"no connection after {next(tries)} ms"))):
            self.flow(says); self.assertFalse(self.need()["yours"]); began = self.record(lambda st: st.said_of(f"hindered/{self.item['id']}"))
            self.flow(self.engine()); self.assertEqual(self.record(lambda st: st.said_of(f"hindered/{self.item['id']}")), began); self.assertIn("after 1 ms", self.now()["reason"])
            with unittest.mock.patch.object(run, "AGAIN", 0): self.assertTrue(self.need()["yours"])
        with unittest.mock.patch.object(codehost, "revise", side_effect=RuntimeError): self.flow(self.engine())
        self.assertIsNone(self.record(lambda st: st.said_of(f"hindered/{self.item['id']}")))   # that one is over, and a later one begins anew
    def test_what_is_ready_is_not_made_again_for_a_request_less_or_remarks_that_cannot_be_read(self):
        self.ids = [1, 2]; first = self.begun(); branch = self.item["content"]["branch"]; self.at(self.app, "worktree", "add", "-q", str(self.root / "look"), branch); self.flow(says)
        self.ids = [1]; self.words[first] = "(its remarks on single lines could not be read)"; self.at(self.app, "worktree", "remove", str(self.root / "look"))
        self.flow(self.engine()); self.assertEqual(self.started, []); self.revised(first)
    def test_a_push_that_may_have_arrived_is_waited_for_before_it_is_made_again(self):
        first = self.begun(); push = codehost.push
        def lost(*given): done = push(*given); done.returncode = 1; return done
        with unittest.mock.patch.object(codehost, "push", lost): self.flow(says)
        self.shows = first; self.words[first], self.ids = "And when.", [1, 2]; self.flow(self.engine()); self.assertEqual((self.started, self.rounds()[-1]["stands"]), ([], "made"))   # the code host is slow to show it
        self.shows = None; self.flow(self.engine()); self.assertEqual(self.started, []); self.revised(first)
    def test_nothing_is_handed_back_while_the_code_host_gives_no_answer(self):
        first = self.begun(); real = codehost.review
        def meanwhile(*given): away.start(); return "nothing to do"
        away = unittest.mock.patch.object(codehost, "review", return_value=None); self.flow(meanwhile); away.stop()
        self.assertEqual(self.rounds()[-1]["stands"], "asked"); self.assertIn("not revised yet: the code host gave no answer", self.now()["reason"]); self.as_before(first)
    def test_a_yes_to_a_revision_that_was_dropped_meanwhile_is_not_said_to_be_opened(self):
        first = self.begun(); self.record(lambda st: (st.db.execute("update items set marks = 'U' where id = ?", (self.item["id"],)), st.approve(self.item["id"], self.item["content"], "the-owner")))
        self.flow(says); found = self.now(); self.words[first], self.ids = "And when.", [1, 2]
        did = service.approve(self.home, found["id"], found["fingerprint"], "the-owner"); told = service.came(self.home, "approve", found["id"], f"{did['result']}: {did['reason']}")
        self.assertEqual((told["tone"], told["done"]), ("bad", "This revision was not added.")); self.assertIn("revises it by itself", told["next"]); self.as_before(first)
    def test_a_branch_that_is_checked_out_is_not_moved_and_one_that_is_gone_is_made_anew(self):
        first = self.begun(); branch = self.item["content"]["branch"]; self.at(self.app, "worktree", "add", "-q", str(self.root / "look"), branch)
        self.flow(says); self.assertIn("can't be added yet: its branch is checked out", self.now()["reason"]); self.assertFalse(self.need()["yours"]); self.record(lambda st: st.say(f"hindered/{self.item['id']}", f"{self.now()['content']['commit']} {time.time() - 1000}")); need = self.need(); self.assertTrue(need["yours"]); self.assertIn("go to another branch there", need["ask"]);   # it may have passed by itself; it did not
        self.assertEqual((self.local(), self.head()), (first, first)); self.assertEqual(self.at(self.root / "look", "status", "--porcelain"), "")
        shutil.move(self.root / "look", self.root / "gone"); self.flow(self.engine()); self.assertEqual(self.started, []); self.revised(first)   # a folder that is no more stands in nobody's way
        second = self.head(); self.ask(); self.at(self.app, "worktree", "prune"); self.at(self.app, "branch", "-D", branch); self.flow(says); self.revised(second, 2)
    def test_only_what_is_kept_of_this_very_revision_makes_it_the_owners(self):
        self.begun(); self.at(self.app, "worktree", "add", "-q", str(self.root / "look"), self.item["content"]["branch"]); self.flow(says); key, long_ago = f"hindered/{self.item['id']}", time.time() - 2 * run.AGAIN
        self.record(lambda st: st.say(key, f"{self.now()['content']['commit']} {long_ago}")); need = self.need(); self.assertTrue(need["yours"]); self.assertTrue(need["ask"].startswith("A revision is ready, and can't be added yet: its branch is checked out"), need["ask"]); self.assertTrue(need["ask"].endswith(". Nyx tries again by itself."), need["ask"])
        self.record(lambda st: st.say(key, f"{'f' * 40} {long_ago}")); self.assertFalse(self.need()["yours"])   # kept of another commit
        self.record(lambda st: st.unsay(key)); self.assertFalse(self.need()["yours"])
    def test_what_goes_wrong_with_one_ends_nothing_else(self):
        first = self.begun(); real, broken = codehost.moved, unittest.mock.Mock(side_effect=OSError)
        with unittest.mock.patch.object(codehost, "moved", broken): did = self.flow(self.engine())
        self.assertTrue(broken.called); self.assertEqual(self.started, []); self.as_before(first); self.assertIn("not revised yet: OSError", self.now()["reason"]); self.assertIsNotNone(did)
    def test_what_only_the_owner_can_put_right_is_said_to_be_theirs_and_starts_no_engine(self):
        first = self.begun(); self.flow(lambda *given: (_ for _ in ()).throw(RuntimeError())); self.record(lambda st: st.say(f"revise/{self.item['id']}", "0")); host = self.home.config / "host.toml"; before = host.read_text()
        self.assertIn('proposals = "open"', before)
        for text, why in ((before.replace('proposals = "open"', 'proposals = "no"'), "hasn't let Nyx push"), (before.replace("[applications.example]", '[applications.example]\nreview_rule = "waived"'), "the review rule is waived")):
            with self.subTest(why): host.write_text(text); self.flow(self.engine()); self.assertEqual(self.started, []); need = self.need(); self.assertTrue(need["yours"]); self.assertIn("Changes were asked for, and Nyx can't make them: ", need["ask"]); self.assertIn(why, need["ask"])
        host.write_text(before); self.flow(says); self.revised(first)
    def test_a_yes_while_the_code_host_is_away_is_said_to_be_kept(self):
        first = self.begun(); self.record(lambda st: (st.db.execute("update items set marks = 'U' where id = ?", (self.item["id"],)), st.approve(self.item["id"], self.item["content"], "the-owner")))
        self.flow(says); found = self.now(); self.assertEqual(found["status"], "waiting")
        with unittest.mock.patch.object(codehost, "standing", return_value=None), unittest.mock.patch.object(codehost, "review", return_value=None):
            did = service.approve(self.home, found["id"], found["fingerprint"], "the-owner"); told = service.came(self.home, "approve", found["id"], f"{did['result']}: {did['reason']}")
            self.assertEqual((told["tone"], told["done"]), ("soon", "Your yes is kept.")); self.assertIn("adds this revision once code.example answers", told["next"]); self.assertFalse(self.need()["yours"])
        self.flow(self.engine()); self.revised(first)
    def test_a_revision_of_a_proof_waits_while_the_main_branchs_own_tests_fail(self):
        def adds(app, job, brief, inputs, folder): (pathlib.Path(folder) / "tests").mkdir(exist_ok=True); (pathlib.Path(folder) / "tests/test_new.txt").write_text("new\n"); return "added a test"
        self.flow(adds); (self.item,) = service.inbox(self.home); self.assertIn("open for the authority", self.item["reason"]); self.assertEqual(self.item["content"]["paths"], ["tests/test_new.txt"]); first = self.item["content"]["commit"]; self.ask()
        self.settings("[jobs.fix]", "[jobs.fix]\nproof = true"); real, runs, began = run.on_main, [], time.time()
        def counted(*given): runs.append(given); return real(*given)
        def later(hours):
            with unittest.mock.patch.object(run.time, "time", lambda: began + hours * 3600): self.flow(self.engine())
        words = "not revised yet: the main branch's own tests don't all pass on commit "
        waits = lambda: service.status(self.home)["applications"]["example"]["waits"]
        def told_everywhere():
            """Every view says why the job waits, though its own turn found nothing new, and none tells it as passed."""
            self.assertIn(words, self.now()["reason"]); why = self.now()["reason"].partition("not revised yet: ")[2]
            self.assertEqual(waits(), {"fix": why}); self.assertEqual(api.answer(self.home, "/status", {})["applications"]["example"]["waits"], {"fix": why})
            about = next(one for one in service.jobs(self.home) if one["job"] == "fix"); self.assertEqual((about["ok"], service.standing(about, "")), (False, "skipped"))
            self.assertIn(words.partition(": ")[2], about["last"]); self.assertTrue(f"skipped: {why}".startswith(about["last"])); self.assertIn(about["last"], html.unescape(ui.page(self.home, "token", view="agents")))
            with contextlib.redirect_stdout(io.StringIO()) as out: nyx.command(self.home, "status", [], run, service)
            self.assertIn(f"  fix waits: {why}\n", out.getvalue())
            typed, shown = ["/status", "/quit"], []; session.run(self.home, lambda prompt: typed.pop(0), shown.append); self.assertIn(f"    fix waits: {why}", shown)
        with unittest.mock.patch.object(run, "on_main", counted):
            self.flow(self.engine()); self.assertEqual(len(runs), 1); told_everywhere()
            run.cycle(self.home, {"plain": analyst, "coder": self.engine()}, only=("example", "fix")); self.assertEqual(len(runs), 2); told_everywhere()   # a person runs it, moments after that try
            later(1); told_everywhere(); told = len(service.timeline(self.home, self.item["id"])); later(2)
            self.assertEqual((len(runs), self.started), (2, [])); told_everywhere(); self.assertEqual(len(service.timeline(self.home, self.item["id"])), told)   # said once
            later(25); self.assertEqual((len(runs), self.started, self.rounds()[-1]["stands"]), (3, [], "asked")); told_everywhere(); self.as_before(first)
            with unittest.mock.patch.object(run, "barred", lambda *given: "off"): later(26)
            self.assertIn("not revised yet: off", self.now()["reason"]); self.assertEqual(waits(), {})   # it waits for another reason, which its pull request says
            later(27); told_everywhere(); self.words.clear(); later(28); self.assertEqual((len(runs), waits()), (3, {}))   # taken back by who asked: nothing waits
    def test_a_merge_after_a_revision_counts_one_right(self):
        first = self.begun(); self.flow(says); self.revised(first); self.host.pulls[0].update(state="closed", merged_at="2030-01-01T00:00:00Z")
        self.flow(says); self.assertEqual(self.now()["status"], "done"); self.assertEqual(service.records(self.home)[("example", "fix")]["right"], 1)


if __name__ == "__main__":
    unittest.main()
