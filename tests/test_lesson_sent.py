# SPDX-License-Identifier: AGPL-3.0-only
"""An engine outside this computer that the owner names is told the lessons they had told, and no other is: each asking by the settings of that moment, and noted in the ledger before it."""
import contextlib, io, json, os, pathlib, re, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import cases, engines, ledger, nyx, run, service
import test_flow, test_staff
from test_reviewed_before import CRITIC, FINDING, found

WORDS = "say what was wrong before"
FAR = '[engines.{}]\nkind = "{}"\nruns = "outside"\nmonthly_cap = 50\n{}'
NEAR = 'owner = "the-owner"\n[engines.plain]\nkind = "model"\nruns = "local"\n'
CODERS = FAR.format("coder", "coding", 'command = ["true"]\n') + FAR.format("master", "coding", 'command = ["true"]\n')
TABLE = '[applications.example]\ntests = "open"\nspare = {fix = "master"}\nengines = {fix = "coder"}\n'
DATA = "\n[data]\ncode_may_leave = true\nbusiness_data_may_leave = true\n"


def naming(*names): return f"lessons = {list(names)}\n".replace("'", '"')


class LessonSent(test_staff.Fixture):
    def setUp(self):
        super().setUp(); self.given = {"plain": [], "coder": [], "master": [], "wise": []}
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text() + DATA); self.commit("it may leave")
    def host(self, *names, text=NEAR + CODERS + TABLE): (self.home.config / "host.toml").write_text(text + naming(*names))
    def lesson(self, source="first", text=WORDS, marks="", verdict="wrong", job="fix", made=True, origin=None, status="told"):
        """A lesson of this job, learned from an item with these marks."""
        application, st = run.applications(self.home)["example"], self.home.state()
        if made: st.add_item(source, "example", job, "item", {"title": source}, marks); st.set_item(source, run.REJECTED, "judged")
        st.lesson_proposed(source, "example", job, verdict, text, "the-owner", run.instructed(application, job))
        if origin is not None: st.note(source, "from", origin); st.note(source, "held", False)
        if status: st.lesson_decided(source, status, "the-owner")
        st.db.close()
    def hand(self, name, *does):
        """In a coding engine's place: it keeps what it is told, and does by turn what is given, each with the folder; without, it makes the change."""
        def engine(app, job, brief, inputs, folder):
            self.given[name].append(brief); turn = len(self.given[name]) - 1
            if turn < len(does): return does[turn](pathlib.Path(folder))
            (pathlib.Path(folder) / "fixed.txt").write_text(f"{name} {turn}\n"); return "done"
        return engine
    def go(self, coder=(), plain=test_flow.analyst, **more): return self.happened({"plain": plain, "coder": self.hand("coder", *coder), "master": self.hand("master"), **more})
    def lines(self): return [(one["engine"], one["reason"], one["count"]) for one in service.log(self.home, limit=None) if one.get("stage") == "lessons"]
    def heard(self, name, words=WORDS): return [words in brief for brief in self.given[name]]
    def nothing(self, folder): return "nothing to do"

    def test_the_one_that_is_named_is_told_and_the_ledger_says_so_without_the_words(self):
        for names, told in ((("coder",), (True, False)), (("coder", "master"), (True, True)), (("master",), (False, True))):
            with self.subTest(names):
                self.setUp(); self.host(*names); self.lesson(); self.go([self.nothing]); self.assertEqual((self.heard("coder"), self.heard("master")), ([told[0]], [told[1]]))
                self.assertEqual(self.lines(), [(name, "first", 1) for name in names]); self.assertNotIn(WORDS, self.home.ledger.read_text()); self.assertEqual(ledger.verify(self.home.ledger), [])
    def test_the_log_in_the_terminal_shows_the_ids_and_not_the_words(self):
        self.host("coder"); self.lesson(); self.go([self.nothing]); out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): nyx.main(["log"])
        (line,) = [line for line in out.getvalue().splitlines() if re.search(r" lesson +sent ", line)]   # the log shows six letters of a stage
        self.assertTrue(line.endswith("  first"), line); self.assertNotIn(WORDS, out.getvalue())
    def test_without_a_name_no_one_outside_is_told(self):
        for text in ("", naming()):
            with self.subTest(text):
                self.setUp(); (self.home.config / "host.toml").write_text(NEAR + CODERS + TABLE + text); self.lesson(); self.go([self.nothing])
                self.assertEqual((self.heard("coder"), self.heard("master"), self.lines()), ([False], [False], []))
    def test_what_must_stay_is_never_told(self):
        self.host("coder"); self.home.notes_file.write_text("NEVER the owner's note\n"); self.lesson("good"); self.lesson("fair", "ask first", verdict="advice", origin=["good"])
        self.lesson("waits", "NEVER waits", status=None); self.lesson("retired", "NEVER retired", status="retired"); self.lesson("other", "NEVER another job's", job="finder")
        held = {"strangers": "strangers' words", "private": "private data", "gone": "not known", "advice": "not known", "mixed": "strangers' words", "address": "an email address"}
        self.lesson("strangers", "NEVER strangers", "U"); self.lesson("private", "NEVER private", "P"); self.lesson("gone", "NEVER gone", made=False)
        self.lesson("advice", "NEVER advice", verdict="advice", made=False); self.lesson("mixed", "NEVER mixed", verdict="advice", made=False, origin=["good", "strangers"]); self.lesson("address", "NEVER write to someone@" + "example.org")
        self.go(); (brief,) = self.given["coder"]; self.assertIn(WORDS, brief); self.assertIn("ask first", brief); self.assertNotIn("NEVER", brief); self.assertEqual(self.lines(), [("coder", "fair, good", 2)])
        stays = {one["source"]: one["stays"] for one in service.lessons(self.home)}
        for source, why in held.items(): self.assertIn(why, stays[source], source)
        self.assertEqual((stays["good"], stays["fair"]), ("", ""))
    def test_an_application_made_private_keeps_what_was_learned_while_it_was_public(self):
        self.host("coder"); self.lesson(); settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('visibility = "public"', 'visibility = "private"')); self.commit("private now")
        self.go(); self.assertEqual((self.heard("coder"), self.lines()), ([False], [])); (said,) = service.lessons(self.home); self.assertIn("not known to be public", said["stays"]); self.assertEqual(said["reaches"], [])
    def test_what_changed_after_the_plan_holds_at_the_asking(self):
        for name, text in {"taken back": NEAR + CODERS + TABLE + naming("master"), "not readable": "owner = ", "gone": None, "another command": NEAR + CODERS.replace('["true"]', '["true", "--more"]', 1) + TABLE + naming("coder")}.items():
            with self.subTest(name):
                self.setUp(); self.host("coder"); self.lesson(); path = self.home.config / "host.toml"
                def plans(app, job, brief, inputs):
                    if job == "finder": path.unlink() if text is None else path.write_text(text)
                    return test_flow.analyst(app, job, brief, inputs)
                self.go(plain=plans); self.assertEqual((self.heard("coder"), self.lines()), ([False], []))
    def test_each_try_goes_by_the_settings_of_its_own_moment(self):
        self.settings('"echo all good"', '"test ! -f broken.txt"')
        def breaks(folder): (folder / "fixed.txt").write_text("x\n"); (folder / "broken.txt").write_text("x\n"); return "broke it"
        def mends(folder): (folder / "broken.txt").unlink(); return "mended it"
        def breaks_and_unnamed(folder): self.host(); return breaks(folder)
        for first, told in ((breaks, [True, True]), (breaks_and_unnamed, [True, False])):
            with self.subTest(told):
                self.setUp(); self.settings('"echo all good"', '"test ! -f broken.txt"'); self.host("coder"); self.lesson(); self.go([first, mends])
                self.assertEqual(self.heard("coder"), told); self.assertEqual(len(self.lines()), sum(told))
    def test_a_review_and_a_revision_go_by_the_engine_that_is_asked_then(self):
        wise = FAR.format("wise", "model", "strong = true\n")
        for names in (("coder",), ("wise",), ("master", "wise")):
            with self.subTest(names):
                self.setUp(); settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('reads = ["finder"]\nmakes = ["pull-request"]\n', 'reads = ["finder"]\nmakes = ["pull-request"]\nreviewed_by = "critic"\n') + CRITIC)
                (self.app / ".nyx/jobs/critic.md").write_text("look closely\n"); (self.app / ".nyx/cases/critic.toml").write_text(""); self.commit("a critic")
                self.host(*names, text=NEAR + CODERS + wise + TABLE); self.lesson(); self.lesson("second", "look twice", job="critic")
                def reads(app, job, brief, inputs): self.given["wise"].append(brief); return found(FINDING)
                self.go(wise=reads); self.assertEqual([len(self.given[name]) for name in ("coder", "master", "wise")], [nyx.REVISIONS, 1, nyx.REVISIONS + 1])   # the last revision is the one behind's
                for name, words in (("coder", WORDS), ("master", WORDS), ("wise", "look twice")): self.assertEqual(set(self.heard(name, words)), {name in names}, name)
                self.assertEqual(sorted(self.lines()), sorted((name, "second" if name == "wise" else "first", 1) for name in names for _ in self.given[name]))
                self.assertNotIn(WORDS, "".join(self.given["wise"]))
    def test_what_is_said_of_a_reviewing_job_is_what_is_sent(self):
        """No job has an engine of its own: the first in the list makes the change, and the second reads it."""
        both = 'owner = "the-owner"\n' + FAR.format("one", "model", "strong = true\n") + FAR.format("two", "model", "strong = true\n")
        for names, told in ((("two",), True), (("one",), False), ((), False)):
            with self.subTest(names):
                self.setUp(); settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('reads = ["finder"]\nmakes = ["pull-request"]\n', 'reads = ["finder"]\nmakes = ["pull-request"]\nreviewed_by = "critic"\n') + CRITIC)
                (self.app / ".nyx/jobs/critic.md").write_text("look closely\n"); (self.app / ".nyx/cases/critic.toml").write_text(""); self.commit("a critic")
                self.host(*names, text=both + "[applications.example]\n"); self.lesson(job="critic"); given = []
                def one(app, job, brief, inputs): return []
                def two(app, job, brief, inputs): given.append(brief); return found()
                one.ask = lambda *any, **more: "{}"   # a model that can change files by Nyx's own hand
                ready, application, st = {"one": one, "two": two}, run.applications(self.home)["example"], self.home.state(); self.addCleanup(st.db.close)
                with unittest.mock.patch.object(service.engines, "available", return_value=ready): (said,) = service.lessons(self.home, st=st)
                outcome = {"commit": run.git(application.path, "rev-parse", application.ref), "checked": "", "ran": ""}
                findings, _, why, _ = run.asked_to_review(self.home, st, application, "fix", {"id": "t", "text": "a task"}, outcome, ready, self.home.host(), "one")
                self.assertEqual((findings, len(given)), ([], 1), why); self.assertEqual((WORDS in given[0], self.lines()), (told, [("two", "first", 1)] if told else []))
                self.assertEqual((said["engine"], said["readers"], "two" in said["reaches"]), ("one", ["two"], told))
    def test_under_a_stop_nothing_is_asked_and_nothing_said_to_be_sent(self):
        self.host("coder"); self.lesson()
        def stops(app, job, brief, inputs): service.stop(self.home, "the-owner"); return test_flow.analyst(app, job, brief, inputs)
        self.go(plain=stops); self.go(); self.assertEqual((self.given["coder"], self.lines()), ([], []))
        st = self.home.state(); self.addCleanup(st.db.close); ask = lambda: run.sending(self.home, st, run.applications(self.home)["example"], "fix", self.home.host(), "coder", {}, goes=True)
        self.assertEqual((ask(), self.lines()), (("", []), [])); service.resume(self.home, "the-owner"); words, ids = ask(); self.assertIn(WORDS, words); self.assertEqual(ids, ["first"]); self.assertEqual(len(self.lines()), 1)
    def test_the_ids_are_given_with_the_words(self):
        self.host("coder", text=(NEAR + CODERS + TABLE).replace('[engines.plain]', '[engines.here]\nkind = "coding"\nruns = "local"\ncommand = ["true"]\n[engines.plain]')); self.lesson(); self.lesson("private", "stays here", "P")
        st = self.home.state(); self.addCleanup(st.db.close)
        for engine, ids in (("here", ["private", "first"]), ("coder", ["first"]), ("master", [])):
            words, told = run.sending(self.home, st, run.applications(self.home)["example"], "fix", self.home.host(), engine, {}, goes=False); self.assertEqual((told, words.count("- wrong: ")), (ids, len(ids)), engine)
    def test_where_the_line_can_not_be_written_the_engine_is_not_asked(self):
        self.host("coder"); self.lesson(); real = ledger.append
        for error in (OSError("the disk is full"), ValueError("refused")):
            def append(path, entry):
                if entry.get("stage") == "lessons": raise error
                return real(path, entry)
            with unittest.mock.patch.object(ledger, "append", append): self.go()
            self.assertEqual((self.given["coder"], self.lines()), ([], []))
        self.go(); self.assertEqual((self.heard("coder"), len(self.lines())), ([True], 1))
    def test_a_request_a_cap_refuses_has_no_line_and_one_that_is_made_has_it_before_it_goes(self):
        for cap, text in (("the engine's own", NEAR + CODERS.replace("monthly_cap = 50", "monthly_cap = 1", 1) + TABLE), ("the application's", NEAR + CODERS + TABLE + "monthly_cap = 1\n")):
            with self.subTest(cap):
                self.setUp(); self.settings('"echo all good"', '"test ! -f broken.txt"'); self.host("coder", text=text); self.lesson(); before = []
                def breaks(folder): before.append(self.lines()); (folder / "broken.txt").write_text("x\n"); return "broke it"   # so it is asked a second time, which the cap refuses
                self.go([breaks, breaks]); self.assertEqual((before, self.heard("coder")), ([[("coder", "first", 1)]], [True])); self.assertEqual(self.lines(), before[0])
    def noting(self, *looks):
        """A model outside this computer, named, that does the job notes: it keeps what it is told; each of `looks` is done at its turn."""
        self.host("plain", text=NEAR.replace('"local"', '"outside"\nmonthly_cap = 50') + '[applications.example]\ntests = "open"\n'); self.lesson(job="notes")
        def plain(app, job, brief, inputs):
            if job != "notes": return []
            self.given["plain"].append(brief); turn = len(self.given["plain"]) - 1
            if turn < len(looks): looks[turn]()
            return [{"kind": "item", "content": {"stands": True} if inputs[-1]["id"] == "finding" else {"summary": "a note"}}]
        return lambda: self.happened({"plain": plain})
    def test_an_answer_that_was_saved_is_taken_up_without_a_second_line(self):
        go = self.noting()
        with unittest.mock.patch.object(run, "propose", side_effect=RuntimeError("it died here")): go()
        self.assertEqual((self.heard("plain"), self.lines()), ([True], [("plain", "first", 1)])); go(); self.assertEqual((self.heard("plain"), len(self.lines())), ([True], 1))
        self.assertEqual(len([one for one in self.state_items() if one["job"] == "notes" and one["id"] != "first"]), 1)
    def test_a_second_look_is_an_asking_of_its_own(self):
        for look, told in ((lambda: None, [True, True]), (lambda: (self.home.config / "host.toml").write_text("owner = "), [True, False])):
            with self.subTest(told):
                self.setUp(); self.settings('purpose = "note what changed"\n', 'purpose = "note what changed"\nverify = true\n'); self.noting(look)()
                self.assertEqual(self.heard("plain"), told); self.assertEqual(len(self.lines()), sum(told))
    def model(self, *does):
        """A model outside this computer: it keeps the instructions of each request, and by turn does what is given and then answers, or fails."""
        def once(system, turns):
            self.given["coder"].append(system); act, answer = does[len(self.given["coder"]) - 1]; act()
            if isinstance(answer, Exception): raise answer
            return json.dumps(answer)
        engine = engines.asking(engines.patient(once), engines.ROOM); engine.once = once; return engine
    def modelled(self, job, more=""):
        """That model is named for the lessons and does this job, if any. Returns what the owner may do between two requests: (the act, are later ones told?)."""
        path = self.home.config / "host.toml"
        self.host("coder", text=NEAR + FAR.format("coder", "model", more) + '[applications.example]\ntests = "open"\n' + (f'engines = {{{job} = "coder"}}\n' if job else "")); text = path.read_text()
        def retires(): st = self.home.state(); st.lesson_decided("first", "retired", "the-owner"); st.db.close()
        return {"nothing": (lambda: None, True), "taken back": (lambda: path.write_text(text.replace(naming("coder"), "")), False), "not readable": (lambda: path.write_text("owner = "), False), "retired": (retires, False)}
    def test_each_request_of_one_task_goes_by_the_settings_of_its_own_moment(self):
        read, write, still = {"read": [{"path": "fixed.txt"}]}, {"write": [{"path": "fixed.txt", "content": "x\n"}], "summary": "made it"}, lambda: None
        for name in ("nothing", "taken back", "not readable", "retired"):
            for first in (read, engines.Busy("busy"), engines.CutOff(engines.CUT)):   # a step of the hand, and a request made once more beneath it
                with self.subTest(name, first=first), unittest.mock.patch.object(engines, "WAIT", 0):
                    self.setUp(); act, told = self.modelled("fix")[name]; self.lesson()
                    self.happened({"plain": test_flow.analyst, "coder": self.model((act, first), (still, read), (still, write))})
                    self.assertEqual(self.heard("coder"), [True, told, told]); self.assertEqual(self.lines(), [("coder", "first", 1)] * (3 if told else 1))
                    self.assertEqual(len([one for one in self.state_items() if one["kind"] == "pull-request"]), 1)   # the work itself goes on
    def test_where_a_later_line_can_not_be_written_that_request_is_not_made(self):
        self.modelled("fix"); self.lesson(); real, full = ledger.append, []
        def append(path, entry):
            if full and entry.get("stage") == "lessons": raise OSError("the disk is full")
            return real(path, entry)
        with unittest.mock.patch.object(ledger, "append", append): self.happened({"plain": test_flow.analyst, "coder": self.model((lambda: full.append(1), {"read": [{"path": "fixed.txt"}]}))})
        self.assertEqual((self.heard("coder"), self.lines()), ([True], [("coder", "first", 1)]))
    def test_each_request_of_a_job_that_reads_files_goes_by_the_settings_of_its_own_moment(self):
        for name in ("nothing", "taken back", "not readable", "retired"):
            with self.subTest(name):
                self.setUp(); self.settings('reads = ["tests"]', 'reads = ["tests", "files"]'); act, told = self.modelled("finder")[name]; self.lesson(job="finder")
                self.happened({"plain": lambda *any: [], "coder": self.model((act,{"read": [{"path": "fixed.txt"}]}), (lambda: None, {"proposals": []}))})
                self.assertEqual(self.heard("coder"), [True, told]); self.assertEqual(self.lines(), [("coder", "first", 1)] * (2 if told else 1))
    def test_each_request_of_a_review_goes_by_the_settings_of_its_own_moment(self):
        for name in ("nothing", "taken back", "not readable", "retired"):
            with self.subTest(name):
                self.setUp(); settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('reads = ["finder"]\nmakes = ["pull-request"]\n', 'reads = ["finder"]\nmakes = ["pull-request"]\nreviewed_by = "critic"\n') + CRITIC)
                (self.app / ".nyx/jobs/critic.md").write_text("look closely\n"); (self.app / ".nyx/cases/critic.toml").write_text(""); self.commit("a critic")
                act, told = self.modelled("", "strong = true\n")[name]; self.lesson(job="critic")
                application, st = run.applications(self.home)["example"], self.home.state(); self.addCleanup(st.db.close)
                outcome = {"commit": run.git(application.path, "rev-parse", application.ref), "checked": "", "ran": ""}
                reads = self.model((act, {"read": [{"path": "fixed.txt"}]}), (lambda: None, {"proposals": found()}))
                findings, _, why, _ = run.asked_to_review(self.home, st, application, "fix", {"id": "t", "text": "a task"}, outcome, {"coder": reads}, self.home.host(), "another")
                self.assertEqual((findings, self.heard("coder")), ([], [True, told]), why); self.assertEqual(self.lines(), [("coder", "first", 1)] * (2 if told else 1))
    def test_the_five_newest_go_and_the_sixth_is_said_not_to(self):
        self.host("coder"); [self.lesson(f"n{n}", f"number {n}") for n in range(6)]; self.go(); (brief,) = self.given["coder"]
        self.assertEqual([f"number {n}" in brief for n in range(6)], [False] + [True] * 5); self.assertEqual(self.lines(), [("coder", "n5, n4, n3, n2, n1", 5)])
        reach = {one["source"]: (one["reaches"], one["reach"]) for one in service.lessons(self.home)}
        self.assertEqual(reach["n0"][0], []); self.assertIn("it is not among the 5 newest, so it is not told", reach["n0"][1]); self.assertEqual(reach["n1"][0], ["coder"]); self.assertIn("it reaches coder now", reach["n1"][1])
    def test_what_a_models_lesson_was_learned_from_is_kept(self):
        def plain(app, job, brief, inputs):
            if brief == service.KINDS_ASKED: return [{"kind": "item", "content": {"kinds": [{"name": "too long", "changes": [one["id"] for one in inputs[1:]]}]}}]
            return [{"kind": "item", "content": {"text": "Keep every note short." if brief == service.STUDY else f"long note {n}"}} for n in range(3)] if job == "notes" else []
        (self.home.config / "host.toml").write_text(NEAR); self.happened({"plain": plain}); notes = [one["id"] for one in self.state_items() if one["job"] == "notes"]; self.assertEqual(len(notes), 3); [service.judge(self.home, note, "wrong", "far too long", "the-owner") for note in notes]
        with unittest.mock.patch.object(cases, "compare", return_value={"result": "better", "reason": "six of six"}): said = service.study(self.home, "example", "notes", {"plain": plain})
        self.assertIn("proposed nyx-", said[1]); st = self.home.state(); self.addCleanup(st.db.close); (advice,) = [one for one in st.lessons() if one["verdict"] == "advice"]
        self.assertEqual((sorted(st.noted(advice["source"], "from")), run.stays(st, advice, run.applications(self.home)["example"])), (sorted(notes), ""))


if __name__ == "__main__":
    unittest.main()
