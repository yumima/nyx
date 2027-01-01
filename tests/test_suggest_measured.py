# SPDX-License-Identifier: AGPL-3.0-only
"""Suggestions are measured: counted against what the owner answered, held back for a kind they are often wrong about, and tried on what is answered already."""
import contextlib, io, json, os, pathlib, sqlite3, sys, time, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, nyx, run, service, state, suggest
import test_needs, test_path

POSTS = ("example", "outbox", "wise", "")
ALONE, TWO = 'people = ["the-owner"]', 'people = ["the-owner", "another"]'


def says(answer): return json.dumps({"answer": answer, "why": "It says what shipped.", "wrong_if": "it did not ship", "missing": ""})


class Measured(test_needs.Kept):
    def setUp(self):
        super().setUp(); self.asked, self.words = [], says("1"); self.host()
        there = unittest.mock.patch.object(engines, "available", side_effect=lambda host, home=None: {"wise": types.SimpleNamespace(ask=self.answer)}); there.start(); self.addCleanup(there.stop)
    def answer(self, system, turns): self.asked.append(turns); return self.words
    def host(self, runs="local", more=""):
        (self.home.config / "host.toml").write_text(test_path.HOST + f'[engines.wise]\nkind = "model"\nruns = "{runs}"\nstrong = true\n' + more); self.assertIsNotNone(self.home.host())
    def suggested(self, id, text=None, answer="1"):
        """A post that waits, unless it is there, with its suggestion."""
        if text is not None: self.keep(id, "outbox", {"text": text}, run.WAITING)
        self.words = says(answer); self.assertEqual(suggest.make(self.home, service.item(self.home, id), run.applications(self.home))["came"], "suggested")
    def approve(self, id, who="the-owner"): return service.approve(self.home, id, service.item(self.home, id)["fingerprint"], who)
    def counts(self): return self.record(suggest.agreement)
    def row(self, number, agreed, kind="outbox", engine="wise"):
        """A suggestion of Approve now that was answered; a higher number was answered later."""
        def do(st):
            st.keep_suggestion({"item": f"x{number}", "mark": f"{kind} {engine}", "app": "example", "job": "post", "kind": kind, "engine": engine, "model": "", "content": "c", "status": run.WAITING, "came": "suggested",
                                "label": "Approve now", "does": "", "why": "w", "wrong_if": "i", "missing": "", "cut": "", "short": "", "at": float(number)})
            st.db.execute("update suggested set answered = ?, answered_at = ? where item = ? and mark = ?", ("yes" if agreed else "no", float(number), f"x{number}", f"{kind} {engine}"))
        self.record(do)
    def of(self, id): return next(one["suggestion"] for one in service.needs(self.home) if one["id"] == id)
    def past(self, *given, **more):
        said = []; went = suggest.past(self.home, "example", *given, say=said.append, **more); return went, "\n".join(said)
    def refused(self, *ids):
        for id in ids: self.keep(id, "outbox", {"text": f"Words of {id}"}, run.WAITING); service.reject(self.home, id, "the-owner")
    def shown(self): return {one["id"]: one["text"] for one in json.loads(self.asked[-1][0]["content"])["inputs"]}
    def merged(self, id):
        """A change that is suggested to be merged, and is merged by hand: how its item stands after the next look."""
        self.pull(id); commit = run.git(self.app, "rev-parse", f"nyx/fix-{id}"); self.record(lambda st: st.db.execute("update items set content = json_set(content, '$.commit', ?) where id = ?", (commit, id)))
        self.suggested(id); self.git("merge", "-q", "--ff-only", f"nyx/fix-{id}"); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        return self.record(lambda st: run.carry(self.home, st, run.applications(self.home)["example"], st.item(id))[0])

    def test_an_answer_counts_for_what_was_suggested_and_for_nothing_else(self):
        self.suggested("e1", "One"); self.assertEqual(self.counts(), {}); self.assertEqual(self.approve("e1")["result"], "done"); self.assertEqual(self.counts(), {POSTS: (1, 1)})
        self.suggested("e2", "Two"); service.reject(self.home, "e2", "the-owner"); self.assertEqual(self.counts(), {POSTS: (1, 2)})
        self.suggested("e3", "Three"); service.edit(self.home, "e3", {"text": "Other words"}, "the-owner"); self.assertEqual(self.counts(), {POSTS: (1, 3)})   # words are no yes
        self.suggested("e4", "Four", answer="3"); service.edit(self.home, "e4", {"text": "Other words"}, "the-owner"); self.assertEqual(self.counts(), {POSTS: (2, 4)})
        self.keep("e5", "outbox", {"text": "Five"}, run.WAITING); service.reject(self.home, "e5", "the-owner")   # nothing was suggested
        self.suggested("e6", "Six"); self.record(lambda st: st.edit_item("e6", {"text": "Not six"})); service.reject(self.home, "e6", "the-owner")   # for other words than these
        self.settings(ALONE, TWO); self.suggested("e7", "Seven"); self.approve("e7", "another")
        self.assertEqual(self.counts(), {POSTS: (2, 4)})
    def test_engines_and_kinds_are_counted_apart_and_only_the_latest(self):
        for number in range(1, 26): self.row(number, agreed=number > 5)   # the five oldest were wrong
        self.row(1, True, engine="other"); self.row(1, False, kind="item")
        self.assertEqual(self.counts(), {POSTS: (20, 20), ("example", "outbox", "other", ""): (1, 1), ("example", "item", "wise", ""): (0, 1)})
    def test_a_kind_it_is_often_wrong_about_shows_none_and_is_still_counted(self):
        for answered, agreed, shown, words in ((10, 7, False, "for this kind it agreed with you in only 7 of the last 10"), (10, 8, True, "agreed with you in 8 of 10"), (3, 2, True, "agreed with you in 2 of 3, too few to lean on")):
            self.record(lambda st: st.db.execute("delete from suggested")); self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING)
            for number in range(1, answered + 1): self.row(number, agreed=number <= agreed)
            self.assertEqual(suggest.look(self.home, "example"), ["example post suggestion for e1: suggested"])
            found = self.of("e1"); self.assertEqual((found["came"], found["label"], found["measured" if shown else "missing"]), ("suggested", "Approve now", words) if shown else ("nothing", "", words))
            self.assertIn(words if shown else f"no suggestion: {words}", suggest.lines(found)); body = self.ask("GET", "/?view=needs")[1]; self.assertIn(words, body); self.assertEqual("<b>Suggested: Approve now</b>" in body, shown)
        service.reject(self.home, "e1", "the-owner"); self.assertEqual(self.counts()[POSTS], (2, 4))
    def test_the_report_and_the_page_say_the_count(self):
        self.assertNotIn("How often the suggestions", "\n".join(service.report_lines(self.home)))
        for number in (1, 2, 3): self.row(number, agreed=number > 1)
        line = "example · outbox, by wise: agreed with you in 2 of 3, too few to lean on"
        for app in (None, "example"):
            self.assertEqual(service.report(self.home, app=app)["suggestions"], [{"app": "example", "kind": "outbox", "engine": "wise", "model": "", "agreed": 2, "of": 3}]); lines = service.report_lines(self.home, app=app)
            self.assertEqual(lines[lines.index("How often the suggestions agreed with you, over the latest 20 answered:") + 1], line)
        for where in ("/?view=needs", "/?only=example&view=needs"): self.assertIn(line, self.ask("GET", where)[1])
        self.assertEqual(service.suggestions(self.home, "elsewhere"), [])
    def test_a_merge_counts_only_where_the_owner_alone_can_have_made_it(self):
        self.assertEqual(self.merged("1"), run.DONE); self.assertEqual(self.counts(), {("example", "pull-request", "wise", ""): (1, 1)})
        self.settings(ALONE, TWO); self.assertEqual(self.merged("2"), run.DONE)
        self.settings(TWO, ALONE + '\nreviewers = ["a-chief"]'); self.assertEqual(self.merged("3"), run.DONE)
        self.assertEqual(self.counts(), {("example", "pull-request", "wise", ""): (1, 1)})
    def test_a_trial_on_the_past_shows_nothing_that_came_later(self):
        (self.home.config / "notes.md").write_text("A note of the owner's.\n")
        for id, text in (("e1", "One"), ("e2", "Two")): self.keep(id, "outbox", {"text": text}, run.WAITING)
        self.approve("e1"); service.reject(self.home, "e2", "the-owner"); service.judge(self.home, "e2", "wrong", "it never shipped", "the-owner")
        later = f"@{int(time.time()) + 3600} +0000"; (self.app / ".nyx/notes.md").write_text("A line added since.\n")
        with unittest.mock.patch.dict(os.environ, {"GIT_COMMITTER_DATE": later, "GIT_AUTHOR_DATE": later}): self.commit("a later note")
        self.assertIn("notes.md", run.applications(self.home)["example"].files)
        went, said = self.past(); self.assertEqual((went, len(self.asked)), (2, 2)); self.assertIn("asks about 2 item(s) of example", said.splitlines()[0]); self.assertIn("right in 1 of 2", said); self.assertIn("e2 Two: suggested Approve now, and the answer was no", said); self.assertNotIn("e1 One", said)
        for words in ("rejected", "it never shipped", "A line added since", "A note of the owner's"): self.assertNotIn(words, json.dumps(self.asked))
        self.assertEqual(self.shown()["answered before"], "nothing like it yet"); self.assertNotIn("guard", self.shown())
        self.assertEqual(self.record(lambda st: st.db.execute("select count(*) from suggested").fetchone()[0]), 0); self.assertEqual([line["result"] for line in service.log(self.home) if line.get("stage") == "suggest"], ["tried", "tried"])
    def test_an_answer_given_before_the_item_was_made_is_shown(self):
        self.keep("e1", "outbox", {"text": "One"}, run.WAITING); service.reject(self.home, "e1", "the-owner"); self.keep("e2", "outbox", {"text": "Two"}, run.WAITING); service.reject(self.home, "e2", "the-owner")
        self.past("outbox", 1); self.assertEqual(len(self.asked), 1); self.assertEqual(self.shown()["answered before"], "no: One")
    def test_what_cant_be_tried_is_left_out_and_said(self):
        self.keep("e1", "outbox", {"text": "One"}, run.WAITING); service.edit(self.home, "e1", {"text": "Better"}, "the-owner"); self.approve("e1")
        went, said = self.past(); self.assertEqual((went, self.asked), (0, [])); self.assertIn("left out: 1, its words were changed before the answer", said); self.assertIn("nothing was asked", said); self.assertNotIn("right in", said)
    def test_a_merged_change_is_still_shown(self):
        self.assertEqual(self.merged("1"), run.DONE); self.assertEqual(run.git(self.app, "branch", "--list", "nyx/*"), ""); self.asked.clear()
        went, said = self.past("pull-request"); self.assertEqual(went, 1); self.assertIn("right in 1 of 1", said); self.assertEqual(self.shown()["touches"], "1.txt"); self.assertIn("deleted file", self.shown()["change"]); self.assertIn("1: Open it there: it is merged", self.shown()["question"])
    def test_a_trial_ends_at_a_reached_cap(self):
        self.host("outside", "monthly_cap = 1\n"); self.record(lambda st: st.start("example", "asked wise"))
        self.keep("e1", "outbox", {"text": "One"}, run.WAITING); service.reject(self.home, "e1", "the-owner")
        went, said = self.past(); self.assertEqual((went, self.asked), (0, [])); self.assertIn("it ends here: engine 'wise': 1 of 1 spent this month", said)
    def test_the_command_tries_as_many_as_it_is_told(self):
        for id in ("e1", "e2"): self.keep(id, "outbox", {"text": f"Hello {id}"}, run.WAITING); service.reject(self.home, id, "the-owner")
        def typed(*words):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): return nyx.main(["suggest", "--past", *words]), out.getvalue()
        code, said = typed("example", "outbox", "1"); self.assertEqual((code, len(self.asked)), (0, 1)); self.assertIn("right in 0 of 1", said)
        self.assertEqual(typed("example", "item")[0], 3)
        for wrong in ((), ("example", "0"), ("example", "51"), ("example", "outbox", "more", "1")): self.assertIsNone(nyx.past_asked(list(wrong)), wrong)
        self.assertEqual((nyx.past_asked(["example"]), nyx.past_asked(["example", "5"]), len(self.asked)), (("example", "", 10), ("example", "", 5), 1))
    def test_an_engine_with_no_limit_is_asked_and_its_count_says_so(self):
        self.host("outside", 'monthly_cap = "unlimited"\n'); self.record(lambda st: [st.start("example", "asked wise") for _ in range(300)])
        self.refused("e1"); went, said = self.past(agree=lambda name: True); self.assertEqual((went, len(self.asked)), (1, 1)); self.assertIn("of which 300 with no limit are used", said)
    def test_an_engine_outside_is_asked_only_when_the_owner_agrees_to_it(self):
        self.host("outside", "monthly_cap = 9\n"); self.refused("e1", "e2"); named = []
        for given in ({}, {"agree": lambda name: named.append(name) or False}):
            went, said = self.past(**given); self.assertEqual((went, self.asked), (0, [])); self.assertIn("2 of them would be shown to wise, which runs outside this computer", said); self.assertIn("0 of 9 are used", said); self.assertTrue(said.endswith("nothing was asked"))
        went, said = self.past(agree=lambda name: named.append(name) or True); self.assertEqual((went, len(self.asked), named), (2, 2, ["wise", "wise"])); self.assertIn("right in 0 of 2", said)
        self.assertEqual(self.record(lambda st: st.asked_since("wise", run.month())), 2)
    def test_only_the_engines_name_typed_in_a_terminal_agrees(self):
        def typed(words, terminal=True):
            with contextlib.redirect_stdout(io.StringIO()), unittest.mock.patch("sys.stdin", types.SimpleNamespace(isatty=lambda: terminal)), unittest.mock.patch("builtins.input", side_effect=words): return nyx.agreed_to("wise")
        self.assertTrue(typed(["wise"])); self.assertFalse(typed(["y"])); self.assertFalse(typed([""])); self.assertFalse(typed(EOFError)); self.assertFalse(typed(["wise"], terminal=False))
    def test_a_trial_that_ends_early_says_what_it_counted_and_what_it_did_not_reach(self):
        self.refused("e1", "e2", "e3")
        for error, went_out, words in ((engines.Failed("its key was refused"), 2, ("wise failed: its key was refused", "no usable answer: 1, its key was refused", "not reached: 1")), (state.Busy("the record is in use"), 2, ("it ends here: the record is in use", "no usable answer: 1", "not reached: 1"))):
            self.asked.clear(); real = self.answer
            def second(system, turns):
                if self.asked: self.asked.append(turns); raise error
                return real(system, turns)
            with unittest.mock.patch.object(self, "answer", second), unittest.mock.patch.object(engines, "available", return_value={"wise": types.SimpleNamespace(ask=second)}): went, said = self.past()
            self.assertEqual((went, len(self.asked)), (went_out, 2)); self.assertIn("right in 0 of 1", said)
            for one in words: self.assertIn(one, said)
        with unittest.mock.patch.object(engines, "available", return_value={"wise": types.SimpleNamespace(ask=unittest.mock.Mock(side_effect=engines.Declined("the model declined")))}): went, said = self.past()
        self.assertEqual(went, 3); self.assertIn("no usable answer: 3, the model declined", said); self.assertNotIn("it ends here", said)
        self.words = "no answer at all"; self.asked.clear(); went, said = self.past(); self.assertEqual((went, len(self.asked)), (3, 3)); self.assertIn("no usable answer: 3, its answer was not readable", said); self.assertNotIn("it ends here", said)   # its answer was no use, and the engine itself did not fail
    def test_an_answer_to_another_question_counts_for_no_suggestion(self):
        self.suggested("e1", "One"); real = service.answerable
        with unittest.mock.patch.object(service, "answerable", side_effect=lambda *given: real(*given) | {"ask": "Send this without the other?"}): service.reject(self.home, "e1", "the-owner")
        self.assertEqual(self.counts(), {}); self.assertEqual(self.record(lambda st: st.item("e1")["status"]), run.REJECTED)
    def test_the_owners_own_no_to_a_pull_request_counts_whoever_else_may_merge(self):
        self.settings(ALONE, TWO); self.pull("1"); self.suggested("1"); self.assertEqual(service.reject(self.home, "1", "the-owner")["result"], run.REJECTED)
        self.assertEqual(self.counts(), {("example", "pull-request", "wise", ""): (0, 1)})
    def test_a_merge_answers_the_question_that_stood_before_it_and_a_no_after_it_answers_none(self):
        def ready(id):
            self.pull(id); commit = run.git(self.app, "rev-parse", f"nyx/fix-{id}"); self.record(lambda st: st.db.execute("update items set content = json_set(content, '$.commit', ?) where id = ?", (commit, id)))
        def merge(id): self.git("merge", "-q", "--no-edit", f"nyx/fix-{id}"); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        ready("1"); self.suggested("1"); merge("1"); service.reject(self.home, "1", "the-owner"); self.assertEqual(self.counts(), {})
        self.settings(more='[code_host]\nconnector = "github"\n'); ready("2"); self.record(lambda st: st.say("closed/2", test_needs.PULL))   # closed there, opened again and merged
        self.assertIn("This was closed at", self.need_as(service.item(self.home, "2"))["ask"]); self.suggested("2"); merge("2")
        self.assertEqual(self.record(lambda st: run.carry(self.home, st, run.applications(self.home)["example"], st.item("2"))[0]), run.DONE); self.assertEqual(self.counts(), {("example", "pull-request", "wise", ""): (1, 1)})
    def test_a_yes_that_was_taken_back_later_is_left_out(self):
        yes = lambda id: self.record(lambda st: (st.approve(id, st.item(id)["content"], "the-owner", 0), st.set_item(id, run.REJECTED, "over")))
        self.keep("e1", "item", {"title": "One"}, run.WAITING); yes("e1")
        went, said = self.past(); self.assertEqual((went, self.asked), (0, [])); self.assertIn("left out: 1, it had a yes that was taken back later", said)
        self.keep("e2", "outbox", {"text": "Two"}, run.WAITING); yes("e2"); went, said = self.past(); self.assertEqual(went, 1); self.assertIn("right in 0 of 1", said)   # the no is the later answer to the same question
        self.pull("3"); self.merged("4"); yes("3"); commit = run.git(self.app, "rev-parse", "nyx/fix-3"); self.record(lambda st: st.db.execute("update items set content = json_set(content, '$.commit', ?) where id = '3'", (commit,)))
        went, said = self.past("pull-request"); self.assertEqual(went, 2); self.assertIn("right in 1 of 2", said)   # a yes to open it is no yes to merge it
    def test_what_a_later_run_was_shown_is_not_what_the_item_was_made_from(self):
        self.refused("e1"); self.record(lambda st: (st.note("later", "input", ["Written after the answer"]), st.note("later", "made/e1", True), st.db.execute("update steps set at = ? where run = 'later'", (time.time() + 60,))))
        self.past(); self.assertEqual(self.shown()["made from"], "not kept"); self.assertNotIn("Written after the answer", json.dumps(self.asked))
    def test_an_engine_outside_is_shown_no_note_and_no_setting_that_was_taken_out_since(self):
        notes = self.app / ".nyx/notes.md"; notes.write_text("Prices are in euros.\nOne customer is called Quill.\n"); past = {"GIT_COMMITTER_DATE": "@1000000000 +0000", "GIT_AUTHOR_DATE": "@1000000000 +0000"}
        with unittest.mock.patch.dict(os.environ, past): self.git("add", "-A"); self.git("commit", "-q", "--amend", "-m", "all of it", "--date", past["GIT_AUTHOR_DATE"]); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.refused("e1"); notes.write_text("Prices are in euros.\n"); later = f"@{int(time.time()) + 3600} +0000"
        with unittest.mock.patch.dict(os.environ, {"GIT_COMMITTER_DATE": later, "GIT_AUTHOR_DATE": later}): self.commit("a note taken out")
        self.past(); self.assertIn("Quill", self.shown()["notes"])   # on this computer it is shown as it was
        self.host("outside", "monthly_cap = 9\n"); self.past(agree=lambda name: True); self.assertIn("Prices are in euros.", self.shown()["notes"]); self.assertNotIn("Quill", json.dumps(self.asked[-1]))
        self.assertEqual(suggest.still({"job": {"purpose": "old", "mode": "draft"}, "paths": ["a"], "gone": 1}, {"job": {"purpose": "new", "mode": "draft"}, "paths": ["a"]}), {"job": {"mode": "draft"}, "paths": ["a"]})
    def test_a_record_from_before_gets_the_two_columns(self):
        path, added = self.root / "old.db", " answered text not null, answered_at real not null,"; self.assertIn(added, state.SCHEMA)
        old = sqlite3.connect(path); old.executescript(state.SCHEMA.replace(added, "")); names = state.SUGGESTION
        old.execute(f"insert into suggested ({', '.join(names)}) values ({', '.join('?' * len(names))})", ["i1", "m1", "example", "post", "outbox", "wise", "", state.digest({"text": "Hi"}), "waiting", "suggested", "Approve now", "", "w", "i", "", "", "", 1.0]); old.commit(); old.close()
        st = state.State(path)
        try:
            self.assertEqual(st.suggestions_answered(), []); st.suggestion_answered("i1", "m1", "yes")
            (row,) = st.suggestions_answered(); self.assertEqual((row["item"], row["answered"], suggest.agreement(st)), ("i1", "yes", {POSTS: (1, 1)}))
        finally: st.db.close()


if __name__ == "__main__":
    unittest.main()
