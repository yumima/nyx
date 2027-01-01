# SPDX-License-Identifier: AGPL-3.0-only
"""The chief decides first about plans and changes, and the owner only what it can't: each yes it may give, and each it may not."""
import json, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import decide, guard, nyx, run, service, suggest, ui
import test_merging

HOST = '''owner = "the-owner"
[engines.wise]
kind = "model"
runs = "local"
model = "m"
url = "http://127.0.0.1:9"
strong = true
[applications.example]
plans = "ask"
tests = "open"
'''
PLAN = '[jobs.plan]\nenabled = true\npurpose = "plan"\nreads = ["owner"]\nmakes = ["item"]\nmode = "draft"\nschedule = "on_new"\n'


class Wise:
    """The chief's engine: it gives the answer the test names, by the label of what is offered."""
    room = 100000
    def __init__(self): self.says, self.asked = "yes", []
    def ask(self, system, turns, **more):
        self.asked.append((system, turns)); shown = json.loads(turns[0]["content"])["inputs"][0]["text"]
        if self.says == "unsure": return json.dumps({"answer": "0", "why": "", "wrong_if": "", "missing": "which colour you want"})
        want = ("Approve:", "Merge:", "Have it fixed:", "Build it again:") if self.says == "yes" else ("Reject:",)
        number = next(line.split(":")[0] for line in shown.splitlines() if any(f": {one}" in line for one in want))
        return json.dumps({"answer": number, "why": "It does what was asked." if self.says == "yes" else "Say it and name the file.", "wrong_if": "it did not", "missing": ""})


class Decide(test_merging.Merging):
    def setUp(self):
        super().setUp(); self.wise = Wise(); self.host_is(); (self.app / ".nyx/jobs/plan.md").write_text("plan\n"); (self.app / ".nyx/cases/plan.toml").write_text(""); self.settings(more=PLAN); path = self.app / ".nyx/app.toml"; before, fix, after = path.read_text().partition("[jobs.fix]"); path.write_text(before + fix + after.replace('reads = ["code"]', 'reads = ["code", "plan"]', 1)); self.settings()
        held = unittest.mock.patch.object(suggest.engines, "available", lambda host, home: {"wise": self.wise}); held.start(); self.addCleanup(held.stop)
    def host_is(self, more='chief = "wise"\n'): (self.home.config / "host.toml").write_text(HOST + more)
    def plan(self, id="p1", marks=("P",), **more):
        self.record(lambda st: (st.add_item(id, "example", "plan", "item", {"title": f"plan {id}", "spec": "do it", "files": ["a.py"], **more}, marks), st.set_item(id, run.WAITING, "")))
        return service.item(self.home, id)
    def good(self, id="1", **more):
        """A change with all that a chief needs: its tests passed on that commit, and its review found nothing."""
        item = self.change(id, **more); content = item["content"]; content = {"tests": "Totals: 1 passed, 0 failed, 0 didn't finish. Nothing was skipped.", "tested": content["commit"], **{name: value for name, value in more.items() if name != "files"}} | content
        review = {"done": ["it works"], "answers": [["holds", ""]], "findings": [], "why": "", "by": "critic", "garbled": False, "beyond": [], "missing": []}
        self.record(lambda st: (st.edit_item(id, content), st.note(id, f"review/{content['commit']}", review))); return service.item(self.home, id)
    def look(self): return decide.look(self.home, "example")
    def status(self, id): return service.item(self.home, id)["status"]
    def left(self, item, words):
        """It stays the owner's, with the reason, and the chief's yes would change nothing."""
        found = self.need_as(item); self.assertTrue(found["yours"], found); self.assertIn(words, found["note"]); self.look(); self.assertEqual(self.status(item["id"]), item["status"])

    def test_a_plan_goes_to_the_chief_and_its_yes_is_carried_out(self):
        item = self.plan(); found = self.need_as(item); self.assertEqual((found["yours"], found["chief"]), (False, "wise")); self.assertIn("The chief decides this", found["ask"]); self.assertIn("Approve", self.labels(found))   # the owner can still answer first
        self.look(); self.assertEqual(self.status("p1"), run.DONE); self.assertIn("a yes of yours", self.wise.asked[0][0])
        (line,) = [one for one in service.log(self.home, limit=None) if one["stage"] == "yes"]; self.assertEqual((line["by"], line["engine"]), (nyx.CHIEF, "wise"))
        self.record(lambda st: self.assertNotIn("p1", suggest.decided(st, "example")))   # no answer of the owner's
    def test_a_change_that_passed_everything_is_merged(self):
        self.good(); before = self.at(); self.look(); self.assertEqual(self.status("1"), run.DONE); self.assertNotEqual(self.at(), before); self.assertTrue((self.app / "new.txt").exists())
        self.assertIn("merged by the chief", run.git(self.app, "log", "-1", "--format=%B")); self.assertEqual([one["by"] for one in service.log(self.home, limit=None) if one["stage"] == "merge"], [nyx.CHIEF])
    def test_what_the_chief_does_not_approve_is_the_owners_with_its_reason(self):
        self.wise.says = "unsure"; item = self.plan(); self.look(); found = self.need_as(item); self.assertTrue(found["yours"]); self.assertEqual(self.status("p1"), run.WAITING); self.assertIn("which colour you want", found["note"])
        self.wise.says = "no"; item = self.plan("alone"); self.look(); found = self.need_as(item); self.assertTrue(found["yours"]); self.assertEqual(found["note"], "")   # beside it stands its answer, as any advice does. What it was made from is not kept, so nobody can be asked again
    def made(self, id="p1"):
        """A plan with what it was made from, as a run leaves it."""
        item = self.plan(id); self.record(lambda st: (st.step(f"run-{id}", "input", lambda: ["the goal"]), st.note(f"run-{id}", f"made/{id}", 1))); return item
    def test_a_plan_the_chief_turns_down_goes_back_to_the_planner_twice_and_then_to_the_owner(self):
        self.wise.says = "no"; item = self.made(); self.look(); row = self.record(lambda st: st.instead("p1")); self.assertEqual((row["who"], row["words"], row["stands"]), (nyx.CHIEF, "Say it and name the file.", "asked")); self.assertFalse(self.need_as(item)["yours"])
        self.look(); self.assertEqual(self.record(lambda st: st.instead("p1"))["input"], row["input"])   # asked once
        for old, new in (("p1", "p2"), ("p2", "p3")):   # as run.replaced leaves it
            self.made(new); self.record(lambda st: (st.instead_stands(old, "replaced", "", new), st.set_item(old, run.REPLACED, ""))); self.look()
        found = self.need_as(service.item(self.home, "p3")); self.assertTrue(found["yours"]); self.assertEqual(service.needs(self.home)[0]["suggestion"]["label"], service.REJECT); self.assertIsNone(self.record(lambda st: st.instead("p3")))
        self.assertEqual([one["by"] for one in service.log(self.home, limit=None) if one["stage"] == "instead"], [nyx.CHIEF] * 2)
    def test_a_plan_the_planner_can_not_better_is_the_owners(self):
        self.wise.says = "no"; item = self.made(); self.look(); self.record(lambda st: st.instead_stands("p1", "nothing", "the same plan came back")); self.assertTrue(self.need_as(item)["yours"])
    def test_a_change_the_chief_turns_down_is_built_again_with_the_reason(self):
        reads = (self.app / ".nyx/app.toml").read_text(); self.assertIn("[jobs.fix]", reads)
        self.made("p1"); self.record(lambda st: (st.set_item("p1", run.DONE, "allowed"), st.saw("example", "fix", ["plan/p1"]))); item = self.good(**{"for": "p1"}); main = self.at(); self.wise.says = "no"; self.look()
        self.assertEqual(self.status("1"), run.REJECTED); self.assertEqual(self.at(), main); self.assertNotIn(item["content"]["branch"], run.git(self.app, "branch", "--list", "nyx/*"))
        def told(st):
            self.assertEqual(st.unseen("example", "fix", ["plan/p1"]), ["plan/p1"]); self.assertIn("name the file", run.tried_before(st, "example", "fix", {"id": "plan/p1", "item": "p1"}, self.home.host(), "wise")[0]); st.add_item("next", "example", "plan", "item", {"title": "next", "after": "plan p1"}, ()); st.note("run-p1", "made/next", 1)
            self.assertEqual(run.held_back(st, "example", st.item("next"))[0], "waits")   # what comes after it is not given up
        self.record(told); self.assertEqual([one.group for one in ui.pieces(self.home, "example", service.needs(self.home)) if any(each["id"] == "p1" for each in one.items)], ["working"])
        self.record(lambda st: st.say("sent back/p1", "2")); item = self.good("2", **{"for": "p1"}); self.look(); self.assertEqual(self.status("2"), run.HELD); self.assertTrue(self.need_as(item)["yours"])
    def test_a_plan_of_which_no_change_came_is_built_again_twice_on_the_chiefs_word_and_then_is_the_owners(self):
        self.made("p1"); nothing = lambda: self.record(lambda st: (st.set_item("p1", run.DONE, "allowed"), st.saw("example", "fix", ["plan/p1"]), st.say("nothing/p1", json.dumps(["fix", "it changed no file", time.time()]))))
        for turn in range(decide.BACK):
            nothing(); self.assertFalse(self.need_as(service.item(self.home, "p1"))["yours"]); self.look(); self.assertEqual(self.record(lambda st: st.unseen("example", "fix", ["plan/p1"])), ["plan/p1"], turn)
        nothing(); found = self.need_as(service.item(self.home, "p1")); self.assertTrue(found["yours"]); self.assertIn(service.AGAIN, self.labels(found)); self.look(); self.assertEqual(self.record(lambda st: st.unseen("example", "fix", ["plan/p1"])), [])
        self.assertEqual([one["by"] for one in service.log(self.home, limit=None) if one["stage"] == "again"], [nyx.CHIEF] * decide.BACK)
    def test_what_strangers_words_led_to_is_built_again_by_a_person_alone(self):
        self.plan("p1", marks=("U", "P")); self.record(lambda st: (st.set_item("p1", run.DONE, "allowed"), st.saw("example", "fix", ["plan/p1"]), st.say("nothing/p1", json.dumps(["fix", "it changed no file", time.time()]))))
        found = self.need_as(service.item(self.home, "p1")); self.assertTrue(found["yours"]); self.assertIn(service.AGAIN, self.labels(found)); self.look(); self.assertEqual(self.record(lambda st: st.unseen("example", "fix", ["plan/p1"])), [])
    def test_a_no_to_what_was_shown_in_part_or_changed_since_sends_nothing_back(self):
        self.wise.says = "no"; item = self.made(); need = self.need_as(item); row = {"engine": "wise", "came": suggest.SUGGESTED, "label": service.REJECT, "why": "x", "cut": ""}
        for bad, mark in ((row | {"cut": "change"}, item["fingerprint"]), (row | {"why": ""}, item["fingerprint"]), (row | {"engine": "other"}, item["fingerprint"]), (row, "0" * 64)): self.assertEqual(service.back_by_chief(self.home, "p1", mark, bad)["result"], run.REFUSED)
        service.stop(self.home, "the-owner"); self.assertNotIn(service.back_by_chief(self.home, "p1", item["fingerprint"], row)["result"], ("asked", run.DONE))
    def test_the_owner_can_keep_every_yes(self):
        self.host_is('chief = "wise"\napproval = "owner"\n'); item = self.plan(); self.assertTrue(self.need_as(item)["yours"]); self.look(); self.assertEqual(self.status("p1"), run.WAITING)
    def test_with_no_chief_nothing_is_decided(self):
        self.host_is(""); item = self.plan(); self.assertTrue(self.need_as(item)["yours"]); self.look(); self.assertEqual(self.status("p1"), run.WAITING)
    def test_no_other_engine_takes_the_chiefs_place(self): self.host_is('chief = "other"\n'); self.left(self.plan(), "can't be asked now")
    def test_what_goes_out_is_never_the_chiefs(self):
        item = self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING); self.assertTrue(self.need_as(item)["yours"]); self.look(); self.assertEqual((self.status("e1"), self.sent()), (run.WAITING, []))
    def test_what_strangers_wrote_is_never_the_chiefs(self): self.left(self.plan(marks=("U",)), "strangers")
    def test_files_that_guard_or_hold_keys_or_payments_are_the_owners(self):
        for id, path, words in (("g", ".nyx/app.toml", "guards"), ("k", "src/ApiKeys.py", "keys"), ("m", "src/refund.py", "payments")): self.left(self.plan(id, files=[path]), words)
    def test_a_key_of_a_keyboard_is_no_key_that_opens_something(self):
        for path in ("app/src/ui/navigation/FKeyBar.cpp", "src/HotKeyMap.ts", "db/primary_key_index.sql", "src/monkey.py", "src/hot.key.ts"): self.assertFalse(decide.about_keys(path), path)
        for path in ("keys.py", "src/ApiKeys.py", "src/key.pem", "src/auth/KeyRing.py", "src/private_key.txt", "src/TokenStore.swift", "config/secrets.toml", "certs/SERVER.KEY"): self.assertTrue(decide.about_keys(path), path)
    def test_a_change_without_its_evidence_is_the_owners(self):
        item = self.good(); keep = item["content"]
        for change, words in (({"tests": "Totals: 0 passed, 1 failed, 0 didn't finish. Nothing was skipped."}, "tests failed"), ({"tested": ""}, "tests not run"), ({"tested": "0" * 40}, "not known")):
            self.record(lambda st: st.edit_item("1", keep | change)); self.left(service.item(self.home, "1"), words)
    def test_a_change_whose_finish_line_is_not_met_is_the_owners(self):
        item = self.good(); review = {"done": ["it works"], "answers": [["does not hold", "no"]], "findings": [{"file": "a", "line": 1, "wrong": "it breaks"}], "why": "", "by": "critic", "garbled": False, "beyond": [], "missing": []}
        with unittest.mock.patch.object(service, "rests_on", lambda st, config, one: [{"what": "Finish line", "short": "0 of 1 points met", "look": True, "lines": []}]): self.left(item, "0 of 1 points met")
    def test_a_change_with_work_left_goes_back_by_itself_and_is_never_merged_so(self):
        review = {"done": ["it works", "it says so"], "answers": [["does not hold", "no word on the page"], ["holds", ""]], "findings": [{"file": "a", "line": 1, "wrong": "it breaks"}], "why": "", "by": "critic", "garbled": False, "beyond": [], "missing": []}
        def lacking(id): item = self.good(id, **{"for": "p1"}); self.record(lambda st: st.note(id, f"review/{item['content']['commit']}", review)); return item
        self.made("p1"); self.record(lambda st: (st.set_item("p1", run.DONE, "allowed"), st.saw("example", "fix", ["plan/p1"]))); item, main = lacking("1"), self.at()
        found = self.need_as(item); self.assertFalse(found["yours"]); self.assertIn("no word on the page", found["lacks"]); self.assertNotIn("it says so", found["lacks"]); asked = len(self.wise.asked); self.look()
        self.assertEqual((self.status("1"), self.at(), len(self.wise.asked)), (run.REJECTED, main, asked)); self.record(lambda st: self.assertIn("it breaks", run.tried_before(st, "example", "fix", {"id": "plan/p1", "item": "p1"}, self.home.host(), "wise")[0]))
        review.update(answers=[["holds", ""], ["holds", ""]], findings=[]); self.record(lambda st: st.say("sent back/p1", "0")); item = lacking("3"); self.assertNotIn("lacks", self.need_as(item)); self.record(lambda st: st.edit_item("3", item["content"] | {"tests": "Totals: 0 passed, 1 failed, 0 didn't finish. Nothing was skipped."})); self.assertIn("1 failed", self.need_as(service.item(self.home, "3"))["lacks"])   # failing tests are work too
        for unknown in ({"tests": "not run on this change"}, {"tested": ""}, {"tests": "Totals: 1 passed, 0 failed, 0 didn't finish. Skipped: 1."}): self.record(lambda st: st.edit_item("3", item["content"] | unknown)); self.assertNotIn("lacks", self.need_as(service.item(self.home, "3")), unknown)   # what is not known is no work to do
        review.update(answers=[["does not hold", ""], ["holds", ""]]); self.record(lambda st: st.say("sent back/p1", str(decide.BACK))); item = lacking("2"); self.look(); self.assertEqual(self.status("2"), run.HELD); self.assertTrue(self.need_as(item)["yours"])   # not for ever: then its owner is asked
    def test_a_main_branch_that_changed_the_same_file_since_the_tests_is_the_owners(self):
        lines = [f"{one}\n" for one in range(40)]; (self.app / "long.txt").write_text("".join(lines)); self.commit("a long file"); self.good(); (self.app / "other.txt").write_text("x"); self.commit("another file"); self.look(); self.assertEqual(self.status("1"), run.DONE)   # another file is no reason
        item = self.good("2", files=(("long.txt", "".join([*lines[:-1], "last\n"])),)); (self.app / "long.txt").write_text("".join(["first\n", *lines[1:]])); self.commit("the same file"); before = self.at(); self.look(); self.assertEqual((self.status("2"), self.at()), (run.HELD, before)); found = self.need_as(service.item(self.home, "2")); self.assertTrue(found["yours"]); self.assertIn("not tested together", found["note"])
    def test_a_stop_holds_the_chief(self): self.plan(); self.good(); service.stop(self.home, "the-owner"); self.look(); self.assertEqual((self.status("p1"), self.status("1")), (run.WAITING, run.HELD))
    def test_a_change_it_was_not_shown_whole_is_the_owners(self):
        row = {"came": suggest.SUGGESTED, "label": service.MERGE, "cut": "notes, change"}; self.assertFalse(decide.yes({}, row)); self.assertTrue(decide.yes({}, row | {"cut": "notes"}))
    def test_a_yes_to_another_content_or_of_another_engine_is_refused(self):
        item = self.plan(); row = {"came": suggest.SUGGESTED, "label": service.APPROVE, "cut": "", "why": "", "engine": "wise"}
        self.assertEqual(service.by_chief(self.home, "p1", "0" * 64, row)["result"], run.REFUSED); self.assertEqual(service.by_chief(self.home, "p1", item["fingerprint"], row | {"engine": "other"})["result"], run.REFUSED)
        self.assertEqual(service.by_chief(self.home, "p1", item["fingerprint"], row | {"label": service.REJECT})["result"], run.REFUSED); self.assertEqual(self.status("p1"), run.WAITING)
    def test_the_guard_takes_a_chiefs_yes_for_a_plan_alone(self):
        config = run.applications(self.home)["example"].config; known = {"stop": None, "demoted": {}, "marks": ["P"], "plans": "ask", "effects_today": {"outbox": 0}, "chief": True, "approved_by": [nyx.CHIEF]}
        ask = lambda job, kind, **more: guard.decide({"job": job, "kind": kind, "id": "x"}, config, known | more)
        self.assertTrue(ask("plan", "item").allowed); self.assertFalse(ask("plan", "item", chief=False).allowed); self.assertFalse(ask("plan", "item", marks=["U"]).allowed); self.assertFalse(ask("post", "outbox").allowed); self.assertFalse(ask("plan", "item", approved_by=[]).allowed)
    def test_the_page_says_that_the_chief_reviews(self):
        self.record(lambda st: st.say("x", "y")); self.plan(); body = self.ask("GET", "/?only=example")[1]; self.assertIn("reviews the plan", body); self.assertNotIn("need you</a>", body)


for _name in [name for name in dir(test_merging.Merging) if name.startswith("test_")]:
    setattr(Decide, _name, None)   # once is enough

if __name__ == "__main__":
    unittest.main()
