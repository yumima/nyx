# SPDX-License-Identifier: AGPL-3.0-only
"""A project that is there is opened with a goal, in a terminal and at the page: what is found in it, what is refused, what is written and where, and that nothing is built before a yes."""
import contextlib, html, io, os, pathlib, re, subprocess, sys, time, tomllib, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, engines, guard, newapp, nyx, opening, run, service, ui, staff
import test_first_steps

ENGINES = '''
[engines.thinker]
kind = "model"
runs = "outside"
monthly_cap = "unlimited"
strong = true
url = "https://example.invalid"
model = "m"
[engines.hand]
kind = "coding"
runs = "outside"
monthly_cap = "unlimited"
command = ["true"]
'''
GOAL = "A visitor can filter the list by date"


def thinker(app, job, instructions, inputs):
    if job == "critic":
        return [{"kind": "report", "content": {"findings": []}}]
    if job != "planner":
        return []
    return [{"kind": "item", "content": {"title": f"Part {n}", "why": "It is wanted.", "spec": f"add part{n}.py", "done": [f"part {n} is there"], "test": "test.sh", "files": [f"part{n}.py"], "risks": "none seen"}} for n in (1, 2)]


def hand(app, job, task, inputs, folder):
    (folder / f"part{re.search(r'part([0-9])', str(inputs))[1]}.py").write_text("ok = 1\n")


STAND = {"thinker": thinker, "hand": hand}


class Opening(test_first_steps.Steps):
    def setUp(self):
        super().setUp()
        self.host.write_text(test_first_steps.test_path.HOST.replace("[engines.plain]\nkind = \"model\"\nruns = \"local\"\n", "") + ENGINES)
        self.shop = self.project("shop", {"README.md": "# shop\n", "test.sh": "exit 0\n"})
        there = unittest.mock.patch.object(engines, "available", lambda host, home=None, **more: {name: STAND[name] for name in host.get("engines", {}) if name in STAND})
        there.start(); self.addCleanup(there.stop)
    def tearDown(self):
        for one in self.server.beside.started: one.join(60)   # what a button began writes in folders that go with the test
        super().tearDown()
    def project(self, name, files):
        folder = self.root / "code" / name; folder.mkdir(parents=True)
        self.at(folder, "init", "-q", "-b", "main")
        for path, text in files.items():
            (folder / path).parent.mkdir(parents=True, exist_ok=True); (folder / path).write_text(text)
        self.at(folder, "add", "-A"); self.at(folder, "commit", "-qm", "first")
        return folder
    def at(self, folder, *args): return subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@localhost", *args], check=True, capture_output=True, text=True).stdout
    def open(self, **more): return opening.opened(self.home, self.shop, GOAL, **{"tests": ["sh test.sh"], "leave": True, **more})
    def named(self): return unittest.mock.patch.dict(os.environ, {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@localhost", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@localhost"})
    def begun(self, idea="A page that tracks my reading list", **more):
        with self.named(): return opening.begun(self.home, idea, **{"where": str(self.root / "code"), "leave": True, **more})
    def test_a_name_its_owner_begins_with_is_its_name(self):
        for idea, name in (("Homewind: a web page for cyclists", "homewind"), ("Wind Rider 2: bikes", "wind-rider-2"), ("My goal: a page for cats", "goal-page-cats"), ("A page that says: hello", "page-says-hello")): self.assertEqual(opening.titled(idea), name)
    def test_an_idea_alone_becomes_a_project_with_its_plan_asked(self):
        done = self.begun(); folder = self.root / "code" / "page-tracks-reading"; self.assertEqual(done["app"], "page-tracks-reading", done); self.assertIn("reading list", (folder / "README.md").read_text()); self.assertEqual(self.at(folder, "log", "--format=%s").splitlines(), ["What it is to be, in its owner's words"]); self.assertFalse((folder / ".nyx").exists())
        application = run.applications(self.home)[done["app"]]; self.assertEqual(application.config["tests"]["on_commit"], ["sh test.sh"]); self.assertIn("walking skeleton", application.files["jobs/planner.md"].decode() if isinstance(application.files["jobs/planner.md"], bytes) else application.files["jobs/planner.md"]); self.assertEqual([one["text"] for one in service.asks(self.home, app=done["app"])], ["A page that tracks my reading list"])
    def test_an_idea_that_can_not_be_begun_leaves_no_folder(self):
        before = sorted((self.root / "code").iterdir())
        for more, words in (({"idea": " "}, "some words"), ({"leave": False}, "have not said"), ({"name": "../up"}, "plain word"), ({"name": "shop"}, "is there already"), ({"where": str(self.root / "gone")}, "not a folder"), ({"market": True, "posts": "me"}, "https address")):
            done = self.begun(**more); self.assertEqual(done["app"], ""); self.assertIn(words, " ".join(done["lines"]))
        service.stop(self.home, service.owner(self.home)); self.assertEqual(self.begun()["app"], ""); self.assertEqual(sorted((self.root / "code").iterdir()), before)
    def test_the_first_page_takes_an_idea_and_nothing_typed_is_lost(self):
        body = self.seen("/?view=add"); self.assertIn('action="/new"', body); self.assertIn("Or open a project you have", body)
        self.ask("POST", "/new", {"token": self.token(), "idea": "A tide clock", "where": str(self.root / "code")}); self.assertIn("A tide clock", self.seen("/?view=add"))
        with self.named(): status, _, where = self.ask("POST", "/new", {"token": self.token(), "idea": "A tide clock", "where": str(self.root / "code"), "leave": "yes"})
        self.assertEqual(status, 303); self.assertIn("only=tide-clock", where)
        self.assertEqual(self.ask("POST", "/new", {"idea": "x", "leave": "yes"})[0], 403)
    def test_marketing_is_switched_on_by_the_owner_alone_and_every_post_still_waits(self):
        self.open(); self.assertIn('action="/market"', ui.launch(self.home, "k", "shop")); owner = service.owner(self.home); kept = self.home.config / "projects" / "shop"
        with self.named():
            for who, posts in (("", ""), (nyx.CHIEF, ""), (owner, "me at x")): self.assertEqual(opening.marketed(self.home, "shop", posts, who)["result"], run.REFUSED)
            self.assertEqual(opening.marketed(self.home, "shop", "https://x.com/shop", owner)["result"], "asked"); self.assertEqual(opening.marketed(self.home, "shop", "", owner)["result"], run.REFUSED)
        config = run.applications(self.home)["shop"].config; self.assertEqual((config["jobs"]["marketing"]["mode"], config["outputs"]["posts"]["connector"]), ("approve", nyx.BY_HAND)); self.assertEqual(self.at(kept, "status", "--porcelain"), "")
    def account(self, name="shop"):
        """What `nyx connect account` leaves once the key signed in: the account's settings on a branch of their own."""
        application = run.applications(self.home)[name]; called, files, wrong = service.account_files(application.files, "mastodon", "https://social.example/@shop"); self.assertEqual(wrong, "")
        commit, wrong = service.draft_branch(*application.settled, files, service.ACCOUNT_BRANCH + called, "an account", application.files); self.assertTrue(commit, wrong)
        return called
    def test_an_account_connected_in_a_terminal_is_switched_on_by_the_owner_alone_and_every_post_waits(self):
        self.open(); owner = service.owner(self.home); self.assertEqual(opening.posting(self.home, "shop", owner)["result"], run.REFUSED); called = self.account()
        self.assertIn('action="/market-on"', ui.launch(self.home, "k", "shop"))
        for who in ("", nyx.CHIEF, "sam"): self.assertEqual(opening.posting(self.home, "shop", who)["result"], run.REFUSED); self.assertNotIn(called, run.applications(self.home)["shop"].config.get("outputs", {}))
        with self.named(): done = opening.posting(self.home, "shop", owner)
        self.assertEqual(done["result"], "asked", done); application = run.applications(self.home)["shop"]; config = application.config
        self.assertEqual({one: config["jobs"][one]["mode"] for one in ("marketing", f"{called}-posts", f"{called}-replies")}, dict.fromkeys(("marketing", f"{called}-posts", f"{called}-replies"), "approve"))
        self.assertEqual((config["jobs"]["marketing"]["makes"], opening.account_ready(application)), ([called], ("", ""))); self.assertNotIn('action="/market-on"', ui.launch(self.home, "k", "shop"))
    def test_who_connected_an_account_can_let_what_is_written_to_it_become_work(self):
        self.open(); owner = service.owner(self.home); called = self.account()
        with self.named(): opening.posting(self.home, "shop", owner)
        config = run.applications(self.home)["shop"].config; self.assertEqual(opening.counts(config), {f"{called}-figures"}); self.assertIn("the figures of your accounts", ui.launch(self.home, "k", "shop"))
        for other in ({"personal_data": True}, {"connector": "folder"}, {"location": "https://social.example/@shop"}): self.assertEqual(opening.counts({"sources": {"one": {**config["sources"][f"{called}-figures"], **other}}}), set())
        self.assertEqual(opening.listened(self.home, "shop", f"{called}-mentions", False, owner)["result"], run.REFUSED)
        with self.named(): self.assertEqual(opening.listened(self.home, "shop", f"{called}-mentions", True, owner)["result"], run.DONE)
    def test_what_users_write_becomes_work_only_on_the_owners_word(self):
        self.open(); owner = service.owner(self.home); there = "https://github.com/me/shop/issues"; self.assertIn('action="/listen"', ui.launch(self.home, "k", "shop"))
        for where, leave, who, words in ((there, True, "", "only the owner"), (there, True, nyx.CHIEF, "only the owner"), (there, False, owner, "may leave"), ("my inbox", True, owner, "where your users write")):
            done = opening.listened(self.home, "shop", where, leave, who); self.assertEqual(done["result"], run.REFUSED); self.assertIn(words, done["reason"])
        self.assertNotIn("feedback", run.applications(self.home)["shop"].config["jobs"])
        kept = opening.place(self.home, "shop"); text = (kept / ".nyx/app.toml").read_text(); (kept / ".nyx/app.toml").write_text(text + '\n[sources.letters]\nconnector = "folder"\nlocation = "letters"\n'); newapp.git(kept, "commit", "-qam", "another source")
        done = opening.listened(self.home, "shop", there, True, owner); self.assertEqual(done["result"], run.REFUSED); self.assertIn("letters would leave", done["reason"]); (kept / ".nyx/app.toml").write_text(text); newapp.git(kept, "commit", "-qam", "as before")   # a yes to one is no yes to all
        with self.named(): self.assertEqual(opening.listened(self.home, "shop", there, True, owner)["result"], run.DONE)
        application = run.applications(self.home)["shop"]; config = application.config
        self.assertEqual((config["sources"]["users"]["connector"], config["sources"]["users"]["location"], config["sources"]["users"]["personal_data"]), ("github-issues", "https://api.github.com/repos/me/shop", True))
        self.assertEqual([nyx.risks(config["jobs"][job], config) for job in ("planner", "builder", "triage", "mender")], [{"P"}, {"P"}, {"U", "P"}, {"U", "P"}])   # the owner's own work stays the chief's to decide
        known = {"stop": None, "demoted": {}, "marks": ["P", "U"], "plans": "ask", "effects_today": {}, "chief": True}; plan = {"app": "shop", "job": "triage", "kind": "item", "id": "x", "content": {"title": "Mend it"}}   # as the settings Nyx writes stand, the guard refuses it until a person says yes
        for by, waits in (([], "yes"), ([nyx.CHIEF], "yes"), ([owner], "")): self.assertEqual(guard.decide(plan, config, {**known, "approved_by": by}).waits or "", waits, by)
        self.assertEqual((config["jobs"]["triage"]["reads"], config["jobs"]["mender"]["reads"]), (["feedback", "files", "owner"], ["triage"])); self.assertEqual(config["jobs"]["mender"].get("reviewed_by"), config["jobs"]["builder"].get("reviewed_by"))
        self.assertEqual(nyx.risks(config["jobs"]["feedback"], config), {"U", "P"}); self.assertNotIn('action="/listen"', ui.launch(self.home, "k", "shop"))
        self.assertEqual(opening.listened(self.home, "shop", there, True, owner)["result"], run.REFUSED)
    def test_a_model_on_this_computer_builds_where_there_is_a_chief_and_the_owner_can_choose_another(self):
        self.host.write_text(self.host.read_text().replace('url = "https://example.invalid"\nmodel = "m"\n', 'sealed = true\ncommand = ["a", "{task}"]\nonly_reads = ["-r"]\n') + '[engines.near]\nkind = "model"\nruns = "local"\nurl = "http://127.0.0.1:9"\nmodel = "m"\n'); near = unittest.mock.patch.dict(STAND, near=thinker); near.start(); self.addCleanup(near.stop)
        found = opening.hands(self.home); self.assertEqual((found["plans"], found["chief"], found["builds"], found["spare"], found["others"]), ("thinker", "thinker", "near", "hand", ["hand"]))
        with self.named(): refused = [self.begun(team=team)["app"] for team in ({"builds": "thinkers"}, {"chief": "near"}, {"spare": "thinker"}, {"at_once": "99"}, {"at_once": "0"}, {"at_once": "many"})]; self.assertEqual(refused, [""] * 6); self.assertFalse((self.root / "code").exists() and any((self.home.config / "projects").glob("page*"))); first, second = self.begun(name="first"), self.begun(name="second", team={"builds": "hand", "spare": "nobody", "at_once": "2"})
        grants = tomllib.loads(self.host.read_text())["applications"]; self.assertEqual((first["app"], second["app"]), ("first", "second")); self.assertEqual((grants["first"]["engines"], grants["first"]["spare"]), ({"builder": "near"}, {"builder": "hand"})); self.assertEqual((grants["second"]["engines"], grants["second"].get("spare"), grants["second"]["at_once"]), ({"builder": "hand"}, None, 2))
        told = lambda one: staff.told(self.home.host(), run.applications(self.home)[one].config, "planner"); self.assertIn("A spec is at most 6000 characters", told("first")); self.assertIn("Hand, a stronger coding agent", told("first")); self.assertNotIn("A spec is at most", told("second")); self.assertIn("Up to 2 tasks", told("second"))
    def test_the_chief_is_another_program_than_the_planner_where_there_is_one(self):
        entry = lambda command: f'kind = "model"\nruns = "outside"\nmonthly_cap = "unlimited"\nstrong = true\nsealed = true\ncommand = ["{command}", "{{task}}"]\nonly_reads = ["-r"]\n'
        self.host.write_text(self.host.read_text().split("[engines.thinker]")[0] + "[engines.one]\n" + entry("a")); self.assertEqual(nyx.host_problems(tomllib.loads(self.host.read_text())), [])
        ready = unittest.mock.patch.object(engines, "available", lambda host, home=None, **more: dict.fromkeys(host["engines"])); ready.start(); self.addCleanup(ready.stop)
        found = opening.hands(self.home); self.assertEqual((found["plans"], found["chief"], found["second"]), ("one", "one", False)); self.host.write_text(self.host.read_text() + "[engines.two]\n" + entry("b")); found = opening.hands(self.home); self.assertEqual((found["plans"], found["chief"], found["second"]), ("one", "two", True))
    def nothing_left(self):
        self.assertEqual(self.listed(), ""); self.assertFalse((self.home.config / "projects" / "shop").exists()); self.assertNotIn("applications", tomllib.loads(self.host.read_text()))

    def test_the_tests_are_found_in_its_files_and_an_earlier_nyx_goes_first(self):
        for name, files, wanted in (("a", {"package.json": '{"scripts": {"test": "x"}}'}, ["npm test"]), ("b", {"package.json": '{"scripts": {"test": "echo \\"Error: no test specified\\""}}'}, []),
                                    ("c", {"package.json": "[1"}, []), ("d", {"Cargo.toml": ""}, ["cargo test"]), ("e", {"Makefile": "test: all\n"}, ["make test"]), ("f", {"Makefile": "test := 1\n"}, []),
                                    ("g", {"pyproject.toml": "[tool.pytest.ini_options]\n"}, ["python3 -m pytest"]), ("h", {"x": ""}, []),
                                    ("i", {"go.mod": "", ".nyx/app.toml": '[build]\nprepare = ["make"]\n[tests]\non_commit = ["ctest"]\n'}, ["make", "ctest"]), ("j", {"go.mod": "", ".nyx/app.toml": "tests = 3\n"}, ["go test ./..."])):
            self.assertEqual(opening.look(self.home, self.project(name, files))["tests"], wanted, name)

    def test_it_is_opened_and_nothing_is_written_into_the_project(self):
        before = self.at(self.shop, "log", "--all", "--format=%H"), sorted(self.shop.iterdir())
        done = self.open(market=True, posts="https://x.com/name")
        self.assertEqual((done["app"], done["lines"], [job for job, _ in done["asks"]]), ("shop", [], ["planner", "marketing"]))
        self.assertEqual((self.at(self.shop, "log", "--all", "--format=%H"), sorted(self.shop.iterdir())), before)
        config = run.applications(self.home)["shop"].config
        self.assertEqual((config["tests"]["on_commit"], config["outputs"]["posts"]["connector"], config["jobs"]["marketing"]["mode"]), (["sh test.sh"], nyx.BY_HAND, "approve"))
        self.assertEqual(tomllib.loads(self.host.read_text())["applications"]["shop"], {"plans": "ask", "tests": "open"} | ({"at_once": staff.together()} if staff.together() > 1 else {}))   # and no pull requests at a code host nobody chose
        self.assertEqual(nyx.problems(self.shop, kept=self.home.config / "projects" / "shop"), [])
        self.assertIn(GOAL, (self.home.config / "projects" / "shop" / ".nyx" / "notes.md").read_text())
        self.assertIn("open already", opening.look(self.home, self.shop)["why"])

    def test_what_is_refused_leaves_nothing_behind(self):
        for more, why in (({"leave": False}, "have not said that it may"), ({"github": True}, "names no repository at GitHub"), ({"posts": "https://x.com/name"}, "https address"), ({"market": True, "posts": "x.com"}, "https address"),
                          ({"tests": ["a\x07"]}, "the tests are"), ({"tests": ["a"] * 9}, "the tests are")):
            done = self.open(**more); self.assertEqual(done["app"], "", more); self.assertIn(why, done["lines"][0]); self.nothing_left()
        for goal in ("", "  ", "x" * 2001, "a\x1bb"):
            self.assertIn("in some words", opening.opened(self.home, self.shop, goal, leave=True)["lines"][0]); self.nothing_left()
        with unittest.mock.patch.object(opening.ops, "add", return_value=(None, ["not this one"])):
            self.assertEqual(self.open()["lines"], ["not this one"]); self.nothing_left()
        (self.home.config / "STOP").write_text(""); self.assertIn("stopped", self.open()["lines"][0]); self.nothing_left()

    def test_words_as_they_are_pasted_are_a_goal(self):
        goal = "One:\ta\u00a0filter \U0001F468\u200d\U0001F469\nTwo"; done = opening.opened(self.home, self.shop, goal, leave=True); self.assertEqual(done["app"], "shop", done["lines"])

    def test_every_engine_that_may_read_the_code_elsewhere_is_named(self):
        with self.host.open("a") as host: host.write('[engines.second]\nkind = "model"\nruns = "outside"\nmonthly_cap = 5\nstrong = true\nurl = "https://second.invalid"\nmodel = "m"\n')
        with unittest.mock.patch.dict(STAND, second=thinker): self.assertEqual(opening.hands(self.home)["outside"], ["thinker", "hand", "second"]); self.assertIn("second", self.open(leave=False)["lines"][0])

    def test_a_project_is_asked_its_goal_though_the_review_rule_could_not_be_written(self):
        self.at(self.shop, "remote", "add", "origin", "https://github.com/someone/shop.git")
        with unittest.mock.patch.object(opening.codehost, "reviewed", return_value=False), unittest.mock.patch.object(opening.codehost, "token_of", return_value="t"), \
                unittest.mock.patch.object(connect, "renewed", side_effect=lambda home, change, real=connect.renewed: real(home, change) if "review_rule" not in change.__code__.co_consts else (_ for _ in ()).throw(service.state.Busy())):
            done = self.open(github=True)
        self.assertEqual(done["app"], "shop", done); self.assertTrue(done["ask"]); self.assertIn("could not be written down", done["lines"][0])

    def test_an_engine_without_a_limit_is_asked_for_a_survey(self):
        st = self.home.state(); self.addCleanup(st.db.close)
        far = unittest.mock.Mock(spec=["ask"], ask=lambda *given, **more: "read")
        engine, name = service.surveyor(st, "shop", None, self.home.host(), {"thinker": far}, "thinker"); self.assertEqual((engine.ask("system", "words"), name), ("read", "thinker"))

    def test_an_earlier_table_of_the_owners_never_lets_a_plan_be_built_without_a_yes(self):
        table = '\n[applications.shop]\ntests = "open"\n'; self.host.write_text(self.host.read_text() + table); done = self.open()
        self.assertEqual(done["app"], ""); self.assertIn('plans = "ask"', done["lines"][0]); self.assertEqual(self.listed(), ""); self.assertFalse((self.home.config / "projects" / "shop").exists()); self.assertIn(table, self.host.read_text())
        self.host.write_text(self.host.read_text() + 'plans = "ask"\n'); self.assertEqual(self.open()["app"], "shop")

    def test_an_opening_that_fails_late_leaves_an_earlier_table_as_it_stands(self):
        opening.granted(self.home, "shop", ["sh test.sh"], "", False); before = self.host.read_text()
        for fails in ({"return_value": (None, ["not this one"])}, {"side_effect": OSError}):
            for _ in range(2):   # and done twice
                with unittest.mock.patch.object(opening.ops, "add", **fails): self.assertEqual(self.open()["app"], "")
                self.assertEqual(self.host.read_text(), before); self.assertEqual(self.listed(), ""); self.assertFalse((self.home.config / "projects" / "shop").exists())

    def test_an_opening_whose_table_could_not_be_written_is_refused_and_leaves_nothing(self):
        before = self.host.read_text()
        for error, why in ((service.state.Busy("held"), "nothing was opened: Busy"), (connect.Refused("host.toml can't be read"), "nothing was opened: host.toml can't be read")):
            with unittest.mock.patch.object(connect, "renewed", side_effect=error): done = self.open()
            self.assertEqual((done["app"], done["lines"]), ("", [why])); self.assertEqual(self.host.read_text(), before); self.nothing_left()

    def test_a_project_with_a_usable_nyx_of_its_own_keeps_its_rules(self):
        files, _ = opening.files_of(opening.look(self.home, self.shop), "the-owner", GOAL, [], True, True, False, False, "")
        for path, data in files.items():
            there = self.shop / ".nyx" / path; there.parent.mkdir(parents=True, exist_ok=True); there.write_bytes(data)
        self.at(self.shop, "add", "-A"); self.at(self.shop, "-c", "user.name=a", "-c", "user.email=a@localhost", "commit", "-qm", "its own")
        self.assertIn("nyx add", self.open()["lines"][0]); self.nothing_left()

    def test_a_clone_is_told_by_its_main_branchs_own_name(self):
        clone = self.root / "code" / "cloned"; subprocess.run(["git", "clone", "-q", str(self.shop), str(clone)], check=True, capture_output=True)
        self.assertEqual((opening.look(self.home, clone)["branch"], opening.look(self.home, clone)["tests"]), ("main", ["sh test.sh"]))

    def test_what_is_no_project_is_said_with_what_to_do(self):
        bare = self.root / "code" / "bare"; bare.mkdir(); self.assertIn("git init", opening.look(self.home, bare)["why"])
        self.at(bare, "init", "-q", "-b", "main"); self.assertIn("one commit at least", opening.look(self.home, bare)["why"])
        self.assertIn("is not a folder", opening.look(self.home, self.root / "nowhere")["why"])

    def test_without_an_engine_outside_nothing_may_leave(self):
        self.host.write_text(self.host.read_text().replace('runs = "outside"\nmonthly_cap = "unlimited"\nstrong = true\nurl = "https://example.invalid"', 'runs = "local"\nurl = "http://127.0.0.1:1"').replace('runs = "outside"\nmonthly_cap = "unlimited"\ncommand', 'runs = "local"\ncommand'))
        done = self.open(leave=False); self.assertEqual(done["app"], "shop", done)
        config = run.applications(self.home)["shop"].config
        self.assertNotIn("data", config); self.assertNotIn("critic", config["jobs"]); self.assertFalse(config["jobs"]["planner"].get("strong", False))   # a model that is not called strong plans where there is no other

    def test_from_the_page_to_a_change_and_nothing_is_built_before_the_yes(self):
        body = self.added(chosen=str(self.shop)); self.assertIn("What do you want to achieve?", body); self.assertIn("sh test.sh", body)
        form = {"folder": str(self.shop), "goal": GOAL, "tests": "sh test.sh"}
        status, _, where = self.ask("POST", "/open", {"token": self.token(), **form}); self.assertEqual((status, where), (303, "/?view=add"))
        self.assertIn(GOAL, self.seen("/?view=add")); self.nothing_left()   # the words are there to send again
        status, _, where = self.ask("POST", "/open", {"token": self.token(), **form, "leave": "yes"}); self.assertEqual(status, 303); self.assertIn("ask=", where)
        body = self.until(where, "Approve and start"); self.assertIn("ready for you", body)
        run.cycle(self.home, STAND, app="shop"); self.assertEqual(self.at(self.shop, "branch", "--list", "nyx/*"), "")
        plans = re.search(r'name="plans" value="([^"]+)"', body)[1]; asked = urllib.parse.parse_qs(urllib.parse.urlsplit(where).query)["ask"][0]
        changed = " ".join(one.partition(":")[0] + ":" + "0" * 64 for one in plans.split())   # a content that nobody was shown gets no yes
        _, _, back = self.ask("POST", "/approve-all", {"token": self.token(), "only": "shop", "about": asked, "plans": changed}); self.assertIn("0+of+2+approved", back)
        _, _, back = self.ask("POST", "/approve-all", {"token": self.token(), "only": "shop", "about": asked, "plans": plans}); self.assertIn("2+of+2+approved", back)
        self.until(where, "Review this change"); self.assertIn("nyx/builder-", self.at(self.shop, "branch", "--list", "nyx/*"))
    def test_one_yes_takes_the_plans_of_one_asking_and_nothing_else_and_changes_asked_for_replace_only_them(self):
        _, _, where = self.ask("POST", "/open", {"token": self.token(), "folder": str(self.shop), "goal": GOAL, "tests": "sh test.sh", "leave": "yes"}) if self.added(chosen=str(self.shop)) else None
        body = self.until(where, "Approve and start"); asked = urllib.parse.parse_qs(urllib.parse.urlsplit(where).query)["ask"][0]; plans = re.search(r'name="plans" value="([^"]+)"', body)[1]
        st = self.home.state(); content = {"text": "a post"}
        for id, kind in (("a-post", "posts"), ("another-plan", "item")): st.add_item(id, "shop", "planner", kind, content, ()); st.set_item(id, run.WAITING, "kept by the test")
        prints = {id: service.shown(st.item(id))["fingerprint"] for id in ("a-post", "another-plan")}; st.db.close()
        status = lambda id: service.item(self.home, id)["status"]; token = self.token(); send = lambda path, **form: self.ask("POST", path, {"token": token, "only": "shop", "about": asked, **form})[2]
        for id, fingerprint in prints.items(): self.assertIn("0+of+1+approved", send("/approve-all", plans=f"{id}:{fingerprint}")); self.assertEqual(status(id), run.WAITING)   # with its right content too
        self.assertIn("0+of+2+approved", send("/approve-all", plans=plans, about="nothing"))
        ids = [one.partition(":")[0] for one in plans.split()]; everything = " ".join([plans, *(f"{id}:{fingerprint}" for id, fingerprint in prints.items())])
        for refused in ({"text": " "}, {"text": "smaller", "about": "nothing"}): self.assertIn("Nothing+was+changed", send("/replan", plans=everything, **refused)); self.assertEqual([status(id) for id in ids], [run.WAITING] * 2)
        self.assertEqual(self.ask("POST", "/replan", {"only": "shop", "about": asked, "plans": plans, "text": "smaller"})[0], 403)   # not without the page's token
        with unittest.mock.patch.object(service, "ask", return_value={"result": "refused", "reason": "it is stopped"}): self.assertIn("refused", send("/replan", plans=everything, text="smaller")); self.assertEqual([status(id) for id in ids], [run.WAITING] * 2)
        anew = send("/replan", plans=everything, text="smaller"); self.assertNotIn(asked, anew)
        self.assertEqual([status(id) for id in ids], ["rejected"] * 2); self.assertEqual([status(id) for id in prints], [run.WAITING] * 2)
        self.assertTrue([one for one in service.asks(self.home, app="shop") if GOAL in one["text"] and "smaller" in one["text"]]); self.until(anew, "Approve and start")
    def planned(self):
        """The project opened at the page, its plan of two tasks waiting: (where it is, its page, its asking)."""
        self.added(chosen=str(self.shop))
        _, _, where = self.ask("POST", "/open", {"token": self.token(), "folder": str(self.shop), "goal": GOAL, "tests": "sh test.sh", "leave": "yes"})
        return where, self.until(where, "Approve and start"), urllib.parse.parse_qs(urllib.parse.urlsplit(where).query)["ask"][0]

    def test_a_plan_is_answered_from_the_home_where_no_application_was_chosen(self):
        _, _, asked = self.planned()
        form = lambda path: dict(re.findall(r'name="(\w+)" value="([^"]*)"', re.search(rf'<form[^>]*action="{path}">.*?</form>', self.seen("/"))[0]))
        self.assertNotIn("only", form("/approve-all"))
        status, _, where = self.ask("POST", "/replan", {**form("/replan"), "text": "smaller"}); self.assertEqual(status, 303); self.assertIn("only=shop", where); self.until(where, "Approve and start")
        status, _, where = self.ask("POST", "/approve-all", form("/approve-all")); self.assertEqual(status, 303); self.assertIn("2+of+2+approved", where)
        self.assertIn("0+of+1+approved", self.ask("POST", "/approve-all", {"token": self.token(), "about": "nothing", "plans": "a:b"})[2])

    def test_what_else_waits_is_shown_beside_a_plan(self):
        where, _, asked = self.planned(); st = self.home.state()
        plan = service.asks(self.home, app="shop")[0]["items"][0]["id"]
        st.add_item("a-change", "shop", "builder", "pull-request", {"title": "A change", "for": plan, "branch": "nyx/x"}, ()); st.set_item("a-change", run.WAITING, "kept by the test"); st.db.close()
        middle = self.seen(where).partition("<article>")[2]; self.assertIn("Approve and start", middle); self.assertIn("item=a-change", middle)

    def test_a_plan_is_not_asked_anew_while_the_earlier_one_cannot_be_turned_down(self):
        _, body, asked = self.planned(); plans = re.search(r'name="plans" value="([^"]+)"', body)[1]; token = self.token()
        with service.state.lock(self.home.data):
            _, _, where = self.ask("POST", "/replan", {"token": token, "only": "shop", "about": asked, "plans": plans, "text": "smaller"})
        self.assertIn("held", where); self.assertEqual(len(service.asks(self.home, app="shop")), 1)

    def test_the_words_for_a_new_plan_have_the_room_the_asking_leaves(self):
        item = {"id": "a", "kind": "item", "made": 1, "fingerprint": "f", "content": {"title": "T", "why": "w" * 400}, "need": {"yours": True, "note": "", "options": [{"label": service.APPROVE}]}}
        both = [item, {**item, "id": "b"}]; drawn = lambda size: ui.all_of("t", ui.Piece("", "needs", 0, "", "", "", {}, {"id": "x", "text": "g" * size}, tuple(both)), both)
        self.assertIn('maxlength="1000"', drawn(20)); self.assertIn(f'maxlength="{100 - len(ui.ANEW)}"', drawn(service.ASKED - 100)); self.assertNotIn("/replan", drawn(service.ASKED))
        self.assertIn("w" * 400, drawn(20))   # a yes is to all of it

    def test_who_says_yes_is_told_before_a_project_is_opened_and_can_be_the_owner(self):
        does = opening.hands(self.home) | {"chief": "wise"}; host = lambda: (self.home.config / "host.toml").read_text()
        with unittest.mock.patch.object(opening, "hands", return_value=does): body = ui.project_step(self.home, "t", ui.Doing(folder=str(self.shop)))
        self.assertIn("A chief agent approves the plan and merges what passes into", body); self.assertIn('name="mine"', body)
        before = host(); opening.granted(self.home, "one", ["true"], "wise", False, True); self.assertIn('approval = "owner"', host()); opening.ungranted(self.home, "one"); self.assertEqual(host().strip(), before.strip())
        opening.granted(self.home, "one", ["true"], "wise", False); self.assertNotIn("approval", host())

    def test_a_task_that_was_not_taken_stays_a_task(self):
        self.planned(); token = self.token()
        with unittest.mock.patch.object(service, "ask", return_value={"result": "refused", "reason": "not now"}):
            _, body, _ = self.ask("POST", "/chief-ask", {"token": token, "only": "shop", "to": "planner", "text": "a filter", "once": "1"})
        self.assertIn("not now", body); self.assertIn("a filter", body); self.assertIn('name="to" value="planner"', body)

    def until(self, where, words):
        end = time.monotonic() + 20
        while words not in (body := self.seen(where)):
            self.assertLess(time.monotonic(), end, f"{words!r} never came"); time.sleep(0.05)
        return body

    def test_only_the_project_chosen_here_is_opened_and_nothing_above_home_is_shown(self):
        self.ask("POST", "/open", {"token": self.token(), "folder": str(self.shop), "goal": GOAL, "leave": "yes"}); self.assertIn("choose it again", self.seen("/?view=add")); self.nothing_left()
        self.assertIn("shop", self.seen("/?view=add&in=" + urllib.parse.quote(str(self.root / "code"))))
        self.assertNotIn("passwd", self.seen("/?view=add&in=/etc")); self.assertNotIn("↑ up", self.seen("/?view=add&in=/etc"))

    def test_in_a_terminal_what_is_not_known_is_asked(self):
        asked, answers = [], iter(["", "y", "n"])
        done = opening.questions(self.home, str(self.shop), GOAL, lambda words: asked.append(words) or next(answers), say=lambda line: None)
        self.assertEqual(done["app"], "shop"); self.assertIn("sh test.sh", asked[0]); self.assertIn("thinker and hand", asked[1])

    def test_a_question_left_opens_nothing_and_says_so(self):
        def command(*answers, goal=(GOAL,)):
            said = io.StringIO()
            with contextlib.redirect_stdout(said), unittest.mock.patch.object(sys, "stdin", unittest.mock.Mock(isatty=lambda: True)), unittest.mock.patch("builtins.input", side_effect=answers) as asked:
                code = nyx.command(self.home, "open", [str(self.shop), *goal], run, service)
            return code, said.getvalue(), asked.call_count
        apps = self.home.config / "apps"; listed = lambda: apps.read_text() if apps.exists() else None; before = listed()
        for left in (EOFError, KeyboardInterrupt):
            for goal, answers in (((), ()), ((GOAL,), ()), ((GOAL,), ("",)), ((GOAL,), ("", "y")), ((GOAL,), ("", "y", "y"))):
                with self.subTest(left=left.__name__, goal=goal, answers=answers):
                    code, said, asked = command(*answers, left, goal=goal)
                    self.assertEqual((code, asked), (nyx.CODES["refused"], len(answers) + 1)); self.assertIn("left as it was; nothing was opened", said)
                    self.assertFalse(opening.place(self.home, "shop").exists()); self.assertEqual(listed(), before); self.assertEqual(service.asks(self.home), [])
        with unittest.mock.patch.object(opening, "opened", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):   # in the middle of opening, where something may be kept
            command("", "y", "n")
        with unittest.mock.patch.object(run, "cycle", return_value=[]): code, said, _ = command("", "y", "n")   # done again, to the end
        self.assertEqual(code, 0); self.assertIn("shop is open", said); self.assertTrue(opening.place(self.home, "shop").exists())


for name in [name for name in vars(test_first_steps.Steps) if name.startswith("test_")]:
    setattr(Opening, name, None)   # its set-up, without its tests


class Unlimited(unittest.TestCase):
    def test_the_owners_word_lifts_the_cap_and_silence_does_not(self):
        self.assertEqual([nyx.cap_of(one) for one in ({"monthly_cap": "unlimited"}, {"monthly_cap": 3}, {})], [float("inf"), 3, 0])
        host = lambda cap: {"owner": "a", "engines": {"far": {"kind": "coding", "runs": "outside", "command": ["true"], **cap}}}
        self.assertEqual(nyx.host_problems(host({"monthly_cap": "unlimited"})), []); self.assertTrue(nyx.host_problems(host({"monthly_cap": "endless"})))
        for name, setting in connect.KNOWN.items():   # one that is paid for by the asking keeps a number
            self.assertEqual(setting.get("monthly_cap"), 200 if "key" in setting else "unlimited" if setting["runs"] == "outside" else None, name)


if __name__ == "__main__":
    unittest.main()
