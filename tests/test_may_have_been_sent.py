# SPDX-License-Identifier: AGPL-3.0-only
"""An effect of which it can't be told whether it was sent: every interface asks the person, takes their word, and nothing is sent again without a new yes."""
import contextlib, io, json, os, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, connectors, nyx, run, service, session, state
import test_path, test_ui

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in {**vars(test_path.Path), **vars(test_ui.Page)}.items() if not name.startswith("test_")})
SAID, WHERE, LINE = "It may have been sent: a line in the file outbox.jsonl.", "https://post.example.com/1", "Drafted with AI, approved by a person."


class MayHaveBeenSent(Fixture):
    def setUp(self): Fixture.setUp(self); (self.home.config / "host.toml").write_text(test_path.NAMED)
    def unsure(self):
        """The id of one effect whose connector was cut off after its yes."""
        item = self.waiting()
        with unittest.mock.patch.object(connectors, "act", side_effect=OSError("cut off")): self.assertEqual(self.yes(item)["result"], "unknown")
        return item["id"]
    def undoing(self):
        """The id of one that was sent, and of which it can't be told whether it was taken back."""
        item = self.waiting(); self.assertEqual(self.yes(item)["result"], "done")
        with unittest.mock.patch.object(connectors, "undo", side_effect=OSError("cut off")): self.assertEqual(service.undo(self.home, item["id"], "the-owner")["result"], "unknown")
        return item["id"]
    @contextlib.contextmanager
    def nothing_started(self):
        with contextlib.ExitStack() as held:
            for name in ("act", "find", "look", "undo", "call"): held.enter_context(unittest.mock.patch.object(connectors, name, side_effect=AssertionError(name)))
            yield
    def now(self, id): return service.item(self.home, id)
    def said(self, id): return [(line["by"], line["result"]) for line in service.timeline(self.home, id) if line["stage"] == "said"]
    def counted(self):
        st = self.home.state()
        try: return st.started_since("outbox", 0)
        finally: st.db.close()
    def command(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): code = nyx.main(list(args))
        return code, out.getvalue()
    def sit(self, *typed):
        said, lines = [], [*typed, "/quit"]; session.run(self.home, lambda prompt: lines.pop(0), said.append, lambda *job: []); return "\n".join(said)

    def test_the_terminal_and_the_session_ask_with_where_to_look_its_words_and_why(self):
        id = self.unsure(); words = self.now(id)["content"]["text"]
        for text, posted in ((self.command("inbox")[1], f"nyx posted {id[:8]}"), (self.sit(""), "/posted 1")):
            for part in (f"{SAID} Did it go out?", "Look at: the file /", "OSError", f"│ {words}", f"│ {LINE}", f"It went out: {posted} [address]", f"It did not go out: {posted} --not"): self.assertIn(part, text)
        self.assertIn(SAID, self.command("show", id)[1]); self.assertNotIn("nyx posted", self.sit("/show 1"))
    def test_the_page_asks_and_takes_each_answer(self):
        for path, form, status, done in (("/posted", {"address": WHERE}, "done", "Kept: it was sent."), ("/not-posted", {"why": "it is not there"}, "not posted", "Kept: it was not sent.")):
            with self.subTest(path):
                id = self.unsure()
                for where in ("/?view=needs", f"/?item={id}"):
                    body = self.ask("GET", where)[1]
                    for part in (SAID, "Look at: the file /", "OSError", LINE, 'action="/posted"', 'action="/not-posted"', ">It went out</button>", ">It did not go out</button>"): self.assertIn(part, body, where)
                    self.assertNotIn("Was this right?", body)
                body = self.ask("GET", "/?view=pipeline")[1]; self.assertIn("<h3>Needs you</h3>", body); self.assertIn('>1 needs you</a>', body.split("</header>")[0])
                self.assertEqual(self.ask("POST", path, {"id": id, **form})[0], 403); self.assertEqual(self.now(id)["status"], "unknown")   # not without the page's token
                with self.nothing_started(): where = self.ask("POST", path, {"token": self.token(), "id": id, **form})[2]
                self.assertEqual(self.now(id)["status"], status); self.assertIn(done, self.ask("GET", where)[1])
                (self.app / "note.txt").write_text(path); self.commit(path)
        self.assertEqual(self.sent(), [])
    def test_the_interface_for_a_program_shows_the_question_whole(self):
        id = self.unsure(); (one,) = json.loads(json.dumps(api.answer(self.home, "/inbox", {}))); asked = one["unsure"]
        self.assertEqual((one["id"], asked["said"], asked["ask"]), (id, SAID, "Did it go out?")); self.assertEqual(asked["look"], f"the file {self.home.files('example') / 'outbox.jsonl'} on this computer"); self.assertIn("OSError", asked["why"])
        self.assertEqual(asked["fields"], [["text", f"{one['content']['text']}\n\n{LINE}"]]); self.assertEqual([each["does"] for each in asked["answers"]], [f"nyx posted {id[:8]} [address]", f'nyx posted {id[:8]} --not "<why>"'])
    def test_a_word_that_it_went_out_closes_it_as_done_and_the_limit_still_counts_it(self):
        id = self.unsure()
        with self.nothing_started():
            self.assertEqual(self.command("posted", id[:8], WHERE)[0], 0); run.cycle(self.home, {"plain": lambda *a: []})
        self.assertEqual((self.now(id)["status"], self.now(id)["reason"], self.now(id)["ref"]), ("done", "it was sent, said the-owner", WHERE))
        self.assertEqual((self.said(id), self.counted(), self.sent(), service.inbox(self.home)), ([("the-owner", "was sent")], 1, [], []))
        st = self.home.state(); self.assertEqual(run.earned(st, run.applications(self.home)["example"].config, "post", ("plain", "a")), 0); st.db.close()
        self.assertIn("1 said was sent", "\n".join(service.report_lines(self.home)))
    def test_a_word_that_it_did_not_closes_it_as_not_sent_and_the_limit_counts_it_no_more(self):
        id = self.unsure(); self.assertEqual(self.counted(), 1)
        with self.nothing_started():
            self.assertIn("  not posted: it was not sent, said the-owner: the file is empty", self.sit("", "/posted 1 --not the file is empty")); run.cycle(self.home, test_path.ENGINES)   # the job makes the same words again: they are this item, and stay closed
            st = self.home.state(); self.assertEqual(run.carry(self.home, st, run.applications(self.home)["example"], st.item(id))[0], "not posted"); st.db.close()
        self.assertEqual((self.now(id)["status"], self.counted(), self.sent(), self.said(id)), ("not posted", 0, [], [("the-owner", "was not sent")]))
        self.assertNotIn("the file is empty", (self.home.data / "ledger.jsonl").read_text())   # the why is a person's free words
    def test_an_answer_given_twice_by_another_or_for_another_item_is_refused(self):
        id = self.unsure()
        for who in ("a-stranger", "", None): self.assertIn("not among the people", service.posted(self.home, id, "", who)["reason"])
        self.assertIn("say why", service.not_posted(self.home, id, " ", "the-owner")["reason"]); self.assertIn("nyx posted", service.reject(self.home, id, "the-owner")["reason"]); self.assertEqual(self.now(id)["status"], "unknown")
        service.not_posted(self.home, id, "not there", "the-owner")
        for again in (service.posted(self.home, id, "", "the-owner"), service.not_posted(self.home, id, "not there", "the-owner")):
            self.assertEqual(again["result"], "refused"); self.assertIn("it is not posted, it was not sent, said the-owner", again["reason"])
        self.assertEqual(len(self.said(id)), 1)
        (self.app / "note.txt").write_text("x"); self.commit("next"); item = self.waiting(); said = service.posted(self.home, item["id"], "", "the-owner"); self.assertEqual(said["result"], "refused"); self.assertIn("it is waiting", said["reason"])
        st = self.home.state(); st.add_item("pr1", "example", "post", "pull-request", {"title": "one"}, ()); st.set_item("pr1", "unknown", "it can't be told whether it was opened"); st.db.close()
        self.assertEqual(service.posted(self.home, "pr1", "", "the-owner")["result"], "refused"); self.assertNotIn("pr1", [one["id"] for one in service.inbox(self.home)])   # Nyx looks for it at the code host
    def test_one_that_may_have_been_taken_back_is_asked_whether_it_is_still_there(self):
        id = self.undoing(); (one,) = service.needs(self.home)
        self.assertIn("It may still be there: a line in the file outbox.jsonl", one["need"]["ask"]); self.assertIn("Is it still there?", one["need"]["ask"])
        body = self.ask("GET", "/?view=needs")[1]; self.assertIn(">It is still there</button>", body); self.assertIn(">It is gone</button>", body); self.assertNotIn('name="address"', body)
        with self.nothing_started(): self.assertEqual(service.posted(self.home, id, "", "the-owner"), {"result": "done", "reason": "it is still there, said the-owner"})
        self.assertTrue(service.undoable(self.home, self.now(id)))   # and can be taken back once more
        with unittest.mock.patch.object(connectors, "undo", side_effect=OSError): service.undo(self.home, id, "the-owner")
        with self.nothing_started(): self.assertEqual(service.not_posted(self.home, id, "I looked", "the-owner"), {"result": "undone", "reason": "it is gone, said the-owner: I looked"})
        self.assertEqual((self.said(id), self.counted()), ([("the-owner", "is still there"), ("the-owner", "is gone")], 1))   # it was sent, so the day's limit counts it whatever became of it
    def test_it_counts_as_waiting_for_the_owner_and_only_once_nyx_asks_no_more(self):
        id = self.unsure(); self.assertEqual(service.report(self.home)["waiting"], 1); self.assertEqual(service.projects(self.home)[0]["state"], "needs you"); self.assertIn("1 waiting", self.command("status")[1])
        st = self.home.state(); st.taken(id, {"taken": "p-1", "way": {}, "alone": False}); st.set_item(id, "held", run.TAKEN); st.db.close()
        (one,) = service.inbox(self.home); self.assertNotIn("unsure", one); self.assertNotIn("may have been sent", self.command("inbox")[1])
    def test_what_an_application_no_longer_listed_left_is_let_go(self):
        id = self.unsure(); (self.home.config / "apps").write_text(""); (one,) = service.needs(self.home)
        self.assertIn("It may have been sent", one["need"]["ask"]); self.assertIn("Let it go", [each["label"] for each in one["need"]["options"]])
        self.assertEqual(service.posted(self.home, id, "", "the-owner")["result"], "refused"); self.assertEqual(service.reject(self.home, id, "a-stranger")["result"], "refused")
        with self.nothing_started(): self.assertEqual(service.reject(self.home, id, "the-owner")["result"], "let go")
        self.assertEqual((service.inbox(self.home), self.counted()), ([], 1))
    def record(self): return {name: count for name, count in service.records(self.home)["example", "post"].items() if name in ("right", "wrong")}
    def test_a_word_that_it_went_out_does_not_mend_the_row_towards_acting_alone(self):
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text().replace("max_a_day = 2", "max_a_day = 5")); self.commit("more a day")
        first = self.waiting(); self.yes(first); config = run.applications(self.home)["example"].config
        def earned():
            st = self.home.state()
            try: return run.earned(st, config, "post", ("plain", "a"))
            finally: st.db.close()
        self.assertEqual(earned(), 1); (self.app / "note.txt").write_text("x"); self.commit("next"); id = self.unsure(); self.assertEqual(earned(), 0)
        (self.app / "note.txt").write_text("y"); self.commit("third"); self.yes(self.waiting()); self.assertEqual(earned(), 1)
        service.posted(self.home, id, "", "the-owner"); self.assertEqual(earned(), 1)   # it broke the row where it became unknown, and the late answer takes nothing from what came after
    def test_one_taken_back_after_an_earlier_doubt_ends_the_row_from_then(self):
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text().replace("max_a_day = 2", "max_a_day = 5")); self.commit("more a day")
        id = self.undoing(); service.posted(self.home, id, "", "the-owner"); (self.app / "note.txt").write_text("x"); self.commit("next"); self.yes(self.waiting())
        def earned():
            st = self.home.state()
            try: return run.earned(st, run.applications(self.home)["example"].config, "post", ("plain", "a"))
            finally: st.db.close()
        self.assertEqual(earned(), 1); self.assertEqual(service.undo(self.home, id, "the-owner")["result"], "undone"); self.assertEqual(earned(), 0)
    def test_letting_go_of_what_may_have_been_sent_does_not_mend_the_row_either(self):
        self.yes(self.waiting()); (self.app / "note.txt").write_text("x"); self.commit("next"); id, listed = self.unsure(), (self.home.config / "apps").read_text()
        (self.home.config / "apps").write_text(""); self.assertEqual(service.reject(self.home, id, "the-owner")["result"], "let go"); (self.home.config / "apps").write_text(listed)
        st = self.home.state(); self.assertEqual(run.earned(st, run.applications(self.home)["example"].config, "post", ("plain", "a")), 0); st.db.close()
    def test_one_that_was_cut_short_and_then_sent_another_way_is_shown_as_it_was_sent(self):
        item = self.waiting(); st = self.home.state(); st.say(f"way/{item['id']}", json.dumps({"connector": "file", "location": "old.jsonl"}))
        with self.assertRaises(KeyboardInterrupt): st.once(item["id"], "example", "post", "outbox", unittest.mock.Mock(side_effect=KeyboardInterrupt))
        st.db.close()
        with unittest.mock.patch.object(connectors, "find", return_value=state.ABSENT), unittest.mock.patch.object(connectors, "act", side_effect=OSError): self.yes(item)
        self.assertIn(SAID, self.command("inbox")[1])
    def test_what_a_person_wanted_gone_or_said_no_to_never_counts_as_right(self):
        id = self.undoing(); service.posted(self.home, id, "", "the-owner"); self.assertEqual(self.record(), {"right": 0, "wrong": 1})
        (self.app / "note.txt").write_text("x"); self.commit("next"); item = self.waiting()
        st = self.home.state()
        with self.assertRaises(KeyboardInterrupt): st.once(item["id"], "example", "post", "outbox", unittest.mock.Mock(side_effect=KeyboardInterrupt))
        st.set_item(item["id"], "held", "cut short"); st.db.close()
        self.assertEqual(service.reject(self.home, item["id"], "the-owner")["result"], "unknown"); service.posted(self.home, item["id"], "", "the-owner")
        self.assertEqual((self.now(item["id"])["status"], self.record()), ("done", {"right": 0, "wrong": 2}))
    def test_the_words_shown_are_those_that_went_out_whatever_the_settings_say_now(self):
        id = self.unsure(); path = self.app / ".nyx/app.toml"; path.write_text(path.read_text().replace(LINE, "Another line.")); self.commit("another disclosure")
        self.assertIn("Another line.", run.applications(self.home)["example"].config["outputs"]["outbox"]["disclosure"])
        shown = self.command("inbox")[1]; self.assertIn(LINE, shown); self.assertNotIn("Another line.", shown)
    def test_no_interface_offers_an_answer_that_would_be_refused(self):
        id = self.unsure(); (self.home.config / "apps").write_text("")
        for text in (self.command("show", id)[1], json.dumps(api.answer(self.home, "/inbox", {}))): self.assertIn("It may have been sent", text); self.assertNotIn("nyx posted", text)
        self.assertIn("Let it go", self.command("show", id)[1])

    def lost(self):
        """The id of one a person said did not go out."""
        id = self.unsure(); self.assertEqual(service.not_posted(self.home, id, "it is not there", "the-owner")["result"], "not posted"); return id
    def anew(self, id, who="the-owner"):
        with self.nothing_started(): return service.ask_anew(self.home, id, who)
    def name(self, id):
        """What the network was told it is called, the last time."""
        st = self.home.state()
        try: return run.tried_as(st, id)
        finally: st.db.close()
    def next(self, words):
        (self.app / "note.txt").write_text(words); self.commit(words)
    def setting(self, *swaps):
        path = self.app / ".nyx/app.toml"; text = path.read_text()
        for old, new in swaps: self.assertIn(old, text); text = text.replace(old, new)
        path.write_text(text); self.commit("other settings")
    def carried(self, id):
        """What the guard and the runner make of it now, with nobody asked."""
        st = self.home.state()
        try: return run.carry(self.home, st, run.applications(self.home)["example"], st.item(id))
        finally: st.db.close()
    def row(self):
        st = self.home.state()
        try: return run.earned(st, run.applications(self.home)["example"].config, "post", ("plain", "a"))
        finally: st.db.close()
    def test_one_that_did_not_go_out_is_asked_for_again_and_a_new_yes_sends_the_same_words_once(self):
        id = self.lost(); words = self.now(id)["content"]; self.assertIn(f"nyx posted {id[:8]} --again", self.command("show", id)[1])
        st = self.home.state(); st.say(f"later/{id}", str(time.time() + 900)); st.say(f"way/{id}", json.dumps({"connector": "file", "location": "old.jsonl"})); st.db.close()   # what the first try left behind
        with self.nothing_started():
            code, said = self.command("posted", id[:8], "--again"); self.assertEqual(code, 3); self.assertIn("waiting: it was not sent before, said the-owner: it waits for a new yes", said)
            self.assertEqual((self.now(id)["status"], self.now(id)["reason"]), ("waiting", "it was not sent before, said the-owner: it waits for a new yes"))
            run.cycle(self.home, test_path.ENGINES); self.assertEqual(self.carried(id)[0], "waiting")   # the yes it had counts no longer
        self.assertEqual((self.sent(), self.counted(), self.said(id)), ([], 0, [("the-owner", "was not sent"), ("the-owner", "asked anew")]))
        (one,) = service.inbox(self.home); self.assertEqual(one["id"], id); self.assertNotIn("unsure", one)
        self.assertEqual(self.yes(one)["result"], "done"); run.cycle(self.home, test_path.ENGINES)
        (line,) = self.sent(); self.assertEqual((line["id"], line["content"]), (self.name(id), {**words, "disclosure": LINE})); self.assertEqual((self.counted(), service.inbox(self.home), service.status(self.home)["ledger"]), (1, [], []))
    def test_a_job_that_earned_acting_alone_does_not_send_it_again_without_a_yes(self):
        self.setting(('mode = "approve"', 'mode = "alone"'), ("max_a_day = 2", "max_a_day = 5\nalone = true"), ("Drafted with AI, approved by a person.", "Drafted with AI.")); (self.home.config / "host.toml").write_text(test_path.NAMED + '[applications.example]\nalone = "open"\n')
        id = self.lost(); st = self.home.state()
        for n in range(nyx.ALONE_AFTER):
            content = {"text": f"approved {n}"}; st.add_item(f"ok{n}", "example", "post", "outbox", content, ()); st.made_with(f"ok{n}", "plain", "a"); st.approve(f"ok{n}", content, "the-owner"); st.set_item(f"ok{n}", "done", "carried out")
        st.db.close(); self.assertEqual(self.row(), 20)
        self.next("another"); run.cycle(self.home, test_path.ENGINES); self.assertEqual(len(self.sent()), 1)   # any other effect of the job goes out alone now
        self.assertEqual(self.anew(id)["result"], "waiting")
        with self.nothing_started():
            run.cycle(self.home, test_path.ENGINES); status, reason = self.carried(id)
        self.assertEqual(status, "waiting"); self.assertIn("waits for a yes", reason); self.assertIn("0 of the job's latest effects in a row", reason); self.assertEqual(len(self.sent()), 1)
        self.assertEqual(self.yes(self.now(id))["result"], "done"); self.assertEqual([line["id"] for line in self.sent()].count(self.name(id)), 1)
    def test_only_one_that_was_not_sent_is_asked_for_again_once_and_by_a_person_the_application_names(self):
        id = self.lost()
        for who in ("a-stranger", "", None): self.assertIn("not among the people", self.anew(id, who)["reason"])
        listed = (self.home.config / "apps").read_text(); (self.home.config / "apps").write_text(""); self.assertEqual(self.anew(id)["result"], "refused"); self.assertIn("no application that can be used is listed as example", self.anew(id)["reason"])
        (self.home.config / "apps").write_text(listed); self.assertEqual(self.now(id)["status"], "not posted"); self.assertEqual(len(self.said(id)), 1)
        self.assertEqual(self.anew(id)["result"], "waiting"); again = self.anew(id); self.assertEqual(again["result"], "refused"); self.assertIn("it is waiting", again["reason"]); self.assertEqual(len(self.said(id)), 2)
        self.assertEqual(service.reject(self.home, id, "the-owner")["result"], "rejected"); self.assertIn("it is rejected", self.anew(id)["reason"])   # a no ends it
        self.next("one that went out"); sent = self.unsure(); self.assertIn("it is unknown", self.anew(sent)["reason"]); service.posted(self.home, sent, "", "the-owner"); self.assertIn("it is done, it was sent", self.anew(sent)["reason"])
        st = self.home.state()
        for name, content in (("forgotten", {"forgotten": True}), ("by-hand", {"text": "one"}), ("no-word", {"text": "two"})):
            st.add_item(name, "example", "post", "outbox", content, ()); st.set_item(name, "not posted", "not posted, said the-owner: no")
            if name != "no-word": st.say(f"word/{name}", run.NOT_SENT)
        st.once("by-hand", "example", "post", "outbox", lambda: {"ref": "", "undo": None, "by_hand": True}); st.db.close()   # handed to a person the second time, who said they did not post it
        for name, why in (("forgotten", "no longer kept"), ("by-hand", "a person's to post"), ("no-word", "a person's to post")): self.assertEqual(self.anew(name)["result"], "refused"); self.assertIn(why, self.anew(name)["reason"])
        self.assertEqual(self.sent(), [])
    def test_the_limit_counts_each_new_try_once_and_a_second_doubt_is_asked_about_like_the_first(self):
        id = self.lost(); self.assertEqual(self.counted(), 0); self.anew(id); self.assertEqual(self.counted(), 0)
        with unittest.mock.patch.object(connectors, "act", side_effect=OSError("cut off")): self.assertEqual(self.yes(self.now(id))["result"], "unknown")
        self.assertEqual(self.counted(), 1); (one,) = service.inbox(self.home); self.assertEqual((one["id"], one["unsure"]["said"]), (id, SAID)); self.assertEqual(self.anew(id)["result"], "refused")
        service.not_posted(self.home, id, "not there either", "the-owner"); self.assertEqual(self.counted(), 0); self.assertEqual(self.anew(id)["result"], "waiting")
        self.assertEqual(self.yes(self.now(id))["result"], "done"); self.assertEqual((self.counted(), len(self.sent())), (1, 1))
    def test_asking_for_it_again_leaves_the_row_towards_acting_alone_as_it_was(self):
        self.setting(("max_a_day = 2", "max_a_day = 5")); self.yes(self.waiting()); self.next("next"); id = self.lost(); self.next("third"); self.yes(self.waiting()); self.assertEqual(self.row(), 1)
        self.anew(id); self.assertEqual(self.row(), 1); self.assertEqual(self.yes(self.now(id))["result"], "done"); self.assertEqual(self.row(), 1)   # broken where it was, and neither mended nor broken anew
    def test_a_second_try_that_got_a_no_or_was_judged_wrong_breaks_the_row_from_then(self):
        self.setting(("max_a_day = 2", "max_a_day = 9"))
        for n, end in enumerate((lambda id: service.reject(self.home, id, "the-owner"), lambda id: (self.yes(self.now(id)), service.judge(self.home, id, "wrong", "", "the-owner")))):
            with self.subTest(n):
                self.next(f"lost {n}"); id = self.lost(); self.next(f"next {n}"); self.yes(self.waiting()); self.anew(id); self.assertEqual(self.row(), 1); end(id); self.assertEqual(self.row(), 0)
    def test_a_wrong_verdict_on_one_not_asked_for_again_takes_nothing_from_what_was_earned_since(self):
        self.setting(("max_a_day = 2", "max_a_day = 9")); id = self.unsure(); self.next("next"); self.yes(self.waiting()); self.assertEqual(self.row(), 1)
        service.not_posted(self.home, id, "not there", "the-owner"); service.judge(self.home, id, "wrong", "", "the-owner"); self.assertEqual(self.row(), 1)
        self.anew(id); self.assertEqual(self.row(), 0)   # asked for again with that verdict on it, it counts from now: rather a yes too many
    def test_a_wrong_verdict_on_a_later_try_stands_whatever_becomes_of_it(self):
        self.setting(("max_a_day = 2", "max_a_day = 9")); id = self.lost(); self.next("next"); self.yes(self.waiting()); self.anew(id); self.assertEqual(self.row(), 1)
        service.judge(self.home, id, "wrong", "", "the-owner"); self.assertEqual(self.row(), 0); self.carried(id); self.assertEqual(self.row(), 0); self.yes(self.now(id)); self.assertEqual(self.row(), 0)
    def test_whatever_goes_wrong_with_a_later_try_ends_the_row_from_then(self):
        self.setting(("max_a_day = 2", "max_a_day = 9"))
        def words(id): self.assertEqual(service.edit(self.home, id, {**self.now(id)["content"], "text": "Other words."}, "the-owner")["result"], "waiting"); self.yes(self.now(id))
        def undone(id): self.yes(self.now(id)); st = self.home.state(); st.undoubted(id); st.set_item(id, run.UNDONE, "taken back"); st.db.close()   # as service.undo leaves it
        for n, end in enumerate((words, undone)):
            with self.subTest(n):
                self.next(f"lost {n}"); id = self.lost(); self.next(f"next {n}"); self.yes(self.waiting()); self.anew(id); self.assertEqual(self.row(), 1); end(id); self.assertEqual(self.row(), 0)
    def test_one_judged_wrong_that_is_held_does_not_keep_the_row_at_nothing(self):
        self.setting(("max_a_day = 2", "max_a_day = 9")); id = self.lost(); self.next("next"); other = self.waiting(); self.anew(id); service.judge(self.home, id, "wrong", "", "the-owner"); self.assertEqual(self.yes(other)["result"], "done"); self.assertEqual(self.row(), 1)
        st = self.home.state(); st.set_item(id, run.HELD, "until its hour"); st.db.close(); self.assertEqual(self.row(), 1)   # looked at again, with nothing new
        st = self.home.state(); st.set_item(id, run.WAITING, "as before"); st.db.close(); self.assertEqual(self.yes(self.now(id))["result"], "done"); self.assertEqual(self.row(), 0)   # sent with that verdict on it
    def test_a_late_word_that_it_is_gone_takes_nothing_from_what_was_earned_since(self):
        self.setting(("max_a_day = 2", "max_a_day = 9")); id = self.undoing(); self.next("next"); self.yes(self.waiting()); self.assertEqual(self.row(), 1)
        self.assertIn("said the-owner", service.not_posted(self.home, id, "gone", "the-owner")["reason"]); self.assertEqual(self.now(id)["status"], run.UNDONE); self.assertEqual(self.row(), 1)
    def test_each_try_has_a_name_of_its_own_at_the_network_and_a_no_before_a_new_yes_counts_no_longer(self):
        names, id = [], self.lost(); st = self.home.state(); st.say(f"against/{id}", "the-owner"); st.db.close()
        def act(where, output, name, content): names.append(name); raise OSError("cut off")
        for n in range(2):
            self.anew(id)
            with unittest.mock.patch.object(connectors, "act", act): self.yes(self.now(id))
            service.not_posted(self.home, id, "not there", "the-owner")
        self.assertEqual(len({id, *names}), 3); self.anew(id); self.yes(self.now(id)); self.assertEqual({name: count for name, count in service.records(self.home)["example", "post"].items() if name in ("right", "wrong")}, {"right": 1, "wrong": 0})
    def test_one_posted_by_hand_the_second_time_is_told_as_that(self):
        id = self.lost(); self.setting(('connector = "file"\nlocation = "outbox.jsonl"', 'connector = "by-hand"\nlocation = "https://post.example.com/new"')); self.anew(id); self.assertEqual(self.yes(self.now(id))["result"], "yours to post")
        self.assertEqual(service.posted(self.home, id, "", "the-owner")["result"], "done"); self.assertNotIn("not sent", service.came(self.home, "posted", id, "done: posted")["done"])
    def test_a_second_try_that_cant_be_told_breaks_the_row_from_then(self):
        self.setting(("max_a_day = 2", "max_a_day = 5")); id = self.lost(); self.next("next"); self.yes(self.waiting()); self.anew(id); self.assertEqual(self.row(), 1)
        with unittest.mock.patch.object(connectors, "act", side_effect=OSError("cut off")): self.yes(self.now(id))
        self.assertEqual(self.row(), 0); service.not_posted(self.home, id, "not there", "the-owner"); self.assertEqual(self.row(), 0)
    def test_the_page_offers_it_where_the_closed_item_is_shown_and_after_the_answer(self):
        button, id = 'action="/posted-again"', self.unsure(); body = self.ask("GET", "/?view=needs")[1]; self.assertIn("Ask me again", body); self.assertNotIn(button, body)   # the question keeps its two answers, and says what can follow the second
        where = self.ask("POST", "/not-posted", {"token": self.token(), "id": id, "why": "not there"})[2]
        for page in (where, f"/?item={id}"): body = self.ask("GET", page)[1]; self.assertIn(button, body); self.assertIn(">Ask me again</button>", body)
        self.assertEqual(self.ask("POST", "/posted-again", {"id": id})[0], 403); self.assertEqual(self.now(id)["status"], "not posted")   # not without the page's token
        with self.nothing_started(): where = self.ask("POST", "/posted-again", {"token": self.token(), "id": id})[2]
        self.assertEqual(self.now(id)["status"], "waiting"); body = self.ask("GET", where)[1]; self.assertIn("It waits for your yes again.", body); self.assertIn('action="/approve"', body)
        self.assertNotIn(button, self.ask("GET", f"/?item={id}")[1])
    def test_one_that_is_gone_after_it_was_taken_back_is_not_offered_again(self):
        id = self.undoing(); self.assertNotIn("--again", self.command("inbox")[1]); self.assertNotIn("Ask me again", self.ask("GET", "/?view=needs")[1])
        where = self.ask("POST", "/not-posted", {"token": self.token(), "id": id, "why": "I looked"})[2]; self.assertEqual(self.now(id)["status"], "undone")
        for page in (where, f"/?item={id}"): self.assertNotIn("Ask me again", self.ask("GET", page)[1])
        self.assertNotIn("--again", self.command("show", id)[1]); self.assertEqual(self.anew(id)["result"], "refused")
    def test_the_terminal_and_the_session_say_how_and_the_session_does_it(self):
        id = self.unsure(); self.assertIn(f"nyx posted {id[:8]} --again", self.command("inbox")[1]); self.assertIn("/posted 1 --again", self.sit(""))
        with self.nothing_started(): said = self.sit("", "/posted 1 --not not there", "/posted 1 --again")
        self.assertIn(f"/posted {id[:8]} --again", said); self.assertIn("  waiting: it was not sent before, said the-owner: it waits for a new yes", said); self.assertEqual(self.now(id)["status"], "waiting")


class Whom(unittest.TestCase):
    def test_the_question_names_what_and_to_whom_and_where_to_look(self):
        st = unittest.mock.Mock(**{"result.return_value": None, "said_of.return_value": None, "made_from.return_value": None}); home = unittest.mock.Mock(**{"host.return_value": {"owner": "the-owner"}, "files.return_value": pathlib.Path("files")})
        for table, content, said, look in (({"connector": "mail", "location": "smtps://smtp.example.com"}, {"to": "sam@example.com", "text": "Hi"}, "a letter to sam@example.com", "the sent letters"),
                                           ({"connector": "mastodon", "location": "https://social.example/@me"}, {"text": "Hi"}, "a post to social.example", "own page at social.example"),
                                           ({"connector": "x", "location": "https://api.x.com/@me"}, {"text": "Hi", "reply_to": "11"}, "a reply to 11 at X", "own page at X"),
                                           ({"connector": "mcp", "location": "https://mcp.example.com/a", "tool": "open_ticket"}, {"title": "Hi"}, "a call of the tool open_ticket at mcp.example.com", "mcp.example.com itself"),
                                           (None, {"text": "Hi"}, "something of the kind note", "settings don't name it")):
            item = {"id": "a1b2c3d4e5", "app": "example", "kind": "note", "status": "unknown", "reason": "TimeoutError", "ref": None, "content": content}
            found = service.doubt(home, st, {"authority": {"people": ["the-owner"]}, "outputs": {"note": table} if table else {}}, item); self.assertEqual(found["said"], f"It may have been sent: {said}."); self.assertIn(look, found["look"])


if __name__ == "__main__":
    unittest.main()
