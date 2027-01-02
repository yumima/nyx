# SPDX-License-Identifier: AGPL-3.0-only
"""The conversation with an application's chief at the page: it is started by Send alone, what is typed is never lost, and it alone may be framed."""
import base64, errno, hashlib, html, http.client, pathlib, re, sqlite3, sys, threading, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import chief, desktop, engines, ledger, service, state, ui
from browser import Browser
import test_chief, test_ui

helpers = lambda of: {name: value for name, value in vars(of).items() if not name.startswith(("test_", "__"))}
Fixture = type("Fixture", (unittest.TestCase,), helpers(test_chief.Fixture) | helpers(test_chief.Chief) | {name: vars(test_ui.Page)[name] for name in ("ask", "token")})
PLAIN = "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'"
HERE, TALK, REFRESH = "/chief?only=example", "/chief?only=example&part=talk", 'http-equiv="refresh"'


class PageChief(Fixture):
    def setUp(self):
        self.served = []; Fixture.setUp(self); self.serve()
    def tearDown(self):
        for one in self.served: self.quiet(one)   # while its folders are there: a stop is a file in them
        Fixture.tearDown(self)
    def serve(self, window=None):
        self.server = ui.server(self.home, 0, window=window); self.port = self.server.server_address[1]
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown); self.served.append(self.server)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    def quiet(self, server):
        """No answer is left under way when a test ends, however it ended."""
        if server.beside.busy(): chief.stop(self.home, "example")
        for one in server.beside.started: one.join(15)
    def headers(self, path):
        conn = Browser(self.server, timeout=10); conn.request("GET", path, None, {}); answer = conn.getresponse(); answer.read(); conn.close()
        return answer.getheader("X-Frame-Options"), answer.getheader("Content-Security-Policy")
    def send(self, text, path="/chief-ask", **more): return self.ask("POST", path, {"token": self.key(), "only": "example", "text": text, **more})
    def key(self): return re.search(r'name="token" value="([^"]+)"', self.ask("GET", HERE)[1])[1]
    def talk(self):
        status, body, _, _ = self.ask("GET", TALK); self.assertEqual(status, 200); self.assertNotIn("<script", body); return body
    def field(self, body): return html.unescape(re.search(r"<textarea[^>]*>\n(.*?)</textarea>", body, re.S)[1])
    def over(self): self.until(lambda: not self.server.beside.busy())
    def long(self, words="LONG"):
        """Send an asking that takes long: the number of the program's child."""
        (self.root / "child").unlink(missing_ok=True); self.assertEqual(self.send(words)[0], 303); return self.child()
    def child(self): self.until((self.root / "child").exists); return int((self.root / "child").read_text())

    def test_it_alone_may_be_framed_and_the_form_never_reloads(self):
        self.assertEqual(self.headers(TALK), ("SAMEORIGIN", PLAIN + "; frame-ancestors 'self'"))
        for path in (HERE, "/chief", "/", "/?only=example", "/?view=new"): self.assertEqual(self.headers(path), ("DENY", f"{PLAIN}; frame-src 'self'; script-src {ui.SOURCES[ui.SCRIPT]}; connect-src 'self'"), path)   # it holds the frame, and stands in none
        for path in ("/?view=needs", "/?view=done", "/?item=nothing"): self.assertEqual(self.headers(path), ("DENY", f"{PLAIN}; script-src {ui.SOURCES[ui.SCRIPT]}; connect-src 'self'"), path)
        for path in ("/?view=system", "/?view=agents"): self.assertEqual(self.headers(path), ("DENY", f"{PLAIN}; script-src {ui.SOURCES[ui.RENEWS]}; connect-src 'self'"), path)
        for path in ("/?view=applications", "/style.css", "/nothing", "/chief-ask", "/chief?only=nobody"): self.assertEqual(self.headers(path), ("DENY", PLAIN), path)
        body = self.ask("GET", HERE)[1]
        self.assertIn('action="/chief-ask"', body); self.assertIn('src="/chief?only=example&amp;part=talk"', body); self.assertNotIn(REFRESH, body); self.assertEqual(body.count("<script"), 1); self.assertEqual(self.field(body), "")
        self.assertNotIn(REFRESH, self.talk()); self.long()
        self.assertIn('<meta http-equiv="refresh" content="2">', self.talk()); self.assertIn("Answering", self.talk()); self.assertNotIn(REFRESH, self.ask("GET", HERE)[1])
        self.assertEqual(self.ask("POST", "/chief-stop", {"token": self.key(), "only": "example"})[0], 303); self.over(); self.assertNotIn(REFRESH, self.talk())
    def test_send_asks_it_once_and_the_answer_is_in_the_talk(self):
        self.ask("GET", HERE); self.talk(); self.assertEqual(self.ran(), 0)   # opening it starts nothing
        self.assertEqual(self.ask("POST", "/chief-ask", {"only": "example", "text": "What is it?"})[0], 403); self.assertEqual(self.ask("POST", "/chief-ask", {"token": "guess", "only": "example", "text": "What is it?"})[0], 403); self.assertEqual(self.ran(), 0)
        status, _, where, _ = self.send("What is it?"); self.assertEqual((status, where), (303, HERE)); self.over()
        body = self.talk(); self.assertIn('<div class="mine">What is it?</div>', body); self.assertIn("--read</p></div>", body); self.assertIn("ready", body); self.assertNotIn("as last fetched", body)
        self.assertEqual((self.ran(), self.counted()), (1, 1)); real = chief.run.main_ref
        with unittest.mock.patch.object(chief.run, "main_ref", lambda path, fetch: (real(path, False)[0], not fetch)): self.send("And now?"); self.over()
        self.assertIn("this is of the main branch as last fetched", self.talk())   # its remote did not answer
        self.assertEqual(self.ask("POST", "/chief-clear", {"token": self.key(), "only": "example"})[2], TALK); self.assertEqual(chief.turns(self.home, "example"), []); self.assertNotIn("What is it?", self.talk())
        self.assertEqual(self.send("x", "/chief-other")[0], 404)
    def test_words_a_title_and_an_answer_are_shown_as_text(self):
        nasty = '<script>alert(1)</script><img src=x onerror=alert(1)>"'
        with unittest.mock.patch.object(chief, "open_item", lambda home, app, id: {"id": "a1", "title": nasty, "branch": "", "address": ""} if id else None), unittest.mock.patch.object(chief, "marks_of", return_value=[]):
            page = self.ask("GET", HERE + "&about=a1")[1]; self.assertIn("About: &lt;script&gt;", page)
            self.assertEqual(self.send(nasty, about="a1")[2], HERE + "&about=a1"); self.over(); refused = self.send(" ", about="a1")[1]
        body = self.talk(); self.assertGreaterEqual(body.count("&lt;img src=x onerror"), 3)   # the title, the words and the answer, which repeats them
        for one in (page, body, refused): self.assertNotIn("<script", one.replace(f"<script>{ui.SCRIPT}</script>", "")); self.assertNotIn("<img", one)
    def test_one_at_a_time_and_the_words_that_were_not_taken_stay(self):
        self.long(); words = "And <b>this</b>?\nSay so."
        with unittest.mock.patch.object(chief, "waiting", return_value=[]), unittest.mock.patch.object(chief, "begin", side_effect=chief.Refused("no such <engine>")): status, body, _, policy = self.send(words)
        self.assertEqual(status, 200); self.assertIn("no such &lt;engine&gt;", body); self.assertEqual(self.field(body), words); self.assertIn("frame-src 'self'", policy); self.assertIn('role="alert"', body)
        status, body, _, _ = self.ask("POST", "/chief-clear", {"token": self.key(), "only": "example"}); self.assertEqual(status, 200); self.assertIn("stop it first", body)
        self.assertIn('content="5;url=chief?only=example&amp;part=talk"', body)   # its own address can't be asked for again
        self.assertEqual(len(chief.turns(self.home, "example")), 1)
    def test_what_is_open_can_be_left_out_and_is_never_of_another_application(self):
        item = self.waiting(); body = self.ask("GET", f"{HERE}&about={item['id']}")[1]; self.assertIn("About: New in", body); self.assertIn(f'name="about" value="{item["id"]}"', body)
        status, body, _, _ = self.send("half a thought", about=item["id"], leave="yes")
        self.assertEqual((status, self.field(body)), (200, "half a thought")); self.assertNotIn("About:", body); self.assertNotIn('name="about"', body); self.assertEqual((self.ran(), self.counted()), (0, 0))
        st = self.home.state(); st.db.execute("update items set app = 'other' where id = ?", (item["id"],)); st.db.close()
        self.assertNotIn("About:", self.ask("GET", f"{HERE}&about={item['id']}")[1])
        self.assertEqual(self.send("What is it?", about=item["id"])[2], HERE); self.over(); self.assertIsNone(chief.turns(self.home, "example")[-1]["about"])
    def test_stop_ends_it_and_it_can_be_sent_again(self):
        child = self.long(); self.assertIn('action="/chief-stop"', self.talk()); self.assertNotIn("Send again", self.talk())
        self.assertEqual(self.ask("POST", "/chief-stop", {"token": self.key(), "only": "example"})[2], TALK); self.over(); self.until(lambda: self.gone(child))
        body = self.talk(); self.assertIn(chief.ENDED["stopped"], body); self.assertIn("Send again", body); (first,) = chief.turns(self.home, "example")
        (self.root / "child").unlink(); again = {"token": self.key(), "only": "example", "turn": first["id"]}
        self.assertEqual(self.ask("POST", "/chief-again", again)[2], TALK); self.child()
        self.assertEqual([turn["words"] for turn in chief.turns(self.home, "example")], ["LONG", "LONG"])
        status, body, _, _ = self.ask("POST", "/chief-again", again); self.assertEqual(status, 200); self.assertIn("one asking at a time", body)   # pressed twice
        status, body, _, _ = self.ask("POST", "/chief-again", again | {"turn": "none"}); self.assertEqual(status, 200); self.assertIn("not kept any more", body); self.assertEqual(self.ran(), 2)
    def test_a_turn_nobody_ended_is_said_as_died(self):
        self.send("What is it?"); self.over(); left = chief.turns(self.home, "example"); chief.write(self.home, "example", [left[0] | {"ended": "", "answer": ""}]); self.server.beside.asked.clear()   # of a Nyx that is gone
        body = self.talk(); self.assertIn(chief.ENDED["died"], body); self.assertIn("Send again", body); self.assertNotIn("Answering", body)
        chief.file_of(self.home, "example").write_text("{"); body = self.talk(); self.assertIn("can&#x27;t be read", body); self.assertIn("nyx chief example --clear", body)
    def test_one_that_begins_while_the_talk_is_read_is_not_said_as_died(self):
        real, looks, key = chief.standing, [], self.key(); self.key = lambda: key   # the page around the frame looks too
        def standing(home, app):
            found = real(home, app); looks.append(found["state"])
            if len(looks) == 1: self.long()   # as from a terminal or a second tab: after the look, and before the turns are read
            return found
        with unittest.mock.patch.object(chief, "standing", standing): body = self.talk()
        self.assertEqual(looks, ["ready", "answering"]); self.assertIn("Answering", body); self.assertIn(REFRESH, body); self.assertIn('action="/chief-stop"', body)
        self.assertNotIn(chief.ENDED["died"], body); self.assertNotIn("Send again", body)
    def test_one_that_begins_and_ends_while_the_talk_is_read_is_said_as_it_ended(self):
        real, looks, key = chief.standing, [], self.key(); self.key = lambda: key   # the page around the frame looks too
        def standing(home, app):
            if looks: chief.stop(home, app); self.over()   # it ended before the second look
            found = real(home, app); looks.append(found["state"])
            if len(looks) == 1: self.long()
            return found
        with unittest.mock.patch.object(chief, "standing", standing): body = self.talk()
        self.assertEqual(looks, ["ready", "ready"]); self.assertIn(chief.ENDED["stopped"], body); self.assertNotIn(chief.ENDED["died"], body); self.assertNotIn(REFRESH, body)
    def test_what_stands_in_the_way_is_said_and_the_words_are_kept(self):
        self.host(app=""); body = html.unescape(self.talk()); self.assertIn("no chief is named", body); self.assertIn('To mend it: <code>chief = "claude-code-strong" under [applications.example]', body)
        self.host(); service.stop(self.home, "the-owner"); self.assertIn("nyx resume", self.talk())
        status, body, _, _ = self.send("What is it?"); self.assertEqual(status, 200); self.assertIn("refused: stopped", body); self.assertIn("nyx resume", body); self.assertEqual((self.field(body), self.ran()), ("What is it?", 0))
        service.resume(self.home, "the-owner")
        with unittest.mock.patch.object(service.ledger, "ready", side_effect=service.ledger.Broken("line 3 is not whole")): status, body, _, _ = self.send("What is it?")
        self.assertEqual((status, self.field(body), self.ran()), (200, "What is it?", 0)); self.assertIn("line 3 is not whole", body)
    def test_a_stop_has_the_mark_of_switched_off_at_its_head(self):
        self.assertIn('<span class="dot fine"></span>ready', self.talk())
        for app in ("example", None):   # of this application alone, and of all
            service.stop(self.home, "the-owner", app)
            for path in (TALK, HERE + "&part=head"): self.assertIn('<span class="dot off"></span>stopped', self.ask("GET", path)[1])
            service.resume(self.home, "the-owner", app)
    def test_a_full_disk_is_said_and_the_words_are_kept(self):
        full, words = OSError(errno.ENOSPC, "No space left on device", "/a/path"), "Half a <b>page</b>\nof thought"
        for where, name, error, why in ((ledger, "append", full, "No space left on device"), (state.State, "start", sqlite3.OperationalError("database or disk is full"), "database or disk is full")):
            with unittest.mock.patch.object(where, name, side_effect=error): status, body, _, policy = self.send(words)
            self.assertEqual((status, self.field(body)), (200, words)); self.assertIn("frame-src 'self'", policy)
            self.assertIn(why + ". Nothing was asked", body); self.assertIn('role="alert"', body); self.assertNotIn("/a/path", body)
        self.assertEqual((self.ran(), chief.turns(self.home, "example")), (0, []))
        self.long(); key = self.key()   # the right to ask was let go
        with unittest.mock.patch.object(pathlib.Path, "touch", side_effect=full): status, body, _, _ = self.ask("POST", "/chief-stop", {"token": key, "only": "example"})
        self.assertEqual(status, 200); self.assertIn("No space left on device. Nothing was stopped", body); self.assertIn("Answering", body); self.assertTrue(self.server.beside.busy())
        chief.stop(self.home, "example"); self.over(); (turn,) = chief.turns(self.home, "example")
        with unittest.mock.patch.object(ledger, "append", side_effect=full): status, body, _, _ = self.ask("POST", "/chief-again", {"token": key, "only": "example", "turn": turn["id"]})
        self.assertEqual(status, 200); self.assertIn("Nothing was asked", body); self.assertIn("LONG", body); self.assertEqual((self.ran(), len(chief.turns(self.home, "example"))), (1, 1))
        with unittest.mock.patch.object(chief, "standing", side_effect=sqlite3.OperationalError("disk I/O error")): body = self.talk()
        self.assertIn("not known", body); self.assertIn("disk I/O error", body); self.assertNotIn(chief.ENDED["died"], body)
    def test_an_answer_that_could_not_be_written_is_shown_with_the_reason(self):
        real = chief.write
        def write(home, app, turns):
            if turns and turns[-1]["ended"]: raise OSError(errno.ENOSPC, "No space left on device")
            real(home, app, turns)
        with unittest.mock.patch.object(chief, "write", write): self.send("What is it?"); self.over()
        self.assertEqual(chief.turns(self.home, "example")[-1]["ended"], ""); body = self.talk()
        self.assertIn("--read</p></div>", body); self.assertIn("the answer could not be kept: OSError", body); self.assertNotIn(chief.ENDED["died"], body); self.assertNotIn("Send again", body)
        self.send("And now?"); self.over(); self.assertNotIn("could not be kept", self.talk())
        self.ask("POST", "/chief-clear", {"token": self.key(), "only": "example"}); self.assertNotIn("--read</div>", self.talk())
    def test_an_answer_that_ends_unwritten_during_the_look_is_shown(self):
        real_write, real_turns, once = chief.write, chief.turns, []
        def write(home, app, turns):
            if turns and turns[-1]["ended"]: raise OSError(errno.ENOSPC, "No space left on device")
            real_write(home, app, turns)
        with unittest.mock.patch.object(chief, "write", write):
            self.long()
            def turns(home, app):
                if not once: once.append(1); chief.stop(home, app); self.over()   # it ends after the page began to be made
                return real_turns(home, app)
            real = chief.standing
            with unittest.mock.patch.object(chief, "turns", turns), unittest.mock.patch.object(chief, "standing", lambda home, app: real(home, app) if once else {**real(home, app), "state": "ready"}): body = self.talk()
        self.assertIn(chief.ENDED["stopped"], body); self.assertNotIn(chief.ENDED["died"], body)
    def test_the_same_form_sent_twice_asks_once(self):
        form = {"once": re.search(r'name="once" value="([^"]+)"', self.ask("GET", HERE)[1])[1]}; real, came, go = chief.begin, [], threading.Event()
        def slow(*given): came.append(1); go.wait(10); return real(*given)
        with unittest.mock.patch.object(chief, "begin", slow):
            answers = []; both = [threading.Thread(target=lambda: answers.append(self.send("What is it?", **form)[:3:2])) for _ in range(2)]
            for one in both: one.start()
            self.until(lambda: came); go.set()
            for one in both: one.join(15)
        self.over(); self.assertEqual(answers, [(303, HERE)] * 2); self.assertEqual((len(came), self.ran(), self.counted()), (1, 1, 1))
        self.assertEqual(self.send("And now?")[0], 303); self.over(); self.assertEqual(self.ran(), 2)   # another form is another asking
    def test_other_words_from_the_same_form_are_not_taken_for_the_ones_before(self):
        self.long(); form = {"once": "0011"}; chief.stop(self.home, "example"); self.over(); self.assertEqual(self.send("LONG", **form)[0], 303)
        self.assertEqual(self.send("LONG, and more", **form)[0], 303); self.assertEqual([one["words"] for one in chief.waiting(self.home, "example")], ["LONG, and more"]); chief.leave(self.home, "example", chief.waiting(self.home, "example")[0]["id"])
    def test_the_same_form_waits_its_turn_after_a_refusal_too(self):
        real, came, go = chief.begin, [], threading.Event()
        def slow(*given):
            came.append(1)
            if len(came) == 1: go.wait(10); raise chief.Refused("the record is in use")
            return real(*given)
        with unittest.mock.patch.object(chief, "begin", slow):
            answers = []; three = [threading.Thread(target=lambda: answers.append(self.send("What is it?", once="0011")[0])) for _ in range(3)]
            for one in three: one.start()
            self.until(lambda: came); go.set()
            for one in three: one.join(15)
        self.over(); self.assertEqual((sorted(answers), len(came), self.ran()), ([200, 303, 303], 2, 1))
    def test_words_for_an_application_that_is_gone_are_given_back(self):
        status, body, _, _ = self.send("A <b>thought</b>", only="nobody", about="a1"); self.assertEqual(status, 404); self.assertIn("A &lt;b&gt;thought&lt;/b&gt;</pre>", body)
        body = self.ask("POST", "/chief-ask", {"token": "old", "only": "example", "text": "x", "about": "a1"})[1]; self.assertIn('href="/chief?only=example&amp;about=a1"', body)
    def test_what_was_said_is_shown_while_the_record_cannot_be_read(self):
        self.send("What is it?"); self.over(); said = chief.turns(self.home, "example")
        with unittest.mock.patch.object(chief, "standing", side_effect=sqlite3.OperationalError("database is locked")):
            body = self.talk(); self.assertIn("--read</p></div>", body); self.assertIn(REFRESH, body)
            chief.write(self.home, "example", [said[0] | {"id": "another", "ended": "", "answer": ""}]); body = self.talk()
        self.assertIn("can&#x27;t be told now", body); self.assertNotIn(chief.ENDED["died"], body); self.assertNotIn("Send again", body)
    def test_work_that_cannot_be_started_lets_the_right_to_ask_go(self):
        with unittest.mock.patch.object(self.server.beside, "go", side_effect=RuntimeError("can't start new thread")): status, body, _, _ = self.send("What is it?")
        self.assertEqual((status, self.field(body), self.ran()), (200, "What is it?", 0)); self.assertIn("could not start the work", body)
        self.assertEqual(self.send("What is it?")[0], 303); self.over(); self.assertEqual(self.ran(), 1)
    def test_closing_while_a_remote_is_waited_for_starts_nothing(self):
        real, came, go = chief.run.main_ref, threading.Event(), threading.Event()
        def slow(path, fetch):
            if fetch: came.set(); go.wait(10)
            return real(path, False)
        with unittest.mock.patch.object(engines, "OVER", threading.Event()), unittest.mock.patch.object(chief.run, "main_ref", slow):
            press = threading.Thread(target=self.send, args=("What is it?",), daemon=True); key = self.key(); press.start(); came.wait(10)
            end = threading.Thread(target=self.server.beside.end); end.start(); self.until(engines.OVER.is_set); go.set(); end.join(15); press.join(15)
        self.assertEqual((self.ran(), self.counted(), chief.turns(self.home, "example")), (0, 0, []))
    def test_a_refused_form_can_be_sent_again(self):
        form = {"once": "0011"}; service.stop(self.home, "the-owner", "example"); self.assertEqual(self.send("And this?", **form)[0], 200); service.resume(self.home, "the-owner", "example")
        self.assertEqual(self.send("And this?", **form)[0], 303)
    def test_what_is_open_is_kept_while_the_record_cannot_be_read(self):
        with unittest.mock.patch.object(chief, "open_item", side_effect=sqlite3.OperationalError("database is locked")):
            status, body, _, _ = self.ask("GET", HERE + "&about=a1"); self.assertEqual(status, 200); self.assertIn("database is locked", body); self.assertIn('name="about" value="a1"', body)
            status, body, _, _ = self.send("Is it safe?", about="a1"); self.assertEqual((status, self.field(body), self.ran()), (200, "Is it safe?", 0)); self.assertIn('name="about" value="a1"', body); self.assertIn("Nothing was asked", body)
    def test_words_sent_from_a_page_of_an_earlier_start_are_given_back(self):
        status, body, _, _ = self.ask("POST", "/chief-ask", {"token": "of an earlier start", "only": "example", "text": "A long <b>thought</b>"})
        self.assertEqual(status, 403); self.assertIn("A long &lt;b&gt;thought&lt;/b&gt;</pre>", body); self.assertIn('href="/chief?only=example"', body); self.assertNotIn(self.key(), body); self.assertNotIn("<form", body); self.assertEqual(self.ran(), 0)
    def test_the_newest_stands_on_top(self):
        self.send("The first"); self.over(); self.send("The second"); self.over(); body = self.talk()
        self.assertLess(body.index('<div class="mine">The second'), body.index('<div class="mine">The first'))
    def test_clear_is_opened_before_it_is_pressed(self):
        self.assertNotIn("chief-clear", self.talk()); self.send("What is it?"); self.over()
        self.assertRegex(self.talk(), r'<details><summary>Clear</summary><form method="post" action="/chief-clear">')   # closed: a press meant for Stop only opens it
    def test_a_refusal_in_the_frame_can_be_read_there(self):
        def policy(path, **form): return self.ask("POST", path, form)[0], "frame-ancestors 'self'" in self.ask("POST", path, form)[3]
        for path in ui.IN_FRAME:
            self.assertEqual(policy(path, token="of an earlier start", only="example"), (403, True)); self.assertEqual(policy(path, token=self.key(), only="nobody"), (404, True))
        self.assertEqual(policy("/chief-ask", token=self.key(), only="nobody"), (404, False)); self.assertEqual(policy("/approve", token="guess"), (403, False))
        self.assertEqual(self.headers("/chief?only=nobody&part=talk")[0], "SAMEORIGIN")
    def test_an_unlisted_name_is_not_found_and_without_one_the_first_listed_is_meant(self):
        for path in ("/chief?only=nobody", "/chief?only=nobody&part=talk"): self.assertEqual(self.ask("GET", path)[0], 404)
        for path in ("/chief-ask", "/chief-again", "/chief-stop", "/chief-clear"): self.assertEqual(self.send("x", path, only="nobody")[0], 404)
        self.assertFalse(any((self.home.data / "chief").glob("*")))
        status, body, _, _ = self.ask("GET", "/chief"); self.assertEqual(status, 200); self.assertIn('src="/chief?only=example&amp;part=talk"', body); self.assertIn('name="only" value="example"', body)
    def entries(self, path):
        """The ways on that every page has, in their order, each (its words, where it leads, is it on): in the header, and at the foot of a home's left column."""
        body = self.ask("GET", path)[1]; self.assertEqual(body.count("<header>"), 1, path); header = re.sub(r"<details.*?</details>", "", "".join(re.search(r'<header>(.*?)</header>(?:.*(<div class="foot">.*?</div>))?', body, re.S).groups("")), flags=re.S)
        return [(words, html.unescape(where), " on" in kind) for kind, where, words in re.findall(r'<a class="tab([^"]*)" href="([^"]*)"[^>]*>(.*?)</a>', header)]
    def test_every_page_has_the_same_few_ways_on_in_one_row_and_a_home_has_none_over_it(self):
        self.waiting(); due = ("1 needs you", "/?only=&view=needs", False)
        for path in ("/", "/chief", "/?view=work", "/?view=needs", "/?view=done", "/nothing"): self.assertEqual(self.entries(path), [("Nyx", "/", False), due, ("Details", "/?view=details", False), ("Settings", "/?view=settings", False)], path)
        for path in (HERE, "/?only=example", "/?only=example&view=work"): self.assertEqual(self.entries(path), [("Nyx", "/?only=example", False), due, ("Details", "/?only=example&view=details", False), ("Settings", "/?only=example&view=settings", False)], path)   # it keeps the choice
        for view in ui.HOOD: self.assertEqual(self.entries(f"/?view={view}"), [("Nyx", "/", False), due, *((ui.HOOD[name], f"/?view={name}", name == ui.TABS[view]) for name in ("agents", "changes", "connections")), ("Search", "/?view=search", False), ("Settings", "/?view=settings", False)], view)   # the tabs stand in the same row
        body = self.ask("GET", HERE)[1]; self.assertIn(f'<body class="home">{ui.FIGURES}<div class="desk"><div class="side"><header>', body); foot = body.split('<div class="foot">')[1].split("</div>")[0]; self.assertIn('action="/stop"', foot); self.assertIn('<input type="hidden" name="only" value="example"></form>', foot)
        for path in ("/?view=system", "/nothing"): self.assertIn('action="/stop"', self.ask("GET", path)[1].split("</header>")[0], path)
        for path, on in ((HERE, "Chat"), ("/?view=new", "New task")):
            body = self.ask("GET", path)[1]; self.assertIn(f'href="{HERE}">{ui.WORDS}Chat</a>', body); self.assertEqual(re.findall(r'<a class="[^"]*\bon" href="[^"]*"><svg.*?</svg>([^<]*)</a>', body.split("</header>")[1]), [on], path)
        (self.home.config / "apps").write_text("")
        for path in ("/", "/chief"): self.assertIn("How to begin", self.ask("GET", path)[1])
    def test_the_details_open_at_the_tab_that_was_open_last(self):
        def leads(path):
            status, _, where, _ = self.ask("GET", path); self.assertEqual(status, 303, path); return where
        self.assertEqual(leads("/?view=details"), "/?view=agents")   # none was
        for view in ui.HOOD: self.ask("GET", f"/?view={view}"); self.ask("GET", "/"); self.ask("GET", "/?view=needs"); self.assertEqual(leads("/?view=details"), f"/?view={view}"); self.assertEqual(leads("/?only=example&view=details"), f"/?only=example&view={view}")
        self.assertEqual(self.ask("GET", leads("/?view=details&only=%3Cb%3E%0d%0aX:y"))[0], 404)   # a name nothing is known by is refused as ever
    def test_a_header_that_cannot_be_read_loses_no_words(self):
        self.host(app="")   # so that what is sent now is not taken
        for error in (sqlite3.OperationalError("database is locked"), OSError(errno.EIO, "Input/output error"), state.Busy(), KeyError("title"), TypeError("not a record")):
            with unittest.mock.patch.object(service, "needs", side_effect=error): status, body, _, _ = self.send("Half a thought")
            self.assertEqual((status, self.field(body)), (200, "Half a thought")); header = body.split("</header>")[0]
            self.assertIn('aria-label="What needs you is not known">?</a>', header); self.assertIn("can&#x27;t be read now", header); self.assertIn('action="/stop"', body.split('<div class="foot">')[1]); self.assertIn("Its work can&#x27;t be read now", body)
    def scripts(self, answer):
        """The scripts a page holds, each of which its policy names by its hash, and nothing else."""
        held = re.findall(r"<script[^>]*>(.*?)</script>", answer[1], re.S); self.assertNotIn("unsafe", answer[3]); self.assertNotRegex(answer[1], r"<[^>]*\son\w+=")
        self.assertEqual(re.findall(r"script-src ([^;]*)", answer[3]), [f"'sha256-{base64.b64encode(hashlib.sha256(one.encode()).digest()).decode()}'" for one in held]); return held
    def test_a_page_holds_the_script_of_its_kind_or_none_and_names_it_by_its_hash(self):
        item = self.waiting()
        for path in (HERE, f"{HERE}&about={item['id']}", "/", "/chief", "/?only=example", f"/?item={item['id']}", *(f"/?view={view}" for view in ui.AT_HOME)): self.assertEqual(self.scripts(self.ask("GET", path)), [ui.SCRIPT], path)
        refused = self.send(" "); self.assertEqual(refused[0], 200); self.assertEqual(self.scripts(refused), [ui.SCRIPT])   # the same page, with why nothing was asked
        for path in (TALK, "/chief?only=nobody", "/nothing", "/style.css", "/?view=add", *(f"/?view={view}" for view in ui.HOOD)):
            answer = self.ask("GET", path); shows = path in ("/?view=system", "/?view=agents")   # these two only show, and change where they stand
            self.assertEqual(self.scripts(answer), [ui.RENEWS] if shows else [], path)
            if shows: self.assertIn(f"; script-src {ui.SOURCES[ui.RENEWS]}; connect-src 'self'", answer[3])
            else: self.assertNotIn("script", answer[3], path)
        for path in (*ui.IN_FRAME, "/chief-ask"): self.assertEqual(self.scripts(self.ask("POST", path, {"token": "guess", "only": "example", "text": "x"})), [], path)
        self.assertEqual(self.scripts(self.ask("POST", "/chief-again", {"token": self.key(), "only": "example", "turn": "none"})), [])   # a refusal in the frame
    def test_enter_is_the_scripts_and_the_form_is_sent_without_it(self):
        for words in ("isComposing", "shiftKey", "keyCode === 229", "event.repeat", "readOnly", "trim()", "focus()", "sessionStorage", "event.persisted", "stop()", "setTimeout(again, 5000)", "/ for commands"): self.assertIn(words, ui.SCRIPT)
        for words in ("data-begin", "preventDefault()", 'if (!page || parts(page) === was) return;', "if (alike(page))", 'location.reload()', "form.dataset.moving", '(about ? " " + (form.dataset.piece || about.value) : "")', "one.value !== one.defaultValue"): self.assertIn(words, ui.SCRIPT)   # a beginning fills the field, and a page is loaded anew only when it became another one, and while nothing is chosen on it
        self.assertNotIn("</", ui.SCRIPT); self.assertNotIn("http", ui.SCRIPT)
        bare = re.sub(r"<script>.*?</script>", "", self.ask("GET", HERE)[1], flags=re.S); self.assertNotIn("/ for commands", bare)   # what a browser without scripts shows
        form = re.search(r'<form class="ask" method="post" action="/chief-ask">.*?</form>', bare, re.S)[0]; self.assertIn("<button>Send</button>", form)
        given = {name: html.unescape(value) for name, value in re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)">', form)}; self.assertEqual(set(given), {"token", "only", "once"})
        for _ in range(2): self.assertEqual(self.ask("POST", "/chief-ask", given | {"text": "What is it?"})[:3:2], (303, HERE))
        self.over(); self.assertEqual(self.ran(), 1); self.assertEqual(self.field(self.ask("GET", HERE)[1]), "")
    def test_it_is_work_that_closing_the_window_ends(self):
        shown = desktop.Shown(self.home); self.serve(shown)
        with unittest.mock.patch.object(engines, "OVER", threading.Event()):
            self.assertEqual(shown.work(), ""); self.long(); self.assertTrue(shown.work())
            chief.stop(self.home, "example"); self.over(); self.until(lambda: shown.work() == "")
            child = self.long(); self.server.beside.end(); self.until(lambda: self.gone(child)); self.assertFalse(self.server.beside.busy())
            self.assertEqual(chief.turns(self.home, "example")[-1]["ended"], "stopped"); self.assertIn(chief.ENDED["stopped"], self.talk())


if __name__ == "__main__":
    unittest.main()
