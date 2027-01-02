# SPDX-License-Identifier: AGPL-3.0-only
"""A change is not blamed for tests that fail on the main branch without it: it waits until those pass, and is then tested together with the main branch. One more failing test, or names that can't be told, and it is handed back as any other."""
import html, json, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, decide, merging, run, service, session, state, suggest
import test_decide, test_decide_host, test_fits_main, test_not_run, test_revisions

OLD, NEW = "test_old (m.A.test_old)", "test_new (m.A.test_new)"
ONE, TWO = f"FAIL: {OLD}\n\nFAILED (failures=1)\n", f"FAIL: {OLD}\nFAIL: {NEW}\n\nFAILED (failures=2)\n"
CHECK = f'''echo ran >> "$COUNT"
if [ -e mended.txt ]; then
  if [ -e both.txt ]; then printf 'FAIL: test_both (m.A.test_both)\\n\\nFAILED (failures=1)\\n'; exit 1; fi
  exit 0
fi
if [ -e broken.txt ]; then printf 'FAIL: {OLD}\\nFAIL: {NEW}\\n\\nFAILED (failures=2)\\n'; exit 1; fi
printf 'FAIL: {OLD}\\n\\nFAILED (failures=1)\\n'; exit 1
'''
FAILED = "Totals: 0 passed, 1 failed, 0 didn't finish. Nothing was skipped."
WISE = '[engines.wise]\nkind = "model"\nruns = "local"\nmodel = "m"\nurl = "http://127.0.0.1:9"\nstrong = true\n'
WAITS, PASSED = "waits for the main branch's tests", "passed together with the main branch"


class Names(unittest.TestCase):
    def test_the_names_of_what_failed_are_read_from_unittest_and_pytest(self):
        pytest = "FAILED t/test_a.py::test_x[1] - assert 1 == 2\nERROR t/test_a.py::test_y\n"
        for output, names in ((ONE, [OLD]), (TWO, [NEW, OLD]), (ONE.replace("FAIL:", "\x1b[31mFAIL:"), [OLD]), ("ERROR: setUpClass (m.B)\nFAILED (errors=1, skipped=2, expected failures=1)\n", ["setUpClass (m.B)"]),
                              (ONE + "test_a.py FAILED\n\n" + ONE.replace("old", "other") + "test_b.py FAILED\n", sorted([OLD, "test_a.py", OLD.replace("old", "other"), "test_b.py"])),
                              (pytest + "===== 1 failed, 3 passed, 1 error in 0.12s =====\n", ["t/test_a.py::test_x[1]", "t/test_a.py::test_y"]), (pytest + "1 failed, 1 error in 61.20s (0:01:01)\n", ["t/test_a.py::test_x[1]", "t/test_a.py::test_y"])):
            with self.subTest(output): self.assertEqual(run.failing_tests(output), names)
    def test_what_does_not_add_up_names_nothing(self):
        for output in ("", "it went wrong\n", f"FAIL: {OLD}\n", "FAILED (failures=1)\n", "test_a.py FAILED\n", ONE.replace("=1", "=2"), ONE.replace("=1", "=1, unexpected successes=1"), "ERROR: the disk is full\n" + ONE,
                       "FAILED a.py::test_x\n", "FAILED a.py::test_x\n2 failed in 0.1s\n", "ERROR a.py - ImportError\n1 error in 0.1s\n", "FAILED a.py::test_x[1 - 2] - no\n1 failed in 0.1s\n", ONE + "FAILED a.py::test_x\n1 failed in 0.1s\n"):
            with self.subTest(output): self.assertIsNone(run.failing_tests(output))
    def test_only_the_very_same_names_under_the_same_commands_are_the_same(self):
        ran = lambda *each: {"each": [how for how, _ in each], "which": [names for _, names in each]}
        a, b, unnamed, fine = ("failed", ["a"]), ("failed", ["a", "b"]), ("failed", None), ("passed", None)
        for before, after in ((ran(a), ran(a)), (ran(a, fine), ran(a, fine)), (ran(a, b), ran(a, fine)), (ran(a, unnamed), ran(a, fine))): self.assertTrue(run.same_failing(before, after), (before, after))
        for before, after in ((ran(a), ran(b)), (ran(b), ran(a)), (ran(unnamed), ran(unnamed)), (ran(a), ran(unnamed)), (ran(fine), ran(a)), (ran(a, fine), ran(a, a)), (ran(a), ran(fine)), (ran(a), ran(a, fine)), (ran(), ran()),
                              (ran(a, a), ran(a, ("skipped", None))), (ran(a, a), ran(a, ("didn't finish", None))), ({"each": ["failed"]}, {"each": ["failed"]})): self.assertFalse(run.same_failing(before, after), (before, after))
        crashed = lambda output: {"each": ["failed"], "which": [run.failing_tests(output)]}   # a file that crashed without a summary makes the two differ
        self.assertFalse(run.same_failing(crashed(ONE + "test_a.py FAILED\n"), crashed(ONE + "test_a.py FAILED\ntest_b.py FAILED\n")))


    def test_a_long_line_made_to_be_slow_is_read_in_a_moment(self):
        began = time.monotonic()
        for line in ("=" * 1_000_000, "= in " * 200_000, "a in 1" * 200_000, "FAILED a::b - " * 70_000, "FAILED (" * 120_000, f"FAIL: x\n\nFAILED (failures={'1' * 5000})", f"FAILED a::b\n{'1' * 5000} failed in 0.1s"):
            self.assertIsNone(run.failing_tests(line + "\n"))
        self.assertLess(time.monotonic() - began, 10)


class Built(test_not_run.Base):
    def setUp(self):
        super().setUp(); (self.app / "check.sh").write_text(CHECK.replace("$COUNT", str(self.root / "count"))); self.settings(test_not_run.LISTED, 'on_commit = ["sh check.sh"]')
        self.git("config", "user.name", "someone"); self.git("config", "user.email", "someone@example.com")   # so that a merge could be offered
        host = self.home.config / "host.toml"; host.write_text(host.read_text() + 'chief = "wise"\n' + WISE)
        held = unittest.mock.patch.object(suggest.engines, "available", lambda host, home: {}); held.start(); self.addCleanup(held.stop)
    def record(self, do):
        st = self.home.state()
        try: return do(st)
        finally: st.db.close()
    def kept(self, pull): return self.record(lambda st: service.main_fails(st, pull))
    def made(self, *turns):
        """The one change that is proposed, with a review that found nothing beside it."""
        self.planned(); self.build(self.does(*turns)); (pull,) = self.pulls()
        review = {"done": ["it works"], "answers": [["holds", ""]], "findings": [], "why": "", "by": "critic", "garbled": False, "beyond": [], "missing": []}
        self.record(lambda st: st.note(pull["id"], f"review/{pull['content']['commit']}", review)); return pull
    def need(self, pull): return next(one for one in service.needs(self.home) if one["id"] == pull["id"])["need"]

    def test_the_same_failing_test_is_asked_about_once_and_waits(self):
        main = run.git(self.app, "rev-parse", "origin/main"); pull = self.made(); self.assertEqual((len(self.asked), pull["status"]), (1, run.HELD)); self.assertNotIn("tried again", self.results())
        self.assertIn(f"Nyx could not tell: {run.SAME_FAIL}.", pull["content"]["tests"]); self.assertEqual(self.kept(pull)["stands"], "waits"); self.assertEqual(self.kept(pull)["base"], main)
        need = self.need(pull); self.assertNotIn("lacks", need); self.assertFalse(need["yours"]); self.assertEqual([one["label"] for one in need["options"]], ["Reject"]); decide.look(self.home, "example"); self.assertEqual(self.status(pull["id"]), run.HELD)
        self.assertEqual(service.merge(self.home, pull["id"], service.item(self.home, pull["id"])["fingerprint"], "the-owner")["result"], run.REFUSED)
        self.assertEqual((run.git(self.app, "rev-parse", "origin/main"), self.status(pull["id"])), (main, run.HELD))
    def test_one_more_failing_test_is_handed_back_and_is_work_left(self):
        pull = self.made(lambda folder: (folder / "broken.txt").write_text("x\n")); self.assertEqual(len(self.asked), 2); self.assertIn("tried again", self.results())
        self.assertIn(run.UNSURE, pull["content"]["tests"]); self.assertNotIn(run.SAME_FAIL, pull["content"]["tests"]); self.assertIsNone(self.kept(pull)); self.assertIn("Its tests do not pass", self.need(pull)["lacks"])
    def test_names_that_can_not_be_told_leave_everything_as_it_was(self):
        (self.app / "check.sh").write_text("echo it went wrong\nexit 1\n"); self.commit("no names"); pull = self.made()
        self.assertEqual(len(self.asked), 2); self.assertIsNone(self.kept(pull)); self.assertIn("Its tests do not pass", self.need(pull)["lacks"])
    def test_every_view_says_that_it_waits_and_none_that_its_tests_passed(self):
        pull = self.made(); ask = "The main branch's own tests fail, and the same ones fail with this change"
        code, shown = self.command("show", pull["id"][:8]); self.assertEqual(code, 0); code, listed = self.command("inbox"); self.assertEqual(code, 0)
        typed, said = ["/quit"], []; session.run(self.home, lambda prompt: typed.pop(0), said.append)
        page, one, inbox = html.unescape(self.page(pull["id"])), api.answer(self.home, f"/items/{pull['id']}", {}), api.answer(self.home, "/inbox", {})
        self.assertIn(run.SAME_FAIL, " ".join(shown.split())); self.assertIn(WAITS, json.dumps(one["item"]["rests"])); self.assertIn(WAITS, json.dumps(next(each for each in inbox if each["id"] == pull["id"])["rests"]))
        for text in (listed, "\n".join(said), page, json.dumps(inbox)): self.assertIn(ask, " ".join(text.split()))
        for text in (shown, listed, "\n".join(said), page, json.dumps(one), json.dumps(inbox)): self.assertNotIn("tests passed", text); self.assertNotIn(PASSED, text)
        service.stop(self.home, "the-owner"); self.assertIn("once you let Nyx run again", self.need(pull)["ask"])


class Waits(test_fits_main.Fits):
    def waits(self, file="new.txt"):
        """A change that waits for the main branch's tests, which fail; `both.txt` breaks what passes once they are mended."""
        self.check(CHECK); self.good("1", files=((file, "x\n"),), tests=f"{FAILED} Nyx could not tell: {run.SAME_FAIL}."); self.task(); item = service.item(self.home, "1")
        self.record(lambda st: st.say("main fails/1", json.dumps([item["content"]["commit"], "waits", item["content"]["base"], run.time.time(), ""]))); return item
    def kept(self): return self.record(lambda st: service.main_fails(st, st.item("1")))
    def mend(self): (self.app / "mended.txt").write_text("x\n"); self.commit("mended")
    def anew(self, soon=True):
        """One look, as `nyx suggest --goals` takes it; with `soon`, the time between two looks is over."""
        with unittest.mock.patch.object(service, "LOOKS", 0 if soon else service.LOOKS): return service.tested_anew(self.home, "example")
    def rest(self): return next(one for one in service.item(self.home, "1", shares=True)["rests"] if one["what"] == "Tests of this commit")
    def still_waits(self, item, main):
        """It waits as before, and nobody can merge it."""
        self.assertEqual(self.kept()["stands"], "waits"); self.look(); self.assertEqual(self.merge(item)["result"], run.REFUSED); self.assertEqual((self.status("1"), self.at(), self.wise.asked), (run.HELD, main, []))

    def test_while_it_waits_neither_the_chief_nor_a_press_merges_it_and_the_main_branch_is_not_tested_over_and_over(self):
        item = self.waits(); self.still_waits(item, self.at()); self.assertEqual(self.anew(), []); self.assertEqual(self.runs(), 0)   # nothing is new since it was built
        (self.app / "other.txt").write_text("x"); self.commit("another file"); (said,) = self.anew(); self.assertIn("do not all pass yet", said); self.assertEqual((self.runs(), self.kept()["base"]), (1, self.at())); self.still_waits(item, self.at())
        self.assertIn("looked at again on", self.rest()["lines"][1]); self.assertEqual(self.anew(), []); self.assertEqual(self.runs(), 1)
        with unittest.mock.patch.object(service, "MAIN_AGAIN", 0): self.anew(); self.assertEqual(self.runs(), 2)   # the same commit after an hour
    def test_once_the_main_branch_is_mended_it_is_tested_with_it_and_the_chief_decides(self):
        item = self.waits(); self.mend(); (said,) = self.anew(); self.assertIn(PASSED, said); self.assertEqual((self.kept()["stands"], self.kept()["base"], self.runs(), self.status("1")), ("passed", self.at(), 2, run.HELD))
        self.assertEqual((self.rest()["short"], self.rest()["look"]), (PASSED, False)); self.assertIn("1 passed, 0 failed", self.rest()["lines"][0]); self.assertIn(("test", merging.PASSED), self.lines()); self.assertFalse((self.home.data / "work/example/together").exists())
        self.look(); self.assertEqual(self.status("1"), run.DONE); parts = json.loads(self.wise.asked[-1][1][0]["content"])["inputs"]; self.assertIn("all passed: Totals: 1 passed", next(one["text"] for one in parts if one["id"] == "tested again")); self.assertTrue((self.app / "new.txt").exists())
    def test_without_a_chief_the_owner_is_offered_the_merge_once_it_passed(self):
        self.host_is(""); item = self.waits(); self.assertEqual(self.labels(self.need(item)), ["Reject"]); self.mend(); self.anew(); self.assertEqual(self.labels(self.need(item)), ["Merge", "Reject"])
        came = self.merge(item); self.assertEqual(came["result"], run.DONE); self.assertNotIn("was not tested together", came["reason"])
    def test_where_waiting_changes_take_every_place_the_owner_may_merge_one_knowingly_and_the_chief_never(self):
        item = self.waits("one.txt"); second = self.good("2", files=(("two.txt", "x\n"),)); self.record(lambda st: st.say("main fails/2", json.dumps([second["content"]["commit"], "waits", second["content"]["base"], run.time.time(), ""])))
        self.assertFalse(self.need(item)["yours"]); mends, main = self.good("3", files=(("mended.txt", "x\n"),)), self.at()
        for one in (item, second):
            found = self.need(one); self.assertTrue(found["yours"]); self.assertEqual(self.labels(found), ["Merge", "Reject"]); self.assertIn("the same ones fail with it. Another change waits for its place", found["ask"])
        self.assertEqual(self.merge(mends)["result"], run.REFUSED); self.look(); self.assertEqual((self.status("1"), self.status("2"), self.at()), (run.HELD, run.HELD, main))   # the chief decides neither
        self.host_is(""); self.assertEqual(self.merge(item)["result"], run.DONE); self.assertNotEqual(self.at(), main); self.assertEqual(self.labels(self.need(mends)), ["Merge", "Reject"])   # its place is free
    def test_changes_that_all_wait_for_the_same_tests_are_not_said_to_mend_them(self):
        item = self.waits("1.txt")
        for id in "23": one = self.good(id, files=((f"{id}.txt", "x\n"),)); self.record(lambda st: st.say(f"main fails/{id}", json.dumps([one["content"]["commit"], "waits", one["content"]["base"], run.time.time(), ""])))
        self.assertFalse(self.need(item)["yours"])
    def test_where_it_is_merged_by_hand_the_reason_stands_in_the_question_too(self):
        self.host_is(""); item = self.waits(); self.settings('on_commit = ["sh check.sh"]', "on_commit = []"); self.anew(); self.git("config", "commit.gpgsign", "true")
        ask = self.need(item)["ask"]; self.assertTrue(ask.startswith("Whether the main branch's own tests pass can't be told: the application names no tests to run."), ask); self.assertIn("merge it yourself", ask)
    def test_where_the_main_branchs_tests_can_not_be_run_the_owner_is_asked_with_the_reason(self):
        self.host_is(""); item = self.waits(); self.settings('on_commit = ["sh check.sh"]', "on_commit = []"); self.anew(); self.assertEqual(self.kept()["stands"], service.UNRUN)
        found = self.need(item); self.assertTrue(found["yours"]); self.assertEqual(self.labels(found), ["Merge", "Reject"]); self.assertIn("can't be told: the application names no tests to run", found["ask"]); self.assertTrue(self.rest()["look"])
        self.settings("on_commit = []", 'on_commit = ["sh check.sh"]'); self.anew(); self.assertEqual(self.kept()["stands"], "waits"); self.assertEqual(self.labels(self.need(item)), ["Reject"])
    def test_what_breaks_together_with_the_mended_main_branch_is_built_again(self):
        self.waits("both.txt"); self.mend(); main = self.at(); (said,) = self.anew(); self.assertIn("is built again", said); self.assertEqual((self.status("1"), self.at(), self.runs(), self.wise.asked), (run.REJECTED, main, 4, []))
        self.assertIn("breaks tests that pass without it", service.item(self.home, "1")["reason"]); self.assertFalse(self.record(lambda st: st.last_seen("example", "fix", "plan/t")))
    def test_without_a_chief_what_breaks_is_the_owners_to_have_built_again(self):
        self.host_is(""); item = self.waits("both.txt"); self.mend(); main = self.at(); self.anew(); self.assertEqual(self.kept()["stands"], "breaks"); found = self.need(item)
        self.assertTrue(found["yours"]); self.assertEqual(self.labels(found), [service.AGAIN, "Reject"]); self.assertIn("breaks tests that pass without it", found["ask"]); self.assertEqual((self.merge(item)["result"], self.rest()["look"]), (run.REFUSED, True))
        self.assertEqual(service.again(self.home, "1", "the-owner")["result"], run.DONE); self.assertEqual((self.status("1"), self.at()), (run.REJECTED, main)); self.assertFalse(self.record(lambda st: st.last_seen("example", "fix", "plan/t")))
    def test_strangers_words_are_not_sent_back_by_themselves(self):
        self.waits("both.txt"); self.record(lambda st: st.db.execute("update items set marks = ? where id = '1'", (json.dumps(["U"]),))); self.mend(); self.anew(); self.assertEqual((self.kept()["stands"], self.status("1")), ("breaks", run.HELD))
    def test_a_change_that_waits_for_a_yes_is_offered_no_merge_while_it_waits(self):
        item = self.waits(); self.record(lambda st: (st.db.execute("update items set marks = ? where id = '1'", (json.dumps(["U"]),)), st.set_item("1", run.WAITING, "a yes"))); item, main = service.item(self.home, "1"), self.at()
        found = self.need(item); self.assertEqual(self.labels(found), ["Approve", "Reject"]); self.assertIn(WAITS, found["ask"]); self.assertEqual(self.merge(item)["result"], run.REFUSED); self.assertEqual((self.at(), self.status("1")), (main, run.WAITING))
    def test_what_can_not_be_told_is_the_owners_and_says_so(self):
        item = self.waits(); self.mend()
        with unittest.mock.patch.object(merging, "together", lambda *given: (merging.UNTELLABLE, "no room")): self.anew()
        self.assertEqual((self.kept()["base"], self.kept()["stands"]), (self.at(), service.UNRUN)); main = self.at(); self.look(); self.assertEqual((self.status("1"), self.at()), (run.HELD, main))   # not the chief's
        found = self.need(item); self.assertTrue(found["yours"]); self.assertIn("Merge this change although whether it works together with the main branch can't be told: no room?", found["ask"]); self.assertEqual(self.labels(found), ["Merge", "Reject"])
    def test_a_run_that_is_cut_off_leaves_it_waiting_and_the_next_look_finishes_it(self):
        item = self.waits(); self.mend()
        def dies(*given): raise KeyboardInterrupt
        for where in ("together", "alone"):
            with unittest.mock.patch.object(merging, where, dies), self.assertRaises(KeyboardInterrupt): self.anew()
            self.still_waits(item, self.at())
        self.anew(); self.assertEqual(self.kept()["stands"], "passed")
    def test_under_a_stop_nothing_is_tested_and_one_put_on_meanwhile_keeps_it_waiting(self):
        self.waits(); self.mend(); service.stop(self.home, "the-owner"); self.assertEqual(self.anew(), []); self.assertEqual(self.runs(), 0); service.resume(self.home, "the-owner")
        for name in ("together", "alone"):   # after the two, and between the main branch alone and the two
            real, before = getattr(merging, name), self.runs()
            def stopped(*given): came = real(*given); service.stop(self.home, "the-owner"); return came
            with unittest.mock.patch.object(merging, name, stopped): self.anew()
            self.assertEqual(self.runs(), before + (2 if name == "together" else 1)); self.assertEqual(self.kept()["stands"], "waits"); service.resume(self.home, "the-owner")
        self.anew(); self.assertEqual(self.kept()["stands"], "passed")
    def test_a_no_given_while_it_is_tested_stands(self):
        self.waits(); self.mend(); real, main = merging.together, self.at()
        def refused(*given): came = real(*given); service.reject(self.home, "1", "the-owner"); return came
        with unittest.mock.patch.object(merging, "together", refused): self.anew()
        self.look(); self.assertEqual((self.status("1"), self.at(), self.kept()["stands"]), (run.REJECTED, main, "waits"))
    def test_a_second_look_at_once_or_beside_another_runs_no_test(self):
        self.waits(); self.mend()
        with state.working(self.home.data / "together", "example"): self.assertEqual(self.anew(), [])
        self.assertEqual(self.runs(), 0)
        with unittest.mock.patch.object(merging, "together", lambda *given: (merging.UNTELLABLE, "no room")): self.anew(soon=False); self.assertEqual(self.runs(), 1)
        with unittest.mock.patch.object(service, "MAIN_AGAIN", 0): self.assertEqual(self.anew(soon=False), []); self.assertEqual(self.runs(), 1)
    def test_with_settings_that_can_not_be_read_nothing_is_run(self):
        self.waits(); self.mend(); (self.app / ".nyx/app.toml").write_text("odd = = 1\n"); self.commit("broken"); self.assertEqual(self.anew(), []); self.assertEqual((self.runs(), self.kept()["stands"]), (0, "waits"))


class Revised(test_revisions.Revisions):
    def test_a_revision_waits_by_its_own_commit_and_one_that_breaks_more_does_not(self):
        (self.app / "check.sh").write_text(CHECK.replace("$COUNT", str(self.root / "count"))); self.settings('["test -f fixed.txt", "echo all good"]', '["sh check.sh"]')
        kept = lambda: self.record(lambda st: service.main_fails(st, st.item(self.item["id"])))
        first = self.begun(); self.assertEqual(kept()["stands"], "waits"); self.flow(self.engine()); self.revised(first); self.assertEqual((kept()["stands"], len(self.started)), ("waits", 1)); self.assertFalse(self.need()["yours"])
        def breaks(app, job, brief, inputs, folder): (pathlib.Path(folder) / "broken.txt").write_text("x\n"); return "broke it"
        self.ask(); self.flow(breaks); self.assertIn(run.UNSURE, self.now()["content"]["tests"]); self.assertIsNone(kept())


for case, base in ((Built, test_not_run.Base), (Waits, test_fits_main.Fits), (Revised, test_revisions.Revisions)):
    for name in [name for name in dir(base) if name.startswith("test_")]: setattr(case, name, None)   # their set-ups, without their tests


class AtTheHost(test_decide_host.AtHost):
    def waiting_yes(self):
        """A pull request with the owner's yes, which waits for the code host's checks: it, and what writes down how it stands with the main branch."""
        self.owner_alone(); self.runs = [("tests", "in_progress", None)]; self.opened(); item = service.item(self.home, "1")
        kept = lambda stands: self.record(lambda st: st.say("main fails/1", json.dumps([self.sha, stands, item["content"].get("base", ""), run.time.time(), "it breaks tests"])))
        kept(service.UNRUN); self.assertEqual(service.merge(self.home, "1", item["fingerprint"], "the-owner")["result"], service.WAITS)
        return item, kept
    def not_merged(self):
        self.runs = [("tests", "completed", "success")]; self.later(); self.look(); self.assertNotEqual(self.status("1"), run.DONE); self.assertFalse(any(method == "PUT" for method, *_ in self.asked))
    def test_a_yes_that_waits_for_the_code_host_ends_when_nyx_finds_that_the_change_breaks_tests(self):
        item, _ = self.waiting_yes()
        with unittest.mock.patch.object(merging, "alone", lambda *given: (True, "fine", False)), unittest.mock.patch.object(merging, "together", lambda *given: (merging.BREAKS, "it breaks tests")), unittest.mock.patch.object(service, "MAIN_AGAIN", 0): service.tested_anew(self.home, "example")
        self.assertIsNone(self.record(lambda st: service.owners_merge(st, item))); self.not_merged()
    def test_a_yes_that_still_waits_merges_no_change_that_is_known_to_break_tests(self):
        item, kept = self.waiting_yes(); kept("breaks"); self.assertIsNotNone(self.record(lambda st: service.owners_merge(st, item))); self.not_merged()


for name in [name for name in dir(test_decide_host.AtHost) if name.startswith("test_")]: setattr(AtTheHost, name, None)


class OneUnluckyRun(Built):
    def test_under_a_stop_no_second_try_is_begun_and_the_task_is_taken_up_after_it(self):
        self.settings('"sh check.sh"', '"test ! -e broken.txt"'); self.planned()
        def breaks(folder): (folder / "broken.txt").write_text("x\n"); self.home.stop_file.write_text("")
        self.build(self.does(breaks, lambda folder: None)); self.assertEqual((len(self.asked), self.pulls()), (1, [])); self.assertIsNone(self.record(lambda st: st.last_ran("example", "build"))[0])   # its time did not pass
        self.home.stop_file.unlink(); self.build(self.does(lambda folder: (folder / "broken.txt").unlink())); self.assertEqual((len(self.asked), len(self.pulls())), (2, 1))   # its change was kept, so its engine is told why it was not taken and mends that one
        self.assertIn("it breaks tests that pass without it", self.asked[1][0])
    def test_a_change_whose_second_run_passes_stands_by_it_and_names_what_failed_once(self):
        once = self.root / "once"; (self.app / "check.sh").write_text(f'if [ -e fixed.txt ] && [ ! -e "{once}" ]; then : > "{once}"; echo unlucky; exit 1; fi\nexit 0\n'); self.commit("an unsteady test"); pull = self.made(); self.assertTrue(once.exists())
        text = pull["content"]["tests"]; self.assertTrue(text.startswith("Totals: 1 passed, 0 failed, 0 didn't finish. Nothing was skipped."), text); self.assertIn(f"Nyx: {run.ONCE}: `sh check.sh`.", text)
        self.assertEqual(service.tests_ended(text), "passed"); self.assertIsNone(self.kept(pull))
        self.assertEqual(self.record(lambda st: decide.unfinished(st, run.applications(self.home)["example"], pull)), "")   # its chief has nothing to send back
    def test_what_could_not_be_run_beside_it_stays_said_with_why(self):
        once = self.root / "once"; (self.app / "check.sh").write_text(f'if [ -e fixed.txt ] && [ ! -e "{once}" ]; then : > "{once}"; exit 1; fi\nexit 0\n'); self.settings('on_commit = ["sh check.sh"]', 'on_commit = ["sh check.sh", "no-such-program-here"]'); text = self.made()["content"]["tests"]
        self.assertTrue(text.startswith("Totals: 1 passed, 0 failed"), text); self.assertIn("Not run: ", text); self.assertIn("no-such-program-here", text); self.assertIn("same on the main branch", text); self.assertIn(f"Nyx: {run.ONCE}: `sh check.sh`.", text)


if __name__ == "__main__":
    unittest.main()
