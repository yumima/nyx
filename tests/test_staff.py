# SPDX-License-Identifier: AGPL-3.0-only
"""Who does what: the engine suggested for each job, the owner's choice in its place, the one that stands behind a builder and when it takes over, and how many tasks are built at once."""
import json, pathlib, re, sys, threading, tomllib, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, nyx, run, service, staff, ui
import test_flow
from browser import Browser
from test_reviewed_before import CRITIC, FINDING, WISE, found

Fixture = type("Fixture", (test_flow.Fixture,), {name: value for name, value in vars(test_flow.Flow).items() if not name.startswith("test_")})
ENGINE = '[engines.{}]\nkind = "{}"\nruns = "{}"\n{}'
BEHIND = test_flow.HOST.replace("[applications.example]\n", ENGINE.format("master", "coding", "local", 'command = ["true"]\n') + '[applications.example]\nspare = {fix = "master"}\nengines = {fix = "coder"}\n')
NEAR, AGENT, JUDGE = {"kind": "model", "runs": "local"}, {"kind": "coding", "runs": "outside"}, {"kind": "model", "runs": "outside", "strong": True}


class Suggested(unittest.TestCase):
    def test_a_model_here_builds_only_where_a_chief_reviews_and_an_agent_stands_behind_it(self):
        both = {"near": NEAR, "agent": AGENT, "judge": JUDGE}
        for tables, chief, wanted in ((both, "judge", ("near", "agent")), (both, "", ("agent", "")), ({"near": NEAR}, "", ("near", "")), ({"agent": AGENT, "judge": JUDGE}, "judge", ("agent", "")), ({}, "", ("", ""))):
            self.assertEqual(staff.builder(tables, chief, {})[:2], wanted)
    def test_a_poor_record_counts_once_it_is_long_enough(self):
        both = {"near": NEAR, "agent": AGENT}; record = lambda merged, over: {"near": {"merged": merged, "closed": 0, "handed over": over}}
        self.assertEqual(staff.builder(both, "judge", record(1, 4))[0], "agent"); self.assertIn("4 handed over", staff.builder(both, "judge", record(1, 4))[2])
        for merged, over in ((0, 4), (3, 2), (4, 4)): self.assertEqual(staff.builder(both, "judge", record(merged, over))[0], "near")
    def test_what_is_read_and_sorted_stays_here_and_what_is_judged_goes_to_a_strong_one(self):
        both = {"near": NEAR, "judge": JUDGE}; self.assertEqual((staff.plain(both)[0], staff.strong(both)[0]), ("near", "judge")); self.assertEqual((staff.plain({"judge": JUDGE})[0], staff.plain({})[0], staff.strong({})[0]), ("judge", "", ""))
    def test_the_computer_sets_how_many_are_suggested(self):
        sizes = lambda cores, gigabytes: (unittest.mock.patch.object(staff.os, "cpu_count", lambda: cores), unittest.mock.patch.object(staff.os, "sysconf", lambda name: 1 if name == "SC_PAGE_SIZE" else gigabytes * 2 ** 30))
        for cores, gigabytes, wanted in ((2, 64, 1), (64, 8, 1), (16, 16, 2), (64, 256, staff.MOST)):
            first, second = sizes(cores, gigabytes)
            with first, second: self.assertEqual(staff.together(), wanted)


class Behind(Fixture):
    def setUp(self):
        super().setUp(); self.worked, self.named = [], []; (self.home.config / "host.toml").write_text(BEHIND)
    def hand(self, name, does="writes"):
        def engine(app, job, brief, inputs, folder):
            self.worked.append(name); fresh = run.Home(self.home.config, self.home.data)
            self.named.append(ui.under_way(fresh, ui.Piece("t", "working", (0, 1), "fix", "", "", {}, {"app": "example"})))   # what the page says at this moment
            if does == "fails": raise engines.Failed("it gave up")
            if does == "nothing": return "nothing to do"
            (pathlib.Path(folder) / "fixed.txt").write_text(f"{name} {len(self.worked)}\n"); return "done"
        return engine
    def go(self, first="writes", second="writes", plain=test_flow.analyst, **more): return self.happened({"plain": plain, "coder": self.hand("coder", first), "master": self.hand("master", second), **more})
    def pulls(self): return [one for one in self.state_items() if one["kind"] == "pull-request"]
    def made_by(self, item):
        st = self.home.state()
        try: return st.makers()[item["id"]][0]
        finally: st.db.close()
    def test_what_is_small_is_the_first_ones_alone(self):
        self.go(); self.assertEqual(self.worked, ["coder"]); (pull,) = self.pulls(); self.assertEqual(self.made_by(pull), "coder")
    def test_what_the_plan_calls_hard_is_given_to_the_one_behind(self):
        def plans(app, job, brief, inputs): return [{"kind": "item", "content": {"summary": "fixed.txt is missing", "command": "test -f fixed.txt", "level": "hard"}}] if job == "finder" else []
        self.go(plain=plans); self.assertEqual(self.worked, ["master"]); (pull,) = self.pulls(); self.assertEqual(self.made_by(pull), "master")
    def test_what_comes_to_nothing_with_the_first_goes_to_the_second_at_once_and_once_alone(self):
        self.go("nothing"); self.assertEqual(self.worked, ["coder", "master"]); (pull,) = self.pulls(); self.assertEqual(self.made_by(pull), "master")
        (line,) = [one for one in service.log(self.home, limit=None) if one["stage"] == "hand over"]; self.assertIn("it changed no file", line["reason"])
    def test_the_page_names_the_engine_that_is_at_the_task_and_not_the_jobs_first(self):
        self.go("nothing"); self.assertEqual(self.worked, ["coder", "master"])
        for name, told in zip(("Coder", "Master"), self.named, strict=True): self.assertIn(f"<b>fix</b> ({name}, on this computer) is building", told)
        with run.noted(self.home, "example", "fix"):
            with run.noted_engine(self.home, "example", "fix", "a", "coder"), run.noted_engine(self.home, "example", "fix", "b", "master"): self.assertEqual(service.at_it_now(self.home)[0]["with"], {"a": "coder", "b": "master"})
            self.assertEqual(service.at_it_now(self.home)[0]["with"], {})
    def test_what_came_to_nothing_with_both_waits_and_is_the_second_ones_the_next_time(self):
        self.go("nothing", "nothing"); self.assertEqual(self.worked, ["coder", "master"]); self.assertEqual(self.pulls(), [])
        st = self.home.state(); (item,) = [one for one in st.items() if one["kind"] == "item"]; st.db.close(); self.worked.clear()
        st = self.home.state(); self.assertEqual(run.lifted(st, "example", "fix", {"item": item["id"]}), "an earlier try came to nothing"); self.assertEqual(run.lifted(st, "example", "other", {"item": item["id"]}), ""); st.db.close()
    def test_a_task_the_first_keeps_failing_on_goes_to_the_one_behind_and_rests_when_that_fails_too(self):
        for second, came, left in (("writes", ["coder"] * 3 + ["master"], 1), ("fails", ["coder"] * 3 + ["master"] * 3, 0)):
            with self.subTest(second=second):
                self.setUp(); self.go("fails", second); [self.happened({"plain": test_flow.analyst, "coder": self.hand("coder", "fails"), "master": self.hand("master", second)}) for _ in range(9)]
                self.assertEqual((self.worked, len(self.pulls())), (came, left))
    def test_one_whose_server_is_down_keeps_no_task_waiting(self):
        def away(app, job, brief, inputs, folder): self.worked.append("coder"); raise engines.Away("connection refused")
        self.happened({"plain": test_flow.analyst, "coder": away, "master": self.hand("master")}); self.assertEqual(self.worked, ["coder", "master"]); (pull,) = self.pulls(); self.assertEqual(self.made_by(pull), "master")
        (line,) = [one for one in service.log(self.home, limit=None) if one["stage"] == "hand over"]; self.assertIn(run.AWAY, line["reason"]); self.assertEqual(staff.records(self.home).get("coder", {}).get("handed over", 0), 0)   # no fault of its work
    def test_what_the_second_fails_on_while_the_first_is_away_is_set_aside_too(self):
        def away(app, job, brief, inputs, folder): self.worked.append("coder"); raise engines.Away("connection refused")
        for _ in range(8): self.happened({"plain": test_flow.analyst, "coder": away, "master": self.hand("master", "fails")})
        self.assertEqual(self.worked.count("master"), run.IN_A_ROW)
    def test_a_hand_over_is_held_to_the_days_number(self):
        settings = self.app / ".nyx/app.toml"; text = settings.read_text(); settings.write_text(text.replace("[limits]\n", "[limits]\ncoding_tasks_a_day = 1\n") if "[limits]\n" in text else text + "\n[limits]\ncoding_tasks_a_day = 1\n"); self.commit("one a day")
        def away(app, job, brief, inputs, folder): self.worked.append("coder"); raise engines.Away("connection refused")
        self.happened({"plain": test_flow.analyst, "coder": away, "master": self.hand("master")}); self.assertEqual(self.worked, ["coder"])
    def test_what_comes_to_nothing_while_the_second_is_away_is_not_done_again_by_the_first(self):
        def away(app, job, brief, inputs, folder): self.worked.append("master"); raise engines.Away("connection refused")
        for _ in range(5): self.happened({"plain": test_flow.analyst, "coder": self.hand("coder", "nothing"), "master": away})
        self.assertEqual(self.worked.count("coder"), 1); self.happened({"plain": test_flow.analyst, "coder": self.hand("coder", "nothing"), "master": self.hand("master")}); self.assertEqual(self.worked.count("coder"), 1); self.assertEqual(len(self.pulls()), 1)
    def test_the_second_is_told_why_the_firsts_came_to_nothing(self):
        briefs = []
        def second(app, job, brief, inputs, folder): briefs.append(brief); (pathlib.Path(folder) / "fixed.txt").write_text("x\n"); return "done"
        self.happened({"plain": test_flow.analyst, "coder": self.hand("coder", "nothing"), "master": second}); self.assertIn("it changed no file", briefs[0])
    def test_what_came_to_nothing_is_held_to_the_days_number_too(self):
        settings = self.app / ".nyx/app.toml"; text = settings.read_text(); settings.write_text(text.replace("[limits]\n", "[limits]\ncoding_tasks_a_day = 1\n") if "[limits]\n" in text else text + "\n[limits]\ncoding_tasks_a_day = 1\n"); self.commit("one a day")
        self.go("nothing"); self.assertEqual(self.worked, ["coder"]); self.assertEqual(self.pulls(), [])
    def test_one_that_was_reached_and_broke_off_is_said_to_have(self):
        def broke(app, job, brief, inputs, folder): raise engines.Broke("the model broke off with an error")
        self.happened({"plain": test_flow.analyst, "coder": broke, "master": self.hand("master")}); self.assertEqual(staff.records(self.home)["coder"]["handed over"], 1)
    def test_what_the_first_is_told_of_the_owner_never_reaches_one_outside_behind_it(self):
        host = self.home.config / "host.toml"; host.write_text(host.read_text().replace('[engines.master]\nkind = "coding"\nruns = "local"\n', '[engines.master]\nkind = "coding"\nruns = "outside"\nmonthly_cap = 9\n')); settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text() + "\n[data]\ncode_may_leave = true\nbusiness_data_may_leave = true\n"); self.commit("it may leave")
        given, secret = {}, lambda home, host, name: f"\nPRIVATE NOTE for {name}" if run.near(host, name) else ""
        def hand(name):
            def engine(app, job, brief, inputs, folder): given[name] = brief; (pathlib.Path(folder) / f"{name}.txt").write_text(name); return "x"
            return engine
        def plans(app, job, brief, inputs): return [{"kind": "item", "content": {"summary": f"{one}.txt is missing", "command": "true", "files": [f"{one}.txt"], "level": level}} for one, level in (("coder", "plain"), ("master", "hard"))] if job == "finder" else []
        with unittest.mock.patch.object(run, "remembered", secret): self.happened({"plain": plans, "coder": hand("coder"), "master": hand("master")})
        self.assertIn("PRIVATE NOTE for coder", given["coder"]); self.assertNotIn("PRIVATE", given["master"])
    def test_no_engine_is_given_more_side_by_side_than_its_own_number(self):
        st = self.home.state(); self.addCleanup(st.db.close); tasks = [{"id": str(n)} for n in range(5)]; wave = lambda own: len(run.side_by_side(st, {"engines": {"far": {"runs": "outside", **own}}}, tasks, 4, lambda one: (None, "far")))
        self.assertEqual([wave(own) for own in ({}, {"at_once": 2}, {"at_once": 1})], [4, 2, 1])
    def test_the_last_revision_is_the_one_behinds_and_the_change_is_said_to_be_its(self):
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('reads = ["finder"]\nmakes = ["pull-request"]\n', 'reads = ["finder"]\nmakes = ["pull-request"]\nreviewed_by = "critic"\n') + CRITIC)
        (self.app / ".nyx/jobs/critic.md").write_text("look closely\n"); (self.app / ".nyx/cases/critic.toml").write_text(""); (self.home.config / "host.toml").write_text(BEHIND + WISE); self.commit("a critic")
        reviews = []
        def wise(app, job, brief, inputs): reviews.append(1); return found() if len(reviews) > nyx.REVISIONS else found(FINDING)
        self.go(wise=wise); self.assertEqual(self.worked, ["coder"] * nyx.REVISIONS + ["master"]); (pull,) = self.pulls(); self.assertEqual(self.made_by(pull), "master")
        (line,) = [one for one in service.log(self.home, limit=None) if one["stage"] == "hand over"]; self.assertEqual(line["engine"], "master"); self.assertTrue(line["reason"].startswith("from coder: ")); self.assertEqual(staff.records(self.home)["coder"]["handed over"], 1)


class Chosen(Fixture):
    def setUp(self): Fixture.setUp(self); self.host = self.home.config / "host.toml"; self.host.write_text(BEHIND.replace('spare = {fix = "master"}\nengines = {fix = "coder"}\n', ""))
    def grant(self): return tomllib.loads(self.host.read_text())["applications"]["example"]
    def choose(self, jobs=None, who=None, **more): return staff.chosen(self.home, "example", service.owner(self.home) if who is None else who, jobs or {}, **more)
    def test_the_owners_choice_is_written_and_taken_back(self):
        self.assertEqual(self.choose({"fix": "coder"}, spares={"fix": "master"}, at_once=3)["result"], run.DONE); grant = self.grant(); self.assertEqual((grant["engines"], grant["spare"], grant["at_once"], grant["tests"]), ({"fix": "coder"}, {"fix": "master"}, 3, "open")); self.assertEqual(nyx.host_problems(tomllib.loads(self.host.read_text())), [])
        self.assertEqual(self.choose({"fix": ""}, spares={"fix": ""}, at_once=1)["result"], run.DONE); grant = self.grant(); self.assertEqual((grant.get("engines", {}), grant.get("spare", {}), grant["at_once"]), ({}, {}, 1))
    def test_what_may_not_be_chosen_is_refused_and_nothing_is_written(self):
        before = self.host.read_text()
        for given, more, words in (({"fix": "coder"}, {"who": "stranger"}, "only the owner"), ({"fix": "coder"}, {"who": nyx.CHIEF}, "only the owner"), ({"none": "coder"}, {}, "no job"), ({"fix": "nobody"}, {}, "no engine"), ({"finder": "coder"}, {}, "can't do finder"),
                                   ({}, {"spares": {"finder": "plain"}}, "a job that builds"), ({}, {"chief": "coder"}, "can't be the chief"), ({}, {"at_once": 0}, "whole number"), ({}, {"at_once": nyx.TASKS_AT_ONCE + 1}, "whole number"), ({}, {"at_once": True}, "whole number")):
            came = self.choose(given, **more); self.assertEqual(came["result"], run.REFUSED, (given, more)); self.assertIn(words, came["reason"]); self.assertEqual(self.host.read_text(), before)
    def test_settings_that_cannot_hold_are_named(self):
        for wrong in ('spare = "master"\n', "at_once = 0\n", f"at_once = {nyx.TASKS_AT_ONCE + 1}\n", "at_once = true\n"): self.assertTrue(nyx.host_problems(tomllib.loads(self.host.read_text().replace('tests = "open"\n', 'tests = "open"\n' + wrong))), wrong)
        config, host = run.applications(self.home)["example"].config, lambda name: tomllib.loads(self.host.read_text() + f'spare = {{fix = "{name}"}}\n'); self.assertEqual(run.refused_names(config, host("master")), [])
        for wrong in ("nobody", "plain"): self.assertEqual([wrong in line for line in run.refused_names(config, host(wrong))], [True] if run.refused_name(config, host(wrong), "fix", wrong) else [])
    def test_the_page_offers_only_who_may_do_a_job_and_says_what_is_suggested(self):
        page = ui.team_view(self.home, "k", "example"); self.assertNotIn('name="job.finder"', page); self.assertIn("No engine that is connected may do this.", page); fix = page.split('name="job.fix"')[1].split("</select>")[0]; self.assertIn('value="coder"', fix); self.assertIn('value="master"', fix); self.assertIn("(suggested)", fix); self.assertIn('name="spare.fix"', page)

    def test_what_is_chosen_stays_chosen_while_it_cannot_be_asked(self):
        self.choose({"fix": "coder"}, spares={"fix": "master"})
        with unittest.mock.patch.object(staff, "ready", lambda home: {}): page = ui.team_view(self.home, "k", "example")
        self.assertIn('<option value="coder" selected>', page) if 'name="job.fix"' in page else self.fail("the choice is gone"); self.assertIn('<option value="master" selected>', page)


class Lessons(Fixture):
    """The tick that lets an engine outside this computer be told the lessons."""
    grant, choose = Chosen.grant, Chosen.choose
    def setUp(self): Chosen.setUp(self); self.host.write_text(self.host.read_text().replace('[engines.master]\nkind = "coding"\nruns = "local"', '[engines.master]\nkind = "coding"\nruns = "outside"\nmonthly_cap = 50') + '[engines.other]\nkind = "coding"\nruns = "outside"\nmonthly_cap = 5\ncommand = ["true"]\n')
    def put(self, line): self.host.write_text(self.host.read_text().replace("[applications.example]\n", "[applications.example]\n" + line))
    def lines(self): return [(one["engine"], one["reason"]) for one in service.log(self.home, limit=None) if one.get("stage") == "team" and one.get("engine")]
    def test_a_tick_writes_the_name_and_taking_it_off_leaves_the_others(self):
        before = self.host.read_text(); self.assertEqual(self.choose(lessons={"master": True})["result"], run.DONE); once = self.host.read_text()
        self.assertEqual([line for line in once.split("\n") if line != 'lessons = ["master"]'], before.split("\n")); self.assertEqual(self.grant()["lessons"], ["master"]); self.assertEqual(nyx.host_problems(tomllib.loads(once)), [])
        self.choose(lessons={"master": True}); self.assertEqual(self.host.read_text(), once); self.choose(lessons={"other": True}); self.assertEqual(self.grant()["lessons"], ["master", "other"])
        self.choose(lessons={"master": False}); self.assertEqual(self.grant()["lessons"], ["other"]); self.choose(lessons={"other": False}); self.assertEqual(self.grant()["lessons"], [])
        self.assertEqual(self.lines(), [("master", "may be told the lessons"), ("other", "may be told the lessons"), ("master", "is told no lessons any more"), ("other", "is told no lessons any more")])
    def test_a_name_is_taken_away_whatever_became_of_its_engine(self):
        self.put('lessons = ["gone", "coder"]\n'); self.assertEqual(self.choose(lessons={"gone": False, "coder": False})["result"], run.DONE); self.assertEqual(self.grant()["lessons"], [])
    def test_whoever_may_not_be_ticked_or_may_not_tick_is_refused_and_nothing_is_written(self):
        before = self.host.read_text()
        for jobs, given, who, words in (({}, {"master": True}, "stranger", "only the owner"), ({}, {"master": True}, nyx.CHIEF, "only the owner"), ({}, {"nobody": True}, None, "no engine is named 'nobody'"), ({}, {"coder": True}, None, "coder runs on this computer"), ({"none": "coder"}, {"master": True}, None, "no job"), ({"fix": "coder"}, {"master": True, "nobody": True}, None, "no engine is named")):
            came = self.choose(jobs, who=who, lessons=given); self.assertEqual(came["result"], run.REFUSED, given); self.assertIn(words, came["reason"]); self.assertEqual(self.host.read_text(), before)
        self.assertEqual(self.lines(), [])
    def test_settings_that_can_not_be_changed_are_left_whole(self):
        self.put('lessons = [\n  "other",\n]\n'); before = self.host.read_text(); came = self.choose({"fix": "coder"}, lessons={"master": True}); self.assertEqual(came["result"], run.REFUSED); self.assertIn("change it there by hand", came["reason"]); self.assertEqual(self.host.read_text(), before)
        self.host.write_text("owner = ")
        for may in (True, False): self.assertEqual(self.choose(lessons={"master": may}, who="the-owner")["result"], run.REFUSED); self.assertEqual(self.host.read_text(), "owner = ")
        self.assertEqual(self.lines(), [])
    def test_under_a_stop_the_choice_is_kept(self):
        service.stop(self.home, "the-owner"); self.assertEqual(self.choose(lessons={"master": True})["result"], run.DONE); self.assertEqual((self.grant()["lessons"], self.lines()), (["master"], [("master", "may be told the lessons")]))
    def view(self): return ui.team_view(self.home, "k", "example")
    def test_the_page_has_an_empty_box_for_each_engine_outside_that_may_do_a_job_and_says_what_leaves(self):
        page = self.view(); self.assertNotIn('name="lessons.coder"', page); self.assertNotIn('name="lessons.plain"', page)
        for name in ("master", "other"): self.assertIn(f'<input type="checkbox" name="lessons.{name}" value="yes">', page); self.assertIn(f'name="offered.{name}" value="off"', page)
        for words in ("the reasons people gave with their verdicts", "each only once you had it told", "never your notes", "a tick of its own", "whatever program, address or model host.toml has under that name"): self.assertIn(words, page)
        self.assertNotIn("This application is private", page); settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('visibility = "public"', 'visibility = "private"') + "[data]\ncode_may_leave = true\nbusiness_data_may_leave = true\n"); self.commit("private now"); self.assertIn("This application is private, so its own code counts as private data, and nothing goes.", self.view())
        self.choose(lessons={"master": True})
        with unittest.mock.patch.object(staff, "ready", lambda home: {}): page = self.view()   # it stands where it can't be asked now, too
        self.assertIn('name="lessons.master" value="yes" checked', page); self.assertIn('name="offered.master" value="on"', page); self.assertNotIn("lessons.other", page)
        self.host.write_text(self.host.read_text().replace('["master"]', '["<b>", "coder"]')); page = self.view(); self.assertIn("Lessons to &lt;b&gt;", page); self.assertEqual(page.count("so the tick changes nothing"), 2)
    def test_a_press_writes_what_was_changed_on_the_page_alone(self):
        server = ui.server(self.home, 0); self.addCleanup(server.server_close); self.addCleanup(server.shutdown); threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        def ask(method, path, form=None):
            conn = Browser(server, timeout=30); conn.request(method, path, urllib.parse.urlencode(form) if form else None, {"Content-Type": "application/x-www-form-urlencoded"}); answer = conn.getresponse(); body = answer.read().decode(); conn.close(); return answer, body
        key = re.search(r'name="token" value="([^"]+)"', ask("GET", "/?only=example&view=team")[1])[1]
        def press(**form): return urllib.parse.unquote_plus(ask("POST", "/team", {"token": key, "app": "example", **{name.replace("_", "."): value for name, value in form.items()}})[0].getheader("Location"))
        self.assertIn("Saved", press(offered_master="off", lessons_master="yes", offered_other="off")); self.assertEqual(self.grant()["lessons"], ["master"]); text = self.host.read_text()
        press(offered_master="on", lessons_master="yes", offered_other="off"); self.assertEqual(self.host.read_text(), text)   # saved again, untouched
        press(offered_master="off"); self.assertEqual(self.host.read_text(), text)   # a page from before the name was there takes nothing back
        press(lessons_other="yes"); self.assertEqual(self.host.read_text(), text)   # a box the page did not offer
        self.assertIn("Not changed: coder runs on this computer", press(offered_coder="off", lessons_coder="yes")); press(offered_master="on"); self.assertEqual(self.grant()["lessons"], [])


if __name__ == "__main__": unittest.main()
