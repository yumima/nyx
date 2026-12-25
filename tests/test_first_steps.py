# SPDX-License-Identifier: AGPL-3.0-only
"""The first steps at the page of a computer with no application: the owner's name and an installed coding agent, set with buttons."""
import html, http.client, pathlib, re, sys, threading, time, tomllib, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, engines, keys, ui
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests

VIEWS = ("/", "/?view=work", "/?view=pipeline", "/?view=system", "/?view=agents", "/?view=changes")


def installed(there=True):
    """Every program is on this computer, or none is."""
    return unittest.mock.patch.object(connect.shutil, "which", lambda name, *rest, **more: "/bin/" + name if there else None)


class Steps(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        (self.home.config / "apps").write_text(""); self.host = self.home.config / "host.toml"
        self.server = ui.server(self.home, 0); self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); Fixture.tearDown(self)
    def ask(self, method, path, form=None, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, urllib.parse.urlencode(form) if form else None, {"Host": host or f"127.0.0.1:{self.port}", "Content-Type": "application/x-www-form-urlencoded"})
        answer = conn.getresponse(); body = answer.read().decode(); conn.close()
        return answer.status, body, answer.getheader("Location") or ""
    def token(self): return re.search(r'name="token" value="([^"]+)"', self.ask("GET", "/")[1]).group(1)
    def press(self, path, **form):
        status, _, where = self.ask("POST", path, {"token": self.token(), **form}); self.assertEqual((status, where), (303, "/"))
    def seen(self, path="/"):
        status, body, _ = self.ask("GET", path); self.assertEqual(status, 200)
        return html.unescape(body)
    def settled(self):
        """The page once no work is under way."""
        until = time.monotonic() + 5
        while "Working:" in (body := self.seen()):
            self.assertLess(time.monotonic(), until, "the work did not end"); time.sleep(0.02)
        return body
    def trial(self, wrong=""):
        """Press the button of claude-code with a stand-in for its program that waits: (what the page says meanwhile, and afterwards)."""
        go = threading.Event(); self.addCleanup(go.set)
        def coding(setting, trial=None):
            def engine(app, job, task, inputs, folder):
                go.wait(5)
                if wrong: raise engines.Failed(wrong)
                (folder / "ok.txt").write_text("ok")
            return engine
        with installed(), unittest.mock.patch.object(engines, "coding", coding):
            self.press("/begin-engine", engine="claude-code"); meanwhile = self.seen(); go.set()
            return meanwhile, self.settled()

    def test_the_owners_name_is_written_once_and_only_when_it_is_one(self):
        self.host.unlink(); body = self.seen()
        self.assertIn('name="owner"', body); self.assertNotIn('action="/begin-engine"', body); self.assertNotIn("✓", body)
        for wrong in ("a b", "", "sk-" + "a" * 60):
            self.press("/begin-name", owner=wrong); self.assertFalse(self.host.exists(), wrong); self.assertIn("not an account's name", self.seen())
        self.press("/begin-name", owner="me")
        self.assertEqual(tomllib.loads(self.host.read_text())["owner"], "me")
        body = self.seen(); self.assertIn("✓ Your name: me", body); self.assertIn('<li class="open"><b>An engine</b>', body); self.assertNotIn('name="owner"', body)
        kept = self.host.read_bytes(); self.press("/begin-name", owner="another"); self.assertEqual(self.host.read_bytes(), kept); self.assertIn("nothing was changed", self.seen())

    def test_settings_that_cant_be_read_are_said_and_never_written_over(self):
        self.host.write_text('owner = "me'); kept = self.host.read_bytes()
        body = self.seen(); self.assertRegex(body, r'<p class="stopped">[^<]*host\.toml can\'t be read: '); self.assertNotIn('name="owner"', body)
        self.press("/begin-name", owner="me"); self.assertEqual(self.host.read_bytes(), kept)

    def test_only_a_coding_agent_that_is_installed_has_a_button(self):
        with installed(): body = self.seen()
        for name in ("claude-code", "grok-build"): self.assertIn(f"Connect {name}</button>", body)
        with installed(False): body = self.seen()
        self.assertNotIn('action="/begin-engine"', body); self.assertIn("install Claude Code", body)

    def test_an_agent_is_connected_only_when_it_did_its_try(self):
        meanwhile, after = self.trial("it is not signed in")
        self.assertIn("Working:", meanwhile); self.assertIn('http-equiv="refresh" content="5"', meanwhile)
        self.assertNotIn("<form", re.search(r'<section class="begin">.*?</section>', meanwhile, re.S).group())
        self.assertIn("it is not signed in", after); self.assertIn("Nothing was changed", after); self.assertIn('class="said failed"', after); self.assertNotIn('http-equiv="refresh"', after)
        self.assertNotIn("claude-code", self.host.read_text())
        self.trial(); self.assertIn("claude-code", tomllib.loads(self.host.read_text())["engines"])
        with installed(): body = self.seen()
        self.assertIn("✓ An engine: claude-code", body); self.assertIn('<li class="open"><b>A project</b>', body)

    def test_a_model_with_a_key_is_refused_and_under_a_stop_nothing_is_started(self):
        with installed(), unittest.mock.patch.object(connect, "engine", side_effect=AssertionError("it was started")) as started:
            self.press("/begin-engine", engine="claude", key="the-key")
            body = self.seen(); self.assertIn("Only a coding agent installed on this computer", body); self.assertNotIn("the-key", body); self.assertEqual(keys.held(self.home, "engines"), [])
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
        self.host.unlink(); self.assertEqual(list(fields()), [["owner"]] * len(VIEWS))


if __name__ == "__main__":
    unittest.main()
