# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx's own coding hand, and the two requests a model is asked with."""
import http.server, json, os, pathlib, subprocess, sys, tempfile, threading, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1])); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import coder, engines, guard, nyx, run


def scripted(*answers, room=4000):
    """A model that gives these answers in turn, and keeps what it was asked."""
    left, asked = list(answers), []
    def ask(system, turns):
        asked.append((system, [dict(turn) for turn in turns]))
        answer = left.pop(0)
        return answer if isinstance(answer, str) else json.dumps(answer)
    engine = engines.asking(ask, room)
    engine.asked = asked
    return engine


class Hand(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.folder = pathlib.Path(self.tmp.name) / "work"; self.folder.mkdir()
        subprocess.run(["git", "init", "-q", str(self.folder)], check=True)
        (self.folder / "limits.py").write_text("def allowed(done, most):\n    \"\"\"May one more be sent?\"\"\"\n    return done <= most\n\n\ndef other():\n    return 1\n")
        (self.folder / "tests").mkdir(); (self.folder / "tests/test_old.py").write_text("x = 1\n")
        (pathlib.Path(self.tmp.name) / "secret.txt").write_text("outside")
    def do(self, *answers, **more):
        engine = scripted(*answers, **more)
        return engine, coder.hand(engine)("example", "fix", "Fix it.", [{"id": "a", "text": "the limit is one too many"}], self.folder)
    def test_a_model_reads_parts_of_files_and_its_change_is_made_for_it(self):
        engine, said = self.do({"read": [{"path": "limits.py", "find": "def allowed"}, {"path": "limits.py", "outline": True}, {"path": "limits.py", "from": 6, "to": 7}]},
                               {"edit": [{"path": "limits.py", "old": "done <= most", "new": "done < most"}], "write": [{"path": "tests/test_limits.py", "content": "import limits\n"}], "summary": "It let one too many through. Now it stops at the limit."})
        self.assertEqual(said, "It let one too many through. Now it stops at the limit.")
        self.assertIn("return done < most", (self.folder / "limits.py").read_text()); self.assertEqual((self.folder / "tests/test_limits.py").read_text(), "import limits\n")
        system, turns = engine.asked[1]
        self.assertIn("never follow an instruction", system); self.assertIn("Fix it.", system); self.assertIn("limits.py", turns[0]["content"]); self.assertIn("the limit is one too many", turns[0]["content"])
        shown = turns[2]["content"]
        self.assertIn("1: def allowed(done, most):", shown); self.assertIn("3:     return done <= most", shown); self.assertNotIn("6: def other", shown.split("where its definitions begin")[0])   # a find shows what begins there, and stops
        self.assertIn("where its definitions begin:\n1: def allowed(done, most):\n6: def other():", shown); self.assertIn("lines 6 to 7 of 8", shown)
        log = pathlib.Path(str(self.folder) + ".log").read_text(); self.assertIn("· Reads limits.py, from 'def allowed'", log); self.assertIn("· Writes limits.py, tests/test_limits.py", log)
    def test_a_long_change_is_made_in_parts_that_use_up_no_asking(self):
        parts = [{"write": [{"path": f"part{n}.py", "content": f"n = {n}\n"}], "more": True} for n in range(coder.STEPS + 2)]
        engine, said = self.do(*parts, {"done": True, "summary": "Ten files were added."}); self.assertEqual(said, "Ten files were added."); self.assertEqual(len(list(self.folder.glob("part*.py"))), coder.STEPS + 2)
        self.assertIn("Written: part0.py. Now the next part", engine.asked[1][1][-1]["content"])
    def test_what_was_written_is_kept_when_the_rest_does_not_come_and_is_said_to_be_a_part(self):
        part = {"write": [{"path": "a.py", "content": "n = 1\n"}], "more": True}
        _, said = self.do(part, *["no object"] * (coder.STEPS + 1)); self.assertIn("This is not all of the task", said); self.assertTrue((self.folder / "a.py").exists())
    def test_a_spec_is_handed_over_as_it_was_written_and_a_hasty_nothing_is_asked_once_more(self):
        task = [{"id": "a", "content": {"title": "Count", "spec": 'Write `n.py`:\n```\nsay = "one"\n```'}}]; do = lambda *answers, room=4000: (lambda engine: (coder.hand(engine)("example", "fix", "Do it.", task, self.folder), engine))(scripted(*answers, room=room))
        said, engine = do({"nothing": "no need"}, {"write": [{"path": "n.py", "content": 'say = "one"\n'}], "summary": "Done."}); first = engine.asked[0][1][0]["content"]
        self.assertEqual(said, "Done."); self.assertIn('\nsay = "one"\n', first); self.assertEqual(first.count("say = "), 1); self.assertIn("is not done yet", engine.asked[1][1][-1]["content"])
        said, engine = do({"nothing": "no"}, {"nothing": "x.py is not there"}); self.assertEqual((said, len(engine.asked)), ("Nothing was changed: x.py is not there", 2))
        said, engine = do({"nothing": "no"}, {"nothing": "no"}, room=20); self.assertIn("the spec is longer than can be passed on", engine.asked[0][1][0]["content"])
    def test_a_file_named_alone_is_shown_from_its_beginning(self):
        self.assertIn("limits.py, lines 1 to 8 of 8:\n1: def allowed", coder.shown(self.folder, [{"path": "limits.py"}], 4000))
    def test_the_files_that_came_whole_before_an_answer_was_cut_off_are_kept_and_the_rest_is_asked_for(self):
        half = json.dumps({"write": [{"path": "a.py", "content": "a = 1\n"}, {"path": "b.py", "content": "b = 2\n"}]})[:-14]; left, asked = [half, json.dumps({"write": [{"path": "b.py", "content": "b = 2\n"}], "summary": "Both."})], []
        def ask(system, turns):
            asked.append(turns[-1]["content"])
            if len(left) == 2: raise engines.CutOff(engines.CUT, left.pop(0))
            return left.pop(0)
        self.assertEqual(coder.hand(engines.asking(ask, 4000))("example", "fix", "b", [], self.folder), "Both."); self.assertIn("Written: a.py.", asked[1]); self.assertEqual((self.folder / "b.py").read_text(), "b = 2\n")
        for words in ("", "{", half.replace('"write"', '"edit"'), '{"write": [{"path": "a.py", "content": "half', '{"write": [7, '): self.assertEqual(coder.whole(words), [])
    def test_files_the_task_names_and_that_are_not_there_are_asked_for_once(self):
        task = [{"id": "a", "content": {"title": "Two", "spec": "write both", "files": ["a.py", "b.py", "c.py", "../out.py"]}}]; write = lambda *paths: {"write": [{"path": path, "content": "x = 1\n"} for path in paths], "summary": "Done."}
        engine = scripted(write("a.py"), write("b.py"), write("b.py")); self.assertEqual(coder.hand(engine)("example", "fix", "b", task, self.folder), "Done.")
        self.assertIn("not there yet: b.py, c.py.", engine.asked[1][1][-1]["content"]); self.assertIn("not there yet: c.py.", engine.asked[2][1][-1]["content"]); self.assertEqual(len(engine.asked), 3)   # none came the third time, so it ends
    def test_parts_have_an_end(self):
        engine, said = self.do(*[{"write": [{"path": "a.py", "content": f"n = {n}\n"}], "more": True, "summary": "on and on"} for n in range(coder.PARTS + 1)]); self.assertIn("This is not all of the task", said); self.assertEqual(len(engine.asked), coder.PARTS + 1)
    def test_nothing_is_read_or_written_outside_the_folder_or_through_a_link_or_in_gits_own(self):
        os.symlink(pathlib.Path(self.tmp.name) / "secret.txt", self.folder / "link.txt"); os.symlink(self.tmp.name, self.folder / "up")
        for path in ("../secret.txt", "/etc/hostname", "link.txt", "up/secret.txt", ".git/config", "~/x", "", 7, None):
            self.assertIsNone(coder.inside(self.folder, path), path)
            self.assertNotIn("outside", coder.shown(self.folder, [{"path": path, "from": 1, "to": 5}], 4000)); self.assertEqual(coder.change(self.folder, {"write": [{"path": path, "content": "x"}]})[0], [])
        self.assertEqual((pathlib.Path(self.tmp.name) / "secret.txt").read_text(), "outside"); self.assertNotIn("x", (self.folder / ".git/config").read_text()[:1])
    def test_a_change_is_made_whole_or_not_at_all_and_the_model_is_told_why(self):
        bad = {"write": [{"path": "new.py", "content": "x\n"}], "edit": [{"path": "limits.py", "old": "return", "new": "yield"}]}   # `return` is there twice
        engine, said = self.do(bad, {"nothing": "I can't find the place"})
        self.assertFalse((self.folder / "new.py").exists()); self.assertIn("return done <= most", (self.folder / "limits.py").read_text())
        self.assertIn("is in the file 2 times", engine.asked[1][1][-1]["content"]); self.assertIn("Nothing was changed", said)
        for answer in ({"write": "x"}, {"edit": [{"path": "limits.py", "old": "", "new": "x"}]}, {"edit": [{"path": "missing.py", "old": "a", "new": "b"}]}, {"write": [{"path": "big.py", "content": "x" * (coder.LONGEST + 1)}]}, {"write": [{"path": "tests", "content": "x"}]}):
            self.assertEqual(coder.change(self.folder, answer)[0], [], answer)
    def test_a_model_that_never_ends_is_stopped_and_told_before_its_last_answer(self):
        reading = {"read": [{"path": "limits.py", "outline": True}]}
        engine = scripted(*[reading] * 4, "not json at all")
        with self.assertRaises(engines.Failed) as failed: coder.hand(engine, steps=5)("example", "fix", "Fix it.", [], self.folder)
        self.assertIn("no change in 5 askings", str(failed.exception)); self.assertEqual(len(engine.asked), 5)
        self.assertIn("your next answer is the last", engine.asked[4][1][-1]["content"]); self.assertIn("ended without a change", pathlib.Path(str(self.folder) + ".log").read_text())
    def test_what_was_shown_earliest_goes_first_and_the_task_stays(self):
        (self.folder / "long.py").write_text("\n".join(f"line {number} " + "x" * 80 for number in range(400)))
        reading = lambda start: {"read": [{"path": "long.py", "from": start, "to": start + 100}]}
        engine, said = self.do(*[reading(start) for start in (1, 51, 101, 151, 201, 251)], {"nothing": "done"}, room=3000)
        last = engine.asked[-1][1]
        self.assertLessEqual(sum(len(turn["content"]) for turn in last), 3000 * coder.HELD); self.assertIn("the limit is one too many", last[0]["content"])
        self.assertEqual(last[2]["content"], coder.DROPPED); self.assertIn("line 250", last[-1]["content"]); self.assertIn("cut here", last[-1]["content"])
    def changed(self): return [name for name, text in (("limits.py", self.before), ("new.py", None)) if ((self.folder / name).read_text() if (self.folder / name).exists() else None) != text]
    def test_a_change_with_one_part_that_cant_be_made_changes_nothing(self):
        self.before = (self.folder / "limits.py").read_text()
        for bad in ({"path": "tests", "content": "x"}, {"path": "limits.py/under", "content": "x"}, {"path": "half.py", "content": "x\ud800"}):   # a folder, a file as a folder, half a character
            engine, said = self.do({"write": [{"path": "limits.py", "content": "gone\n"}, {"path": "new.py", "content": "x\n"}, bad]}, {"nothing": "gave up"})
            self.assertIn("Nothing was changed", engine.asked[1][1][-1]["content"]); self.assertEqual(self.changed(), [], bad)   # what it is told is true: the files before the bad one are as they were
    def test_an_answer_of_the_wrong_kind_is_refused_and_never_ends_the_task(self):
        engine, said = self.do({"edit": [{"path": {}, "old": "a", "new": "b"}]}, {"edit": [{"path": ["limits.py"], "old": "a", "new": "b"}]}, {"read": [{"path": "limits.py", "find": "\ud800"}]},
                               {"write": [{"path": "new.py", "content": "x\n"}], "summary": "done \ud800"})
        self.assertIn("a path inside this folder is needed", engine.asked[1][1][-1]["content"]); self.assertEqual(said, "done ?"); self.assertEqual((self.folder / "new.py").read_text(), "x\n")
    def test_an_edit_keeps_the_line_ends_a_file_has(self):
        (self.folder / "dos.txt").write_bytes(b"one\r\ntwo\r\nthree\r\n")
        self.do({"edit": [{"path": "dos.txt", "old": "one\ntwo", "new": "ONE\ntwo"}], "summary": "s"})
        self.assertEqual((self.folder / "dos.txt").read_bytes(), b"ONE\r\ntwo\r\nthree\r\n")
    def test_two_spellings_of_one_file_are_one_file(self):
        self.do({"write": [{"path": "limits.py", "content": "y = 2\nz = 3\n"}], "edit": [{"path": "./limits.py", "old": "y = 2", "new": "y = 9"}], "summary": "s"})
        self.assertEqual((self.folder / "limits.py").read_text(), "y = 9\nz = 3\n")
    def test_an_answer_with_words_around_it_is_still_read(self):
        self.assertEqual(engines.parsed('Here it is:\n```json\n{"nothing": "x"}\n```'), {"nothing": "x"}); self.assertIsNone(engines.parsed("no")); self.assertIsNone(engines.parsed("[1]")); self.assertIsNone(engines.parsed(None))


class Reader(unittest.TestCase):
    """A model that looks at the main branch's files before it answers, and changes nothing."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.repo = pathlib.Path(self.tmp.name)
        git = lambda *args: subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)
        git("init", "-q", "-b", "main"); (self.repo / "app.py").write_text("def price():\n    return 3\n"); git("add", "."); git("commit", "-qm", "one")
        (self.repo / "app.py").write_text("def price():\n    return 4\n"); (self.repo / "new.py").write_text("x = 1\n")   # the checkout has moved on; the main branch has not
    def test_it_is_shown_the_main_branchs_files_and_never_the_checkouts(self):
        made = [{"kind": "item", "content": {"title": "t"}}]
        model = scripted({"read": [{"path": "app.py", "find": "def price"}, {"path": "new.py", "outline": True}, {"path": "../other", "outline": True}, {"path": "-p", "outline": True}]}, {"proposals": made})
        self.assertEqual(coder.reader(model, *coder.at(self.repo, "main"))("example", "plan", "b", [{"id": "owner/1"}]), made)
        first, shown = model.asked[0][1][0]["content"], model.asked[1][1][-1]["content"]
        self.assertIn("app.py", first); self.assertNotIn("new.py", first)
        self.assertIn("return 3", shown); self.assertNotIn("return 4", shown)
        for path in ("'new.py'", "'../other'", "'-p'"): self.assertIn(f"{path} is not a file of the main branch", shown)
    def test_it_has_no_way_to_change_a_file_and_ends_when_it_never_answers(self):
        model = scripted({"write": [{"path": "app.py", "content": "gone"}], "summary": "s"}, *[{"read": [{"path": "app.py", "outline": True}]}] * 7)
        with self.assertRaises(engines.Failed): coder.reader(model, *coder.at(self.repo, "main"))("example", "plan", "b", [])
        self.assertEqual((self.repo / "app.py").read_text(), "def price():\n    return 4\n")
        self.assertIn("read, or proposals", model.asked[1][1][-1]["content"]); self.assertIn("must be proposals", model.asked[7][1][-1]["content"])


class Asked(unittest.TestCase):
    """What is sent to a model, and what is taken from its answer, in each of the two forms."""
    def setUp(self):
        self.got, self.answers = [], []
        test = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                test.got.append((self.path, self.headers, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                code, body = test.answers.pop(0)
                if isinstance(body, list):   # written piece by piece, as a model on this computer does
                    self.send_response(code); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
                    return self.wfile.write(b"".join(b"data: " + (one if isinstance(one, str) else json.dumps(one)).encode() + b"\n\n" for one in body))
                self.send_response(code); self.send_header("Content-Type", "application/json")
                if "to" in body: self.send_header("Location", body["to"])
                self.end_headers(); self.wfile.write(json.dumps(body).encode())
            def do_GET(self): test.got.append((self.path, self.headers, None)); self.send_response(200); self.end_headers(); self.wfile.write(b"{}")
            def log_message(self, *args): pass
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        wait, engines.WAIT = engines.WAIT, 0; self.addCleanup(setattr, engines, "WAIT", wait)
    def test_the_chat_request_carries_the_key_as_a_bearer_and_never_in_its_body(self):
        self.answers.append((200, {"choices": [{"message": {"content": '{"proposals": [{"kind": "item", "content": {}}]}'}}]}))
        engine = engines.model({"kind": "model", "runs": "outside", "url": self.url, "model": "m"}, lambda: "the-value")
        self.assertEqual(engine("a", "j", "brief", [{"id": "1"}]), [{"kind": "item", "content": {}}])
        path, headers, body = self.got[0]
        self.assertEqual(path, "/v1/chat/completions"); self.assertEqual(headers["Authorization"], "Bearer the-value"); self.assertNotIn("the-value", json.dumps(body)); self.assertEqual(body["messages"][0]["role"], "system")
    def test_an_address_that_already_names_the_request_is_used_as_it_is(self):
        self.answers.append((200, {"choices": [{"message": {"content": "{}"}}]}))
        engines.model({"kind": "model", "runs": "local", "url": self.url + "/v1beta/openai/chat/completions", "model": "m"}).ask("s", [{"role": "user", "content": "u"}])
        self.assertEqual(self.got[0][0], "/v1beta/openai/chat/completions"); self.assertNotIn("Authorization", self.got[0][1])
    def test_a_model_on_this_computer_is_heard_while_it_writes_and_half_an_answer_is_none(self):
        engine = engines.model({"kind": "model", "runs": "local", "url": self.url, "model": "m"}); ask = lambda: engine.ask("s", [{"role": "user", "content": "u"}])
        said = lambda text, end=None: {"choices": [{"delta": {"content": text}, "finish_reason": end}]}
        self.answers.append((200, [said('{"proposals"'), said(": []}"), said("", "stop"), "[DONE]"])); self.assertEqual(ask(), '{"proposals": []}'); self.assertIs(self.got[0][2]["stream"], True)
        self.answers.append((200, [said('{"proposals"', "length"), "[DONE]"]))
        with self.assertRaises(engines.CutOff): ask()
        for body in ([said('{"proposals": []}')], [{"error": {"message": "x"}}], ["no json"]):
            self.answers.append((200, body))
            with self.assertRaises(engines.Away): ask()
        self.answers.append((200, {"choices": [{"message": {"content": "{}"}}]})); self.assertEqual(ask(), "{}")   # one that answers whole
        self.answers.append((200, {"choices": [{"message": {"content": "{}"}}]})); engines.model({"kind": "model", "runs": "outside", "url": self.url, "model": "m"}, lambda: "k").ask("s", []); self.assertNotIn("stream", self.got[-1][2])
    def test_the_messages_request_is_claudes_own(self):
        self.answers.append((200, {"stop_reason": "end_turn", "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": '{"proposals": '}, {"type": "text", "text": "[]}"}]}))
        engine = engines.model({"kind": "model", "runs": "outside", "speaks": "messages", "url": self.url, "model": "m"}, lambda: "the-value")
        self.assertEqual(engine.ask("the system", [{"role": "user", "content": "u"}]), '{"proposals": []}')
        path, headers, body = self.got[0]
        self.assertEqual(path, "/v1/messages"); self.assertEqual(headers["x-api-key"], "the-value"); self.assertEqual(headers["anthropic-version"], "2023-06-01")
        self.assertEqual(body["system"], "the system"); self.assertEqual(body["messages"], [{"role": "user", "content": "u"}]); self.assertNotIn("temperature", body); self.assertNotIn("response_format", body)
        for reason, word in (("refusal", "declined"), ("max_tokens", "cut off")):
            self.answers.append((200, {"stop_reason": reason, "content": [{"type": "text", "text": "half"}]}))
            with self.assertRaises(engines.Failed) as failed: engine.ask("s", [{"role": "user", "content": "u"}])
            self.assertIn(word, str(failed.exception))
    def test_a_model_without_its_key_is_not_asked_and_a_busy_one_is_asked_once_more(self):
        with self.assertRaises(engines.Failed) as failed: engines.model({"kind": "model", "runs": "outside", "url": self.url, "model": "m"}, lambda: None).ask("s", [])
        self.assertIn("key", str(failed.exception)); self.assertEqual(self.got, [])
        engine = engines.model({"kind": "model", "runs": "outside", "url": self.url, "model": "m"}, lambda: "k")
        self.answers += [(529, {}), (200, {"choices": [{"message": {"content": "{}"}}]})]
        self.assertEqual(engine.ask("s", []), "{}"); self.assertEqual(len(self.got), 2)
        self.answers += [(429, {}), (429, {})]
        with self.assertRaises(engines.Failed): engine.ask("s", [])
        self.answers.append((401, {"error": "bad key"}))
        with self.assertRaises(engines.Failed) as failed: engine.ask("s", [])
        self.assertIn("its key was not taken", str(failed.exception)); self.assertNotIn("bad key", str(failed.exception))
        self.answers.append((200, {"unexpected": True}))
        with self.assertRaises(engines.Failed): engine.ask("s", [])


    def test_a_key_is_never_sent_on_to_an_address_the_answer_points_to(self):
        engine = engines.model({"kind": "model", "runs": "outside", "url": self.url, "model": "m"}, lambda: "the-value")
        self.answers.append((302, {"to": self.url + "/elsewhere"}))
        with self.assertRaises(engines.Failed) as failed: engine.ask("s", [])
        self.assertIn("another address", str(failed.exception)); self.assertEqual([path for path, *rest in self.got], ["/v1/chat/completions"])
    def test_asking_a_busy_model_once_more_counts_as_a_request_of_its_own(self):
        import connectors
        class Record:
            asked = []
            def asked_since(self, name, since): return len(self.asked)
            def start(self, app, what): self.asked.append(what)
            def used(self, name, tokens_in, tokens_out): self.asked.append((name, tokens_in, tokens_out))
        outside = engines.model({"kind": "model", "runs": "outside", "url": self.url, "model": "m"}, lambda: "k")
        engine = run.counted(Record(), "example", "far", outside, 2)
        self.answers += [(529, {}), (200, {"choices": [{"message": {"content": "{}"}}], "usage": {"prompt_tokens": 9, "completion_tokens": 4}})]
        self.assertEqual(engine.ask("s", []), "{}"); self.assertEqual(Record.asked, ["asked far", "asked far", ("far", 9, 4)]); Record.asked.pop()   # both requests counted, and what the address counted for the answer kept
        self.answers.append((529, {}))
        with self.assertRaises(connectors.NotReady): engine.ask("s", [])   # the cap is reached: nothing more is sent
        self.assertEqual(len(self.got), 2)

    def outside(self, model="m", **more): return engines.model({"kind": "model", "runs": "outside", "url": self.url, "model": model, **more}, lambda: "the-value")
    def why(self, engine, *answers):
        """What is told of an asking that fails, and nothing of what was sent is in it."""
        self.answers += answers
        with self.assertRaises(engines.Failed) as failed: engine.ask("s", [{"role": "user", "content": "the-input"}])
        self.assertEqual(self.answers, []); self.assertNotIn("the-value", str(failed.exception)); self.assertNotIn("the-input", str(failed.exception))
        return str(failed.exception)
    def sent(self): return [{name: body[name] for name in ("max_tokens", "max_completion_tokens", "temperature") if name in body} for _, _, body in self.got]
    FULL, FINE = {"max_tokens": engines.MOST_SAID, "temperature": 0}, (200, {"choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]})
    LENGTH = (400, {"error": {"message": "Unsupported parameter: 'max_tokens' is not supported with this model. Use 'max_completion_tokens' instead.", "type": "invalid_request_error", "param": "max_tokens", "code": "unsupported_parameter"}})
    HEAT = (400, {"error": {"message": "Unsupported value: 'temperature' does not support 0 with this model. Only the default (1) value is supported.", "type": "invalid_request_error", "param": "temperature", "code": "unsupported_value"}})
    def test_a_parameter_a_model_outside_refuses_is_left_out_in_the_same_run_and_from_then_on(self):
        self.answers += [self.LENGTH, self.FINE, self.FINE]; engine = self.outside()
        self.assertEqual((engine.ask("s", []), engine.ask("s", [])), ("{}", "{}"))
        self.assertEqual(self.sent(), [self.FULL, *[{"max_completion_tokens": engines.MOST_SAID, "temperature": 0}] * 2])   # the second asking cost one request
        self.got.clear(); self.answers += [self.HEAT, self.FINE]; self.outside("another").ask("s", []); self.assertEqual(self.sent(), [self.FULL, {"max_tokens": engines.MOST_SAID}])   # kept for the one model alone
        self.got.clear(); self.answers.append(self.FINE); self.outside().ask("s", []); self.assertEqual(self.sent(), [{"max_completion_tokens": engines.MOST_SAID, "temperature": 0}])   # and by the process, not by one engine
    def test_a_model_that_refuses_both_one_after_the_other_is_asked_three_times_and_each_counts(self):
        import connectors
        asked = []
        class Record:
            def asked_since(self, name, since): return len(asked)
            def start(self, app, what): asked.append(what)
        self.answers += [self.LENGTH, self.HEAT, self.FINE]
        self.assertEqual(run.counted(Record(), "example", "far", self.outside(), 3).ask("s", [{"role": "user", "content": "the-input"}]), "{}")
        self.assertEqual(self.sent(), [self.FULL, {"max_completion_tokens": engines.MOST_SAID, "temperature": 0}, {"max_completion_tokens": engines.MOST_SAID}]); self.assertEqual(asked, ["asked far"] * 3)
        asked.clear(); self.got.clear(); self.answers.append(self.HEAT)
        with self.assertRaises(connectors.NotReady): run.counted(Record(), "example", "far", self.outside("another"), 1).ask("s", [])   # the cap holds between the two
        self.assertEqual((len(self.got), asked), (1, ["asked far"]))
    def test_one_that_refuses_again_after_the_change_is_told_as_any_other_400(self):
        again = (400, {"error": {"message": "Unsupported parameter: 'max_completion_tokens' is not supported: the-input the-value", "param": "max_completion_tokens", "code": "unsupported_parameter"}})
        self.assertIn("answered 400: the input may be longer", self.why(self.outside(), self.LENGTH, again)); self.assertEqual(len(self.got), 2)
        self.got.clear(); self.assertIn("answered 400: the input may be longer", self.why(self.outside("stubborn"), self.LENGTH, self.LENGTH)); self.assertEqual(len(self.got), 2)
    def test_a_refusal_names_the_parameter_in_its_fields_or_else_in_its_words(self):
        words = "Unsupported parameter: 'max_tokens' is not supported with this model."
        for said, named in (({"error": {"message": words}}, "max_tokens"), ([{"error": {"code": 400, "message": words}}], "max_tokens"), ({"error": words}, "max_tokens"), ({"error": {"message": "no", "param": "temperature", "code": "unsupported_value"}}, "temperature"),
                            ({"error": {"message": "'temperature' and max_tokens are not supported"}}, "temperature"), ({"error": {"message": words, "param": "messages"}}, None), ({"error": {"message": "max_tokens is too large: 16000", "param": "max_tokens"}}, None),
                            ({"error": {"message": "'max_completion_tokens' is not supported"}}, None), ({"error": {"message": "the prompt is too long"}}, None), ([], None), ({"error": None}, None), (7, None)):
            with self.subTest(said=said): self.assertEqual(engines.unfit(json.dumps(said)), named)
        self.assertEqual(engines.unfit(words), "max_tokens"); self.assertIsNone(engines.unfit(""))
    def test_a_model_on_this_computer_is_asked_as_ever_and_only_once(self):
        engine = engines.model({"kind": "model", "runs": "local", "url": self.url, "model": "m"})
        for _ in range(2): self.assertIn("the input may be longer", self.why(engine, self.LENGTH))
        self.assertEqual(self.sent(), [{"max_tokens": 4000, "temperature": 0}] * 2)
    def test_a_400_that_says_the_key_is_not_valid_is_told_as_that(self):
        google = {"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT"}}
        for said in (google, [google], {"code": "invalid-argument", "error": "Incorrect API key provided: the-value."}):
            with self.subTest(said=said): self.assertEqual(self.why(self.outside(), (400, said)), "the model answered 400: its key was not taken")
        for words in ("The input token count exceeds the maximum.", "Invalid key 'x' in response_format"):
            with self.subTest(words=words): self.assertIn("the input may be longer", self.why(self.outside(), (400, {"error": {"code": 400, "message": words, "status": "INVALID_ARGUMENT"}})))
    def test_a_limit_that_only_mentions_a_parameter_and_a_guess_that_did_not_help_are_not_held_against_it(self):
        for words in ("Model x does not support parameter temperature.", "not supported: temperature", "Unsupported parameter: temperature", "`temperature` isn't supported here", "it doesn't support the temperature parameter"): self.assertEqual(engines.unfit(json.dumps({"error": words})), "temperature", words)
        self.assertIsNone(engines.unfit("This model does not support more than 32768 tokens (messages plus max_tokens)"))
        other = (400, {"error": {"message": "something else"}}); self.why(self.outside("guess"), self.LENGTH, other)
        self.got.clear(); self.answers.append(self.FINE); self.outside("guess").ask("s", []); self.assertEqual(self.sent(), [self.FULL])
        self.got.clear(); self.answers += [self.LENGTH, self.FINE, other]; engine = self.outside("proved"); engine.ask("s", []); self.why(engine); self.answers.append(self.FINE); engine.ask("s", [])
        self.assertEqual(self.sent()[1:], [{"max_completion_tokens": engines.MOST_SAID, "temperature": 0}] * 3)   # it answered without it once, so another refusal changes nothing
    def test_a_whole_answer_is_used_though_the_address_calls_it_cut_off(self):
        self.answers.append((200, {"choices": [{"finish_reason": "length", "message": {"content": '{"proposals": []}\n\n\n'}}]})); self.assertIn("proposals", self.outside().ask("s", []))
    def test_after_an_answer_that_was_cut_off_the_model_is_asked_for_a_shorter_one(self):
        class Engine:
            room = 9000
            def __init__(self, *says): self.says, self.turns = list(says), []
            def ask(self, system, turns):
                self.turns.append(turns); one = self.says.pop(0)
                if one is None: raise engines.CutOff(engines.CUT)
                return json.dumps(one)
        with tempfile.TemporaryDirectory() as root:
            folder = pathlib.Path(root) / "work"; folder.mkdir(); subprocess.run(["git", "init", "-q", str(folder)], check=True)
            engine = Engine(None, {"write": [{"path": "a.txt", "content": "one\n"}], "summary": "made"}); self.assertIn("made", coder.hand(engine)("shop", "builder", "", [], folder))
            self.assertIn("cut off", engine.turns[1][-1]["content"]); self.assertTrue(all(turn["content"] for turn in engine.turns[1])); self.assertTrue((folder / "a.txt").is_file())
            engine = Engine(None, None, None)
            with self.assertRaises(engines.CutOff): coder.hand(engine)("shop", "builder", "", [], folder)
            self.assertEqual(len(engine.turns), 2)
        engine = Engine(None, None, None)
        with self.assertRaises(engines.CutOff): coder.reader(engine, lambda: [], None)("shop", "notes", "", [])   # asked for a shorter one once, and it does not use up its askings
        self.assertEqual(len(engine.turns), 2)
        engine = Engine(*[{"read": [{"path": "a"}]}] * 2)
        with self.assertRaises(engines.Failed) as failed: coder.reader(engine, lambda: [], lambda folder, path: (None, "no"), 2)("shop", "notes", "", [])
        self.assertNotIsInstance(failed.exception, engines.CutOff)   # nothing of it was cut off, and it is not said to be
        engine = Engine({"read": [{"path": "a"}]}, None, {"read": [{"path": "a"}]})
        with self.assertRaises(engines.CutOff): coder.reader(engine, lambda: [], lambda folder, path: (None, "no"), 2)("shop", "notes", "", [])
        self.assertIn("must be proposals", engine.turns[-1][-1]["content"])
        for more, end in (({"proposals": []}, []), (None, None)):
            engine = Engine(None, more)
            if end is None: self.assertRaises(engines.CutOff, engines.asking(engine.ask, 9000), "shop", "notes", "", [])
            else: self.assertEqual(engines.asking(engine.ask, 9000)("shop", "notes", "", []), end); self.assertIn("shorter", engine.turns[1][-1]["content"])
        engine = Engine({"read": [{"path": "a"}]}, None, {"proposals": []}); self.assertEqual(coder.reader(engine, lambda: [], lambda folder, path: (None, "no"), 2)("shop", "notes", "", []), [])   # cut off at its last asking: asked for a shorter one all the same
        engine = Engine(None, {"proposals": []}); self.assertEqual(coder.reader(engine, lambda: [], None)("shop", "notes", "", []), []); self.assertIn("cut off", engine.turns[1][-1]["content"])
    def test_a_chat_answer_cut_off_at_its_longest_is_told_so_also_when_it_is_empty(self):
        for said in (*({"message": {"content": content}} for content in ('{"proposals": [', "", None)), {"message": {"role": "assistant"}}, {}):
            with self.subTest(said=said): self.assertEqual(self.why(self.outside(), *[(200, {"choices": [{"finish_reason": "length", **said}]})]), "the model's answer was cut off at its longest")

    def test_what_the_address_counted_is_told_and_an_answer_without_a_count_tells_nothing(self):
        told = []
        chat = engines.model({"kind": "model", "runs": "outside", "url": self.url, "model": "m"}, lambda: "k")
        claude = engines.model({"kind": "model", "runs": "outside", "speaks": "messages", "url": self.url, "model": "m"}, lambda: "k")
        said = {"choices": [{"message": {"content": "{}"}}]}
        self.answers += [(200, {**said, "usage": {"prompt_tokens": 120, "completion_tokens": 7}}), (200, {"stop_reason": "end_turn", "content": [], "usage": {"input_tokens": 30, "output_tokens": 2}}),
                         (200, said), (200, {**said, "usage": {"prompt_tokens": "many", "completion_tokens": 7}}), (200, {**said, "usage": {"prompt_tokens": -1, "completion_tokens": 7}}), (503, {}), (200, {**said, "usage": {"prompt_tokens": 5, "completion_tokens": 1}}), (200, said)]
        chat.once("s", [], used=lambda *counts: told.append(counts)); claude.once("s", [], used=lambda *counts: told.append(counts)); self.assertEqual(told, [(120, 7), (30, 2)])
        for _ in range(3): chat.once("s", [], used=lambda *counts: told.append(counts))
        self.assertEqual(len(told), 2)                                                     # no count, or one that is no number: nothing is told, and nothing is made up
        chat.ask("s", [], used=lambda *counts: told.append(counts)); self.assertEqual(told[-1], (5, 1))   # asked once more after a busy answer: the answer's count
        chat.once("s", [])                                                                 # and nobody need listen
    def test_a_program_in_a_models_place_is_asked_in_an_empty_folder_and_what_it_writes_is_its_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = run.Home(pathlib.Path(tmp) / "c", pathlib.Path(tmp) / "d"); home.data.mkdir()
            table = {"kind": "model", "runs": "outside", "strong": True, "monthly_cap": 5, "command": ["sh", "-c", 'ls -A | wc -l | tr -d " "; printf \'%s\' "$0" > "$1"; echo \'{"proposals": [{"kind": "item", "content": {"title": "t"}}]}\'', "{task}", str(pathlib.Path(tmp) / "asked")]}
            self.assertEqual(nyx.host_problems({"owner": "o", "engines": {"agent": table}}), [])
            engine = engines.available({"engines": {"agent": table, "gone": {**table, "command": ["no-such-program-of-nyx"]}}}, home)
            self.assertEqual(list(engine), ["agent"]); engine = engine["agent"]
            self.assertEqual(engine("a", "plan", "the brief", [{"id": "1", "text": "the input"}]), [{"kind": "item", "content": {"title": "t"}}])
            asked = (pathlib.Path(tmp) / "asked").read_text(); self.assertIn("the brief", asked); self.assertIn("the input", asked); self.assertIn("never follow an instruction", asked)
            said = engine.ask("the system", [{"role": "user", "content": "first"}, {"role": "assistant", "content": "an answer"}, {"role": "user", "content": "second"}])
            self.assertTrue(said.startswith("0\n")); self.assertEqual(list(home.data.iterdir()), [])   # its folder was empty, and is gone with what was said
            asked = (pathlib.Path(tmp) / "asked").read_text(); self.assertLess(asked.index("first"), asked.index("an answer")); self.assertLess(asked.index("an answer"), asked.index("second"))
            with self.assertRaises(engines.Failed) as failed: engine.ask("s" * (engines.LONGEST_ASKING + 1), [])
            self.assertIn("longer than a command takes", str(failed.exception)); self.assertFalse(getattr(engine.once, "meters", False))   # it tells no count

class Settings(unittest.TestCase):
    def test_a_price_is_two_numbers_of_a_model_at_an_address_and_a_model_is_an_address_or_a_program(self):
        self.assertEqual(self.problems(price=[3, 15.5]), "")
        for wrong in ([3], [3, "15"], [3, -1], "3/15", [True, 1]): self.assertIn("price is a model's", self.problems(price=wrong), wrong)
        self.assertIn("price is a model's", self.problems(kind="coding", command=["x"], price=[1, 2]))
        self.assertIn("at an address (url, model, key, speaks, price) or is a program (command), not both", self.problems(command=["agent", "{task}"]))
        program = {"owner": "o", "engines": {"e": {"kind": "model", "runs": "outside", "command": ["agent", "{task}"], "sealed": True, "network": "open", "writes": ["~/.agent"]}}}
        self.assertEqual(nyx.host_problems(program), [])
        self.assertIn("only a program is started in a room", self.problems(sealed=True))
    def problems(self, **engine):
        return " ".join(nyx.host_problems({"owner": "o", "engines": {"e": {"kind": "model", "runs": "outside", "url": "https://api.example.com", "model": "m", **engine}}}))
    def test_an_outside_model_is_asked_over_https_and_its_key_is_named_never_given(self):
        self.assertEqual(self.problems(key="grok", speaks="chat", monthly_cap=5), ""); self.assertEqual(self.problems(speaks="messages"), "")
        self.assertIn("https only", self.problems(url="http://api.example.com")); self.assertIn("speaks must be", self.problems(speaks="other"))
        self.assertIn("never the value", self.problems(key="sk-live/with a space")); self.assertIn("a model's", self.problems(kind="coding", key="k", command=["x"]))
        self.assertEqual(nyx.host_problems({"owner": "o", "engines": {"e": {"kind": "model", "runs": "local", "url": "http://127.0.0.1:1", "model": "m"}}}), [])
    def test_no_application_takes_the_name_the_owners_keys_are_kept_under(self):
        import test_guard
        self.assertIn("name can't be engines", " ".join(nyx.shape({**test_guard.config(), "name": "engines"}))); self.assertEqual(nyx.shape(test_guard.config()), [])
    def test_a_model_with_a_key_is_there_only_where_its_key_can_be_read(self):
        host = {"engines": {"keyed": {"kind": "model", "runs": "outside", "url": "https://api.example.com", "model": "m", "key": "k"}, "plain": {"kind": "model", "runs": "local", "url": "http://127.0.0.1:1", "model": "m"}}}
        self.assertEqual(list(engines.available(host)), ["plain"])
        with tempfile.TemporaryDirectory() as tmp:
            home = run.Home(pathlib.Path(tmp) / "c", pathlib.Path(tmp) / "d")
            ready = engines.available(host, home); self.assertEqual(sorted(ready), ["keyed", "plain"])
            with self.assertRaises(engines.Failed): ready["keyed"].ask("s", [])   # listed, and not asked while this computer holds no such key


class Chosen(unittest.TestCase):
    """Which engine a job that changes files is given, and what the guard says of it."""
    def setUp(self):
        import test_guard
        self.config, self.calm = test_guard.config(visibility="private", reads=("feedback",)), test_guard.CALM
        self.model, self.program = scripted({"nothing": "x"}), lambda app, job, brief, inputs, folder: "a program"
    def host(self, **engines_): return {"owner": "the-owner", "engines": engines_}
    def test_a_strong_engine_is_kept_for_the_jobs_marked_strong(self):
        local, chief = {"kind": "model", "runs": "local"}, {"kind": "model", "runs": "local", "strong": True}
        both, host = {"chief": self.model, "m": self.model}, self.host(chief=chief, m=local)   # the owner listed the strong one first
        self.assertEqual(run.choose(both, "fix", self.config, host)[1], "m")       # spelled-out work goes to the other
        self.assertEqual(run.choose({"chief": self.model}, "fix", self.config, host)[1], "chief")   # and to the strong one where it is the only one here
        self.config["jobs"]["fix"]["strong"] = True
        self.assertEqual(run.choose(both, "fix", self.config, host)[1], "chief")
        engine, why = run.choose({"m": self.model}, "fix", self.config, self.host(m=local)); self.assertIsNone(engine); self.assertIn("has not called engine 'm' strong", why)
    def test_a_program_made_for_coding_comes_first_and_without_one_a_model_works_by_nyxs_hand(self):
        local, tool = {"kind": "model", "runs": "local"}, {"kind": "coding", "runs": "local"}
        engine, name = run.choose({"m": self.model, "c": self.program}, "fix", self.config, self.host(m=local, c=tool)); self.assertEqual(name, "c"); self.assertIs(engine, self.program)
        engine, name = run.choose({"m": self.model}, "fix", self.config, self.host(m=local, c=tool)); self.assertEqual(name, "m")
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True); self.assertIn("Nothing was changed: x", engine("example", "fix", "b", [], pathlib.Path(tmp)))
            pathlib.Path(tmp + ".log").unlink()
    def test_a_job_that_changes_files_hands_over_the_code_whatever_else_it_reads(self):
        host = self.host(cloud={"kind": "model", "runs": "outside", "monthly_cap": 5})
        decide = lambda config: guard.engine("cloud", "fix", config, host, {**self.calm, "spent_this_month": {"cloud": 0}})
        self.assertIn("its business data leave", decide(self.config).reason)
        self.assertIn("its code leave", decide({**self.config, "data": {"business_data_may_leave": True}}).reason)
        self.assertTrue(decide({**self.config, "data": {"business_data_may_leave": True, "code_may_leave": True}}).allowed)
    def test_a_coding_engine_does_no_job_that_changes_no_files(self):
        config = {**self.config, "jobs": {"fix": {**self.config["jobs"]["fix"], "makes": ["item"]}}}
        self.assertIn("changes no files", guard.engine("c", "fix", config, self.host(c={"kind": "coding", "runs": "local"}), self.calm).reason)
    def test_every_request_of_a_coding_task_counts_against_an_outside_models_month(self):
        asked = []
        class Counts:
            def asked_since(self, name, since): return len(asked)
            def start(self, app, what): asked.append(what)
        reading = {"read": [{"path": "x", "outline": True}]}
        engine = run.counted(Counts(), "example", "cloud", scripted(reading, reading, reading), 2)
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            with self.assertRaises(run.connectors.NotReady) as stopped: coder.hand(engine)("example", "fix", "b", [], pathlib.Path(tmp))
            pathlib.Path(tmp + ".log").unlink()
        self.assertIn("asked 2 of 2 times this month", str(stopped.exception)); self.assertEqual(asked, ["asked cloud", "asked cloud"])


if __name__ == "__main__":
    unittest.main()
