# SPDX-License-Identifier: AGPL-3.0-only
"""What is live is down: its cause is looked for once by itself, the way back is one press, and nothing goes live without that press."""
import json, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import goal, nyx, outage, run, service, ui
import test_deploy

URL = test_deploy.URL


class Outage(test_deploy.Deploy):
    def setUp(self):
        super().setUp(); self.settings("[jobs.plan]", "[jobs.plan]")   # it reads what its owner asks, and makes items
        self.up(); self.first = self.at(); self.go(); self.commit("a new page"); self.second = self.at(); self.go()
    def falls(self, ago=outage.PATIENCE + 60, why="answered with 500"):
        import datetime
        since = f"{datetime.datetime.fromtimestamp(time.time() - ago):%Y-%m-%d %H:%M}"
        return self.record(lambda st: run.raised(self.home, st, "example", f"down/{URL}", {"title": "down", "what": "down", "address": URL, "since": since, "cause": why}, lambda content: "down"))
    def rises(self): self.record(lambda st: run.settled(self.home, st, "example", f"down/{URL}", "it answers again"))
    def look_(self): return outage.look(self.home, "example")
    def asked(self): return [one for one in self.record(lambda st: st.asks(app="example")) if "has not answered as it should" in one["text"]]

    def test_the_planner_is_asked_once_with_what_nyx_knows(self):
        self.falls(); self.assertEqual(len(self.look_()), 1); (one,) = self.asked(); self.assertEqual((one["job"], one["who"]), ("plan", nyx.CHIEF))
        for words in ("Mend the outage of shop.example.com\n", "answered with 500", self.first[:12], self.second[:12], "a new page", "make no task"): self.assertIn(words, one["text"])
        self.assertEqual(self.look_(), []); self.assertEqual(len(self.asked()), 1); self.assertEqual(self.ran(), [self.first, self.second])   # nothing went live by it
    def test_a_moment_is_no_outage(self): self.falls(ago=60); self.assertEqual(self.look_(), [])
    def test_one_that_comes_and_goes_is_looked_into_three_times_a_week(self):
        for _ in range(outage.A_WEEK + 2): self.falls(); self.look_(); self.rises()
        self.assertEqual(len(self.asked()), outage.A_WEEK)
    def test_nothing_is_asked_while_stopped_without_a_chief_or_of_what_nyx_did_not_put_there(self):
        self.falls(); service.stop(self.home, test_deploy.OWNER); self.assertEqual(self.look_(), []); (self.home.stop_file).unlink()
        host = self.home.config / "host.toml"; before = host.read_text(); host.write_text(before.replace('chief = "wise"\n', "")); self.assertEqual(self.look_(), []); host.write_text(before)
        self.record(lambda st: st.say("deploys/example", "[]")); self.assertEqual(self.look_(), []); self.assertEqual(self.asked(), [])
    def test_its_goal_is_not_judged_by_reading(self):
        self.falls(); self.look_(); (one,) = self.asked(); self.record(lambda st: self.assertEqual(goal.due(self.home, st, run.applications(self.home)["example"], one, self.home.host()), []))
    def test_the_page_says_so_and_leads_back_to_the_version_before(self):
        self.assertNotIn('role="alert"', ui.launch(self.home, "k", "example")); self.falls(); self.look_(); drawn = ui.launch(self.home, "k", "example")
        for words in ("shop.example.com is down", "answered with 500", f"Go back to {self.first[:7]}", "The cause is being looked for"): self.assertIn(words, drawn)
        self.assertNotIn("shop.example.com answers.", drawn)   # that was so when it went live
        self.rises(); self.assertNotIn('role="alert"', ui.launch(self.home, "k", "example"))

    def test_what_the_project_does_not_explain_is_the_owners_to_look_at(self):
        self.falls(); self.look_(); (one,) = self.asked(); self.record(lambda st: st.saw("example", one["job"], [f"owner/{one['id']}"])); drawn = ui.launch(self.home, "k", "example")
        self.assertIn("Look at its host", drawn); self.assertNotIn("is being looked for", drawn)
    def test_an_applications_home_begins_with_what_is_down(self):
        self.assertEqual(ui.alarm(self.home, "k", "example"), ""); self.falls(); drawn = ui.page(self.home, "k", only="example", view="done")
        self.assertLess(drawn.index("shop.example.com is down"), drawn.index("<h2>Done</h2>")); self.assertIn('<span class="dot working wrong">', drawn); self.rises(); self.assertEqual(ui.alarm(self.home, "k", "example"), "")


for name in [name for name in dir(Outage) if name.startswith("test") and name not in vars(Outage)]: setattr(Outage, name, None)   # those of the class it stands on run there
if __name__ == "__main__": unittest.main()
