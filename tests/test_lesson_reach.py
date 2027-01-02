# SPDX-License-Identifier: AGPL-3.0-only
"""Beside the owner's word on a lesson stands who hears it: which engine its job uses now, and that none outside this computer is told one."""
import contextlib, html, io, os, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, engines, nyx, run, service, session, ui
import test_flow

LOCAL = '[engines.coder]\nkind = "coding"\nruns = "local"\ncommand = ["true"]\n'
OUTSIDE = LOCAL.replace('runs = "local"', 'runs = "outside"\nmonthly_cap = 50')
FAR = "so it is told to no one"
NAMED, BEHIND = '[applications.example]\nlessons = ["{}"]\n', 'engines = {build = "coder"}\nspare = {build = "far"}\n'
STRANGERS = "it was learned from something made of strangers' words"


class LessonReach(test_flow.Fixture):
    settings, asking = test_flow.Flow.settings, test_flow.Flow.asking
    def setUp(self):
        test_flow.Flow.setUp(self); self.asking(); self.proposed("first-lesson", "say why")
    def proposed(self, source, text, written=None):
        application, st = run.applications(self.home)["example"], self.home.state()
        st.lesson_proposed(source, "example", "build", "wrong", text, "the-owner", written or run.instructed(application, "build")); st.db.close()
    def host(self, text): (self.home.config / "host.toml").write_text('owner = "the-owner"\n' + text)
    def outside(self):
        self.host(OUTSIDE); self.settings("[build]\n", "[data]\ncode_may_leave = true\nbusiness_data_may_leave = true\n[build]\n")
    def tell(self, word="tell"): return service.lesson(self.home, "first-lesson", word, "the-owner")
    def one(self):
        (found,) = service.lessons(self.home); return found
    def page(self): return ui.boxed(service.detail(self.home, "example", "job/build"))
    def command(self, *words):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): nyx.main(list(words))
        return out.getvalue()
    def session(self):
        said = []; session.Session(self.home, None, said.append, lambda app, job: []).line("/lessons"); return "\n".join(said)
    def unknown(self, why):
        """It is said as not known, with this reason, and no engine is named."""
        one = self.one(); self.assertEqual((one["engine"], one["local"]), ("", None)); self.assertIn(why, one["unknown"])
        self.assertEqual(one["reach"], f"which engine its job uses now is not known: {one['unknown']}; a lesson goes to no engine outside this computer")
        self.assertIn(one["reach"], self.command("lessons"))

    def test_an_engine_on_this_computer_is_named_as_the_one_that_hears_it(self):
        one = self.one(); self.assertEqual((one["engine"], one["local"], one["unknown"]), ("coder", True, "")); self.assertIn("uses engine coder now, on this computer", one["reach"])
        said = self.tell(); self.assertEqual(said["result"], "told"); self.assertIn("uses engine coder now, on this computer", said["reason"])
        self.assertNotIn("engine", self.tell("retire")["reason"])
    def test_one_outside_is_said_to_hear_nothing_in_every_view(self):
        self.outside(); said = self.tell(); one = self.one(); words = service.reach_words(one)
        self.assertEqual((one["engine"], one["local"], one["state"], said["result"]), ("coder", False, "told", "told")); self.assertIn(FAR, words)
        self.assertIn(f". {words[0].upper()}{words[1:]}", said["reason"])
        self.assertIn(f"\n          {words}\n", self.command("lessons")); self.assertIn(f"\n            {words}\n", self.session())
        self.assertIn(html.escape(words), self.page()); self.assertEqual([each["reach"] for each in api.answer(self.home, "/lessons", {})], [words])
        self.assertNotIn("told to the job on every run", self.page()); self.assertIn("the owner said: tell", self.page())
        st = self.home.state()
        try: self.assertEqual(run.told(st, run.applications(self.home)["example"], "build", self.home.host(), "coder"), "")
        finally: st.db.close()
    def test_settings_of_this_computer_that_can_not_be_read_leave_it_not_known(self):
        (self.home.config / "host.toml").write_text("owner = "); self.unknown("")
    def test_an_outside_engine_at_its_cap_is_still_said_to_hear_nothing(self):
        self.outside(); capped = OUTSIDE.replace("= 50", "= 1"); self.host(capped); self.assertIs(self.one()["local"], False)
        st = self.home.state(); st.start("example", "asked coder"); st.db.commit(); st.db.close()
        one = self.one(); self.assertEqual((one["engine"], one["local"]), ("", False)); self.assertIn("spent this month", one["unknown"]); self.assertIn(FAR, one["reach"]); self.assertIn("spent this month", one["reach"])
        self.host(capped + LOCAL.replace("coder", "near").replace('"true"', '"no-such-program"')); self.unknown("spent this month")   # one on this computer could hear it, once it can be started
    def test_a_job_that_reads_changes_may_have_another_engine_then(self):
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text() + '\n[jobs.reads]\nenabled = true\npurpose = "read a change"\nreads = ["build"]\nmakes = ["report"]\nstrong = true\nmode = "draft"\nschedule = "on_new"\n')
        for kind, text in (("jobs", "read it\n"), ("cases", "")): (self.app / ".nyx" / kind / ("reads.md" if kind == "jobs" else "reads.toml")).write_text(text)
        self.settings("[jobs.build]\nenabled = true", '[jobs.build]\nenabled = true\nreviewed_by = "reads"'); application = run.applications(self.home)["example"]; self.assertEqual(application.problems, [])
        near, far = LOCAL.replace("coder", "near").replace('kind = "coding"', 'kind = "model"\nstrong = true'), OUTSIDE.replace("coder", "far").replace('kind = "coding"', 'kind = "model"\nstrong = true')
        def said(text, job="reads"):
            self.host(text); st, host = self.home.state(), self.home.host()
            try: return service.reach_words(service.reach(st, application, job, host, engines.available(host, self.home)))
            finally: st.db.close()
        self.assertIn("another one may do it", said(near + far)); self.assertIn("uses engine near now", said(near + far))
        self.assertNotIn("another one", said(near)); self.assertNotIn("another one", said(far)); self.assertNotIn("another one", said(near + far + '[applications.example.engines]\nreads = "near"\n'))
        self.assertNotIn("another one", said(near + LOCAL, "build"))
    def reading(self):
        """A job that reads each change of `build`, with two lessons that are told: one learned from something public, one from a stranger's words."""
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text() + '\n[jobs.reads]\nenabled = true\npurpose = "read a change"\nreads = ["build"]\nmakes = ["report"]\nstrong = true\nmode = "draft"\nschedule = "on_new"\n')
        for kind, text in (("jobs", "read it\n"), ("cases", "")): (self.app / ".nyx" / kind / ("reads.md" if kind == "jobs" else "reads.toml")).write_text(text)
        self.outside(); self.settings("[jobs.build]\nenabled = true", '[jobs.build]\nenabled = true\nreviewed_by = "reads"'); self.commit("a reader")
        application, st = run.applications(self.home)["example"], self.home.state(); self.assertEqual(application.problems, []); st.lesson_dropped("first-lesson")
        for source, marks in (("read-well", ""), ("read-strange", "U")):
            st.add_item(source, "example", "reads", "report", {"title": source}, marks); st.set_item(source, run.REJECTED, "judged")
            st.lesson_proposed(source, "example", "reads", "wrong", f"about {source}", "the-owner", run.instructed(application, "reads")); st.lesson_decided(source, "told", "the-owner")
        st.db.commit(); st.db.close()
    def test_the_engine_that_reads_a_change_is_said_in_every_view(self):
        self.reading(); model = lambda name, text=OUTSIDE: text.replace("coder", name).replace('kind = "coding"', 'kind = "model"\nstrong = true')
        two, named, far = model("alpha") + model("beta"), '[applications.example.engines]\nreads = "{}"\n', "; where it reads a change, beta does it, never the one that made the change"
        behind = OUTSIDE + two + NAMED.format("beta") + 'engines = {build = "coder"}\nspare = {build = "alpha"}\n'   # alpha reads what coder made, and beta what alpha made
        for case, host, readers, reaches, words, never in (
                ("the reader alone is named", two + NAMED.format("beta"), ["beta"], ["beta"], f"a lesson goes to no such engine; it reaches beta{far}", "not told"),
                ("the first alone is named", two + NAMED.format("alpha"), ["beta"], ["alpha"], f"it reaches alpha now{far}, and this is not told to beta", FAR),
                ("the first is here", model("alpha", LOCAL) + model("beta") + NAMED.format("beta"), ["beta"], ["alpha", "beta"], f"it reaches alpha and beta now{far}", "not told"),
                ("one behind the maker", behind, ["alpha", "beta"], ["beta"], "it reaches beta; where it reads a change, alpha or beta does it, never the one that made the change, and this is not told to alpha", "stands behind"),
                ("the reader has the job", two + NAMED.format("beta") + named.format("beta"), ["beta"], ["beta"], "it reaches beta now", "where it reads"),
                ("the maker has the job", two + NAMED.format("alpha") + named.format("alpha"), [], ["alpha"], "it reaches alpha now", "where it reads"),
                ("no one is named", two, ["beta"], [], f"a lesson goes to no such engine, {FAR}", "where it reads")):
            with self.subTest(case):
                self.host(host); found = {one["source"]: one for one in service.lessons(self.home)}; one, strange = found["read-well"], found["read-strange"]
                self.assertEqual((one["engine"], one["readers"], one["reaches"]), ("beta" if case == "the reader has the job" else "alpha", readers, reaches)); self.assertIn(words, one["reach"]); self.assertNotIn(never, one["reach"])
                self.assertEqual(strange["reaches"], []); self.assertEqual("so no engine is told this lesson to read one of build" in strange["reach"], case == "the first is here"); self.assertEqual(strange["reach"].count(STRANGERS), case != "no one is named"); self.assertEqual(STRANGERS in strange["reach"], case != "no one is named")
                for name, view in {"terminal": self.command("lessons"), "session": self.session(), "page": html.unescape(ui.boxed(service.detail(self.home, "example", "job/reads"))), "api": "\n".join(each["reach"] for each in api.answer(self.home, "/lessons", {}))}.items():
                    for each in (one, strange): self.assertIn(each["reach"], view, name)
                self.assertIn(one["reach"][1:], service.lesson(self.home, "read-well", "tell", "the-owner")["reason"])
    def test_a_reader_on_this_computer_reaches_a_lesson_that_stays_only_where_its_findings_stay_too(self):
        self.reading(); here = lambda name: LOCAL.replace("coder", name).replace('kind = "coding"', 'kind = "model"\nstrong = true')
        for host, reaches in ((here("alpha"), ["alpha"]), (here("alpha") + OUTSIDE.replace("coder", "far").replace('kind = "coding"', 'kind = "model"\nstrong = true'), [])):
            with self.subTest(reaches):
                self.host(host); strange = next(one for one in service.lessons(self.home) if one["source"] == "read-strange"); self.assertEqual((strange["engine"], strange["reaches"], strange["open"]), ("alpha", reaches, [] if reaches else ["build"])); self.assertEqual(f"so no engine is told this lesson to read one of build: {STRANGERS}" in strange["reach"], not reaches)
    def test_a_job_switched_off_or_gone_and_an_application_that_can_not_be_read_leave_it_not_known(self):
        path = self.app / ".nyx/app.toml"; whole = path.read_text()
        self.settings("[jobs.build]\nenabled = true", "[jobs.build]\nenabled = false"); self.unknown("its job is switched off")
        path.write_text(whole.replace("[jobs.build]", "[jobs.other]"))
        for kind in ("jobs/build.md", "cases/build.toml"): (self.app / ".nyx" / kind).rename(self.app / ".nyx" / kind.replace("build", "other"))
        self.commit("another name"); self.assertIsNotNone(run.applications(self.home)["example"].config); self.unknown("its job is no longer there")
        path.write_text("name = "); self.commit("broken"); self.unknown("the settings of its application can't be used now")
    def test_a_lesson_in_any_state_says_it_and_a_named_engine_is_the_one_said(self):
        self.host(LOCAL + LOCAL.replace("coder", "second") + '[applications.example.engines]\nbuild = "second"\n')
        def says(state):
            one = self.one(); self.assertEqual((one["state"], one["engine"], one["local"]), (state, "second", True)); self.assertIn("uses engine second now", one["reach"]); self.assertIn(one["reach"], self.command("lessons"))
        says("proposed"); self.tell(); says("told"); self.tell("retire"); says("retired")
        self.tell(); (self.app / ".nyx/jobs/build.md").write_text("said better\n"); self.commit("new instructions"); says("expired")
    def test_told_twice_or_under_a_stop_it_is_said_the_same_and_the_ledger_names_no_engine(self):
        first = self.tell(); self.assertEqual(self.tell(), first)
        service.stop(self.home, "the-owner"); self.assertEqual(self.tell(), first)
        lines = [line for line in service.log(self.home, limit=None) if line.get("stage") == "lesson"]
        self.assertEqual(len(lines), 3); self.assertNotIn("coder", str(lines))
    def test_the_engine_is_looked_up_once_for_a_job_and_not_at_all_without_a_lesson(self):
        self.proposed("second-lesson", "say it shortly")
        with unittest.mock.patch.object(service, "engine_of", wraps=service.engine_of) as asked: self.assertEqual(len(service.lessons(self.home)), 2)
        self.assertEqual(asked.call_count, 1)
        st = self.home.state()
        for source in ("first-lesson", "second-lesson"): st.lesson_dropped(source)
        st.db.commit(); st.db.close()
        with unittest.mock.patch.object(engines, "available", side_effect=AssertionError): self.assertEqual(service.lessons(self.home), [])
    def origins(self):
        """What both lessons were learned from, for a job that may be done outside: the first from something public, the second from a stranger's words; the second is told."""
        self.outside(); self.proposed("second-lesson", "say it shortly"); st = self.home.state()
        for source, marks in (("first-lesson", ""), ("second-lesson", "U")): st.add_item(source, "example", "build", "item", {"title": source}, marks); st.set_item(source, run.REJECTED, "judged")
        st.lesson_decided("second-lesson", "told", "the-owner"); st.db.close()
    def shown(self, host, first, second):
        """Each view says this of the first lesson once it is told, and this of the second, which are the (engines, words) of each."""
        self.host(host); said = self.tell(); found = {one["source"]: one for one in service.lessons(self.home)}
        for source, (reaches, words) in (("first-lesson", first), ("second-lesson", second)):
            one = found[source]; self.assertEqual(one["reaches"], reaches); self.assertIn(words, one["reach"]); self.assertEqual(one["stays"], "" if source == "first-lesson" else STRANGERS)
            for name, view in {"terminal": self.command("lessons"), "session": self.session(), "page": html.unescape(self.page()), "api": "\n".join(each["reach"] for each in api.answer(self.home, "/lessons", {}))}.items(): self.assertIn(one["reach"], view, name)
        reach = found["first-lesson"]["reach"]; self.assertIn(f". {reach[0].upper()}{reach[1:]}", said["reason"]); return reach
    def test_one_outside_that_is_named_is_said_to_be_told_and_what_stays_why(self):
        self.origins(); self.host(OUTSIDE + NAMED.format("coder")); one = next(one for one in service.lessons(self.home) if one["source"] == "first-lesson")
        self.assertEqual((one["let"], one["reaches"]), (["coder"], [])); self.assertIn("it goes there once the owner has it told", one["reach"]); self.tell(); self.tell("retire")
        reach = self.shown(OUTSIDE + NAMED.format("coder"), (["coder"], "it reaches coder now"), ([], f"this one stays here: {STRANGERS}"))
        self.assertIn("outside this computer, and the owner lets it be told this application's lessons", reach); self.assertNotIn(FAR, reach)
        (self.app / ".nyx/jobs/build.md").write_text("said better\n"); self.commit("new instructions"); self.assertIn("it has expired, so it is told to no one", self.command("lessons"))
    def test_one_here_with_a_named_one_behind_it(self):
        self.origins(); reach = self.shown(LOCAL + OUTSIDE.replace("coder", "far") + NAMED.format("far") + BEHIND, (["coder", "far"], "it reaches coder and far now"), (["coder"], f"it reaches coder now, and stays here: {STRANGERS}"))
        self.assertIn("on this computer; a lesson goes to no engine outside it but far, which the owner named", reach)
    def test_one_outside_that_is_not_named_with_a_named_one_behind_it(self):
        self.origins(); reach = self.shown(OUTSIDE + OUTSIDE.replace("coder", "far") + NAMED.format("far") + BEHIND, (["far"], "it reaches far, which stands behind it"), ([], f"{FAR}; this one stays here: {STRANGERS}"))
        self.assertNotIn(FAR, reach)
    def test_a_name_that_lets_no_engine_outside_changes_no_word(self):
        for host in (LOCAL + NAMED.format("coder"), OUTSIDE + NAMED.format("nobody")):
            self.host(host); one = self.one(); self.assertEqual(one["let"], []); self.assertNotIn("the owner named", one["reach"]); self.assertNotIn("the owner lets", one["reach"])
    def test_where_no_engine_does_the_job_the_named_one_is_still_said(self):
        self.origins(); self.host(OUTSIDE.replace("= 50", "= 0") + NAMED.format("coder")); one = next(one for one in service.lessons(self.home) if one["source"] == "second-lesson")
        self.assertEqual((one["engine"], one["reaches"]), ("", [])); self.assertIn("a lesson goes to no other but coder, which the owner named; this one stays here", one["reach"]); self.assertNotIn("told to no one", one["reach"])
        self.settings("[jobs.build]\nenabled = true", "[jobs.build]\nenabled = false"); self.assertIn("its job is switched off; a lesson goes to no engine outside this computer but coder, which the owner named", self.command("lessons"))


if __name__ == "__main__":
    unittest.main()
