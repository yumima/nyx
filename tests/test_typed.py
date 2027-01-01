# SPDX-License-Identifier: AGPL-3.0-only
"""The commands typed in the field of the page: each does what it says for that application, the chief hears none, and what can't be done leaves the words where they are."""
import html, pathlib, sqlite3, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import chief, run, service, typed, ui
import test_page_chief


class Typed(test_page_chief.Fixture):
    for name in ("setUp", "tearDown", "serve", "quiet", "send", "key", "field"): locals()[name] = vars(test_page_chief.PageChief)[name]
    def heard(self): return self.ran(), self.counted()
    def goes(self, words):
        """Where a command leads, no chief having been asked."""
        status, body, where, _ = self.send(words); self.assertEqual(status, 303, (words, body[-600:])); self.assertEqual(self.heard(), (0, 0), words); return where
    def test_what_only_reads_is_shown_in_the_conversations_place(self):
        ledger = (self.home.data / "ledger.jsonl").read_bytes() if (self.home.data / "ledger.jsonl").exists() else b""
        for words, name in (("/", "help"), ("/help", "help"), (" /STATUS ", "status"), ("/ready", "ready"), ("/report", "report"), ("/log", "log")):
            where = self.goes(words); self.assertEqual(where, f"/chief?only=example&show={name}")
            status, body, _, _ = self.ask("GET", where); self.assertEqual(status, 200); self.assertIn(f'<section class="work told"><h2>/{name}</h2><pre>', body); self.assertNotIn("<iframe", body); self.assertEqual(self.field(body), "")
        for name, _, does in typed.COMMANDS: self.assertIn(does, html.unescape(self.ask("GET", "/chief?only=example&show=help")[1]))
        self.assertEqual((self.home.data / "ledger.jsonl").read_bytes() if ledger else b"", ledger)
        self.assertIn("<iframe", self.ask("GET", "/chief?only=example&show=approve")[1])   # nothing else can be shown that way
        self.assertEqual(self.ask("GET", "/chief?only=nobody&show=log")[0], 404)
    def test_what_leads_somewhere_leads_there(self):
        self.assertEqual(self.goes("/new"), "/?only=example&view=new"); self.assertEqual(self.goes("/needs"), "/?only=example&view=needs")
    def test_stop_halts_everything_and_nothing_typed_lets_it_run_again(self):
        where = self.goes("/stop"); self.assertFalse(self.home.stop_file.exists()); self.assertTrue(self.home.stop_of("example").exists()); self.assertIn("said=stopped", where); self.assertRegex(self.ask("GET", where)[1], r'<p class="said" role="status">stopped: ')   # done, and drawn as done
        self.assertIsNotNone(run.stopped(self.home, "example"))
        for words in ("/resume", "/restore notes", "/approve 1", "/reject 1", "/key set example x"):
            status, body, _, _ = self.send(words); self.assertEqual((status, self.field(body)), (200, words)); self.assertIn("there is no command", body)
        self.assertIsNotNone(run.stopped(self.home, "example")); self.assertEqual(self.heard(), (0, 0))
    def test_a_stop_holds_where_the_record_can_not_be_read(self):
        with unittest.mock.patch.object(chief, "open_item", side_effect=sqlite3.OperationalError("database is locked")): self.assertIn("said=stopped", self.send("/stop", about="0123")[2])
        self.assertTrue(self.home.stop_of("example").exists())
    def test_a_job_is_run_and_asked_as_the_terminal_does_it_and_once(self):
        with unittest.mock.patch.object(ui.run, "cycle") as cycle:
            job = service.jobs(self.home)[0]["job"]; where = self.goes(f"/run {job}"); self.assertIn("said=started", where); self.assertRegex(self.ask("GET", where)[1], r'<p class="said" role="status">started: ')
            for one in self.server.beside.started: one.join(10)
            self.assertEqual(cycle.call_args.kwargs["only"], ("example", job)); cycle.reset_mock()
            status, body, _, _ = self.send("/run nothing"); self.assertEqual((status, self.field(body)), (200, "/run nothing")); self.assertIn("no such enabled job", body); cycle.assert_not_called()
            asked = {"result": "asked", "reason": "0123"}
            with unittest.mock.patch.object(service, "ask", return_value=asked) as ask:
                self.assertEqual(self.goes(f"/ask {job} add a  line\nand another"), "/?only=example&view=work&ask=0123"); self.assertEqual(ask.call_args.args[1:4], ("example", job, "add a  line\nand another"))
                self.goes(f"/ask {job}\nfix the page"); self.assertEqual(ask.call_args.args[1:4], ("example", job, "fix the page")); ask.reset_mock()
                for _ in range(2): self.assertEqual(self.send(f"/ask {job} twice", once="feedfeedfeedfeed")[0], 303)
                self.assertEqual(ask.call_count, 1)
                with unittest.mock.patch.object(service, "askable", return_value=[{"app": "example", "job": "coder", "makes": ["pull-request"]}, {"app": "example", "job": "planner", "makes": ["item"]}]): self.goes("/plan the next step")
                self.assertEqual(ask.call_args.args[1:4], ("example", "planner", "the next step"))
                with unittest.mock.patch.object(service, "askable", return_value=[]): self.assertIn("lists owner in what it reads", self.send("/plan the next step")[1])
            with unittest.mock.patch.object(service, "ask", return_value={"result": "refused", "reason": "not today"}):
                status, body, _, _ = self.send(f"/ask {job} a line"); self.assertIn("not today", body); self.assertIn('<p class="said failed" role="alert">', body); self.assertEqual(self.field(body), f"/ask {job} a line")
    def test_what_is_typed_wrong_is_told_how_it_is_written(self):
        for words, told in (("/ask", "/ask <job> <words>"), ("/ask notes", "/ask <job> <words>"), ("/run", "/run <job>"), ("/run a b", None), ("/log now", "it is written /log"), ("/stop example", "it is written /stop"), ("/plan", "/plan <words>")):
            status, body, _, _ = self.send(words); self.assertEqual((status, self.field(body)), (200, words)); self.assertIn(html.escape(told or "no such enabled job"), body)
        self.assertFalse(self.home.stop_file.exists()); self.assertEqual(self.heard(), (0, 0))
    def test_a_path_is_words_for_the_chief_and_another_site_can_type_nothing(self):
        for words in ("/etc/hosts is read where?", "what does /stop do?", "/2 of them", "//"): self.assertIsNone(typed.read(words), words)
        self.assertEqual(self.ask("POST", "/chief-ask", {"token": "guess", "only": "example", "text": "/stop"})[0], 403); self.assertFalse(self.home.stop_file.exists() or self.home.stop_of("example").exists())
        self.assertEqual(self.send("/stop", only="nobody")[0], 404); self.assertFalse(self.home.stop_file.exists())
    def test_the_list_beside_the_field_is_of_these_commands_and_hidden_until_one_is_typed(self):
        body = self.ask("GET", "/chief?only=example")[1]; self.assertIn('<div class="typed" id="typed" role="listbox" aria-label="Commands" hidden>', body)
        for name, follows, _ in typed.COMMANDS: self.assertIn(f'<button type="button" role="option" id="typed-{name}" value="/{name}{" " if follows else ""}">', body)


if __name__ == "__main__":
    unittest.main()
