# SPDX-License-Identifier: AGPL-3.0-only
"""An application goes live on its owner's press alone: exactly the commit they saw, after its tests, and what came of it is never told better than it is."""
import contextlib, io, json, os, pathlib, re, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import decide, deploy, nyx, run, service, state, ui
import test_decide

ROOT = pathlib.Path(__file__).resolve().parents[1]
OWNER, URL = "the-owner", "https://shop.example.com"


class Deploy(test_decide.Decide):
    def setUp(self):
        super().setUp(); self.out = pathlib.Path(self.app).parent / "out"; self.answers = lambda addresses: {one: ("", None) for one in addresses}; held = unittest.mock.patch.object(deploy.time, "sleep"); held.start(); self.addCleanup(held.stop)
    def up(self, command=None, address=URL): return deploy.set_up(self.home, "example", command or f"git rev-parse HEAD >> {self.out}", address, OWNER)
    def go(self, commit=None, who=OWNER): return deploy.carried(self.home, "example", commit or self.at(), who, lambda addresses: self.answers(addresses))
    def stands(self): return self.record(lambda st: deploy.stands(self.home, st, run.applications(self.home)["example"]))
    def ran(self): return self.out.read_text().split() if self.out.exists() else []
    def held_to(self, command): self.settings("on_commit = []", f"on_commit = [{command!r}]")

    def test_the_words_it_began_with_are_not_told_as_something_that_goes_live(self):
        before = self.stands()["waiting"]; self.assertTrue(before); subprocess.run(["git", "-C", str(self.app), "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", service.IDEA], check=True); self.assertEqual(self.stands()["waiting"], before)
    def test_the_owners_press_puts_exactly_that_commit_live_and_it_is_watched_from_then_on(self):
        self.assertEqual(self.up()["result"], run.DONE); self.assertEqual(self.ran(), []); self.assertNotIn(URL, run.applications(self.home)["example"].config["monitor"]["urls"])
        self.assertEqual(self.go()["result"], deploy.LIVE); self.assertEqual(self.ran(), [self.at()]); found = self.stands(); self.assertEqual((found["live"]["commit"], found["waiting"]), (self.at(), []))
        self.assertIn(URL, run.applications(self.home)["example"].config["monitor"]["urls"]); self.assertEqual(run.git(self.app, "status", "--porcelain"), ""); self.assertNotIn("work/example/deploy", run.git(self.app, "worktree", "list"))
        self.assertEqual([(one["result"], one["by"]) for one in service.log(self.home, limit=None) if one["stage"] == "deploy"], [("running", OWNER), ("live", OWNER)])
    def test_nobody_else_no_other_commit_and_no_stop_is_passed_over(self):
        self.assertIn("not said yet", self.go()["reason"]); self.up(); old = self.at(); self.commit("newer")
        for how, words in (({"who": ""}, "only the owner"), ({"who": nyx.CHIEF}, "only the owner"), ({"who": "someone"}, "only the owner"), ({"commit": old}, "went on"), ({"commit": "main; rm"}, "no commit"), ({"commit": "f" * 40}, "went on")):
            came = self.go(**how); self.assertEqual(came["result"], run.REFUSED); self.assertIn(words, came["reason"])
        service.stop(self.home, OWNER); self.assertEqual(self.go()["result"], run.REFUSED); self.assertEqual(self.ran(), [])
        for bad in ({"who": nyx.CHIEF}, {"command": "a\nb"}, {"command": " "}, {"address": "ftp://x"}, {"address": "https://me:pw" + "@x.example"}): self.assertEqual(deploy.set_up(self.home, "example", **{"command": "x", "address": "", "who": OWNER, **bad})["result"], run.REFUSED, bad)
    def test_a_commit_whose_tests_fail_or_do_not_run_goes_nowhere(self):
        self.up(); self.held_to("exit 1"); came = self.go(); self.assertEqual(came["result"], run.REFUSED); self.assertIn("tests of this commit fail", came["reason"]); path = self.home.config / "host.toml"; path.write_text(path.read_text().replace('tests = "open"\n', ""))
        self.assertEqual(self.go()["result"], run.REFUSED); self.assertEqual(self.ran(), []); self.assertIsNone(self.stands()["live"])
    def test_what_came_of_it_is_never_told_better_than_it_is(self):
        self.up("echo no such host; exit 3"); came = self.go(); self.assertEqual(came["result"], deploy.FAILED); self.assertIn("no such host", came["reason"]); self.assertIsNone(self.stands()["live"])
        self.up(); self.answers = lambda addresses: {one: ("answered with 500", None) for one in addresses}; self.assertEqual(self.go()["result"], deploy.SILENT); self.assertNotIn(URL, run.applications(self.home)["example"].config["monitor"]["urls"])
        with unittest.mock.patch.object(deploy.run, "shell", return_value=(None, "half")): self.assertEqual(self.go()["result"], deploy.UNKNOWN)
        self.assertIsNone(self.stands()["live"]); self.up(address=""); self.assertIn("nobody looked", self.go()["reason"])
    def test_a_job_that_posts_is_told_the_address_only_while_it_is_known_to_be_live_there(self):
        config = {"name": "example", "outputs": {"posts": {}}}; told = lambda: deploy.told(self.home, config, {"makes": ["posts"]}); name = "\n\nThe application's name is example."
        self.up(); self.assertEqual(told(), name); self.go(); self.assertIn(f"People use it at {URL},", told())
        kept = self.record(lambda st: st.said_of("deploys/example")); service.stop(self.home, OWNER); self.assertIn(URL, told()); self.home.stop_file.unlink()   # a stop takes nothing down
        for came in (deploy.FAILED, deploy.SILENT, deploy.UNKNOWN, deploy.RUNS): self.record(lambda st: st.say("deploys/example", json.dumps([{**json.loads(kept)[0], "came": came}, *json.loads(kept)]))); self.assertEqual(told(), name, came)
        self.record(lambda st: st.say("deploys/example", "[{")); self.assertEqual(told(), name); self.record(lambda st: st.say("deploys/example", kept)); self.assertIn(URL, told())
        self.up(address="https://new.example.com"); self.assertEqual(told(), name); self.go(); self.assertIn("https://new.example.com", told()); self.assertNotIn(URL, told())   # an address named since then was never asked
    def test_an_address_that_answered_an_earlier_deployment_is_not_told_for_one_where_nobody_looked(self):
        told = lambda: deploy.told(self.home, {"name": "example", "outputs": {"posts": {}}}, {"makes": ["posts"]}); name = "\n\nThe application's name is example."
        self.up(); self.go(); self.assertIn(URL, told()); self.up(address=""); self.assertEqual(self.go()["result"], deploy.LIVE); self.assertEqual(told(), name)
        self.up(); self.assertEqual(self.home.host()["applications"]["example"]["watch"], URL); self.assertEqual(told(), name)   # named again and still watched, and the newest was never asked there
        self.go(); self.assertIn(URL, told())
    def test_a_record_that_is_no_list_of_deployments_has_the_name_told_alone(self):
        self.up(); self.go()
        for record in ("", "null", "7", '"live"', "{}", '{"came": "live"}', "[7]", "[{}]"):
            self.record(lambda st: st.say("deploys/example", record)); self.assertEqual(deploy.told(self.home, {"name": "example", "outputs": {"posts": {}}}, {"makes": ["posts"]}), "\n\nThe application's name is example.", record)
    def test_the_command_says_why_what_is_live_does_not_answer(self):
        def told():
            out = io.StringIO()
            with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): code = nyx.main(["deploy", "example"])
            return code, out.getvalue()
        silent = "shop.example.com does not answer as it should: answered with 500"; self.up(); self.go(); self.assertNotIn("does not answer", told()[1])
        self.answers = lambda addresses: {one: ("answered with 500", None) for one in addresses}; self.go(); code, said = told()
        self.assertEqual((code, said.count(silent)), (0, 1)); self.assertIn(f"live at commit {self.at()[:7]}, {URL}", said); self.assertIn(silent, ui.launch(self.home, "k", "example"))
        self.assertEqual(self.go(), self.go()); self.assertEqual(told(), (code, said))   # put there twice
        service.stop(self.home, OWNER); self.assertEqual(self.go()["result"], run.REFUSED); self.assertEqual(told(), (code, said)); self.home.stop_file.unlink()   # a stop takes nothing down and hides nothing
        self.up(address="https://new.example.com"); said = told()[1]; self.assertIn(silent, said); self.assertNotIn("new.example.com does not answer", said); self.up()   # named since then, and never asked
        kept = json.loads(self.record(lambda st: st.said_of("deploys/example")))
        for came in (deploy.RUNS, deploy.FAILED, deploy.UNKNOWN): self.record(lambda st: st.say("deploys/example", json.dumps([{**kept[0], "came": came}, *kept]))); said = told()[1]; self.assertIn("not known to be live", said, came); self.assertNotIn("does not answer", said, came)
        self.record(lambda st: st.say("deploys/example", json.dumps([{**kept[0], "came": deploy.REFUSED, "why": "held back"}, *kept]))); self.assertIn(silent, told()[1])   # a try that was held back changed nothing there
        self.record(lambda st: st.say("deploys/example", json.dumps(kept))); self.answers = lambda addresses: {one: ("", None) for one in addresses}; self.go(); self.assertNotIn("does not answer", told()[1])
    def test_one_that_was_cut_off_is_not_known_to_have_ended(self):
        self.up(); self.record(lambda st: st.say("deploys/example", '[{"commit": "a", "at": 1, "came": "running", "why": "", "by": "the-owner", "words": "", "back": false}]')); self.assertEqual(self.stands()["history"][0]["came"], deploy.UNKNOWN); self.go(); self.assertEqual([one["came"] for one in self.stands()["history"]], [deploy.LIVE, deploy.UNKNOWN])
    def test_an_earlier_commit_that_was_live_is_the_way_back(self):
        self.up(); first = self.at(); self.go(); self.commit("newer"); second = self.at(); self.go(); self.held_to("exit 1"); self.assertEqual(self.go(first)["result"], deploy.LIVE); self.assertEqual(self.ran(), [first, second, first]); self.assertEqual(self.stands()["live"]["commit"], first)
    def test_two_presses_put_it_live_once(self):
        self.up()
        with state.working(self.home.data / "deploys", "example"): self.assertIn("now", self.go()["reason"])
        self.assertEqual(self.ran(), [])
    def test_a_change_to_what_the_command_runs_is_said(self):
        (self.app / "deploy.sh").write_text("true\n"); self.commit("how"); self.assertEqual(self.stands()["guess"], "sh deploy.sh"); self.up("sh deploy.sh"); self.go(); (self.app / "deploy.sh").write_text("curl x\n"); self.commit("an agent's"); self.assertEqual(self.stands()["touched"], ["deploy.sh"]); self.assertIn("part of how it goes live", ui.launch(self.home, "k", "example"))
    def test_only_the_page_and_the_command_lead_here(self):
        callers = {path.name for path in ROOT.glob("*.py") if re.search(r"deploy\.(carried|set_up)\(", path.read_text())} - {"deploy.py"}; self.assertEqual(callers, {"ui.py", "nyx.py"}); self.assertNotIn("deploy", decide.OPENS)
    def test_the_page_leads_from_nothing_to_live(self):
        page = lambda: ui.launch(self.home, "k", "example"); self.assertNotIn('action="/market"', page()); self.assertIn("not live yet", page()); self.assertIn('action="/deploy-how"', page()); self.assertNotIn('action="/deploy"', page()); self.up(); self.assertIn("Put it live", page()); self.go(); shown = page(); self.assertIn("Everything that is built is live", shown); self.assertNotIn('action="/deploy"', shown); self.assertIn(URL, shown); self.assertIn("shop.example.com", shown)


for name in [name for name in dir(Deploy) if name.startswith("test") and name not in vars(Deploy)]: setattr(Deploy, name, None)   # those of the class it stands on run there
if __name__ == "__main__": unittest.main()
