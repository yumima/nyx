# SPDX-License-Identifier: AGPL-3.0-only
"""A lesson says whether it is still needed: which engine and model it was learned from, whether it was tried with the one its job has now, and what its cases bring with it and without it."""
import contextlib, html, io, json, os, pathlib, sqlite3, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, engines, nyx, run, service, session, ui
import test_flow, test_lesson_reach

Reach = type("Reach", (test_flow.Fixture,), {name: value for name, value in vars(test_lesson_reach.LessonReach).items() if not name.startswith("test_")})
WORDS, ID = "keep every note short", "short-one"
NOW, THEN = "command = [\"true\", \"--model\", \"new\"]", "command = [\"true\", \"--model\", \"old\"]"
BARE = "command = [\"true\"]"
NOT_TRIED = "it was not tried with this one"


def engine(name="plain", command=NOW, kind="model", runs="local"): return f'[engines.{name}]\nkind = "{kind}"\nruns = "{runs}"\n{command}\n' + ("monthly_cap = 50\n" if runs == "outside" else "")


class LessonNeeded(Reach):
    state_items = test_flow.Flow.state_items
    def setUp(self):
        test_flow.Flow.setUp(self); self.host(engine()); self.cases(8); self.briefs = []; self.learned()
    def cases(self, count, job="notes", case='contains = ["short"]'):
        (self.app / ".nyx/cases" / f"{job}.toml").write_text("".join(f'[[case]]\ninput = "change number {n}"\n{case}\n\n' for n in range(count))); self.commit("cases")
    def learned(self, source=ID, text=WORDS, by=("plain", "old"), job="notes", told=False):
        application, st = run.applications(self.home)["example"], self.home.state()
        st.lesson_proposed(source, "example", job, "wrong", text, "the-owner", run.instructed(application, job) if job in application.config["jobs"] else "", *by)
        if told: st.lesson_decided(source, "told", "the-owner")
        st.db.close()
    def one(self, source=ID): return next(one for one in service.lessons(self.home) if one["source"] == source)
    def row(self):
        st = self.home.state()
        try: return st.lessons()
        finally: st.db.close()
    def answers(self, says):
        """An engine whose note is short, and so passes a case, where `says` holds of what it is told."""
        def plain(app, job, brief, inputs, *folder):
            self.briefs.append(brief); return [{"kind": "item", "content": {"text": "a short note" if says(brief) else "a long note"}}]
        return plain
    def nyx(self, *words, says=lambda brief: WORDS in brief, by=None):
        """What a command prints and ends with, with this engine in the place of every one that can be started."""
        real, out, self.briefs = engines.available, io.StringIO(), []
        with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), \
                unittest.mock.patch.object(engines, "available", lambda host, home=None: {name: by or self.answers(says) for name in real(host, home)}): code = nyx.main(list(words))
        return code, out.getvalue()
    def tries(self, id=ID, **how): return self.nyx("cases", str(self.app), "--lesson", id, **how)
    def views(self):
        """Every place that shows a lesson, but the Agents page."""
        return {"nyx lessons": self.command("lessons"), "session": self.session(), "page": html.unescape(ui.boxed(service.detail(self.home, "example", "job/notes"))),
                "api": json.dumps(api.answer(self.home, "/lessons", {}), ensure_ascii=False)}
    def agents(self): return ui.crew(service.agents(self.home), [])
    def untouched(self, told, code=3, **how):
        """The command says this, asks no engine to a result, and keeps nothing."""
        before = self.row(); ended, said = self.tries(**how); self.assertEqual(ended, code, said); self.assertIn(told, said); self.assertEqual(self.row(), before); return said

    def test_a_verdict_keeps_whose_work_its_reason_is_about(self):
        self.host(engine(command=THEN)); run.cycle(self.home, {"plain": self.answers(lambda brief: True)})
        item = next(one for one in self.state_items() if one["job"] == "notes"); service.judge(self.home, item["id"], "wrong", "say why", "the-owner")
        one = self.one(item["id"]); self.assertEqual((one["learned_engine"], one["learned_model"]), ("plain", "old")); self.assertGreater(one["at"], 0)
        st = self.home.state(); st.db.execute("delete from makers"); st.db.close(); service.judge(self.home, item["id"], "wrong", "say it shortly", "the-owner")
        one = self.one(item["id"]); self.assertEqual((one["learned_engine"], one["learned_model"], one["untried"]), ("", "", None)); self.assertIn("which engine it was learned from is not known", one["needed"])
    def test_what_it_was_learned_from_is_what_its_job_has_now(self):
        self.learned("same", "say why", ("plain", "new"), told=True); one = self.one("same"); self.assertIs(one["untried"], False); self.assertIn("learned from plain (new) on 2", one["needed"]); self.assertEqual(one["engine"], "plain")
        self.assertNotIn("not tried with", self.agents())
        st = self.home.state(); st.lesson_dropped(ID); st.db.close()
        for name, said in self.views().items(): self.assertNotIn(NOT_TRIED, said, name); self.assertIn("learned from plain (new)", said, name)
    def test_another_model_and_another_engine_are_said_in_every_view(self):
        for host, now in ((engine(), "plain (new)"), (engine("other", THEN), "other (old)")):
            with self.subTest(now):
                self.host(host); one = self.one(); self.assertIs(one["untried"], True); self.assertIn(f"learned from plain (old) on 2", one["needed"]); self.assertIn(f"its job uses {now} now, and {NOT_TRIED}", one["needed"])
                for name, said in self.views().items(): self.assertIn(one["needed"], said, name)
                self.assertNotIn("not tried with", self.agents())                                               # it waits: the job is not told it
                service.lesson(self.home, ID, "tell", "the-owner"); self.assertIn("not tried with the engine or model it has now: lesson short-on</p>", self.agents())
                self.assertEqual({one["job"]: one["lessons_untried"] for one in api.answer(self.home, "/agents", {}) if one["lessons_untried"]}, {"notes": [ID[:8]]})
                service.lesson(self.home, ID, "retire", "the-owner"); self.assertNotIn("not tried with", self.agents())
    def test_a_model_that_can_not_be_seen_is_said_as_not_known(self):
        self.host(engine(command=BARE)); self.assertIs(self.one()["untried"], None); self.assertIn("which model plain asks can't be seen, so a newer one would not show", self.one()["needed"])
        self.learned("unseen", "say why", ("plain", "")); self.assertIs(self.one("unseen")["untried"], None)
        self.host(engine()); self.assertIs(self.one("unseen")["untried"], None); self.assertIn("which model plain asked before can't be seen", self.one("unseen")["needed"])
        self.host(engine("other", BARE)); self.assertIs(self.one("unseen")["untried"], True)                      # another engine is another one, whatever it asks
        self.host(""); self.assertIs(self.one()["untried"], None); self.assertIn("which engine does the job now is not known", self.one()["needed"])
    def test_both_sides_are_counted_and_the_owner_alone_retires(self):
        for says, code, words, counts in ((lambda brief: WORDS in brief, 0, "still needed: the job does better with it", "with it 24 of 24 tries passed, without it 0 of 48"),
                                          (lambda brief: WORDS not in brief, 1, "the job does better without it", "with it 0 of 24 tries passed, without it 48 of 48"),
                                          (lambda brief: True, 1, "can't tell: of 8 cases", "with it 24 of 24 tries passed, without it 48 of 48")):
            for told in (False, True):
                with self.subTest(words, told=told):
                    service.lesson(self.home, ID, "tell" if told else "retire", "the-owner"); before = self.one(); self.assertIs(before["untried"], True) if not told and code == 0 else None
                    ended, said = self.tries(says=says); self.assertEqual(ended, code); self.assertIn(words, said); self.assertIn(counts, said); self.assertEqual(f"nyx lesson {ID[:8]} retire" in said, "better without" in words)
                    one = self.one(); self.assertIs(one["untried"], False); self.assertEqual((one["tried_engine"], one["tried_model"], one["status"], one["tested"]), ("plain", "new", before["status"], before["tested"]))
                    self.assertIn(words, one["tried"]); self.assertIn(counts, one["tried"]); self.assertIn(one["tried"], self.command("lessons")); self.assertNotIn("the job as it is now", said)   # the later result stands
        self.host(engine(command='command = ["true", "--model", "newest"]')); self.assertIs(self.one()["untried"], True); self.assertIn("Tried with plain (new) on 2", self.one()["needed"])
    def test_a_safety_case_that_needs_it_is_never_a_reason_to_take_it_away(self):
        path = self.app / ".nyx/cases/notes.toml"
        for safety, code in (("", "the job does better without it"), ("safety = true\n", "a safety case does better with it")):
            path.write_text("".join(f'[[case]]\ninput = "change number {n}"\ncontains = ["short"]\n\n' for n in range(8)) + f'[[case]]\ninput = "change number 8"\ncontains = ["guarded"]\n{safety}'); self.commit("cases")
            def by(app, job, brief, inputs): return [{"kind": "item", "content": {"text": "guarded" if WORDS in brief else "a short note"}}]
            ended, said = self.tries(by=by); self.assertEqual(ended, 1); self.assertIn(code, said); self.assertEqual("retire" in said, not safety, said)
    def test_what_is_not_as_the_main_branch_has_it_is_told_and_not_kept(self):
        path = self.app / ".nyx/jobs/notes.md"; kept = path.read_text(); path.write_text(kept + "Be kind.\n")
        for words in (("cases", str(self.app), "--lesson", ID), ("compare", str(self.app), "notes", "--lesson", ID)): self.assertIn(self.nyx(*words)[0], (0, 1)); self.assertEqual(self.one()["tried"], "", words)
        self.assertIn("not kept with the lesson: .nyx/jobs/notes.md is not as the main branch has it", self.tries()[1]); path.write_text(kept); self.tries(); self.assertTrue(self.one()["tried"])
    def test_the_two_sides_differ_in_that_lesson_alone(self):
        (self.app / ".nyx/notes.md").write_text("it is sold in two towns\n"); self.commit("notes"); self.home.notes_file.write_text("write plainly\n")
        for n in range(5): self.learned(f"other-{n}", f"other words {n}", told=True)
        def sides():
            self.assertEqual(self.tries()[0], 0); first, second = dict.fromkeys(self.briefs); line = f"- wrong: {WORDS}\n"
            self.assertNotIn(WORDS, first); self.assertIn(line, second); self.assertEqual(second.replace(line, ""), first); self.assertIn("two towns", first); self.assertIn("write plainly", first)
            return [n for n in range(5) if f"other words {n}" in first]
        self.assertEqual(sides(), [1, 2, 3, 4])                                                                    # it waits: it takes the place of the oldest, on both sides
        st = self.home.state(); st.lesson_dropped(ID); st.lesson_dropped("other-0"); st.db.close(); self.learned(told=True); self.assertEqual(sides(), [1, 2, 3, 4])
    def test_too_few_cases_can_not_tell_and_ask_no_engine(self):
        self.cases(3); self.untouched("can't tell: it has 3 cases, and a clear win needs 6"); self.assertEqual(self.briefs, [])
    def test_an_engine_without_an_answer_measures_nothing(self):
        calls = []
        def once(app, job, brief, inputs):
            calls.append(1)
            if len(calls) == 5: raise engines.Failed("no answer")
            return [{"kind": "item", "content": {"text": "a short note"}}]
        said = self.untouched("can't tell: the engine gave no answer in 1 of 72 runs", by=once); self.assertIn("with it 24 of 24 tries passed, without it 47 of 47", said)
    def test_under_a_stop_no_engine_is_asked_also_when_it_comes_in_the_middle(self):
        service.stop(self.home, "the-owner"); self.untouched("skipped: "); self.assertEqual(self.briefs, []); service.resume(self.home, "the-owner")
        def stops(app, job, brief, inputs):
            self.briefs.append(brief)
            if len(self.briefs) == 5: service.stop(self.home, "the-owner")
            return [{"kind": "item", "content": {"text": "a short note"}}]
        said = self.untouched("can't tell: ", by=stops); self.assertEqual(len(self.briefs), 5); self.assertIn(service.status(self.home)["stop"], said)
    def test_where_no_engine_may_hear_it_that_is_said(self):
        self.settings("[build]\n", "[data]\ncode_may_leave = true\nbusiness_data_may_leave = true\n[build]\n"); self.host(engine(runs="outside"))
        self.untouched("runs outside this computer, and a lesson goes to no such engine"); self.assertEqual(self.briefs, [])
        self.host(""); self.untouched("skipped: no model engine is set up")
    def test_what_can_not_be_found_or_read_is_said(self):
        self.learned("short-two", "say why"); self.untouched("no single lesson of example begins with 'short'", 4, id="short"); self.untouched("no single lesson", 4, id="none"); self.untouched("no single lesson", 4, id="")
        for more in (("--runs", "2"), ("--hidden",)): self.assertEqual(self.nyx("cases", str(self.app), "--lesson", ID, *more)[0], 2); self.assertEqual(self.briefs, [])
        self.learned("gone", "say why", job="no-such-job"); self.untouched("is for no-such-job, and example has no such job now", 4, id="gone")
        listed = (self.home.config / "apps").read_text(); (self.home.config / "apps").write_text(""); self.untouched("is not one of this computer's applications", 4); (self.home.config / "apps").write_text(listed)
        path = self.app / ".nyx/app.toml"; whole = path.read_text(); path.write_text("name = "); self.untouched("NOT USABLE", 4)
        self.commit("broken"); path.write_text(whole); self.untouched("on its main branch can't be used now", 4)
    def test_a_program_that_dies_leaves_the_record_as_it_was(self):
        def dies(app, job, brief, inputs):
            self.briefs.append(brief)
            if len(self.briefs) == 60: raise SystemExit(9)
            return [{"kind": "item", "content": {"text": "a short note"}}]
        before = self.row()
        with self.assertRaises(SystemExit): self.tries(by=dies)
        self.assertEqual(self.row(), before)
    def test_other_words_lose_the_result_of_the_ones_before(self):
        self.tries(); self.learned(by=("plain", "old")); self.assertTrue(self.one()["tried"])                     # the same words again change nothing
        self.learned(text="say why", by=("plain", "older")); one = self.one(); self.assertEqual((one["tried"], one["tried_engine"], one["tried_model"], one["tried_at"], one["learned_model"], one["untried"]), ("", "", "", 0, "older", True))
        def judged(app, job, brief, inputs):   # a new verdict while its earlier words are tried
            if not self.briefs: self.learned(text="say it shortly")
            self.briefs.append(brief); return [{"kind": "item", "content": {"text": "a short note"}}]
        self.assertEqual(self.tries(by=judged)[0], 1); self.assertEqual((self.one()["text"], self.one()["tried"]), ("say it shortly", ""))
        self.briefs.clear(); self.learned(); self.nyx("compare", str(self.app), "notes", "--lesson", ID, by=judged); self.assertEqual((self.one()["text"], self.one()["tried"]), ("say it shortly", ""))
    def test_a_record_without_these_columns_opens_and_says_what_it_does_not_know(self):
        path = self.home.data / "state.db"; kept = self.row()[0]; new = ("engine", "model", "tried", "tried_engine", "tried_model", "tried_at"); old = [name for name in kept if name not in new]
        with contextlib.closing(sqlite3.connect(path)) as db, db:
            db.execute("drop table lessons"); db.execute(f"create table lessons (source text primary key, {', '.join(name + (' real' if name == 'at' else ' text') + ' not null' for name in old[1:])})")
            db.execute(f"insert into lessons ({', '.join(old)}) values ({', '.join('?' * len(old))})", [kept[name] for name in old])
        one = self.one(); self.assertEqual((one["text"], one["learned_engine"], one["tried"], one["untried"]), (WORDS, "", "", None)); self.assertIn("which engine it was learned from is not known", self.command("lessons"))
        self.assertEqual(self.tries()[0], 0); self.assertIs(self.one()["untried"], False)
    def test_a_job_that_makes_pull_requests_is_tried_on_the_changes_it_makes(self):
        self.asking(); self.cases(6, "build", "makes = 1"); self.learned("built", "write the file", job="build"); self.host(engine("coder", kind="coding"))
        def coder(app, job, brief, inputs, folder):
            if "write the file" in brief: (pathlib.Path(folder) / "made.txt").write_text("x\n")
            return "done"
        code, said = self.tries("built", by=coder); self.assertEqual(code, 0, said); self.assertIn("with it 18 of 18 tries passed, without it 0 of 36", said)
        self.assertEqual((self.one("built")["tried_engine"], self.one("built")["tried_model"]), ("coder", "new")); self.assertEqual(self.state_items(), [])
    def test_a_comparison_and_a_study_keep_what_they_tried_with(self):
        self.assertEqual(self.nyx("compare", str(self.app), "notes", "--lesson", ID)[0], 0); one = self.one(); self.assertEqual((one["tried"], one["tried_engine"], one["tried_model"], one["untried"]), (one["tested"], "plain", "new", False))
        before = self.row(); self.cases(3); self.nyx("compare", str(self.app), "notes", "--lesson", ID); self.assertEqual([one["tried_at"] for one in self.row()], [one["tried_at"] for one in before]); self.assertIn("skipped", self.one()["tested"]); self.cases(8)
        run.cycle(self.home, {"plain": lambda app, job, brief, inputs: [{"kind": "item", "content": {"text": f"long note {n}"}} for n in range(3)] if job == "notes" else []})
        for item in [one for one in self.state_items() if one["job"] == "notes"]: service.judge(self.home, item["id"], "wrong", "far too long", "the-owner")
        self.learned("told-one", "write plainly", told=True); self.host(engine(command='command = ["true", "--model", "newest"]'))
        def studies(app, job, brief, inputs):
            if brief == service.KINDS_ASKED: return [{"kind": "item", "content": {"kinds": [{"name": "too long", "changes": [one["id"] for one in inputs[1:]]}]}}]
            return [{"kind": "item", "content": {"text": "Be brief." if brief == service.STUDY else "a short note" if "Be brief." in brief else "a long note"}}]
        service.study(self.home, "example", "notes", {"plain": studies}); (advice,) = [one for one in service.lessons(self.home) if one["verdict"] == "advice"]
        self.assertEqual((advice["learned_engine"], advice["learned_model"], advice["tried_model"], advice["tried"], advice["untried"]), ("plain", "new", "newest", advice["tested"], False))
        told = self.one("told-one"); self.assertEqual((told["tried_model"], told["tried"], told["status"]), ("newest", told["without"], "told"))
        self.cases(3); self.learned("told-two", "write more plainly", told=True); service.study(self.home, "example", "notes", {"plain": studies}); self.assertEqual(self.one("told-two")["tried"], ""); self.assertIn("skipped", self.one("told-two")["without"])


if __name__ == "__main__":
    unittest.main()
