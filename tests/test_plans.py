# SPDX-License-Identifier: AGPL-3.0-only
"""A plan waits for a yes where the owner asks for it: plans = "ask" for an application in host.toml."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service
import test_flow

JOBS = '[jobs.plan]\nenabled = true\npurpose = "plan what the owner asks"\nreads = ["owner"]\nmakes = ["item"]\nsame = ["title"]\nmode = "draft"\nschedule = "on_new"\n[jobs.build]\nenabled = true\npurpose = "build each task"\nreads = ["plan"]\nmakes = ["pull-request"]\nmode = "draft"\nschedule = "on_new"\n[jobs.fix]'


class Plans(test_flow.Fixture):
    def setUp(self):
        test_flow.Flow.setUp(self)
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text().replace("[jobs.fix]", JOBS))
        for job in ("plan", "build"): (self.app / ".nyx/jobs" / f"{job}.md").write_text("what to do\n"); (self.app / ".nyx/cases" / f"{job}.toml").write_text("")
        self.commit("a planner and a builder"); self.built = []
    def cycle(self):
        def plans(app, job, brief, inputs):
            more = [{"kind": "item", "content": {"title": "then use it", "after": "add fixed.txt"}}] if getattr(self, "two", False) else []
            return [{"kind": "item", "content": {"title": "add fixed.txt"}}, *more] if job == "plan" else []
        def builds(app, job, brief, inputs, folder): self.built.append(job); return test_flow.coder(app, job, brief, inputs, folder)
        return {job: what for app, job, what in run.cycle(self.home, {"plain": plans, "coder": builds})}

    def test_the_builder_takes_nothing_before_the_yes_and_the_item_after_it(self):
        (self.home.config / "host.toml").write_text(test_flow.HOST + 'plans = "ask"\n')
        self.assertEqual(service.ask(self.home, "example", "plan", "add the file", "the-owner")["result"], "asked")
        self.assertEqual(self.cycle()["plan"], "waiting"); self.assertEqual(self.built, [])
        waiting = [one for one in service.inbox(self.home) if one["job"] == "plan"]
        self.assertEqual([one["status"] for one in waiting], ["waiting"]); self.assertIn("a plan waits for a yes before it is built", waiting[0]["reason"])
        self.cycle(); self.assertEqual(self.built, [])
        full = service.item(self.home, waiting[0]["id"])
        self.assertEqual(service.approve(self.home, full["id"], full["fingerprint"], "a-stranger")["result"], "refused")
        self.cycle(); self.assertEqual(self.built, [])
        self.assertEqual(service.approve(self.home, full["id"], full["fingerprint"], "the-owner")["result"], "done")
        self.assertEqual(self.cycle()["build"], "held"); self.assertEqual(self.built, ["build"])

    def test_a_plan_that_got_a_no_skips_what_comes_after_it_is_not_counted_wrong_and_may_be_planned_again(self):
        (self.home.config / "host.toml").write_text(test_flow.HOST + 'plans = "ask"\n')
        self.two = True
        service.ask(self.home, "example", "plan", "add the file", "the-owner"); self.cycle()
        first, second = (service.item(self.home, one["id"]) for one in sorted((one for one in service.inbox(self.home) if one["job"] == "plan"), key=lambda one: "after" in service.item(self.home, one["id"])["content"]))
        self.assertEqual(service.edit(self.home, first["id"], {"title": "another title"}, "the-owner"), {"result": "refused", "reason": "another item comes after this one and names it by its title: the title stays as it is"})
        self.assertEqual(service.edit(self.home, first["id"], {"title": "add  fixed.txt", "spec": "more"}, "the-owner")["result"], "waiting")   # the same title with more beside it
        self.assertEqual(service.reject(self.home, first["id"], "the-owner")["result"], "rejected")
        self.assertEqual(service.approve(self.home, second["id"], second["fingerprint"], "the-owner")["result"], "done")
        self.cycle(); self.cycle(); self.assertEqual(self.built, [])
        skipped = [line for line in service.log(self.home, limit=None) if line.get("result") == "skipped" and line.get("item") == second["id"]]
        self.assertEqual(len(skipped), 1); self.assertIn("it was rejected", skipped[0]["reason"])
        st = self.home.state()
        try: self.assertEqual(run.outcome(st.item(first["id"]), {}), "unjudged")
        finally: st.db.close()
        service.ask(self.home, "example", "plan", "add the file after all", "the-owner"); self.cycle()
        again = [one["id"] for one in service.inbox(self.home) if one["job"] == "plan"]
        self.assertEqual(len(again), 1); self.assertNotIn(first["id"], again)   # a new item that waits again, not the rejected one seen again; the one that was kept is seen again

    def test_without_the_setting_a_plan_is_kept_at_once(self):
        self.assertEqual(service.ask(self.home, "example", "plan", "add the file", "the-owner")["result"], "asked")
        self.cycle(); self.cycle()
        self.assertEqual(self.built, ["build"]); self.assertEqual([one for one in service.inbox(self.home) if one["job"] == "plan"], [])


if __name__ == "__main__":
    unittest.main()
