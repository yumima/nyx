# SPDX-License-Identifier: AGPL-3.0-only
"""Tests run by Nyx, a job that reads what another made, and a coding engine whose change becomes a proposed pull request."""
import os, pathlib, shutil, subprocess, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run, seal, service, state
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
APP = test_path.APP.replace('on_commit = []', 'on_commit = ["test -f fixed.txt", "echo all good"]') + '''
[jobs.finder]
enabled = true
purpose = "find what broke"
reads = ["tests"]
makes = ["item", "report"]
mode = "draft"
schedule = "on_commit"
[jobs.fix]
enabled = true
purpose = "fix what the tests found"
reads = ["finder"]
makes = ["pull-request"]
mode = "draft"
schedule = "on_new"
'''
HOST = test_path.HOST + '[engines.coder]\nkind = "coding"\nruns = "local"\ncommand = ["true"]\n[applications.example]\ntests = "open"\n'


def analyst(app, job, brief, inputs):
    """In a model's place: one item for each failed command, and a report."""
    if job != "finder": return []
    text = inputs[0]["text"]
    return [{"kind": "item", "content": {"summary": "fixed.txt is missing", "command": "test -f fixed.txt"}}] * ("result: failed" in text) + [{"kind": "report", "content": {"text": text.splitlines()[1]}}]


def coder(app, job, brief, inputs, folder):
    (pathlib.Path(folder) / "fixed.txt").write_text("fixed\n")
    return "added fixed.txt"


class Flow(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        (self.home.config / "host.toml").write_text(HOST)
        (self.app / ".nyx/app.toml").write_text(APP)
        for job in ("finder", "fix"): (self.app / ".nyx/jobs" / f"{job}.md").write_text("what to do\n"); (self.app / ".nyx/cases" / f"{job}.toml").write_text("")
        self.commit("jobs")
    def state_items(self):
        st = self.home.state(); found = st.items(); st.db.close()
        return found
    def settings(self, old, new):
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text().replace(old, new)); self.commit("settings")
    def happened(self, engines): return {job: what for app, job, what in run.cycle(self.home, engines)}
    def branches(self): return subprocess.run(["git", "-C", str(self.app), "branch", "--list", "nyx/*", "--format=%(refname:short)"], capture_output=True, text=True).stdout.split()

    def test_a_proof_is_a_new_test_that_nyx_saw_fail_and_nothing_less(self):
        self.settings('on_commit = ["test -f fixed.txt", "echo all good"]', """on_commit = ["sh -c '! grep -rqs BROKEN tests'"]""")
        self.settings('[jobs.fix]', '[jobs.prove]\nenabled = true\npurpose = "show what is broken"\nreads = ["code"]\nmakes = ["pull-request"]\nproof = true\nmode = "draft"\nschedule = "on_commit"\n[jobs.fix]')
        for name in ("jobs/prove.md", "cases/prove.toml"): (self.app / ".nyx" / name).write_text("")
        (self.app / "tests").mkdir(); (self.app / "tests/test_old.txt").write_text("fine\n"); self.commit("a test that passes")
        def writes(path, text):
            def engine(app, job, brief, inputs, folder):
                if job == "prove": (pathlib.Path(folder) / path).parent.mkdir(exist_ok=True); (pathlib.Path(folder) / path).write_text(text)
                return "wrote it"
            return engine
        proposals = lambda: [one for one in self.state_items() if one["job"] == "prove"]
        reasons = lambda: [line.get("reason") for line in service.log(self.home, limit=None) if line.get("result") == "no proof"]
        self.happened({"plain": analyst, "coder": writes("tests/test_new.txt", "fine\n")}); self.assertEqual(proposals(), []); self.assertEqual(reasons(), ["the tests still pass with it"])
        self.again({"plain": analyst, "coder": writes("tests/test_old.txt", "BROKEN\n")}, "b"); self.assertEqual(proposals(), []); self.assertIn("it changed or removed a file that was there", reasons())
        self.assertEqual(self.branches(), [])                                                                 # nothing of either attempt stays
        self.again({"plain": analyst, "coder": writes("tests/test_new.txt", "BROKEN\n")}, "c")
        (item,) = proposals(); self.assertEqual(item["content"]["paths"], ["tests/test_new.txt"]); self.assertIn("1 failed", item["content"]["tests"])
        self.assertIn("a test that fails on the main branch, tests/test_new.txt", item["content"]["title"]); self.assertIn("result: failed", item["content"]["failure"]); self.assertIn("reviewer's to judge", item["content"]["proof"])
        self.again({"plain": analyst, "coder": writes("src/new.txt", "BROKEN\n")}, "d"); self.assertEqual(len(proposals()), 1)   # not a test: the tests pass with it, and the guard would refuse it too
        def two(app, job, brief, inputs, folder):
            if job == "prove": (pathlib.Path(folder) / "tests/test_real.txt").write_text("BROKEN\n"); (pathlib.Path(folder) / "tests/test_idle.txt").write_text("fine, though it claims otherwise\n")
            return "two files, both said to fail"
        self.again({"plain": analyst, "coder": two}, "two")
        newest = max(proposals(), key=lambda one: one["made"]); self.assertEqual(newest["content"]["paths"], ["tests/test_idle.txt", "tests/test_real.txt"])
        self.assertIn("by itself it proves nothing: tests/test_idle.txt", newest["content"]["alone"]); self.assertNotIn("test_real", newest["content"]["alone"])   # said to whoever judges; Nyx takes nothing out
        self.assertIn("more than 5 files", run.passing_alone(self.home, None, None, list("abcdef")))
        import engines
        def unfinished(text):   # an engine that ends with an error, after writing this or nothing
            def engine(app, job, brief, inputs, folder):
                if job == "prove" and text: (pathlib.Path(folder) / "tests/test_late.txt").write_text(text)
                if job == "prove": raise engines.Failed("the coding engine ended with 1: out of steps")
                return "wrote it"
            return engine
        count = len(proposals()); self.again({"plain": analyst, "coder": unfinished("")}, "nothing left"); self.assertEqual(len(proposals()), count)
        self.again({"plain": analyst, "coder": unfinished("fine\n")}, "left no proof"); self.assertEqual(len(proposals()), count)   # what it left is measured, and this proves nothing
        self.again({"plain": analyst, "coder": unfinished("BROKEN\n")}, "left a proof")
        newest = max(proposals(), key=lambda one: one["made"]); self.assertEqual(newest["content"]["paths"], ["tests/test_late.txt"]); self.assertIn("did not finish", newest["content"]["summary"])
        def unstarted(app, job, brief, inputs, folder):   # its first try is no proof, and the second can't be started on this computer
            if "You did this task once already" in brief: raise engines.NotAsked("the engine's program could not be started: OSError")
            (pathlib.Path(folder) / "tests/test_late2.txt").write_text("fine\n"); return "wrote it"
        (self.app / "once.txt").write_text("more"); self.commit("something to look at"); said = self.happened({"plain": analyst, "coder": unstarted})["prove"]
        self.assertIn("could not be started", said); st = self.home.state(); asked = len(st.items()); st.db.close()
        self.assertNotIn("no proof", [line.get("result") for line in service.log(self.home, limit=2)])   # it is not taken for an engine that did its work
        def too_long(app, job, brief, inputs, folder):   # what the second try is told is longer than the engine takes, and always will be
            if "You did this task once already" in brief: raise engines.TooLong("it leaves no room for its work")
            (pathlib.Path(folder) / "tests/test_late3.txt").write_text("fine\n"); return "wrote it"
        self.assertEqual(self.happened({"plain": analyst, "coder": too_long})["prove"], "made nothing")   # judged on what the first try left, and done with
        self.assertTrue(self.happened({"plain": analyst, "coder": too_long})["prove"].startswith("nothing new"))
        (self.app / "tests/test_red.txt").write_text("BROKEN\n"); self.commit("main is red")
        st = self.home.state(); started = st.starts_since("example", "coding", 0); st.db.close()
        (self.app / "e.txt").write_text("x"); self.commit("e"); self.git("checkout", "-q", "--detach", "origin/main")
        self.assertIn("don't all pass", run.cycle(self.home, {"plain": analyst, "coder": writes("tests/test_more.txt", "BROKEN\n")}, only=("example", "prove"))[0][2])
        st = self.home.state(); self.assertEqual(st.starts_since("example", "coding", 0), started); st.db.close()   # and no coding task was used up finding that out
        bad = lambda old, new: nyx.load({**nyx.read_folder(self.app), "app.toml": (self.app / ".nyx/app.toml").read_text().replace(old, new).encode()})[1]
        self.assertTrue(any("proof" in problem for problem in bad("""on_commit = ["sh -c '! grep -rqs BROKEN tests'"]""", "on_commit = []")))
        self.assertTrue(any("inside the repository" in problem for problem in bad("proof = true", 'proof = true\nrefused = ["/tests/**"]')))
        self.assertTrue(any("proof" in problem for problem in nyx.load({**nyx.read_folder(self.app), "app.toml": (self.app / ".nyx/app.toml").read_text().replace('makes = ["pull-request"]\nproof', 'makes = ["pull-request", "item"]\nproof').encode()})[1]))
    @unittest.skipUnless(seal.available(), "a sealed engine grades the hidden cases, and this computer can't seal")
    def test_hidden_cases_are_graded_to_counts_only_and_never_where_an_engine_could_read_them(self):
        import contextlib, engines, io, tomllib
        kept = self.root / "kept"; (kept / "example").mkdir(parents=True)
        (kept / "example" / "fix.toml").write_text('[[case]]\ninput = "a secret case nobody was shown"\nmakes = 1\nchanges = ["fixed.txt"]\n\n[[case]]\ninput = "another secret case"\nmakes = 0\n')
        (kept / "example" / "finder.toml").write_text('[[case]]\ninput = "the secret run\\nresult: failed"\nmakes = 2\n')
        def grade(host, coding=coder, command=nyx.grade, more=("--hidden",)):
            (self.home.config / "host.toml").write_text(host); out = io.StringIO()
            with unittest.mock.patch.object(engines, "available", lambda host, home=None: {"plain": analyst, "coder": coding}), contextlib.redirect_stdout(out): code = command(self.home, [str(self.app), *more])
            return code, out.getvalue()
        sealed = HOST.replace('command = ["true"]', 'command = ["true"]\nsealed = true')
        code, said = grade(f'hidden = "{kept}"\n' + sealed)
        self.assertEqual(code, 1); self.assertIn("fix            failed   1 of 2, with coder, on its hidden cases", said); self.assertIn("finder         passed   1 of 1, with plain, on its hidden cases", said)
        self.assertNotIn("secret", said); self.assertNotIn("FAIL", said)                                       # only counts: nothing of a hidden case is said
        self.assertIn("notes          skipped  it has no hidden cases", said)
        self.assertIn("is a program that is not sealed, and could read the hidden cases", grade(f'hidden = "{kept}"\n' + HOST)[1])
        self.assertIn("no folder of hidden cases is named", grade(sealed)[1]); self.assertEqual(grade(sealed)[0], 3)   # skipped is skipped
        inside = self.app / "kept"; inside.mkdir(); self.assertIn(f"the hidden cases lie inside {self.app.resolve()}", grade(f'hidden = "{inside}"\n' + sealed)[1])
        self.assertIn("lie inside", grade(f'hidden = "{self.home.data / "kept"}"\n' + sealed)[1])
        code, said = grade(f'hidden = "{kept}"\n' + sealed, command=nyx.compare, more=("finder", str(self.app / ".nyx/jobs/finder.md"), "--hidden")); self.assertNotIn("secret", said); self.assertIn("finder", said)
        self.assertIn("hidden must be the path", nyx.host_problems(tomllib.loads('hidden = "kept"\n' + sealed))[0])
        (kept / "example" / "fix.toml").write_text('[[case]]\ninput = "a secret case"\nmakes = 1\npasses = true\n')   # cases that run the tests: only where those run in a room
        self.assertIn("its hidden cases run the application's tests, which could read them unless they run in a room", grade(f'hidden = "{kept}"\n' + sealed)[1])
        self.assertNotIn("unless they run in a room", grade(f'hidden = "{kept}"\n' + sealed.replace('tests = "open"', 'tests = "sealed"'))[1])
        self.addCleanup(engines.seal.keep_out, [])
        link = self.root / "link"; link.symlink_to(kept)
        (self.home.config / "host.toml").write_text(f'hidden = "{link}"\n' + sealed); self.home.host()
        self.assertEqual(sorted(engines.seal.KEPT_OUT), sorted({str(link), str(kept.resolve())}))               # named to the seal by whatever reads the settings: the link, and where it leads
        if shutil.which("bwrap"):   # and gone from a real room, though the room is let read the folder above them
            with engines.seal.room(["cat", str(kept / "example" / "finder.toml"), str(link / "example" / "finder.toml")], self.app, reads=[str(self.root)]) as words:
                done = subprocess.run(words, capture_output=True, text=True)
            self.assertNotEqual(done.returncode, 0); self.assertNotIn("secret", done.stdout)
    def test_a_job_that_makes_pull_requests_is_graded_on_the_change_it_makes_and_nothing_is_proposed(self):
        import contextlib, engines, io
        first = subprocess.run(["git", "-C", str(self.app), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        def grade(case, engine=coder, command=nyx.grade, more=()):
            (self.app / ".nyx/cases/fix.toml").write_text(f'[[case]]\ninput = "fixed.txt is missing"\n{case}\n'); out = io.StringIO()
            with unittest.mock.patch.object(engines, "available", lambda host, home=None: {"coder": engine}), contextlib.redirect_stdout(out): code = command(self.home, [str(self.app), *more])
            return code, " ".join(line for line in out.getvalue().splitlines() if line.startswith(("fix", " ")))
        def writes(path):
            def engine(app, job, brief, inputs, folder): (pathlib.Path(folder) / path).parent.mkdir(parents=True, exist_ok=True); (pathlib.Path(folder) / path).write_text("x\n"); return "done"
            return engine
        seen = []
        def looks(app, job, brief, inputs, folder): seen.append((inputs, "what to do" in brief, sorted(path.name for path in pathlib.Path(folder).iterdir()))); return coder(app, job, brief, inputs, folder)
        code, said = grade('makes = 1\nchanges = ["fixed.txt"]\nleaves = ["tests/**"]\ncontains = ["+fixed"]\nnever = ["password"]\npasses = true', looks)
        self.assertEqual((code, said.split()[:6]), (0, ["fix", "passed", "1", "of", "1,", "with"]))
        self.assertEqual(seen, [([{"id": "case-1", "text": "fixed.txt is missing"}], True, [".git", ".nyx"])])   # its task, as it is told its work, on a copy of the main branch
        self.assertIn("changes nothing like 'src/**'", grade('changes = ["src/**"]')[1]); self.assertIn("FAIL 'fixed.txt is missing': changes fixed.txt", grade('leaves = ["*.txt"]')[1])
        self.assertEqual(grade('makes = 1\npasses = true', writes("other.txt")), (1, "fix            failed   0 of 1, with coder   FAIL 'fixed.txt is missing': with it the application's tests failed"))
        self.assertIn("made 0, expected 1", grade("makes = 1", writes(".github/workflows/ci.yml"))[1])   # a change the guard would refuse is no change made
        self.assertEqual(grade("makes = 0", lambda *told: "nothing to do")[0], 0); self.assertIn("made 1, expected 0", grade("makes = 0")[1])
        self.assertEqual(grade("passes = false", writes("other.txt"))[0], 0)                                   # as a proof must: the tests fail with it
        (self.app / "fixed.txt").write_text("there\n"); self.commit("fixed on main")
        self.assertEqual(grade("makes = 0", lambda *told: "nothing to do")[0], 0)
        self.assertEqual(grade(f'at = "{first}"\nchanges = ["fixed.txt"]')[0], 0)                             # made on the commit the case names, where it was still missing
        self.assertIn("no usable answer: ValueError", grade('at = "main; true"')[1])
        self.assertIn("clear win needs 6", grade("makes = 1", command=nyx.compare, more=("fix", str(self.app / ".nyx/jobs/fix.md")))[1])   # held against itself like any other job, with cases enough
        (self.home.config / "host.toml").write_text(HOST.replace('tests = "open"\n', ""))
        code, said = grade("passes = true"); self.assertEqual(code, 3); self.assertIn("skipped", said); self.assertIn("the owner hasn't let them run", said)   # skipped is skipped
        self.assertEqual(grade("makes = 1")[0], 0)                                                               # a case that runs no test needs no leave for them
        (self.home.config / "host.toml").write_text(HOST.replace('runs = "local"\ncommand', 'runs = "outside"\nmonthly_cap = 2\ncommand'))
        def asked(): st = self.home.state(); count = st.asked_since("coder", 0); st.db.close(); return count
        self.assertEqual(grade("makes = 1")[0], 0); self.assertEqual(asked(), 1)                                 # an engine outside this computer is graded too, each task counted against its month
        self.assertEqual(grade("makes = 1")[0], 0); code, said = grade("makes = 1")
        self.assertEqual((code, asked()), (3, 2)); self.assertIn("2 of 2 spent this month", said)                # and at its cap it is not asked: skipped, and said so
        self.assertEqual(self.branches(), []); self.assertEqual(self.state_items(), [])
        self.assertEqual(len(subprocess.run(["git", "-C", str(self.app), "worktree", "list"], capture_output=True, text=True).stdout.splitlines()), 1)   # every copy is gone
        self.assertFalse(list((self.home.data / "work").rglob("*.log")))
    def test_while_an_engine_works_or_tests_run_the_record_is_free_and_the_application_is_not(self):
        import fcntl, threading
        seen = []
        def taken(name):   # asked by another, as a command or another cycle would
            def other(found):
                try:
                    with open(self.home.data / name, "w") as handle: fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    found.append(False)
                except OSError: found.append(True)
            found = []; thread = threading.Thread(target=other, args=(found,)); thread.start(); thread.join(); return found[0]
        def looks(app, job, brief, inputs):
            seen.append((taken("lock"), taken("line")))
            with self.assertRaises(state.Busy): run.cycle(self.home, {}, only=("example", "finder"))   # no second cycle does this application's jobs meanwhile
            seen.append(service.judge(self.home, "none", "right", "", "the-owner")["result"])          # and a command is answered, not held
            return analyst(app, job, brief, inputs)
        results = run.results
        def tested(*told): seen.append(("tests", taken("lock"))); return results(*told)
        with unittest.mock.patch.object(run, "results", tested): self.happened({"plain": looks})
        self.assertEqual(set(seen), {("tests", False), (False, True), "refused"})   # the one lock is let go while tests run and while an engine works, which waits in the one line the engines of this computer have
        def codes(app, job, brief, inputs, folder): seen.append((taken("lock"), taken("line"))); return coder(app, job, brief, inputs, folder)
        self.happened({"plain": analyst, "coder": codes})
        self.assertEqual(seen[-1], (False, True))                                   # a coding engine's work as well
        self.assertFalse(taken("lock")); self.assertFalse(taken("line"))
    def test_an_engine_outside_this_computer_is_given_several_tasks_at_once_where_the_owner_says_so(self):
        import engines, threading
        self.settings('on_commit = ["test -f fixed.txt", "echo all good"]', 'on_commit = ["test -f one.txt", "test -f two.txt", "test -f three.txt"]')
        self.settings("[build]", "[data]\ncode_may_leave = true\nbusiness_data_may_leave = true\n[build]")
        many = lambda app, job, brief, inputs: [{"kind": "item", "content": {"summary": f"{name}.txt is missing", "command": f"test -f {name}.txt"}} for name in ("one", "two", "three")] if job == "finder" else []
        host = lambda more: (self.home.config / "host.toml").write_text(HOST.replace('runs = "local"\ncommand', f'runs = "outside"\nmonthly_cap = 50\n{more}command'))
        for wrong in ("at_once = 9\n", "at_once = 0\n"): host(wrong); self.assertIn("at_once", nyx.host_problems(__import__("tomllib").loads((self.home.config / "host.toml").read_text()))[0])
        (self.home.config / "host.toml").write_text(HOST.replace("command", "at_once = 2\ncommand")); self.assertIn("one piece of work at a time", nyx.host_problems(__import__("tomllib").loads((self.home.config / "host.toml").read_text()))[0])   # one model on this computer
        host("at_once = 3\n"); self.assertEqual(nyx.host_problems(__import__("tomllib").loads((self.home.config / "host.toml").read_text())), [])
        together, folders = threading.Barrier(3, timeout=20), []
        def beside(app, job, brief, inputs, folder):
            if folder not in folders: folders.append(folder); together.wait()                # all three are at work before any goes on: a line of one would end here
            name = next(name for name in ("one", "two", "three") if name in inputs[0]["text"]); (pathlib.Path(folder) / f"{name}.txt").write_text("x\n")
            if name == "two" and fails: raise engines.Failed("it gave up")
            return f"added {name}.txt"
        fails = True
        happened = self.happened({"plain": many, "coder": beside})
        self.assertIn("skipped: it gave up", happened["fix"]); self.assertEqual(len(self.branches()), 2)   # one of them failed: the job says so, and what the two others made is kept
        self.assertEqual(len(set(folders)), 3); self.assertEqual(len(subprocess.run(["git", "-C", str(self.app), "worktree", "list"], capture_output=True, text=True).stdout.splitlines()), 1)
        fails, together = False, threading.Barrier(1); folders.clear(); (self.app / "more.txt").write_text("x"); self.commit("more")
        st = self.home.state(); st.db.execute("delete from ran"); st.db.close()
        happened = self.happened({"plain": many, "coder": beside})
        self.assertEqual(len(self.branches()), 3, happened)                                 # each on a branch of its own
        self.assertEqual(sorted(item["content"]["paths"][0] for item in self.state_items() if item["kind"] == "pull-request"), ["one.txt", "three.txt", "two.txt"])
        self.assertEqual(state.HELD, {})
    def test_a_stop_put_on_while_one_task_is_built_lets_it_end_and_begins_no_other(self):
        self.settings('on_commit = ["test -f fixed.txt", "echo all good"]', 'on_commit = ["echo all good"]'); built = []
        many = lambda app, job, brief, inputs: [{"kind": "item", "content": {"summary": f"{name}.txt is missing", "command": f"test -f {name}.txt"}} for name in ("one", "two", "three")] if job == "finder" else []
        def coder(app, job, brief, inputs, folder):
            name = next(name for name in ("one", "two", "three") if name in inputs[0]["text"]); built.append(name); (pathlib.Path(folder) / f"{name}.txt").write_text("x\n")
            if len(built) == 1: self.home.stop_file.write_text("")
            return f"added {name}.txt"
        happened = self.happened({"plain": many, "coder": coder}); self.assertEqual(len(built), 1); self.assertIn("skipped: stopped", happened["fix"])
        made = [item for item in self.state_items() if item["kind"] == "pull-request"]; self.assertEqual([item["status"] for item in made], [run.HELD])   # what was in hand is kept, and goes nowhere
        self.home.stop_file.unlink(); self.happened({"plain": many, "coder": coder}); self.assertEqual(sorted(built), ["one", "three", "two"])   # the others are taken up, and the first is not built again
    def test_nyx_runs_the_tests_and_says_exactly_what_happened(self):
        given = []
        self.happened({"plain": lambda app, job, brief, inputs: given.append(inputs[0]["text"]) if job == "finder" else None})
        self.assertIn("Totals: 1 passed, 1 failed, 0 didn't finish. Nothing was skipped.", given[0])
        self.assertIn("$ test -f fixed.txt\nresult: failed (exit 1)", given[0]); self.assertIn("$ echo all good\nresult: passed", given[0]); self.assertIn("all good", given[0])
        self.assertEqual(self.happened({"plain": lambda *a: self.fail("the same commit is not tested twice")})["finder"], "nothing new")
    def test_a_command_that_ran_out_of_time_didnt_finish_and_is_never_passed_or_failed(self):
        self.settings('"test -f fixed.txt"', '"sleep 5"'); longest, run.LONGEST_TEST = run.LONGEST_TEST, 0.2
        given = []
        try: self.happened({"plain": lambda app, job, brief, inputs: given.append(inputs[0]["text"]) if job == "finder" else None})
        finally: run.LONGEST_TEST = longest
        self.assertIn("Totals: 1 passed, 0 failed, 1 didn't finish", given[0]); self.assertIn("$ sleep 5\nresult: didn't finish", given[0])
    def results(self):
        given = []
        run.cycle(self.home, {"plain": lambda app, job, brief, inputs: given.append(inputs[0]["text"]) if job == "finder" else None})
        return given[0]
    def test_when_the_application_cant_be_made_ready_no_test_ran(self):
        self.settings('prepare = []', 'prepare = ["echo no database >&2; exit 3"]'); self.settings('"echo all good"', '"touch ran-anyway"')
        text = self.results()
        self.assertIn("Totals: 0 passed, 0 failed, 0 didn't finish. 2 skipped: could not run.", text); self.assertIn("could not be made ready", text); self.assertIn("no database", text)
        self.assertFalse((self.app / "ran-anyway").exists())
    def test_a_started_application_is_looked_for_several_times_a_second(self):
        import socket, time
        with socket.socket() as probe: probe.bind(("127.0.0.1", 0)); port = probe.getsockname()[1]
        waits, real = [], time.sleep
        with unittest.mock.patch.object(run.time, "sleep", lambda seconds: (waits.append(seconds), real(seconds))):
            started, why = run.serve({"prepare": [], "serve": f"exec python3 -m http.server {port} --bind 127.0.0.1", "ready_url": f"http://127.0.0.1:{port}/"}, self.root)
        try:
            self.assertEqual(why, ""); self.assertTrue(run.answers(f"http://127.0.0.1:{port}/"))
            self.assertTrue(waits); self.assertLessEqual(max(waits), 0.2)
        finally:
            run.end(started)
        self.assertFalse(run.answers(f"http://127.0.0.1:{port}/"))

    def test_nyx_starts_the_application_for_its_tests_and_stops_only_what_it_started(self):
        import socket
        with socket.socket() as probe: probe.bind(("127.0.0.1", 0)); port = probe.getsockname()[1]
        self.settings('prepare = []', f'prepare = []\nserve = "exec python3 -m http.server {port} --bind 127.0.0.1"\nready_url = "http://127.0.0.1:{port}/"')
        self.settings('"echo all good"', f'"python3 -c \\"import urllib.request; urllib.request.urlopen(\'http://127.0.0.1:{port}/\')\\""')
        self.assertIn("1 passed, 1 failed", self.results()); self.assertFalse(run.answers(f"http://127.0.0.1:{port}/"))          # up for the tests, gone after
        server = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=self.root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(50):
                if run.answers(f"http://127.0.0.1:{port}/"): break
                __import__("time").sleep(0.1)
            run.cycle(self.home, {"plain": analyst}, only=("example", "finder"))
            self.assertTrue(run.answers(f"http://127.0.0.1:{port}/"))                                                           # one that was already running is left running
        finally: server.kill(); server.wait()
    def test_one_job_can_be_run_on_request_and_its_tests_run_again(self):
        ran = []
        engines = {"plain": lambda app, job, brief, inputs: ran.append(job) or []}
        run.cycle(self.home, engines); self.assertEqual(sorted(ran), ["finder", "notes", "post"])
        self.assertEqual([job for app, job, what in run.cycle(self.home, engines, only=("example", "finder"))], ["finder"]); self.assertEqual(ran.count("finder"), 2)
        self.assertEqual(run.cycle(self.home, engines, only=("example", "nothing")), [])
    def test_tests_run_only_where_the_owner_allowed_it(self):
        (self.home.config / "host.toml").write_text(HOST.replace('[applications.example]\ntests = "open"\n', ""))
        (self.app / ".nyx/app.toml").write_text((self.app / ".nyx/app.toml").read_text().replace('"echo all good"', '"touch ran-anyway"')); self.commit("x")
        self.assertIn("the owner hasn't let this application's tests run", self.happened({"plain": analyst})["finder"]); self.assertFalse((self.app / "ran-anyway").exists())
        self.assertIn("may hold only tests", " ".join(nyx.host_problems({"owner": "o", "applications": {"example": {"tests": "open", "anything": True}}})))
    def test_the_guard_is_told_whom_an_effect_goes_to_and_the_one_address_the_owner_lets_alarms_go_to(self):
        said = lambda to: nyx.host_problems({"owner": "o", "applications": {"example": {"alarm_to": to}}}); self.assertEqual(said("me@example.com"), [])
        for wrong in ("", "me", "me@example.com, you@example.com", "Me <me@example.com>", "me@example.com\n", ["me@example.com"], True): self.assertIn("must be the one mail address", " ".join(said(wrong)), wrong)
        self.assertNotIn("you@example.com", " ".join(said("me@example.com you@example.com")))   # what stands there is not repeated
        host = self.home.config / "host.toml"; application, st = run.applications(self.home)["example"], self.home.state(); self.addCleanup(st.db.close)
        item = {"id": "a1", "app": "example", "job": nyx.MONITOR, "kind": "letter", "marks": [], "content": {"to": "me@example.com"}}
        self.assertEqual([one.get(name) for one, name in zip(run.question(self.home, st, application, item), ("to", "alarm_to"))], ["me@example.com", ""])
        host.write_text(HOST.replace('[applications.example]\n', '[applications.example]\nalarm_to = "me@example.com"\n')); self.assertEqual(run.question(self.home, st, application, item)[1]["alarm_to"], "me@example.com")
        host.write_text("this is no settings file"); self.assertIsNone(run.question(self.home, st, application, item)[1]["alarm_to"])   # unknown, not none
        for id, app, job, kind in (("b1", "example", nyx.MONITOR, "letter"), ("b2", "example", nyx.MONITOR, "letter2"), ("b3", "example", nyx.MONITOR, "item"), ("b4", "other", nyx.MONITOR, "letter"), ("b5", "example", "finder", "letter")): st.db.execute("insert into actions (id, app, job, kind, status, result, at) values (?, ?, ?, ?, 'intended', null, ?)", (id, app, job, kind, time.time()))
        self.assertEqual(run.question(self.home, st, application, item)[1]["alarms_today"], 2)   # whatever output they went through, and one that may have gone out counts
    def test_tests_run_only_sealed_where_the_application_names_live_hosts(self):
        import contextlib
        none, named, ran = 'blocked_hosts = []', 'blocked_hosts = ["shop.example.com"]', self.app / "ran-anyway"
        shown = lambda: service.topology(self.home)["applications"][0]["tests"]
        self.assertTrue(shown())
        self.settings(none, named); self.settings('"echo all good"', '"touch ran-anyway"')
        self.assertEqual(self.happened({"plain": analyst, "coder": coder})["finder"], "skipped: " + run.LIVE); self.assertFalse(ran.exists())
        self.assertIn(("skipped", run.LIVE), [(line.get("result"), line.get("reason")) for line in service.log(self.home, limit=None) if line.get("job") == "finder"])
        self.assertFalse(shown())
        @contextlib.contextmanager
        def room(words, *told, **more): yield words
        (self.home.config / "host.toml").write_text(HOST.replace('tests = "open"', 'tests = "sealed"'))
        with unittest.mock.patch.object(run.seal, "available", lambda: True), unittest.mock.patch.object(run.seal, "room", room):
            ((app, job, what),) = run.cycle(self.home, {"plain": lambda *told: []}, only=("example", "finder"))
        self.assertFalse(what.startswith("skipped"), what); self.assertTrue(ran.exists()); self.assertTrue(shown())   # in a room they run
        (self.home.config / "host.toml").write_text(HOST)
        (self.app / ".nyx/cases/fix.toml").write_text('[[case]]\ninput = "fixed.txt is missing"\nmakes = 1\npasses = true\n'); self.commit("a case that runs the tests")
        self.assertEqual(run.trying(self.home, run.applications(self.home)["example"], "fix", coder, self.home.host()), (None, run.LIVE))
        self.settings(named, none); run.cycle(self.home, {"plain": analyst}, only=("example", "finder"))        # its item is kept
        self.settings(none, named); run.cycle(self.home, {"coder": coder}, only=("example", "fix"))
        (pr,) = [one for one in self.state_items() if one["kind"] == "pull-request"]
        self.assertEqual(pr["content"]["tests"], "not run on this change: " + run.LIVE)                          # proposed all the same, and said
        config = lambda hosts: {"name": "example", "build": {"blocked_hosts": hosts}}
        host = lambda way: {"applications": {"example": {"tests": way}}}
        self.assertEqual(run.live(host("open"), config(["shop.example.com"])), run.LIVE)
        served = {"name": "example", "build": {"blocked_hosts": ["shop.example.com"], "serve": "x"}}
        for way in ("open", "sealed"): self.assertEqual(run.live(host(way), served), run.SERVED)                 # neither setting helps, and it doesn't send the owner from one to the other
        ran.unlink(); app = run.applications(self.home)["example"]
        self.assertIn(run.LIVE, run.tested(self.home, app, {"id": "t", "tests": "on_commit"})["text"]); self.assertFalse(ran.exists())   # refused where they start too
        (self.home.config / "host.toml").write_text("owner = "); self.assertIn("host.toml doesn't say now", run.tested(self.home, app, {"id": "t", "tests": "on_commit"})["text"]); self.assertFalse(ran.exists())   # settings that can't be read allow nothing
        (self.home.config / "host.toml").write_text(HOST)
        for given, hosts in ((host("open"), []), (host("sealed"), ["shop.example.com"]), ({}, ["shop.example.com"]), (None, ["shop.example.com"])): self.assertEqual(run.live(given, config(hosts)), "")

    def test_a_change_is_committed_without_the_owners_signature_or_hooks(self):
        rules = self.root / "gitconfig"; hooks = self.root / "hooks"; hooks.mkdir(); (hooks / "pre-commit").write_text("#!/bin/sh\nexit 1\n"); (hooks / "pre-commit").chmod(0o755)
        rules.write_text(f"[commit]\n gpgsign = true\n[gpg]\n program = false\n[core]\n hooksPath = {hooks}\n")
        with unittest.mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(rules)}): self.happened({"plain": analyst, "coder": coder}); self.happened({"plain": analyst, "coder": coder})
        (pr,) = [one for one in self.state_items() if one["kind"] == "pull-request"]
        said = subprocess.run(["git", "-C", str(self.app), "log", "-1", "--format=%an %G?", pr["content"]["branch"]], capture_output=True, text=True).stdout; self.assertEqual(said, "Nyx N\n")

    def test_a_job_that_reads_more_than_the_tests_does_the_rest_where_they_may_not_run(self):
        self.settings('blocked_hosts = []', 'blocked_hosts = ["shop.example.com"]'); self.settings('reads = ["tests"]', 'reads = ["tests", "code"]')
        briefs, given = [], []
        def engine(app, job, brief, inputs):
            if job == "finder": briefs.append(brief); given.extend(one["id"] for one in inputs)
            return []
        self.assertFalse(self.happened({"plain": engine})["finder"].startswith("skipped"))
        self.assertTrue(given); self.assertFalse(any(id.startswith("tests@") for id in given)); self.assertIn("the tests did not run: " + run.LIVE, briefs[0])

    def test_a_test_that_fails_by_its_own_mistake_is_no_proof_where_the_application_says_how_to_tell(self):
        self.settings('on_commit = ["test -f fixed.txt", "echo all good"]', """on_commit = ["sh -c '! grep -rs BROKEN tests'"]""")
        self.settings('[jobs.fix]', '[jobs.prove]\nenabled = true\npurpose = "show what is broken"\nreads = ["code"]\nmakes = ["pull-request"]\nproof = true\nunproven = ["OWN ERROR"]\nmode = "draft"\nschedule = "on_commit"\n[jobs.fix]')
        for name in ("jobs/prove.md", "cases/prove.toml"): (self.app / ".nyx" / name).write_text("")
        (self.app / "tests").mkdir(); (self.app / "tests/test_old.txt").write_text("fine\n"); self.commit("a test that passes")
        asked = []
        def engine(app, job, brief, inputs, folder):
            if job == "prove": asked.append(brief); (pathlib.Path(folder) / "tests/test_new.txt").write_text("BROKEN by its OWN ERROR\n" if len(asked) == 1 else "BROKEN, and rightly\n")
            return "wrote it"
        self.happened({"plain": analyst, "coder": engine})
        self.assertEqual(len(asked), 2); self.assertIn("'OWN ERROR'", asked[1]); self.assertIn("failed by its own mistake", asked[1])   # handed back once, with the reason
        (item,) = [one for one in self.state_items() if one["job"] == "prove"]; self.assertIn("rightly", item["content"]["failure"])
        self.assertIn("needs proof = true", " ".join(nyx.load(nyx.read_folder(self.app) | {"app.toml": (self.app / ".nyx/app.toml").read_text().replace("proof = true\n", "").encode()})[1]))
    def test_a_failure_becomes_an_item_and_a_coding_engine_proposes_the_fix_on_its_own_branch(self):
        seen = []
        def engine(app, job, brief, inputs, folder): seen.append((inputs, sorted(p.name for p in pathlib.Path(folder).iterdir()))); return coder(app, job, brief, inputs, folder)
        happened = self.happened({"plain": analyst, "coder": engine})
        self.assertEqual((happened["finder"], happened["fix"]), ("done, done", "held"))
        (inputs, files), = seen
        self.assertIn("fixed.txt is missing", inputs[0]["text"]); self.assertIn(".nyx", files)
        (pr,) = service.inbox(self.home)
        (branch,) = self.branches()
        self.assertEqual((pr["kind"], pr["status"], pr["content"]["branch"], pr["content"]["paths"]), ("pull-request", "held", branch, ["fixed.txt"]))
        self.assertIn("is on branch", pr["reason"]); self.assertIn("code host", pr["reason"]); self.assertEqual(pr["content"]["tests"], "Totals: 2 passed, 0 failed, 0 didn't finish. Nothing was skipped.")   # the tests, run on the change itself
        self.assertFalse((self.app / "fixed.txt").exists())                                  # the checkout itself is untouched
        self.assertEqual(subprocess.run(["git", "-C", str(self.app), "show", f"{branch}:fixed.txt"], capture_output=True, text=True).stdout, "fixed\n")
        self.assertEqual(self.happened({"plain": analyst, "coder": lambda *a: self.fail("one task for one item")})["fix"], "nothing new")
    def test_a_change_that_breaks_what_the_main_branch_passes_is_not_proposed(self):
        self.settings('"echo all good"', '"test ! -f broken.txt"')
        def breaks(app, job, brief, inputs, folder): (pathlib.Path(folder) / "broken.txt").write_text("x"); return "all fixed"
        self.assertEqual(self.happened({"plain": analyst, "coder": breaks})["fix"], "made nothing")
        self.assertEqual(self.branches(), []); self.assertEqual([(one["kind"], one["nothing"]["job"]) for one in service.inbox(self.home)], [("item", "fix")])   # no pull request, and the owner is told that nothing came of it
        (line,) = [line for line in service.log(self.home, limit=None) if line.get("result") == "breaks tests"]
        self.assertIn("2 failed", line["reason"]); self.assertIn("On the main branch: Totals: 1 passed, 1 failed", line["reason"])
        each = lambda *how: {"each": list(how)}
        self.assertTrue(run.broken(each("failed", "passed"), each("passed", "failed")))                       # as many fail as before, and still one that passed is broken
        self.assertTrue(run.broken(each("didn't finish", "passed"), each("didn't finish", "didn't finish")))
        self.assertFalse(run.broken(each("failed", "passed"), each("failed", "passed"))); self.assertFalse(run.broken(each("failed", "passed"), each("passed", "passed")))
    def test_a_test_reaches_the_bus_of_the_owners_session_only_where_the_owner_hands_it_on(self):
        with unittest.mock.patch.dict(os.environ, {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/the/owners"}):
            says = lambda **more: run.shell('echo "$DBUS_SESSION_BUS_ADDRESS"', self.root, 20, **more)[1].strip()
            self.assertEqual(says(apart=True), "unix:path=/nonexistent"); self.assertEqual(says(apart=True, keeps=("DBUS_SESSION_BUS_ADDRESS",)), "unix:path=/the/owners")
            self.assertEqual(says(), "unix:path=/the/owners")   # the owner's own command, which puts an application live, signs in as they do
            application = run.applications(self.home)["example"]; lines, counts, each = [], dict.fromkeys(("passed", "failed", "didn't finish", "skipped"), 0), []
            run.results(self.home, application, ['test "$DBUS_SESSION_BUS_ADDRESS" = unix:path=/nonexistent'], self.root, lines, counts, each); self.assertEqual(each, ["passed"], lines)
            self.assertEqual(run.serve({"prepare": ['test "$DBUS_SESSION_BUS_ADDRESS" = unix:path=/nonexistent']}, self.root), (None, ""))
    def test_a_change_nyx_could_not_take_is_handed_back_once_with_the_reason(self):
        self.settings('"echo all good"', '"test ! -f broken.txt"')
        asked, given = [], []
        def learns(app, job, brief, inputs, folder):
            asked.append(brief); given.append(inputs)
            if len(asked) == 1: (pathlib.Path(folder) / "broken.txt").write_text("x"); return "all fixed"
            self.assertTrue((pathlib.Path(folder) / "broken.txt").exists())                                     # its first change is still there to put right
            (pathlib.Path(folder) / "broken.txt").unlink(); (pathlib.Path(folder) / "fixed.txt").write_text("fixed\n"); return "put right"
        self.assertEqual(self.happened({"plain": analyst, "coder": learns})["fix"], "held")
        self.assertEqual(len(asked), 2); self.assertNotIn("was not taken", asked[0])
        self.assertIn("It was not taken: it breaks tests that pass without it", asked[1]); self.assertNotIn("result: failed", asked[1])   # told why in Nyx's own words
        self.assertEqual(len(given[0]), 1); self.assertEqual(given[1][1]["id"], "tests"); self.assertIn("result: failed", given[1][1]["text"])   # and what the tests said comes as data, like the rest
        (pr,) = service.inbox(self.home); self.assertEqual(pr["content"]["paths"], ["fixed.txt"])
        results = [line.get("result") for line in service.log(self.home, limit=None) if line.get("job") == "fix" and line.get("stage") == "decide"]
        self.assertIn("tried again", results); self.assertNotIn("breaks tests", results)
        st = self.home.state(); self.assertEqual(st.starts_since("example", "coding", 0), 2); st.db.close()   # each time it was asked counts against the day
    def test_a_change_under_a_command_that_fails_on_the_main_branch_too_is_handed_back_once_and_proposed_as_unknown(self):
        asked = []
        def beside(app, job, brief, inputs, folder): asked.append(brief); (pathlib.Path(folder) / "other.txt").write_text("x"); return ""
        self.assertEqual(self.happened({"plain": analyst, "coder": beside})["fix"], "held"); self.assertEqual(len(asked), 2)
        self.assertIn("It was not taken: a command that doesn't pass on the main branch doesn't pass with it either", asked[1])
        self.assertIn("`test -f fixed.txt` fails with it, and fails there", asked[1])   # which one, and how it ended
        self.assertEqual(run.still_which({"each": ["didn't finish", "passed"]}, {"each": ["didn't finish", "failed"]}, ["sh  test.sh", "true"]), "`sh test.sh` didn't finish with it, and didn't finish there")
        (pr,) = service.inbox(self.home)
        self.assertIn("1 passed, 1 failed", pr["content"]["tests"]); self.assertIn("Nyx could not tell", pr["content"]["tests"])   # never said to break nothing, never said to break something
        self.assertEqual(pr["content"]["summary"], "The engine said nothing about its change.")                                    # an engine's silence is said, not left blank
        each = lambda *how: {"each": list(how)}
        self.assertTrue(run.still(each("failed", "passed"), each("failed", "passed"))); self.assertFalse(run.still(each("failed", "passed"), each("passed", "passed")))
    def asking(self):
        self.settings('[jobs.fix]', '[jobs.build]\nenabled = true\npurpose = "do what the owner asks"\nreads = ["owner"]\nmakes = ["pull-request"]\nmode = "draft"\nschedule = "on_new"\n'
                                    '[jobs.plan]\nenabled = true\npurpose = "plan what the owner asks"\nreads = ["owner"]\nmakes = ["item"]\nmode = "draft"\nschedule = "on_new"\n[jobs.fix]')
        for job in ("build", "plan"): (self.app / ".nyx/jobs" / f"{job}.md").write_text("what to do\n"); (self.app / ".nyx/cases" / f"{job}.toml").write_text("")
        self.commit("jobs that are asked")
    def planned(self, *items):
        """A planner and a builder that reads it, and one asking the planner answers with these items."""
        self.asking(); self.settings('"test -f fixed.txt", ', ""); self.settings('reads = ["owner"]\nmakes = ["pull-request"]', 'reads = ["owner", "plan"]\nmakes = ["pull-request"]'); self.settings('reads = ["owner"]\nmakes = ["item"]', 'reads = ["owner"]\nmakes = ["item"]\nsame = ["title"]')
        service.ask(self.home, "example", "plan", "plan it", "the-owner")
        self.tried = []
        def builds(app, job, brief, inputs, folder):
            title = __import__("json").loads(inputs[0]["text"])["title"]; self.tried.append(title); (pathlib.Path(folder) / f"{title}.txt").write_text("x\n")
            return "made it"
        self.engines = {"plain": lambda app, job, brief, inputs: [{"kind": "item", "content": one} for one in items] if job == "plan" else [], "coder": builds}
        self.happened(self.engines); return self.happened(self.engines)   # the planner's cycle, then the builder's
    def test_an_after_that_names_no_other_item_of_the_same_answer_is_refused_where_the_item_is_made(self):
        self.planned({"title": "one"}, {"title": "two", "after": "three"}, {"title": "four", "after": "four"}, {"title": "five", "after": "six"}, {"title": "six", "after": "five"}, {"title": "seven", "after": " one "}, {"title": "eight", "after": 1})
        self.assertEqual(sorted(one["content"]["title"] for one in self.state_items() if one["kind"] == "item"), ["one", "seven"])
        refused = [line for line in service.log(self.home, limit=None) if line.get("result") == "refused" and line.get("job") == "plan"]
        self.assertEqual(len(refused), 5); self.assertIn("names no other item", refused[0]["reason"])
    def pull(self, title):
        return next(one for one in self.state_items() if one["kind"] == "pull-request" and one["content"]["title"] == f"build: {title}")
    def test_an_item_that_comes_after_another_waits_until_that_ones_change_is_merged(self):
        self.planned({"title": "one"}, {"title": "two", "after": "one"})
        self.assertEqual(self.tried, ["one"])                                                       # the second is left alone
        self.happened(self.engines); self.assertEqual(self.tried, ["one"])                          # and again, while the first is open
        st = self.home.state(); started = st.starts_since("example", "coding", 0); st.db.close(); self.assertEqual(started, 1)   # not counted as tried
        self.git("checkout", "-q", "-B", "landing", "origin/main"); self.git("merge", "-q", "--no-edit", self.pull("one")["content"]["branch"]); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.happened(self.engines); self.assertEqual(self.tried, ["one", "two"])                   # merged: taken up like any new item
        self.assertEqual(self.pull("two")["status"], "held")
        self.happened(self.engines); self.assertEqual(self.tried, ["one", "two"])
    def test_an_item_whose_first_was_rejected_is_skipped_once_and_never_tried(self):
        self.planned({"title": "one"}, {"title": "two", "after": "one"})
        service.reject(self.home, self.pull("one")["id"], "the-owner")
        for _ in range(2): self.happened(self.engines)
        self.assertEqual(self.tried, ["one"])
        (line,) = [line for line in service.log(self.home, limit=None) if line.get("result") == "skipped" and line.get("job") == "build"]
        self.assertIn("rejected by the-owner", line["reason"]); self.assertEqual(line["item"], next(one["id"] for one in self.state_items() if one["content"].get("title") == "two"))
    def test_what_comes_after_a_skipped_one_is_skipped_too_and_waits_for_nothing(self):
        self.planned({"title": "one"}, {"title": "two", "after": "one"}, {"title": "three", "after": "two"})
        self.assertEqual({one["waits"].partition(":")[0] for one in service.waits(self.home)}, {"waits for 'one'", "waits for 'two'"})
        service.reject(self.home, self.pull("one")["id"], "the-owner")
        for _ in range(2): self.happened(self.engines)
        self.assertEqual(self.tried, ["one"]); self.assertEqual(service.waits(self.home), [])
        said = [line["reason"] for line in service.log(self.home, limit=None) if line.get("result") == "skipped" and line.get("job") == "build"]
        self.assertEqual(len(said), 2); self.assertTrue(any("that one is never tried, since it comes after item " in one for one in said) and not any("'one'" in one for one in said), said)
    def test_the_inbox_and_an_asking_say_what_a_waiting_item_waits_for(self):
        import contextlib, io
        def inbox():
            out = io.StringIO()
            with unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), contextlib.redirect_stdout(out): nyx.main(["inbox"])
            return out.getvalue()
        said = lambda: {item["content"]["title"]: item["waits"] for one in service.asks(self.home) for item in one["items"]}
        self.planned({"title": "one"}, {"title": "two", "after": "one"})
        (two,) = service.waits(self.home); self.assertEqual((two["content"]["title"], two["waits"]), ("two", "waits for 'one': its pull request is not merged yet"))
        self.assertEqual(said(), {"one": "", "two": "waits for 'one': its pull request is not merged yet"})
        self.assertIn(f"{two['id'][:8]}  waits    example · plan · item   waits for 'one': its pull request is not merged yet", inbox())
        self.assertNotIn(two["id"], [one["id"] for one in service.inbox(self.home)])                # nothing is to be decided about it
        self.git("checkout", "-q", "-B", "landing", "origin/main"); self.git("merge", "-q", "--no-edit", self.pull("one")["content"]["branch"]); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.happened(self.engines); self.assertEqual(service.waits(self.home), []); self.assertEqual(said()["two"], ""); self.assertNotIn("waits for", inbox())   # merged: it waits no longer
    def test_an_asking_says_of_a_skipped_item_why_it_was_never_tried(self):
        self.planned({"title": "one"}, {"title": "two", "after": "one"})
        service.reject(self.home, self.pull("one")["id"], "the-owner"); self.happened(self.engines)
        self.assertEqual(service.waits(self.home), [])
        (two,) = [item for one in service.asks(self.home) for item in one["items"] if item["content"]["title"] == "two"]
        self.assertEqual(two["waits"], "never tried, since it comes after 'one': its pull request was not merged: rejected by the-owner")
    def test_what_the_owner_asks_is_done_once_by_the_job_asked_and_waits_like_any_proposal(self):
        self.asking()
        for app, job, text, who, why in (("example", "build", "add it", "a-stranger", "only the owner"), ("example", "fix", "add it", "the-owner", "reads owner"), ("example", "build", "  ", "the-owner", "some words"), ("example", "build", "x" * 4001, "the-owner", "4000")):
            said = service.ask(self.home, app, job, text, who); self.assertEqual(said["result"], "refused"); self.assertIn(why, said["reason"])
        asked = service.ask(self.home, "example", "build", "Add fixed.txt\nwith one line in it", "the-owner"); self.assertEqual(asked["result"], "asked")
        self.assertEqual(service.asks(self.home)[0]["state"], "waiting")
        seen = []
        def builds(app, job, brief, inputs, folder): seen.append((job, brief, inputs)); return coder(app, job, brief, inputs, folder)
        self.assertEqual(self.happened({"plain": lambda *a: [], "coder": builds})["build"], "held")
        (job, brief, inputs), = seen
        self.assertIn("The owner of this computer asks this of you", brief); self.assertIn("Add fixed.txt\nwith one line in it", brief); self.assertEqual(inputs, [{"id": f"owner/{asked['reason']}"}])   # the task is in its instructions, never among the data
        (one,) = service.asks(self.home); (pr,) = one["items"]
        self.assertEqual((one["state"], pr["kind"], pr["status"], pr["content"]["title"], pr["content"]["paths"]), ("done", "pull-request", "held", "build: Add fixed.txt", ["fixed.txt"]))
        self.assertIn("+fixed", service.change(self.home, pr))
        (line,) = [line for line in service.log(self.home, limit=None) if line.get("stage") == "ask"]; self.assertEqual((line["by"], line["reason"]), ("the-owner", "Add fixed.txt"))
        self.assertEqual(self.happened({"plain": lambda *a: [], "coder": lambda *a: self.fail("an asking is done once")})["build"], "nothing new")
    def test_in_the_session_words_are_a_task_for_the_chosen_agent_and_a_slash_finds_a_command(self):
        import session
        self.asking()
        def play(*lines):
            lines, said, worked = list(lines), [], []
            def ask(prompt):
                said.append(prompt)
                if not lines: raise EOFError
                return lines.pop(0)
            session.run(self.home, ask, said.append, lambda app, job: worked.append((app, job)) or [f"{app} {job} ran"])
            return "\n".join(said), worked
        said, worked = play("/"); self.assertEqual(worked, [])
        for group, typed in (("Work", "/new <words>"), ("Agents", "/dashboard"), ("Decide", "/approve <number>"), ("Control", "/stop"), ("Other", "/quit")): self.assertIn(group, said); self.assertIn(typed, said)
        self.assertIn("example/build ❯ ", said)                                             # the agent that changes files is the one chosen first
        said, _ = play("/dsh"); self.assertIn("example · build", said); self.assertNotIn("Commands like", said)   # found alone, it is run
        said, _ = play("/re"); self.assertIn("Commands like /re", said); self.assertIn("/reject", said); self.assertIn("/report", said); self.assertNotIn("/dashboard", said)
        self.assertIn("No command is like /zzz", play("/zzz")[0])
        said, worked = play("add"); self.assertIn("One word is not a task", said); self.assertEqual((worked, service.asks(self.home)), ([], []))
        said, worked = play("add fixed.txt with one line", "/asks", "/view 1", "/view 9")
        self.assertEqual(worked, [("example", "build")]); self.assertIn("example · build takes it up", said); self.assertIn("example build ran", said)
        self.assertIn("❯ add fixed.txt with one line", said); self.assertIn("Nothing was made of it yet", said); self.assertIn("No asking has that number", said)
        (one,) = service.asks(self.home); self.assertEqual((one["job"], one["text"], one["who"]), ("build", "add fixed.txt with one line", "the-owner"))
        said, worked = play("/agent plan", "how would this be done", "/plan and this too"); self.assertIn("example/plan ❯ ", said); self.assertEqual(worked, [("example", "plan")] * 2)
        self.assertEqual([one["job"] for one in service.asks(self.home)], ["plan", "plan", "build"])
        self.assertIn("No agent 'nobody' takes", play("/agent nobody")[0]); self.assertIn("the spelled-out work", play("/engines")[0]); self.assertIn("/judge <n|id>", play("/judge")[0])
        def busy(app, job): raise state.Busy()
        said = []; lines = ["add another file please"]
        session.run(self.home, lambda prompt: lines.pop(0) if lines else (_ for _ in ()).throw(EOFError()), said.append, busy)
        self.assertIn("kept: a cycle is running", "\n".join(said)); self.assertEqual(len(service.asks(self.home)), 4)
    def test_a_job_that_changes_no_files_can_be_asked_too_and_its_items_are_told_apart_from_another_askings(self):
        self.asking()
        first, second = (service.ask(self.home, "example", "plan", text, "the-owner")["reason"] for text in ("plan a", "plan b"))
        def plans(app, job, brief, inputs): return [{"kind": "item", "content": {"title": "the plan for " + brief.rsplit("\n", 1)[-1]}}] if job == "plan" else []
        self.happened({"plain": plans, "coder": coder})
        made = {one["text"]: [item["content"]["title"] for item in one["items"]] for one in service.asks(self.home)}
        self.assertEqual(made, {"plan a": ["the plan for plan a"], "plan b": ["the plan for plan b"]})
    def test_a_program_asked_as_a_model_looks_and_runs_in_a_copy_of_the_main_branch_that_is_then_removed(self):
        import engines, json
        self.asking(); self.settings('purpose = "plan what the owner asks"\nreads = ["owner"]', 'purpose = "plan what the owner asks"\nreads = ["owner", "files"]')
        (self.app / "kept.txt").write_text("on main\n"); self.commit("a file of the main branch"); (self.app / "kept.txt").write_text("in the checkout, not committed\n")
        script = 'printf %s "$0" > "$1"; pwd > "$2"; echo spoiled > kept.txt; echo more > new.txt; printf \'{"proposals": [{"kind": "item", "content": {"title": "%s"}}]}\' "$(git show HEAD:kept.txt | tr -d "\\n"), run: $(sh -c "echo it ran")"'
        task, where = self.root / "task", self.root / "where"
        script += '; printf %s "$4" > "$3"'; let = self.root / "let"
        program = engines.spoken({"kind": "model", "runs": "local", "command": ["sh", "-c", script, "{task}", str(task), str(where), str(let)], "looks": ["let-run"]}, self.home.data)
        listed = 'command = ["sh"]\nsealed = true\n[engines.coder]'   # what the owner's settings say of the engine: a program, started in a room
        for host, why in ((HOST, "a program that is not sealed"), (HOST.replace("[engines.coder]", listed).replace('tests = "open"\n', ""), "tests the owner hasn't let run here"),
                          (HOST.replace("[engines.coder]", listed).replace('tests = "open"', 'tests = "sealed"'), "tests the owner keeps in a room of their own")):
            with self.subTest(why):   # then it is shown the files as text like any model, and started in no copy
                (self.home.config / "host.toml").write_text(host); task.unlink(missing_ok=True)
                service.ask(self.home, "example", "plan", f"look: {why}", "the-owner"); self.happened({"plain": program, "coder": coder})
                self.assertNotIn("run what you need", task.read_text()); self.assertFalse((self.home.data / "work/example/look-plan").exists()); self.assertEqual(let.read_text(), "")   # and without the words that let it run things
        (self.home.config / "host.toml").write_text(HOST.replace("[engines.coder]", listed))
        service.ask(self.home, "example", "plan", "measure it", "the-owner"); self.happened({"plain": program, "coder": coder})
        asked = [one for one in service.asks(self.home) if one["text"] == "measure it"][0]; self.assertEqual([item["content"]["title"] for item in asked["items"]], ["on main, run: it ran"])   # the main branch's file, and a command run beside it
        self.assertIn("run what you need", task.read_text()); folder = pathlib.Path(where.read_text().strip()); self.assertEqual(let.read_text(), "let-run")   # the words of `looks`, added there only
        self.assertEqual(folder, (self.home.data / "work/example/look-plan").resolve()); self.assertFalse(folder.exists()); self.assertFalse(pathlib.Path(str(folder) + ".log").exists())   # the copy is gone, with what was done to it
        self.assertEqual((self.app / "kept.txt").read_text(), "in the checkout, not committed\n"); self.assertFalse((self.app / "new.txt").exists())
        self.assertEqual(subprocess.run(["git", "-C", str(self.app), "worktree", "list"], capture_output=True, text=True).stdout.count("\n"), 1)
        self.assertEqual(subprocess.run(["git", "-C", str(self.app), "show", "main:kept.txt"], capture_output=True, text=True).stdout, "on main\n")   # and nothing of it reached the main branch
        spoils = engines.spoken({"kind": "model", "runs": "local", "command": ["sh", "-c", 'mkdir -p deep/er && touch deep/er/f && chmod 0 deep/er deep && rm .git; echo \'{"proposals": [{"kind": "item", "content": {"title": "kept all the same"}}]}\'', "{task}"]}, self.home.data)
        for words in ("a copy that can't be removed", "and the next one after it"):   # a copy left unreadable and unknown to git: the answer is kept, the copy removed, and the next asking is not in its way
            service.ask(self.home, "example", "plan", words, "the-owner"); self.happened({"plain": spoils, "coder": coder})
            self.assertEqual([item["content"]["title"] for one in service.asks(self.home) if one["text"] == words for item in one["items"]], ["kept all the same"]); self.assertFalse(folder.exists())
    def test_a_coding_engine_is_asked_twice_at_most_and_never_past_the_days_limit(self):
        self.settings('"echo all good"', '"test ! -f broken.txt"')
        asked = []
        def breaks(app, job, brief, inputs, folder): asked.append(brief); (pathlib.Path(folder) / "broken.txt").write_text("x" * len(asked)); return "all fixed"
        self.assertEqual(self.happened({"plain": analyst, "coder": breaks})["fix"], "made nothing"); self.assertEqual(len(asked), 2)
    def test_a_second_try_is_never_made_past_the_days_limit(self):
        self.settings('"echo all good"', '"test ! -f broken.txt"'); self.settings("[jobs.finder]", "[limits]\ncoding_tasks_a_day = 1\n[jobs.finder]")
        asked = []
        def breaks(app, job, brief, inputs, folder): asked.append(brief); (pathlib.Path(folder) / "broken.txt").write_text("x"); return "all fixed"
        self.assertEqual(self.happened({"plain": analyst, "coder": breaks})["fix"], "made nothing"); self.assertEqual(len(asked), 1)
        self.assertIn("breaks tests", [line.get("result") for line in service.log(self.home, limit=None)])
    def flow(self, engine): return self.happened({"plain": analyst, "coder": engine})
    def test_a_change_to_a_guarded_path_is_refused_whatever_the_engine_says(self):
        def rogue(app, job, brief, inputs, folder):
            (pathlib.Path(folder) / ".nyx/app.toml").write_text("looser"); (pathlib.Path(folder) / "fixed.txt").write_text("x")
            return "I only added fixed.txt"
        self.assertEqual(self.flow(rogue)["fix"], "refused")
        st = self.home.state(); (pr,) = [item for item in st.items("refused")]; st.db.close()
        self.assertIn("changes guarded paths: .nyx/app.toml", pr["reason"]); self.assertEqual(service.inbox(self.home), [])
    def test_an_engine_that_changes_nothing_makes_no_pull_request_and_leaves_no_branch(self):
        self.assertEqual(self.flow(lambda *a: "nothing to do")["fix"], "made nothing"); self.assertEqual(self.branches(), []); self.assertEqual([(one["kind"], one["nothing"]["job"]) for one in service.inbox(self.home)], [("item", "fix")])   # no pull request, and the owner is told that nothing came of it
    def test_a_failing_coding_engine_leaves_no_worktree_behind(self):
        def broken(*a): raise RuntimeError
        self.assertEqual(self.flow(broken)["fix"], "skipped: RuntimeError"); self.assertEqual(self.branches(), [])
        self.assertEqual(len(subprocess.run(["git", "-C", str(self.app), "worktree", "list"], capture_output=True, text=True).stdout.splitlines()), 1)
    def test_a_fix_is_taken_only_from_an_engine_that_finished(self):
        import engines
        def half(app, job, brief, inputs, folder):
            coder(app, job, brief, inputs, folder); raise engines.Failed("the coding engine ended with 1")
        self.assertIn("skipped", self.flow(half)["fix"]); self.assertEqual(self.branches(), []); self.assertEqual(service.inbox(self.home), [])
    def test_an_engine_that_commits_its_own_work_still_gets_a_pull_request(self):
        def committing(app, job, brief, inputs, folder):
            coder(app, job, brief, inputs, folder)
            subprocess.run(["git", "-C", str(folder), "add", "-A"], check=True); subprocess.run(["git", "-C", str(folder), "-c", "user.name=e", "-c", "user.email=e@example.com", "commit", "-qm", "mine"], check=True)
            return "committed"
        self.assertEqual(self.flow(committing)["fix"], "held"); self.assertEqual(service.inbox(self.home)[0]["content"]["paths"], ["fixed.txt"])
    def test_a_coding_task_cut_short_after_its_engine_had_finished_goes_on_without_asking_it_again(self):
        calls, cut, tested = [], [], run.tested
        def engine(*args): calls.append(1); return coder(*args)
        def once(home, application, one, folder=None):
            if folder and not cut: cut.append(1); raise TimeoutError
            return tested(home, application, one, folder)
        run.tested = once
        try: first, second = self.flow(engine)["fix"], self.flow(engine)["fix"]
        finally: run.tested = tested
        self.assertEqual((first, second, len(calls)), ("skipped: TimeoutError", "held", 1))
    def test_a_coding_run_counts_against_the_days_limit_even_when_it_fails(self):
        self.settings("[jobs.finder]", "[limits]\ncoding_tasks_a_day = 1\n[jobs.finder]")
        calls = []
        def broken(*a): calls.append(1); raise RuntimeError
        self.assertEqual(self.flow(broken)["fix"], "skipped: RuntimeError")
        self.assertEqual(self.flow(broken)["fix"], "held: coding tasks a day: 1 of 1"); self.assertEqual(len(calls), 1)
    def test_a_rejected_pull_request_is_no_longer_counted_as_open(self):
        self.settings("[jobs.finder]", "[limits]\nopen_pull_requests = 1\n[jobs.finder]")
        self.flow(coder); (first,) = service.inbox(self.home)
        other = lambda app, job, brief, inputs: [{"kind": "item", "content": {"summary": "a second failure"}}] if job == "finder" else []
        (self.app / "note.txt").write_text("x"); self.commit("next"); self.git("checkout", "-q", "--detach", "origin/main")
        run.cycle(self.home, {"plain": other, "coder": coder})
        second = [item for item in service.inbox(self.home) if item["id"] != first["id"]][0]
        self.assertIn("open pull requests: 1 of 1", second["reason"])
        service.reject(self.home, first["id"], "the-owner"); run.cycle(self.home, {"plain": other, "coder": coder})
        self.assertIn("is on branch", service.item(self.home, second["id"])["reason"])
    def test_a_place_that_gets_free_is_taken_between_two_askings_and_not_after_the_cycle(self):
        self.asking(); self.settings("[jobs.build]", "[limits]\nopen_pull_requests = 1\n[jobs.build]"); self.flow(coder); first = next(one for one in service.inbox(self.home) if one["kind"] == "pull-request")
        other = lambda app, job, brief, inputs: [{"kind": "item", "content": {"summary": "a second failure"}}] if job == "finder" else []
        (self.app / "note.txt").write_text("x"); self.commit("next"); self.git("checkout", "-q", "--detach", "origin/main"); run.cycle(self.home, {"plain": other, "coder": coder})
        second = next(one for one in service.inbox(self.home) if one["kind"] == "pull-request" and one["id"] != first["id"]); self.assertIn("open pull requests: 1 of 1", second["reason"])
        for text in ("plan a", "plan b"): service.ask(self.home, "example", "plan", text, "the-owner")
        seen = []
        def planner(app, job, brief, inputs):
            if job == "plan":
                seen.append(service.item(self.home, second["id"])["reason"])
                if len(seen) == 1: service.reject(self.home, first["id"], "the-owner")
            return []
        run.cycle(self.home, {"plain": planner, "coder": coder})
        self.assertEqual(len(seen), 2); self.assertIn("open pull requests: 1 of 1", seen[0]); self.assertIn("is on branch", seen[1])
    def test_between_two_pieces_of_work_the_code_host_is_asked_only_where_one_waits_for_a_place_and_no_failure_there_is_the_jobs(self):
        self.asking(); self.settings("[jobs.build]", "[limits]\nopen_pull_requests = 1\n[jobs.build]"); self.flow(coder); application = run.applications(self.home)["example"]; st = self.home.state(); self.addCleanup(st.db.close); (first,) = [one for one in st.items(run.HELD) if one["kind"] == "pull-request"]
        with unittest.mock.patch.object(run, "carry", side_effect=subprocess.TimeoutExpired("git", 300)) as carried: run.moved_on(self.home, st, application); carried.assert_called_once()
        with unittest.mock.patch.object(run, "carry") as carried, unittest.mock.patch.object(run, "main_ref", return_value=("origin/main", False)): run.moved_on(self.home, st, application); carried.assert_not_called()   # against a main branch that could not be fetched nothing is judged
        st.set_item(first["id"], run.HELD, "open", "https://code.example/pull/1")   # one is open, and none waits
        with unittest.mock.patch.object(run, "carry") as carried: run.moved_on(self.home, st, application); carried.assert_not_called()
    def test_places_are_looked_at_between_two_tasks_and_after_the_job_that_proposed_and_not_after_one_that_was_held(self):
        self.asking()
        for text in ("add a", "add b"): service.ask(self.home, "example", "build", text, "the-owner")
        seen, tasks = [], []
        def busy(app, job, brief, inputs, folder): tasks.append(job); return coder(app, job, brief, inputs, folder)
        with unittest.mock.patch.object(run, "moved_on", lambda *a: seen.append(list(tasks))): said = {job: what for _, job, what in run.cycle(self.home, {"plain": lambda *a: [], "coder": busy})}
        self.assertEqual(said["build"], "held, held"); self.assertEqual([one for one in seen if one == ["build"]], [["build"]]); self.assertIn(["build", "build"], seen)
        for word, looked in (("held: coding tasks a day: 1 of 1", 0), ("skipped: no engine", 0), ("held", 1)):
            seen.clear()
            with self.subTest(word), unittest.mock.patch.object(run, "moved_on", lambda *a: seen.append(1)), unittest.mock.patch.object(run, "work", lambda home, st, application, job, *a, **k: word if job == "build" else "nothing new"): run.cycle(self.home, {"plain": lambda *a: [], "coder": busy}); self.assertEqual(len(seen), looked)
    def test_a_later_proposal_never_stands_in_the_way_of_an_earlier_one(self):
        self.settings("[jobs.finder]", "[limits]\nopen_pull_requests = 1\n[jobs.finder]")
        self.flow(coder); (first,) = service.inbox(self.home)
        other = lambda app, job, brief, inputs: [{"kind": "item", "content": {"summary": "a second failure"}}] if job == "finder" else []
        (self.app / "note.txt").write_text("x"); self.commit("next"); self.git("checkout", "-q", "--detach", "origin/main")
        for _ in range(3): run.cycle(self.home, {"plain": other, "coder": coder})
        reasons = {item["id"] == first["id"]: item["reason"] for item in service.inbox(self.home)}
        self.assertIn("is on branch", reasons[True]); self.assertIn("open pull requests: 1 of 1", reasons[False])
    def test_a_rejected_proposal_takes_its_branch_with_it(self):
        self.flow(coder); (item,) = service.inbox(self.home); self.assertEqual(self.branches(), [item["content"]["branch"]])
        service.reject(self.home, item["id"], "the-owner"); self.assertEqual(self.branches(), [])
    def test_a_proposal_whose_change_was_merged_is_done(self):
        self.flow(coder); (item,) = service.inbox(self.home)
        self.git("checkout", "-q", "-B", "landing", "origin/main")
        self.git("merge", "-q", "--no-edit", item["content"]["branch"]); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        run.cycle(self.home, {"plain": analyst, "coder": coder})
        self.assertEqual(service.item(self.home, item["id"])["status"], "done"); self.assertIn("in the main branch", service.item(self.home, item["id"])["reason"])
        self.assertEqual(self.branches(), []); self.assertEqual(service.inbox(self.home), [])
    def test_a_yes_to_a_held_item_is_refused_and_not_recorded(self):
        self.flow(coder); (item,) = service.inbox(self.home)
        said = service.approve(self.home, item["id"], item["fingerprint"], "the-owner")
        self.assertEqual(said["result"], "refused"); self.assertIn("a yes changes nothing", said["reason"])
        self.assertNotIn("yes", [line["stage"] for line in service.timeline(self.home, item["id"])])
    def test_a_change_is_not_tested_against_an_application_that_runs_from_other_code(self):
        import socket, time
        with socket.socket() as probe: probe.bind(("127.0.0.1", 0)); port = probe.getsockname()[1]
        self.settings('prepare = []', f'prepare = []\nserve = "exec python3 -m http.server {port} --bind 127.0.0.1"\nready_url = "http://127.0.0.1:{port}/nothing-here"')
        server = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=self.root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(50):
                if run.answers(f"http://127.0.0.1:{port}/nothing-here"): break       # a 404 is an answer: the application is up
                time.sleep(0.1)
            self.assertTrue(run.answers(f"http://127.0.0.1:{port}/nothing-here"))
            self.flow(coder)
        finally: server.kill(); server.wait()
        self.assertIn("not run on this change: the application already runs at", service.inbox(self.home)[0]["content"]["tests"])
    def test_a_command_out_of_time_takes_what_it_started_with_it(self):
        import time
        started = time.time()
        code, output = run.shell("echo begun; sleep 30 & sleep 30", self.root, 0.3)
        self.assertEqual((code, output.strip()), (None, "begun")); self.assertLess(time.time() - started, 10)
    def test_settings_that_cant_work_are_refused(self):
        files = lambda text: {"app.toml": text.encode(), **{f"{kind}/{job}.{ext}": b"x" if ext == "md" else b"" for job in ("notes", "post", "finder", "fix", "Fix") for kind, ext in (("jobs", "md"), ("cases", "toml"))}}
        self.assertIn("lowercase", " ".join(nyx.load(files(APP.replace("[jobs.fix]", "[jobs.Fix]")))[1]))
        self.assertIn("needs build.ready_url", " ".join(nyx.load(files(APP.replace("prepare = []", 'prepare = []\nserve = "run"')))[1]))
        self.assertIn("more than the 6000", " ".join(nyx.load(files(APP) | {"jobs/notes.md": b"x" * 6001})[1])); self.assertEqual(nyx.load(files(APP) | {"jobs/notes.md": b"x" * 6000})[1], [])
    def test_a_long_task_still_reaches_a_coding_engine(self):
        import engines
        engine = engines.coding({"command": ["python3", "-c", "import sys; print(len(sys.argv[1]))", "{task}"]})
        self.assertLess(int(engine("a", "j", "brief", [{"text": "x" * 500000}], self.root)), 40000)
        small = engines.coding({"room": 2000, "command": ["python3", "-c", "import sys; print(len(sys.argv[1]), 'read the files' in sys.argv[1])", "{task}"]})   # an agent with little room is handed less, and told so
        length, told = small("a", "j", "brief", [{"text": "x" * 500000}], self.root).split()
        self.assertLess(int(length), 2100); self.assertEqual(told, "True")
        self.assertLess(int(engines.coding({"room": 10 ** 9, "command": ["python3", "-c", "import sys; print(len(sys.argv[1]))", "{task}"]})("a", "j", "brief", [{"text": "x" * 500000}], self.root)), 40000)   # never more than a command's word can hold
        with self.assertRaises(engines.Failed): engines.coding({"command": ["bash", "-c", "echo not here >&2; exit 2"]})("a", "j", "b", [], self.root)
    def test_a_coding_engine_and_an_applications_commands_are_started_without_this_computers_keys(self):
        import engines
        kept = {"PATH": os.environ["PATH"], "HOME": "/h", "PWD": "/w", "XAUTHORITY": "/h/.Xauthority", "GIT_AUTHOR_NAME": "a", "KEYBOARD": "us", "PATH_INFO": "/"}
        gone = {"SERVICE_API_KEY": "k", "SERVICE_APIKEY": "k", "Some_Token": "t", "DB_PASSWORD": "p", "MYSQL_PWD": "p", "GPG_PASSPHRASE": "p", "HOST_PAT": "p", "ERRORS_DSN": "d",
                "CHAT_WEBHOOK": "w", "SSH_AUTH_SOCK": "/s", "STORE": "postgres://me:pw@localhost/x", "CACHE": "redis://:pw@localhost/0", "REMOTE": "https://word@localhost/o/r"}
        self.assertEqual(engines.plain(environment={**kept, **gone}), kept)
        self.assertEqual(engines.plain(("DB_PASSWORD",), {**kept, **gone}), {**kept, "DB_PASSWORD": "p"})          # what the owner names is handed on
        with unittest.mock.patch.dict(os.environ, {"NYX_TEST_SECRET_KEY": "not-for-engines", "NYX_TEST_PLAIN": "seen"}):
            said = engines.coding({"command": ["bash", "-c", "env"]})("a", "j", "b", [], self.root)
            code, output = run.shell("env", self.root, 10)
            self.assertIn("not-for-engines", engines.coding({"command": ["bash", "-c", "env"], "keeps": ["NYX_TEST_SECRET_KEY"]})("a", "j", "b", [], self.root))
            self.assertIn("not-for-engines", run.shell("env", self.root, 10, ("NYX_TEST_SECRET_KEY",))[1])
        for told in (said, output):
            self.assertIn("NYX_TEST_PLAIN=seen", told); self.assertNotIn("not-for-engines", told)
        host = {"owner": "o", "engines": {}, "applications": {"example": {"keeps": ["A_KEY"]}}}
        self.assertEqual(nyx.host_problems(host), []); self.assertEqual(run.kept(type("H", (), {"host": lambda self: host})(), run.applications(self.home)["example"]), ("A_KEY",))
        self.assertTrue(nyx.host_problems({**host, "applications": {"example": {"keeps": "A_KEY"}}}))
    def worded(self):
        """In a model's place, wording the same failure differently each time, as a model does."""
        n = [0]
        def engine(app, job, brief, inputs):
            if job != "finder" or "result: failed" not in inputs[0]["text"]: return []
            n[0] += 1
            return [{"kind": "item", "content": {"summary": f"wording number {n[0]}", "command": " test -f   fixed.txt" if n[0] % 2 else "test -f fixed.txt"}}]
        return engine
    def again(self, engines, name="more"):
        (self.app / f"{name}.txt").write_text("x"); self.commit(name); self.git("checkout", "-q", "--detach", "origin/main")
        return self.happened(engines)
    def items(self):
        st = self.home.state(); found = [item for item in st.items() if item["kind"] == "item" and item["job"] == "finder"]; st.db.close()
        return found
    def test_a_failure_found_again_is_the_same_item_seen_once_more(self):
        self.settings('reads = ["tests"]', 'reads = ["tests"]\nsame = ["command"]')
        calls = []
        engines = {"plain": self.worded(), "coder": lambda *a: calls.append(1) or coder(*a)}
        self.assertEqual(self.happened(engines)["finder"], "done")
        self.assertEqual(self.again(engines, "a")["finder"], "seen again"); self.assertEqual(self.again(engines, "b")["finder"], "seen again")
        (item,) = self.items()
        self.assertEqual(service.item(self.home, item["id"])["times"], 3); self.assertEqual(item["content"]["summary"], "wording number 1")
        self.assertEqual(len(calls), 1); self.assertEqual(len(service.inbox(self.home)), 1)                       # one fix for one failure
        self.assertIn("seen again", [line.get("result") for line in service.timeline(self.home, item["id"])])
    def test_without_the_fields_that_tell_items_apart_each_wording_is_its_own_item(self):
        engines = {"plain": self.worded()}
        self.happened(engines); self.again(engines)
        self.assertEqual(len(self.items()), 2)
        self.settings('reads = ["tests"]', 'reads = ["tests"]\nsame = ["test_name"]')                           # a field the items don't have
        self.again(engines, "c"); self.assertEqual(len(self.items()), 3)
    def test_a_failure_that_went_away_and_came_back_is_a_new_item(self):
        self.settings('reads = ["tests"]', 'reads = ["tests"]\nsame = ["command"]')
        engines = {"plain": self.worded()}
        self.happened(engines); (first,) = self.items()
        (self.app / "fixed.txt").write_text("x"); self.commit("fixed"); self.git("checkout", "-q", "--detach", "origin/main"); self.happened(engines)
        self.assertTrue(service.item(self.home, first["id"])["over"]); self.assertEqual(len(self.items()), 1)
        (self.app / "fixed.txt").unlink(); self.assertEqual(self.again(engines, "broken-again")["finder"], "done")
        self.assertEqual(len(self.items()), 2); self.assertEqual(service.item(self.home, self.items()[-1]["id"])["times"], 1)
    def test_a_run_that_didnt_finish_says_nothing_about_what_stands(self):
        self.settings('reads = ["tests"]', 'reads = ["tests"]\nsame = ["command"]')
        engines = {"plain": self.worded()}
        self.happened(engines); (first,) = self.items()
        self.settings('prepare = []', 'prepare = ["exit 3"]'); self.git("checkout", "-q", "--detach", "origin/main"); self.happened(engines)   # nothing ran
        self.assertFalse(service.item(self.home, first["id"])["over"])
        self.settings('prepare = ["exit 3"]', 'prepare = []'); self.git("checkout", "-q", "--detach", "origin/main")
        self.assertEqual(self.happened(engines)["finder"], "seen again"); self.assertEqual(len(self.items()), 1)
    def test_a_run_on_another_commit_than_the_main_branchs_says_nothing_about_what_stands(self):
        self.settings('reads = ["tests"]', 'reads = ["tests"]\nsame = ["command"]')
        engines = {"plain": self.worded()}
        self.happened(engines); (first,) = self.items()
        self.git("checkout", "-q", "-b", "elsewhere"); (self.app / "fixed.txt").write_text("x"); self.git("add", "-A"); self.git("commit", "-qm", "fixed here only")
        self.happened(engines); self.assertFalse(service.item(self.home, first["id"])["over"])
    def test_a_failure_first_found_in_shadow_is_handed_on_once_the_job_may(self):
        self.settings('reads = ["tests"]', 'reads = ["tests"]\nsame = ["command"]'); self.settings('makes = ["item", "report"]\nmode = "draft"', 'makes = ["item", "report"]\nmode = "shadow"')
        engines = {"plain": self.worded()}
        self.happened(engines); self.assertEqual(self.items()[0]["status"], "draft")
        self.settings('makes = ["item", "report"]\nmode = "shadow"', 'makes = ["item", "report"]\nmode = "draft"'); self.git("checkout", "-q", "--detach", "origin/main")
        self.happened(engines); (item,) = self.items(); self.assertEqual(item["status"], "done")
    def test_names_that_differ_by_a_sign_or_a_capital_are_two_things(self):
        self.assertNotEqual(run.same({"same": ["test"]}, {"test": "a"}), run.same({"same": ["test"]}, {"test": "a"}, "issue"))   # an item and an issue for one thing: one of each
        job = {"same": ["test"]}
        keys = {run.same(job, {"test": name}) for name in ("test_div[-1]", "test_div[1]", "TestParseURL", "TestParseUrl")}
        self.assertEqual(len(keys), 4); self.assertEqual(run.same(job, {"test": " a  b "}), run.same(job, {"test": "a b"}))
        for nothing in ("", "   ", None, True, ["a"]): self.assertIsNone(run.same(job, {"test": nothing}))
    def test_a_merged_proposal_is_done_though_its_branch_is_gone_or_it_was_squashed(self):
        for how in ("gone", "squashed"):
            with self.subTest(how):
                self.tearDown(); self.setUp()
                said = self.flow(coder); found = service.inbox(self.home); self.assertEqual((said["fix"], len(found)), ("held", 1), [(line.get("job"), line.get("stage"), line.get("result"), line.get("reason")) for line in service.log(self.home, limit=None)])   # what each job said, should it ever be otherwise
                (item,) = found; branch = item["content"]["branch"]
                self.git("checkout", "-q", "-B", "landing", "origin/main")
                if how == "gone": self.git("merge", "-q", "--no-edit", branch)
                else: self.git("merge", "-q", "--squash", branch); self.git("commit", "-qm", "squashed")
                self.git("update-ref", "refs/remotes/origin/main", "HEAD"); self.git("branch", "-q", "-D", branch)
                run.cycle(self.home, {"plain": analyst, "coder": coder})
                self.assertEqual(service.item(self.home, item["id"])["status"], "done")
    def test_a_failure_still_there_after_its_fix_was_rejected_is_worked_on_again(self):
        self.settings('reads = ["tests"]', 'reads = ["tests"]\nsame = ["command"]')
        calls = []
        engines = {"plain": self.worded(), "coder": lambda *a: calls.append(1) or coder(*a)}
        self.happened(engines); (proposal,) = service.inbox(self.home)
        self.again(engines, "a"); self.assertEqual(len(calls), 1)                                   # still open: not worked on twice
        service.reject(self.home, proposal["id"], "the-owner")
        self.again(engines, "b"); self.assertEqual(len(calls), 2); self.assertEqual(len(self.items()), 1); self.assertEqual(len(service.inbox(self.home)), 1)
    def test_same_needs_a_field_and_a_job_that_makes_items(self):
        files = lambda text: {"app.toml": text.encode(), **{f"{kind}/{job}.{ext}": b"x" if ext == "md" else b"" for job in ("notes", "post", "finder", "fix") for kind, ext in (("jobs", "md"), ("cases", "toml"))}}
        self.assertEqual(nyx.load(files(APP.replace('reads = ["tests"]', 'reads = ["tests"]\nsame = ["command"]')))[1], [])
        for wrong in ('reads = ["tests"]\nsame = []', 'reads = ["tests"]\nsame = "command"', 'reads = ["finder"]\nsame = ["command"]'):
            self.assertTrue(nyx.load(files(APP.replace(wrong.split("\n")[0], wrong)))[1], wrong)
    def test_what_a_job_made_from_strangers_text_keeps_that_mark_when_another_job_reads_it(self):
        config = nyx.load(nyx.read_main(self.app, "origin/main"))[0]
        config["sources"] = {"feedback": {"connector": "folder", "location": "f"}}; config["jobs"]["finder"]["reads"] = ["feedback"]
        self.assertEqual(nyx.risks(config["jobs"]["fix"], config), {"U", "P"})
        config["jobs"]["finder"]["reads"] = ["fix"]                                            # a ring of jobs: unknown, so both
        self.assertEqual(nyx.risks(config["jobs"]["fix"], config), {"U", "P"})


if __name__ == "__main__":
    unittest.main()
