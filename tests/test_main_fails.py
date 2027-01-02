# SPDX-License-Identifier: AGPL-3.0-only
"""While the main branch's own tests fail and nothing changed, a job with proof waits: it runs no test, starts no engine, and says why once."""
import dataclasses, html, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, connectors, engines, run, service, session, ui
import test_got_nowhere, test_not_run

WORDS = "the main branch's own tests don't all pass on commit "
KEPT, JOB = "red/example/build", ("example", "build")


class Waits(test_got_nowhere.Base, test_not_run.Base):
    def setUp(self):
        super().setUp(); self.count, self.at, self.engine = self.root / "count", time.time(), self.does()
        self.settings(test_not_run.LISTED, f'on_commit = ["case $PWD in */main-base) echo ran >> {self.count};; esac; exit 1"]')   # counted on the main branch's copy alone: another job runs it in the checkout
        self.settings("[jobs.build]", "[jobs.build]\nproof = true"); self.asking()
    def look(self, only=None):
        """What the builder's next look came to, a little over the time it waits after one that failed."""
        self.at += run.AGAIN + 1
        return next(what for _, job, what in run.cycle(self.home, {"coder": self.engine}, now=self.at, due_only=not only, only=only) if job == "build")
    def ran(self): return len(self.count.read_text().splitlines()) if self.count.exists() else 0
    def kept(self): return self.record(lambda st: st.said_of(KEPT))
    def said(self): return [line for line in service.log(self.home, limit=None) if WORDS in line.get("reason", "")]
    def job(self): return next(one for one in service.jobs(self.home) if (one["app"], one["job"]) == JOB)
    def waits(self): return service.status(self.home)["applications"]["example"]["waits"]
    def once_more(self, look):
        """This look runs the main branch's tests exactly once, and the one after it not at all."""
        before = self.ran(); look(); self.assertEqual(self.ran(), before + 1); self.look(); self.assertEqual(self.ran(), before + 1)

    def test_it_waits_at_one_commit_says_why_once_and_every_interface_tells_it(self):
        first = self.look(); lines = len(service.log(self.home, limit=None)); self.assertEqual([self.look(), self.look()], [first, first])
        self.assertEqual((self.ran(), self.asked, self.pulls()), (1, [], [])); self.assertEqual(len(service.log(self.home, limit=None)), lines)
        why = first.removeprefix("skipped: "); head = run.git(self.app, "rev-parse", "refs/remotes/origin/main")
        self.assertRegex(why, rf"^{WORDS}{head[:10]}, since \d{{4}}-\d\d-\d\d \d\d:\d\d, so nothing can be proved against them: Totals: 0 passed, 1 failed")
        (line,) = self.said(); self.assertEqual((line["job"], line["end"]), ("build", run.OWNERS)); self.assertTrue(why.startswith(line["reason"])); self.assertIn(", since 2", line["reason"])
        about = self.job(); self.assertEqual((about["last"], about["ok"], service.standing(about, "")), (f"skipped: {line['reason']}", False, "skipped"))
        self.assertEqual(self.waits(), {"build": why}); self.assertEqual(api.answer(self.home, "/status", {})["applications"]["example"]["waits"], {"build": why})
        for words in (("status",), ("status", "example")): code, shown = self.command(*words); self.assertEqual(code, 0); self.assertIn(f"  build waits: {why}\n", shown)
        typed, shown = ["/status", "/quit"], []; session.run(self.home, lambda prompt: typed.pop(0), shown.append); self.assertIn(f"    build waits: {why}", shown)
        self.assertIn(f"skipped: {line['reason']}", html.unescape(ui.page(self.home, "token", view="agents")))

    def test_another_commit_a_person_and_a_day_have_the_tests_run_once_more(self):
        self.once_more(self.look)
        with self.subTest("another commit"): self.commit("more"); self.once_more(self.look)
        with self.subTest("a person runs it"): self.once_more(lambda: self.look(only=JOB))
        with self.subTest("a person asks for something"): self.asking("add another file"); self.once_more(self.look)
        def after_a_day():
            with unittest.mock.patch.object(run, "RED_FOR", 0): self.look()
        with self.subTest("a day has passed"): self.once_more(after_a_day)
        self.assertEqual(self.asked, [])

    def test_other_test_settings_are_another_mark_and_have_the_tests_run_again(self):
        self.look(); application = run.applications(self.home)["example"]; config, mark = application.config, run.red_mark(self.home, application)
        for other in ({"tests": {**config["tests"], "on_commit": ["false"]}}, {"build": {**config["build"], "prepare": ["true"]}}):
            with self.subTest(other): found = run.red_mark(self.home, dataclasses.replace(application, config={**config, **other})); self.assertEqual(found[0], mark[0]); self.assertNotEqual(found, mark)
        host = self.home.config / "host.toml"; host.write_text(host.read_text().replace('tests = "open"\n', 'tests = "open"\nkeeps = ["SHOP_SETTING"]\n'))
        found = run.red_mark(self.home, application); self.assertEqual(found[0], mark[0]); self.assertNotEqual(found, mark); self.once_more(self.look)

    def test_once_they_pass_the_engine_is_asked_and_nothing_is_kept(self):
        self.look(); self.assertIsNotNone(self.kept()); self.settings("exit 1", "true"); self.look()
        self.assertTrue(self.asked); self.assertIsNone(self.kept()); self.assertEqual(self.waits(), {})

    def test_tests_that_could_not_run_or_did_not_finish_are_not_kept_as_failed(self):
        for old, new, runs in (("exit 1", "exit 127", 2), ("exit 127", "kill -9 $$", 2), ("prepare = []", 'prepare = ["false"]', 0)):
            with self.subTest(new):
                self.settings(old, new); before = self.ran()
                for _ in range(2): self.assertTrue(self.look().startswith("skipped: the main branch's own tests don't all pass, so")); self.assertIsNone(self.kept()); self.assertEqual(self.waits(), {})
                self.assertEqual(self.ran(), before + runs)
        self.assertEqual(self.asked, [])

    def test_tests_that_ended_under_a_stop_or_while_nyx_is_ended_are_not_kept(self):
        self.addCleanup(engines.OVER.clear)
        for does, undoes in ((self.home.stop_file.touch, self.home.stop_file.unlink), (engines.OVER.set, engines.OVER.clear)):
            with self.subTest(does):
                self.commit("more"); before = self.ran()
                with self.measuring(after=lambda count, folder: does()): self.look()
                undoes(); self.assertEqual(self.ran(), before + 1); self.assertIsNone(self.kept()); self.once_more(self.look)

    def test_nyx_ended_while_they_run_or_before_the_line_is_written(self):
        def dies(*given): raise KeyboardInterrupt
        with self.measuring(after=dies), self.assertRaises(KeyboardInterrupt): self.look()
        self.assertEqual(self.ran(), 1); self.assertIsNone(self.kept()); self.assertEqual(self.said(), []); self.once_more(self.look); self.assertEqual(len(self.said()), 1)
        self.commit("more"); real = run.record
        def record(home, **entry):
            if WORDS in entry.get("reason", ""): raise KeyboardInterrupt
            return real(home, **entry)
        with unittest.mock.patch.object(run, "record", record), self.assertRaises(KeyboardInterrupt): self.look()
        self.assertEqual((self.ran(), len(self.said())), (3, 1))
        for _ in range(2): self.look(); self.assertEqual((self.ran(), len(self.said())), (3, 2))

    def test_after_another_reason_stood_in_its_place_it_is_said_again(self):
        first = self.look(); host = self.home.config / "host.toml"; before = host.read_text(); host.write_text(before.replace('tests = "open"\n', ""))
        self.assertIn("a proof needs the application's tests run", self.look()); self.assertIn("a proof needs", self.job()["last"]); self.assertEqual(self.waits(), {})
        host.write_text(before); self.assertEqual(self.look(), first); self.assertIn(WORDS, self.job()["last"]); self.assertEqual(self.waits(), {"build": first.removeprefix("skipped: ")}); self.assertEqual(self.ran(), 1)

    def test_its_card_goes_on_saying_why_after_another_line_of_the_job(self):
        self.settings("[jobs.plan]", '[sources.inbox]\nconnector = "folder"\nlocation = "inbox"\n[jobs.plan]'); self.settings('reads = ["owner", "plan"]', 'reads = ["owner", "inbox", "plan"]')
        reads = lambda **does: unittest.mock.patch.object(connectors, "reading", **does)
        with reads(return_value=([], "")): self.look()
        before = self.job()["last"]; self.assertIn(WORDS, before)
        def still(result, words):
            line = [line for line in service.log(self.home, limit=None) if line.get("job") == "build" and line.get("stage") in ("sense", "decide")][-1]
            self.assertEqual(line["result"], result); self.assertIn(words, line["reason"])   # the ledger's last line of the job is another one
            about = self.job(); self.assertEqual((about["last"], about["ok"], service.standing(about, "")), (before, False, "skipped"))
            self.assertIn(before, html.unescape(ui.page(self.home, "token", view="agents"))); self.assertEqual((self.ran(), len(self.said()), self.asked), (1, 1, []))
        with reads(side_effect=OSError("down")): self.look()
        still("unknown", "source inbox: ")
        with reads(return_value=([], "")), unittest.mock.patch.object(run, "LATER", 0): self.look()
        still("read again", "source inbox")
        run.record(self.home, app="example", job="build", stage="decide", item="0" * 20, kind="pull-request", result="skipped", reason="not revised yet: coding tasks a day: 3 of 3", end=run.LIMIT)   # as `revised` writes it
        still("skipped", "not revised yet: ")
        self.settings("exit 1", "true")
        with reads(return_value=([], "")): self.look()
        self.assertTrue(self.asked); self.assertNotIn(WORDS, self.job()["last"])   # once it waits no longer, its own last line is told again

    def test_a_job_without_proof_goes_on_as_before(self):
        self.settings("proof = true", "proof = false"); self.look(); self.assertTrue(self.asked); self.assertIsNone(self.kept()); self.assertEqual(self.waits(), {})


if __name__ == "__main__":
    unittest.main()
