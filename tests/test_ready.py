# SPDX-License-Identifier: AGPL-3.0-only
"""What an application still needs before it is built, marketed and operated: told from the settings and the record, with nothing started."""
import contextlib, io, json, pathlib, shutil, sys, time, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, connectors, engines, nyx, ready, run, service, session, ui
import test_one_application, test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
TEMPLATE = pathlib.Path(__file__).resolve().parents[1] / "examples/template/.nyx"
CASE = '[[case]]\ninput = "a change"\nmakes = {}\n'


def answers(app, job, instructions, inputs):
    """An engine that does either job of the fixture for a case, which names no commit."""
    return [{"kind": "item" if job == "notes" else "outbox", "content": {"text": "done"}}]


class Ready(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        for patch in (unittest.mock.patch.object(engines, "available", lambda host, home=None: test_path.ENGINES), unittest.mock.patch.object(run.Home, "default", lambda: self.home)):
            patch.start(); self.addCleanup(patch.stop)
    def kinds(self):
        (one,) = ready.found(self.home); self.assertEqual(one["problem"], "")
        return {kind["kind"]: kind for kind in one["kinds"]}
    def missing(self, kind): return [one["what"] for one in self.kinds()[kind]["missing"]]
    def next_of(self, kind, what): return next(one["next"] for one in self.kinds()[kind]["missing"] if one["what"] == what)
    def command(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): code = nyx.main(list(args))
        return code, out.getvalue()
    def graded(self):
        with unittest.mock.patch.object(engines, "available", lambda host, home=None: {"plain": answers}): return self.command("cases", str(self.app))[0]
    def said_of_grading(self):
        with unittest.mock.patch.object(engines, "available", lambda host, home=None: {"plain": answers}): return self.command("cases", str(self.app))
    def record(self, do):
        st = self.home.state()
        try: return do(st)
        finally: st.db.close()
    def settings(self, change):
        path = self.app / ".nyx/app.toml"; path.write_text(change(path.read_text())); self.commit("settings")
    def cases(self, makes):
        for job in ("notes", "post"): (self.app / f".nyx/cases/{job}.toml").write_text(CASE.format(makes))
        self.commit("cases")
    def of_cases(self): return [what for kind in ready.KINDS for what in self.missing(kind) if what.startswith("the cases of")]
    def pull(self, id, reason):
        st = self.home.state()
        try: st.add_item(id, "example", "notes", "pull-request", {"title": "a change", "branch": "nyx/notes-1"}, []); st.set_item(id, run.DONE, reason)
        finally: st.db.close()

    def test_each_kind_says_how_it_stands_and_what_is_missing_first(self):
        found = self.kinds()
        self.assertEqual((found["market"]["state"], found["market"]["missing"]), (ready.NOT_ASKED, []))
        self.assertEqual((found["build"]["state"], found["build"]["missing"][0]["what"]), (ready.NOT_YET, "no job of it makes pull requests"))
        self.assertEqual(found["operate"]["state"], ready.NOT_YET); self.assertIn("output outbox: never tried for real", self.missing("operate"))
        code, said = self.command("ready", "example"); self.assertEqual(code, 0)
        self.assertEqual(said.splitlines()[:3], ["example:", "  build    not yet", "    - no job of it makes pull requests"]); self.assertIn("  market   not asked for\n", said)
    def test_an_effect_that_was_carried_out_is_the_proof(self):
        what = "output outbox: never tried for real"; self.assertEqual(self.next_of("operate", what), "nyx run example post")
        item = self.waiting(); self.assertEqual(self.next_of("operate", what), f"nyx show {item['id'][:8]}")
        self.assertEqual(self.yes(item)["result"], "done")
        self.assertNotIn(what, self.missing("operate")); self.assertIn("outbox was carried out on", self.kinds()["operate"]["proof"])
    def test_a_grading_is_kept_and_counts_for_the_engine_and_the_words_it_was_made_with(self):
        self.assertEqual(self.of_cases(), []); self.assertIn(".nyx/cases/notes.toml", self.next_of("build", "notes has no cases, so nothing shows that it does its work"))
        self.cases(1); self.assertTrue(all(what.endswith("never run here") for what in self.of_cases())); self.assertEqual(len(self.of_cases()), 2)
        self.assertEqual(self.graded(), 0); self.assertEqual(self.of_cases(), [])
        (self.home.config / "host.toml").write_text(test_path.NAMED); self.assertIn("does it now, or another model", self.of_cases()[0])
        (self.home.config / "host.toml").write_text(test_path.HOST); self.assertEqual(self.of_cases(), [])
        (self.app / ".nyx/jobs/notes.md").write_text("something else to do\n"); self.commit("other instructions")
        (changed,) = self.of_cases(); self.assertIn("the cases of notes: ", changed); self.assertIn("was changed", changed)
        self.cases(5); self.assertEqual(self.graded(), 1); self.assertTrue(all("failed on" in what for what in self.of_cases())); self.assertEqual(len(self.of_cases()), 2)
    def test_a_grading_of_what_is_not_on_the_main_branch_or_that_was_skipped_is_not_kept(self):
        for job in ("notes", "post"): (self.app / f".nyx/cases/{job}.toml").write_text(CASE.format(1))   # not committed
        code, said = self.said_of_grading(); self.assertEqual(code, 0); self.assertIn("not kept for nyx ready: .nyx/cases/notes.toml is not as the main branch has it", said); self.assertTrue(said.startswith("notes "), said)   # its result comes first
        self.assertEqual(self.of_cases(), []); self.commit("cases"); self.assertTrue(all(what.endswith("never run here") for what in self.of_cases())); self.graded(); self.assertEqual(self.of_cases(), [])
        with unittest.mock.patch.object(engines, "available", lambda host, home=None: {}): self.assertEqual(self.command("cases", str(self.app))[0], 3)
        self.assertEqual(self.of_cases(), [])   # a skipped one writes nothing over it
    def test_a_jobs_kind_is_told_from_what_it_reads_and_makes(self):
        shutil.copytree(TEMPLATE, self.app / ".nyx", dirs_exist_ok=True); self.commit("the template")
        config = run.applications(self.home)["template"].config
        self.assertEqual({job: ready.kind_of(values, config) for job, values in config["jobs"].items()}, {"tests": "build", "feedback": "operate", "marketing": "market"})
        self.assertIn("no job of it posts: what is written stays a draft", self.missing("market")); self.assertIn("source feedback: never tried for real", self.missing("operate"))
    def test_a_merged_pull_request_is_the_proof_and_one_a_person_took_over_is_not(self):
        self.pull("one", run.TAKEN_OVER); self.assertNotIn("a pull request was merged", self.kinds()["build"]["proof"])
        self.pull("two", "merged at the code host"); self.assertIn("a pull request was merged on", self.kinds()["build"]["proof"])
    def test_a_stop_comes_first_for_every_kind_that_is_asked_for(self):
        for app, then in (("example", "nyx resume example"), (None, "nyx resume")):
            service.stop(self.home, "the-owner", app); found = self.kinds()
            for kind in ("build", "operate"):
                self.assertTrue(found[kind]["missing"][0]["what"].startswith("stopped: ")); self.assertEqual(found[kind]["missing"][0]["next"], then)
            self.assertEqual(found["market"]["missing"], []); service.resume(self.home, "the-owner", app)
    def test_nothing_is_started_and_nothing_is_changed(self):
        self.waiting(); before = self.home.ledger.read_bytes()
        def never(*given, **named): raise AssertionError("an engine or a connector was asked")
        with unittest.mock.patch.object(engines, "available", lambda host, home=None: {"plain": never}), unittest.mock.patch.object(connectors, "call", never):
            self.assertEqual([one["app"] for one in ready.found(self.home)], ["example"])
        self.assertEqual(self.home.ledger.read_bytes(), before); self.assertEqual(self.sent(), [])
    def test_a_grading_ends_with_its_cases_and_an_outside_engine_is_told_no_lesson(self):
        self.cases(1); self.graded(); self.assertEqual(self.of_cases(), [])
        for job in ("notes", "post"): (self.app / f".nyx/cases/{job}.toml").write_text(CASE.format(1) + "# one more word\n")
        self.commit("other cases"); self.assertTrue(all(what.endswith("passed before its cases were changed") for what in self.of_cases())); self.assertEqual(len(self.of_cases()), 2)
        application = run.applications(self.home)["example"]
        marks = lambda: [self.record(lambda st: run.marked(self.home, st, application, "notes", local)) for local in (True, False)]
        before = marks()
        with unittest.mock.patch.object(run, "lessons", lambda *given: ["say what changed"]): after = marks()
        self.assertNotEqual(before[0], after[0]); self.assertEqual(before[1], after[1])
    def test_a_note_for_some_of_the_work_that_is_not_on_the_main_branch_keeps_no_grading(self):
        (self.app / ".nyx/notes").mkdir(); (self.app / ".nyx/notes/prices.md").write_text("Prices are in cents.\n")
        self.settings(lambda text: text + '\n[notes.prices]\nwhen = ["price"]\n'); self.cases(1)
        (self.app / ".nyx/notes/prices.md").write_text("Prices are in euros.\n")
        self.assertIn("not kept for nyx ready: .nyx/notes/prices.md is not", self.said_of_grading()[1]); self.assertEqual(len(self.of_cases()), 2)
    def test_an_address_that_is_down_is_missing_though_it_answered_before(self):
        self.settings(lambda text: text.replace("urls = []", 'urls = ["https://shop.example.com/a", "https://shop.example.com/b"]'))
        def tried(st):
            with st.db: st.db.executemany("insert into tries values ('example', ?, ?, 1)", [("https://shop.example.com/a", time.time()), ("https://shop.example.com/b", time.time())])
        self.record(tried); self.assertIn("shop.example.com/b is asked by the monitor", self.kinds()["operate"]["proof"])
        with unittest.mock.patch.object(service, "down", lambda st, app=None: {"example": ["https://shop.example.com/b"]}):
            self.assertIn("the address shop.example.com/b is down", self.missing("operate")); self.assertNotIn("/b is asked", self.kinds()["operate"]["proof"])
    def test_an_effect_counts_only_for_the_way_its_output_goes_now_and_one_that_may_be_out_is_asked_about(self):
        item = self.waiting(); self.yes(item); self.assertIn("outbox was carried out on", self.kinds()["operate"]["proof"])
        self.record(lambda st: st.say(f"way/{item['id']}", json.dumps({"connector": "file", "location": "another.jsonl"})))
        what = "output outbox: not known to be tried as it is set now"; self.assertEqual(self.next_of("operate", what), "nyx run example post")
        self.record(lambda st: st.set_item(item["id"], run.UNKNOWN, "it can't be told whether it was sent")); self.assertEqual(self.next_of("operate", "output outbox: never tried for real"), f"nyx show {item['id'][:8]}")
    def test_a_job_that_waits_for_the_owners_words_is_to_be_asked(self):
        self.settings(lambda text: text.replace('reads = ["code"]', 'reads = ["owner"]')); self.assertEqual(self.next_of("operate", "output outbox: never tried for real"), 'nyx ask example post "<words>"')
    def test_a_job_that_opens_issues_needs_the_code_host(self):
        application = run.applications(self.home)["example"]; found = []
        ready.opens(self.home, application, {}, lambda *given: found.append(given)); self.assertEqual(found[0][0], ready.HOST); self.assertIn("names no code host", found[0][1])
        self.settings(lambda text: text.replace('makes = ["outbox"]', 'makes = ["outbox", "issue"]')); self.assertTrue([what for what in self.missing("operate") if what.startswith("code host: ")])
    def test_a_source_read_before_its_key_was_kept_is_not_yet_tried(self):
        found, proof = [], []; table = {"connector": "web", "location": "https://shop.example.com/", "secret": "token"}
        with unittest.mock.patch.object(ready.connect, "standing", lambda *given: {"ok": None, "said": "not tried yet", "read": 5}), unittest.mock.patch.object(self.home.state().__class__, "last_read", lambda *given: 5):
            self.record(lambda st: ready.reached(st, self.home, "example", "sources", "page", table, {"token"}, "nyx run example notes", lambda *given: found.append(given), proof))
        self.assertEqual((found, proof), ([(ready.REACH, "source page: not tried since its key was kept", "nyx connect app example")], []))
    def test_an_output_through_a_connector_that_cant_say_who_it_is_needs_only_its_effect(self):
        found = []; table = {"connector": "connectors/own.py", "location": "https://shop.example.com/"}
        with unittest.mock.patch.object(ready.connect, "standing", lambda *given: {"ok": None, "said": "not tried yet", "read": None}):
            self.record(lambda st: ready.reached(st, self.home, "example", "outputs", "own", table, set(), "nyx run example post", lambda *given: found.append(given[1]), []))
        self.assertEqual(found, ["output own: never tried for real"])
    def test_settings_of_this_computer_that_cant_be_used_are_the_one_thing_said(self):
        (self.home.config / "host.toml").write_text("owner = [")
        (one,) = self.kinds()["build"]["missing"]; self.assertIn("host.toml, can't be used: can't be read", one["what"]); self.assertEqual(one["next"], "nyx check")
    def test_an_output_posted_by_hand_counts_once_its_owner_posted_it_and_one_taken_back_was_tried(self):
        self.settings(lambda text: text.replace('connector = "file"', 'connector = "by-hand"').replace('location = "outbox.jsonl"', 'location = "https://www.example.com/"'))
        item = self.waiting(); self.yes(item); self.assertEqual(service.posted(self.home, item["id"], "", "the-owner")["result"], "done")
        self.assertIn("outbox was carried out on", self.kinds()["market"]["proof"])
        self.record(lambda st: (st.set_item(item["id"], run.UNDONE, "taken back"))); self.assertNotIn("output outbox: never tried for real", self.missing("market"))
    def test_each_stop_has_its_own_way_out(self):
        service.stop(self.home, "the-owner", "example"); service.stop(self.home, "the-owner", None)
        self.assertEqual(self.kinds()["operate"]["missing"][0]["next"], "nyx resume"); service.resume(self.home, "the-owner", None)
        self.assertEqual(self.kinds()["operate"]["missing"][0]["next"], "nyx resume example")
    def test_a_job_without_an_engine_is_told_what_gives_it_one(self):
        said = lambda why: ready.engine_next(self.home, "example", "notes", why)
        self.assertIn("code_may_leave", said("engine 'x' runs outside this computer, and the application doesn't let its code leave")); self.assertIn("monthly_cap", said("engine 'x': 50 of 50 spent this month"))
        self.assertEqual(said("engine 'x', named for this job in host.toml, can't be started on this computer"), "nyx connect job example notes --order"); self.assertEqual(said("no model engine is set up"), "nyx connect")
    def test_an_engine_whose_key_is_not_kept_does_no_job(self):
        with unittest.mock.patch.object(ready.connect, "lacking", lambda *given: "its key is not kept"):
            self.assertIn("engine plain, which does notes: its key is not kept", self.missing("build")); self.assertEqual(self.next_of("build", "engine plain, which does notes: its key is not kept"), "nyx connect engine plain")
    def test_tests_that_are_to_run_sealed_need_a_computer_that_seals(self):
        host = self.home.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.example]\ntests = "sealed"\n')
        self.settings(lambda text: text.replace("on_commit = []", 'on_commit = ["true"]'))
        for can in (True, False):
            with unittest.mock.patch.object(ready.seal, "available", lambda: can): self.assertEqual(any(what.startswith("its tests are to run sealed, and ") for what in self.missing("build")), not can)
    def test_one_that_may_be_a_listed_one_with_broken_settings_is_not_said_to_be_gone(self):
        self.waiting(); folder = self.app.with_name("shop-repo"); self.app.rename(folder); (self.home.config / "apps").write_text(f"{folder}\n")
        (folder / ".nyx/app.toml").write_text("not settings")
        with unittest.mock.patch.object(service.run, "applications", lambda home: {"shop-repo": types.SimpleNamespace(config=None, problems=["broken"], path=folder)}):
            said = self.command("ready", "example")[1]
        self.assertIn("nyx check", said); self.assertNotIn("not listed on this computer any more", said)
    def test_one_no_longer_listed_that_the_record_knows_is_said_as_that(self):
        self.waiting(); (self.home.config / "apps").write_text("")
        self.assertEqual(self.command("ready", "example"), (0, "example is not listed on this computer any more. nyx add <folder | owner/name>\n"))
    def test_the_command_refuses_a_name_not_listed_and_prints_what_the_interface_answers(self):
        code, said = self.command("ready", "nope"); self.assertEqual(code, 4); self.assertIn("the applications are: example", said)
        code, said = self.command("ready", "--json"); self.assertEqual((code, json.loads(said)), (0, api.answer(self.home, "/ready", {})))
        self.assertIn("/ready", api.PATHS); self.assertEqual(self.command("ready", "a", "b")[0], 2)
    def test_settings_that_cant_be_used_and_no_application_are_said(self):
        (self.app / ".nyx/app.toml").write_text("not settings"); self.commit("broken")
        self.assertIn("example: NOT USABLE: ", self.command("ready")[1])
        (self.home.config / "apps").write_text(""); self.assertEqual(self.command("ready"), (0, "no application is listed. nyx add <folder | owner/name>\n"))


def told(home, app=None): return [f"  {line}" for line in ready.lines(ready.found(home, app))]


def typed(home, line, app=None):
    """What a session says to one line."""
    said = []; session.Session(home, None, said.append, lambda app, job: [], app).line(line)
    return said


class Shown(Fixture):
    """The application's page and the session say what `nyx ready` says."""
    def setUp(self):
        Fixture.setUp(self)
        patch = unittest.mock.patch.object(engines, "available", lambda host, home=None: test_path.ENGINES); patch.start(); self.addCleanup(patch.stop)

    def test_the_page_of_one_application_says_what_is_missing_before_it_asks_an_agent(self):
        body = ui.page(self.home, "t", view="applications", only="example")
        for words in ("<summary>Is it ready?", "<p><b>market</b> not asked for</p>", "output outbox: never tried for real", "<code>nyx run example post</code>"): self.assertIn(words, body)
        self.assertLess(body.index("<h3>Needs you</h3>"), body.index("Is it ready?")); self.assertLess(body.index("Is it ready?"), body.index("Ask its agents"))
    def test_no_other_view_asks_for_it(self):
        with unittest.mock.patch.object(ready, "found", side_effect=AssertionError("asked for")):
            for asked in ({}, {"only": "example"}, {"view": "applications"}, {"view": "agents"}, {"view": "agents", "only": "example"}): self.assertNotIn("Is it ready?", ui.page(self.home, "t", **asked))
    def test_what_works_shows_its_proof_and_every_word_is_escaped(self):
        body = ui.readiness([{"kind": "build", "state": ready.NOT_YET, "proof": "half of it", "missing": [{"what": "<b>x</b>", "next": "<i>y</i>"}]},
                             {"kind": "operate", "state": ready.WORKS, "proof": "<u>z</u>", "missing": []}])
        self.assertIn("<li>&lt;b&gt;x&lt;/b&gt;<br><code>&lt;i&gt;y&lt;/i&gt;</code></li>", body); self.assertIn("<p><b>operate</b> works: &lt;u&gt;z&lt;/u&gt;</p>", body)
        self.assertNotIn("half of it", body); self.assertNotIn("<b>x", body); self.assertEqual(ui.readiness(()), "")
    def test_settings_that_cant_be_used_show_their_problem_and_no_kinds(self):
        (self.app / ".nyx/app.toml").write_text("not settings"); self.commit("broken")
        body = ui.page(self.home, "t", view="applications", only="example"); self.assertIn("NOT USABLE", body); self.assertNotIn("Is it ready?", body)
    def test_the_session_says_the_same_lines(self):
        self.assertIn("    build    not yet", told(self.home))
        for line in ("/ready", "nyx ready", "nyx ready example"): self.assertEqual(typed(self.home, line), told(self.home), line)
    def test_the_session_says_of_one_no_longer_listed_that_it_is_so(self):
        self.waiting(); (self.home.config / "apps").write_text("")
        self.assertEqual(typed(self.home, "nyx ready example"), ["  example is not listed on this computer any more. nyx add <folder | owner/name>"])
    def test_the_page_changes_nothing(self):
        self.waiting(); before = self.home.ledger.read_bytes()
        self.assertIn("Is it ready?", ui.page(self.home, "t", view="applications", only="example")); self.assertEqual(self.home.ledger.read_bytes(), before)


class ShownOfTwo(test_one_application.Two):
    def test_a_session_of_one_application_says_that_one_alone(self):
        with unittest.mock.patch.object(engines, "available", lambda host, home=None: test_path.ENGINES):
            said = typed(self.home, "/ready", "example"); self.assertEqual(said, told(self.home, "example")); self.assertNotIn("  another:", said)
            both = typed(self.home, "/ready"); self.assertIn("  example:", both); self.assertIn("  another:", both)
            self.assertEqual(typed(self.home, "nyx ready another"), told(self.home, "another"))


if __name__ == "__main__":
    unittest.main()
