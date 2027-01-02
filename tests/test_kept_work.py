# SPDX-License-Identifier: AGPL-3.0-only
"""What a coding engine finished outlives the end of Nyx: the next run goes on from it and asks no engine again, builds anew what it can't go on from, and never proposes one task's work twice or without its tests."""
import contextlib, copy, json, os, pathlib, shutil, signal, sqlite3, subprocess, sys, threading, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, engines, ledger, nyx, ops, run, service, state, ui
import test_flow, test_not_run, test_place_free
from test_cut_short_anywhere import killed_at
from test_reviewed_before import CRITIC, FINDING, WISE, found

SPARE = test_flow.HOST.replace('[engines.coder]', '[engines.master]\nkind = "coding"\nruns = "local"\ncommand = ["true"]\n[engines.coder]') + 'engines = {build = "coder"}\nspare = {build = "master"}\n'
READ = {"whole": True, "held": False}   # what is known of a review that was shown all and told nothing that stays here


class KeptWork(test_not_run.Base):
    def setUp(self):
        super().setUp(); (self.plan,) = self.planned()
    def notes(self):
        st = self.home.state()
        try: return [json.loads(what) for _, what in st.said_under("built/example")]
        finally: st.db.close()
    def ending(self, how=lambda: (_ for _ in ()).throw(SystemExit(143)), at=1):
        """Nyx is ended when the tests of a change begin for the `at`-th time."""
        return self.measuring(before=lambda count, folder: how() if count == at else None)
    def cut(self, engine=None, **named):
        with self.ending(**named), self.assertRaises(SystemExit): self.build(engine or self.does())
    def decided(self, result): return [line["reason"] for line in service.log(self.home, limit=None) if line.get("stage") == "decide" and line.get("result") == result]
    def one_change(self, askings=1):
        (pull,) = self.pulls(); self.assertEqual(len(self.asked), askings); self.assertIn("Totals: 2 passed", pull["content"]["tests"]); self.assertEqual(self.notes(), [])
        self.assertEqual(run.git(self.app, "rev-parse", pull["content"]["branch"]), pull["content"]["commit"]); self.build(self.does()); self.assertEqual((len(self.pulls()), len(self.asked)), (1, askings))
        return pull
    def critic(self, *answers):
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('reads = ["owner", "plan"]\nmakes = ["pull-request"]\n', 'reads = ["owner", "plan"]\nmakes = ["pull-request"]\nreviewed_by = "critic"\n').replace('reads = ["plan"]\nmakes = ["pull-request"]\n', 'reads = ["plan"]\nmakes = ["pull-request"]\nreviewed_by = "critic"\n') + CRITIC.replace('reads = ["fix"]', 'reads = ["build"]')); self.assertIn("reviewed_by", settings.read_text())
        (self.app / ".nyx/jobs/critic.md").write_text("look closely\n"); (self.app / ".nyx/cases/critic.toml").write_text(""); host = self.home.config / "host.toml"; host.write_text(host.read_text() + WISE); self.commit("a critic")

    def test_ended_in_the_tests_it_goes_on_with_them_and_asks_no_engine(self):
        self.cut(); (branch,) = self.branches(); (note,) = self.notes(); self.assertEqual(run.git(self.app, "rev-parse", branch), note["commit"]); self.assertEqual((len(run.git(self.app, "worktree", "list").splitlines()), self.pulls()), (1, []))
        self.build(self.does()); self.assertEqual(self.one_change()["content"]["commit"], note["commit"]); self.assertEqual(self.decided("gone on with"), ["its engine had finished it before Nyx ended"]); self.assertEqual(self.decided("built anew"), [])
    def test_ended_in_the_review_it_goes_on_and_is_tested_again_first(self):
        self.critic()
        with unittest.mock.patch.object(run, "asked_to_review", side_effect=SystemExit(143)), self.assertRaises(SystemExit): self.build(self.does())
        self.assertEqual(self.pulls(), []); runs = []
        with self.measuring(before=lambda count, folder: runs.append(folder)): self.build(self.does())
        self.assertTrue(runs); self.one_change()
    def test_what_it_was_made_from_changed_so_it_is_built_anew_and_why_is_recorded(self):
        def other_entry(): host = self.home.config / "host.toml"; host.write_text(host.read_text().replace('command = ["true"]', 'command = ["true", "more"]'))
        def record(do):
            st = self.home.state()
            try: do(st)
            finally: st.db.close()
        def moved(): (branch,) = self.branches(); self.git("branch", "-f", branch, "origin/main")
        def main(): (self.app / "fixed.txt").write_text("another's\n"); self.commit("the same file")
        note = lambda **other: lambda: record(lambda st: [st.say(about, json.dumps({**json.loads(what), **other})) for about, what in st.said_under("built/example")])
        changes = {"its branch is gone": lambda: self.git("branch", "-D", *self.branches()), "its branch holds another commit": moved, "its plan was changed since": lambda: record(lambda st: st.edit_item(self.plan, {"title": "add fixed.txt, please"})),
                   "the application's settings were changed since": lambda: self.settings('purpose = "', 'purpose = "really, '), "the main branch changed the same files since": main,
                   "the engine that made it is not the one that would make it now": other_entry,
                   "what the main branch changed since can't be told": note(base="0" * 40)}
        broken = {"no JSON": lambda: record(lambda st: [st.say(about, "{not") for about, _ in st.said_under("built/example")]), "a list": lambda: record(lambda st: [st.say(about, "[1]") for about, _ in st.said_under("built/example")]),
                  "an option for a commit": note(commit="--all"), "a try there is not": note(attempt=9), "a try that is no number": note(attempt=True), "a count that is none": note(resumed=-1)}
        for why, change in [*changes.items(), *((("what was noted of it can't be read", one)) for one in broken.values())]:
            with self.subTest(why):
                self.cut(); change(); self.build(self.does()); self.assertEqual(self.decided("built anew"), [why]); self.assertEqual(self.decided("gone on with"), []); self.assertEqual(len(self.asked), 2)
                (pull,) = self.pulls(); self.assertIn("Totals: 2 passed", pull["content"]["tests"]); self.assertEqual(self.notes(), [])
            self.tearDown(); self.doCleanups(); self.setUp()
    def test_another_file_changed_on_the_main_branch_is_no_reason_to_ask_again(self):
        self.cut(); (self.app / "other.txt").write_text("x\n"); self.commit("another file"); self.build(self.does()); self.one_change(); self.assertEqual(self.decided("built anew"), [])
    def test_ended_while_the_engine_works_nothing_stays_and_it_is_asked_again(self):
        def ends(folder): raise SystemExit(143)
        with self.assertRaises(SystemExit): self.build(self.does(ends))
        self.nothing_left(); self.assertEqual(self.notes(), []); self.asked.clear(); self.build(self.does()); self.one_change()
    def test_one_whose_tests_break_is_handed_back_once_and_never_proposed_broken(self):
        self.settings('"echo all good"', '"test ! -f broken.txt"'); breaks = lambda folder: (folder / "broken.txt").write_text("x"); mends = lambda folder: (folder / "broken.txt").unlink()
        self.cut(self.does(breaks)); self.asked.clear(); self.build(self.does(mends)); self.assertIn("it breaks tests that pass without it", self.asked[0][0]); self.one_change()
    def test_one_that_still_breaks_them_is_not_proposed_and_leaves_nothing(self):
        self.settings('"echo all good"', '"test ! -f broken.txt"'); breaks = lambda folder: (folder / "broken.txt").write_text("x")
        self.cut(self.does(breaks)); self.build(self.does(breaks)); self.assertEqual((len(self.asked), self.pulls(), self.notes()), (2, [], [])); self.nothing_left()
    def test_ended_while_it_is_handed_back_the_broken_one_is_never_gone_on_with(self):
        self.settings('"echo all good"', '"test ! -f broken.txt"'); breaks = lambda folder: (folder / "broken.txt").write_text("x")
        def ends(folder): raise SystemExit(143)
        with self.assertRaises(SystemExit): self.build(self.does(breaks, ends))
        self.nothing_left(); self.assertEqual(self.notes(), []); self.asked.clear(); self.build(self.does()); self.one_change()
    def test_under_a_stop_nothing_goes_on_and_afterwards_it_does(self):
        self.cut(); service.stop(self.home, "the-owner"); self.build(self.does()); self.assertEqual((self.pulls(), len(self.notes())), ([], 1)); service.resume(self.home, "the-owner"); self.build(self.does()); self.one_change()
    def test_ended_by_a_signal_while_the_tests_run_says_nothing_of_the_change_or_its_engine(self):
        """The signal ends the test's own program too: what comes of that is no result."""
        self.addCleanup(engines.OVER.clear)
        with self.measuring(after=lambda count, folder: engines.OVER.set()), self.assertRaises(SystemExit): self.build(self.does())
        engines.OVER.clear(); self.assertEqual((self.pulls(), len(self.notes()), len(self.branches()), self.stuck(), self.decided("breaks tests"), self.decided("made nothing")), ([], 1, 1, [], [], [])); self.build(self.does()); self.one_change()
    def test_ended_twice_it_still_comes_to_one_asking_and_one_change(self):
        self.cut(); self.cut(); self.assertEqual((len(self.asked), len(self.branches())), (1, 1)); self.build(self.does()); self.one_change()
    def test_a_note_that_cant_be_kept_takes_nothing_from_the_work(self):
        real = state.State.say
        def say(st, about, what):
            if about.startswith("built/"): raise sqlite3.OperationalError("disk I/O error")
            return real(st, about, what)
        with unittest.mock.patch.object(state.State, "say", say): self.build(self.does())
        self.one_change()
    def test_it_is_no_second_task_of_the_day(self):
        self.settings("[jobs.build]", "[limits]\ncoding_tasks_a_day = 1\n[jobs.build]"); self.cut(); self.build(self.does()); self.one_change(); self.assertEqual(self.decided("held"), [])
    def test_one_that_goes_on_is_first_and_holds_up_no_other(self):
        self.cut(); self.planned(two=True, after=False); seen = []
        def engine(app, job, brief, inputs, folder): seen.append(len(self.pulls())); (pathlib.Path(folder) / f"more{len(seen)}.txt").write_text("x"); return test_flow.coder(app, job, brief, inputs, folder)
        self.build(engine); self.assertGreaterEqual(seen[0], 1); self.assertEqual(self.notes(), []); self.assertEqual(len(self.pulls()), 1 + len(seen))
    def test_a_revision_taken_over_in_the_review_is_what_goes_on(self):
        self.critic(); real, turns = run.asked_to_review, []
        def review(home, st, application, job_name, one, outcome, *more):
            turns.append(outcome["commit"])
            if len(turns) == 2: raise SystemExit(143)
            return ([FINDING], [], "", READ) if len(turns) == 1 else ([], [], "", READ)
        revises = lambda folder: (folder / "fixed.txt").write_text(f"revised {len(self.asked)}\n")
        with unittest.mock.patch.object(run, "asked_to_review", review):
            with self.assertRaises(SystemExit): self.build(self.does(lambda folder: None, revises))
            self.assertEqual(len(self.asked), 2); self.assertNotEqual(turns[0], turns[1]); (note,) = self.notes(); self.assertEqual(note["commit"], turns[1]); self.build(self.does())
        self.assertEqual(self.one_change(2)["content"]["commit"], turns[1])
    def reviewing(self, *ends):
        """Every review finds something; the ones of these numbers end Nyx."""
        turns = []
        def review(*given):
            turns.append(1)
            if len(turns) in ends: raise SystemExit(143)
            return [FINDING], [], "", READ
        return unittest.mock.patch.object(run, "asked_to_review", review)
    def test_the_revisions_made_before_an_end_count(self):
        self.critic(); revises = lambda folder: (folder / "fixed.txt").write_text(f"revised {len(self.asked)}\n"); first = lambda folder: None
        with self.reviewing(*range(2, 20, 2)):   # each run is ended at its second review
            for _ in range(nyx.REVISIONS):
                with self.assertRaises(SystemExit): self.build(self.does(first, revises))
            self.build(self.does(first, revises))
        self.assertEqual(len(self.asked), 1 + nyx.REVISIONS); (pull,) = self.pulls(); self.assertIn(f"after {nyx.REVISIONS} revision(s)", json.dumps(pull["content"]))
    REVISES = staticmethod(lambda folder: (folder / "fixed.txt").write_text("revised\n"))
    def answers(self, *given):
        """Each review answers by turn, the last again and again; one that is an error is raised."""
        turns = []
        def review(*_):
            turns.append(1); answer = given[min(len(turns), len(given)) - 1]
            if isinstance(answer, BaseException): raise answer
            return answer
        return unittest.mock.patch.object(run, "asked_to_review", review)
    def kept_of(self):
        """What the one pull request keeps of its reviews, for the lessons."""
        (pull,) = self.pulls(); st = self.home.state()
        try: return st.noted(pull["id"], "found"), st.noted(pull["id"], "read")
        finally: st.db.close()
    def test_what_is_known_of_the_reviews_before_an_end_is_known_after_it(self):
        line, end, clean = run.found_words([FINDING]), SystemExit(143), ([], [], "", READ); first = lambda **read: ([FINDING], [], "", {**READ, **read})
        for name, before, after, kept in (("ended in the second review", [first(), end], clean, ([line], READ)), ("its reviewer was told what stays here", [first(held=True), end], clean, ([line], {"whole": True, "held": True})),
                                          ("it was shown a part", [first(whole=False), end], clean, ([line], {"whole": False, "held": False})), ("none was read yet", [end], clean, ([], READ)),
                                          ("the one after it was shown a part", [end], ([], [], "a part", {**READ, "whole": False}), ([], {"whole": False, "held": False})), ("the one after it did not come about", [first(held=True), end], (None, None, "it is away", {"whole": False, "held": False}), ([line], {"whole": False, "held": True}))):
            with self.subTest(name):
                self.setUp(); self.critic()
                with self.answers(*before), self.assertRaises(SystemExit): self.build(self.does(lambda folder: None, self.REVISES))
                with self.answers(after): self.build(self.does())
                self.assertEqual(self.kept_of(), kept); self.assertNotIn(FINDING["wrong"], self.home.ledger.read_text())
    def test_ended_while_it_is_revised_what_was_found_is_kept(self):
        def ends(folder): raise SystemExit(143)
        self.critic()
        with self.answers(([FINDING], [], "", {**READ, "held": True})), self.assertRaises(SystemExit): self.build(self.does(lambda folder: None, ends))
        with self.answers(([], [], "", READ)): self.build(self.does())
        self.assertEqual(self.kept_of(), ([run.found_words([FINDING])], {"whole": True, "held": True}))
    def test_what_could_not_be_kept_right_after_a_review_is_kept_with_its_revision(self):
        real = run.noted_built
        def noted(home, st, about, note):
            if not callable(note): return real(home, st, about, note)
            return real(home, st, about, lambda before: after if (after := note(before)).get("commit") != before["commit"] else None)
        self.critic()
        with unittest.mock.patch.object(run, "noted_built", noted), self.answers(([FINDING], [], "", {"whole": False, "held": True}), SystemExit(143)), self.assertRaises(SystemExit): self.build(self.does(lambda folder: None, self.REVISES))
        with self.answers(([], [], "", READ)): self.build(self.does())
        self.assertEqual(self.kept_of(), ([run.found_words([FINDING])], {"whole": False, "held": True}))
    def test_a_note_that_does_not_say_how_it_was_reviewed_counts_as_not_whole_and_held(self):
        line = run.found_words([FINDING])
        for name, change, lines in (("none", lambda note: [note.pop(one) for one in ("every", "read")], []), ("no read", lambda note: note.pop("read"), []), ("no findings", lambda note: note.pop("every"), []), ("a list", lambda note: note.update(read=[True, False]), []),
                                    ("words", lambda note: note.update(read={"whole": "yes", "held": "no"}), [line]), ("numbers", lambda note: note.update(read={"whole": 1, "held": 0}), [line]), ("findings that are none", lambda note: note.update(every=[1]), [])):
            with self.subTest(name):
                self.setUp(); self.critic()
                with self.answers(([FINDING], [], "", READ), SystemExit(143)), self.assertRaises(SystemExit): self.build(self.does(lambda folder: None, self.REVISES))
                st = self.home.state(); ((about, what),) = st.said_under("built/example"); note = json.loads(what); change(note); st.say(about, json.dumps(note)); st.db.close()
                with self.answers(([], [], "", READ)): self.build(self.does())
                self.assertEqual(self.kept_of(), (lines, {"whole": False, "held": True}))
    def test_what_a_reviewer_told_the_owners_notes_found_before_an_end_never_goes_outside_after_it(self):
        secret, far = "the penguins are sold", '[engines.far]\nkind = "model"\nruns = "outside"\nmonthly_cap = 50\nstrong = true\n'; given = []
        def wise(*answers):
            def reads(app, job, brief, inputs):
                given.append(secret in brief); answer = answers[min(len(given), len(answers)) - 1]
                if isinstance(answer, BaseException): raise answer
                return answer
            return reads
        def maker(app, job, brief, inputs, folder):
            self.asked.append(brief); (pathlib.Path(folder) / "fixed.txt").write_text(f"{len(self.asked)}\n"); return f"mended: {secret}" if len(self.asked) > 1 else "made"
        repeats = found({**FINDING, "wrong": secret})
        for name, changed, later, told, leaves in (("all stays here as before", False, engines.Failed("it is away"), True, True), ("one outside may be asked now", True, engines.Failed("it is away"), False, False), ("and the review comes about", True, found(), False, False), ("and it is revised again", True, None, False, False)):
            with self.subTest(name):
                self.setUp(); self.critic(); self.home.notes_file.write_text(secret + "\n"); given.clear(); host = self.home.config / "host.toml"
                def goes(*answers): given.clear(); self.happened({"plain": lambda *_: [], "coder": maker, "wise": wise(*answers)})
                with self.assertRaises(SystemExit): goes(repeats, SystemExit(143))
                self.assertEqual((given, self.pulls()), ([True, True], [])); (note,) = self.notes(); self.assertIn(secret, note["said"])
                if changed: host.write_text(host.read_text().replace("[applications.example]", far + "[applications.example]")); self.assertIsNotNone(self.home.host())
                if later is None:   # its maker's words of now repeat nothing
                    def maker_now(app, job, brief, inputs, folder): self.assertNotIn(secret, json.dumps([brief, inputs])) if changed else None; (pathlib.Path(folder) / "fixed.txt").write_text("again\n"); return "mended"
                    given.clear(); self.happened({"plain": lambda *_: [], "coder": maker_now, "wise": wise(found(FINDING), found())})
                else: goes(later)
                self.assertEqual(given[0], told); (pull,) = self.pulls(); self.assertEqual(secret in json.dumps(pull["content"]), leaves); self.assertIs(self.kept_of()[1]["held"], True)
    def test_which_lessons_its_maker_was_told_stays_as_it_was_when_the_change_was_made(self):
        def lesson(id):
            st = self.home.state(); st.add_item(id, "example", "build", "item", {"title": id}, ""); st.set_item(id, run.REJECTED, "judged"); st.lesson_proposed(id, "example", "build", "wrong", f"say why, {id}", "the-owner", run.instructed(run.applications(self.home)["example"], "build")); st.lesson_decided(id, "told", "the-owner"); st.db.close()
        self.critic(); lesson("first"); self.cut(); self.assertIn("say why, first", self.asked[0][0]); lesson("second")
        with self.answers(([], [], "", READ)): self.build(self.does())
        (pull,) = self.pulls(); st = self.home.state(); told = st.noted(pull["id"], "lessons"); st.db.close(); self.assertEqual((told, len(self.asked)), (["first"], 1))
    def test_a_note_with_more_revisions_than_the_limit_comes_to_an_end_like_one_at_it(self):
        self.critic()
        with self.reviewing(1), self.assertRaises(SystemExit): self.build(self.does())
        st = self.home.state(); ((about, what),) = st.said_under("built/example"); st.say(about, json.dumps({**json.loads(what), "revisions": nyx.REVISIONS + 1})); st.db.close()
        with self.reviewing(): self.build(self.does())
        self.assertIn("still stand", self.one_change()["content"]["summary"])
    def test_a_sound_change_is_not_set_aside_with_the_one_whose_tests_kill_nyx(self):
        host = self.home.config / "host.toml"; host.write_text(host.read_text().replace('runs = "local"\ncommand', 'runs = "outside"\nmonthly_cap = 50\nat_once = 2\ncommand')); self.planned(two=True, after=False); real, asked = run.tested, self.root / "asked"; asked.write_text("")
        bad = min(f"plan/{one['id']}" for one in self.state_items() if one["kind"] == "item" and one["job"] == "plan")
        def engine(app, job, brief, inputs, folder):
            with open(asked, "a") as file: file.write("x")
            (pathlib.Path(folder) / ("bad.txt" if inputs[0]["id"] == bad else "good.txt")).write_text("x"); return "did"
        def tested(home, application, one, folder=None):
            if folder and (pathlib.Path(folder) / "bad.txt").exists(): time.sleep(0.5); os.kill(os.getpid(), signal.SIGKILL)
            time.sleep(0.2); return real(home, application, one, folder)
        killed = 0
        for _ in range(run.IN_A_ROW + 3):
            if (pid := os.fork()) == 0:
                try:
                    with unittest.mock.patch.object(run, "tested", tested): self.build(engine)
                finally: os._exit(0)
            killed += os.waitpid(pid, 0)[1] == signal.SIGKILL
        self.assertEqual(killed, run.IN_A_ROW + 1); self.assertEqual(len(self.decided("set aside")), 1); self.assertEqual([one["content"]["paths"] for one in self.pulls()], [["good.txt"]]); self.assertLessEqual(len(asked.read_text()), 3)
    def both(self, wise, coder=None): return self.happened({"plain": lambda *_: [], "coder": coder or self.does(), "wise": wise})
    def test_what_nyx_ends_with_itself_is_no_answer_and_the_review_is_done_at_the_next_start(self):
        """Nyx knows that it is being ended, and the work is beside its main thread, as what was pressed on a page is."""
        self.addCleanup(engines.OVER.clear)
        def ends(*given): engines.OVER.set(); raise engines.Away("the engine was ended")
        def revision(*given): return ends() if len(self.asked) > 1 else self.does()(*given)
        for name, wise, coder in (("in the review", ends, None), ("in the revision", lambda *_: found(FINDING), lambda *given: (self.asked.append(1), ends())[1] if self.asked else self.does()(*given))):
            with self.subTest(name):
                self.setUp(); self.critic(); work = threading.Thread(target=self.both, args=(wise, coder)); work.start(); work.join(60); engines.OVER.clear()
                self.assertEqual((self.pulls(), len(self.notes()), len(self.branches())), ([], 1, 1)); self.both(lambda *_: found()); (pull,) = self.pulls(); self.assertIn("Reviewed by critic", pull["content"]["summary"]); self.assertEqual(self.notes(), [])
    def programs(self):
        """A builder and a reviewer that are real programs; the reviewer says that it reads, and reads on for long."""
        self.critic(); self.reads = self.root / "reads"; (self.root / "code.sh").write_text("echo fixed > fixed.txt\necho did\n"); (self.root / "read.sh").write_text(f"cat > /dev/null\ntouch '{self.reads}'\nsleep 60\n")
        host = self.home.config / "host.toml"; host.write_text(host.read_text().replace('command = ["true"]', f'command = ["sh", "{self.root}/code.sh"]').replace("[engines.wise]\n", f'[engines.wise]\ncommand = ["sh", "{self.root}/read.sh"]\n')); self.assertEqual(nyx.read_host(host)[1], [])
    def reading(self):
        until = time.monotonic() + 60
        while not self.reads.exists(): self.assertLess(time.monotonic(), until); time.sleep(0.02)
    def read_at_the_next_start(self):
        self.assertEqual((self.pulls(), len(self.notes()), len(self.branches())), ([], 1, 1)); self.assertEqual(self.notes()[0]["unread"], 0); host = self.home.config / "host.toml"; host.write_text(host.read_text().replace(f'command = ["sh", "{self.root}/read.sh"]\n', ""))
        self.both(lambda *_: found(), lambda *_: self.fail("its engine was asked again")); (pull,) = self.pulls(); self.assertIn("Reviewed by critic", pull["content"]["summary"])
    def test_the_window_closed_while_a_program_reviews_proposes_nothing(self):
        self.programs(); self.addCleanup(engines.OVER.clear); beside = ui.Beside(self.home); beside.go(lambda: run.cycle(self.home, engines.available(self.home.host(), self.home), only=("example", "build")))
        self.reading(); beside.end(); [one.join(30) for one in beside.started]; engines.OVER.clear(); self.read_at_the_next_start()
    def test_ended_from_outside_nothing_is_proposed_whichever_of_the_two_hears_it_first(self):
        """A service's stop signals Nyx and its reviewer together."""
        plain = {name: value for name, value in os.environ.items() if name not in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS")} | {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}
        for first in ("nyx", "its reviewer"):
            with self.subTest(first):
                self.setUp(); self.programs(); plain |= {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}
                program = subprocess.Popen([sys.executable, str(pathlib.Path(run.__file__).with_name("nyx.py")), "run", "example", "build"], env=plain, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                self.reading(); there, family = engines.running(), {program.pid}
                while more := {pid for pid, (parent, *_) in there.items() if parent in family} - family: family |= more
                if first != "nyx":
                    for pid in family - {program.pid}:
                        with contextlib.suppress(OSError): os.kill(pid, signal.SIGTERM)
                    time.sleep(0.5)
                program.terminate(); self.assertEqual(program.wait(60), 143); self.read_at_the_next_start()
    def test_a_review_that_a_signal_ends_while_nyx_lives_is_done_again_and_told_in_the_end(self):
        for who in ("reviewer", "the one that revises"):
            with self.subTest(who):
                self.setUp(); self.critic(); died = engines.Signalled("the coding engine ended with -15"); made = []
                def wise(*_):
                    if who == "reviewer": raise died
                    return found(FINDING)
                def coder(*given):
                    if made: raise died
                    made.append(1); return test_flow.coder(*given)
                for number in range(1, run.SIGNALS):
                    came = self.both(wise, coder); self.assertIn(run.TO_READ, came["build"]); (note,) = self.notes(); self.assertEqual((note["unread"], note["resumed"], note["signalled"], self.pulls()), (number, 0, 0, []))
                    st = self.home.state(); self.assertTrue(run.due("weekly", *st.last_ran("example", "build")[:1], time.time())); st.db.close()   # a finished change does not wait for the job's next time
                self.both(wise, coder); (pull,) = self.pulls(); self.assertIn("ended with -15", pull["content"]["summary"]); self.assertEqual(self.notes(), [])
    def test_a_revision_that_was_made_ends_the_row(self):
        self.critic(); died = engines.Signalled("ended"); self.both(lambda *_: (_ for _ in ()).throw(died)); self.assertEqual(self.notes()[0]["unread"], 1)
        with self.answers(([FINDING], [], "", READ), (None, None, "ended", {"whole": False, "held": False, "ended": True})): self.build(self.does(self.REVISES))
        (note,) = self.notes(); self.assertEqual((note["unread"], note["revisions"]), (1, 1))
    def test_tests_that_end_with_nyx_say_nothing(self):
        """In whatever they were run for: a goal, a merge, something going live."""
        self.settings('"echo all good"', '"kill -TERM $$"'); application = run.applications(self.home)["example"]; self.addCleanup(engines.OVER.clear); at = lambda: run.tested(self.home, application, {"tests": "on_commit"})
        with unittest.mock.patch.object(engines, "GRACE", 0.01): self.assertFalse(at()["whole"])   # Nyx goes on: they did not finish
        threading.Timer(0.7, engines.OVER.set).start()
        with self.assertRaises(SystemExit): at()
    def test_an_engine_that_ends_with_nyx_gives_no_answer_to_whoever_asked_it(self):
        """A goal, a suggestion, a study and a case ask one too, and each takes an error of it for its answer."""
        import cases
        self.addCleanup(engines.OVER.clear); folder = self.root / "asked"; folder.mkdir(); program = lambda words: engines.spoken({"kind": "model", "runs": "local", "command": ["sh", "-c", words, "{task}"]}, self.home.data); listed = {"cases/build.toml": b'[[case]]\ninput = "x"\ncontains = ["y"]\n'}
        graded = lambda words: cases.run(run.applications(self.home)["example"].config, listed | {"jobs/build.md": b"do it"}, "build", program(words))
        with unittest.mock.patch.object(engines, "GRACE", 0.01): self.assertEqual(graded("kill -TERM $$")["result"], "failed")   # Nyx goes on
        with self.assertRaises(engines.Signalled), unittest.mock.patch.object(engines, "GRACE", 0.01): engines.coding({"command": ["sh", "-c", "kill -TERM $$", "{task}"]})("example", "build", "", [], folder)
        timer = threading.Timer(0.7, engines.OVER.set); timer.start()
        with self.assertRaises(SystemExit): graded("kill -TERM $$")   # its signal came first
        with self.assertRaises(SystemExit): graded("echo y")   # and where it is not even started
    def test_what_has_to_stay_is_asked_after_each_review(self):
        secret, far = "the penguins are sold", '[engines.far]\nkind = "model"\nruns = "outside"\nmonthly_cap = 50\nstrong = true\n'
        repeats = {**FINDING, "wrong": secret}
        for name, at, later in (("by the one that revises", "revision", engines.Failed("away")), ("by the reviewer, in the last review", "last", None), ("and the next finds nothing", "revision", found())):
            with self.subTest(name):
                self.setUp(); self.critic(); self.home.notes_file.write_text(secret + "\n"); host = self.home.config / "host.toml"; reviews, made = [], []
                def loosened(): host.write_text(host.read_text().replace("[applications.example]", far + "[applications.example]")); self.assertIsNotNone(self.home.host())
                def wise(app, job, brief, inputs):
                    reviews.append(secret in brief)
                    if at == "last":
                        if len(reviews) == nyx.REVISIONS + 1: loosened()
                        return found(repeats)
                    if len(reviews) == 1: return found(repeats)
                    if isinstance(later, Exception): raise later
                    return later
                def coder(app, job, brief, inputs, folder):
                    made.append(1); (pathlib.Path(folder) / "fixed.txt").write_text(f"{len(made)}\n")
                    if at == "revision" and len(made) == 2: loosened()
                    return f"mended: {secret}" if len(made) > 1 else "made it"
                self.both(wise, coder); self.assertTrue(reviews[0]); (pull,) = self.pulls(); self.assertNotIn(secret, json.dumps(pull["content"])); self.assertIn("made it", pull["content"]["summary"]); self.assertIn("left out", pull["content"]["summary"])
                st = self.home.state(); self.assertNotIn(secret, json.dumps(st.noted(pull["id"], f"review/{pull['content']['commit']}"))); st.db.close(); self.assertIs(self.kept_of()[1]["held"], True)
    def cut_before_the_guard(self):
        real = run.carry
        def carry(home, st, application, item):
            if item["kind"] == "pull-request": raise SystemExit(143)
            return real(home, st, application, item)
        with unittest.mock.patch.object(run, "carry", carry), self.assertRaises(SystemExit): self.build(self.does())
        (pull,) = self.pulls(); (note,) = self.notes(); self.assertEqual((pull["status"], note["pull"]), ("new", pull["id"])); return pull
    def test_switched_off_before_the_guard_was_asked_it_waits_and_goes_on_once_it_is_on(self):
        pull = self.cut_before_the_guard(); path = self.app / ".nyx/app.toml"; whole = path.read_text(); at = whole.index("enabled = true", whole.index("[jobs.build]")); path.write_text(whole[:at] + "enabled = false" + whole[at + 14:]); self.commit("off"); self.both(lambda *_: found())
        self.assertEqual(([one["status"] for one in self.pulls()], len(self.notes()), len(self.branches())), (["new"], 1, 1)); path.write_text(whole); self.commit("on"); self.build(self.does())
        (now,) = self.pulls(); self.assertEqual((now["id"], now["status"] != "new", now["status"] != run.REFUSED, self.notes(), len(self.asked)), (pull["id"], True, True, [], 1))
    def test_a_reviewer_named_before_the_guard_was_asked_reads_it_before_it_is_proposed(self):
        first = self.cut_before_the_guard(); self.critic(); self.both(lambda *_: found()); old, new = sorted(self.pulls(), key=lambda one: one["id"] != first["id"])
        self.assertEqual(old["status"], run.REPLACED); self.assertIn("Reviewed by critic", new["content"]["summary"]); self.assertEqual((self.decided("built anew"), self.notes()), (["the application's settings were changed since"], []))
    def test_whether_it_can_go_on_is_asked_again_just_before_its_turn(self):
        host = self.home.config / "host.toml"; host.write_text(host.read_text().replace('runs = "local"\ncommand', 'runs = "outside"\nmonthly_cap = 50\nat_once = 2\ncommand')); self.planned(two=True, after=False); given, moved = [], []
        def engine(app, job, brief, inputs, folder): given.append(inputs[0]["id"]); (pathlib.Path(folder) / f"{inputs[0]['id'][-4:]}.txt").write_text("x\n"); return "did"
        def ends(*_): time.sleep(1); raise SystemExit(143)
        with unittest.mock.patch.object(run, "tested", ends), contextlib.suppress(SystemExit): self.build(engine)
        self.assertEqual((len(self.notes()), len(given)), (2, 2))
        def goes_on(count, folder):   # while the first is tested, the main branch changes the file of each
            if moved: return
            moved.append(1); [(self.app / f"{one[-4:]}.txt").write_text("the main branch's\n") for one in dict.fromkeys(given)]; self.commit("the same files")
        with self.measuring(before=goes_on): self.build(engine)
        self.assertEqual((self.decided("built anew"), len(self.decided("gone on with")), len(self.pulls())), (["the main branch changed the same files since"], 1, 2))
    def test_one_whose_task_is_given_no_more_is_let_go_of_with_a_line(self):
        self.settings('reads = ["plan"]\nmakes = ["pull-request"]', 'reads = ["code"]\nmakes = ["pull-request"]') if 'reads = ["plan"]\nmakes = ["pull-request"]' in (self.app / ".nyx/app.toml").read_text() else self.settings('reads = ["owner", "plan"]\nmakes = ["pull-request"]', 'reads = ["code"]\nmakes = ["pull-request"]')
        self.cut(); (self.app / "more.txt").write_text("x\n"); self.commit("another file"); self.build(self.does()); self.assertEqual(self.decided("let go of"), ["an engine had finished it before Nyx ended, and its job is not given this task any more: it was not proposed"])
    def test_a_finding_that_is_read_again_after_an_end_is_kept_once(self):
        self.critic()
        with self.answers(([FINDING], [], "", READ)), unittest.mock.patch.object(run, "coded", self.ends_in_a_revision()), self.assertRaises(SystemExit): self.build(self.does())
        with self.answers(([FINDING], [], "", READ), ([], [], "", READ)): self.build(self.does(self.REVISES))
        self.assertEqual(self.kept_of(), ([run.found_words([FINDING])], READ))
    def ends_in_a_revision(self):
        real = run.coded
        def coded(*given, revising=None, **more):
            if revising is not None: raise SystemExit(143)
            return real(*given, **more)
        return coded
    def test_one_piece_of_work_is_one_turn_however_often_it_was_gone_on_with(self):
        self.critic()
        for _ in range(4):
            with self.reviewing(1), self.assertRaises(SystemExit): self.build(self.does())
        with unittest.mock.patch.object(run, "asked_to_review", lambda *given: ([], [], "", READ)): self.build(self.does())
        st = self.home.state(); turns = [tuple(row) for row in st.db.execute("select engine, came from turns where job = 'build'")]; st.db.close(); self.assertEqual(turns, [("coder", "made")]); self.one_change()
    def fails(self, times):
        """Work on it that fails by an error of its own, and not since anybody ended it."""
        def error(): raise OSError("x")
        for _ in range(times):
            with self.ending(error): self.build(self.does())
    def test_after_the_third_end_of_its_own_it_is_set_aside_its_branch_stays_and_the_owner_is_asked(self):
        self.fails(4); self.assertEqual((len(self.decided("gone on with")), self.decided("set aside")), (3, [])); (branch,) = self.branches(); self.build(self.does()); self.assertEqual(self.decided("set aside"), [run.ENDED]); ask = self.ask_of(self.plan)
        self.assertIn("3 times in a row Nyx ended or failed", ask); self.assertIn(branch, ask)
        for _ in range(2): self.build(self.does())
        self.assertEqual((self.branches(), len(self.notes()), len(self.asked), len(self.decided("gone on with")), self.pulls()), ([branch], 1, 1, 3, []))
        self.assertEqual(service.again(self.home, self.plan, "the-owner")["result"], "done"); self.build(self.does()); self.assertEqual(self.decided("built anew"), ["it was set aside, and is to be built again"]); self.one_change(2)
    def test_asked_for_again_it_has_one_more_try(self):
        self.fails(4); self.build(self.does()); service.again(self.home, self.plan, "the-owner"); self.fails(2); self.assertEqual(len(self.decided("set aside")), 1); self.build(self.does()); self.assertEqual((len(self.decided("set aside")), len(self.asked)), (2, 2))
    def test_set_aside_and_withdrawn_its_branch_goes(self):
        self.fails(4); self.build(self.does()); self.assertEqual(self.no(self.plan)["result"], "rejected"); self.build(self.does()); self.assertEqual(self.notes(), []); self.nothing_left()
    def test_the_same_of_what_was_asked_of_the_builder_itself_and_others_have_their_turn(self):
        self.settings('reads = ["plan"]\nmakes = ["pull-request"]', 'reads = ["owner", "plan"]\nmakes = ["pull-request"]'); self.assertEqual(self.no(self.plan)["result"], "rejected"); service.ask(self.home, "example", "build", "add it", "the-owner"); self.fails(4); service.ask(self.home, "example", "build", "add another", "the-owner"); self.build(self.does())
        (aside,) = [one for one in self.state_items() if service.set_aside(one)]; self.assertEqual(aside["status"], "waiting"); self.assertIn("3 times in a row Nyx ended or failed", aside["content"]["why"]); self.assertEqual((len(self.pulls()), len(self.notes()), len(self.branches())), (1, 1, 2))
        self.assertEqual(self.no(aside["id"])["result"], "rejected"); self.build(self.does()); self.assertEqual((self.notes(), len(self.branches())), ([], 1))
    def test_an_end_somebody_asked_for_counts_for_nothing(self):
        def stopped(): service.stop(self.home, "the-owner"); raise run.because(run.HALTED, "stopped")
        def loops(): ops.ended(self.home, "owner"); raise SystemExit(143)   # the loop was ended by Ctrl-C or with its window, and took its programs along
        self.cut()
        for how in (lambda: (_ for _ in ()).throw(KeyboardInterrupt()), stopped, loops) * 4:
            with contextlib.suppress(SystemExit, KeyboardInterrupt), self.ending(how): self.build(self.does())
            service.resume(self.home, "the-owner"); (note,) = self.notes(); self.assertEqual((note["resumed"], note["signalled"]), (0, 0))
        self.assertEqual(len(self.decided("gone on with")), 12); self.build(self.does()); self.one_change()
    def test_ended_by_a_signal_ten_times_it_is_set_aside_too_and_asked_for_again_it_has_one_more_try(self):
        def over(): engines.OVER.set(); raise engines.NotAsked("Nyx is being ended")
        self.addCleanup(engines.OVER.clear); self.cut()
        for number in range(1, 11):
            with contextlib.suppress(SystemExit, engines.NotAsked), self.ending(over if number % 2 else lambda: (_ for _ in ()).throw(SystemExit(143))): self.build(self.does())
            engines.OVER.clear(); (note,) = self.notes(); self.assertEqual((note["resumed"], note["signalled"]), (0, number)); self.assertEqual(self.decided("set aside"), [])
        (branch,) = self.branches(); self.build(self.does()); self.assertEqual((self.decided("set aside"), len(self.asked), self.pulls(), self.branches()), ([run.SIGNALLED], 1, [], [branch])); self.assertIn("10 times in a row Nyx was ended by a signal", self.ask_of(self.plan))
        service.again(self.home, self.plan, "the-owner"); self.cut(); self.cut(); self.build(self.does()); self.assertEqual((len(self.decided("set aside")), len(self.asked)), (2, 2))
    def test_a_signal_right_behind_ctrl_c_leaves_it_the_owners(self):
        self.cut(); real, came = run.noted_built, []
        def noted(home, st, about, note):
            if not came and sys.exc_info()[0] is KeyboardInterrupt: came.append(1); raise SystemExit(143)
            return real(home, st, about, note)
        with unittest.mock.patch.object(run, "noted_built", noted), self.ending(lambda: (_ for _ in ()).throw(KeyboardInterrupt())), self.assertRaises(SystemExit): self.build(self.does())
        (note,) = self.notes(); self.assertEqual((came, note["resumed"], note["signalled"]), ([1], 0, 0))
    def test_a_job_that_is_switched_off_keeps_it_and_goes_on_once_it_is_on(self):
        self.cut(); self.settings("[jobs.build]\nenabled = true", "[jobs.build]\nenabled = false"); run.cycle(self.home, {}); self.assertEqual((len(self.notes()), len(self.branches())), (1, 1))
        self.settings("[jobs.build]\nenabled = false", "[jobs.build]\nenabled = true"); self.build(self.does()); self.one_change()
    def test_a_change_of_the_spare_engine_goes_on_as_its_own(self):
        (self.home.config / "host.toml").write_text(SPARE); worked = []
        def first(app, job, brief, inputs, folder): worked.append("coder"); return "nothing to do"
        def master(*given): worked.append("master"); return test_flow.coder(*given)
        go = lambda: run.cycle(self.home, {"coder": first, "master": master}, only=("example", "build"))
        with self.ending(), self.assertRaises(SystemExit): go()
        self.assertEqual(worked, ["coder", "master"]); (note,) = self.notes(); self.assertEqual(note["engine"], "master"); go(); self.assertEqual(worked, ["coder", "master"]); (pull,) = self.pulls(); self.assertEqual(self.notes(), [])
        self.assertIn("master", run.git(self.app, "log", "-1", "--format=%B", pull["content"]["branch"]))
    def test_what_was_withdrawn_meanwhile_goes_with_its_branch_and_an_open_ones_branch_stays(self):
        self.cut(); self.assertEqual(self.no(self.plan)["result"], "rejected"); self.build(self.does()); self.assertEqual((self.notes(), self.pulls(), len(self.asked)), ([], [], 1)); self.nothing_left()
    def test_the_branch_an_open_pull_request_names_is_never_removed(self):
        self.build(self.does()); (pull,) = self.pulls(); st = self.home.state(); key = next(row[0] for row in st.db.execute("select input from seen where job = 'build'"))
        st.say(run.built_key("example", "build", key), json.dumps({"commit": pull["content"]["commit"], "item": self.plan})); st.db.close(); self.assertEqual(run.branch_of("build", key), pull["content"]["branch"])
        self.build(self.does()); self.assertEqual((self.notes(), self.branches()), ([], [pull["content"]["branch"]]))


@unittest.skipUnless(hasattr(os, "fork"), "needs os.fork: a program is killed in the middle of its work")
class KilledAnywhere(test_place_free.Fixture):
    def test_killed_at_any_moment_of_a_build_one_change_is_opened_once_and_tested(self):
        """Killed at each write, each asking, each test run and each word to the code host; the record, the repositories and the code host are put back each time."""
        planner = lambda app, job, brief, inputs: [{"kind": "item", "content": {"summary": "fixed.txt is missing"}}] if job == "finder" else []
        run.cycle(self.home, {"plain": planner}, only=("example", "finder")); counted = self.root / "askings"; counted.write_text("")
        def engine(*given):
            with open(counted, "a") as file: file.write("x")
            return test_flow.coder(*given)
        build = lambda: run.cycle(self.home, {"plain": planner, "coder": engine}, only=("example", "fix")); askings = lambda: len(counted.read_text())
        def notes():
            st = self.home.state()
            try: return [run.built_note(what) for _, what in st.said_under("built/example")]
            finally: st.db.close()
        folders = {"data": self.home.data, "app": self.app, "bare": self.bare}; before, seen, n = copy.deepcopy(self.host.pulls), set(), 1
        for name, folder in folders.items(): shutil.copytree(folder, self.root / "kept" / name, symlinks=True)
        while killed_at(n, build, ((run, "tested"), (run, "propose"), (codehost, "ask"), (codehost, "push"), (codehost, "open"))):
            with self.subTest(point=n):
                noted, asked, there = notes(), askings(), len(self.host.pulls); self.assertLessEqual(there, 1); build(); build(); (pull,) = [one for one in self.state_items() if one["kind"] == "pull-request"]
                self.assertLessEqual(askings(), asked if noted or there else 2); self.assertEqual(len(self.host.pulls), 1); self.assertEqual((notes(), pull["status"]), ([], "held")); self.assertIn("Totals: 2 passed", pull["content"]["tests"])
                self.assertEqual(run.git(self.bare, "rev-parse", pull["content"]["branch"]), pull["content"]["commit"]); self.assertEqual(ledger.verify(self.home.ledger), [])
                self.assertEqual(len([line for line in service.timeline(self.home, pull["id"]) if line.get("stage") == "decide" and line.get("result") == "proposed"]), 1)
                seen.add((bool(noted), bool(noted) and "pull" in noted[0], there))
            for name, folder in folders.items(): shutil.rmtree(folder); shutil.copytree(self.root / "kept" / name, folder, symlinks=True)
            self.host.pulls[:] = copy.deepcopy(before); counted.write_text(""); n += 1
        self.assertGreater(n, 20); self.assertLessEqual({(False, False, 0), (True, False, 0), (True, True, 0), (True, True, 1)}, seen)

    def test_one_that_stands_at_the_code_host_already_is_finished_as_it_is_whatever_the_settings_are_by_now(self):
        """Killed right after the push and right after the opening; then the settings are changed, or its job is switched off for a while."""
        planner = lambda app, job, brief, inputs: [{"kind": "item", "content": {"summary": "fixed.txt is missing"}}] if job == "finder" else []
        for step in ("push", "open"):
            for before, now in (('purpose = "fix what', 'purpose = "really fix what'), ("[jobs.fix]", "[jobs.fix]\nenabled = false")):
                with self.subTest(step, now=now):
                    asked, real = [], getattr(codehost, step)
                    def engine(app, job, brief, inputs, folder): asked.append(1); (pathlib.Path(folder) / "fixed.txt").write_text(f"{len(asked)}\n"); return "did"
                    def ends(*given, **more): real(*given, **more); raise SystemExit(143)
                    build = lambda: run.cycle(self.home, {"plain": planner, "coder": engine}, only=("example", "fix")); run.cycle(self.home, {"plain": planner}, only=("example", "finder"))
                    with unittest.mock.patch.object(codehost, step, ends), contextlib.suppress(SystemExit): build()
                    self.settings(before, now); build(); build(); run.places(self.home, "example")
                    if "enabled" in now: self.assertEqual([one["status"] for one in self.state_items() if one["kind"] == "pull-request"], ["new"]); self.settings(now, before); build()
                    (pull,) = [one for one in self.state_items() if one["kind"] == "pull-request"]; (there,) = self.host.pulls
                    self.assertEqual((len(asked), pull["status"], there["head"]), (1, "held", pull["content"]["branch"])); self.assertIn("open for the authority", pull["reason"])
                    self.assertEqual(run.git(self.bare, "rev-parse", pull["content"]["branch"]), pull["content"]["commit"])
                self.tearDown(); self.doCleanups(); self.setUp()


if __name__ == "__main__":
    unittest.main()
