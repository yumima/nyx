# SPDX-License-Identifier: AGPL-3.0-only
"""A judged pull request, or a judged plan, is printed as a case for its job: what the record holds of it, and what it doesn't said as not kept."""
import contextlib, io, json, os, pathlib, re, subprocess, sys, time, tomllib, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import cases, engines, nyx, run, service, state, ui
import test_flow

DONE = ["The price is 12.", "A stop leaves nothing behind."]
FILL = "yours to fill in"


class Judged(test_flow.Fixture):
    settings, happened, asking, state_items = (vars(test_flow.Flow)[name] for name in ("settings", "happened", "asking", "state_items"))
    def setUp(self):
        test_flow.Flow.setUp(self); self.given = []
        self.asking(); self.settings('"test -f fixed.txt", ', ""); self.settings('reads = ["owner"]\nmakes = ["pull-request"]', 'reads = ["owner", "plan"]\nmakes = ["pull-request"]')
    def builds(self, app, job, brief, inputs, folder):
        self.given.append(inputs); (pathlib.Path(folder) / "price.txt").write_text("12\n"); return "done"
    def built(self, words="Make the price 12."):
        """The pull request made of what the owner asked."""
        self.assertEqual(service.ask(self.home, "example", "build", words, "the-owner")["result"], "asked"); self.happened({"plain": lambda *_: [], "coder": self.builds}); return self.pull()
    def told(self, *words): return subprocess.run(["git", "-C", str(self.app), *words], check=True, capture_output=True, text=True).stdout.strip()
    def pull(self): return next(one for one in self.state_items() if one["kind"] == "pull-request")
    def planned(self, *contents):
        """The plans a planner answered with, and the pull requests made of them."""
        service.ask(self.home, "example", "plan", "plan a new price", "the-owner")
        able = {"plain": lambda app, job, brief, inputs: [{"kind": "item", "content": content} for content in contents] if job == "plan" else [], "coder": self.builds}
        self.happened(able); self.happened(able)
        return [one for one in self.state_items() if one["job"] == "plan"]
    def judge(self, item, verdict="right", why=""): self.assertEqual(service.judge(self.home, item["id"], verdict, why, "the-owner")["result"], verdict)
    def case(self, item):
        """The text printed for an item, and the one case in it, which is a case as the cases file takes it."""
        text, why = service.case(self.home, item["id"]); self.assertEqual(why, ""); (case,) = tomllib.loads(text)["case"]; return text, case
    def refused(self, item): text, why = service.case(self.home, item["id"]); self.assertIsNone(text); return why
    def record(self, do):
        st = self.home.state()
        try: return do(st)
        finally: st.db.close()
    def says(self, item, **content): self.record(lambda st: st.edit_item(item["id"], {name: value for name, value in {**item["content"], **content}.items() if value is not None}))
    def count(self, job="build"):
        application = run.applications(self.home)["example"]; return service.cases_of(self.home, application, job, application.files)
    def terminal(self, *words, able=None):
        out = io.StringIO()
        with unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), contextlib.redirect_stdout(out), unittest.mock.patch.object(engines, "available", lambda host, home=None: able or {}): code = nyx.main(list(words))
        return code, out.getvalue()

    def test_one_judged_right_is_its_task_its_commit_and_what_its_change_was(self):
        began = self.told("rev-parse", "origin/main"); item = self.built(); self.judge(item); (self.app / "later.txt").write_text("x"); self.commit("main goes on")
        text, case = self.case(item)
        self.assertEqual(case, {"input": "Make the price 12.", "at": began, "makes": 1, "changes": ["price.txt"], "passes": True}); self.assertNotIn(FILL, text)

    def test_the_case_grades_the_job_and_the_same_change_passes_it(self):
        item = self.built(); self.judge(item); (self.app / ".nyx/cases/build.toml").write_text(self.case(item)[0]); self.commit("a case")
        application, host = run.applications(self.home)["example"], self.home.host()
        def graded(engine):
            make, why = run.trying(self.home, application, "build", engine, host); self.assertEqual(why, ""); return cases.run(application.config, application.files, "build", engine, make=make)["result"]
        self.assertEqual(graded(self.builds), "passed"); self.assertEqual(self.given[-1][0]["text"], "Make the price 12."); self.assertEqual(graded(lambda *_: "nothing"), "failed")

    def test_the_input_of_a_planned_task_is_what_its_engine_was_given_with_the_finish_line(self):
        self.planned({"title": "a price", "done": DONE}); item = self.pull(); self.judge(item)
        self.assertEqual([one["id"] for one in self.given[0]][1:], ["done"]); self.assertEqual(self.case(item)[1]["input"], "\n\n".join(one["text"] for one in self.given[0]))

    def test_one_judged_wrong_names_what_to_fill_in_and_guesses_nothing(self):
        item = self.built(); self.judge(item, "wrong", "the price is in the wrong file"); text, case = self.case(item)
        self.assertEqual(case, {"input": "Make the price 12.", "at": item["content"]["base"]}); self.assertIn("# judged wrong by the-owner: the price is in the wrong file\n", text)
        for word in (FILL, "any answer passes", "# makes = 1", "# changes = ", "# leaves = ", "# contains = ", "# never = ", "# passes = true", 'touched ["price.txt"]'): self.assertIn(word, text)
        filled, = tomllib.loads("\n".join(line.removeprefix("# ") if re.match(r"# [a-z]+ = ", line) else line for line in text.splitlines()))["case"]
        self.assertEqual({name: filled[name] for name in ("makes", "changes", "leaves", "contains", "never", "passes")}, {"makes": 1, "changes": [], "leaves": [], "contains": [], "never": [], "passes": True})   # each line is a field once its mark is taken away

    def test_when_the_task_is_forgotten_the_asking_or_the_plan_still_says_it(self):
        self.planned({"title": "a price", "done": DONE}); item = self.pull(); self.judge(item); before = self.case(item)
        self.record(lambda st: st.forget(time.time() + 1)); self.assertEqual(self.case(item), before)
        self.record(lambda st: st.edit_item(item["content"]["for"], {"forgotten": True})); self.assertIn("is not kept", self.refused(item)); self.assertIn(f"{run.KEEP_DAYS} days", self.refused(item))

    def test_an_asking_still_says_the_task_and_without_it_the_task_is_not_kept(self):
        item = self.built(); self.judge(item); before = self.case(item)
        self.record(lambda st: st.forget(time.time() + 1)); self.assertEqual(self.case(item), before)
        self.record(lambda st: st.db.execute("delete from askings")); self.assertIn("no item or asking in the record says it", self.refused(item))

    def test_a_commit_that_is_not_kept_or_not_there_gives_no_case(self):
        item = self.built(); self.judge(item)
        self.says(item, base=None); self.assertIn("the commit its change was made on is not kept", self.refused(item))
        self.says(item, base="--help"); self.assertIn("the commit its change was made on is not kept", self.refused(item))
        self.says(item, base="a" * 40); self.assertIn("no longer has the commit", self.refused(item))
        self.says(item, base=self.told("rev-parse", "HEAD^{tree}")); self.assertIn("no longer has the commit", self.refused(item))
        self.says(item)
        real = service.subprocess.run
        with unittest.mock.patch.object(service.subprocess, "run", lambda words, *more, **how: types.SimpleNamespace(returncode=128, stdout="") if "cat-file" in words else real(words, *more, **how)): self.assertIn("git gave no answer", self.refused(item))   # not known is not gone
        self.case(item)

    def test_passes_is_said_only_where_the_record_says_the_tests_ended_so(self):
        item = self.built(); self.judge(item)
        for tests in ("not run on this change", "Totals: 1 passed, 1 failed, 0 didn't finish. Nothing was skipped.", "Totals: 1 passed, 0 failed, 1 didn't finish. Nothing was skipped.",
                      "Totals: 1 passed, 0 failed, 0 didn't finish. 1 skipped: could not run.", None):
            with self.subTest(tests=tests): self.says(item, tests=tests); text, case = self.case(item); self.assertNotIn("passes", case); self.assertIn("# passes is left out", text)
        self.says(item, tests="Totals: 1 passed, 0 failed, 0 didn't finish. Nothing was skipped.", paths=None); text, case = self.case(item)
        self.assertNotIn("changes", case); self.assertIn("the paths it changed are not kept", text); self.assertIs(case["passes"], True)

    def test_a_proof_judged_right_wants_the_tests_to_fail(self):
        item = self.built(); self.settings('purpose = "do what the owner asks"\n', 'purpose = "do what the owner asks"\nproof = true\n'); self.judge(item)
        self.assertNotIn("passes", self.case(item)[1])   # its tests passed, and a proof's must not
        self.says(item, tests="Totals: 0 passed, 1 failed, 0 didn't finish. Nothing was skipped."); self.assertIs(self.case(item)[1]["passes"], False)
        self.judge(item, "wrong"); self.assertIn("# passes = false", self.case(item)[0])

    def test_one_the_guard_refused_is_not_called_a_change_the_guard_would_take(self):
        item = self.built(); self.judge(item); self.record(lambda st: st.set_item(item["id"], run.REFUSED, "it touches a guarded path")); text, case = self.case(item)
        self.assertNotIn("makes", case); self.assertIn("the guard refused it: it touches a guarded path", text); self.assertIn(FILL, text)

    def test_one_a_person_took_over_from_the_guard_stays_refused(self):
        item = self.built(); self.judge(item); self.record(lambda st: st.set_item(item["id"], run.DONE, run.TAKEN_OVER)); text, case = self.case(item)
        self.assertNotIn("makes", case); self.assertIn("the guard refused it", text); self.assertIn(FILL, text)

    def test_a_verdict_is_of_the_change_it_was_given_to(self):
        item = self.built(); commit = item["content"]["commit"]; self.judge(item); newer = {**item["content"], "commit": "c" * 40, "paths": ["price.txt", "more.md"]}; time.sleep(0.01)
        self.record(lambda st: (st.round_asked(item["id"], commit, "me", "more"), st.round_made(item["id"], commit, newer))); text, case = self.case(item)
        self.assertEqual(case["changes"], ["price.txt"]); self.assertIn("the one that was judged", text)
        time.sleep(0.01); self.judge(item); text, case = self.case(item); self.assertEqual(case["changes"], ["price.txt", "more.md"]); self.assertIn("what was asked for is not in the input", text)   # judged anew, as it is now
        time.sleep(0.01); self.record(lambda st: st.round_handed(item["id"], commit, "taken back")); text, case = self.case(item); self.assertNotIn("changes", case); self.assertIn("which change was meant is not kept", text); self.assertIn(FILL, text)

    def test_where_git_gives_no_answer_the_count_is_not_known(self):
        item = self.built(); self.judge(item); self.assertEqual(self.count()["more"], 1)
        with unittest.mock.patch.object(service.subprocess, "run", side_effect=OSError): count = self.count()
        self.assertIs(count["more"], None); self.assertIn("is not known: git gave no answer", service.cases_words(count))

    def test_a_revised_change_says_what_its_input_lacks(self):
        item = self.built(); self.judge(item); self.assertNotIn("revised", self.case(item)[0])
        self.record(lambda st: (st.round_asked(item["id"], item["content"]["commit"], "me", "more"), st.round_made(item["id"], item["content"]["commit"], item["content"]))); time.sleep(0.01); self.judge(item); self.assertIn("# the change was revised", self.case(item)[0])

    def test_words_of_strangers_stay_data_and_nothing_a_terminal_acts_on(self):
        words = 'Say "12" \\ and\n[[case]]\nmakes = 9\n\x1b[31mred\x7f \x9b2J \u202eback\u2028 \U000e0041 ü'
        item = self.built(); self.record(lambda st: st.note(item["id"], "task", {"id": "x/1", "text": words}))
        paths = ["app/[id].txt", "what*?.txt", "a\nb.txt", "caf\udce9.txt"]; self.says(item, paths=paths, tests="odd\n[[case]]\x1b"); self.judge(item)
        self.record(lambda st: st.judge(item["id"], "right", "the-owner", "why\n[[case]]\nmakes = 7\r\x1b[2J")); text, case = self.case(item)
        self.assertEqual(case["input"], words); self.assertEqual(case["makes"], 1); self.assertTrue(all(letter.isprintable() or letter == "\n" for letter in text))
        for path, pattern in zip(paths, case["changes"], strict=True): self.assertTrue(cases.guard.matches(path, [pattern]), pattern)
        self.assertFalse(cases.guard.matches("app/i.txt", case["changes"])); self.assertFalse(cases.guard.matches("whatever.txt", case["changes"]))
        change = {"kind": "pull-request", "content": {"paths": paths}}; files = {"cases/build.toml": text.encode()}
        self.assertEqual(cases.run(run.applications(self.home)["example"].config, files, "build", True, make=lambda *_: [change])["result"], "passed")
        self.judge(item, "wrong"); self.assertEqual(self.case(item)[1]["input"], words); self.record(lambda st: st.note(item["id"], "task", {"id": "x/1", "text": "half \ud800"})); self.assertEqual(self.case(item)[1]["input"], "half ?")

    def test_a_plan_is_its_asking_without_who_asked_and_says_what_no_case_can_grade(self):
        plan, = self.planned({"title": "a price"}); self.judge(plan); text, case = self.case(plan)
        self.assertEqual(case, {"input": "plan a new price", "makes": 1}); self.assertIn("Whether a plan is a good one no case can tell", text); self.assertNotIn("read files", text)
        self.settings('reads = ["owner"]\nmakes = ["item"]', 'reads = ["owner", "files"]\nmakes = ["item"]'); self.assertIn("read files of the application", self.case(plan)[0])
        self.judge(plan, "wrong", "too big"); text, case = self.case(plan); self.assertEqual(case, {"input": "plan a new price"}); self.assertIn(FILL, text); self.assertIn("# makes = 1   # how many plans", text); self.assertIn(": too big\n", text)
        self.record(lambda st: st.forget(time.time() + 1)); self.assertIn("is not kept", self.refused(plan))

    def test_a_text_that_only_looks_like_an_asking_stays_as_it_was_shown(self):
        plan, = self.planned({"title": "a price"}); self.judge(plan); forged = json.dumps({"asked": "never asked", "by": "me"})
        self.record(lambda st: st.note(st.run_of(plan["id"]), "input", [forged])); self.assertEqual(self.case(plan)[1]["input"], forged)

    def test_a_plan_in_the_place_of_another_says_the_persons_words_are_missing(self):
        plan, = self.planned({"title": "a price"}); self.judge(plan)
        def replaced(st):
            st.step(st.run_of(plan["id"]), "made/old", lambda: True); st.ask_instead("old", "example", "plan", "smaller", "me", "x"); st.instead_stands("old", "replaced", "", plan["id"])
        self.assertNotIn("took the place", self.case(plan)[0]); self.record(replaced); self.assertIn("took the place of an earlier plan", self.case(plan)[0])

    def test_every_case_says_who_can_see_it_and_where_a_hidden_one_goes_and_nothing_is_written(self):
        plan, = self.planned({"title": "a price"}); pull = self.pull(); self.judge(plan); self.judge(pull)
        for item in (plan, pull): text = self.case(item)[0]; self.assertIn(f"in .nyx/cases/{item['job']}.toml the job can see it", text); self.assertIn(f"example/{item['job']}.toml in the folder host.toml names as hidden", text)
        self.assertEqual(self.terminal("case", pull["id"][:12]), (0, self.case(pull)[0])); self.assertEqual(self.told("status", "--porcelain"), ""); self.assertEqual((self.app / ".nyx/cases/build.toml").read_text(), "")

    def test_the_items_own_view_shows_the_case_or_why_there_is_none(self):
        item = self.built(); page = lambda: ui.whole(self.home, "token", service.item(self.home, item["id"]))
        self.assertNotIn("As a case", page()); self.judge(item); self.assertIn("As a case for .nyx/cases/build.toml", page()); self.assertIn("changes = [&quot;price.txt&quot;]", page())
        self.says(item, base="a" * 40); self.assertIn("No case can be made of it: the repository no longer has the commit", page())

    def test_the_count_takes_only_what_would_make_a_further_case(self):
        self.assertEqual(self.count(), {"has": 0, "needed": cases.WIN, "more": 0, "unknown": ""}); item = self.built(); self.assertEqual(self.count()["more"], 0)   # not judged
        self.judge(item); self.assertEqual(self.count()["more"], 1)
        self.says(item, base="a" * 40); self.assertEqual(self.count()["more"], 0); self.says(item)
        (self.app / ".nyx/cases/build.toml").write_text(self.case(item)[0]); self.commit("a case"); self.assertEqual(self.count(), {"has": 1, "needed": cases.WIN, "more": 0, "unknown": ""})
        for one in self.planned({"title": "a price"}, {"title": "a size"}): self.judge(one)
        self.assertEqual(self.count("plan")["more"], 1)   # two plans of one asking are one input
        for broken in (b"[[case", b"\xff", b"case = 1"):
            with self.subTest(broken=broken): self.assertIsNone(service.cases_of(self.home, None, "build", {"cases/build.toml": broken})["has"])

    def test_the_words_say_unknown_as_unknown(self):
        self.assertEqual(service.cases_words({"has": 0, "needed": 6, "more": 0}), "no cases; a change to it can be judged from 6 on; 0 more can be made of judged items")
        self.assertEqual(service.cases_words({"has": 1, "needed": 6, "more": 3}), "1 case; a change to it can be judged from 6 on; 3 more can be made of judged items, each with nyx case <id>")
        self.assertIn("can't be read", service.cases_words({"has": None, "needed": 6, "more": None, "unknown": "git gave no answer"})); self.assertIn("is not known", service.cases_words({"has": 2, "needed": 6, "more": None, "unknown": "git gave no answer"}))

    def test_nyx_cases_and_the_jobs_page_say_it_for_each_job(self):
        self.judge(self.built()); words = service.cases_words({"has": 0, "needed": cases.WIN, "more": 1})
        _, out = self.terminal("cases", str(self.app)); self.assertIn(f"cases of build: {words}", out.splitlines()); self.assertEqual(out.count("can be judged from"), len(run.applications(self.home)["example"].config["jobs"]))
        self.assertNotIn("can be judged from", self.terminal("cases", str(self.app), "--hidden")[1])
        self.assertIn(f"<dt>cases</dt><dd>{ui.e(words)}</dd>", ui.boxed(service.detail(self.home, "example", "job/build")))
        (self.home.config / "apps").unlink() if (self.home.config / "apps").is_file() else self.fail("the list of applications is elsewhere")
        self.assertIn("is not known", self.terminal("cases", str(self.app))[1])


if __name__ == "__main__":
    unittest.main()
