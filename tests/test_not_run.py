# SPDX-License-Identifier: AGPL-3.0-only
"""Tests that could not be run are never a change that breaks tests: Nyx looks at the main branch too before it blames a change."""
import contextlib, html, io, os, pathlib, socket, subprocess, sys, threading, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, codehost, nyx, run, service
import test_again, test_flow, test_under_way

SAME = "It was the same on the main branch"
LISTED = 'on_commit = ["test -f fixed.txt", "echo all good"]'
STRANGER = "words of a stranger"


class Base(test_again.Base):
    def setUp(self):
        super().setUp(); self.asked = []; self.blocked = self.root / "blocked"
    def does(self, *turns):
        """An engine that adds fixed.txt and does one more thing at each turn, the last of them at every later one."""
        def engine(app, job, brief, inputs, folder):
            self.asked.append((brief, inputs)); said = test_flow.coder(app, job, brief, inputs, folder)
            if turns: turns[min(len(self.asked), len(turns)) - 1](pathlib.Path(folder))
            return said
        return engine
    def blocks(self, folder=None): self.blocked.touch()
    def needs_no_block(self): self.settings("prepare = []", f'prepare = ["test ! -e {self.blocked}"]')
    def results(self): return [line.get("result") for line in service.log(self.home, limit=None)]
    def line(self): (pull,) = self.pulls(); return pull["content"]["tests"]
    def ask_of(self, plan): return next(one for one in service.needs(self.home) if one["id"] == plan)["need"]["ask"]
    def command(self, *words):
        out = io.StringIO()
        with unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), contextlib.redirect_stdout(out): code = nyx.main(list(words))
        return code, out.getvalue()
    def stuck(self):
        st = self.home.state()
        try: return st.stuck_of()
        finally: st.db.close()
    def nothing_left(self):
        self.assertEqual(self.branches(), []); self.assertEqual(len(run.git(self.app, "worktree", "list").splitlines()), 1)
    def measuring(self, before=None, after=None):
        """run.tested, with something done before or after each run: it is told how many there were and where this one is."""
        real, runs = run.tested, []
        def tested(home, application, one, folder=None):
            runs.append(folder)
            if before: before(len(runs), folder)
            found = real(home, application, one, folder)
            if after: after(len(runs), folder)
            return found
        return unittest.mock.patch.object(run, "tested", tested)


class ThisComputer(Base):
    def test_a_change_is_proposed_with_why_its_tests_were_not_run_and_every_interface_says_so(self):
        self.needs_no_block(); self.planned(); self.build(self.does(self.blocks))
        self.assertEqual(len(self.asked), 1); (pull,) = self.pulls(); said = pull["content"]["tests"]
        self.assertTrue(said.startswith(f"not run on this change: `test ! -e {self.blocked}` failed (exit 1)"), said)
        self.assertIn(SAME, said); self.assertNotIn("passed", said); self.assertEqual(pull["content"]["tested"], ""); self.assertNotIn("breaks tests", self.results())
        self.assertEqual(service.item(self.home, pull["id"])["content"]["tests"], said)
        code, shown = self.command("show", pull["id"][:8]); self.assertEqual(code, 0); told = " ".join(shown.split())
        for words in ("not run on this change: ", SAME): self.assertIn(words, told); self.assertIn(words, html.unescape(self.page(pull["id"])))
        self.assertEqual(api.answer(self.home, f"/items/{pull['id']}", {})["item"]["content"]["tests"], said)
    def test_a_command_that_is_missing_on_both_is_named_beside_what_the_others_said(self):
        self.settings('"echo all good"', '"no-such-program-here"'); self.planned(); self.build(self.does())
        self.assertEqual(len(self.asked), 1); said = self.line()
        self.assertIn("Totals: 1 passed, 0 failed", said); self.assertIn(f"Not run: `no-such-program-here` could not run (exit 127). {SAME}", said)
    def test_a_command_that_ran_and_fails_as_on_the_main_branch_is_still_said_to_tell_nothing(self):
        self.settings(LISTED, 'on_commit = ["no-such-program-here", "false"]'); self.planned(); self.build(self.does())
        self.assertEqual(len(self.asked), 1); self.assertIn(SAME, self.line()); self.assertIn(run.UNSURE, self.line())
    def test_a_port_taken_by_another_program_and_an_address_that_never_answers(self):
        with socket.socket() as probe: probe.bind(("127.0.0.1", 0)); port = probe.getsockname()[1]
        address = f"http://127.0.0.1:{port}/nothing-here"
        self.settings("prepare = []", f'prepare = []\nserve = "exec sleep 30"\nready_url = "{address}"')
        with self.subTest("it never answers"), unittest.mock.patch.object(run, "READY", 1):
            self.planned(); self.build(self.does()); self.assertEqual(len(self.asked), 1)
            self.assertIn(f"not run on this change: it was started and didn't answer at {address}", self.line()); self.assertIn(SAME, self.line())
        self.tearDown(); self.doCleanups(); self.setUp()
        self.settings("prepare = []", f'prepare = []\nserve = "exec sleep 30"\nready_url = "{address}"')
        with self.subTest("it is another program's"):
            server = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=self.root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(50):
                    if run.answers(address): break
                    time.sleep(0.1)
                self.assertTrue(run.answers(address)); self.planned(); self.build(self.does())
            finally: server.kill(); server.wait()
            self.assertEqual(len(self.asked), 1); self.assertIn(f"not run on this change: the application already runs at {address}", self.line()); self.assertIn(SAME, self.line())
    def test_where_the_main_branch_cant_be_run_for_another_reason_both_are_said_and_not_that_it_was_the_same(self):
        address = "http://127.0.0.1:9/nothing-here"
        self.settings("prepare = []", f'prepare = ["test ! -e stops.txt"]\nserve = "exec sleep 30"\nready_url = "{address}"'); self.planned()
        with unittest.mock.patch.object(run, "answers", lambda url: True):   # another program holds the port
            self.build(self.does(lambda folder: (folder / "stops.txt").write_text("x\n")))
        said = self.line(); self.assertTrue(said.startswith("not run on this change: `test ! -e stops.txt` failed (exit 1)"), said)
        self.assertIn(f"for another reason: the application already runs at {address}", said); self.assertIn("whether this is the change's own fault can't be told", said)
        self.assertNotIn(SAME, said); self.assertNotIn("says nothing about the change", said)
    def test_a_command_missing_on_both_is_the_same_also_where_the_main_branch_misses_one_more(self):
        self.settings(LISTED, 'on_commit = ["no-such-program-here", "./check.sh"]'); self.planned()
        def mends(folder): script = folder / "check.sh"; script.write_text("#!/bin/sh\nexit 0\n"); script.chmod(0o755)
        self.build(self.does(mends)); self.assertEqual(len(self.asked), 1); said = self.line()
        self.assertIn("Totals: 1 passed, 0 failed", said); self.assertIn(f"Not run: `no-such-program-here` could not run (exit 127). {SAME}", said)
        self.assertNotIn("for another reason", said); self.assertNotIn("can't be told", said)
    def test_a_trouble_that_is_over_at_the_second_measuring_leaves_the_real_results(self):
        self.needs_no_block(); self.planned()
        with self.measuring(after=lambda count, folder: self.blocked.unlink(missing_ok=True)): self.build(self.does(self.blocks))
        self.assertEqual(len(self.asked), 1); self.assertEqual(self.line(), "Totals: 2 passed, 0 failed, 0 didn't finish. Nothing was skipped.")
    def test_a_main_branch_that_could_not_be_made_ready_is_not_the_measure_of_the_next_task(self):
        self.needs_no_block(); self.settings('"echo all good"', '"test ! -f broken.txt"'); first, second = self.planned(two=True, after=False)
        def breaks(folder): self.blocked.unlink(missing_ok=True); (folder / "broken.txt").write_text("x\n")
        self.build(self.does(self.blocks, breaks))
        self.assertEqual([one["content"]["for"] for one in self.pulls()], [first]); self.assertIn(SAME, self.line()); self.assertIn("it breaks tests that pass without it", self.ask_of(second))
        (line,) = [line for line in service.log(self.home, limit=None) if line.get("result") == "breaks tests"]; self.assertIn("On the main branch: Totals: 1 passed, 1 failed", line["reason"])
    def test_a_proof_is_measured_again_later_and_not_called_no_proof(self):
        self.needs_no_block(); self.settings(LISTED, """on_commit = ["sh -c '! grep -rqs BROKEN tests'"]"""); self.settings("[jobs.build]", "[jobs.build]\nproof = true"); self.planned()
        def proves(block):
            def engine(app, job, brief, inputs, folder):
                self.asked.append(brief); (pathlib.Path(folder) / "tests").mkdir(exist_ok=True); (pathlib.Path(folder) / "tests/test_new.txt").write_text("BROKEN\n")
                if block: self.blocks()
                return "wrote it"
            return engine
        ((_, _, happened),) = self.build(proves(True))
        self.assertTrue(happened.startswith("skipped: the tests can't be run on this computer now, so nothing can be proved: `test ! -e"), happened)
        self.assertEqual((len(self.asked), self.pulls(), self.stuck()), (1, [], [])); self.nothing_left()
        self.build(proves(False)); self.assertEqual(len(self.asked), 1)   # while the main branch can't be made ready no engine is asked
        self.blocked.unlink(); self.build(proves(False))
        self.assertEqual(len(self.asked), 2); self.assertIn("1 failed", self.line()); self.assertNotIn("no proof", self.results())
    def test_one_proof_that_cant_be_measured_now_takes_nothing_from_the_one_beside_it(self):
        self.needs_no_block(); self.settings(LISTED, """on_commit = ["sh -c '! grep -rqs BROKEN tests'"]"""); self.settings("[jobs.build]", "[jobs.build]\nproof = true")
        self.settings("[build]", "[data]\ncode_may_leave = true\nbusiness_data_may_leave = true\n[build]"); self.planned(two=True, after=False)
        host = self.home.config / "host.toml"; text = host.read_text(); self.assertIn('runs = "local"\ncommand', text); host.write_text(text.replace('runs = "local"\ncommand', 'runs = "outside"\nmonthly_cap = 50\nat_once = 2\ncommand'))
        together, folders = threading.Barrier(2, timeout=20), []
        def proves(app, job, brief, inputs, folder):
            folders.append(pathlib.Path(folder)); together.wait(); (pathlib.Path(folder) / "tests").mkdir(exist_ok=True); (pathlib.Path(folder) / f"tests/test_{pathlib.Path(folder).name}.txt").write_text("BROKEN\n"); return "wrote it"
        late, last = [], []
        def before(count, folder):   # the first that is measured meets the trouble, and so does the main branch right after it
            if not folders: return
            if folder.name != "main-base" and not late: late.append(folder)
            trouble = folder in late or folder.name == "main-base" and last[-1:] == late
            last.append(folder); self.blocked.touch() if trouble else self.blocked.unlink(missing_ok=True)
        with self.measuring(before=before): ((_, _, happened),) = self.build(proves)
        (pull,) = self.pulls(); self.assertIn("1 failed", pull["content"]["tests"]); self.assertIn("held: the tests can't be run on this computer now", happened); self.assertEqual(self.stuck(), []); self.assertEqual(len(self.branches()), 1)
        (line,) = [line for line in service.log(self.home, limit=None) if line.get("result") == "skipped" and run.NOT_NOW in line.get("reason", "")]; self.assertTrue(line["item"])
        st = self.home.state(); self.assertEqual([ok for (ok,) in st.db.execute("select ok from ran where job = 'build'")], [0]); st.db.close()   # it waits before an engine is asked again
        self.blocked.unlink(missing_ok=True); together = threading.Barrier(1); st = self.home.state(); st.db.execute("delete from ran"); st.db.close(); self.build(proves); self.assertEqual((len(folders), len(self.pulls())), (3, 2))   # the other is taken up at the next run, and none twice
    def test_settings_that_became_unreadable_meanwhile_are_said_and_no_test_passed(self):
        self.planned(); host = self.home.config / "host.toml"; kept = host.read_text()
        self.build(self.does(lambda folder: host.write_text("owner = "))); host.write_text(kept)
        self.assertEqual(len(self.asked), 1); self.assertIn("not run on this change: host.toml doesn't say now that this application's tests may run", self.line()); self.assertNotIn("passed", self.line())
    def test_ended_at_the_look_at_the_main_branch_its_branch_alone_stays_and_it_is_done_once(self):
        self.needs_no_block(); self.planned()
        def ends(count, folder):
            if folder.name == "main-base": raise TimeoutError
        with self.measuring(before=ends): self.build(self.does(self.blocks))
        self.assertEqual((len(self.asked), self.pulls()), (1, [])); self.assertEqual(len(self.branches()), 1); self.assertEqual(len(run.git(self.app, "worktree", "list").splitlines()), 1)
        self.blocked.unlink(); self.build(self.does()); self.build(self.does())
        self.assertEqual(len(self.asked), 1); self.assertIn("Totals: 2 passed", self.line())
    def test_a_stop_while_the_tests_run_proposes_nothing_and_blames_nothing(self):
        self.needs_no_block(); self.planned()
        with self.measuring(before=lambda count, folder: service.stop(self.home, "the-owner")): self.build(self.does(self.blocks))
        self.assertNotIn("breaks tests", self.results()); self.assertNotIn("not made ready", self.results())
        self.assertEqual(len(self.asked), 1); (pull,) = self.pulls(); self.assertIn("stop", pull["reason"].lower()); self.assertIn(SAME, pull["content"]["tests"])
        self.assertEqual([line for line in service.log(self.home, limit=None) if line.get("stage") == "guard" and line.get("kind") == "pull-request" and line.get("result") == "allowed"], [])


class TheChange(Base):
    def stops(self):
        self.settings("prepare = []", 'prepare = ["test ! -e stops.txt || { cat stops.txt; exit 1; }"]'); (plan,) = self.planned(); return plan
    @staticmethod
    def adds(folder): (folder / "stops.txt").write_text(STRANGER + "\n")
    def test_a_change_that_cant_be_made_ready_is_handed_back_once_and_then_not_proposed(self):
        plan = self.stops(); self.build(self.does(self.adds)); self.assertEqual(len(self.asked), 2)
        brief, inputs = self.asked[1]
        self.assertIn(run.UNFIT, brief); self.assertIn("test ! -e stops.txt", brief); self.assertNotIn(STRANGER, brief)
        (tests,) = [one for one in inputs if one["id"] == "tests"]; self.assertIn(STRANGER, tests["text"])
        self.assertEqual(self.pulls(), []); self.nothing_left()
        self.assertIn(f"its change was not taken: {run.UNFIT}: `test ! -e stops.txt", self.ask_of(plan)); self.assertNotIn(STRANGER, self.ask_of(plan))
        self.assertIn("not made ready", self.results()); self.assertNotIn("breaks tests", self.results())
    def test_put_right_at_the_second_asking_it_is_proposed_with_its_totals(self):
        self.stops(); self.build(self.does(self.adds, lambda folder: (folder / "stops.txt").unlink()))
        self.assertEqual(len(self.asked), 2); self.assertEqual(self.line(), "Totals: 2 passed, 0 failed, 0 didn't finish. Nothing was skipped.")
    def test_a_command_the_change_alone_makes_missing(self):
        script = self.app / "check.sh"; script.write_text("#!/bin/sh\nexit 0\n"); script.chmod(0o755); self.settings('"echo all good"', '"./check.sh"'); (plan,) = self.planned()
        self.build(self.does(lambda folder: (folder / "check.sh").unlink(missing_ok=True)))
        self.assertEqual((len(self.asked), self.pulls()), (2, [])); self.assertIn(f"{run.UNFIT}: `./check.sh` could not run (exit 127)", self.ask_of(plan))
    def test_a_broken_command_counts_also_when_another_cant_be_run(self):
        self.settings(LISTED, 'on_commit = ["no-such-program-here", "test ! -f broken.txt"]'); (plan,) = self.planned()
        self.build(self.does(lambda folder: (folder / "broken.txt").write_text("x\n")))
        self.assertEqual((len(self.asked), self.pulls()), (2, [])); self.assertIn("it breaks tests that pass without it", self.ask_of(plan)); self.assertIn("breaks tests", self.results())
    def confirming(self, *blocked):
        """A change that breaks a test, and this computer in trouble at these measurings of the change, counted from 1."""
        self.needs_no_block(); self.settings(LISTED, 'on_commit = ["test ! -f broken.txt"]'); (plan,) = self.planned(); self.measured = 0
        def before(count, folder):
            self.blocked.unlink(missing_ok=True)
            if folder.name != "main-base":
                self.measured += 1
                if self.measured in blocked: self.blocked.touch()
        with self.measuring(before=before): self.build(self.does(lambda folder: (folder / "broken.txt").write_text("x\n")))
        return plan
    def test_a_second_run_that_could_not_be_made_is_made_again(self):
        plan = self.confirming(2, 5); self.assertEqual((len(self.asked), self.measured, self.pulls()), (2, 6, []))
        self.assertIn("it breaks tests that pass without it", self.ask_of(plan)); self.assertIn("breaks tests", self.results())
    def test_a_second_run_that_can_never_be_made_is_not_taken_for_one_that_passed(self):
        self.confirming(2, 3, 5, 6); self.assertEqual((len(self.asked), self.measured), (2, 6)); self.assertIn(run.UNCONFIRMED, self.asked[1][0])
        said = self.line(); self.assertIn("Totals: 0 passed, 1 failed", said); self.assertIn(f"Nyx could not tell: {run.UNCONFIRMED}: `test ! -e {self.blocked}` failed (exit 1).", said)
        self.assertNotIn("breaks tests", self.results())
    def test_a_second_run_that_passes_beside_a_command_that_is_always_missing_is_one_unlucky_run(self):
        self.settings(LISTED, f'on_commit = ["no-such-program-here", "test ! -e {self.blocked}"]'); self.planned(); measured = []
        def before(count, folder):
            self.blocked.unlink(missing_ok=True)
            if folder.name != "main-base":
                measured.append(folder)
                if len(measured) == 1: self.blocked.touch()
        with self.measuring(before=before): self.build(self.does())
        self.assertEqual((len(self.asked), len(measured)), (1, 2)); self.assertNotIn("could not tell", self.line())
    def main_blocked(self, *blocked):
        """A change that breaks a test, and this computer in trouble at these runs of the main branch, counted from 1."""
        self.needs_no_block(); self.settings(LISTED, 'on_commit = ["test ! -f broken.txt"]'); (plan,) = self.planned(); self.main = 0
        def before(count, folder):
            self.blocked.unlink(missing_ok=True)
            if folder.name == "main-base":
                self.main += 1
                if self.main in blocked: self.blocked.touch()
        with self.measuring(before=before): self.build(self.does(lambda folder: (folder / "broken.txt").write_text("x\n")))
        return plan
    def test_a_main_branch_that_could_not_be_run_for_a_moment_excuses_no_broken_test(self):
        plan = self.main_blocked(1); self.assertEqual((len(self.asked), self.main, self.pulls()), (2, 2, [])); self.assertIn("it breaks tests that pass without it", self.ask_of(plan))
    def test_a_main_branch_that_cant_be_run_is_not_said_to_fail(self):
        self.main_blocked(1, 2, 3, 4); self.assertEqual((len(self.asked), self.main), (2, 4)); self.assertIn(run.UNMEASURED, self.asked[1][0])
        self.assertIn(f"Nyx could not tell: {run.UNMEASURED}: `test ! -e {self.blocked}` failed (exit 1).", self.line()); self.assertNotIn(run.UNSURE, self.line())
    def tool(self, listed):
        """A command that is a program outside the application, which can be away for a while."""
        script = self.root / "tool"; script.write_text("#!/bin/sh\ntest ! -f broken.txt\n"); script.chmod(0o755); self.settings(LISTED, listed.replace("TOOL", str(script))); return script
    def test_a_good_run_of_the_main_branch_counts_also_when_it_cant_be_run_now(self):
        self.tool('on_commit = ["./check.sh", "TOOL"]'); script = self.app / "check.sh"; script.write_text("#!/bin/sh\nexit 0\n"); script.chmod(0o755); self.commit("check")
        self.needs_no_block(); first, second = self.planned(two=True, after=False)
        def fails(folder): (folder / "broken.txt").write_text("x\n")
        def both(folder): fails(folder); (folder / "check.sh").unlink(missing_ok=True)
        def before(count, folder): self.blocked.touch() if folder.name == "main-base" and len(self.asked) > 2 else self.blocked.unlink(missing_ok=True)
        with self.measuring(before=before): self.build(self.does(fails, fails, both))
        self.assertEqual((len(self.asked), self.pulls()), (4, [])); self.assertIn("it breaks tests that pass without it", self.ask_of(second))
    def test_a_tool_that_was_away_for_one_task_excuses_nothing_in_the_next(self):
        script = self.tool('on_commit = ["TOOL"]'); aside = self.root / "aside"
        first, second = self.planned(two=True, after=False)
        def away(folder): script.rename(aside)
        def back(folder):
            if aside.exists(): aside.rename(script)
            (folder / "broken.txt").write_text("x\n")
        self.build(self.does(away, back)); self.assertEqual([one["content"]["for"] for one in self.pulls()], [first]); self.assertIn(SAME, self.line()); self.assertIn("it breaks tests that pass without it", self.ask_of(second))
    def test_a_tool_that_was_away_for_one_task_takes_no_word_from_the_new_tests_of_the_next(self):
        script = self.tool("""on_commit = ["TOOL && { test ! -e tests/test_new.txt || test -e mended.txt; }"]"""); aside = self.root / "aside"; self.planned(two=True, after=False)
        def away(folder): script.rename(aside)
        def mends(folder): aside.rename(script); (folder / "tests").mkdir(exist_ok=True); (folder / "tests/test_new.txt").write_text("x\n"); (folder / "mended.txt").write_text("x\n")
        self.build(self.does(away, mends)); lines = [one["content"]["tests"] for one in self.pulls()]; self.assertEqual(len(lines), 2)
        self.assertEqual([run.SHOWN in line for line in lines].count(True), 1, lines); self.assertNotIn("own tests don't all pass", " ".join(lines))
    def test_a_command_the_change_makes_missing_is_not_excused_by_an_old_run_without_it(self):
        self.settings(LISTED, 'on_commit = ["./check.sh"]'); script = self.app / "check.sh"; script.write_text(f"#!/bin/sh\ntest ! -e {self.blocked} || exit 127\n"); script.chmod(0o755); self.commit("check"); first, second = self.planned(two=True, after=False)
        def removes(folder): self.blocked.unlink(missing_ok=True); (folder / "check.sh").unlink(missing_ok=True)
        self.build(self.does(self.blocks, removes)); self.assertEqual([one["content"]["for"] for one in self.pulls()], [first]); self.assertIn(run.UNFIT, self.ask_of(second))
    def test_what_was_said_of_this_computer_is_taken_back_when_the_main_branch_runs_a_moment_later(self):
        self.needs_no_block(); self.settings(LISTED, 'on_commit = ["./check.sh", "false"]'); script = self.app / "check.sh"; script.write_text("#!/bin/sh\nexit 0\n"); script.chmod(0o755); self.commit("check"); self.planned(); main = []
        def before(count, folder):
            self.blocked.unlink(missing_ok=True)
            if folder.name == "main-base": main.append(folder); self.blocked.touch() if len(main) % 3 else None
        with self.measuring(before=before): self.build(self.does(lambda folder: (folder / "check.sh").unlink(missing_ok=True)))
        self.assertEqual(len(self.asked), 2); self.assertIn(run.NOW_THERE, self.asked[1][0])
    def test_the_engine_is_not_asked_again_for_a_trouble_of_this_computer(self):
        self.needs_no_block(); self.settings(LISTED, 'on_commit = ["no-such-program-here", "test ! -f broken.txt"]'); self.planned()
        def before(count, folder): self.blocked.touch() if folder.name == "main-base" else self.blocked.unlink(missing_ok=True)
        with self.measuring(before=before): self.build(self.does(lambda folder: (folder / "broken.txt").write_text("x\n")))
        self.assertEqual(len(self.asked), 1); self.assertIn(run.UNMEASURED, self.line())
    def test_what_is_compared_goes_by_what_could_be_run(self):
        each = lambda *how: {"each": list(how)}
        self.assertFalse(run.broken(each("passed"), each("skipped"))); self.assertFalse(run.still(each("failed"), each("skipped"))); self.assertFalse(run.still(each("skipped"), each("failed"))); self.assertTrue(run.unmeasured(each("skipped"), each("failed"))); self.assertFalse(run.unmeasured(each("skipped"), each("skipped"))); self.assertTrue(run.broken(each("passed"), each()))
        self.assertTrue(run.unready(each("failed", "skipped"), each("skipped", "skipped"))); self.assertFalse(run.unready(each("skipped", "passed"), each("skipped", "failed")))


class Revision(test_under_way.Fixture):
    def test_a_revision_whose_tests_this_computer_cant_run_is_added_with_that_said(self):
        blocked = self.root / "blocked"; self.settings("prepare = []", f'prepare = ["test ! -e {blocked}"]'); self.flow(test_flow.coder)
        (first,) = [one for one in self.state_items() if one["kind"] == "pull-request"]; asked = first["content"]["commit"]
        def says(*given): blocked.touch(); return test_under_way.says(*given)
        def review(home, application, item, host): return {"head": item["content"]["commit"], "asked": [{"by": "chief", "text": "Say why.", "ids": [1]}] if item["content"]["commit"] == asked else []}
        with unittest.mock.patch.object(codehost, "review", review): self.flow(says)
        now = service.item(self.home, first["id"]); self.assertNotEqual(now["content"]["commit"], asked)
        self.assertTrue(now["content"]["tests"].startswith("not run on this change: `test ! -e ")); self.assertIn(SAME, now["content"]["tests"]); self.assertNotIn("hands it back", now["reason"])


if __name__ == "__main__":
    unittest.main()
