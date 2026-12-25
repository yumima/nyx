# SPDX-License-Identifier: AGPL-3.0-only
"""A pull request the guard refused, taken over and merged by a person, frees the plan that comes after it."""
import pathlib, sys, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, run, service
import test_flow, test_withdraw

URL = "https://code.example/owner/example/pull/7"
MERGED = {"state": "closed", "merged_at": "2030-01-01T00:00:00Z"}


def rogue(app, job, brief, inputs, folder):
    (pathlib.Path(folder) / ".nyx/app.toml").write_text("looser")
    return test_flow.coder(app, job, brief, inputs, folder)


class TakenOver(test_withdraw.Base):
    def setUp(self):
        super().setUp()
        self.settings("[jobs.plan]", '[secrets]\nhost_token = "the code host\'s token"\n[code_host]\nconnector = "github"\nsecret = "host_token"\n[jobs.plan]')
        (self.home.config / "host.toml").write_text(test_flow.HOST + 'proposals = "open"\n')
        self.there, self.asked, self.silent = [], [], False   # the pull requests at the code host, the branches it was asked after, and whether it answers
        for name, stand_in in (("ask", self.answer), ("keys", unittest.mock.Mock(get=lambda *given: "t0ken"))):
            patch = unittest.mock.patch.object(codehost, name, stand_in); patch.start(); self.addCleanup(patch.stop)
    def answer(self, table, token, method, path, body=None):
        if method != "GET" or "/pulls?" not in path: return 404, None
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(path).query); head = query["head"][0].removeprefix("owner:"); self.asked.append(head)
        return (0, None) if self.silent else (200, [one for one in self.there if one["head"] == head and one["base"] == query.get("base", [one["base"]])[0]])
    def build(self, engine=test_flow.coder): run.cycle(self.home, {"coder": engine}, only=("example", "build"))
    def pulls(self): return [one for one in self.state_items() if one["kind"] == "pull-request"]
    def refused(self, two=True):
        """Plans of one asking, the first of which was built and refused by the guard: (that pull request, the id of the plan after it)."""
        def plans(app, job, brief, inputs): return [{"kind": "item", "content": {"title": "add fixed.txt"}}] + [{"kind": "item", "content": {"title": "then use it", "after": "add fixed.txt"}}] * two
        self.assertEqual(service.ask(self.home, "example", "plan", "add the file", "the-owner")["result"], "asked")
        run.cycle(self.home, {"plain": plans}, only=("example", "plan")); self.build(rogue)
        (pull,) = self.pulls(); self.assertEqual(pull["status"], "refused"); self.asked.clear()
        return pull, next((one["id"] for one in self.state_items() if "after" in one["content"]), None)
    def opened(self, pull, **how): self.there = [{"html_url": URL, "state": "open", "merged_at": None, "head": pull["content"]["branch"], "base": "main", **how}]
    def counts(self): return {name: service.records(self.home)["example", "build"][name] for name in ("right", "refused")}

    def test_merged_by_a_person_it_is_done_and_the_plan_after_it_is_built(self):
        pull, second = self.refused(); self.opened(pull, **MERGED); self.build()
        found = service.item(self.home, pull["id"]); self.assertEqual((found["status"], found["reason"], found["ref"]), ("done", run.TAKEN_OVER, URL)); self.assertIn("a person took it over and merged it", found["reason"])
        self.assertEqual([one["content"]["for"] for one in self.pulls() if one["id"] != pull["id"]], [second])
        lines = service.timeline(self.home, pull["id"])
        self.assertEqual([line["result"] for line in lines if line["stage"] == "guard"], ["refused"]); self.assertEqual([(line["result"], line["ref"]) for line in lines if line["stage"] == "act"], [("done", URL)])
        self.assertEqual(self.counts(), {"right": 0, "refused": 1})   # the job's own work was refused, whoever merged what came of it
        self.asked.clear(); self.build(); self.assertNotIn(pull["content"]["branch"], self.asked)

    def test_merged_with_git_and_no_pull_request_it_is_done_too_and_the_code_host_is_not_asked(self):
        pull, _ = self.refused(); application, st = run.applications(self.home)["example"], self.home.state()
        run.git(self.app, "merge", "--quiet", "--no-edit", pull["content"]["branch"])
        run.git(self.app, "update-ref", "refs/remotes/origin/main", "HEAD")   # as a push leaves it
        try: run.taken_over(self.home, st, application, self.home.host())
        finally: st.db.close()
        self.assertEqual(service.item(self.home, pull["id"])["reason"], run.TAKEN_OVER); self.assertEqual(self.asked, [])
    def test_the_plan_is_built_only_on_a_main_branch_fetched_after_that_merge(self):
        pull, second = self.refused(); self.opened(pull, **MERGED); real, asked = run.main_ref, []
        def offline(path, fetch):
            ref, fetched = real(path, fetch); asked.append(fetch)
            return ref, fetched and not (fetch and len([one for one in asked if one]) > 1)   # the cycle's own fetch, and then none
        with unittest.mock.patch.object(run, "main_ref", offline): self.build()
        self.assertEqual(service.item(self.home, pull["id"])["status"], "done"); self.assertEqual(len(self.pulls()), 1)
        self.assertIn("the main branch could not be fetched", self.home.ledger.read_text())   # said, and no "nothing new"
        self.build(); self.assertEqual([one["content"]["for"] for one in self.pulls() if one["id"] != pull["id"]], [second])   # it was not lost
    def test_a_verdict_on_it_stays(self):
        pull, _ = self.refused(); service.judge(self.home, pull["id"], "right", "", "the-owner"); before = self.counts()
        self.opened(pull, **MERGED); self.build(); self.assertEqual(service.item(self.home, pull["id"])["status"], "done"); self.assertEqual(self.counts(), before)
        st = self.home.state(); self.assertEqual(st.verdicts()[pull["id"]][0], "right"); st.db.close()

    def test_while_it_is_not_merged_into_the_main_branch_or_nothing_is_answered_the_plan_waits(self):
        pull, second = self.refused(); before = service.timeline(self.home, pull["id"])
        for said, how, silent in (("open", {}, False), ("closed unmerged", {"state": "closed"}, False), ("no answer", MERGED, True), ("into another branch", {**MERGED, "base": "develop"}, False),
                                  ("an earlier change's", {**MERGED, "created_at": "2020-01-01T00:00:00Z"}, False)):
            with self.subTest(said):
                self.opened(pull, **how); self.silent = silent; self.asked.clear(); self.build()
                self.assertEqual(self.asked, [pull["content"]["branch"]]); self.assertEqual(self.pulls(), [pull]); self.assertEqual(service.timeline(self.home, pull["id"]), before)
                self.assertEqual([one["id"] for one in service.waits(self.home)], [second])

    def test_where_no_plan_waits_for_it_the_code_host_is_not_asked(self):
        pull, _ = self.refused(two=False); self.opened(pull, **MERGED); self.build()
        self.assertEqual(self.asked, []); self.assertEqual(self.pulls(), [pull])

    def test_under_a_stop_the_code_host_is_not_asked(self):
        pull, _ = self.refused(); self.opened(pull, **MERGED); self.home.stop_file.touch(); self.build()
        application, st = run.applications(self.home)["example"], self.home.state()
        try: run.taken_over(self.home, st, application, self.home.host())   # one that came on in the middle of a cycle
        finally: st.db.close()
        self.assertEqual(self.asked, []); self.assertEqual(self.pulls(), [pull])


if __name__ == "__main__":
    unittest.main()
