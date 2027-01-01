# SPDX-License-Identifier: AGPL-3.0-only
"""The first steps at the page of a computer with no application: the owner's name, an installed coding agent and a project, set with buttons."""
import html, http.client, os, pathlib, re, shutil, subprocess, sys, tempfile, threading, time, tomllib, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, desktop, engines, keys, nyx, ops, service, state, ui
import test_draft, test_path, test_survey

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests

VIEWS = ("/", "/?view=work", "/?view=pipeline", "/?view=system", "/?view=agents", "/?view=changes")


def installed(there=True):
    """Every program is on this computer, or none is."""
    return unittest.mock.patch.object(connect.shutil, "which", lambda name, *rest, **more: "/bin/" + name if there else None)


class Steps(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        away = unittest.mock.patch.dict(os.environ, HOME=str(self.root)); away.start(); self.addCleanup(away.stop)   # the real home folder is never looked through
        none = unittest.mock.patch("connect.models_here", return_value=[]); none.start(); self.addCleanup(none.stop)   # nor is a model that happens to run on this computer
        (self.home.config / "apps").write_text(""); self.host = self.home.config / "host.toml"
        self.server = ui.server(self.home, 0); self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); Fixture.tearDown(self)
    def ask(self, method, path, form=None, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, urllib.parse.urlencode(form) if form else None, {"Host": host or f"127.0.0.1:{self.port}", "Cookie": f"nyx-{self.port}={self.server.door}", "Content-Type": "application/x-www-form-urlencoded"})
        answer = conn.getresponse(); body = answer.read().decode(); conn.close()
        return answer.status, body, answer.getheader("Location") or ""
    def token(self): return re.search(r'name="token" value="([^"]+)"', self.ask("GET", "/")[1]).group(1)
    def press(self, path, **form):
        status, _, where = self.ask("POST", path, {"token": self.token(), **form}); self.assertEqual((status, where), (303, "/"))
    def seen(self, path="/"):
        status, body, _ = self.ask("GET", path); self.assertEqual(status, 200)
        return html.unescape(body)
    def settled(self, path="/"):
        """The page once no work is under way."""
        until = time.monotonic() + 5
        while "Working:" in (body := self.seen(path)):
            self.assertLess(time.monotonic(), until, "the work did not end"); time.sleep(0.02)
        return body
    def add(self, **form):
        """Press a button of the project's form."""
        status, _, where = self.ask("POST", "/add", {"token": self.token(), **form}); self.assertEqual((status, where), (303, "/?view=add"))
    def added(self, **form):
        self.add(**form); return self.settled("/?view=add")
    def listed(self): return (self.home.config / "apps").read_text()
    def trial(self, wrong=""):
        """Press the button of claude-code with a stand-in for its program that waits: (what the page says meanwhile, and afterwards)."""
        go = threading.Event(); self.addCleanup(go.set)
        def coding(setting, trial=None):
            def engine(app, job, task, inputs, folder):
                go.wait(5)
                if wrong: raise engines.Failed(wrong)
                (folder / "ok.txt").write_text("ok")
            return engine
        with installed(), unittest.mock.patch.object(engines, "coding", coding), unittest.mock.patch.object(engines, "spoken", lambda setting, data: unittest.mock.Mock(once=lambda *asked: '{"ok": true}')):
            self.press("/begin-engine", engine="claude-code"); meanwhile = self.seen(); go.set()
            return meanwhile, self.settled()

    def test_the_owners_name_is_written_once_and_only_when_it_is_one(self):
        self.host.unlink(); body = self.seen()
        self.assertIn('name="owner"', body); self.assertNotIn('action="/begin-engine"', body); self.assertNotIn("✓", body)
        for wrong in ("a b", "", "sk-" + "a" * 60):
            self.press("/begin-name", owner=wrong); self.assertFalse(self.host.exists(), wrong); self.assertIn("not an account's name", self.seen())
        self.press("/begin-name", owner="me")
        self.assertEqual(tomllib.loads(self.host.read_text())["owner"], "me")
        body = self.seen(); self.assertIn("✓ Your name", body); self.assertIn('<li class="open" aria-current=step><b>A coding agent</b>', body); self.assertNotIn('name="owner"', body)
        kept = self.host.read_bytes(); self.press("/begin-name", owner="another"); self.assertEqual(self.host.read_bytes(), kept); self.assertIn("nothing was changed", self.seen())

    def test_settings_that_cant_be_read_are_said_and_never_written_over(self):
        self.host.write_text('owner = "me'); kept = self.host.read_bytes()
        body = self.seen(); self.assertRegex(body, r'<p class="stopped">[^<]*host\.toml can\'t be read: '); self.assertNotIn('name="owner"', body)
        self.press("/begin-name", owner="me"); self.assertEqual(self.host.read_bytes(), kept)

    def test_only_a_coding_agent_that_is_installed_has_a_button(self):
        with installed(): body = self.seen()
        for name in ("claude-code", "grok-build"): self.assertIn(f'aria-label="Connect {name}">Connect</button>', body)
        with installed(False): body = self.seen()
        self.assertNotIn('action="/begin-engine"', body); self.assertIn("install Claude Code", body)
    def test_a_model_that_runs_on_this_computer_has_a_button_too(self):
        with installed(False), unittest.mock.patch("connect.models_here", return_value=["hearth"]): body = self.seen()
        self.assertIn('aria-label="Connect hearth">Connect</button>', body)

    def test_an_agent_is_connected_only_when_it_did_its_try(self):
        meanwhile, after = self.trial("it is not signed in")
        self.assertIn("Working:", meanwhile); self.assertIn('http-equiv="refresh" content="5"', meanwhile)
        self.assertNotIn("<form", re.search(r'<section class="begin"[^>]*>.*?</section>', meanwhile, re.S).group())
        self.assertIn("it is not signed in", after); self.assertIn("Nothing was changed", after); self.assertIn('class="said failed"', after); self.assertNotIn('http-equiv="refresh"', after)
        self.assertNotIn("claude-code", self.host.read_text())
        self.trial(); self.assertIn("claude-code", tomllib.loads(self.host.read_text())["engines"])
        with installed(): body = self.seen()
        self.assertIn("✓ A coding agent", body); self.assertIn('<li class="open" aria-current=step><b>A project</b>', body)

    def test_what_was_written_to_the_settings_during_a_try_stays(self):
        def tried(home, setting, value=None):   # meanwhile a terminal connects another engine, and names a watcher
            self.host.write_text(self.host.read_text() + connect.table("other", {"kind": "model", "runs": "local", "url": "http://127.0.0.1:1", "model": "m"}))
            return ""
        with installed(): connect.engine(self.home, "claude-code", say=lambda line: None, tried=tried)
        self.assertEqual(set(tomllib.loads(self.host.read_text())["engines"]) & {"claude-code", "other"}, {"claude-code", "other"})
        def beat(home):
            self.host.write_text(self.host.read_text() + "# a note of the owner's\n")
        connect.watcher(self.home, "https://watch.example.com/x", beat)
        self.assertIn("# a note of the owner's", self.host.read_text()); self.assertEqual(tomllib.loads(self.host.read_text())["heartbeat"], "https://watch.example.com/x")

    def test_a_failure_is_no_longer_said_once_the_step_is_done(self):
        _, after = self.trial("it is not signed in"); self.assertIn("it is not signed in", after)
        with installed():
            for name in ("claude-code", "claude-code-strong"): connect.engine(self.home, name, say=lambda line: None, tried=lambda *asked: "")   # put right in a terminal
            body = self.seen()
            self.assertIn("✓ A coding agent", body); self.assertNotIn("it is not signed in", body); self.assertNotIn('class="said failed"', body)
        self.server.beside.tell("engine", True, "claude-code did it")
        with installed(False): self.assertNotIn("claude-code did it", self.seen())   # its program is gone: the step is open again

    def test_a_name_that_could_not_be_written_whole_can_be_given_again(self):
        self.host.unlink(); write = pathlib.Path.write_text
        def full(path, text, *rest, **more):
            if "host" in path.name:
                write(path, text[:20], *rest, **more); raise OSError(28, "No space left on device")
            return write(path, text, *rest, **more)
        token = self.token()
        with unittest.mock.patch.object(pathlib.Path, "write_text", full):
            self.ask("POST", "/begin-name", {"token": token, "owner": "me"})
        body = self.seen(); self.assertIn("No space left on device", body); self.assertIn('name="owner"', body)
        self.assertEqual([path.name for path in self.home.config.iterdir() if "host" in path.name], [])
        self.press("/begin-name", owner="me"); self.assertEqual(tomllib.loads(self.host.read_text())["owner"], "me")

    def test_during_a_try_only_the_page_of_the_steps_reloads(self):
        go = threading.Event(); self.addCleanup(go.set)
        self.server.beside.start("engine", "a try", lambda: (go.wait(5), (True, []))[1])
        for view in VIEWS:
            (self.assertIn if view in ("/", "/?view=work") else self.assertNotIn)('http-equiv="refresh"', self.seen(view), view)
        self.assertNotIn('http-equiv="refresh"', self.seen("/?item=gone"))

    def test_the_end_of_the_page_ends_the_try_and_what_it_left(self):
        self.addCleanup(engines.OVER.clear); there = threading.Event(); seen = []
        def coding(setting, trial=None):
            def engine(app, job, task, inputs, folder):
                process = engines.started(["sleep", "60"]); seen.append(process); there.set()
                if process.wait(): raise engines.Failed("it was ended")
            return engine
        with installed(), unittest.mock.patch.object(engines, "coding", coding):
            for ends in ("nyx ui", "nyx desktop"):
                engines.OVER.clear(); there.clear()
                def press(server):
                    self.server, self.port = server, server.server_address[1]; self.press("/begin-engine", engine="claude-code"); self.assertTrue(there.wait(5))
                with self.subTest(ends=ends):
                    if ends == "nyx desktop":
                        real, made = ui.server, []
                        with unittest.mock.patch.object(ui, "server", lambda *asked, **more: made.append(real(*asked, **more)) or made[-1]):
                            desktop.run(self.home, 0, loop=False, show=lambda *asked, **more: press(made[-1]))
                    else:
                        real = ui.server(self.home, 0); serve = real.serve_forever
                        def interrupted():
                            threading.Thread(target=serve, kwargs={"poll_interval": 0.01}, daemon=True).start(); press(real); raise KeyboardInterrupt
                        real.serve_forever = interrupted
                        with unittest.mock.patch.object(ui, "server", lambda *asked: real), unittest.mock.patch("builtins.print"):
                            self.assertEqual(nyx.command(self.home, "ui", [], None, None), 0)
                        real.shutdown(); real.server_close()
                    self.assertIsNotNone(seen[-1].poll(), "the agent is still at work")
                    self.assertEqual(list(self.home.data.glob("trial.*")), [])

    def test_a_model_with_a_key_is_refused_and_under_a_stop_nothing_is_started(self):
        with installed(), unittest.mock.patch.object(connect, "engine", side_effect=AssertionError("it was started")) as started:
            self.press("/begin-engine", engine="claude", key="the-key")
            body = self.seen(); self.assertIn("Only a coding agent or a model that is on this computer", body); self.assertNotIn("the-key", body); self.assertEqual(keys.held(self.home, "engines"), [])
            token = self.token(); self.home.stop_file.write_text("")
            self.assertEqual(self.ask("POST", "/begin-engine", {"token": token, "engine": "claude-code"})[0], 303)
            body = self.seen(); self.assertIn('<div class="said failed"><p>stopped: ', body); self.assertNotIn("Working:", body)
            started.assert_not_called()

    def test_neither_path_is_taken_without_the_pages_token_or_under_another_name(self):
        self.host.unlink(); token = self.token()
        with installed(), unittest.mock.patch.object(connect, "engine", side_effect=AssertionError("it was started")) as started:
            for path, form in (("/begin-name", {"owner": "me"}), ("/begin-engine", {"engine": "claude-code"})):
                self.assertEqual(self.ask("POST", path, form)[0], 403)
                self.assertEqual(self.ask("POST", path, {**form, "token": "guess"})[0], 403)
                self.assertEqual(self.ask("POST", path, {**form, "token": token}, host="evil.example.com")[0], 403)
            started.assert_not_called()
        self.assertFalse(self.host.exists())

    def test_no_view_takes_a_key_and_nothing_reloads_under_what_is_typed(self):
        def fields():
            for view in VIEWS:
                body = self.seen(view)
                self.assertNotIn('type="password"', body, view); self.assertNotIn("<textarea", body, view); self.assertNotIn('http-equiv="refresh"', body, view)
                yield re.findall(r'name="([^"]+)"', " ".join(re.findall(r'<input type="text"[^>]*>', body)))
        self.assertEqual(list(fields()), [[]] * len(VIEWS))   # the name is there already
        with unittest.mock.patch.object(ui, "connected", return_value=["plain"]): self.assertEqual(list(fields()), [["project"]] * len(VIEWS))
        self.host.unlink(); self.assertEqual(list(fields()), [["owner"]] * len(VIEWS))

    def test_a_project_is_added_with_one_press_and_the_form_stays_behind_a_link(self):
        with unittest.mock.patch.object(ui, "connected", return_value=["plain"]): body = self.seen()
        self.assertIn('name="project"', body); self.assertIn(f'<button class="pick" name="chosen" value="{self.app}" formnovalidate><b>example</b><small>~/example</small></button>', body)
        self.assertLess(body.index(">Open</button>"), body.index('class="pick"'))   # Enter presses the first button of a form
        self.assertIn("example is open.", self.added(chosen=str(self.app))); self.assertEqual(self.listed(), f"{self.app}\n")
        for view in VIEWS: self.assertNotIn("How to begin", self.seen(view), view)
        with unittest.mock.patch.object(ops, "checkouts_near", side_effect=AssertionError("the home folder was looked through")): self.seen(); body = self.seen("/?view=applications")
        self.assertIn('href="/?view=add"', body); self.assertNotIn('action="/add"', body)
        body = self.seen("/?view=add"); self.assertIn('action="/add"', body); self.assertNotIn('class="pick"', body)   # the only one here is listed

    def test_a_project_that_cant_be_added_is_said_with_its_cause_and_nothing_is_listed(self):
        bare = self.bare(); self.assertNotIn("said failed", self.added(project=str(bare))); left_open = ("", "a" * 301)   # a press that names no project leaves the step of the one before open
        for listed in ("", f"{self.app}\n"):   # at the first steps, and at the list of applications
            (self.home.config / "apps").write_text(listed)
            for words, cause in (("/no/where", "/no/where is not a folder on this computer"), ("~nobodyx/x", "~nobodyx/x is not a folder on this computer"), ("word", "is not a repository"),
                                 ("", "No project was named"), ("a" * 301, "No project was named")):
                with self.subTest(listed=listed, words=words):
                    if words in left_open: self.added(project=str(bare))
                    body = self.added(project=words); self.assertIn(cause, body); self.assertIn('class="said failed"', body)
                    (self.assertIn if words in left_open else self.assertNotIn)("<pre>cp -r", body); self.assertEqual(self.listed(), listed)
        (self.home.config / "apps").write_text(""); self.host.unlink()
        self.assertIn("settings come first", self.added(project=str(self.app))); self.assertEqual(self.listed(), "")

    def test_a_repository_without_settings_is_said_with_the_clone_to_make(self):
        with unittest.mock.patch.object(ops, "add_repository", return_value=(None, [nyx.NO_SETTINGS + " on its main branch, as last fetched"])):
            self.assertIn("git clone https://github.com/owner/name<", self.added(project="owner/name"))

    def test_while_a_project_is_looked_at_there_is_no_form_and_a_second_press_starts_nothing(self):
        for listed in ("", f"{self.app}\n"):
            (self.home.config / "apps").write_text(listed); go = threading.Event(); self.addCleanup(go.set)
            with self.subTest(listed=listed), unittest.mock.patch.object(ops, "add_named", side_effect=lambda home, words: (go.wait(5), (None, None, ["no such thing"]))[1]) as named:
                self.add(project="owner/name"); self.add(project="owner/other"); body = self.seen("/?view=add")
                self.assertIn("Working: owner/name", body); self.assertIn('http-equiv="refresh" content="5"', body); self.assertNotIn('<input type="text"', body)
                go.set(); body = self.settled("/?view=add"); self.assertIn("no such thing", body); self.assertNotIn('http-equiv="refresh"', body)
                self.assertEqual(named.call_count, 1)

    def test_a_project_is_not_added_without_the_pages_token_or_under_another_name(self):
        token, form = self.token(), {"project": str(self.app)}
        self.assertEqual(self.ask("POST", "/add", form)[0], 403); self.assertEqual(self.ask("POST", "/add", {**form, "token": "guess"})[0], 403)
        self.assertEqual(self.ask("POST", "/add", {**form, "token": token}, host="evil.example.com")[0], 403); self.assertEqual(self.listed(), "")

    def test_a_key_the_project_names_is_the_terminals_to_ask_for(self):
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text() + '[secrets]\nposting = "the account\'s key"\n'); self.commit("a key")
        body = self.added(project=str(self.app))
        self.assertIn("example is open.", body); self.assertIn("1 key(s)", body); self.assertIn("nyx connect app example", body); self.assertNotIn('type="password"', body)
        self.assertEqual(self.listed(), f"{self.app}\n")

    # A project with no .nyx: looked at, drafted, merged by its owner, added.

    def bare(self):
        """A checkout with no .nyx, on a computer whose engine is connected."""
        there = unittest.mock.patch.object(ui, "connected", return_value=["plain"]); there.start(); self.addCleanup(there.stop)
        return test_draft.checkout(self.root)
    def model(self, report=test_survey.REPORT, kind="report"):
        """A model on this computer that reads one file and answers with this."""
        model = test_survey.scripted({"read": [{"path": "README.md", "from": 1, "to": 1}]}, {"proposals": [{"kind": kind, "content": report}]})
        return unittest.mock.patch.object(engines, "available", return_value={"plain": model})
    def post(self, path, folder):
        status, _, where = self.ask("POST", path, {"token": self.token(), "folder": str(folder)}); self.assertEqual((status, where), (303, "/?view=add"))
    def went(self, path, folder):
        self.post(path, folder); return self.settled("/?view=add")
    def git_in(self, folder, *args): return subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True, text=True).stdout
    def surveys(self):
        st = self.home.state()
        try: return [one for one in st.items() if one["job"] == service.SURVEY]
        finally: st.db.close()

    def test_a_project_without_settings_is_looked_at_drafted_and_added_once_merged(self):
        bare = self.bare(); before = self.git_in(bare,"rev-parse", "main"), self.git_in(bare,"status", "--porcelain")
        with self.model():
            body = self.added(project=str(bare)); self.assertIn("Look at this project</button>", body); self.assertNotIn("Write a draft", body)
            body = self.went("/survey", bare); self.assertEqual([one["kind"] for one in self.surveys()], ["report"])
            self.assertIn("what: a shop", body); self.assertIn("Write a draft</button>", body)
            body = self.went("/draft", bare)
        self.assertEqual(self.git_in(bare,"branch", "--list", "--format=%(refname:short)", "nyx/*").split(), ["nyx/draft-nyx"])
        for words in ("The draft is written.", "The branch nyx/draft-nyx waits for your merge", "push origin nyx/draft-nyx", "It is merged and pulled: add it</button>"): self.assertIn(words, body)
        self.assertEqual((self.git_in(bare,"rev-parse", "main"), self.git_in(bare,"status", "--porcelain")), before); self.assertEqual(self.listed(), "")
        self.git_in(bare,"merge", "-q", "nyx/draft-nyx")
        self.assertIn("bare is open.", self.added(chosen=str(bare))); self.assertEqual(self.listed(), f"{bare}\n"); self.assertNotIn("How to begin", self.seen())

    def test_a_step_that_is_not_open_starts_nothing(self):
        bare = self.bare()
        with unittest.mock.patch.object(service, "survey", side_effect=AssertionError("it was started")) as survey, unittest.mock.patch.object(service, "draft", side_effect=AssertionError("it was started")) as draft:
            body = self.added(project=str(bare)); self.assertIn("cp -r", body); self.assertNotIn("Look at this project", body)   # no model can be asked
            self.assertIn("That step is not open", self.went("/survey", bare))
            with self.model():
                self.assertIn("Look at this project", self.added(project=str(bare)))
                self.assertIn("That step is not open", self.went("/draft", bare))   # before a survey
                for other in (self.app, self.root, ""):
                    body = self.went("/survey", other); self.assertIn("That step is not open", body); self.assertIn("Look at this project", body)
            survey.assert_not_called(); draft.assert_not_called()

    def test_a_step_that_fails_says_its_cause_and_stays_open(self):
        bare = self.bare()
        with self.model(kind="item"):
            self.added(project=str(bare)); body = self.went("/survey", bare)
            self.assertIn("the engine made no report", body); self.assertIn('class="said failed"', body); self.assertIn("Look at this project</button>", body)
        with self.model():
            self.assertIn("Write a draft</button>", self.went("/survey", bare))
            with unittest.mock.patch.object(service, "draft", return_value=["refused: nothing was committed: OSError"]): body = self.went("/draft", bare)
            self.assertIn("refused: nothing was committed: OSError", body); self.assertIn("Write a draft</button>", body)
        self.home.stop_file.write_text("")
        with unittest.mock.patch.object(service, "surveyable", side_effect=AssertionError("its remote was asked")) as asked:
            step, (line,) = service.way_in(self.home, bare); self.assertEqual(step, ""); self.assertTrue(line.startswith("stopped: "), line); asked.assert_not_called()

    def test_what_was_merged_at_the_code_host_is_never_read_by_a_model_outside(self):
        bare = self.bare(); host = self.root / "host.git"
        self.git_in(self.root, "clone", "-q", "--bare", str(bare), str(host)); self.git_in(bare, "remote", "add", "origin", str(host)); self.git_in(bare, "fetch", "-q", "origin")
        there = self.root / "there"; self.git_in(self.root, "clone", "-q", str(host), str(there)); shutil.copytree(self.app / ".nyx", there / ".nyx")
        self.git_in(there, "add", "-A"); self.git_in(there, "-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-qm", "settings"); self.git_in(there, "push", "-q", "origin", "HEAD:main")
        with self.model(): self.assertIn("Look at this project</button>", self.added(project=str(bare)))   # as last fetched it has none
        outside = unittest.mock.Mock(); told = self.home.host(); told["engines"] = {"far": {"kind": "model", "runs": "outside", "strong": False}}
        with unittest.mock.patch.object(type(self.home), "host", return_value=told), unittest.mock.patch.object(engines, "available", return_value={"far": outside}):
            said = service.survey(self.home, str(bare), here=True)
        self.assertTrue(said[0].startswith("skipped"), said); self.assertEqual(outside.mock_calls, []); self.assertEqual(self.surveys(), [])
        self.assertIn("Pull the main branch into this folder", self.seen("/?view=add"))   # and the page goes on from there
    def test_a_draft_that_is_checked_out_and_not_merged_is_not_added(self):
        bare = self.bare()
        with self.model():
            self.added(project=str(bare)); self.went("/survey", bare); self.went("/draft", bare); self.git_in(bare, "checkout", "-q", "nyx/draft-nyx")
            body = self.added(chosen=str(bare)); self.assertIn("What do you want to achieve?", body); self.assertIn("waits for your merge", body); self.assertEqual(self.listed(), "")
    def test_a_template_copied_by_hand_leads_to_the_commit_and_then_to_the_button(self):
        bare = self.bare(); self.assertIn("<pre>cp -r", self.added(project=str(bare)))
        shutil.copytree(self.app / ".nyx", bare / ".nyx"); body = self.seen("/?view=add"); self.assertIn("none on its main branch", body); self.assertNotIn("cp -r", body)
        self.git_in(bare, "add", "-A"); self.git_in(bare, "-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-qm", "settings"); self.assertIn("Its main branch holds a .nyx", self.seen("/?view=add"))
        (self.home.config / "apps").write_text(f"{bare}\n"); self.assertNotIn("Its main branch holds", self.seen("/?view=add"))   # added in a terminal
    def test_work_that_ends_on_an_error_leaves_the_project_where_it_was(self):
        bare = self.bare()
        with self.model():
            self.added(project=str(bare))
            with unittest.mock.patch.object(service, "survey", side_effect=state.Busy): body = self.went("/survey", bare)
            self.assertIn("try again in a moment", body); self.assertIn("Look at this project</button>", body)
            with unittest.mock.patch.object(service, "way_in", side_effect=subprocess.TimeoutExpired("git", 60)): self.assertIn("be told right now", self.seen("/?view=add"))
    def test_a_survey_that_went_well_is_said_under_a_stop_too(self):
        bare = self.bare(); (self.home.config / "apps").write_text("")
        def survey(home, folder, here): home.stop_file.write_text("enough"); return ["kept 12345678: nyx show 12345678"]
        with self.model():
            self.added(project=str(bare))
            with unittest.mock.patch.object(service, "survey", side_effect=survey): body = self.went("/survey", bare)
        self.assertIn("kept 12345678", body); self.assertIn("stopped: ", body)
    def test_a_folder_whose_name_no_application_can_have_is_led_to_no_draft(self):
        for name in ("my app", "engines"):
            there = self.bare().rename(self.root / name)
            with self.subTest(name=name), self.model():
                body = self.added(project=str(there)); self.assertIn("be an application&#x27;s name" if "&#x27;" in body else "be an application's name", body); self.assertIn("<pre>cp -r", body); self.assertNotIn("Look at this project", body)

    def test_the_step_is_read_from_what_is_there_and_not_from_memory(self):
        bare = self.bare()
        def anew():
            server = self.server = ui.server(self.home, 0); self.port = server.server_address[1]
            threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start(); self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        with self.model():
            self.added(project=str(bare)); self.went("/survey", bare)
            anew(); self.assertNotIn("Write a draft", self.seen("/?view=add")); self.assertIn("Write a draft</button>", self.added(project=str(bare)))
            self.went("/draft", bare)
            anew(); self.assertIn("The branch nyx/draft-nyx waits for your merge", self.added(project=str(bare)))

    def test_looking_and_drafting_need_the_pages_token_and_hold_no_form_meanwhile(self):
        bare = self.bare(); go = threading.Event(); self.addCleanup(go.set)
        with self.model({**test_survey.REPORT, "what": "<b>bold</b>"}):
            self.added(project=str(bare)); token = self.token()
            for path in ("/survey", "/draft"):
                form = {"folder": str(bare)}
                self.assertEqual(self.ask("POST", path, form)[0], 403); self.assertEqual(self.ask("POST", path, {**form, "token": "guess"})[0], 403)
                self.assertEqual(self.ask("POST", path, {**form, "token": token}, host="evil.example.com")[0], 403)
            self.assertEqual(self.surveys(), [])
            with unittest.mock.patch.object(service, "survey", side_effect=lambda home, folder, here: (go.wait(5), ["skipped: a stand-in"])[1]):
                self.post("/survey", bare); body = self.seen("/?view=add")
                self.assertIn("Working:", body); self.assertIn('http-equiv="refresh" content="5"', body)
                self.assertNotIn("<form", re.search(r'<section class="begin"[^>]*>.*?</section>', body, re.S).group())
                go.set(); self.assertIn("skipped: a stand-in", self.settled("/?view=add"))
            self.went("/survey", bare); raw = self.ask("GET", "/?view=add")[1]
            self.assertIn("&lt;b&gt;bold&lt;/b&gt;", raw); self.assertNotIn("<b>bold", raw); self.assertNotIn('type="password"', raw)


class Near(unittest.TestCase):
    def setUp(self):
        made = tempfile.TemporaryDirectory(); self.addCleanup(made.cleanup); self.top = pathlib.Path(made.name).resolve()
    def repository(self, where):
        path = self.top / where; (path / ".git").mkdir(parents=True); return path
    def test_repositories_are_found_three_levels_deep_and_nowhere_else(self):
        third, first, listed = self.repository("a/b/three"), self.repository("one"), self.repository("listed")
        for where in ("a/b/c/four", ".hidden/x", "one/inside"): self.repository(where)
        with tempfile.TemporaryDirectory() as other:
            (pathlib.Path(other) / "behind/.git").mkdir(parents=True); (self.top / "link").symlink_to(other)
            self.assertEqual(ops.checkouts_near(self.top, [listed], seconds=30), [first, third])
    def test_no_more_than_fifty_are_offered(self):
        for number in range(60): self.repository(f"r{number:02}")
        self.assertEqual([path.name for path in ops.checkouts_near(self.top, seconds=30)], [f"r{number:02}" for number in range(50)])
    def test_a_disk_that_doesnt_answer_holds_up_nothing(self):
        real = os.scandir
        with unittest.mock.patch.object(os, "scandir", lambda *asked: time.sleep(1) or real(*asked)):
            began = time.monotonic(); self.assertEqual(ops.checkouts_near(self.top, seconds=0.1), []); self.assertLess(time.monotonic() - began, 0.5)


if __name__ == "__main__":
    unittest.main()
