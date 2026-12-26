# SPDX-License-Identifier: AGPL-3.0-only
"""What an application still needs before it is built, marketed and operated: told from the settings and the record, with nothing started."""
import contextlib, io, json, pathlib, shutil, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, connectors, engines, nyx, ready, run, service
import test_path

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
        self.assertTrue(all(what.endswith("never run here") for what in self.of_cases())); self.assertEqual(len(self.of_cases()), 2)
        self.cases(1); self.assertEqual(self.graded(), 0); self.assertEqual(self.of_cases(), [])
        (self.home.config / "host.toml").write_text(test_path.NAMED); self.assertIn("does it now, or another model", self.of_cases()[0])
        (self.home.config / "host.toml").write_text(test_path.HOST); self.assertEqual(self.of_cases(), [])
        (self.app / ".nyx/jobs/notes.md").write_text("something else to do\n"); self.commit("other instructions")
        (changed,) = self.of_cases(); self.assertIn("the cases of notes: ", changed); self.assertIn("was changed", changed)
        self.cases(5); self.assertEqual(self.graded(), 1); self.assertTrue(all("failed on" in what for what in self.of_cases())); self.assertEqual(len(self.of_cases()), 2)
    def test_a_grading_of_what_is_not_on_the_main_branch_or_that_was_skipped_is_not_kept(self):
        for job in ("notes", "post"): (self.app / f".nyx/cases/{job}.toml").write_text(CASE.format(1))   # not committed
        self.assertEqual(self.graded(), 0); self.assertTrue(all(what.endswith("never run here") for what in self.of_cases()))
        self.commit("cases"); self.graded(); self.assertEqual(self.of_cases(), [])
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
    def test_the_command_refuses_a_name_not_listed_and_prints_what_the_interface_answers(self):
        code, said = self.command("ready", "nope"); self.assertEqual(code, 4); self.assertIn("the applications are: example", said)
        code, said = self.command("ready", "--json"); self.assertEqual((code, json.loads(said)), (0, api.answer(self.home, "/ready", {})))
        self.assertIn("/ready", api.PATHS); self.assertEqual(self.command("ready", "a", "b")[0], 2)
    def test_settings_that_cant_be_used_and_no_application_are_said(self):
        (self.app / ".nyx/app.toml").write_text("not settings"); self.commit("broken")
        self.assertIn("example: NOT USABLE: ", self.command("ready")[1])
        (self.home.config / "apps").write_text(""); self.assertEqual(self.command("ready"), (0, "no application is listed. nyx add <folder | owner/name>\n"))


if __name__ == "__main__":
    unittest.main()
