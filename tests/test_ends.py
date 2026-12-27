# SPDX-License-Identifier: AGPL-3.0-only
"""How each piece of work ended, in one of seven kinds set by code from what happened, and what a merged change cost: said alike in every view, and as not known where it is not."""
import ast, contextlib, io, json, pathlib, sys, threading, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, connectors, engines, ledger, nyx, run, service, session, state, ui
import test_again, test_flow, test_got_nowhere, test_reviewed_before, test_revisions

LOCAL = '[engines.coder]\nkind = "coding"\nruns = "local"'
DATA = "[data]\ncode_may_leave = true\nbusiness_data_may_leave = true\n[build]"
BUILD, PLAN, ALL = ("example", "build"), ("example", "plan"), ("example", "")


def breaks(app, job, brief, inputs, folder): (pathlib.Path(folder) / "broken.txt").write_text("x"); return "all done"
def rogue(app, job, brief, inputs, folder): (pathlib.Path(folder) / ".nyx/app.toml").write_text("looser"); return test_flow.coder(app, job, brief, inputs, folder)
def cut_off(app, job, brief, inputs): raise engines.CutOff(engines.CUT)
def some(found): return {name: count for name, count in found["kinds"].items() if count}


class Base(test_got_nowhere.Base):
    def ended(self, which=BUILD): return service.ends(self.home).get(which) or service.no_end()
    def newest(self): return next(line for line in reversed(service.log(self.home, limit=None)) if line.get("end"))
    def is_one(self, kind, which=BUILD):
        found = self.ended(which); self.assertEqual((some(found), found["unknown"]), ({kind: 1}, 0)); self.assertEqual((self.newest()["end"], found["last"]["end"]), (kind, kind))
    def ask_plan(self, engine=lambda *given: []):
        service.ask(self.home, "example", "plan", "add the file", "the-owner"); run.cycle(self.home, {"plain": engine}, only=PLAN)
    def host(self, text): (self.home.config / "host.toml").write_text(text)
    def outside(self, cap): self.settings("[build]", DATA); self.host(test_flow.HOST.replace(LOCAL, LOCAL.replace('"local"', f'"outside"\nmonthly_cap = {cap}')))
    def breakable(self): self.settings('"echo all good"', '"test ! -f broken.txt"')
    def proves(self, blocked=False):
        if blocked: self.settings("prepare = []", 'prepare = ["false"]')
        self.settings("[jobs.build]", "[jobs.build]\nproof = true"); self.asking(); self.build()
    def merge(self, reason="merged"):
        pull = next(one for one in self.pulls() if one["status"] != run.DONE); self.record(lambda st: st.set_item(pull["id"], run.DONE, reason)); return pull["id"]
    def rows(self): return self.record(lambda st: st.askings())
    def cost(self, engine="coder", which=BUILD): return next(one for one in service.by_engine(self.home)[which] if one["engine"] == engine)["cost"]
    def engine_line(self, engine="coder"): (line,) = [line for line in service.report_lines(self.home) if line.startswith(f"  with {engine}: ")]; return line
    def session(self, *lines):
        lines, said = [*lines, "/quit"], []; session.run(self.home, lambda prompt: lines.pop(0), said.append); return "\n".join(said)


class Ends(Base):
    def test_each_end_is_set_from_what_happened_and_counted_once(self):
        def made(): self.asking(); self.build()
        def proposes_nothing(): self.ask_plan()
        def changes_nothing(): self.asking(); self.build(test_again.idle)
        def no_engine(): run.cycle(self.home, {}, only=BUILD)
        def tests_not_let_run(): self.host(test_flow.HOST.replace('tests = "open"\n', "")); run.cycle(self.home, {"plain": test_flow.analyst}, only=("example", "finder"))
        def main_branch_fails(): self.proves()
        def month_spent(): self.outside(1); self.asking(); self.record(lambda st: st.start("example", "asked coder")); self.build()
        def own_cap_spent(): self.outside(9); path = self.home.config / "host.toml"; path.write_text(path.read_text() + "monthly_cap = 1\n"); self.asking(); self.record(lambda st: st.start("example", "asked coder")); self.build()
        def day_spent(): self.settings("[jobs.plan]", "[limits]\ncoding_tasks_a_day = 1\n[jobs.plan]"); self.asking(); self.record(lambda st: st.start("example", "coding")); self.build()
        def fails(): self.asking(); self.failing()
        def breaks_tests(): self.breakable(); self.asking(); self.build(breaks)
        def refused(): self.asking(); self.build(rogue); self.assertEqual(self.pulls()[0]["status"], "refused")
        def cut_twice(): self.ask_plan(cut_off)
        def away(): self.asking(); self.failing(1, engines.Away("the model answered 503"))
        def source_unread():
            self.settings("[jobs.plan]", '[sources.inbox]\nconnector = "folder"\nlocation = "inbox"\n[jobs.plan]'); self.settings('reads = ["owner"]\nmakes = ["item"]', 'reads = ["inbox"]\nmakes = ["item"]')
            with unittest.mock.patch.object(connectors, "reading", side_effect=OSError("down")): run.cycle(self.home, {"plain": lambda *given: []}, only=PLAN)
        def not_made_ready(): self.proves(blocked=True)
        def stop(): service.stop(self.home, "the-owner"); run.cycle(self.home, {})
        for does, kind, which in ((made, run.WELL, BUILD), (proposes_nothing, run.EMPTY, PLAN), (changes_nothing, run.EMPTY, BUILD), (no_engine, run.OWNERS, BUILD), (tests_not_let_run, run.OWNERS, ("example", "finder")), (main_branch_fails, run.OWNERS, BUILD),
                                  (month_spent, run.LIMIT, BUILD), (own_cap_spent, run.LIMIT, BUILD), (day_spent, run.LIMIT, BUILD), (fails, run.LOST, BUILD), (breaks_tests, run.LOST, BUILD), (refused, run.LOST, BUILD), (cut_twice, run.LOST, PLAN),
                                  (away, run.UNREADY, BUILD), (source_unread, run.UNREADY, PLAN), (not_made_ready, run.UNREADY, BUILD), (stop, run.HALTED, ALL)):
            with self.subTest(does.__name__): self.tearDown(); self.doCleanups(); self.setUp(); does(); self.is_one(kind, which)
    def test_a_run_of_which_nothing_could_be_taken_got_nowhere(self):
        for name, answer, settings in (("refused by the form", {"kind": "item", "content": {"title": "x", "files": "all"}}, ""), ("no shape", "words", ""), ("refused by the guard", {"kind": "item", "content": {"title": "x"}}, "refused")):
            with self.subTest(name):
                self.tearDown(); self.doCleanups(); self.setUp()
                with unittest.mock.patch.object(run, "propose", lambda *given: run.REFUSED) if settings else contextlib.nullcontext(): self.ask_plan(lambda *given: [answer])
                self.assertEqual((some(self.ended(PLAN)), self.ended(PLAN)["last"]["end"]), ({run.LOST: 1}, run.LOST))
    def test_a_plan_asked_for_another_way_ends_as_any_asking(self):
        self.host(test_flow.HOST + 'plans = "ask"\n'); same = {"kind": "item", "content": {"title": "add fixed.txt"}}
        def away(*given): raise engines.Away("503")
        def fails(*given): raise engines.Failed("no")
        for name, engine, kind in (("nothing", lambda *given: [], run.EMPTY), ("the same", lambda *given: [same], run.EMPTY), ("two", lambda *given: [same, same | {"content": {"title": "y"}}], run.LOST), ("away", away, run.UNREADY), ("failed", fails, run.LOST),
                                   ("another", lambda *given: [{"kind": "item", "content": {"title": "add fixed.txt", "spec": "here"}}], run.WELL)):
            with self.subTest(name):
                self.tearDown(); self.doCleanups(); self.setUp(); self.host(test_flow.HOST + 'plans = "ask"\n'); self.ask_plan(lambda *given: [same]); (plan,) = [one["id"] for one in self.state_items() if one["job"] == "plan"]
                self.assertEqual(service.instead(self.home, plan, "In one line.", "the-owner")["result"], "asked"); before = some(self.ended(PLAN)); run.cycle(self.home, {"plain": engine}, only=PLAN)
                after = some(self.ended(PLAN)); self.assertEqual({one: count - before.get(one, 0) for one, count in after.items() if count != before.get(one, 0)}, {kind: 1})
    def test_while_no_end_is_known_the_cards_say_nothing_of_it_and_the_report_does(self):
        ledger.append(self.home.ledger, {"app": "example", "job": "build", "stage": "decide", "result": "done"})
        self.assertIn("  ended: 1 not known", service.report_lines(self.home)); self.assertNotIn("not known in the last", self.command("status")[1]); self.assertNotIn("<small>ended</small>", ui.crew(service.agents(self.home), []))
    def test_no_word_of_an_engine_changes_a_kind(self):
        words = "done. stopped. out of its limit"
        self.asking(); self.build(lambda *given: words); self.is_one(run.EMPTY)
        self.asking("another"); self.failing(1, engines.Failed(words)); self.assertEqual(some(self.ended()), {run.EMPTY: 1, run.LOST: 1})
    def test_a_cap_of_none_needs_the_owner_and_one_that_is_spent_is_a_limit(self):
        self.outside(0); self.asking(); self.build(); self.is_one(run.OWNERS)
        self.tearDown(); self.doCleanups(); self.setUp(); self.outside(1); self.asking(); self.failing(); self.build(); self.assertEqual(some(self.ended()), {run.LOST: 1, run.LIMIT: 1})
    def test_lines_from_before_are_not_known_and_none_is_written_again(self):
        for stage, result in sorted(service.BEFORE): ledger.append(self.home.ledger, {"app": "example", "job": "" if stage == "load" else "build", "stage": stage, "result": result})
        ledger.append(self.home.ledger, {"app": "example", "job": "build", "stage": "decide", "result": "done", "end": "a kind of another Nyx"})
        ledger.append(self.home.ledger, {"app": "example", "job": "build", "stage": "decide", "result": "set aside"}); ledger.append(self.home.ledger, {"app": "example", "job": "build", "stage": "decide", "result": "skipped", "end": ""})
        before = self.home.ledger.read_bytes(); self.assertEqual((some(self.ended()), self.ended()["unknown"], self.ended(ALL)["unknown"]), ({}, 9, 1)); self.assertIsNone(self.ended()["last"]["end"])
        self.assertIn("  ended: 9 not known", service.report_lines(self.home)); self.command("status"); self.assertEqual(self.home.ledger.read_bytes(), before); self.assertEqual(ledger.verify(self.home.ledger), [])
    def test_every_line_that_tells_of_an_end_is_given_one(self):
        """Read in the code itself, so that a line added later is not forgotten. No such line is without an `end` for a reason of its own; one that is no end says so with ""."""
        ending, found = service.BEFORE | {("decide", "proposed"), ("decide", "held")}, 0
        for name in ("run.py", "ui.py"):
            for call in ast.walk(ast.parse((pathlib.Path(run.__file__).parent / name).read_text())):
                if not isinstance(call, ast.Call) or "record" not in (getattr(call.func, "id", ""), getattr(call.func, "attr", "")): continue
                given = {one.arg: one.value for one in call.keywords if one.arg}
                results = [one for one in ([given["result"].body, given["result"].orelse] if isinstance(given.get("result"), ast.IfExp) else [given.get("result")])]
                results += [value for more in call.keywords if more.arg is None for table in ast.walk(more.value) if isinstance(table, ast.Dict) for key, value in zip(table.keys, table.values) if getattr(key, "value", None) == "result"]
                if any((getattr(given.get("stage"), "value", None), getattr(result, "value", None)) in ending for result in results):
                    found += 1; self.assertIn("end", given, f"{name}:{call.lineno}")
        self.assertGreaterEqual(found, 16)   # and the search still finds them
    def test_a_standing_condition_is_one_end_and_a_task_set_aside_counts_its_three(self):
        for _ in range(10): run.cycle(self.home, {}, only=BUILD)
        self.is_one(run.OWNERS)
        self.asking(); self.failing(8); self.assertEqual(some(self.ended()), {run.OWNERS: 1, run.LOST: 3})
        self.settings("[jobs.plan]", "[limits]\ncoding_tasks_a_day = 1\n[jobs.plan]"); self.asking("another")
        for _ in range(10): self.build()
        self.assertEqual(some(self.ended()), {run.OWNERS: 1, run.LIMIT: 1, run.LOST: 3})
    def test_a_condition_that_a_try_ends_in_counts_at_each_try(self):
        self.host(test_flow.HOST.replace('tests = "open"\n', ""))
        for _ in range(3): run.cycle(self.home, {"plain": test_flow.analyst}, only=("example", "finder"))
        self.assertEqual(some(self.ended(("example", "finder"))), {run.OWNERS: 3})
    def test_of_two_tasks_that_fail_beside_each_other_both_are_counted(self):
        self.outside("50\nat_once = 2"); self.asking("one"); self.asking("two"); together = threading.Barrier(2, timeout=20)
        def fails(*given): together.wait(); raise engines.Failed("no")
        self.build(fails); self.assertEqual(some(self.ended()), {run.LOST: 2})
    def test_an_asking_out_of_time_that_ends_its_run_too_is_one_end(self):
        def late(*given): raise engines.Late("its time was up")
        self.ask_plan(late); self.is_one(run.LOST, PLAN)

    def test_every_view_says_the_same(self):
        self.asking(); self.failing(); self.build(); one, words = self.ended(), "1 done, 1 got nowhere"; self.assertEqual(service.ends_words(one), words)
        ledger.append(self.home.ledger, {"app": "another", "job": "build", "stage": "decide", "result": "done", "end": run.WELL})
        week = f"build: ended {words} in the last 7 days"
        for lines in (service.report_lines(self.home), service.report_lines(self.home, app="example")): self.assertIn(f"  ended: {words}", lines)
        self.assertIn(week, self.command("status")[1]); self.assertIn(f"\n  {week}\n", self.command("status", "example")[1])
        self.assertIn(week, self.session("/status")); self.assertIn(f"ended {words} in the last 7 days", self.session("/dashboard"))
        self.assertIn(f"<small>ended</small> {words} in the last 7 days", ui.crew(service.agents(self.home), [])); self.assertIn(f"<dt>ended</dt><dd>{words} in the last 7 days</dd>", ui.boxed(service.detail(self.home, "example", "job/build")))
        for query in ({}, {"app": ["example"]}):
            self.assertEqual(api.answer(self.home, "/status", query)["applications"]["example"]["ends"]["build"], one); self.assertEqual(api.answer(self.home, "/report", query)["ends"][BUILD], one)
        self.assertEqual({each["job"]: each["ends"] for each in api.answer(self.home, "/agents", {})}["build"], one)
        self.assertIn(("another", "build"), api.answer(self.home, "/report", {})["ends"]); self.assertEqual({app for app, _ in api.answer(self.home, "/report", {"app": ["example"]})["ends"]}, {"example"})
    def test_what_cant_be_read_hides_no_other_end(self):
        self.asking(); self.failing(); words = "ended 1 got nowhere"
        with self.home.ledger.open("ab") as file: file.write(b'not a line\n["nor this"]\n')
        self.assertEqual((some(self.ended()), self.ended()["unknown"]), ({run.LOST: 1}, 0)); path, host =self.app / ".nyx/app.toml", self.home.config / "host.toml"; text, kept = path.read_text(), host.read_text()
        host.write_text("owner = "); self.assertIn(words, self.command("status")[1]); self.assertIn("  ended: 1 got nowhere", service.report_lines(self.home)); host.write_text(kept)
        path.write_text(text + "\nodd = = 1\n"); self.commit("broken")
        self.assertIn(words, self.command("status")[1]); self.assertIn(words, self.session("/status")); self.assertIn("  ended: 1 got nowhere", service.report_lines(self.home)); self.assertEqual(some(api.answer(self.home, "/status", {})["applications"]["example"]["ends"]["build"]), {run.LOST: 1})
    def test_an_error_of_pythons_own_with_an_end_is_no_kind(self):
        with self.assertRaises(UnicodeDecodeError) as caught: b"\xff".decode()
        self.assertEqual(run.end_of(caught.exception), run.LOST)   # its `end` is a number
        self.assertEqual([run.end_of(error) for error in (state.Busy(), TimeoutError(), run.because(run.LIMIT, "x"), KeyError())], [run.UNREADY, run.UNREADY, run.LIMIT, run.LOST])
        with unittest.mock.patch.object(engines, "OVER", threading.Event()) as over: over.set(); self.assertEqual([run.end_of(error) for error in (engines.Failed("x"), run.because(run.OWNERS, "x"))], [run.HALTED, run.OWNERS])


class Reviewed(test_reviewed_before.ReviewedBefore):
    locals().update(test_got_nowhere.without_tests(test_reviewed_before.ReviewedBefore))
    def test_a_review_ends_in_a_kind_of_its_own(self):
        found = test_reviewed_before.found; wise = lambda *answers: {"wise": self.wise(*answers)}
        for engines_of, kind in ((wise(found()), run.WELL), (wise("no form"), run.LOST), (wise(engines.Away("503")), run.UNREADY), ({}, run.OWNERS)):
            with self.subTest(kind):
                self.tearDown(); self.doCleanups(); self.setUp(); self.happened({"plain": test_flow.analyst, "coder": self.coder(), **engines_of})
                self.assertEqual([line["end"] for line in service.log(self.home, limit=None) if line.get("stage") == "review"], [kind])   # beside it the critic has runs of its own, which end too
                ended = service.ends(self.home); self.assertIn(kind, some(ended["example", "critic"])); self.assertEqual(some(ended["example", "fix"]), {run.WELL: 1})
    def test_a_review_that_only_a_spent_cap_holds_back_is_out_of_its_limit(self):
        """A strong model made the change. Another strong one is there and was asked its once this month, is not there at all, or may never be asked."""
        def maker(system, turns): return json.dumps({"write": [{"path": "fixed.txt", "content": "fixed\n"}], "summary": "added it"} if "fixed.txt is missing" in str(turns) else {"proposals": []})
        hosts = test_flow.HOST + '[applications.example.engines]\nfix = "maker"\n[engines.maker]\nkind = "model"\nruns = "local"\nstrong = true\n'
        other = test_reviewed_before.WISE.replace('"local"', '"outside"\nmonthly_cap = 1')
        for name, more, kind in (("spent", other, run.LIMIT), ("not there", "", run.OWNERS), ("a cap of 0", other.replace("cap = 1", "cap = 0"), run.OWNERS)):
            with self.subTest(name):
                self.tearDown(); self.doCleanups(); self.setUp(); self.host(hosts + more)
                st = self.home.state(); st.start("example", "asked wise"); st.db.close()
                self.happened({"plain": test_flow.analyst, "maker": engines.asking(maker, engines.ROOM), **({"wise": self.wise(test_reviewed_before.found())} if more else {})})
                (line,) = [line for line in service.log(self.home, limit=None) if line.get("stage") == "review"]
                self.assertEqual((line["result"], line["end"], self.given), ("skipped", kind, [])); self.assertIn("engine 'maker' made the change", line["reason"])


class Cost(Base):
    def setUp(self):
        super().setUp(); self.clock = [1000.0]; patch = unittest.mock.patch.object(time, "monotonic", lambda: self.clock[0]); patch.start(); self.addCleanup(patch.stop)
    def takes(self, does=test_flow.coder, seconds=600):
        def engine(*given): self.clock[0] += seconds; return does(*given)
        return engine

    def test_every_asking_counts_also_one_that_nothing_came_of(self):
        self.breakable(); self.asking("first"); self.build(self.takes(breaks)); self.assertEqual(service.cost_words(self.cost()), "2 askings, and nothing merged from them yet")
        self.asking("second"); self.build(self.takes()); id = self.merge()
        self.assertEqual(self.cost(), {"askings": 3, "timed": 3, "seconds": 1800.0, "merged": 1, "before": 0, "helped": 0, "helpers": 0}); self.assertEqual([row["item"] for row in self.rows()], ["", "", id])
        self.assertIn("; 3 askings for 1 merged, 3.0 for each, 30 minutes for each", self.engine_line()); self.assertEqual(api.answer(self.home, "/report", {})["by_engine"][BUILD][0]["cost"], self.cost())
    def test_where_nyx_ended_meanwhile_the_time_is_not_known(self):
        self.asking()
        with unittest.mock.patch.object(state.State, "asking_ended", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.build(self.takes())
        self.assertEqual([row["took"] for row in self.rows()], [None]); self.assertEqual((self.cost()["askings"], self.cost()["seconds"]), (1, None))
        self.build(self.takes()); self.merge(); self.assertEqual(service.cost_words(self.cost()), "2 askings for 1 merged, 2.0 for each, at least 10 minutes for each (the time is known of 1 of 2)")
        self.record(lambda st: st.db.execute("update askings set took = null")); self.assertEqual(service.cost_words(self.cost()), "2 askings for 1 merged, 2.0 for each, how much time is not known")
    def test_where_the_record_cant_be_had_the_time_is_not_known_and_the_change_is_kept(self):
        self.asking()
        with unittest.mock.patch.object(state.State, "asking_ended", side_effect=state.Busy): self.build(self.takes())
        self.assertEqual([row["took"] for row in self.rows()], [None]); self.assertEqual(len(self.pulls()), 1)
    def test_an_engine_that_had_no_turn_adds_none_and_a_task_done_twice_adds_two(self):
        self.asking()
        for error in (engines.NotAsked("no key"), run.because(run.LIMIT, "asked 5 of 5 times this month")): self.failing(1, error); self.assertEqual(self.rows(), [])
        self.failing(2); self.assertEqual(len(self.rows()), 2)
        def once(app, job, brief, inputs, folder):   # its first try is not taken, and the second can't be started
            if "You did this task once already" in brief: raise engines.NotAsked("it could not be started")
            return breaks(app, job, brief, inputs, folder)
        self.breakable(); self.build(self.takes(once)); self.assertEqual([row["took"] for row in self.rows()], [0.0, 0.0, 600.0])
    def test_what_was_merged_before_is_not_known_and_an_older_record_gains_the_table(self):
        self.asking(); self.build(); self.merge(); self.record(lambda st: st.db.execute("drop table askings")); self.assertEqual(self.rows(), [])
        words = service.cost_words(self.cost()); self.assertEqual(words, "what its merged changes cost is not known"); self.assertNotIn("0", words); self.assertIn(words, self.engine_line())
        told = json.loads(json.dumps(api.named(api.answer(self.home, "/report", {})), default=str))["by_engine"]["example · build"][0]["cost"]; self.assertIsNone(told["seconds"]); self.assertEqual(told["before"], 1)
        self.asking("another"); self.build(self.takes()); self.merge(); self.assertEqual(service.cost_words(self.cost()), "1 asking for 1 merged, 1.0 for each, 10 minutes for each; of 1 merged, made before this was kept, it is not known")
        self.assertIsNone(self.record(lambda st: (st.turn("example", "plan", "plain", "", "nothing"), service.by_engine(self.home)[PLAN])[1])[0]["cost"])   # a job that is given no coding task
    def test_two_engines_are_counted_apart_and_what_a_person_took_over_is_not_merged(self):
        self.asking("one"); self.build(self.takes()); self.merge(); self.asking("two")
        self.host(test_flow.HOST + 'engines = { build = "other" }\n' + test_got_nowhere.OTHER); run.cycle(self.home, {"coder": test_flow.coder, "other": self.takes(seconds=1200)}, only=BUILD); self.merge(run.TAKEN_OVER)
        self.assertEqual((self.cost(), self.cost("other")), ({"askings": 1, "timed": 1, "seconds": 600.0, "merged": 1, "before": 0, "helped": 0, "helpers": 0}, {"askings": 1, "timed": 1, "seconds": 1200.0, "merged": 0, "before": 0, "helped": 0, "helpers": 0}))
        self.assertIn("1 asking, and nothing merged from them yet", self.engine_line("other"))


class Revised(test_revisions.Revisions):
    locals().update(test_got_nowhere.without_tests(test_revisions.Revisions))
    def test_a_revision_a_reviewer_asked_for_adds_its_asking_and_is_an_end(self):
        self.begun(); self.flow(self.engine()); id = self.item["id"]
        self.assertEqual([row["item"] for row in self.record(lambda st: st.askings())], [id, id]); self.assertEqual(some(service.ends(self.home)["example", "fix"]), {run.WELL: 2})
        self.record(lambda st: st.set_item(id, run.DONE, "merged")); (one,) = service.by_engine(self.home)["example", "fix"]; self.assertTrue(service.cost_words(one["cost"]).startswith("2 askings for 1 merged, 2.0 for each"))
    def test_a_revision_by_another_engine_is_said_with_both(self):
        self.begun(); self.flow(self.engine()); id = self.item["id"]; self.record(lambda st: (st.set_item(id, run.DONE, "merged"), st.db.execute("update askings set engine = 'other' where built = 0")))
        costs = {one["engine"]: service.cost_words(one["cost"]) for one in service.by_engine(self.home)["example", "fix"]}
        self.assertEqual(costs["other"], "1 asking, which went into 1 merged that another engine made"); self.assertTrue(costs["coder"].endswith("; beside them 1 asking of another engine went into those"), costs)
    def test_a_revision_handed_back_ends_as_it_went(self):
        for does, kind in ((lambda *given: "nothing to do", run.EMPTY), (lambda app, job, brief, inputs, folder: (pathlib.Path(folder) / "broken.txt").write_text("x") and "done", run.LOST), (lambda app, job, brief, inputs, folder: (pathlib.Path(folder) / "guarded.txt").write_text("x") and "done", run.LOST)):
            with self.subTest(kind):
                self.tearDown(); self.doCleanups(); self.setUp(); self.settings('"echo all good"', '"test ! -f broken.txt"'); self.settings("refused = []", 'refused = ["guarded.txt"]'); self.begun(); self.flow(self.engine(does))
                self.assertEqual([line["end"] for line in service.log(self.home, limit=None) if line.get("result") == "handed back"], [kind])
    def test_a_revision_of_one_made_before_askings_were_kept_tells_no_whole_cost(self):
        self.begun(); self.record(lambda st: st.db.execute("drop table askings")); self.flow(self.engine()); id = self.item["id"]
        self.assertEqual([(row["item"], row["built"]) for row in self.record(lambda st: st.askings())], [(id, 0)])
        self.record(lambda st: st.set_item(id, run.DONE, "merged")); (one,) = service.by_engine(self.home)["example", "fix"]
        self.assertEqual([one["cost"][name] for name in ("askings", "merged", "before")], [1, 0, 1]); self.assertEqual(service.cost_words(one["cost"]), "1 asking; of 1 merged, made before this was kept, it is not known")


if __name__ == "__main__":
    unittest.main()
