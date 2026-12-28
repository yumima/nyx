# SPDX-License-Identifier: AGPL-3.0-only
"""The page says how things are, the same in every view: what rests is not broken, what is skipped is not failed, a tick is for work that went out, and what is decided stands in the order it is decided in."""
import datetime, pathlib, re, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import chief, nyx, run, service, suggest, ui
import test_page_chief, test_suggest_shown

GONE = "engine 'far': 2 of 2 spent this month"


class Words(unittest.TestCase):
    def test_a_month_that_is_used_up_is_one_sentence_however_it_is_refused(self):
        said = f"far has used its 2 runs for this month. It starts again on {run.begins_again()}, or now if you raise its monthly_cap."
        for why in (GONE, "engine 'far': asked 2 of 2 times this month"): self.assertEqual(service.resting(why), said)
        self.assertIn("its 1 run for this month and this application.", service.resting("application 'shop': asked engine 'far' 1 of 1 times this month, its own monthly_cap"))
        for why in ("", None, "no model engine is set up", "engine 'far': 0 of 0 spent this month"): self.assertEqual(service.resting(why), "", why)   # no month lifts a limit of 0
        self.assertEqual(ui.why_not("no model engine is set up"), "no model engine is set up")
    def test_the_words_are_those_the_guard_and_the_run_write(self):
        self.assertIn("{spent} of {cap} spent this month", (pathlib.Path(nyx.__file__).parent / "guard.py").read_text())
        st = unittest.mock.Mock(asked_since=lambda *any: 3); self.assertTrue(service.resting(run.over(st, "shop", "far", 3)))
    def test_the_first_of_the_next_month_is_told_at_every_months_end(self):
        class Day(datetime.date): pass
        for day, told in ((Day(2027, 1, 31), "February 1"), (Day(2026, 12, 1), "January 1"), (Day(2028, 2, 29), "March 1")):
            with unittest.mock.patch.object(run.datetime, "date", unittest.mock.Mock(today=lambda day=day: day)): self.assertEqual(run.begins_again(), told)
    def test_a_job_whose_engine_rests_is_neither_broken_nor_without_one(self):
        about = {"ran": 1.0, "ok": False, "last": "skipped: " + GONE}
        self.assertEqual((service.standing(about, GONE), service.standing(about, "no model engine is set up"), service.standing(about, GONE, True)), ("resting", "no engine", "working"))
        self.assertEqual((ui.STANDS["resting"], ui.STANDS["skipped"], ui.STANDS.get("failed", "wrong")), ("skip", "skip", "wrong"))
    def test_only_a_pair_of_backticks_on_one_line_is_code_and_all_is_escaped(self):
        self.assertEqual(ui.coded("run `a<b>` now, `not\nthis`"), "run <code>a&lt;b&gt;</code> now, `not\nthis`")


class Shown(test_suggest_shown.Shown):
    def record(self, work):
        st = self.home.state()
        try: return work(st)
        finally: st.db.close()
    def test_each_run_shows_how_it_came_out(self):
        self.record(lambda st: (st.run_ended("example", "notes", True, 1.0), st.run_ended("example", "notes", False, 1.0, came="skipped"), st.run_ended("example", "notes", False, 1.0, came="failed"), st.run_ended("example", "notes", False, 1.0)))
        self.assertEqual([one["came"] for one in self.record(lambda st: st.last_runs("example", "notes"))], ["worked", "skipped", "failed", ""])
        body = self.ask("GET", "/?view=agents")[1]
        for dot, said in (("fine", "did its work"), ("skip", "was skipped · 1 s"), ("wrong", "broke off"), ("skip", "was skipped or broke off: which is not known")): self.assertIn(f'<span class="dot {dot}" title="{said}', body)
        self.assertEqual(body.count('<rect class="bar wrong"'), 1); self.assertEqual(body.count('<rect class="bar skip"'), 2)
    def test_a_run_that_is_skipped_and_one_that_breaks_off_are_kept_apart(self):
        run.cycle(self.home, {}); self.assertEqual({one["came"] for one in self.record(lambda st: st.last_runs("example", "notes"))}, {"skipped"})
        def broken(*any): raise TimeoutError
        (self.app / "more.txt").write_text("x"); self.commit("more"); run.cycle(self.home, {"plain": broken}); self.assertEqual(self.record(lambda st: st.last_runs("example", "notes"))[-1]["came"], "failed")
    def test_how_the_last_run_came_out_is_how_the_job_stands(self):
        about = {"ran": 1.0, "ok": False, "last": "skipped: TimeoutError"}
        self.assertEqual([service.standing(about | {"came": came}, "") for came in ("failed", "skipped", "worked", "")], ["broke off", "skipped", "skipped", "skipped"]); self.assertEqual(service.standing(about | {"ok": True, "came": "skipped"}, ""), "skipped")
        def broken(*any): raise TimeoutError
        run.cycle(self.home, {"plain": broken}); (job,) = [one for one in service.agents(self.home) if one["job"] == "notes"]; self.assertEqual((job["state"], job["came"]), ("broke off", "failed"))
        for view in ("pipeline", "agents"): self.assertIn("broke off: TimeoutError", self.ask("GET", f"/?view={view}")[1]); self.assertNotIn("skipped: TimeoutError", self.ask("GET", f"/?view={view}")[1])
        self.record(lambda st: st.ran("example", "notes", job["ran"] + 1e6, ok=True)); self.assertEqual({one["job"]: one["state"] for one in service.agents(self.home)}["notes"], "idle")   # it looked again and found nothing new: that run stands in no list
    def test_a_limit_or_a_stop_that_ends_a_run_on_its_way_is_no_fault(self):
        for end, came in ((run.LIMIT, "skipped"), (run.HALTED, "skipped"), (run.LOST, "failed"), (run.UNREADY, "failed")):
            with unittest.mock.patch.object(run, "work", side_effect=run.because(end, "engine 'far': asked 2 of 2 times this month")): run.cycle(self.home, {}, only=("example", "notes"))
            self.assertEqual(self.record(lambda st: st.last_runs("example", "notes"))[-1]["came"], came, end)
    def test_a_limit_of_a_month_that_is_over_is_told_as_what_was(self):
        about = {"came": "skipped", "last": "skipped: " + GONE}; self.assertEqual(service.lately(about), "skipped: far had used its 2 runs for that month")
        self.assertEqual(service.lately({"came": "skipped", "last": "skipped: engine 'far': 0 of 0 spent this month"}), "skipped: engine 'far': 0 of 0 spent this month")
        with unittest.mock.patch.object(run, "work", return_value="skipped: " + GONE), unittest.mock.patch.object(service, "log", return_value=[{"app": "example", "job": "notes", "stage": "decide", "result": "skipped", "reason": GONE, "ts": 1.0}]):
            run.cycle(self.home, {}, only=("example", "notes"))
            for path in ("/?view=pipeline", "/?view=agents", "/?app=example&box=job%2Fnotes"): body = self.ask("GET", path)[1]; self.assertIn("far had used its 2 runs for that month", body, path); self.assertNotIn("It starts again on", body, path)
    def test_the_month_that_is_used_up_is_the_reason_where_another_engine_could_never_do_the_job(self):
        far = '\n[engines.far]\nkind = "model"\nruns = "outside"\nstrong = true\nmonthly_cap = %d\nurl = "https://far.example/v1"\nmodel = "m"\n'
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text().replace("[jobs.notes]\n", "[jobs.notes]\nstrong = true\n").replace("code_may_leave = false", "code_may_leave = true")); self.commit("strong")
        config = run.applications(self.home)["example"].config; ready = {"far": lambda *any: [], "plain": lambda *any: []}; self.assertTrue(config["jobs"]["notes"]["strong"])
        config["visibility"] = "public"
        for cap, asked, told in ((2, 2, GONE), (0, 0, "has not called engine 'plain' strong")):
            self.host(far % cap, strong=False); host = self.home.host(); host["engines"] = {name: host["engines"][name] for name in ("far", "plain")}
            st = unittest.mock.Mock(asked_since=lambda *any: asked); engine, why = run.choose(ready, "notes", config, host, st, "example"); self.assertIsNone(engine); self.assertIn(told, why)
    def test_an_answer_that_opens_a_closed_change_again_is_not_called_a_merge(self):
        one = {"came": suggest.SUGGESTED, "label": service.THERE, "does": "", "why": "It is right.", "wrong_if": "no", "engine": "wise", "measured": "", "cut": "", "careful": []}
        for then, told in ((service.REOPENED, "Suggested: open it again"), ("once merged, Nyx sees it by itself", "Suggested: merge it")): self.assertIn(told, ui.suggested(one | {"then": then}))
        self.keep("p9", "pull-request", {"title": "a change", "branch": "b"}, run.HELD, job="notes"); self.record(lambda st: st.say("closed/p9", "https://code.example/o/r/pull/1"))
        (item,) = [each for each in service.needs(self.home) if each["id"] == "p9"]; self.assertIn(service.REOPENED, [option["does"] for option in item["need"]["options"]])
    def test_a_long_text_is_no_heading_and_is_whole_where_it_is_opened(self):
        words = "It goes on. " * 200; self.keep("long", "item", {"text": words}, run.WAITING, job="notes"); body = self.ask("GET", "/?view=needs")[1]
        (card,) = [one for one in re.findall(r'<section class="wanted">.*?</section>', body, re.S) if "It goes on." in one]; heading = re.search(r"<h2[^>]*>(.*?)</h2>", card, re.S)[1]
        self.assertLess(len(re.sub("<[^>]*>", "", heading)), 125); self.assertIn("All of it", card); self.assertIn(words.strip(), " ".join(card.split("All of it")[1].split()))
    def test_where_the_picture_is_too_wide_a_job_can_still_be_run_and_what_is_read_and_made_is_listed(self):
        listed = re.search(r'<div class="agents listed">(.*?)<div class="scroll drawn">', self.ask("GET", "/?view=pipeline")[1], re.S)[1]
        self.assertIn('aria-label="Run notes now"', listed); self.assertNotIn("<form", "".join(re.findall(r"<a .*?</a>", listed, re.S)))   # beside the link, never inside it
        self.assertIn(">code</a>", re.search(r">Reads .*?</p>", listed)[0]); self.assertIn("box=", re.search(r">Makes .*?</p>", listed)[0])
    def test_what_the_pipeline_opens_by_itself_is_shown_with_its_verdict(self):
        self.keep("one", "item", {"title": "a plan"}, run.WAITING, job="notes"); self.assertIn("Was this right?", self.ask("GET", "/?view=pipeline")[1])
        service.judge(self.home, "one", "wrong", "not this", "the-owner"); body = self.ask("GET", "/?view=pipeline")[1]; self.assertNotIn("Was this right?", body); self.assertIn("Judged wrong by the-owner: not this.", body)
    def test_a_job_that_rests_says_until_when_in_every_view_and_once_over_the_agents(self):
        self.host('\n[engines.far]\nkind = "model"\nruns = "outside"\nmonthly_cap = 2\nurl = "https://far.example/v1"\nmodel = "m"\n')
        with unittest.mock.patch.object(run, "choose", side_effect=lambda *any, **more: (None, GONE)):
            agents, pipeline, system = (self.ask("GET", f"/?view={view}")[1] for view in ("agents", "pipeline", "system"))
        self.assertEqual(agents.count("far has used its 2 runs for this month."), 1); self.assertIn(" wait", agents); self.assertNotIn("no engine", agents + pipeline); self.assertNotIn("spent this month", agents + pipeline)
        self.assertIn(f"rests until {run.begins_again()}", pipeline); self.assertIn('<span class="tag">far</span>', pipeline); self.assertRegex(re.search(r">far</b>.*?</div>", system)[0], "does: .*example · notes")   # it is its engine all the same
    def test_no_count_of_a_card_is_cut_off_by_its_edge(self):
        node = {"id": "job/notes", "name": "notes", "kind": "job", "state": "idle", "problem": "", "last": "", "open": 0, "right": 9, "wrong": 0, "engine": "plain", "mode": "draft", "schedule": "nightly", "ran": 1.0, "column": 0}
        high = lambda **more: int(re.search(r'<rect class="card job"[^>]* height="(\d+)"', ui.drawn({"app": "example", "nodes": [node | more], "edges": []}, "t"))[1])
        self.assertEqual((high(), high(open=1, wrong=4), high(engine="an-engine-with-a-long-name")), (ui.HIGH, ui.HIGH + ui.TAGS, ui.HIGH + ui.TAGS))
    def test_a_report_has_no_tick_and_what_was_merged_has(self):
        self.keep("said", "report", {"text": "2 tests failed"}, run.DONE, job="notes"); self.keep("in", "pull-request", {"title": "a change"}, run.DONE, job="notes")
        dots = {one.title: one.dot for one in ui.pieces(self.home, "example", service.needs(self.home))}; self.assertEqual((dots["2 tests failed"], dots["a change"]), ("", "fine"))
    def test_a_card_stands_in_the_order_it_is_decided_in_and_folds_no_warning(self):
        self.words = test_suggest_shown.says("1", "It is right. " * 20); self.plan("k1", title="Keep the key", spec="Write the key and the token of the shop into its file."); self.look(); body = self.ask("GET", "/?view=needs")[1]
        card = re.search(r'<section class="wanted">.*?</section>', body, re.S)[0]; places = [card.index(one) for one in (">Keep the key</h2>", 'class="closely"', "Suggested: ", 'class="ways"', "All of it")]
        self.assertEqual(places, sorted(places)); self.assertNotIn('class="closely"', "".join(re.findall(r"<details>.*?</details>", card, re.S))); self.assertEqual(card.count("Keep the key</h2>"), 1)
        shown = card.split("<details>")[0]; self.assertLess(len(shown[shown.index("Its reason:"):]), 700); self.assertIn("It is right. " * 19, card)   # in short, and whole where it is opened
    def test_going_to_the_code_host_names_it(self):
        self.assertEqual(ui.there("https://code.example/o/r/pull/1"), "Open on code.example")


class Field(test_page_chief.PageChief):
    def test_the_field_says_that_the_chief_rests_but_not_beside_the_conversation_which_says_it(self):
        stands = {"state": "stopped", "engine": "far", "since": None, "why": GONE, "mend": ""}; told = f"answer before {run.begins_again()}."
        with unittest.mock.patch.object(chief, "standing", return_value=stands):
            for path, there in (("/?only=example&view=done", True), ("/?only=example&view=new", True), ("/?only=example", False)): self.assertEqual(told in self.ask("GET", path)[1], there, path)
            talk = self.talk(); self.assertIn("</span>resting", talk); self.assertIn("far has used its 2 runs for this month.", talk); self.assertIn('<button>Send</button>', self.ask("GET", "/?only=example&view=done")[1])
        self.assertNotIn("can&#x27;t answer", self.ask("GET", "/?only=example&view=done")[1])
        with unittest.mock.patch.object(chief, "standing", return_value=stands | {"why": "no engine is named"}): self.assertIn("The chief can&#x27;t answer now: no engine is named.", self.ask("GET", "/?only=example&view=done")[1])
    def test_a_new_asking_shows_how_the_chief_stands_and_nothing_of_what_was_said(self):
        self.send("What is it?"); self.over(); body = self.ask("GET", "/?only=example&view=new")[1]; self.assertIn("part=head", body)
        head = self.ask("GET", "/chief?only=example&part=head")[1]; self.assertIn("<b>Chief</b>", head); self.assertNotIn("What is it?", head); self.assertNotIn("/chief-clear", head); self.assertIn("What is it?", self.talk())


def load_tests(loader, found, pattern):
    """Of the classes these build on, their own tests are run where they stand."""
    return unittest.TestSuite(loader.loadTestsFromName(name, case) for case in (Words, Shown, Field) for name in vars(case) if name.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
