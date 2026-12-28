# SPDX-License-Identifier: AGPL-3.0-only
"""A query typed with --json prints one JSON document: what the read-only interface answers. Nothing else takes it."""
import contextlib, http.client, io, json, pathlib, subprocess, sys, threading, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, nyx, run, service, state
import test_one_application


class Json(test_one_application.Two):
    def setUp(self):
        test_one_application.Two.setUp(self)
        self.server = api.server(self.home, 0); self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.key = api.token(self.home)
    def ask(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", path, None, {"Host": f"127.0.0.1:{self.port}", "Authorization": f"Bearer {self.key}"})
        told = json.loads(conn.getresponse().read()); conn.close()
        return told
    def json(self, *args):
        code, said = self.command(*args)
        return code, json.loads(said)   # fails when anything but one document was printed
    def of_another(self): return next(item for item in service.inbox(self.home) if item["app"] == "another")

    def test_each_query_prints_what_the_interface_answers(self):
        id = self.of_another()["id"]
        self.assertEqual(service.judge(self.home, id, "wrong", "too long – é", "the-owner")["result"], "wrong")
        run.record(self.home, app="another", job="post", stage="guard", result=run.REFUSED, reason="a made-up refusal")
        self.assertTrue(self.ask("/lessons")); self.assertTrue(self.ask("/log?refused=yes")); self.assertNotEqual(self.ask("/log?refused=yes"), self.ask("/log"))
        for typed, path in ((("inbox", "--json"), "/inbox"), (("inbox", "--json", "another"), "/inbox?app=another"), (("inbox", "another", "--json"), "/inbox?app=another"),
                            (("status", "--json"), "/status"), (("status", "another", "--json"), "/status?app=another"), (("show", "--json", id[:8]), f"/items/{id[:8]}"),
                            (("log", "--json"), "/log"), (("log", "--refused", "--json"), "/log?refused=yes"), (("log", "another", "--json", "--refused"), "/log?app=another&refused=yes"),
                            (("report", "--json"), "/report"), (("report", "another", "--json", "3"), "/report?app=another&days=3"),
                            (("lessons", "--json"), "/lessons"), (("lessons", "another", "--json"), "/lessons?app=another"), (("lessons", "example", "--json"), "/lessons?app=example")):
            with self.subTest(typed=typed):
                self.assertEqual(self.json(*typed), (0, self.ask(path)))
                self.assertEqual(self.command(*(word for word in typed if word != "--json"))[0], 0)
    def test_a_refusal_is_one_document_with_the_code_it_has_without_json(self):
        for typed, expected in ((("inbox", "nothing"), 4), (("status", "nothing"), 4), (("log", "nothing"), 4), (("report", "nothing"), 4), (("show", "none"), 4),
                                (("show",), 2), (("inbox", "a", "b"), 2), (("report", "0"), 2), (("log", "--refused", "another"), 2), (("check", "a", "b"), 2)):
            with self.subTest(typed=typed):
                code, told = self.json(*typed, "--json")
                self.assertEqual((code, list(told)), (expected, ["refused"])); self.assertTrue(told["refused"])
                self.assertEqual(self.command(*typed)[0], expected)
        with unittest.mock.patch.object(service, "inbox", side_effect=state.Busy()):
            code, told = self.json("inbox", "--json")
        self.assertEqual((code, list(told)), (3, ["refused"]))
    def test_check_prints_what_it_found_of_each_folder(self):
        for expected in (0, 1):
            with self.subTest(code=expected):
                code, told = self.json("check", "--json")
                self.assertEqual((code, self.command("check")[0]), (expected, expected))
                self.assertEqual([(one["name"], one["usable"], one["problems"]) for one in told["applications"]],
                                 [(app.name, not nyx.problems(app), nyx.problems(app)) for app in (self.app, self.other)])
            (self.other / ".nyx/app.toml").write_text("not settings")
        self.assertEqual(self.json("check", str(self.app), "--json")[0], 0)
        (self.home.config / "apps").write_text("")
        code, told = self.json("check", "--json")
        self.assertEqual((code, told["applications"], len(told["next"])), (1, [], 1)); self.assertEqual(self.command("check"), (1, told["next"][0] + "\n"))
    def test_a_number_of_days_is_kept_and_an_unread_line_is_said_beside_the_document(self):
        self.assertEqual(self.json("report", "730", "--json")[1]["days"], 730)
        with self.home.ledger.open("a") as ledger: ledger.write("not a line\n")
        with contextlib.redirect_stderr(io.StringIO()) as beside: self.assertIsInstance(self.json("log", "--json")[1], list)
        self.assertIn("1 line(s) of the ledger can't be read", beside.getvalue())
    def test_a_folder_that_cant_be_read_hides_no_other_and_a_slow_git_ends_nothing(self):
        read = nyx.read_folder
        def refused(app):
            if app == self.app: raise PermissionError(13, "Permission denied")
            return read(app)
        with unittest.mock.patch.object(nyx, "read_folder", refused):
            code, told = self.json("check", "--json")
        self.assertEqual((code, [one["usable"] for one in told["applications"]]), (1, [False, True])); self.assertEqual(told["applications"][0]["problems"], ["its .nyx can't be read: Permission denied"])
        change = {"app": "example", "kind": "pull-request", "content": {"branch": "nyx/post-0123456789"}}
        ran = subprocess.run
        def slow(words, *more, **named):
            if "diff" in words: raise subprocess.TimeoutExpired("git", 30)
            return ran(words, *more, **named)
        with unittest.mock.patch.object(service.subprocess, "run", slow): self.assertIn("can't be read now", service.change(self.home, change))
    def test_a_command_that_changes_something_refuses_it_and_does_nothing(self):
        item = self.of_another(); before = self.home.ledger.read_bytes()
        for typed in (("stop", "--json"), ("reject", item["id"], "--json"), ("approve", "--json", item["id"], "--content", item["fingerprint"]), ("remember", "a", "--json"), ("run", "--once", "--json")):
            with self.subTest(typed=typed):
                code, told = self.json(*typed)
                self.assertEqual((code, list(told)), (2, ["refused"])); self.assertIn("inbox", told["refused"])
        self.assertEqual(self.home.ledger.read_bytes(), before); self.assertFalse(self.home.stop_file.exists())
        self.assertEqual(self.command("help", "all")[1].count("--json"), 1)


if __name__ == "__main__":
    unittest.main()
