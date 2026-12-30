# SPDX-License-Identifier: AGPL-3.0-only
"""The chief and a pull request at the code host: its yes merges exactly the commit it saw once the host's own checks passed, its no has it built again, and every other end is the owner's."""
import json, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, decide, merging, nyx, run, service, suggest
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
        self.look(); found = self.need_as(service.item(self.home, "1")); self.assertTrue(found["yours"], found); self.assertIn(words, found["note"]); self.assertEqual((self.sent(), self.status("1")), ([], run.HELD))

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
