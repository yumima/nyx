# SPDX-License-Identifier: AGPL-3.0-only
import http.client, json, os, pathlib, re, sys, threading, time, tomllib, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, run, service, state, ui
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class Page(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.server = ui.server(self.home, 0); self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); Fixture.tearDown(self)
    def ask(self, method, path, form=None, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, urllib.parse.urlencode(form) if form else None, {"Host": host or f"127.0.0.1:{self.port}", "Content-Type": "application/x-www-form-urlencoded"})
        answer = conn.getresponse(); body = answer.read().decode(); conn.close()
        return answer.status, body, answer.getheader("Location") or "", answer.getheader("Content-Security-Policy") or ""
    def token(self): return re.search(r'name="token" value="([^"]+)"', self.ask("GET", "/")[1]).group(1)

    def test_it_shows_what_waits_and_a_yes_carries_the_content_shown(self):
        item = self.waiting()
        status, body, _, policy = self.ask("GET", "/?view=pipeline")
        self.assertEqual(status, 200); self.assertIn(item["fingerprint"], body); self.assertIn("New in", body); self.assertIn("default-src 'none'", policy); self.assertNotIn("<script", body)
        status, _, where, _ = self.ask("POST", "/approve", {"token": self.token(), "id": item["id"], "fingerprint": item["fingerprint"]})
        self.assertEqual(status, 303); self.assertIn("done", where); self.assertEqual(len(self.sent()), 1)
        self.assertIn("Nothing waits for you", self.ask("GET", "/?view=pipeline")[1])
    def test_at_the_page_a_yes_to_an_effect_can_name_a_time(self):
        item = self.waiting(); form = {"token": self.token(), "id": item["id"], "fingerprint": item["fingerprint"]}
        self.assertIn('type="datetime-local" name="at"', self.ask("GET", "/?view=pipeline")[1])
        where = urllib.parse.unquote_plus(self.ask("POST", "/approve", {**form, "at": "whenever"})[2])
        self.assertIn("refused: that is not a time", where); self.assertEqual(service.item(self.home, item["id"])["status"], "waiting")   # no yes was recorded for a time that can't be read
        later = time.strftime("%Y-%m-%dT%H:%M", time.localtime(time.time() + 2 * 86400))   # as a browser sends it
        where = urllib.parse.unquote_plus(self.ask("POST", "/approve", {**form, "at": later})[2])
        self.assertIn("held: approved for " + later.replace("T", " "), where); self.assertEqual(self.sent(), [])
        st = self.home.state(); note = next(one for one in st.items() if one["kind"] == "item"); st.db.close()
        self.assertNotIn("datetime-local", self.ask("GET", f"/?item={note['id']}")[1])   # only an effect has a time to be carried out at
    def test_the_workbench_takes_an_asking_and_shows_what_became_of_it(self):
        path = self.app / ".nyx/app.toml"
        path.write_text(path.read_text() + '[jobs.plan]\nenabled = true\npurpose = "plan what the owner asks"\nreads = ["owner"]\nmakes = ["item"]\nmode = "draft"\nschedule = "on_new"\n')
        (self.app / ".nyx/jobs/plan.md").write_text("plan it\n"); (self.app / ".nyx/cases/plan.toml").write_text(""); self.commit("a job that is asked")
        body = self.ask("GET", "/?view=work")[1]
        for text in ("What should be done?", '<option value="example/plan">', "+ New task", "<h3>Agents</h3>"): self.assertIn(text, body)
        self.assertNotIn("<script", body); self.assertNotIn('http-equiv="refresh"', body)   # nothing reloads under what is being typed
        self.assertEqual(self.ask("POST", "/ask", {"to": "example/plan", "text": "x"})[0], 403)   # not without the page's token
        status, _, where, _ = self.ask("POST", "/ask", {"token": self.token(), "to": "example/nothing", "text": "x"}); self.assertIn("refused", where)
        status, _, where, _ = self.ask("POST", "/ask", {"token": self.token(), "to": "example/plan", "text": "<b>Plan</b> the move"})
        self.assertEqual(status, 303); (one,) = service.asks(self.home); self.assertEqual(where, f"/?view=work&ask={one['id']}")
        for _ in range(100):   # its job was started from the page; with no engine that can answer, it ends by itself
            if not any(thread.name.startswith("Thread") and thread.is_alive() and thread is not threading.current_thread() and not thread.daemon for thread in threading.enumerate()): break
            time.sleep(0.05)
        body = self.ask("GET", where)[1]
        self.assertIn("&lt;b&gt;Plan&lt;/b&gt; the move", body); self.assertNotIn("<b>Plan</b>", body); self.assertIn("asked of plan of example by the-owner", body)
    def test_the_workbench_says_what_a_waiting_item_waits_for(self):
        asked = [{"id": "a1", "app": "example", "job": "plan", "text": "plan it", "who": "the-owner", "at": 0, "state": "done", "log": "",
                  "items": [{"id": "i1", "app": "example", "job": "plan", "kind": "item", "status": "done", "reason": "", "ref": None, "content": {"title": "one"}, "waits": ""},
                            {"id": "i2", "app": "example", "job": "plan", "kind": "item", "status": "done", "reason": "", "ref": None, "content": {"title": "two", "after": "one"}, "waits": "waits for 'one': <its> pull request is not merged yet"}]}]
        with unittest.mock.patch.object(service, "asks", lambda home, app=None: asked):
            body = ui.bench(self.home, "token", "a1")
        self.assertEqual(body.count("waits for"), 1); self.assertIn("<p><b>waits for &#x27;one&#x27;: &lt;its&gt; pull request is not merged yet</b></p>", body)

    def test_a_verdict_is_given_on_the_page_and_shown_on_the_jobs_card(self):
        item = self.waiting()
        self.assertNotIn("Was this right?", self.ask("GET", f"/?item={item['id']}")[1])   # an effect that waits is asked a yes or a no, not a verdict
        self.yes(item)
        self.assertIn("Was this right?", self.ask("GET", f"/?item={item['id']}")[1])
        self.assertEqual(self.ask("POST", "/judge", {"id": item["id"], "verdict": "wrong", "why": "<b>not so</b>"})[0], 403)   # not without the page's token
        status, _, where, _ = self.ask("POST", "/judge", {"token": self.token(), "id": item["id"], "verdict": "wrong", "why": "<b>not so</b>"})
        self.assertEqual(status, 303); self.assertIn("wrong", where)
        body = self.ask("GET", f"/?item={item['id']}")[1]
        self.assertIn("Judged wrong by the-owner: &lt;b&gt;not so&lt;/b&gt;", body); self.assertNotIn("<b>not so</b>", body); self.assertIn('<span class="tag wrong">1 wrong</span>', body)
    def test_a_click_on_a_box_of_the_picture_shows_it_in_full(self):
        self.waiting(); body = self.ask("GET", "/?view=pipeline")[1]
        self.assertIn('<a class="box" href="/?app=example&amp;box=job%2Fpost">', body); self.assertNotIn("<script", body)
        job = self.ask("GET", "/?app=example&box=job%2Fpost")[1]
        for text in ('<a class="box on" href="/?app=example&amp;box=job%2Fpost">', "Its instructions, from the main branch", "What it last did", "<dt>record</dt>", "1 open"): self.assertIn(text, job)
        item = service.inbox(self.home)[0]; service.judge(self.home, item["id"], "wrong", "not what was asked", "the-owner")
        self.assertIn('<span class="tag wrong">wrong</span> not what was asked', self.ask("GET", "/?app=example&box=job%2Fpost")[1])   # which ones were wrong, and why
        self.assertIn("<dt>made by</dt><dd>post</dd>", self.ask("GET", "/?app=example&box=out%2Foutbox")[1])
        for where in ("/?app=example&box=job%2Fnone", "/?app=nobody&box=job%2Fpost", "/?app=example&box=%3Cb%3E"):   # no such box: the page as it always is
            status, body, _, _ = self.ask("GET", where); self.assertEqual(status, 200); self.assertNotIn("Its instructions", body); self.assertNotIn("<b>", body.split("<article>")[1][:0] or "")
    def test_the_system_and_the_agents_are_shown_as_they_are_now(self):
        self.waiting()
        system = self.ask("GET", "/?view=system")[1]
        for text in ("what is involved, and where", f"127.0.0.1:{self.port}" if hasattr(self, "port") else "127.0.0.1:", "Owner: the-owner", "example", "ledger verified", 'http-equiv="refresh"'): self.assertIn(text, system)
        self.assertNotIn("<script", system)
        agents = self.ask("GET", "/?view=agents")[1]
        for text in ('class="agent"', "What they last did", "1 open", "box=job%2Fpost"): self.assertIn(text, agents)
        self.assertNotIn('http-equiv="refresh"', self.ask("GET", "/")[1])                                     # nothing reloads under a person who is typing
        note = {"pid": os.getpid(), "born": run.born(os.getpid()), "app": "example", "job": "post", "since": 1.0}
        (self.home.data / "now").mkdir(exist_ok=True); (self.home.data / "now/example.json").write_text(json.dumps(note))
        self.assertIn("working since", self.ask("GET", "/?view=agents")[1]); self.assertIn("working: example · post", self.ask("GET", "/?view=system")[1])
        (self.home.data / "now/other.json").write_text(json.dumps(note | {"app": "other", "job": "sort", "since": 2.0}))   # one job at most for each application, each with a note of its own
        self.assertIn("working: example · post, other · sort", self.ask("GET", "/?view=system")[1]); (self.home.data / "now/other.json").unlink()
        for left in ({"born": "1"}, {"pid": 2 ** 70}, {"pid": "x"}, {"born": None}):                          # a note left by a cycle that died says nothing about now, even when its number is in use again
            (self.home.data / "now/example.json").write_text(json.dumps(note | left)); self.assertNotIn("working since", self.ask("GET", "/?view=agents")[1], left)
    def test_only_the_page_of_a_window_asks_before_it_is_closed_and_only_while_a_job_works(self):
        _, body, _, policy = self.ask("GET", "/?view=agents")
        self.assertIn('http-equiv="refresh"', body); self.assertNotIn("<script", body); self.assertNotIn("script-src", policy)
        for path in ("/window.js", "/doing"): self.assertEqual(self.ask("GET", path)[0], 404)
        window = ui.server(self.home, 0, window=True); self.addCleanup(window.server_close); self.addCleanup(window.shutdown)
        threading.Thread(target=window.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        with unittest.mock.patch.object(self, "port", window.server_address[1]):
            _, body, _, policy = self.ask("GET", "/?view=agents")
            self.assertIn('<script src="/window.js" data-refresh="10" defer></script>', body); self.assertNotIn('http-equiv="refresh"', body)
            self.assertEqual(policy, "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; script-src 'self'; connect-src 'self'")
            self.assertIn('<script src="/window.js" defer></script>', self.ask("GET", "/?view=work")[1])
            script = self.ask("GET", "/window.js")[1]
            for text in ("if (working && !leaving) event.preventDefault();", 'fetch("/doing")'): self.assertIn(text, script)
            self.assertEqual(self.ask("GET", "/doing")[:2], (200, ""))
            with run.noted(self.home, "example", "notes"): self.assertEqual(self.ask("GET", "/doing")[:2], (200, "example · notes"))
            self.assertEqual(self.ask("GET", "/doing")[:2], (200, ""))
            self.assertEqual(self.ask("GET", "/doing", host=f"evil.example.com:{self.port}")[0], 403)
    def test_a_job_is_noted_only_while_it_is_worked_on_and_a_note_that_cant_be_written_stops_nothing(self):
        seen = []
        run.cycle(self.home, {"plain": lambda app, job, *a: seen.append([one["job"] for one in service.doing(self.home)] == [job]) or []}); self.assertTrue(seen and all(seen)); self.assertEqual(service.doing(self.home), [])
        for left in (self.home.data / "now").iterdir(): left.unlink()
        (self.home.data / "now").rmdir(); (self.home.data / "now").write_text("in the way")                                                                 # can't be written, can't be removed
        (self.app / "more.txt").write_text("x"); self.commit("more"); happened = run.cycle(self.home, test_path.ENGINES)
        self.assertFalse([what for _, _, what in happened if what.startswith("skipped")], happened)
    def test_every_run_that_had_work_is_a_dot_and_an_engines_address_shows_no_password(self):
        run.cycle(self.home, test_path.ENGINES); run.cycle(self.home, test_path.ENGINES)                       # the second had nothing new
        (self.app / "more.txt").write_text("x"); self.commit("more")
        def broken(*a): raise TimeoutError
        run.cycle(self.home, {"plain": broken})
        self.assertEqual([ran["ok"] for ran in {one["job"]: one["runs"] for one in service.agents(self.home)}["notes"]], [True, False])
        host = self.home.config / "host.toml"; kept = host.read_text()
        for url, shown in (("https://me:hunter2@127.0.0.1:8080/v1", "127.0.0.1:8080"), ("https://[::1", "no address that can be read")):
            host.write_text(kept + f'[engines.other]\nkind = "model"\nruns = "outside"\nmonthly_cap = 1\nurl = "{url}"\nmodel = "m"\n')
            body = self.ask("GET", "/?view=system")[1]; self.assertIn(shown, body); self.assertNotIn("hunter2", body)
    def test_a_skipped_job_reads_the_same_everywhere_and_a_listed_application_keeps_what_waits_for_it(self):
        item = self.waiting()
        (self.app / "more.txt").write_text("x"); self.commit("more")
        def broken(*a): raise TimeoutError
        run.cycle(self.home, {"plain": broken})
        for where in ("/", "/?view=pipeline", "/?app=example&box=job%2Fnotes", "/?view=agents"):
            self.assertNotIn("failed", self.ask("GET", where)[1].replace("failed or was skipped", ""), where)
        skipped = {"ran": 1.0, "ok": False, "last": "skipped: TimeoutError"}
        self.assertEqual(service.standing(skipped, ""), "skipped"); self.assertEqual(service.standing(skipped | {"last": "done"}, ""), "failed")
        box = service.detail(self.home, "example", "job/notes") | {"problem": "", "state": "skipped", "last": "skipped: TimeoutError"}
        self.assertIn("<dt>now</dt><dd>skipped: TimeoutError</dd>", ui.boxed(box))                              # opened, a card says what it said closed
        self.assertEqual(service.standing({"ran": 1.0, "ok": True, "last": "skipped: an older line"}, ""), "idle")   # its last run is what counts
        self.assertNotIn("<svg style", self.ask("GET", "/?view=pipeline")[1]); self.assertNotIn(' style="', self.ask("GET", "/?view=pipeline")[1])   # the page's own policy would drop an inline style
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text() + "\nnonsense = 1\n"); self.commit("settings that can't be used")
        body = self.ask("GET", "/?view=pipeline")[1]
        self.assertIn("1 for your yes", body); self.assertNotIn("no longer listed", body); self.assertNotIn("How to begin", body); self.assertIn("Not running", body)
    def test_what_a_coding_engine_said_and_what_changed_on_main_can_be_read_and_nothing_else_can(self):
        logs = self.home.data / "logs/example"; logs.mkdir(parents=True)
        (logs / "notes-0123456789.log").write_text("I read the file and <changed> it")
        (self.home.data / "secret.log").write_text("not for the page")
        self.assertEqual([one["name"] for one in service.outputs(self.home, "example", "notes")], ["notes-0123456789"])
        self.assertEqual(service.outputs(self.home, "example", "note"), [])                                       # another job's, by a name that begins the same
        body = self.ask("GET", "/?view=agents&app=example&out=notes-0123456789")[1]
        self.assertIn("I read the file and &lt;changed&gt; it", body); self.assertIn("The last day", body)
        for name in ("../secret", "..%2Fsecret", "notes-0123456789/../../secret", "secret"):
            self.assertIsNone(service.output(self.home, "example", urllib.parse.unquote(name)))
        self.assertIsNone(service.output(self.home, "../logs/example", "notes-0123456789"))                       # an application that isn't listed names no folder
        found = service.commits(self.home)
        self.assertTrue(found); self.assertEqual({one["kind"] for one in found}, {"person"})
        body = self.ask("GET", "/?view=changes&app=example&commit=" + found[0]["commit"])[1]
        self.assertIn(found[0]["commit"][:10], body); self.assertIn("who changed it", body)
        for commit in ("HEAD", "--output=/tmp/x", found[0]["commit"] + ";", ""):
            self.assertIsNone(service.commit(self.home, "example", commit))
        self.assertIsNone(service.commit(self.home, "nowhere", found[0]["commit"]))

    def test_a_run_is_kept_with_how_long_it_took_and_a_coding_engine_writes_what_it_says_as_it_goes(self):
        st = self.home.state(); st.run_ended("example", "notes", True, 90.0); st.run_ended("example", "notes", False)
        self.assertEqual([(ran["ok"], ran["took"]) for ran in st.last_runs("example", "notes")], [(True, 90.0), (False, None)]); st.db.close()
        self.assertEqual([ui.took(None), ui.took(45), ui.took(1500), ui.took(7200)], ["", "45 s", "25 min", "2.0 h"])   # not known is not 0
        folder = self.home.data / "work/example/notes-0123456789"; folder.mkdir(parents=True)
        engine = engines.coding({"command": ["sh", "-c", "echo first; echo aside >&2; echo last"]})
        self.assertEqual(engine("example", "notes", "brief", [], folder), "first\nlast\n")
        self.assertEqual([one["live"] for one in service.outputs(self.home, "example", "notes", running=True)], [True])
        self.assertEqual([one["live"] for one in service.outputs(self.home, "example", "notes")], [False])   # left by a run that died: not being written
        self.assertFalse(service.output(self.home, "example", "notes-0123456789")["live"])
        run.said_kept(self.home, "example", folder)
        self.assertEqual([one["live"] for one in service.outputs(self.home, "example", "notes")], [False])
        self.assertIn("aside", service.output(self.home, "example", "notes-0123456789")["text"])
        self.assertEqual(run.plain("\x1b[36m→ read_file\x1b[0m \x1b[2mcalc.py\x1b[0m"), "→ read_file calc.py")   # a terminal's colours are not words
        self.assertEqual(run.ended_with("step\n" * 1000 + "the answer")[-10:], "the answer"); self.assertLessEqual(len(run.ended_with("x" * 9000)), run.SUMMARY + 10)

    def test_a_judged_item_becomes_a_case_from_what_nyx_kept_and_nothing_else_does(self):
        item = self.waiting()
        self.assertIn("judge it first", service.case(self.home, item["id"])[1])
        self.assertEqual(service.judge(self.home, item["id"], "wrong", "nothing is wrong there", "the-owner")["result"], "wrong")
        text, why = service.case(self.home, item["id"]); self.assertEqual(why, "")
        case, = tomllib.loads(text)["case"]                                                                # what is printed is a case as the cases file takes it
        self.assertEqual(case["makes"], 0); self.assertIn("judged wrong by the-owner: nothing is wrong there", text)
        st = self.home.state(); shown, made = st.made_from(item["id"]); st.db.close()
        self.assertEqual(case["input"], "\n\n".join(shown)); self.assertIn(item["id"], made)                 # the input is Nyx's own record of the run, not the engine's word
        service.judge(self.home, item["id"], "right", "", "the-owner"); self.assertEqual(tomllib.loads(service.case(self.home, item["id"])[0])["case"][0]["makes"], 1)
        self.assertIn("As a case for .nyx/cases/", self.ask("GET", "/?item=" + item["id"])[1])
        st = self.home.state(); run_id = st.db.execute("select run from steps where name = ?", ("made/" + item["id"],)).fetchone()[0]
        st.step(run_id, "made/another-one", lambda: True); st.judge(item["id"], "wrong", "the-owner", "a\x1b[31mred\x7f word"); st.db.close()
        text = service.case(self.home, item["id"])[0]
        self.assertNotIn("makes", tomllib.loads(text)["case"][0]); self.assertIn("the rest not judged", text)   # not everything was judged: the count is the owner's to say
        self.assertNotIn("\x1b", text); self.assertNotIn("\x7f", text)
        st = self.home.state(); st.forget(time.time() + 1); st.db.close()
        self.assertIn("not kept", service.case(self.home, item["id"])[1]); self.assertIn("no single item", service.case(self.home, "zzzz")[1])

    def test_no_command_without_the_pages_own_token_or_under_another_name(self):
        item = self.waiting(); form = {"id": item["id"], "fingerprint": item["fingerprint"]}
        self.assertEqual(self.ask("POST", "/approve", form)[0], 403)
        self.assertEqual(self.ask("POST", "/approve", {**form, "token": "guess"})[0], 403)
        self.assertEqual(self.ask("POST", "/approve", {**form, "token": self.token()}, host="evil.example.com")[0], 403)
        self.assertEqual(self.ask("GET", "/", host=f"evil.example.com:{self.port}")[0], 403)
        self.assertEqual(self.ask("POST", "/approve", {"token": self.token(), "id": item["id"], "fingerprint": "0" * 64})[0], 303)   # asked, and refused by the service
        self.assertEqual(self.sent(), []); self.assertEqual(self.server.server_address[0], "127.0.0.1")
    def test_it_can_stop_and_demote_and_never_the_reverse(self):
        item = self.waiting(); token = self.token()
        self.assertEqual(self.ask("POST", "/demote", {"token": token, "app": "example", "job": "post"})[0], 303)
        self.assertEqual(self.ask("POST", "/stop", {"token": token})[0], 303)
        for path in ("/resume", "/restore", "/undo"):
            self.assertEqual(self.ask("POST", path, {"token": token, "app": "example", "job": "post"})[0], 404)
        self.assertTrue(self.home.stop_file.exists()); self.assertIn("nyx resume", self.ask("GET", "/")[1])
        st = self.home.state(); self.assertEqual(st.demoted("example"), {"post": "shadow"}); st.db.close()
    def test_a_command_during_a_cycle_is_held_not_a_crash(self):
        item = self.waiting(); token = self.token()
        with state.lock(self.home.data):
            status, _, where, _ = self.ask("POST", "/approve", {"token": token, "id": item["id"], "fingerprint": item["fingerprint"]})
        self.assertEqual(status, 303); self.assertIn("held", where); self.assertEqual(self.sent(), [])
    def test_run_now_says_so_only_when_something_started(self):
        before = set(threading.enumerate())
        token = self.token()
        self.assertIn("refused", self.ask("POST", "/run", {"token": token, "app": "example", "job": "nothing"})[2])
        with state.lock(self.home.data): self.assertIn("held", self.ask("POST", "/run", {"token": token, "app": "example", "job": "notes"})[2])
        self.assertIn("started", self.ask("POST", "/run", {"token": token, "app": "example", "job": "notes"})[2])
        for thread in set(threading.enumerate()) - before: thread.join(20)
    def test_an_application_with_every_job_off_says_so_and_not_only_idle(self):
        for path in ("/", "/?only=example"): self.assertNotIn("no job is switched on", self.ask("GET", path)[1])
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace("enabled = true", "enabled = false")); self.commit("off")
        for path in ("/", "/?only=example"): self.assertIn("no job is switched on: enabled = true", self.ask("GET", path)[1])
    def test_an_application_halted_alone_is_not_shown_as_running(self):
        self.assertIn("<span>stop off</span>", self.ask("GET", "/")[1])
        service.stop(self.home, "the-owner", "example")
        self.assertIn("Halted alone: example", self.ask("GET", "/")[1]); self.assertNotIn("<span>stop off</span>", self.ask("GET", "/")[1]); self.assertIn("halted alone: example", self.ask("GET", "/?view=system")[1])
    def test_what_a_job_or_a_stranger_wrote_is_shown_as_text(self):
        nasty = '<script>alert(1)</script><img src=x onerror=alert(1)>"'
        run.cycle(self.home, {"plain": lambda app, job, *a: [{"kind": "outbox", "content": {"text": nasty}}] if job == "post" else []})
        for body in (self.ask("GET", "/")[1], self.ask("GET", "/?said=" + urllib.parse.quote(nasty) + "&item=" + urllib.parse.quote(nasty))[1]):
            self.assertNotIn("<script>", body); self.assertNotIn("<img", body)
        self.assertIn("&lt;script&gt;", body)


if __name__ == "__main__":
    unittest.main()
