# SPDX-License-Identifier: AGPL-3.0-only
"""The chief and a pull request at the code host: its yes merges exactly the commit it saw once the host's own checks passed, its no has it built again, and every other end is the owner's."""
import contextlib, io, json, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, decide, measures, merging, nyx, run, service, state, suggest
import test_decide, test_merging

OPEN = 'chief = "wise"\nproposals = "open"\nreview_rule = "waived"\n'
OLD = "2020-01-01T00:00:00Z"


class AtHost(test_decide.Decide):
    def setUp(self):
        super().setUp(); self.far = self.remote(); path = self.app / ".nyx/app.toml"
        path.write_text(path.read_text().replace("[jobs.plan]", '[code_host]\nconnector = "github"\n[jobs.plan]', 1))
        self.commit("a code host"); self.git("push", "-q", "origin", self.main); self.host_is(OPEN); self.asked, self.answers = [], {}; self.runs, self.pull_as, self.refuses = [("tests", "completed", "success")], {}, None
        for name, stand in (("ask", self.answer), ("token_of", lambda home, config: "t0ken")):
            held = unittest.mock.patch.object(codehost, name, stand); held.start(); self.addCleanup(held.stop)
        held = unittest.mock.patch.object(codehost.shutil, "which", lambda name: "/bin/true"); held.start(); self.addCleanup(held.stop)
    def answer(self, table, token, method, path, body=None):
        """A code host with one pull request, number 7."""
        self.asked.append((method, path.split("?")[0], body)); path, item = path.split("?")[0], service.item(self.home, "1")
        if method == "PUT" and path.endswith("/pulls/7/merge"):
            if self.refuses: return self.refuses
            if body["sha"] != self.sha: return 409, {"message": "Head branch was modified."}
            run.git(self.far, "update-ref", f"refs/heads/{self.main}", self.sha) if self.lands else None; self.state = "merged"; return 200, {"merged": True}
        if method == "PATCH": self.state = "closed"; return 200, {}
        if method == "DELETE": return 204, None
        if path.endswith("/check-runs"): return 200, {"total_count": len(self.runs), "check_runs": [{"name": name, "status": status, "conclusion": ended} for name, status, ended in self.runs]}
        if path.endswith("/status"): return 200, {"total_count": 0, "statuses": []}
        if path == "/repos/owner/example": return 200, {"allow_merge_commit": True}
        pull = {"number": 7, "html_url": "https://github.com/owner/example/pull/7", "state": "open" if self.state == "open" else "closed", "merged": self.state == "merged", "merged_at": OLD if self.state == "merged" else None, "created_at": OLD,
                "body": "<!-- nyx:1 -->", "head": {"sha": self.sha, "ref": "nyx/fix-1"}, "base": {"ref": self.main}, "mergeable": True, "mergeable_state": "clean", **self.pull_as}
        return (200, pull) if path.endswith("/pulls/7") else (200, [pull]) if path.endswith("/pulls") else (404, None)
    def opened(self, **more):
        """A change with all its evidence, open at the code host."""
        self.state, self.lands = "open", False; self.record(lambda st: (st.add_item("p1", "example", "plan", "item", {"title": "plan p1", "spec": "do it", "files": ["new.txt"]}, ("P",)), st.set_item("p1", run.DONE, ""), st.saw("example", "fix", ["plan/p1"])))
        item = self.good(**{"for": "p1", **more}); self.sha = item["content"]["commit"]; self.record(lambda st: st.set_item("1", run.HELD, "open", "https://github.com/owner/example/pull/7")); return service.item(self.home, "1")
    def sent(self): return [(method, path.rsplit("/", 1)[-1]) for method, path, _ in self.asked if method != "GET"]
    def owners(self, words):
        self.look(); found = self.need_as(service.item(self.home, "1")); self.assertTrue(found["yours"], found); self.assertIn(words, found["ask"] + found["note"]); self.assertEqual((self.sent(), self.status("1")), ([], run.HELD))

    def test_its_yes_merges_the_very_commit_it_saw(self):
        item = self.opened(); found = self.need_as(item); self.assertFalse(found["yours"], found); self.look()
        self.assertEqual([body for method, _, body in self.asked if method == "PUT"], [{"sha": self.sha, "merge_method": "merge"}]); self.assertEqual(self.status("1"), run.DONE)
        self.assertEqual([one["by"] for one in service.log(self.home, limit=None) if one["stage"] == "merge"], [nyx.CHIEF]); self.record(lambda st: self.assertNotIn("1", suggest.decided(st, "example")))
    def test_it_waits_for_the_hosts_checks_and_then_merges_without_being_asked_again(self):
        self.runs = [("tests", "in_progress", None)]; item = self.opened(); self.look(); found = self.need_as(item); self.assertFalse(found["yours"]); self.assertIn("checks at the code host still run: tests", found["ask"]); self.assertEqual(self.sent(), [])
        times = len(self.wise.asked); self.runs = [("tests", "completed", "success")]; self.look(); self.assertEqual((self.status("1"), len(self.wise.asked)), (run.DONE, times))
    def test_after_a_day_of_waiting_it_is_the_owners(self):
        self.runs = [("tests", "queued", None)]; self.opened(); self.look(); self.record(lambda st: st.say("waits there/1", json.dumps([self.sha, "x", time.time() - service.PATIENCE - 1]))); self.owners("after a day")
    def test_a_check_that_failed_has_it_built_again_and_closes_the_pull_request(self):
        self.runs = [("tests", "completed", "failure")]; self.opened(); self.look(); self.assertEqual((self.status("1"), self.state), (run.REJECTED, "closed")); self.assertNotIn(("PUT", "merge"), self.sent())
        self.record(lambda st: (self.assertEqual(st.unseen("example", "fix", ["plan/p1"]), ["plan/p1"]), self.assertIn("checks at the code host failed: tests", st.said_of("nothing/p1"))))
    def proof(self):
        """A test alone, which shows a fault: its checks fail, as they must."""
        self.runs = [("tests", "completed", "failure")]; item = self.opened(proof="Nyx saw it fail"); self.assertEqual(service.fixer(self.there(), item), "plan"); return service.item(self.home, "1")
    def fixes(self):
        (asked,) = [one for one in service.asks(self.home, app="example") if one["text"].startswith("Fix what")]; self.assertEqual(asked["job"], "plan"); self.assertIn("new.txt:", asked["text"]); self.assertEqual((self.status("1"), self.state), (run.REJECTED, "closed")); self.assertNotIn(("PUT", "merge"), self.sent())
    def test_a_test_that_shows_a_fault_is_never_offered_for_a_merge_and_the_chief_has_the_fault_fixed(self):
        found = self.need_as(self.proof()); self.assertNotIn(service.MERGE, [one["label"] for one in found["options"]]); self.look(); self.fixes()
    def test_the_owner_has_the_fault_fixed_too_and_only_the_owner(self):
        self.host_is('proposals = "open"\nreview_rule = "waived"\n'); item = self.proof(); found = self.need_as(item); self.assertTrue(found["yours"]); self.assertEqual(found["options"][0]["label"], service.FIX)
        self.assertEqual(service.merge(self.home, "1", item["fingerprint"], "the-owner")["result"], run.REFUSED); self.assertEqual(service.again(self.home, "1", "someone")["result"], run.REFUSED); self.assertEqual(self.sent(), [])
        self.assertEqual(service.again(self.home, "1", "the-owner")["result"], run.DONE); self.fixes()
    def test_a_fix_the_code_host_did_not_hear_of_is_asked_for_once(self):
        self.host_is('proposals = "open"\nreview_rule = "waived"\n'); self.proof()
        with unittest.mock.patch.object(codehost, "withdraw", lambda *_: "the code host could not be reached"): self.assertEqual(service.again(self.home, "1", "the-owner")["result"], run.HELD)
        self.assertEqual(self.status("1"), run.HELD); service.again(self.home, "1", "the-owner"); self.fixes()
    def test_what_strangers_wrote_is_never_asked_for_as_the_owners_words(self):
        item = self.proof(); self.assertEqual(service.fixer(self.there(), item | {"marks": "U"}), "")
    def owner_alone(self): self.host_is('proposals = "open"\nreview_rule = "waived"\n')
    def offered(self): return [one["label"] for one in self.need_as(service.item(self.home, "1"))["options"]]
    def later(self): self.record(lambda st: st.unsay("looked there/1"))
    def test_a_merge_the_code_host_would_refuse_is_not_offered(self):
        self.owner_alone(); self.runs = [("tests", "completed", "failure")]; self.opened(); self.look(); found = self.need_as(service.item(self.home, "1"))
        self.assertIn("failed: tests", found["ask"]); self.assertEqual(self.offered(), [service.AGAIN, service.THERE, service.REJECT])
        self.assertEqual(service.again(self.home, "1", "the-owner")["result"], run.DONE); self.assertEqual((self.status("1"), self.state), (run.REJECTED, "closed")); self.record(lambda st: self.assertEqual(st.unseen("example", "fix", ["plan/p1"]), ["plan/p1"]))
    def test_what_the_code_host_can_not_tell_yet_is_asked_again_soon(self):
        self.opened(); self.pull_as = {"mergeable": None}; service.looked_there(self.home, "example"); self.pull_as = {"mergeable": False}; now = time.time()
        with unittest.mock.patch.object(service.time, "time", lambda: now + service.SOON - 5): service.looked_there(self.home, "example")
        self.assertEqual(self.status("1"), run.HELD)
        with unittest.mock.patch.object(service.time, "time", lambda: now + service.SOON + 5): service.looked_there(self.home, "example")
        self.assertEqual((self.status("1"), self.state), (run.REJECTED, "closed"))
    def test_what_is_known_is_not_asked_again_so_soon(self):
        self.owner_alone(); self.opened(); service.looked_there(self.home, "example"); count, now = len(self.asked), time.time()
        with unittest.mock.patch.object(service.time, "time", lambda: now + service.LOOKS - 5): service.looked_there(self.home, "example")
        self.assertEqual(len(self.asked), count)
        with unittest.mock.patch.object(service.time, "time", lambda: now + service.LOOKS + 5): service.looked_there(self.home, "example")
        self.assertGreater(len(self.asked), count)
    def test_a_press_that_is_refused_changes_what_is_offered(self):
        self.owner_alone(); item = self.opened(); self.assertEqual(self.offered()[0], service.MERGE); self.runs = [("tests", "completed", "failure")]
        self.assertEqual(service.merge(self.home, "1", item["fingerprint"], "the-owner")["result"], run.REFUSED); self.assertEqual(self.offered()[0], service.AGAIN); self.assertEqual(self.sent(), [])
    def test_what_stood_against_it_is_over_and_a_merge_is_offered_again(self):
        self.owner_alone(); self.runs = [("tests", "completed", "failure")]; self.opened(); self.look(); self.runs = [("tests", "completed", "success")]; self.look(); self.assertNotIn(service.MERGE, self.offered())   # not asked again so soon
        self.later(); self.look(); self.assertEqual(self.offered()[0], service.MERGE)
    def test_the_owners_yes_waits_for_the_checks_and_is_carried_out_once(self):
        self.owner_alone(); self.runs = [("tests", "in_progress", None)]; item = self.opened(); self.assertEqual(service.merge(self.home, "1", item["fingerprint"], "the-owner")["result"], service.WAITS); found = self.need_as(item)
        self.assertFalse(found["yours"]); self.assertIn("still run: tests", found["ask"]); self.look(); self.assertEqual(self.sent(), []); self.runs = [("tests", "completed", "success")]; self.look(); self.look()
        self.assertEqual((self.status("1"), self.sent()), (run.DONE, [("PUT", "merge")])); self.assertEqual([one["by"] for one in service.log(self.home, limit=None) if one["stage"] == "merge"], ["the-owner"])
    def waited(self, then=None):
        """An owner's merge that waited for the checks and was carried out: its ledger line, and the answers the measures count as (a rule's, the owner's, not known)."""
        self.owner_alone(); self.runs = [("tests", "in_progress", None)]; item = self.opened(); self.assertEqual(service.merge(self.home, "1", item["fingerprint"], "the-owner")["result"], service.WAITS)
        if then: self.record(then)
        self.runs = [("tests", "completed", "success")]
        with unittest.mock.patch.object(service, "left_by_rule", return_value={"rule": "told too late"}): self.look()
        self.assertEqual(self.status("1"), run.DONE); (line,) = [one for one in service.log(self.home, limit=None) if one["stage"] == "merge"]; found = measures.found(self.home)
        rule, owner = (measures.named(found, f"autonomy.{key}")["now"] for key in ("rule", "owner")); return line, (rule["count"], owner["count"], rule["unknown"])
    def test_a_merge_that_waited_keeps_the_rule_that_left_it_to_the_owner(self):
        with unittest.mock.patch.object(decide, "barred", return_value="it touches files about payments"): line, counted = self.waited()
        self.assertEqual((line["by"], line["rule"], counted), ("the-owner", "it touches files about payments", (1, 0, 0)))
    def test_a_merge_that_waited_and_that_a_chief_could_have_said_is_counted_as_the_owners(self):
        line, counted = self.waited(); self.assertEqual((line["rule"], counted), ("", (0, 1, 0)))
    def test_a_merge_that_waited_without_its_rule_is_carried_out_and_said_as_not_known(self):
        line, counted = self.waited(lambda st: st.say("owners merge/1", json.dumps(json.loads(st.said_of("owners merge/1"))[:5]))); self.assertNotIn("rule", line); self.assertEqual(counted, (None, None, 1))
    def test_a_yes_that_waited_is_over_where_the_checks_fail_or_nyx_is_stopped(self):
        self.owner_alone(); self.runs = [("tests", "in_progress", None)]; item = self.opened(); service.merge(self.home, "1", item["fingerprint"], "the-owner"); service.stop(self.home, "the-owner"); self.runs = [("tests", "completed", "success")]; self.look(); self.assertEqual(self.sent(), [])
        service.resume(self.home, "the-owner"); self.runs = [("tests", "completed", "failure")]; self.look(); self.assertEqual(self.sent(), []); self.assertEqual(self.offered()[0], service.AGAIN); self.runs = [("tests", "completed", "success")]; self.later(); self.look(); self.assertEqual((self.sent(), self.offered()[0]), ([], service.MERGE))
    def test_checks_that_never_ran_are_named_and_only_the_owner_merges_without_them(self):
        self.runs = [("mac", "completed", "cancelled"), ("linux", "completed", "success")]; item = self.opened(); self.look(); found = self.need_as(service.item(self.home, "1")); self.assertTrue(found["yours"]); self.assertIn("mac", found["note"]); self.assertEqual((self.offered()[0], self.sent()), (service.MERGE_WITHOUT, []))
        self.assertEqual(service.merge(self.home, "1", item["fingerprint"], "the-owner", "others")["result"], run.REFUSED); self.assertEqual(service.merge(self.home, "1", item["fingerprint"], "someone", found["without"])["result"], run.REFUSED); self.assertEqual(self.sent(), [])
        self.assertEqual(service.merge(self.home, "1", item["fingerprint"], "the-owner", found["without"])["result"], run.DONE); self.assertEqual(self.sent(), [("PUT", "merge")])
    def test_without_them_never_covers_one_that_failed_or_another_that_did_not_run(self):
        self.runs = [("mac", "completed", "cancelled"), ("linux", "completed", "success")]; item = self.opened(); self.look(); without = self.need_as(service.item(self.home, "1"))["without"]
        for runs in ([("mac", "completed", "cancelled"), ("linux", "completed", "failure")], [("mac", "completed", "cancelled"), ("linux", "completed", "cancelled")]):
            self.runs = runs; self.assertNotEqual(codehost.mergeable(self.home, self.there(), item, without)[0], "yes")
        self.assertEqual(service.merge(self.home, "1", item["fingerprint"], "the-owner", without)["result"], run.REFUSED); self.assertEqual(self.sent(), [])
    def test_one_that_conflicts_later_is_built_again_though_the_chief_had_left_it(self):
        self.runs = [("mac", "completed", "cancelled")]; self.opened(); self.look(); self.assertEqual(self.offered()[0], service.MERGE_WITHOUT); self.pull_as = {"mergeable": False}; self.later(); self.look(); self.assertEqual((self.status("1"), self.state), (run.REJECTED, "closed"))
    def test_a_yes_without_them_that_has_to_wait_is_carried_out_without_them(self):
        self.runs = [("mac", "completed", "cancelled"), ("linux", "completed", "success")]; item = self.opened(); self.look(); without = self.need_as(service.item(self.home, "1"))["without"]; self.pull_as = {"mergeable": None}
        self.assertEqual(service.merge(self.home, "1", item["fingerprint"], "the-owner", without)["result"], service.WAITS); found = self.need_as(service.item(self.home, "1")); self.assertFalse(found["yours"], found); self.assertIn("You said to merge it", found["ask"])
        self.pull_as = {}; self.look(); self.assertEqual((self.status("1"), self.sent()), (run.DONE, [("PUT", "merge")]))
    def test_a_yes_without_them_ends_where_another_check_did_not_run(self):
        self.runs = [("mac", "completed", "cancelled"), ("linux", "completed", "success")]; item = self.opened(); self.look(); without = self.need_as(service.item(self.home, "1"))["without"]; self.pull_as = {"mergeable": None}
        service.merge(self.home, "1", item["fingerprint"], "the-owner", without); self.pull_as = {}; self.runs = [("mac", "completed", "cancelled"), ("security", "completed", "cancelled")]; self.look(); self.assertEqual((self.sent(), self.offered()[0]), ([], service.MERGE_WITHOUT))
        self.assertIn("security", self.need_as(service.item(self.home, "1"))["note"])
    def test_checks_the_code_host_insists_on_are_not_offered_to_be_passed_over(self):
        self.owner_alone(); self.runs = [("mac", "completed", "cancelled")]; self.pull_as = {"mergeable_state": "blocked"}; self.opened(); self.look(); self.assertEqual(self.offered(), [service.THERE, service.REJECT]); self.assertIn("mac", self.need_as(service.item(self.home, "1"))["ask"])
    def keeps_what_was_added(self, **more):
        self.owner_alone(); self.runs = [("tests", "completed", "failure")]; self.opened(**more); self.look(); self.assertIn(self.offered()[0], (service.AGAIN, service.FIX)); self.pull_as = {"head": {"sha": "f" * 40, "ref": "nyx/fix-1"}}
        for _ in range(2): self.assertEqual(service.again(self.home, "1", "the-owner")["result"], run.REFUSED); self.assertEqual((self.sent(), self.status("1"), self.offered()), ([], run.HELD, [service.THERE, service.REJECT]))
        self.assertEqual(service.asks(self.home, app="example"), [])
    def test_what_someone_added_there_is_never_removed_by_building_it_again(self): self.keeps_what_was_added()
    def test_nor_by_having_its_fault_fixed(self): self.keeps_what_was_added(proof="Nyx saw it fail")
    def test_nor_by_the_chief(self):
        self.runs = [("tests", "completed", "failure")]; self.opened(proof="Nyx saw it fail"); self.pull_as = {"head": {"sha": "f" * 40, "ref": "nyx/fix-1"}}; self.look(); self.assertEqual((self.sent(), self.status("1")), ([], run.HELD)); self.assertTrue(self.need_as(service.item(self.home, "1"))["yours"])
    def test_one_that_can_be_merged_by_now_is_not_built_again(self):
        self.owner_alone(); self.runs = [("tests", "completed", "failure")]; self.opened(); self.look(); self.runs = [("tests", "completed", "success")]; self.assertEqual(service.again(self.home, "1", "the-owner")["result"], run.REFUSED); self.assertEqual((self.sent(), self.offered()[0]), ([], service.MERGE))
    def test_a_long_test_is_handed_on_with_its_beginning_and_says_so(self):
        real = run.git
        with unittest.mock.patch.object(service.run, "git", lambda path, *words, **more: "x = 1\n" * 2000 if words[0] == "show" and words[1].endswith(":new.txt") else real(path, *words, **more)): self.proof(); self.look(); self.fixes()
        (asked,) = service.asks(self.home, app="example"); self.assertIn("only its beginning stands here", asked["text"]); self.assertLessEqual(len(asked["text"]), service.ASKED)
    def test_a_test_that_can_not_be_read_is_the_owners_with_what_helps(self):
        self.proof(); real = run.git
        def broken(path, *words, **more):
            if words[0] == "show" and words[1].endswith(":new.txt"): raise OSError("gone")
            return real(path, *words, **more)
        with unittest.mock.patch.object(service.run, "git", broken): self.look()
        found = self.need_as(service.item(self.home, "1")); self.assertTrue(found["yours"]); self.assertEqual([one["label"] for one in found["options"]], [service.THERE, service.REJECT]); self.assertIn("can't be read", found["ask"])
    def test_a_test_whose_fault_is_being_fixed_is_no_wrong_one(self):
        self.proof(); self.look(); item = service.item(self.home, "1"); self.assertEqual(run.outcome(item, {}), "unjudged"); self.record(lambda st: self.assertNotIn("1", suggest.decided(st, "example"))); self.assertEqual(run.outcome(item | {"reason": "no"}, {}), "wrong")
    def test_what_the_code_host_did_not_hear_is_not_told_as_done(self):
        self.owner_alone(); self.proof()
        with unittest.mock.patch.object(codehost, "withdraw", lambda *_: "the code host could not be reached"): came = service.again(self.home, "1", "the-owner")
        told = service.came(self.home, "again", "1", f"{came['result']}: {came['reason']}"); self.assertEqual(told["tone"], "bad"); self.assertIn("could not be reached", told["next"])
    def test_nobody_is_kept_from_the_record_while_the_code_host_is_asked(self):
        self.owner_alone(); self.opened(); real, free = codehost.mergeable, []
        def slow(*words):
            with state.lock(self.home.data): free.append(True)
            return real(*words)
        with unittest.mock.patch.object(codehost, "mergeable", slow): service.looked_there(self.home, "example")
        self.assertEqual(free, [True])
    def test_what_moved_while_the_code_host_was_asked_is_left_alone(self):
        self.runs = [("tests", "completed", "failure")]; self.opened(); real = codehost.mergeable
        def meanwhile(*words): self.record(lambda st: st.set_item("1", run.REJECTED, "no")); return real(*words)
        with unittest.mock.patch.object(codehost, "mergeable", meanwhile): self.assertEqual(service.looked_there(self.home, "example"), [])
        self.assertEqual((self.sent(), service.item(self.home, "1")["reason"]), ([], "no"))
    def test_in_a_terminal_the_checks_are_named_before_the_question_and_no_others_are_passed_over(self):
        self.runs = [("mac", "completed", "cancelled"), ("linux", "completed", "success")]; self.opened(); self.look(); said = io.StringIO()
        def asked(words):
            self.assertIn("did not run to an end: mac", said.getvalue()); self.runs = [("mac", "completed", "cancelled"), ("security", "completed", "cancelled")]; self.later(); service.looked_there(self.home, "example"); return "y"
        with unittest.mock.patch("builtins.input", asked), unittest.mock.patch.object(sys.stdin, "isatty", lambda: True, create=True), contextlib.redirect_stdout(said): code = nyx.command(self.home, "merge", ["1", "--without-checks"], run, service)
        self.assertEqual((code, self.sent()), (4, []), said.getvalue())
    def test_a_yes_that_waits_is_no_refusal_in_a_script(self): self.assertEqual(nyx.CODES[service.WAITS], nyx.CODES["held"])
    def test_a_conflict_with_the_main_branch_has_it_built_again(self): self.pull_as = {"mergeable": False}; self.opened(); self.look(); self.assertEqual((self.status("1"), self.state), (run.REJECTED, "closed"))
    def test_what_failed_a_third_time_is_the_owners(self): self.runs = [("tests", "completed", "failure")]; self.opened(); self.record(lambda st: st.say("sent back/p1", "2")); self.owners("failed: tests")
    def test_its_no_closes_the_pull_request_and_has_it_built_again(self): self.wise.says = "no"; self.opened(); self.look(); self.assertEqual((self.status("1"), self.state), (run.REJECTED, "closed"))
    def test_a_no_the_code_host_did_not_hear_changes_nothing(self):
        self.wise.says = "no"; self.opened()
        with unittest.mock.patch.object(codehost, "withdraw", lambda *_: "the code host could not be reached, so its pull request is still open there"): self.look()
        self.assertEqual((self.status("1"), self.state), (run.HELD, "open")); self.assertTrue(codehost.tip(self.there(), "nyx/fix-1"))
    def test_what_is_not_certain_is_the_owners(self):
        for change, words in (({"head": {"sha": "0" * 40}}, "another commit"), ({"body": "by hand"}, "a person opened"), ({"draft": True}, "draft"), ({"base": {"ref": "other"}}, "another branch"), ({"mergeable_state": "blocked"}, "more than Nyx can give")):
            with self.subTest(words): self.pull_as = change; self.assertEqual(codehost.mergeable(self.home, self.there(), service.item(self.home, "1") if self.asked else self.opened())[0], "no")
        self.pull_as = {"draft": True}; self.owners("draft")
    def test_a_check_that_never_ran_is_neither_passed_nor_failed(self):
        self.opened(); self.runs = [("mac", "completed", "cancelled"), ("linux", "completed", "success")]; self.owners("did not run to an end: mac")
    def test_a_check_and_a_status_of_one_name_both_count(self):
        item = self.opened()
        for ended, state, word in (("success", "failure", "back"), ("failure", "success", "back"), ("success", "pending", "wait"), ("cancelled", "success", "unrun"), ("success", "success", "yes")):
            self.runs = [("tests", "completed", ended)]; told = {"total_count": 1, "statuses": [{"context": "tests", "state": state}]}
            with self.subTest(ended=ended, state=state), unittest.mock.patch.object(codehost, "ask", lambda table, token, method, path, body=None: (200, told) if "/status?" in path else self.answer(table, token, method, path, body)): self.assertEqual(codehost.mergeable(self.home, self.there(), item)[0], word)
    def test_without_one_check_never_covers_a_second_of_its_name(self):
        stopped, passed = ("mac", "completed", "cancelled"), ("mac", "completed", "success"); item = self.opened(); self.runs = [stopped, passed]; word, without = codehost.mergeable(self.home, self.there(), item); self.assertEqual(word, "unrun")
        self.assertEqual(codehost.mergeable(self.home, self.there(), item, without)[0], "yes"); self.runs = [stopped, stopped]; self.assertEqual(codehost.mergeable(self.home, self.there(), item, without)[0], "unrun")
    def test_without_a_check_of_a_long_name_never_covers_another_that_begins_alike(self):
        begins = "tests of the whole application, with every engine there is and each of its settings, on "; mac, linux = begins + "mac", begins + "linux"; item = self.opened()
        self.runs = [(mac, "completed", "cancelled"), (linux, "completed", "success")]; word, without = codehost.mergeable(self.home, self.there(), item); self.assertEqual(word, "unrun"); self.assertIn(mac, without)
        self.assertEqual(codehost.mergeable(self.home, self.there(), item, without)[0], "yes"); self.runs = [(mac, "completed", "success"), (linux, "completed", "cancelled")]
        word, why = codehost.mergeable(self.home, self.there(), item, without); self.assertEqual(word, "unrun"); self.assertIn(linux, why)
    def test_a_yes_that_waits_without_a_status_of_a_long_name_ends_where_another_that_begins_alike_did_not_pass(self):
        begins = "tests of the whole application, with every engine there is and each of its settings, on "; mac, linux = begins + "mac", begins + "linux"; ends = {mac: "error", linux: "success"}
        def answer(table, token, method, path, body=None):
            if "/status?" in path: return 200, {"total_count": 2, "statuses": [{"context": name, "state": state} for name, state in ends.items()]}
            return self.answer(table, token, method, path, body)
        with unittest.mock.patch.object(codehost, "ask", answer):
            item = self.opened(); self.look(); found = self.need_as(service.item(self.home, "1")); self.assertIn(mac, found["note"]); self.assertNotIn(linux, found["note"]); self.assertEqual(service.unrun(self.home, "1"), found["without"])
            self.pull_as = {"mergeable": None}; self.assertEqual(service.merge(self.home, "1", item["fingerprint"], "the-owner", found["without"])["result"], service.WAITS)
            self.pull_as = {}; ends.update({mac: "success", linux: "error"}); self.look(); found = self.need_as(service.item(self.home, "1"))
            self.assertEqual((self.sent(), self.offered()[0]), ([], service.MERGE_WITHOUT)); self.assertIn(linux, found["note"]); self.assertNotIn(mac, found["note"])
    def test_checks_that_can_not_be_read_whole_are_waited_for(self):
        item = self.opened()
        for stands in ((500, None), (200, {"total_count": 101, "check_runs": []}), (200, None)):
            with unittest.mock.patch.object(codehost, "ask", lambda table, token, method, path, body=None: stands if "check-runs" in path else self.answer(table, token, method, path, body)): self.assertEqual(codehost.mergeable(self.home, self.there(), item)[0], "wait")
    def test_a_pull_request_just_opened_may_still_be_given_a_check(self): self.runs = []; self.pull_as = {"created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}; item = self.opened(); self.assertEqual(codehost.mergeable(self.home, self.there(), item)[0], "wait"); self.pull_as = {}; self.assertEqual(codehost.mergeable(self.home, self.there(), item)[0], "yes")
    def test_without_the_owners_leave_nothing_is_merged_there(self):
        item = self.opened()
        for grant in ('chief = "wise"\nproposals = "open"\n', 'chief = "wise"\nreview_rule = "waived"\n'):
            self.host_is(grant); self.look(); self.assertEqual((self.sent(), self.status("1")), ([], run.HELD)); self.assertNotIn(service.MERGE, self.labels(self.need_as(item)))
            with self.assertRaises(codehost.NotReady): codehost.merge(self.home, self.there(), item)
    def test_a_refusal_there_is_the_owners_and_an_answer_that_is_lost_is_not_known(self):
        self.refuses = (405, {"message": "not allowed"}); item = self.opened(); self.look(); found = self.need_as(item); self.assertTrue(found["yours"]); self.assertIn("refused to merge it", found["note"])
        self.refuses = (0, None)
        with self.assertRaises(merging.Untold): merging.carried(self.home, self.there(), item)
    def test_the_owners_own_press_merges_it_there_too(self):
        self.host_is('proposals = "open"\nreview_rule = "waived"\n'); item = self.opened(); self.assertEqual(self.labels(self.need_as(item))[0], service.MERGE); self.assertEqual(self.merge(item)["result"], run.DONE); self.assertEqual(self.state, "merged")
    def test_one_merge_at_the_code_host_has_one_door(self):
        root = pathlib.Path(codehost.__file__).parent; self.assertEqual({path.name for path in root.glob("*.py") if "codehost.merge(" in path.read_text()}, {"merging.py"}); self.assertEqual((root / "codehost.py").read_text().count('"PUT"'), 1)


for _name in [name for name in dir(test_decide.Decide) if name.startswith("test_") and getattr(test_decide.Decide, name)]:
    setattr(AtHost, _name, None)   # once is enough

if __name__ == "__main__":
    unittest.main()
