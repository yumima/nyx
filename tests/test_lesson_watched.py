# SPDX-License-Identifier: AGPL-3.0-only
"""A told lesson is counted: how many of the job's reviewed changes had its fault before it was told, and how many of those whose maker was told it. It is proposed to be taken away where the fault is no rarer, and never taken away by itself."""
import json, pathlib, sys, time, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, run, service, state
import test_flow, test_study_returns
from test_reviewed_before import WISE, found
from test_study_returns import FAR, kinds

SOURCE, TOLD_AT = "lesson-one", 1_000_000
HAD, CLEAN = ["- x.py: no penguins; with: an empty tank"], ["- x.py: too slow; with: many"]


class Watched(test_study_returns.Studied):
    def setUp(self): super().setUp(); self.shown = []
    def lesson(self, source=SOURCE, verdict="wrong", text="it forgets the penguins", status="told", told_at=TOLD_AT):
        application, st = run.applications(self.home)["example"], self.home.state()
        st.lesson_proposed(source, "example", "fix", verdict, text, "the-owner", run.instructed(application, "fix"))
        if status: st.lesson_decided(source, status, "the-owner")
        if told_at is not None: st.db.execute("update lessons set told_at = ? where source = ?", (told_at, source))
        st.db.close()
    def changes(self, had, of, since, lines=CLEAN, whole=True):
        """So many reviewed changes, of which the first `had` had the fault: made before the lesson, or since and told it. `whole`: was each reviewed in whole, None for not known."""
        st = self.home.state(); start = len(st.items())
        for n in range(of):
            id = f"{start + n:08}-{'since' if since else 'before'}"; st.add_item(id, "example", "fix", "pull-request", {"title": id}, ""); st.set_item(id, run.DONE, "merged"); st.note(id, "found", HAD if n < had else lines); st.note(id, "read", {"whole": whole, "held": False}) if whole is not None else None; st.note(id, "lessons", [SOURCE] if since else [])
            st.db.execute("update items set made = ? where id = ?", (TOLD_AT + (1 if since else -1) * (n + 1), id))
        st.db.close()
    def reads(self, *instead):
        """The model that counts finds the fault by a word, and nothing that returns; `instead` are its first answers to a counting, None for its own."""
        turns = list(instead)
        def engine(app, job, brief, inputs):
            if brief != service.WATCH_ASKED: return kinds()
            self.shown.append([one["id"] for one in inputs]); self.fault = inputs[0]["text"]; answer = turns.pop(0) if turns else None; answer = answer() if callable(answer) else answer
            if isinstance(answer, Exception): raise answer
            return [{"kind": "item", "content": {"has": [one["id"] for one in inputs[1:] if "penguins" in one["text"]]}}] if answer is None else answer
        return engine
    def go(self, *instead, room=None, **others):
        reader = self.reads(*instead); self.shown.clear()
        if room: reader.room = room
        return service.study(self.home, "example", "fix", {"plain": reader, **others})
    def one(self, source=SOURCE): return next(one for one in service.lessons(self.home) if one["source"] == source)
    def rows(self, source=SOURCE):
        st = self.home.state()
        try: return {item: (bool(since), None if had is None else bool(had)) for item, since, had in st.db.execute("select item, since, had from watched where source = ?", (source,))}
        finally: st.db.close()

    def test_what_the_count_says_and_when_it_proposes_to_take_the_lesson_away(self):
        for before, since, retire, words in (((4, 8), (5, 10), True, "its fault: 4 of 8 changes before it, 5 of 10 since; no fewer since: the owner may take it away: nyx lesson lesson-o retire"), ((4, 8), (6, 10), True, "no fewer since"), ((4, 8), (1, 10), False, "its fault: 4 of 8 changes before it, 1 of 10 since; fewer since"),
                                             ((4, 8), (9, 9), False, "9 of 9 since; with fewer than 10 since, too few to tell"), ((0, 0), (4, 10), False, "nothing was counted from before it, so whether it helps can't be told"), ((0, 8), (0, 10), False, "the reviews can't tell whether it helps")):
            with self.subTest(before=before, since=since):
                self.setUp(); self.lesson(); self.changes(*before, False); self.changes(*since, True); self.go(); one = self.one()
                self.assertEqual((tuple(one["before"]), tuple(one["since"]), one["retire"], one["state"]), (before, since, retire, "told")); self.assertIn(words, one["watched"])
                for view in self.views(): self.assertIn(one["watched"], view)
                self.assertEqual('class="tag open">its fault' in self.page(), retire)
    def test_only_a_change_whose_maker_was_told_counts_as_since_and_a_clean_one_is_not_asked_about(self):
        self.lesson(); self.changes(1, 2, False); self.changes(0, 2, True, lines=[]); st = self.home.state()
        for id, found_, told in (("late-not-told", HAD, []), ("late-not-known", HAD, None), ("not-reviewed", None, [SOURCE]), ("early-not-known", HAD, None)):
            st.add_item(id, "example", "fix", "pull-request", {"title": id}, ""); st.db.execute("update items set made = ? where id = ?", (TOLD_AT - 9 if "early" in id else TOLD_AT + 9, id))
            if found_ is not None: st.note(id, "found", found_); st.note(id, "read", {"whole": True, "held": False})
            if told is not None: st.note(id, "lessons", told)
        st.db.close(); self.go(); self.assertEqual([sorted(one) for one in self.shown], [["00000000", "00000001", "fault"]]); self.assertEqual(self.fault, "it forgets the penguins")
        self.assertEqual(self.rows(), {"00000000-before": (False, True), "00000001-before": (False, False), "00000002-since": (True, False), "00000003-since": (True, False)})
        self.assertEqual(self.go()[0].split(":")[0], "counted lesson-o"); self.assertEqual(self.shown, []); self.assertEqual(len(self.rows()), 4)   # nothing is counted twice, nor asked again
        lines = [line for line in service.log(self.home, limit=None) if line.get("result") == "counted"]; self.assertEqual([(line["item"], line["count"], line["engine"]) for line in lines], [(SOURCE, 4, "plain")])
    def test_the_fault_of_a_studied_lesson_is_the_kind_it_was_proposed_for(self):
        self.lesson(verdict="advice", text="Ask for an empty tank."); self.changes(1, 1, False); st = self.home.state(); st.note(SOURCE, "fault", {"kind": "no penguins", "changes": ["x"]}); st.db.close(); self.go(); self.assertEqual(self.fault, "no penguins")
    def test_a_study_that_broke_off_goes_on_where_it_ended(self):
        stop = lambda: service.stop(self.home, "the-owner") and None
        for name, second, end in (("it fails", engines.Failed("it gave up"), "not counted: the engine gave no answer (Failed)"), ("no list", [{"kind": "item", "content": {"has": "all"}}], "not counted: the answer was not in the form asked for"), ("words", "none", "not counted: the answer was not in the form asked for"),
                                  ("one it was not shown", [{"kind": "item", "content": {"has": ["99999999"]}}], "not counted: the answer was not in the form asked for"), ("one it was shown and one not", lambda: [{"kind": "item", "content": {"has": [self.shown[-1][1], "99999999"]}}], "not counted: the answer was not in the form asked for"), ("no id", [{"kind": "item", "content": {"has": [["x"]]}}], "not counted: the answer was not in the form asked for")):
            with self.subTest(name):
                self.setUp(); self.lesson(); self.changes(3, service.STUDIED + 5, False); said = self.go(None, second, room=900000); self.assertIn(end, said); self.assertEqual([len(one) - 1 for one in self.shown], [service.STUDIED, 5]); self.assertEqual(len(self.rows()), service.STUDIED)
                self.go(room=900000); self.assertEqual([len(one) - 1 for one in self.shown], [5]); self.assertEqual(self.one()["before"], [3, service.STUDIED + 5])
        with self.subTest("a stop"):
            self.setUp(); self.lesson(); self.changes(3, service.STUDIED + 5, False); said = self.go(lambda: stop(), room=900000); self.assertTrue(said[-1].startswith("stopped: "), said); self.assertEqual((len(self.shown), len(self.rows())), (1, service.STUDIED))
            service.resume(self.home, "the-owner"); self.go(room=900000); self.assertEqual([len(one) - 1 for one in self.shown], [5])
    def test_what_is_asked_fits_the_engines_room(self):
        self.lesson(); self.changes(12, 12, False, lines=CLEAN); st = self.home.state(); st.note("00000000-before", "found", ["- x.py: penguins \n" * 2000]); st.db.close(); sizes, real = [], self.reads()
        def reader(app, job, brief, inputs): sizes.append(len(brief) + len(json.dumps(inputs))); return real(app, job, brief, inputs)
        reader.room = 2000; service.study(self.home, "example", "fix", {"plain": reader}); self.assertEqual((self.one()["before"], self.one()["unclear"]), ([11, 11], 0)); self.assertGreater(len(self.shown), 1); self.assertLessEqual(max(sizes[:len(self.shown)]), 2000)
    def test_what_was_reviewed_in_part_is_left_out_of_both_shares_also_where_the_fault_was_found(self):
        for name, whole in (("in part", False), ("not known", None)):
            with self.subTest(name):
                self.setUp(); self.lesson(); self.changes(4, 8, False); self.changes(1, 10, True); self.changes(2, 5, True, whole=whole); self.changes(0, 3, False, lines=[], whole=whole); self.go(); one = self.one()
                self.assertEqual((one["before"], one["since"], one["unclear"]), ([4, 8], [1, 10], 8)); self.assertEqual(sum(len(shown) - 1 for shown in self.shown), 18); words = "its fault: 4 of 8 changes before it, 1 of 10 since, and 8 left out, since they are not known to be reviewed in whole; fewer since"; self.assertEqual(one["watched"], words)
                for view in self.views(): self.assertIn(words, view)
                self.go(); self.assertEqual(self.shown, [])   # it stays not known, and is never asked about
    def test_findings_too_long_for_one_model_are_said_and_left_for_another(self):
        for lines in (["- x.py: slow \n" * 2000], ["- x.py: penguins \n" * 2000]):
            self.setUp(); self.lesson(); self.changes(0, 1, False, lines=lines); said = self.go(room=2000); self.assertEqual((self.rows(), self.shown), ({}, [])); self.assertIn("not counted: what reviews found in 1 change(s) is longer than plain can read at once", said)
            said = self.go(room=900000); self.assertEqual(self.one()["before"], ["penguins" in lines[0], 1]); self.assertFalse(any("can read at once" in line for line in said))
    def test_what_was_counted_for_other_words_is_not_kept_for_the_new_ones(self):
        for name, others in (("other words", lambda: self.lesson(text="other words")), ("gone", lambda: (st := self.home.state()).lesson_dropped(SOURCE) or st.db.close()), ("gone and told anew", lambda: (st := self.home.state()).lesson_dropped(SOURCE) or st.db.close() or self.lesson(told_at=TOLD_AT + 50))):
            with self.subTest(name):
                self.setUp(); self.lesson(); self.changes(3, service.STUDIED + 5, False); said = self.go(lambda: others() and None, room=900000); self.assertEqual((self.rows(), len(self.shown)), ({}, 1)); self.assertIn("not counted: the lesson changed while its fault was counted", said)
                self.assertEqual([line for line in service.log(self.home, limit=None) if line.get("result") == "counted"], [])
    def test_that_a_lesson_changed_is_said_only_where_it_did(self):
        def another():   # a study beside this one counts the same changes first
            st = self.home.state(); (lesson,) = st.lessons(); [st.lesson_watched(lesson, item["id"], False, True) for item in st.items()]; st.db.close()
        self.lesson(); self.changes(2, 3, False); said = self.go(another); self.assertFalse(any("changed while" in line for line in said), said); self.assertEqual(len(self.rows()), 3)
    def test_other_words_take_the_count_away_and_being_told_again_keeps_the_first_time(self):
        self.lesson(told_at=None); first = self.one()["told_at"]; self.assertGreater(first, 0); self.changes(1, 2, False); self.go(); self.assertEqual(len(self.rows()), 2)
        for status in ("retired", "told"): st = self.home.state(); st.lesson_decided(SOURCE, status, "the-owner"); st.db.close(); self.assertEqual((self.one()["told_at"], len(self.rows())), (first, 2))
        self.lesson(status=None, told_at=None); self.assertEqual((self.one()["told_at"], len(self.rows())), (first, 2))   # the same words again change nothing
        self.lesson(text="other words", status=None, told_at=None); self.assertEqual((self.one()["told_at"], self.rows(), self.one()["watched"]), (0, {}, ""))
        self.changes(1, 2, False); self.lesson(text="other words"); self.go(); self.assertTrue(self.rows()); st = self.home.state(); st.lesson_dropped(SOURCE); st.db.close(); self.assertEqual(self.rows(), {})
    def test_praise_and_what_is_not_told_are_not_counted(self):
        self.changes(2, 3, False); self.lesson("praise", "right"); self.lesson("retired", status="retired"); self.lesson("waits", status=None, told_at=None); self.lesson("expired"); st = self.home.state(); st.db.execute("update lessons set written = 'before' where source = 'expired'"); st.db.close(); self.go()
        self.assertEqual(self.shown, []); self.assertEqual({source: self.one(source)["watched"] for source in ("praise", "retired", "waits", "expired")}, {"praise": "it tells what was right, so no fault is counted", "retired": "", "waits": "", "expired": ""}); self.assertFalse(any(one["retire"] for one in service.lessons(self.home)))
    def test_a_record_from_before_says_that_it_is_not_known_when_it_was_told(self):
        self.lesson(); self.changes(2, 3, False); st = self.home.state(); st.db.execute("alter table lessons drop column told_at"); st.db.execute("drop table watched"); st.db.close(); self.go()
        self.assertEqual(self.shown, []); self.assertEqual(self.one()["watched"], "when it was first told is not known, so nothing is counted: nyx lesson lesson-o tell sets it"); self.assertEqual(service.lesson(self.home, SOURCE, "tell", "the-owner")["result"], "told"); self.go(); self.assertEqual(self.one()["before"], [2, 3])
    def test_no_engine_outside_is_asked_and_no_word_of_a_finding_is_kept(self):
        self.host(test_flow.HOST + FAR); self.lesson(); self.changes(2, 3, False); self.go(far=lambda *any: self.fail("an engine outside was asked")); self.assertEqual(len(self.rows()), 3)
        st = self.home.state(); kept = str(st.db.execute("select * from watched").fetchall()); st.db.close()
        for words in ("penguins", "tank", "slow"): self.assertNotIn(words, kept); self.assertNotIn(words, self.home.ledger.read_text())
    def test_a_change_keeps_which_lessons_its_maker_was_told(self):
        from test_reviewed_before import FINDING
        near = test_flow.HOST + WISE
        def nothing(app, job, brief, inputs, folder): return "nothing to do"
        for name, host, coders, ids, calls in (("told", near, {"coder": self.coder()}, [SOURCE], 2), ("the one behind, outside and not named", near.replace("[applications.example]\n", '[engines.master]\nkind = "coding"\nruns = "outside"\nmonthly_cap = 50\ncommand = ["true"]\n[applications.example]\nspare = {fix = "master"}\nengines = {fix = "coder"}\n'), {"coder": nothing, "master": self.coder()}, [], 2)):
            with self.subTest(name):
                self.setUp(); self.settings("[jobs.critic]", test_study_returns.DATA + "[jobs.critic]"); self.host(host); self.lesson()
                self.happened({"plain": test_flow.analyst, "wise": self.wise(found(FINDING), found()), **coders}); (pull,) = [one for one in self.state_items() if one["kind"] == "pull-request"]
                self.assertEqual(len(self.coded), calls); self.assertEqual((self.noted(pull["id"], "lessons"), len(self.noted(pull["id"], "found"))), (ids, 1))   # a revision came after it, and changed nothing of that


if __name__ == "__main__":
    unittest.main()
