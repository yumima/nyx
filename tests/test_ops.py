# SPDX-License-Identifier: AGPL-3.0-only
"""The schedule, the owner's other commands, the session, and looking after Nyx itself."""
import contextlib, datetime, io, json, os, pathlib, shutil, signal, subprocess, sys, tarfile, tempfile, threading, time, tomllib, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import ledger, nyx, ops, run, service, session, state
import test_path
from test_path import APP, ENGINES, UNIT

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
at = lambda *when: datetime.datetime(*when).timestamp()


class Command(unittest.TestCase):
    def test_nyx_becomes_a_command_that_starts_this_nyx_and_no_file_of_another_is_written_over(self):
        with tempfile.TemporaryDirectory() as tmp:
            where, wrong = ops.command(pathlib.Path(tmp) / "bin"); self.assertEqual(wrong, [])
            out = subprocess.run([str(where), "help"], capture_output=True, text=True); self.assertIn("nyx status", out.stdout + out.stderr)
            self.assertEqual(ops.command(pathlib.Path(tmp) / "bin")[1], [])   # its own file is written again
            where.write_text("#!/bin/sh\necho another program\n")
            self.assertIn("not Nyx's own", ops.command(pathlib.Path(tmp) / "bin")[1][0]); self.assertIn("another program", where.read_text())


class Heartbeat(Fixture):
    def test_the_watcher_is_told_the_time_and_the_ledgers_head_and_nothing_else(self):
        sent = []
        self.assertEqual(ops.beat(self.home, lambda *args: sent.append(args)), ""); self.assertEqual(sent, [])   # no watcher named: nothing leaves
        host = self.home.config / "host.toml"; text = host.read_text()
        host.write_text('heartbeat = "https://watch.example.com/nyx"\n' + text)
        self.assertEqual(ops.beat(self.home, lambda *args: sent.append(args)), "")
        (url, body), = sent; self.assertEqual((url, sorted(body), body["head"]), ("https://watch.example.com/nyx", ["at", "cycle", "head"], ledger.head(self.home.ledger)))
        def down(url, body): raise OSError("no route")
        self.assertIn("was not told: no route", ops.beat(self.home, down))
        told, lines = threading.Event(), []
        answers = iter(["", "the watcher was not told: no route", "the watcher was not told: no route", ""])
        def beat(home):
            try: return next(answers)
            except StopIteration: told.set(); return ""
        ops.beating(self.home, lines.append, told, every=0.01, beat=beat).join(5); self.assertTrue(told.is_set())
        self.assertEqual(lines, ["heartbeat: the watcher was not told: no route", "heartbeat: the watcher is told again"])   # beside the loop, and said when it changes
        for wrong in ('"http://watch.example.com"', "7"):
            host.write_text(f"heartbeat = {wrong}\n" + text); self.assertIn("https address of the owner's watcher", nyx.host_problems(tomllib.loads(host.read_text()))[0]); self.assertIsNone(self.home.host())
            self.assertEqual(ops.beat(self.home, lambda *args: sent.append(args)), ""); self.assertEqual(len(sent), 1)


class Schedule(Fixture):
    def test_when_a_job_is_due(self):
        monday_noon = at(2026, 6, 1, 12)
        self.assertTrue(run.due("weekly", None, monday_noon))
        self.assertFalse(run.due("hourly", monday_noon - 3599, monday_noon)); self.assertTrue(run.due("hourly", monday_noon - 3600, monday_noon))
        self.assertFalse(run.due("every_5_minutes", monday_noon - 60, monday_noon))
        self.assertFalse(run.due("nightly", at(2026, 6, 1, 3), monday_noon)); self.assertTrue(run.due("nightly", at(2026, 5, 31, 3), monday_noon))
        self.assertFalse(run.due("nightly", at(2026, 5, 31, 3), at(2026, 6, 1, 1)))       # before the night's hour
        self.assertFalse(run.due("weekly", at(2026, 6, 1, 3), at(2026, 6, 7, 23))); self.assertTrue(run.due("weekly", at(2026, 6, 1, 3), at(2026, 6, 8, 2)))
        self.assertTrue(run.due("on_new", monday_noon, monday_noon))
    def test_a_job_that_missed_many_runs_is_caught_up_once(self):
        calls = []
        engines = {"plain": lambda app, job, *a: calls.append(job) or []}
        start = at(2026, 6, 1, 12)
        run.cycle(self.home, engines, now=start, due_only=True); self.assertEqual(sorted(calls), ["notes", "post"])
        self.assertEqual(run.cycle(self.home, engines, now=start + 60, due_only=True), [])                # not due: not even looked at
        (self.app / "note.txt").write_text("new"); self.commit("new")
        for minutes in (0, 1, 2):                                                                          # ten nights later: once, not ten times
            run.cycle(self.home, engines, now=start + 10 * 86400 + minutes * 60, due_only=True)
        self.assertEqual(calls.count("notes"), 2)
    def test_a_job_that_failed_waits_for_its_next_time(self):
        calls = []
        def failing(app, job, *a): calls.append(job); raise TimeoutError
        start = at(2026, 6, 1, 12)
        for minutes in range(3): run.cycle(self.home, {"plain": failing}, now=start + minutes * 60, due_only=True)
        self.assertEqual(sorted(calls), ["notes", "post"])
        run.cycle(self.home, {"plain": failing}, now=start + 86400, due_only=True); self.assertEqual(calls.count("notes"), 2)
        self.assertFalse(run.due("on_new", start, start + 60, ok=False)); self.assertTrue(run.due("on_new", start, start + run.AGAIN, ok=False))
    def test_a_standing_condition_is_recorded_once_not_each_minute(self):
        lines = lambda **want: [line for line in service.log(self.home, limit=None) if all(line.get(key) == value for key, value in want.items())]
        item = self.waiting()
        service.stop(self.home, "the-owner"); self.yes(item)
        for _ in range(3): run.cycle(self.home, ENGINES)
        self.assertEqual(len(lines(stage="load", result="skipped")), 1); self.assertEqual(len(lines(stage="guard", result="held")), 1)
        service.resume(self.home, "the-owner")
        for _ in range(3): run.cycle(self.home)
        self.assertEqual(len(lines(stage="load", result="running")), 1); self.assertEqual(len(lines(stage="decide", result="skipped")), 2)   # once for each job
        service.stop(self.home, "the-owner"); run.cycle(self.home)
        self.assertEqual(len(lines(stage="load", result="skipped")), 2)                                                                  # it changed, so it is said again
    def test_an_item_held_for_the_same_reason_is_recorded_once(self):
        for n in range(3):
            last = self.waiting(); self.yes(last)
            (self.app / "note.txt").write_text(str(n)); self.commit(f"change {n}")
        for _ in range(3): run.cycle(self.home)
        held = [line for line in service.timeline(self.home, last["id"]) if line.get("result") == "held"]
        self.assertEqual(len(held), 1); self.assertEqual(service.item(self.home, last["id"])["status"], "held")                                                                  # it changed, so it is said again
    def test_a_long_change_is_handed_on_file_by_file_and_never_more_than_the_engine_holds(self):
        for name in "abc": (self.app / f"{name}.txt").write_text(name * 5000 + "\n")
        self.commit("three long files")
        given = []
        def engine(app, job, brief, inputs): given.append(inputs) if job == "notes" else None; return []
        engine.room = 6000
        run.cycle(self.home, {"plain": engine})
        mine = [batch for batch in given if any(one["id"].startswith(("code@", "part@")) for one in batch)]
        self.assertEqual(sorted(one["id"].rsplit("/", 1)[-1] for batch in mine for one in batch if one["id"].startswith("part@")), ["a.txt", "b.txt", "c.txt"])   # every file, none cut off
        self.assertTrue(all(sum(len(one["text"]) for one in batch) <= 6000 + 100 for batch in mine)); self.assertEqual(len(mine), 3)   # the summary and the first file together, then one file each
        self.assertIn("three long files", mine[0][0]["text"])
        given.clear(); run.cycle(self.home, {"plain": engine}); self.assertEqual([b for b in given if any(o["id"].startswith(("code@", "part@")) for o in b)], [])   # seen, once
    def test_an_input_that_was_cut_is_not_a_whole_look_and_a_coding_engine_takes_a_change_as_one_task(self):
        long = [{"id": "a", "text": "x" * 50}, {"id": "b", "text": "y" * 500}]
        cut = [one for batch in run.batches(long, 100) for one in batch]; self.assertIn("cut here", cut[1]["text"]); self.assertLess(len(cut[1]["text"]), 200)
        for name in "ab": (self.app / f"{name}.txt").write_text(name + "\n")
        self.commit("two files"); head = self.git("rev-parse", "HEAD") if hasattr(self, "git") else ""
        st = self.home.state(); application = run.applications(self.home)["example"]
        one = {"id": f"code@{application and run.git(application.path, 'rev-parse', application.ref)}", "commit": run.git(application.path, "rev-parse", application.ref)}
        self.assertEqual(len(run.changes(application, st, "notes", one, by_file=False)), 1); self.assertGreaterEqual(len(run.changes(application, st, "notes", one)), 3); st.db.close()
    def test_a_job_that_verifies_keeps_only_what_stands_a_second_look(self):
        import cases
        def engine(app, job, brief, inputs):
            if inputs[-1]["id"] == "finding":   # the second look: asked to disprove one finding
                self.assertIn("check that finding", brief); self.assertEqual(inputs[0]["id"], "a")
                return [{"kind": "item", "content": {"trace": "read", "stands": "true" in inputs[-1]["text"]}}]
            return [{"kind": "item", "content": {"title": "a true thing"}}, {"kind": "item", "content": {"title": "an invented thing"}}, {"kind": "report", "content": {"text": "said"}}]
        self.assertIs(cases.verifying(engine, {"makes": ["item"]}), engine)                                   # only where the job says so
        twice = cases.verifying(engine, {"makes": ["item"], "verify": True})
        self.assertEqual([one["content"].get("title") or one["kind"] for one in twice("a", "j", "b", [{"id": "a", "text": "t"}])], ["a true thing", "report"]); self.assertEqual(twice.dropped, 1)
        def unsure(app, job, brief, inputs):
            if inputs[-1]["id"] == "finding":
                if "raises" in inputs[-1]["text"]: raise TimeoutError
                return [] if "silent" in inputs[-1]["text"] else [{"kind": "item", "content": {"stands": "true"}}]
            return [{"kind": "item", "content": {"title": name}} for name in ("raises", "silent", "a word that is no yes or no")]
        twice = cases.verifying(unsure, {"makes": ["item"], "verify": True})
        self.assertEqual(len(twice("a", "j", "b", [{"id": "a", "text": "t"}])), 3); self.assertEqual((twice.dropped, twice.unchecked), (0, 3))   # no clear word is not a no
        self.assertLess(twice.room, 9000)
        files = nyx.read_folder(self.app); self.assertIn("[jobs.post]", APP)
        wrong = nyx.load({**files, "app.toml": APP.replace("[jobs.post]", "[jobs.post]\nverify = true").encode()})[1]
        self.assertTrue(any("verify" in problem for problem in wrong), wrong)                                # a job that makes no items has nothing to verify
    def test_a_coding_engine_that_runs_past_its_time_is_stopped_with_everything_it_started(self):
        import engines, unittest.mock
        note = self.home.data / "child"; self.home.data.mkdir(parents=True, exist_ok=True)
        engine = engines.coding({"command": ["sh", "-c", f"sleep 60 & echo $! > {note}; sleep 60"]})
        with unittest.mock.patch.object(engines, "LONGEST_CODING", 0.3), self.assertRaises(engines.Failed) as raised: engine("a", "j", "b", [], self.app)
        self.assertRegex(str(raised.exception), r"stopped after its time, [0-9.]+ minutes")
        time.sleep(0.2); self.assertNotIn("sleep", subprocess.run(["ps", "-o", "command=", "-p", note.read_text().strip()], capture_output=True, text=True).stdout)
        self.assertEqual(engines.coding({"command": ["sh", "-c", "echo did it"]})("a", "j", "b", [], self.app).strip(), "did it")
    def test_what_a_coding_engine_says_is_no_answer_when_it_could_not_all_be_written_and_what_it_left_behind_is_ended(self):
        import engines, unittest.mock
        real = os.read
        def full(fd, size):
            if real(fd, size): raise OSError(28, "No space left on device")
            return b""
        with unittest.mock.patch.object(engines.os, "read", full), self.assertRaises(engines.Failed) as raised:
            engines.coding({"command": ["sh", "-c", "echo the answer"]})("a", "j", "b", [], self.app)
        self.assertIn("could not be written", str(raised.exception))
        note = self.home.data / "left"; self.home.data.mkdir(parents=True, exist_ok=True)
        with unittest.mock.patch.object(engines, "LAST_WORDS", 0.5):   # it ends, and a program it started still holds what it speaks through
            said = engines.coding({"command": ["sh", "-c", f"(sleep 60 2>/dev/null & echo $! > {note}); echo done"]})("a", "j", "b", [], self.app)
        self.assertEqual(said.strip(), "done"); time.sleep(0.3)
        self.assertNotIn("sleep", subprocess.run(["ps", "-o", "command=", "-p", note.read_text().strip()], capture_output=True, text=True).stdout)
        took = self.home.data / "asked"; polite = engines.coding({"command": ["sh", "-c", f"trap 'echo asked > {took}; exit 0' TERM; sleep 60 & wait"]})
        with unittest.mock.patch.object(engines, "LONGEST_CODING", 0.3), self.assertRaises(engines.Failed): polite("a", "j", "b", [], self.app)
        self.assertEqual(took.read_text().strip(), "asked")                                                    # asked to end first, so it can finish what it is writing
    def test_a_model_that_refuses_is_recorded_by_its_code_and_not_its_words(self):
        import engines, http.server, threading
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"])); body = b'{"error": {"message": "the input is longer than the context"}}'
                self.send_response(400); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        server = http.server.HTTPServer(("127.0.0.1", 0), Handler); threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        with self.assertRaises(engines.Failed) as raised: engines.model({"url": f"http://127.0.0.1:{server.server_address[1]}", "model": "m"})("a", "j", "b", [])
        self.assertIn("400", str(raised.exception)); self.assertIn("room", str(raised.exception)); self.assertNotIn("context", str(raised.exception))   # its words stay out of the record
    def test_a_job_that_reads_code_is_shown_what_changed(self):
        given = []
        engines = {"plain": lambda app, job, brief, inputs: given.append("\n".join(one["text"] for one in inputs)) if job == "notes" else None}
        (self.app / "README.md").write_text("what the application is\n"); self.git("add", "-A"); self.git("commit", "-q", "--amend", "-m", "first"); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        run.cycle(self.home, engines)
        self.assertIn("+what the application is", given[0]); self.assertNotIn("purpose", given[0])   # a first commit is shown too, without its .nyx
        (self.app / "CHANGELOG.md").write_text("Export to CSV now works on phones\n"); (self.app / ".nyx/jobs/notes.md").write_text("new instructions\n"); self.commit("export on phones")
        (self.app / "more.txt").write_text("second change\n"); self.commit("another")
        run.cycle(self.home, engines)
        self.assertIn("first", given[0]); self.assertEqual(len(given), 2)
        for text in ("export on phones", "another", "+Export to CSV now works on phones", "+second change"): self.assertIn(text, given[1])
        self.assertNotIn("new instructions", given[1])
    def test_an_engine_is_handed_a_few_inputs_at_a_time_and_what_is_done_stays_done(self):
        feedback = APP + '[sources.feedback]\nconnector = "folder"\nlocation = "feedback"\n[jobs.sort]\nenabled = true\npurpose = "sort"\nreads = ["feedback"]\nmakes = ["item"]\nmode = "draft"\nschedule = "on_new"\n'
        (self.app / ".nyx/app.toml").write_text(feedback); (self.app / ".nyx/jobs/sort.md").write_text("x"); (self.app / ".nyx/cases/sort.toml").write_text(""); self.commit("feedback")
        folder = self.home.files("example") / "feedback"; folder.mkdir(parents=True)
        for n in range(25): (folder / f"{n:02}.txt").write_text(f"report {n}")
        sizes = []
        def engine(app, job, brief, inputs):
            if job != "sort": return []
            sizes.append(len(inputs))
            if len(sizes) == 2: raise TimeoutError
            return [{"kind": "item", "content": {"summary": one["text"]}} for one in inputs]
        run.cycle(self.home, {"plain": engine}); self.assertEqual(sizes, [10, 10])
        run.cycle(self.home, {"plain": engine}); self.assertEqual(sizes, [10, 10, 10, 5])
        self.assertEqual(service.status(self.home)["items"]["done"], 25)
    def test_a_customers_words_are_emptied_after_ninety_days_and_what_waits_is_kept(self):
        feedback = APP + '[sources.feedback]\nconnector = "folder"\nlocation = "feedback"\n[jobs.sort]\nenabled = true\npurpose = "sort"\nreads = ["feedback"]\nmakes = ["item", "outbox"]\nmode = "approve"\nschedule = "on_new"\n'
        (self.app / ".nyx/app.toml").write_text(feedback); (self.app / ".nyx/jobs/sort.md").write_text("x"); (self.app / ".nyx/cases/sort.toml").write_text(""); self.commit("feedback")
        folder = self.home.files("example") / "feedback"; folder.mkdir(parents=True); (folder / "1.txt").write_text("my name is Sam")
        made = lambda app, job, *a: [{"kind": "item", "content": {"summary": "Sam wrote"}}, {"kind": "outbox", "content": {"text": "to Sam"}}] if job == "sort" else []
        run.cycle(self.home, {"plain": made})
        run.cycle(self.home, {}, now=time.time() + 89 * 86400)
        self.assertIn("Sam", json.dumps(service.item(self.home, state.action_id("example", "sort", "item", {"summary": "Sam wrote"}))["content"]))
        run.cycle(self.home, {}, now=time.time() + 91 * 86400)
        st = self.home.state(); kept = {item["status"]: item["content"] for item in st.items()}; steps = st.db.execute("select count(*) from steps").fetchone()[0]; st.db.close()
        self.assertEqual(kept, {"done": {"forgotten": True}, "waiting": {"text": "to Sam"}}); self.assertEqual(steps, 0)


class Commands(Fixture):
    def test_an_edit_voids_the_yes_given_before(self):
        item = self.waiting()
        service.stop(self.home, "the-owner"); self.assertEqual(self.yes(item)["result"], "held"); service.resume(self.home, "the-owner")
        st = self.home.state(); st.set_item(item["id"], "waiting", ""); st.db.close()
        self.assertEqual(service.edit(self.home, item["id"], {"text": "better words"}, "the-owner")["result"], "waiting")
        run.cycle(self.home, ENGINES); self.assertEqual(self.sent(), [])                # the old yes doesn't carry the new content
        self.assertEqual(self.yes(item)["result"], "refused")                           # nor does the old fingerprint
        self.assertEqual(self.yes(service.item(self.home, item["id"]))["result"], "done")
        self.assertEqual(self.sent()[0]["content"]["text"], "better words")
    def test_a_jobs_record_is_counted_from_what_people_said_and_never_from_silence(self):
        item = self.waiting()
        note = next(one for one in service.recent(self.home) if one["job"] == "notes")
        record = lambda job: service.records(self.home)[("example", job)]
        self.assertEqual((record("notes")["right"], record("notes")["unjudged"]), (0, 1))                    # made, and no one said anything: not right, not wrong
        self.assertEqual((record("post")["open"], record("post")["right"]), (1, 0))
        for who, verdict in (("a-stranger", "wrong"), ("", "wrong"), ("the-owner", "perfect")):               # only a named person judges, and only in the two words
            self.assertEqual(service.judge(self.home, note["id"], verdict, "", who)["result"], "refused")
        self.assertEqual(service.judge(self.home, "no-such-id", "wrong", "", "the-owner")["result"], "refused")
        self.assertEqual(record("notes")["wrong"], 0)
        said = service.judge(self.home, note["id"], "wrong", "the file says no such thing", "the-owner")
        self.assertEqual(said["result"], "wrong"); self.assertIn("1 wrong", said["reason"])
        self.assertEqual((record("notes")["wrong"], record("notes")["unjudged"]), (1, 0))
        shown = service.item(self.home, note["id"]); self.assertEqual(shown["status"], note["status"])      # nothing happens to the item
        self.assertEqual(shown["verdict"], {"verdict": "wrong", "who": "the-owner", "why": "the file says no such thing"})
        last = service.timeline(self.home, note["id"])[-1]; self.assertEqual((last["stage"], last["result"], last["by"]), ("verdict", "wrong", "the-owner")); self.assertNotIn("reason", last)
        service.judge(self.home, note["id"], "right", "", "the-owner")                                        # a person's latest word stands
        self.assertEqual((record("notes")["right"], record("notes")["wrong"]), (1, 0))
        self.assertEqual(self.yes(item)["result"], "done"); self.assertEqual((record("post")["right"], record("post")["open"]), (1, 0))   # a person's yes was their word on it
        service.judge(self.home, item["id"], "wrong", "it went out, and was a mistake", "the-owner"); self.assertEqual((record("post")["right"], record("post")["wrong"]), (0, 1))
        self.assertTrue(any("post: 1 wrong" in line for line in service.report_lines(self.home)))
    def test_a_jobs_record_is_also_read_for_its_present_instructions_alone(self):
        self.waiting()
        note = next(one for one in service.recent(self.home) if one["job"] == "notes")
        service.judge(self.home, note["id"], "wrong", "", "the-owner")
        box = lambda: service.detail(self.home, "example", "job/notes")
        self.assertEqual((box()["record"]["wrong"], box()["present"]["wrong"]), (1, 1))
        (self.app / ".nyx" / "jobs" / "notes.md").write_text("what to do, said better\n"); self.commit("new instructions")
        self.assertEqual((box()["record"]["wrong"], box()["present"]), (1, {}))                                 # the whole record stands; on the new instructions nothing is judged yet
        self.assertIn("nothing judged yet", service.said(box()["present"]))
    def test_a_reason_given_with_a_verdict_is_a_lesson_only_once_the_owner_says_so(self):
        heard = []
        engines = {"plain": lambda app, job, brief, inputs: heard.append((job, brief)) or ENGINES["plain"](app, job, brief, inputs)}
        again = lambda name: ((self.app / f"{name}.txt").write_text(name), self.commit(name), heard.clear(), run.cycle(self.home, engines), dict(heard))[-1]
        box = lambda: service.detail(self.home, "example", "job/notes")
        run.cycle(self.home, engines)
        note = next(one for one in service.recent(self.home) if one["job"] == "notes")
        service.judge(self.home, note["id"], "wrong", "", "the-owner")                                          # a verdict without a reason proposes nothing
        self.assertEqual(service.lessons(self.home), [])
        said = service.judge(self.home, note["id"], "wrong", "one commit is not\n news", "the-owner")
        self.assertIn(f"nyx lesson {note['id'][:8]} tell", said["reason"])
        self.assertEqual(service.judge(self.home, note["id"], "wrong", "a stranger's lesson", "a-stranger")["result"], "refused")
        self.assertEqual([(one["state"], one["text"], one["tested"]) for one in service.lessons(self.home)], [("proposed", "one commit is not news", "")])
        self.assertIn("too few to say", service.said({"right": 1, "wrong": 1})); self.assertNotIn("too few", service.said({"right": 3, "wrong": 2})); self.assertNotIn("too few", service.said({}))
        self.assertNotIn("one commit is not news", again("b")["notes"])                                         # proposed: the job is told nothing yet
        mark = box()["present"]
        for who, word in (("a-stranger", "tell"), ("", "tell"), ("the-owner", "always")):                       # only the owner, and only the two words
            self.assertEqual(service.lesson(self.home, note["id"][:8], word, who)["result"], "refused")
        self.assertEqual(service.lesson(self.home, "no-such", "tell", "the-owner")["result"], "refused")
        said = service.lesson(self.home, note["id"][:8], "tell", "the-owner"); self.assertEqual(said["result"], "told"); self.assertIn("On its cases: not tested", said["reason"])
        last = service.log(self.home, limit=None)[-1]; self.assertEqual((last["stage"], last["result"], last["by"]), ("lesson", "told", "the-owner"))
        told = again("c")
        self.assertIn("- wrong: one commit is not news\n", told["notes"]); self.assertNotIn("stranger", told["notes"])
        self.assertNotIn("one commit is not news", told["post"])                                                # another job's lesson is not this job's
        self.assertEqual((box()["record"]["wrong"], box()["present"].get("wrong", 0)), (1, 0))                  # with a lesson it is told something new: the count on that starts again
        st = self.home.state(); application = run.applications(self.home)["example"]
        host = lambda runs: {"engines": {"plain": {"kind": "model", "runs": runs}}}
        self.assertIn("one commit is not news", run.told(st, application, "notes", host("local"), "plain"))
        for elsewhere in (host("outside"), {"engines": {}}, None):                                              # it goes to no engine outside this computer, nor to one Nyx can't place
            self.assertEqual(run.told(st, application, "notes", elsewhere, "plain"), "")
        st.db.close()
        self.assertEqual(service.lesson(self.home, note["id"][:8], "retire", "the-owner")["result"], "retired")
        self.assertNotIn("one commit is not news", again("d")["notes"])
        service.lesson(self.home, note["id"][:8], "tell", "the-owner")
        (self.app / ".nyx" / "jobs" / "notes.md").write_text("what to do, said better\n")
        self.assertNotIn("one commit is not news", again("e")["notes"])                                         # given for instructions it no longer has: expired
        self.assertEqual(service.lessons(self.home)[0]["state"], "expired")
        self.assertEqual(run.standing({"written": "w", "at": 0, "status": "told"}, "w"), "expired")             # and one that grew old
    def test_a_model_studies_what_came_back_and_its_lesson_is_told_only_after_a_clear_win_and_the_owners_yes(self):
        (self.app / ".nyx" / "cases").mkdir(exist_ok=True)
        (self.app / ".nyx" / "cases" / "notes.toml").write_text("".join(f'[[case]]\ninput = "change number {n}"\nmakes = 1\ncontains = ["short"]\n\n' for n in range(6)))
        self.commit("cases for notes")
        asked = []
        def studied(lesson):
            def engine(app, job, brief, inputs):
                if brief == service.KINDS_ASKED: return [{"kind": "item", "content": {"kinds": [{"name": "notes too long", "changes": [one["id"] for one in inputs[1:]]}]}}]
                if brief == service.STUDY:
                    asked.append(inputs); return [{"kind": "item", "content": {"text": lesson}}] if lesson else []
                if inputs[0]["id"].startswith("case-"): return [{"kind": "item", "content": {"text": "a short note" if "keep every note short" in brief.lower() else "a long note"}}]
                return [{"kind": "item", "content": {"text": f"long note {n} about " + inputs[0]["id"]}} for n in range(3)]
            return {"plain": engine}
        study = lambda lesson, **more: service.study(self.home, "example", "notes", studied(lesson), **more)
        self.assertEqual(study("Keep every note short."), ["no fault that returns: 0 of its changes have a reason or a finding, and it takes 3"]); self.assertEqual(asked, [])
        run.cycle(self.home, studied(""))
        for note in [one for one in service.recent(self.home, most=50) if one["job"] == "notes"][:3]: service.judge(self.home, note["id"], "wrong", "far too long, write to me", "the-owner")
        self.assertEqual(study("write to someone@" + "example.org when unsure")[1:], ["no lesson proposed: what it wrote holds an email address"])
        self.assertEqual(([one["id"] for one in asked[-1][:2]], [one["text"] for one in asked[-1][1:]]), (["instructions", "fault"], ["notes too long"] + ["wrong: far too long, write to me"] * 3))   # it is shown the instructions, the fault and each change that had it with what was said of it
        self.assertIn("longer than 400 letters", study("x" * 401)[1]); self.assertIn("found nothing general", study("")[1])
        came, _, weak = study("Use plain words."); self.assertIn("came back in 3 changes: notes too long (", came)                                                                     # proposed, and no better on the cases: it waits, and can't be told
        self.assertIn("on its cases: not better", weak); self.assertIn("it is not told without a clear win", weak)
        advice = lambda: {one["text"]: one for one in service.lessons(self.home) if one["verdict"] == "advice"}
        refused = service.lesson(self.home, advice()["Use plain words."]["source"], "tell", "the-owner")
        self.assertEqual(refused["result"], run.REFUSED); self.assertIn("only after a clear win", refused["reason"])
        won = study("Keep every note short.")[-1]
        self.assertIn("on its cases: better", won); source = advice()["Keep every note short."]["source"]; self.assertIn(f"nyx lesson {source} tell", won)
        self.assertEqual(advice()["Keep every note short."]["state"], "proposed")                               # a clear win tells it to no one: the owner does
        self.assertEqual(service.lesson(self.home, source, "tell", "a-stranger")["result"], run.REFUSED)
        self.assertEqual(service.lesson(self.home, source, "tell", "the-owner")["result"], "told")
        st = self.home.state(); self.assertIn("- advice: Keep every note short.", run.told(st, run.applications(self.home)["example"], "notes", self.home.host(), "plain")); st.db.close()
        again = study("")                                                                                       # the other lane: what it is told already, held against the job without it
        self.assertEqual(len(again), 4); self.assertIn("no reviewed change was counted yet", again[0]); self.assertIn(f"told {source[:8]}: the job does no better without it", again[-1])
        self.assertEqual(service.study(self.home, "example", "notes", studied("Another."), unasked=True), [])  # studied within the week: not again unasked
        self.assertIn("study", {line["stage"] for line in service.log(self.home, limit=None)})
        self.assertEqual(service.lesson(self.home, source, "retire", "the-owner")["result"], "retired")         # taken away and told again: its clear win still stands with it
        self.assertEqual(service.lesson(self.home, source, "tell", "the-owner")["result"], "told")
        self.assertIn("has it already", study("Keep every note short.")[2])
        service.stop(self.home, "the-owner"); self.assertEqual(study("While stopped."), ["skipped: " + service.status(self.home)["stop"]]); service.resume(self.home, "the-owner")
        (self.home.config / "host.toml").write_text('owner = "the-owner"\n[engines.plain]\nkind = "model"\nruns = "outside"\nmonthly_cap = 5\n')
        self.assertTrue(all(line.startswith("skipped") for line in study("Elsewhere.")))                        # what people said of the work goes to no engine outside this computer
    def test_a_jobs_record_is_kept_for_each_thing_it_was_told_and_an_earlier_one_that_did_better_is_named(self):
        def many(app, job, brief, inputs): return [{"kind": "item", "content": {"text": f"finding {n} {len(brief)}"}} for n in range(5)] if job == "notes" else []
        box = lambda: service.detail(self.home, "example", "job/notes")
        notes = lambda: [one for one in service.recent(self.home, most=50) if one["job"] == "notes"]
        run.cycle(self.home, {"plain": many})
        for one in notes(): service.judge(self.home, one["id"], "right", "", "the-owner")
        (first,) = box()["versions"]; self.assertEqual((first["present"], first["record"]["right"], first["runs"], first["failed"]), (True, 5, 1, 0)); self.assertIsNone(box()["better"])
        (self.app / ".nyx" / "jobs" / "notes.md").write_text("what to do, said worse\n"); self.commit("new instructions"); run.cycle(self.home, {"plain": many})
        fresh = [one for one in notes() if service.item(self.home, one["id"]).get("verdict") is None]
        for one in fresh[:4]: service.judge(self.home, one["id"], "wrong", "", "the-owner")
        self.assertIsNone(box()["better"])                                                                      # four judged on the new one: too few to tell
        service.judge(self.home, fresh[4]["id"], "wrong", "", "the-owner")
        now, before = box()["versions"]; self.assertEqual((now["present"], now["record"]["wrong"], before["present"], before["record"]["right"]), (True, 5, False, 5))
        self.assertEqual(box()["better"]["mark"], before["mark"]); import ui; self.assertIn("did better by people", ui.boxed(box() | {"problem": "", "state": "idle", "last": ""}))
        st = self.home.state(); st.run_ended("example", "notes", True, 1, now["mark"], True); st.run_ended("example", "notes", False, 1, now["mark"]); st.db.close()
        self.assertEqual((box()["versions"][0]["nothing"], box()["versions"][0]["failed"]), (1, 1))             # runs that made nothing or failed are counted with it
    def test_a_job_whose_record_turns_bad_is_put_in_shadow_and_only_the_owner_lifts_it(self):
        def many(app, job, brief, inputs): return [{"kind": "item", "content": {"text": f"finding {n}"}} for n in range(5)] if job == "notes" else []
        run.cycle(self.home, {"plain": many})
        notes = [one for one in service.recent(self.home, most=50) if one["job"] == "notes"]; self.assertEqual(len(notes), 5)
        mode = lambda: {one["job"]: one["mode"] for one in service.jobs(self.home)}["notes"]
        for one in notes[:4]: service.judge(self.home, one["id"], "wrong", "", "the-owner")
        (self.app / "a.txt").write_text("a"); self.commit("a"); run.cycle(self.home, {"plain": many}); self.assertEqual(mode(), "draft")   # four judged: too few to say
        service.judge(self.home, notes[4]["id"], "right", "", "the-owner")
        run.cycle(self.home, {"plain": many}, now=time.time() + 5, due_only=True); self.assertEqual(mode(), "shadow")   # four wrong of five: at once, though the job is not due
        line = [line for line in service.log(self.home, limit=None) if line.get("stage") == "demote"][-1]
        self.assertEqual((line["result"], line["by"]), ("shadow", "nyx")); self.assertIn("4 of the last 5", line["reason"])
        self.assertEqual(service.restore(self.home, "example", "notes", "a-stranger")["result"], "refused"); self.assertEqual(mode(), "shadow")
        self.assertEqual(service.restore(self.home, "example", "notes", "the-owner")["result"], "restored")
        st = self.home.state(); st.set_item(notes[0]["id"], "rejected", "touched again"); st.db.close()   # an old thing touched again is still an old thing
        (self.app / "c.txt").write_text("c"); self.commit("c"); run.cycle(self.home, {"plain": many}); self.assertEqual(mode(), "draft")   # a fresh start: the old verdicts no longer count
    def test_what_a_person_rejected_counts_against_the_job(self):
        item = self.waiting()
        self.assertEqual(service.reject(self.home, item["id"], "the-owner")["result"], "rejected")
        counts = service.records(self.home)[("example", "post")]
        self.assertEqual((counts["wrong"], counts["right"], counts["open"]), (1, 0, 0))
    def test_only_named_people_edit_and_only_what_waits(self):
        item = self.waiting()
        self.assertEqual(service.edit(self.home, item["id"], {"text": "x"}, "a-stranger")["result"], "refused")
        self.assertEqual(service.edit(self.home, item["id"], "words", "the-owner")["result"], "refused")
        self.yes(item); self.assertEqual(service.edit(self.home, item["id"], {"text": "x"}, "the-owner")["result"], "refused")
    def test_an_effect_is_taken_back_once_and_only_by_named_people(self):
        item = self.waiting(); self.yes(item)
        self.assertEqual(service.undo(self.home, item["id"], "a-stranger")["result"], "refused"); self.assertEqual(len(self.sent()), 1)
        self.assertEqual(service.undo(self.home, item["id"], "the-owner")["result"], "undone"); self.assertEqual(self.sent(), [])
        self.assertEqual(service.undo(self.home, item["id"], "the-owner")["result"], "refused")
        self.assertEqual(service.item(self.home, item["id"])["status"], "undone"); self.assertEqual(ledger.verify(self.home.ledger), [])
    def test_a_demotion_tightens_at_once_and_only_restore_lifts_it(self):
        item = self.waiting()
        self.assertEqual(service.demote(self.home, "example", "post", "shadow", "it posted something wrong", "the-owner")["result"], "demoted")
        self.assertEqual(self.yes(item)["result"], "draft"); self.assertEqual(self.sent(), [])   # shadow: it only shows what it would do
        service.demote(self.home, "example", "post", "approve", "", "the-owner")           # a looser mode changes nothing
        st = self.home.state(); self.assertEqual(st.demoted("example"), {"post": "shadow"}); st.db.close()
        self.assertEqual(service.demote(self.home, "example", "nothing", "shadow", "", "the-owner")["result"], "refused")
        self.assertEqual(service.demote(self.home, "example", "post", "auto", "", "the-owner")["result"], "refused")
        service.restore(self.home, "example", "post", "the-owner")
        st = self.home.state(); self.assertEqual(st.demoted("example"), {}); st.db.close()
    def test_a_yes_for_later_outlasts_a_demotion(self):
        item, later = self.waiting(), time.time() + 7200; id = item["id"]
        stands = lambda: service.item(self.home, id)["status"]
        look = lambda: run.cycle(self.home, {"plain": lambda *given: []})
        self.assertEqual(service.approve(self.home, id, item["fingerprint"], "the-owner", later)["result"], "held")
        for mode, words in (("draft", "drafts:"), ("shadow", "in shadow")):
            with self.subTest(mode=mode):
                service.demote(self.home, "example", "post", mode, "", "the-owner"); look(); look(); self.assertEqual((stands(), self.sent()), ("held", []))
                self.assertEqual(len([line for line in service.log(self.home, limit=None) if line.get("stage") == "guard" and line.get("item") == id and words in line["reason"]]), 1)   # two looks, one line
                self.assertEqual([one["id"] for one in service.inbox(self.home)], [id]); self.assertEqual(service.drafts(self.home), [])
        service.stop(self.home, "the-owner"); look(); service.resume(self.home, "the-owner"); look(); self.assertEqual(stands(), "held")
        with unittest.mock.patch.object(time, "time", lambda real=time.time: real() + 7300): look(); self.assertEqual((stands(), self.sent()), ("held", []))   # its time passes, and it is not sent
        service.restore(self.home, "example", "post", "the-owner"); look(); self.assertEqual((stands(), self.sent()), ("held", []))
        self.assertIn("approved for", service.item(self.home, id)["reason"])
        with unittest.mock.patch.object(time, "time", lambda real=time.time: real() + 7300): look(); look()
        self.assertEqual((stands(), len(self.sent())), ("done", 1))
    def test_a_yes_to_another_way_out_is_asked_for_again_after_a_demotion(self):
        item = self.waiting(); service.approve(self.home, item["id"], item["fingerprint"], "the-owner", time.time() + 7200)
        service.demote(self.home, "example", "post", "draft", "", "the-owner")
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text().replace("Drafted with AI, approved by a person.", "Drafted with AI.")); self.commit("another line")
        look = lambda: run.cycle(self.home, {"plain": lambda *given: []})
        look(); self.assertEqual(service.item(self.home, item["id"])["status"], "held")
        service.restore(self.home, "example", "post", "the-owner"); look()
        self.assertEqual((service.item(self.home, item["id"])["status"], self.sent()), ("waiting", []))
    def test_what_has_no_yes_is_a_draft_once_its_job_is_demoted(self):
        item = self.waiting(); st = self.home.state(); st.set_item(item["id"], "held", "stopped"); st.db.close()
        service.demote(self.home, "example", "post", "shadow", "", "the-owner"); run.cycle(self.home, {"plain": lambda *given: []})
        self.assertEqual(service.item(self.home, item["id"])["status"], "draft")
    def test_restore_is_for_named_people_and_real_jobs(self):
        service.demote(self.home, "example", "post", "shadow", "", "the-owner")
        for who, job in (("a-stranger", "post"), ("", "post"), (None, "post"), ("the-owner", "nothing")):
            self.assertEqual(service.restore(self.home, "example", job, who)["result"], "refused")
        self.assertEqual(service.restore(self.home, "nothing", "post", "the-owner")["result"], "refused")
        st = self.home.state(); self.assertEqual(st.demoted("example"), {"post": "shadow"}); st.db.close()
    @unittest.skipUnless(test_path.seal.available() and test_path.keys_work(), "needs a way to seal and a key store")
    def test_an_undo_that_couldnt_start_leaves_the_effect_as_it_is(self):
        test_path.Path.own_connector(self, 'import json, sys\nask = json.load(sys.stdin)\nprint(json.dumps({"done": True, "ref": "post/1", "undo": {"n": 1}}))')
        test_path.keys.put(self.home, "example", "post_key", "v")
        item = self.waiting(); self.assertEqual(self.yes(item)["result"], "done")
        test_path.keys.drop(self.home, "example", "post_key")
        self.assertEqual(service.undo(self.home, item["id"], "the-owner")["result"], "held"); self.assertEqual(service.item(self.home, item["id"])["status"], "done")
        test_path.keys.put(self.home, "example", "post_key", "v")
        self.assertEqual(service.undo(self.home, item["id"], "the-owner")["result"], "undone")
    @unittest.skipUnless(test_path.seal.available(), "this computer can't seal a program, and says that first")
    def test_a_location_that_is_not_an_address_holds_the_effect(self):
        test_path.Path.own_connector(self, "", secret=False)
        (self.app / ".nyx/app.toml").write_text((self.app / ".nyx/app.toml").read_text().replace('location = "outbox.jsonl"', 'location = "https://api.example.com:port/v1"')); self.commit("odd")
        answer = self.yes(self.waiting())
        self.assertEqual(answer["result"], "held"); self.assertIn("not an address", answer["reason"])
    def test_the_report_counts_what_happened_and_never_calls_skipped_done(self):
        self.yes(self.waiting()); run.cycle(self.home)
        text = "\n".join(service.report_lines(self.home))
        self.assertIn("Ledger: verified", text); self.assertIn("example · post: 1 act done", text); self.assertIn("decide skipped", text)
        self.assertIn("Nothing was recorded", "\n".join(service.report_lines(run.Home(self.root / "c2", self.root / "d2"))))
    def test_the_report_says_what_was_sent_and_what_it_brought_and_unknown_is_not_nothing(self):
        import connectors
        first = self.waiting(); self.yes(first); now = time.time()
        self.assertIn(f"example · outbox · {time.strftime('%b %d')} · {self.outbox}#{first['id']}: what it brought is not known", service.report_lines(self.home))
        asked = []
        def figures(where, output, hows): asked.append(hows); return [{"replies": 2, "boosts": 1}] * len(hows)
        with unittest.mock.patch.object(connectors, "LOCAL", ()), unittest.mock.patch.object(connectors, "figures", figures):
            for _ in range(2): run.cycle(self.home, ENGINES, now=now)   # the same moment twice: a minute later may be another day
        self.assertEqual(asked, [[{"id": first["id"]}]])   # asked once a day, by what undoing the effect needs
        self.assertIn(f"example · outbox · {time.strftime('%b %d')} · {self.outbox}#{first['id']}: 1 boosts, 2 replies, as of {time.strftime('%b %d')}", service.report_lines(self.home))
        self.assertEqual([(line["count"], line["unknown"]) for line in service.log(self.home, limit=None) if line.get("stage") == "measure"], [(1, 0)])
        with unittest.mock.patch.object(connectors, "LOCAL", ()), unittest.mock.patch.object(connectors, "figures", lambda where, output, hows: [None] * len(hows)):
            run.cycle(self.home, ENGINES, now=now + 86400)
        self.assertEqual([line["result"] for line in service.log(self.home, limit=None) if line.get("stage") == "measure"], ["done", "unknown"])
        self.assertIn("2 replies", "\n".join(service.report_lines(self.home)))   # what was known stays; a day without an answer takes nothing away
        self.assertNotIn("What was sent", "\n".join(service.report_lines(run.Home(self.root / "c2", self.root / "d2"))))
    def test_the_loop_gives_each_application_a_program_of_its_own_and_ends_them_when_it_ends(self):
        class Program:
            def __init__(self, name): self.name, self.over, self.told = name, None, []
            def poll(self): return self.over
            def terminate(self): self.told.append("terminate"); self.over = -15
            def wait(self, timeout): self.told.append("wait")
        started, advice, goals, asked, places, minutes = [], [], [], [], [], []
        def start(name, *words): one = Program(name); {(): started, ("suggest", "--due"): advice, ("suggest", "--goals"): goals, ("run", "--asked"): asked, ("run", "--places"): places}[words].append(one); return one
        def sleep(seconds):
            minutes.append(seconds)
            if len(minutes) == 2: started[0].over = 0                 # its work is done: the next minute it is started again
            if len(minutes) == 4: raise KeyboardInterrupt
        other = self.root / "another"; shutil.copytree(self.app, other); (other / ".nyx/app.toml").write_text((other / ".nyx/app.toml").read_text().replace('name = "example"', 'name = "another"'))
        for told in (["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qam", "another"], ["update-ref", "refs/remotes/origin/main", "HEAD"]): subprocess.run(["git", "-C", str(other), *told], check=True)
        (self.home.config / "apps").write_text(f"{self.app}\n{other}\n")
        with self.assertRaises(KeyboardInterrupt): ops.loop(self.home, print, start=start, sleep=sleep)
        self.assertEqual([one.name for one in started], ["example", "another", "example"])   # one at work is left to it: no second program for it
        self.assertEqual([(one.name, one.told) for one in advice], [("example", ["terminate", "wait"]), ("another", ["terminate", "wait"])])   # advice is asked for beside it: neither waits for the other
        self.assertEqual([(one.name, one.told) for one in goals], [(one.name, one.told) for one in advice])   # a goal is checked beside both, and holds up neither
        self.assertEqual([(one.name, one.told) for one in asked], [(one.name, one.told) for one in advice])   # and what a person asked waits for none of them
        self.assertEqual([(one.name, one.told) for one in places], [(one.name, one.told) for one in advice])   # nor does a finished change that waits for a place
        self.assertEqual([one.told for one in started], [[], ["terminate", "wait"], ["terminate", "wait"]])   # however the loop ends, what it started ends with it
    def test_one_applications_due_jobs_are_done_by_a_program_of_their_own(self):
        os.environ["NYX_CONFIG"], os.environ["NYX_DATA"] = str(self.home.config), str(self.home.data)
        def command(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out): code = nyx.main(list(args))
            return code, out.getvalue()
        try:
            code, said = command("run", "--due", "example"); self.assertEqual(code, 0); self.assertIn("example", said); self.assertIn("notes", said)
            self.assertEqual(command("run", "--due", "example"), (0, ""))                      # nothing is due a minute later
            with state.working(self.home.data, "example"): code, said = command("run", "--due", "example")
            self.assertEqual(code, 3); self.assertIn("held", said)                             # another cycle is working on it: left to it, and said
            self.assertEqual(command("run", "--due", "nothing"), (0, ""))
        finally:
            del os.environ["NYX_CONFIG"], os.environ["NYX_DATA"]
    def test_a_goal_is_checked_by_a_program_of_its_own_and_nothing_that_waits_stands_behind_it(self):
        import decide, goal
        for words, ran in (("--due", ["decide"]), ("--goals", ["goal"])):
            looked = []
            with unittest.mock.patch.object(decide, "look", lambda *_: looked.append("decide") or []), unittest.mock.patch.object(goal, "look", lambda *_: looked.append("goal") or []), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), unittest.mock.patch.object(signal, "signal", lambda *_: None): self.assertEqual(nyx.main(["suggest", words, "example"]), 0)
            self.assertEqual(looked, ran)
    def test_in_the_session_a_yes_can_name_a_time(self):
        self.waiting(); said = []
        def play(*lines):
            lines = list(lines)
            def ask(prompt):
                said.append(prompt)
                if not lines: raise EOFError
                return lines.pop(0)
            session.run(self.home, ask, said.append)
        play("/approve 1 next tuesday"); self.assertIn("is not a time", "\n".join(said)); self.assertNotIn("Approve this exact content", "\n".join(said))   # nothing was asked, and nothing approved
        later = datetime.datetime.now() + datetime.timedelta(days=2)
        play(f"a 1 {later:%Y-%m-%d %H:%M}", "y")
        self.assertIn(f"to be carried out at {later:%Y-%m-%d %H:%M}? [y/N]", "\n".join(said)); self.assertIn(f"held: approved for {later:%Y-%m-%d %H:%M}", "\n".join(said)); self.assertEqual(self.sent(), [])
    def test_the_session_shows_content_before_a_yes_and_takes_one_item_at_a_time(self):
        item = self.waiting()
        def play(*lines):
            lines, said = list(lines), []
            def ask(prompt):
                said.append(prompt)
                if not lines: raise EOFError
                return lines.pop(0)
            session.run(self.home, ask, said.append)
            return "\n".join(said)
        self.assertIn("1 waiting", play())
        with state.lock(self.home.data): self.assertIn("held: the record is in use", play("a 1", "y"))
        self.assertEqual(self.sent(), []); self.assertIn("no item that was carried out", play("u 12345678"))
        self.assertIn("No item has that number", play("a 7")); self.assertIn("a <number>", play("a all")); self.assertEqual(self.sent(), [])
        said = play("a 1", "n"); self.assertIn("Not approved", said); self.assertEqual(self.sent(), [])
        said = play("a 1", "y")
        self.assertLess(said.index(item["content"]["text"]), said.index("Approve this exact content?")); self.assertIn("done: carried out", said)
        self.assertEqual(len(self.sent()), 1); self.assertIn("Nothing waits for you", play(""))
    def test_the_new_plain_commands(self):
        def command(*args, typed=""):
            out, stdin = io.StringIO(), sys.stdin
            sys.stdin = io.StringIO(typed)
            try:
                with contextlib.redirect_stdout(out): code = nyx.main(list(args))
            finally: sys.stdin = stdin
            return code, out.getvalue()
        item = self.waiting()
        os.environ["NYX_CONFIG"], os.environ["NYX_DATA"] = str(self.home.config), str(self.home.data)
        try:
            self.assertEqual(command("edit", item["id"][:8], "text", "new words")[0], 3)
            changed = service.item(self.home, item["id"]); self.assertEqual(changed["content"]["text"], "new words")
            self.assertEqual(command("approve", item["id"][:8], "--content", changed["fingerprint"])[0], 0)
            self.assertEqual(command("undo", item["id"][:8])[0], 0); self.assertEqual(self.sent(), [])
            self.assertEqual(command("demote", "example", "post", "draft", "too", "eager")[0], 0); self.assertEqual(command("restore", "example", "post")[0], 0)
            self.assertIn("undo undone", command("report")[1]); self.assertEqual(command("report", "0")[0], 2)
            self.assertEqual(command("key", "set", "example", "../x", typed="v\n")[0], 4); self.assertEqual(command("key", "set", "example", "social", typed="\n")[0], 4)
            class Over(Exception): pass
            sleep = time.sleep
            def ends(seconds):   # the loop's own minute; the heartbeat beside it, and what waits for a program to end, sleep as ever
                if seconds == 60 and threading.current_thread() is threading.main_thread(): raise Over
                sleep(seconds)
            time.sleep = ends
            try:
                with state.lock(self.home.data), self.assertRaises(Over): command("run")     # the loop takes no lock itself; only the test ends it, and it ends the program it started
            finally: time.sleep = sleep
            self.assertEqual(command("init")[0], 0); self.assertEqual(command("add", str(self.root / "nothing"))[0], 1)
        finally:
            del os.environ["NYX_CONFIG"], os.environ["NYX_DATA"]


class Upkeep(Fixture):
    def test_init_writes_settings_once_and_never_over_the_owners(self):
        home = run.Home(self.root / "new/config", self.root / "new/data")
        self.assertEqual(ops.init(home, "")[1], ["name the owner's account: nyx init <account>"]); self.assertFalse((home.config / "host.toml").exists())
        wrote, wrong = ops.init(home, "the-owner")
        self.assertEqual(([path.name for path in wrote], wrong), (["host.toml", "apps"], [])); self.assertEqual(home.host(), {"owner": "the-owner"}); self.assertEqual(home.config.stat().st_mode & 0o077, 0)
        self.assertEqual(sorted(path.name for path in home.config.iterdir()), ["apps", "host.toml"])
        self.assertEqual(ops.init(home, "someone-else"), ([], [])); self.assertEqual(home.host()["owner"], "the-owner")
    def test_add_lists_only_a_usable_application_and_only_once(self):
        home = run.Home(self.root / "new/config", self.root / "new/data")
        self.assertIsNone(ops.add(home, self.root / "nothing")[0]); self.assertFalse((home.config / "apps").exists())
        self.git("remote", "add", "origin", "https://example.com/owner/example.git")
        for _ in range(2): self.assertEqual(ops.add(home, self.app)[0]["name"], "example")
        self.assertEqual((home.config / "apps").read_text(), f"{self.app}\n")
    def copy(self):
        self.yes(self.waiting())
        return self.root / "copy.tgz", ops.backup(self.home, self.root / "copy.tgz")
    def test_a_copy_comes_back_onto_an_empty_computer_with_its_ledger_checked(self):
        copy, head = self.copy()
        self.assertEqual(copy.stat().st_mode & 0o077, 0)
        self.assertEqual(sorted(tarfile.open(copy).getnames()), ["config/apps", "config/host.toml", "data/ledger.jsonl", "data/state.db"])   # no keys
        self.assertIn("already holds a record", ops.recover(self.home, copy, head)[0])
        new = run.Home(self.root / "new/config", self.root / "new/data")
        self.assertEqual(ops.recover(new, copy, head), [])
        self.assertEqual(ledger.verify(new.ledger, [head]), []); self.assertEqual(service.status(new)["items"]["done"], 2)
    def test_the_owners_notes_are_in_a_copy_and_come_back_with_it(self):
        self.home.notes_file.write_text("answer in plain words\n")
        copy, head = self.copy()
        self.assertIn("config/notes.md", tarfile.open(copy).getnames())
        new = run.Home(self.root / "new/config", self.root / "new/data")
        self.assertEqual(ops.recover(new, copy, head), []); self.assertEqual(new.notes_file.read_text(), "answer in plain words\n")
    def test_a_copy_whose_ledger_doesnt_match_is_refused_and_nothing_is_written(self):
        copy, head = self.copy()
        new = run.Home(self.root / "new/config", self.root / "new/data")
        self.assertIn("no longer in the ledger", ops.recover(new, copy, "f" * 64)[0])
        lines = self.home.ledger.read_text().splitlines()
        for name, text in (("cut", "\n".join(lines[:-1]) + "\n"), ("edited", "\n".join(lines).replace('"by": "the-owner"', '"by": "someone"') + "\n")):
            self.home.ledger.write_text(text)
            other = self.root / f"{name}.tgz"
            with unittest.mock.patch.object(ledger, "verify", lambda *a: []): ops.backup(self.home, other)   # none that doesn't hold is made otherwise
            self.assertTrue(ops.recover(new, other, head), name)
        with tarfile.open(self.root / "odd.tgz", "w:gz") as tar: tar.add(self.app / "CHANGELOG.md" if (self.app / "CHANGELOG.md").exists() else self.home.config / "apps", "../../escape")
        self.assertIn("never does", ops.recover(new, self.root / "odd.tgz")[0]); self.assertIn("can't be read", ops.recover(new, self.root / "none.tgz")[0])
        self.assertFalse(new.data.exists()); self.assertFalse(new.config.exists())
    def test_tests_that_take_too_long_end_with_every_program_they_started(self):
        tree = self.root / "slow"; (tree / "tests").mkdir(parents=True)
        (tree / "tests/__main__.py").write_text("import pathlib, subprocess, sys, time\nchild = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\npathlib.Path('child').write_text(str(child.pid))\ntime.sleep(60)\n")
        with self.assertRaises(subprocess.TimeoutExpired): ops.tested(tree, longest=3)
        child = int((tree / "child").read_text())
        def ended():
            done = subprocess.run(["ps", "-o", "stat=", "-p", str(child)], capture_output=True, text=True); return done.returncode != 0 or done.stdout.strip().startswith("Z")
        for _ in range(100):
            if ended(): break
            time.sleep(0.1)
        self.assertTrue(ended())
    def test_an_update_switches_only_to_a_version_whose_own_tests_pass(self):
        repo = self.root / "nyx-copy"; (repo / "tests").mkdir(parents=True); (repo / "tests/__main__.py").write_text('import unittest\nunittest.main(None, None, ["", "discover", "tests"])\n')
        def git(*args): subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)
        def version(tag, body):
            (repo / "tests/test_x.py").write_text(f"import unittest\nclass T(unittest.TestCase):\n    def test_x(self): {body}\n"); git("add", "-A"); git("commit", "-qm", tag); git("tag", tag)
        said = []; update = lambda: ops.update(repo, self.home, said.append)
        patched = unittest.mock.patch.object(ops, "loop_file", lambda: self.root / "no.service"); patched.start(); self.addCleanup(patched.stop)   # never the service of the account that runs this test
        git("init", "-q", "-b", "main"); version("v0.1.9", "pass")
        what, ok = update(); self.assertFalse(ok); self.assertIn("can't be asked for", what)   # nowhere to ask is not "already at the newest"
        far = self.root / "far"; subprocess.run(["git", "init", "-q", "--bare", str(far)], check=True, capture_output=True); git("remote", "add", "upstream", str(far))
        self.assertEqual(update(), ("already at v0.1.9", True))
        version("v0.1.10", "self.fail()"); git("tag", "v9"); git("tag", "v9.0.0-rc1"); git("checkout", "-q", "--detach", "v0.1.9")   # numbers, not letters; a tag of another form is no version
        self.assertEqual(update(), ("v0.1.10 fails its own tests: test_x; nothing was updated", False)); self.assertEqual(said, ["v0.1.10 is newer than v0.1.9: running its own tests, a few minutes. Ctrl-C stops them, and nothing is changed"])
        self.assertIn("self): pass", (repo / "tests/test_x.py").read_text())
        git("checkout", "-q", "main"); (repo / "nyx.py").write_text("import json, sys\nprint(json.dumps({'host': [], 'applications': [], 'next': []}) if 'check' in sys.argv else 'your record is moved')\n"); version("v0.2.0", "pass"); git("checkout", "-q", "--detach", "v0.1.9")
        self.assertEqual(update(), ("now at v0.2.0\nyour record is moved", True))   # by the new version itself
        git("commit", "-q", "--allow-empty", "-m", "ahead"); self.assertEqual(update(), ("this copy is newer than v0.2.0, the newest version; nothing was updated", True))
        self.home.data.mkdir(parents=True, exist_ok=True); (self.home.data / "restart").write_text("x")
        with unittest.mock.patch.object(ops, "restarted", lambda home, script, windows=True: (["the service was restarted and runs it"], True)): self.assertTrue(update()[0].endswith("\nthe service was restarted and runs it"))
        (self.home.data / "restart").unlink()
        git("push", "-q", "upstream", "--tags"); git("tag", "nightly", "v0.1.9"); subprocess.run(["git", "-C", str(far), "tag", "nightly", "v0.2.0"], check=True)
        self.assertEqual(update(), ("this copy is newer than v0.2.0, the newest version; nothing was updated", True))   # a tag that moved and is no version is no reason to stay behind
        git("remote", "set-url", "upstream", str(self.root / "gone"))
        what, ok = update(); self.assertFalse(ok); self.assertTrue(what.startswith("the newest version can't be asked for: fatal: "), what); self.assertTrue(what.endswith("; nothing was updated"))
        for name in "abcd": (repo / f"{name}.txt").write_text("mine")
        self.assertEqual(update(), ("this copy has changes of its own (a.txt, b.txt, c.txt and 1 more); nothing was updated", False))
    def test_a_version_of_four_numbers_is_seen_and_comes_after_the_one_it_adds_to(self):
        repo, far = self.root / "nyx-copy", self.root / "far"; repo.mkdir()
        def git(*args): subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)
        patched = unittest.mock.patch.object(ops, "loop_file", lambda: self.root / "no.service"); patched.start(); self.addCleanup(patched.stop)
        git("init", "-q", "-b", "main"); subprocess.run(["git", "init", "-q", "--bare", str(far)], check=True, capture_output=True); git("remote", "add", "origin", str(far))
        def newest(*tags):
            for tag in tags: git("commit", "-q", "--allow-empty", "-m", tag); git("tag", tag)
            return ops.update(repo, self.home, lambda line: None)[0]
        self.assertEqual(newest("v0.1.8"), "already at v0.1.8"); self.assertEqual(newest("v0.1.8.1"), "already at v0.1.8.1")
        self.assertEqual(newest("v0.1.8.10"), "already at v0.1.8.10"); self.assertEqual(newest("v0.1.9"), "already at v0.1.9")
        self.assertIn("newer than v0.1.9", newest("v0.2.0.0.1", "v0.2"))   # five numbers, or two, are no version
        said = []; git("checkout", "-q", "--detach", "v0.1.8"); git("tag", "-d", "v0.1.9")
        with unittest.mock.patch.object(ops, "tested", lambda *given, **named: (1, "")): what, ok = ops.update(repo, self.home, said.append)
        self.assertFalse(ok); self.assertIn("v0.1.8.10 is newer than v0.1.8: ", said[0]); self.assertTrue(what.startswith("v0.1.8.10 "), what)
    def test_an_update_says_what_the_new_version_refuses_in_the_settings(self):
        script = pathlib.Path(nyx.__file__).resolve(); said = lambda script=script: ops.refused_settings(self.home, script); host = self.home.config / "host.toml"
        host.write_text('owner = "the-owner"\n'); self.assertEqual(said(), [])
        host.write_text('owner = "the-owner"\nheartbeat = "https://me:word' + chr(64) + 'watch.example/ping"\n'); lines = said(); self.assertIn("this version refuses something in your settings", lines[0]); self.assertEqual(lines[1:], ["  host.toml: heartbeat must be the https address of the owner's watcher, with no sign-in in it"])
        with unittest.mock.patch.object(ops, "restarted", lambda home, script: (["the service was restarted and runs it"], True)): self.assertEqual(ops.moved(script.parent, self.home), ("\n".join(["the service was restarted and runs it", *lines]), True))
        fake = self.root / "says.py"; fake.write_text("import json\nprint(json.dumps({'host': [], 'applications': [{'name': 'shop', 'path': '/x', 'problems': ['no jobs'], 'refused': ['fix: it is not strong']}]}))\n")
        self.assertEqual(said(fake)[1:], ["  shop: no jobs", "  shop: fix: it is not strong"])
        fake.write_text("import json, os\nprint(json.dumps({'host': [os.environ['NYX_CONFIG'], os.environ['NYX_DATA']], 'applications': []}))\n"); near = type("Near", (), {"config": pathlib.Path(os.path.relpath(self.home.config)), "data": pathlib.Path(os.path.relpath(self.home.data))})
        self.assertEqual(ops.refused_settings(near, fake)[1:], [f"  host.toml: {self.home.config.resolve()}", f"  host.toml: {self.home.data.resolve()}"])
        self.assertEqual(said(self.root / "none.py"), ["whether your settings fit this version could not be checked: nyx check says it"])
    def test_a_service_of_an_earlier_version_is_noticed_where_the_newest_is_here_already(self):
        import unittest.mock
        repo = pathlib.Path(nyx.__file__).resolve().parent; script, asked = repo / "nyx.py", []
        def answers(*words, wait=60):
            words = list(map(str, words)); asked.append(" ".join(words))
            return (0, "active\n" if "is-active" in words else "origin\n" if words[-1] == "remote" else "v9.9.9\n" if "tag" in words else "", "")
        with unittest.mock.patch.object(ops, "asked", answers), unittest.mock.patch.object(ops, "SETTLE", 0), unittest.mock.patch("desktop.elsewhere", lambda: ""), unittest.mock.patch.object(ops, "is_the_services", lambda home: True), unittest.mock.patch.object(ops, "MAC", False), unittest.mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.root / "xdg")}):
            unit = ops.loop_file(); unit.parent.mkdir(parents=True); unit.write_text(UNIT.format(python="python3", nyx=script))
            said, ok = ops.update(repo, self.home); self.assertTrue(ok); self.assertEqual(said, "already at v9.9.9\nthe service was restarted and runs it")
            asked.clear()
            with ops.marked(self.home, "loop"): self.assertEqual(ops.update(repo, self.home), ("already at v9.9.9", True))   # a loop with its mark is of a version whose updates note what they owe
            self.assertNotIn("systemctl --user restart nyx.service", asked)
            asked.clear(); said, ok = ops.moved(repo, self.home); self.assertTrue(ok); self.assertEqual(said, "the service was restarted and runs it")
            self.assertFalse(any(one.startswith("git") for one in asked))   # whatever state the copy is in, the loop is not left on the earlier version
    def test_after_an_update_the_loop_and_the_window_are_not_left_on_the_earlier_version(self):
        import desktop, unittest.mock, state as state_module
        script, asked, state = self.root / "nyx.py", [], "active\n"
        def answers(*words, wait=60):
            asked.append(" ".join(map(str, words)))
            return (0, state, "") if "is-active" in words else (0, "", "")
        with unittest.mock.patch.object(ops, "asked", answers), unittest.mock.patch.object(ops, "SETTLE", 0), unittest.mock.patch("desktop.elsewhere", lambda: ""), unittest.mock.patch.object(ops, "is_the_services", lambda home: True), unittest.mock.patch.object(ops, "MAC", False), unittest.mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.root / "xdg")}):
            self.assertEqual(ops.restarted(self.home, script), ([], True)); self.assertEqual(asked, [])   # no service: nothing is asked
            unit = ops.loop_file(); unit.parent.mkdir(parents=True); unit.write_text("[Service]\nExecStart=python3 /opt/other/nyx.py run\n")
            self.assertEqual(ops.restarted(self.home, script), ([], True)); self.assertEqual(asked, [])   # another Nyx's service is left alone
            unit.write_text(UNIT.format(python="python3", nyx=script))
            self.assertEqual(ops.restarted(self.home, script), (["the service was restarted and runs it"], True)); self.assertIn("systemctl --user restart nyx.service", asked); self.assertFalse((self.home.data / "restart").exists())
            asked.clear()
            with unittest.mock.patch.object(service, "doing", lambda home: [{"app": "example", "job": "notes", "since": 0.0}]):
                lines, ok = ops.restarted(self.home, script)
            self.assertTrue(ok); self.assertIn("a job is at work (example · notes)", lines[0]); self.assertIn("systemctl --user restart nyx.service", lines[0]); self.assertEqual(asked, ["systemctl --user is-active nyx.service"])
            with state_module.working(self.home.data, "example"): self.assertIn("a cycle is at work", ops.restarted(self.home, script)[0][0])   # one that carries out a yes is not cut off
            with unittest.mock.patch.object(ops, "is_the_services", lambda home: False): self.assertIn("another home", ops.restarted(self.home, script)[0][0])
            self.assertNotIn("systemctl --user restart nyx.service", asked); self.assertTrue((self.home.data / "restart").exists())   # owed: the next update makes it
            with unittest.mock.patch.object(ops, "loop_state", side_effect=["on", "starting"]):
                lines, ok = ops.restarted(self.home, script); self.assertFalse(ok); self.assertIn("is not running", lines[0])
            broken = self.root / "x.plist"; broken.write_text("<?xml version='1.0'?><plist><dict>"); self.assertIsNone(ops.starts(broken, script))
            unit.write_text("[Service]\nExecStart=/opt/bin/nyx run\n"); self.assertIn("can't be told", ops.restarted(self.home, script)[0][0]); unit.write_text(UNIT.format(python="python3", nyx=script))
            state = ""; self.assertIn("is not known", ops.restarted(self.home, script)[0][0]); self.assertTrue((self.home.data / "restart").exists())   # nor forgotten
            state = "inactive\n"; self.assertEqual(ops.restarted(self.home, script), ([], True)); self.assertFalse((self.home.data / "restart").exists())
            seen = []; desktop.run(self.home, loop=False, show=lambda url, folder, shown: seen.append(ops.restarted(self.home, script)[0]))
            self.assertIn("close it and open it again", seen[0][0]); self.assertFalse(desktop.opened(self.home))


if __name__ == "__main__":
    unittest.main()
