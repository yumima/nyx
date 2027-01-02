# SPDX-License-Identifier: AGPL-3.0-only
"""The page Settings: which version runs, whether a newer one is known, and the switch for going on while the window is closed. Everything is asked of a repository made for the test."""
import html, json, os, pathlib, re, subprocess, sys, threading, time, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import ops, service, ui, version
from browser import Browser
from test_one_application import Two

HERE, MADE = "/?view=settings", 1767268800   # the time of the first version


class SettingsPage(Two):
    def setUp(self):
        Two.setUp(self); self.copy, self.far = self.root / "copy of nyx", self.root / "far.git"; self.asked, self.instead, real = [], None, ops.asked
        for words in (("--bare", self.far), (self.copy,)): subprocess.run(["git", "init", "-q", *map(str, words)], check=True, capture_output=True)
        self.ours("remote", "add", "origin", str(self.far)); (self.copy / "nyx.py").write_text(""); self.ours("add", "-A"); self.ours("commit", "-qm", "first"); self.ours("tag", "-a", "v0.0.1", "-m", "Nyx 0.0.1"); self.ours("push", "-q", "origin", "v0.0.1")
        def asked(*words, **more):
            self.asked.append([str(word) for word in words])
            return self.instead() if self.instead and "fetch" in words else real(*words, **more)
        for one in (unittest.mock.patch.object(version, "HERE", self.copy), unittest.mock.patch.object(ops, "asked", asked)): one.start(); self.addCleanup(one.stop)
        self.serve()
    def serve(self):
        self.server = server = ui.server(self.home, 0); self.addCleanup(server.server_close); self.addCleanup(server.shutdown); self.addCleanup(self.until, lambda: not server.beside.busy())
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    def ours(self, *words):
        """Ask git in this test's copy of Nyx; the fixture's own `git` is for its application."""
        return subprocess.run(["git", "-C", str(self.copy), "-c", "user.name=t", "-c", "user.email=t@example.com", *words], check=True, capture_output=True, text=True, env={**os.environ, "GIT_COMMITTER_DATE": f"{MADE} +0000"}).stdout.strip()
    def release(self, tag, words=None):
        """A newer version, which only the repository this copy came from has. Without words its tag is a name alone."""
        self.ours("commit", "-q", "--allow-empty", "-m", "words of the commit"); self.ours("tag", *(["-a", tag, "-m", words] if words else [tag])); self.ours("push", "-q", "origin", tag); self.ours("tag", "-d", tag); self.ours("reset", "-q", "--hard", "HEAD~1")
    def ask(self, method, path, **form):
        conn = Browser(self.server, timeout=30); conn.request(method, path, urllib.parse.urlencode(form) if form else None); answer = conn.getresponse(); body = answer.read().decode(); conn.close(); return answer.status, body, answer.headers["Location"]
    def raw(self, path=HERE):
        status, body, _ = self.ask("GET", path); self.assertEqual(status, 200, path); self.assertNotIn("up to date", body.lower()); return body
    def text(self, path=HERE): return html.unescape(self.raw(path))
    def key(self): return re.search(r'name="token" value="([^"]+)"', self.raw())[1]
    def press(self):
        self.assertEqual(self.ask("POST", "/look-newer", token=self.key())[::2], (303, HERE)); self.until(lambda: not self.server.beside.looks); return self.text()
    def until(self, true):
        end = time.monotonic() + 20
        while not true(): self.assertLess(time.monotonic(), end); time.sleep(0.01)
    def fetches(self): return len([words for words in self.asked if "fetch" in words])

    def test_it_says_which_version_runs_and_what_was_put_in_its_place(self):
        day = time.strftime("%b %d %Y", time.localtime(MADE)); self.assertIn(f"This is Nyx 0.0.1, of {day}.", self.text()); self.assertNotIn("is in place now", self.text())
        self.ours("commit", "-q", "--allow-empty", "-m", "more"); body = self.text(); self.assertIn(f"This is Nyx 0.0.1, of {day}. A copy newer than Nyx 0.0.1 is in place now. It runs once Nyx is closed and opened again.", body)   # what runs is what was there when it began
        self.serve(); body = self.text(); self.assertIn(f"This is newer than Nyx 0.0.1, which is of {day}.", body); self.assertNotIn("is in place now", body)
        self.ours("commit", "-q", "--allow-empty", "-m", "and more"); self.ours("tag", "-a", "v0.0.2", "-m", "Nyx 0.0.2"); self.assertIn("Nyx 0.0.2 is in place now.", self.text())
        self.ours("tag", "-d", "v0.0.1", "v0.0.2"); self.serve(); self.assertIn("Which version this is can't be told: this copy of Nyx holds none.", self.text())
        with unittest.mock.patch.object(version, "HERE", self.root / "nothing"): found = version.running(); self.assertEqual(found[:4], ("", None, False, "")); self.assertTrue(found.wrong.startswith("fatal: cannot change to"), found.wrong); self.assertIsNone(version.newer()[0]); self.assertIn("Which version this is can't be told", self.text())
    def test_only_the_press_asks_the_network_and_what_is_new_is_shown(self):
        self.release("v0.0.10", "Nyx 0.0.10\n\nIt tells the time.\nAnd the day."); self.release("v0.0.9", "Nyx 0.0.9")
        for path in ("/", HERE, "/?view=agents", "/?only=example&view=settings"): self.raw(path)
        body = self.text(); self.assertIn("Nyx has not looked for a newer version yet.", body); self.assertNotIn("is out.", body); self.assertEqual(self.fetches(), 0); self.assertIsNone(version.kept(self.home))
        body = self.press(); self.assertEqual(self.fetches(), 1); self.assertRegex(body, r"Nyx last looked \w{3} \d\d \d\d:\d\d\."); self.assertIn("<b>Nyx 0.0.10 is out.</b>", body); self.assertIn("What is new in 0.0.10</summary>", body); self.assertIn("Nyx 0.0.10\n\nIt tells the time.\nAnd the day.</pre>", body)
        self.raw(); self.assertEqual(self.fetches(), 1); self.assertEqual(self.ours("rev-parse", "HEAD"), self.ours("rev-parse", "v0.0.1^{commit}"))   # nothing was installed
    def test_where_none_is_newer_it_says_when_that_was(self):
        body = self.press(); self.assertRegex(body, r"Nyx last looked \w{3} \d\d \d\d:\d\d\. It knows of no newer version than the one that is here\."); self.assertNotIn("is out.", body)
    def test_the_words_of_a_tag_are_text_and_never_those_of_its_commit(self):
        self.release("v0.0.2", "<script>alert(1)</script> and <b>bold</b>\n\n</pre><form>\x1b[31m"); self.press(); body = self.raw(); self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt; and &lt;b&gt;bold&lt;/b&gt;", body); self.assertIn("&lt;/pre&gt;&lt;form&gt;[31m</pre>", body)
        for drawn in ("<script", "<b>bold", "\x1b"): self.assertNotIn(drawn, body)
        self.release("v0.0.3"); body = self.press(); self.assertIn("Nyx 0.0.3 is out.", body); self.assertIn("Its maker wrote nothing about it.", body); self.assertNotIn("words of the commit", body)
        for tag, long, cut in (("v0.0.4", version.LONGEST, False), ("v0.0.5", version.LONGEST + 1, True)):
            with self.subTest(long): self.release(tag, "y" * long); body = self.press(); self.assertEqual(max(map(len, re.findall("y+", body))), version.LONGEST); self.assertEqual(("This is its beginning." in body, f"git show {tag}" in body), (cut, cut))
    def test_what_cannot_be_asked_for_is_said_with_why_and_what_was_known_stays(self):
        self.release("v0.0.2", "It tells the time."); self.press(); self.far.rename(self.root / "gone")
        def says(*reasons):
            body = self.press(); self.assertRegex(body, r"Nyx could not ask whether a newer version is out, \w{3} \d\d \d\d:\d\d: "); self.assertIn("Nyx 0.0.2 is out.", body); self.assertNotIn("knows of no newer version", body)
            for reason in reasons: self.assertIn(reason, body)
            return body
        says("the newest version can't be asked for: fatal:"); self.instead = lambda: (None, "", "git: TimeoutExpired"); says("the newest version can't be asked for: git: TimeoutExpired.")
        self.instead = lambda: (128, "", f"fatal: unable to access 'https://me:sesame{chr(64)}host.example/nyx': gone"); body = says("'https://host.example/nyx': gone"); self.assertNotIn("sesame",body + (self.home.data / version.LOOKED).read_text())
        (self.home.data / ".looked.json.new").mkdir(); body = self.press(); self.assertIn("Whether a newer version is out is not known: the newest version", body); self.assertNotIn("sesame",body); (self.home.data / ".looked.json.new").rmdir()
        self.instead = None; self.ours("remote", "remove", "origin"); says("this copy was cloned from nowhere")
    def test_where_git_does_not_name_the_versions_it_is_not_said_that_none_is_newer(self):
        self.release("v0.0.2", "It tells the time."); self.assertIn("Nyx 0.0.2 is out.", self.press()); real = ops.asked
        def failing(answer, *which): return unittest.mock.patch.object(ops, "asked", lambda *words, **more: answer if all(word in words for word in which) else real(*words, **more))
        for answer in ((None, "", "git: TimeoutExpired"), (128, "", "fatal: detected dubious ownership in repository")):
            for which in (("tag",), ("tag", "--merged")):
                with self.subTest(answer=answer, which=which), failing(answer, *which):
                    body = self.text(); self.assertRegex(body, r"Nyx last looked \w{3} \d\d \d\d:\d\d\."); self.assertIn(f"Whether a newer version is out can't be told now, since the versions this copy knows of can't be read: {answer[2]}.", body)
                    self.assertNotIn("knows of no newer version", body); self.assertNotIn("is out.", body); self.assertIn("Check now", body)
            with self.subTest(answer=answer, which="words"), failing(answer, "for-each-ref"):
                body = self.text(); self.assertIn("Nyx 0.0.2 is out.", body); self.assertIn("What is new in it can't be read now.", body); self.assertNotIn("wrote nothing", body)
        body = self.text(); self.assertIn("Nyx 0.0.2 is out.", body); self.assertNotIn("can't be told now", body)   # once git answers again
    def test_why_git_itself_failed_is_said_and_is_never_taken_for_none(self):
        config = self.copy / ".git/config"; whole = config.read_text(); config.write_text(whole + "[broken\n"); self.serve(); body = self.press(); start = "Which version this is can't be told: git could not tell it when Nyx was started: fatal: bad config"
        self.assertIn(start, body); self.assertRegex(body, r"Nyx could not ask whether a newer version is out, \w{3} \d\d \d\d:\d\d: the newest version can't be asked for: fatal: bad config")
        for untrue in ("holds none", "cloned from nowhere"): self.assertNotIn(untrue, body)
        config.write_text(whole); self.ours("commit", "-q", "--allow-empty", "-m", "more"); self.ours("tag", "-a", "v0.0.2", "-m", "Nyx 0.0.2"); body = self.press()   # another copy, which git can read
        self.assertIn(start, body); self.assertIn("It knows of no newer version", body)
        for untrue in ("This is Nyx", "This is newer", "is in place now", "holds none"): self.assertNotIn(untrue, body)
        self.serve(); self.assertIn("This is Nyx 0.0.2, of ", self.text())
    def test_each_question_git_fails_at_is_told_by_its_own_reason(self):
        def why(*words): code, _, wrong = ops.asked("git", "-C", self.copy, *words); self.assertNotEqual(code, 0, words); return wrong
        objects, head = self.copy / ".git/objects", self.ours("rev-parse", "HEAD"); objects.rename(self.root / "objects"); objects.mkdir()
        self.assertEqual(version.running(), ("", None, False, head, why("tag", "--merged", "HEAD"))); objects.rmdir(); (self.root / "objects").rename(objects)
        self.ours("update-ref", "-d", "HEAD"); self.assertEqual(version.running(), ("", None, False, "", why("rev-parse", "HEAD"))); self.ours("update-ref", "HEAD", head)
        self.assertEqual(version.running(), ("v0.0.1", MADE, False, head, ""))
        with (self.copy / ".git/config").open("a") as config: config.write('[remote "origin"]\n\turl\n')   # git remote alone fails at it
        self.assertEqual(ops.update(self.copy, self.home, lambda line: None), (f"the newest version can't be asked for: {why('remote')}; nothing was updated", False)); self.assertEqual(self.fetches(), 0)
    def test_no_name_or_password_is_in_why_git_failed(self):
        said = (128, "", f"fatal: not a git repository: https://me:sesame{chr(64)}host.example/nyx")   # as git words it is its own, and not the same in each version
        with unittest.mock.patch.object(ops, "asked", lambda *words, **more: said):
            self.serve(); body = self.press(); self.assertEqual(body.count("https://host.example/nyx"), 3); self.assertIn("//host.example/nyx", version.fetched(None))
            for told in (body, version.fetched(None), version.running().wrong, (self.home.data / version.LOOKED).read_text()): self.assertNotIn("sesame", told)
    def test_a_git_remote_that_does_not_answer_is_no_copy_from_nowhere(self):
        real = ops.asked
        with unittest.mock.patch.object(ops, "asked", lambda *words, **more: (None, "", "git: TimeoutExpired") if "remote" in words else real(*words, **more)): body = self.press()
        self.assertIn("the newest version can't be asked for: git: TimeoutExpired.", body); self.assertNotIn("cloned from nowhere", body)

    def test_a_press_without_the_key_does_nothing_and_two_presses_look_once(self):
        self.assertEqual(self.ask("POST", "/look-newer", token="guess")[0], 403); self.assertEqual((self.fetches(), self.server.beside.looks), (0, False))
        go = threading.Event(); self.addCleanup(go.set); self.instead = lambda: (go.wait(20), (0, "", ""))[1]; key = self.key()
        for _ in range(2): self.assertEqual(self.ask("POST", "/look-newer", token=key)[::2], (303, HERE))
        body = self.text(); self.assertIn("Looking for a newer version.", body); self.assertNotIn("Check now", body); self.assertIn('<meta name="renews" content="5">', body); self.assertEqual(self.fetches(), 1)
        go.set(); self.until(lambda: not self.server.beside.looks); body = self.text(); self.assertIn("Check now", body); self.assertNotIn('name="renews"', body); self.assertEqual(self.fetches(), 1)
    def test_a_note_that_cannot_be_read_or_written_is_said(self):
        note = self.home.data / version.LOOKED
        for kept in ('{"at": 17', "", "[]", "3", '{"at": "x", "failed": ""}', '{"at": true, "failed": ""}', '{"at": 1e999, "failed": ""}', '{"at": 0, "failed": ""}', '{"at": 1767268800, "failed": 3}', '{"at": 1767268800}'):
            with self.subTest(kept): note.write_text(kept); self.assertIn("When Nyx last looked for a newer version can't be read.", self.text())
        note.unlink(); (self.home.data / ".looked.json.new").mkdir(); self.assertIn("Whether a newer version is out is not known: what was found could not be written down.", self.press())
        (self.home.data / ".looked.json.new").rmdir(); self.assertIn("It knows of no newer version", self.press())
        with unittest.mock.patch.object(version, "look", side_effect=ValueError("odd")): self.assertIn("is not known: it ended on ValueError.", self.press())
        with unittest.mock.patch.object(self.server.beside, "go", side_effect=RuntimeError("can't start new thread")): self.assertIn(f"is not known: {ui.NOT_BEGUN}.", self.press())
        self.assertIn("It knows of no newer version", self.press())   # and it can be pressed again
    def test_after_an_end_in_the_middle_of_a_look_the_last_whole_note_counts(self):
        self.press(); before = (self.home.data / version.LOOKED).read_text(); first, go = self.server, threading.Event(); self.addCleanup(go.set); self.instead = lambda: (go.wait(20), (1, "", "late"))[1]
        self.ask("POST", "/look-newer", token=self.key()); (self.home.data / ".looked.json.new").write_text('{"at"'); self.serve(); body = self.text()
        self.assertIn("It knows of no newer version", body); self.assertIn("Check now", body); self.assertEqual((self.home.data / version.LOOKED).read_text(), before); go.set(); self.until(lambda: not first.beside.looks)
    def test_it_is_there_while_nyx_is_stopped_and_without_any_application(self):
        service.stop(self.home, "the-owner"); self.assertIn("It knows of no newer version", self.press())
        (self.home.config / "apps").write_text("")
        for path in ("/", "/nothing", "/?view=add", "/?view=applications"): self.assertIn('<a class="tab" href="/?view=settings">Settings</a>', self.ask("GET", path)[1], path)
        body = self.text(); self.assertIn("Version and updates", body); self.assertIn("While the window is closed", body); self.assertEqual(self.fetches(), 1)
    def test_the_switch_leads_back_to_the_page_it_was_pressed_on(self):
        with unittest.mock.patch.object(ops, "stays_on", lambda home, script: ("off", "")), unittest.mock.patch.object(ops, "stay_on", lambda home, script, on: (f"switched {on}", True)):
            body = self.raw(); self.assertIn("Keep going when it is closed", body); self.assertIn('name="app" value=""', body); self.assertIn('name="app" value="example"', ui.staying(self.home, "t", "example")); key = self.key()
            self.assertEqual(self.ask("POST", "/background", token=key, app="", on="yes")[::2], (303, HERE + "&said=switched+True")); self.assertIn('<div class="said" role="status">switched True</div>', self.raw(HERE + "&said=switched+True"))
            self.assertEqual(self.ask("POST", "/background", token=key, app="", on="no", only="example")[2], HERE + "&said=switched+False&only=example")
            self.assertEqual(self.ask("POST", "/background", token=key, app="example", on="yes")[2], "/?only=example&view=launch&said=switched+True")
        with unittest.mock.patch.object(ops, "stay_on", lambda home, script, on: ("no services here", False)): self.assertIn("said=Not+changed%3A+no+services+here", self.ask("POST", "/background", token=key, on="yes")[2])
    def test_a_check_in_a_terminal_is_seen_on_the_page(self):
        said, ok = ops.update(self.copy, self.home, lambda line: None); self.assertEqual((said, ok), ("already at v0.0.1", True)); self.assertEqual(json.loads((self.home.data / version.LOOKED).read_text())["failed"], ""); self.assertIn("It knows of no newer version", self.text())
        self.far.rename(self.root / "gone"); said, ok = ops.update(self.copy, self.home, lambda line: None); self.assertFalse(ok); self.assertRegex(said, r"^the newest version can't be asked for: fatal: .*; nothing was updated$"); self.assertIn("Nyx could not ask whether a newer version is out", self.text())
        self.ours("remote", "remove", "origin"); self.assertEqual(ops.update(self.copy, self.home, lambda line: None), ("this copy was cloned from nowhere (git remote names nothing), so a newer version can't be asked for; nothing was updated", False))
        for name in (version.LOOKED, f".{version.LOOKED}.new"): self.assertTrue(ops.MADE["data"].fullmatch(name), name)   # a purge knows them
    def test_after_an_update_the_page_does_not_say_that_none_was_out(self):
        self.release("v0.0.2", "It tells the time.")
        with unittest.mock.patch.multiple(ops, tested=lambda tree, shown: (0, ""), brought=lambda home, script: ([], True), restarted=lambda home, script: ([], True), refused_settings=lambda home, script: []):   # these have tests of their own
            self.assertEqual(ops.update(self.copy, self.home, lambda line: None), ("now at v0.0.2", True))
        def says(which):
            body = self.text(); self.assertIn(which, body); self.assertRegex(body, r"Nyx last looked \w{3} \d\d \d\d:\d\d\. It knows of no newer version than the one that is here\."); self.assertNotIn("is out.", body); self.assertNotIn("was out", body)
        says("Nyx 0.0.2 is in place now."); self.serve(); says("This is Nyx 0.0.2, of ")   # in the window that was open, and in a new one
    def test_a_later_check_in_a_terminal_goes_before_a_press_that_could_not_be_kept(self):
        self.press(); blocked, note = self.home.data / ".looked.json.new", self.home.data / version.LOOKED; why = "Whether a newer version is out is not known: what was found could not be written down."
        blocked.mkdir(); self.assertIn(why, self.press()); blocked.rmdir(); self.assertIn(why, self.text())   # the note that is there is of the press before
        note.write_text("{"); self.assertIn(why, self.text())   # and one that can't be read tells no time
        self.release("v0.0.2", "It tells the time."); self.assertEqual(version.look(self.home, self.copy), ("", True)); body = self.text()
        self.assertNotIn("is not known", body); self.assertRegex(body, r"Nyx last looked \w{3} \d\d \d\d:\d\d\."); self.assertIn("Nyx 0.0.2 is out.", body)
        blocked.mkdir(); self.assertIn(why, self.press()); blocked.rmdir(); self.far.rename(self.root / "gone"); version.look(self.home, self.copy); self.assertIn("Nyx could not ask whether a newer version is out", self.text())


if __name__ == "__main__":
    unittest.main()
