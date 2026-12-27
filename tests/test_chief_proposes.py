# SPDX-License-Identifier: AGPL-3.0-only
"""A chief can propose who does a piece of work: what doesn't fit is left out and said, the card shows all that is sent, and only the owner's press begins it, once."""
import html, json, pathlib, re, sqlite3, sys, threading, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import chief, run, service, state, ui
import test_page_chief, test_path

Fixture = type("Fixture", (unittest.TestCase,), test_page_chief.helpers(test_page_chief.Fixture) | test_page_chief.helpers(test_page_chief.PageChief))
TALK = test_page_chief.TALK
JOBS = '''[jobs.plan]
enabled = true
purpose = "plan what is asked"
reads = ["owner"]
makes = ["item"]
mode = "shadow"
schedule = "nightly"
[jobs.off]
enabled = false
purpose = "is switched off"
reads = ["owner"]
makes = ["item"]
mode = "shadow"
schedule = "nightly"
'''
PROGRAM = '''import pathlib, sys, time
here = pathlib.Path(__file__).parent
with open(here / "ran", "a") as ran: ran.write("x")
(here / "told").write_text(sys.argv[1], encoding="utf-8")
if "LONG" in sys.argv[1].rpartition("--- the owner asks ---")[2]: (here / "child.new").write_text("0"); (here / "child.new").rename(here / "child"); time.sleep(60)
sys.stdout.reconfigure(encoding="utf-8"); print((here / "says").read_text(encoding="utf-8"))
'''


def form(job="plan", words="Plan the move", **more): return f"{chief.MARK}\n" + json.dumps({"job": job, "words": words, **more})


class Proposes(Fixture):
    def setUp(self):
        super().setUp()
        for job in ("plan", "off"): (self.app / f".nyx/jobs/{job}.md").write_text("Do what is asked.\n")
        self.settings("[jobs.notes]", JOBS + "[jobs.notes]"); self.program.write_text(PROGRAM); self.cycles = []
        patched = unittest.mock.patch.object(run, "cycle", lambda home, engines, only=None: self.cycles.append(only)); patched.start(); self.addCleanup(patched.stop)
    def says(self, text, words="Who does it?"):
        """The turn in which the chief answers with this."""
        (self.root / "says").write_text(text, encoding="utf-8"); return chief.begin(self.home, "example", words).answer()
    def press(self, turn, text="Plan the move", path="/chief-start", **more): return self.ask("POST", path, {"token": self.key(), "only": "example", "turn": turn["id"], "text": text, **more})
    def asked(self): return [(one["app"], one["job"], one["text"], one["who"]) for one in service.asks(self.home)]
    def shown(self, body): return [html.unescape(words) for words in re.findall(r'<form method="post" action="/chief-start">.*?<textarea[^>]*>\n(.*?)</textarea>', body, re.S)]

    def test_the_chief_is_told_the_jobs_that_can_be_asked_and_no_others(self):
        self.says("Nobody."); told = (self.root / "told").read_text(encoding="utf-8")
        self.assertIn(json.dumps([{"job": "plan", "purpose": "plan what is asked", "makes": ["item"]}]), told); self.assertNotIn("is switched off", told); self.assertNotIn("announce what changed", told)
        self.assertEqual(chief.parted(told, ["plan"]), (told, None, ""))   # what it is told of the form is no proposal, should it repeat it
    def test_a_proposal_is_a_record_and_its_form_is_not_among_the_words(self):
        turn = self.says("The planner can.\n\n" + form(words=" Plan <b>it</b>\nin two steps "))
        self.assertEqual((turn["answer"], turn["proposal"], turn["unusable"]), ("The planner can.", {"job": "plan", "words": "Plan <b>it</b>\nin two steps"}, "")); self.assertEqual(chief.turns(self.home, "example"), [turn])
        body = self.talk(); self.assertIn("Ask the plan to do this?", body); self.assertEqual(self.shown(body), ["Plan <b>it</b>\nin two steps"]); self.assertNotIn(chief.MARK, body); self.assertNotIn("<b>it</b>", body)
        self.assertIn(">Start</button>", body); self.assertIn(">Not now</button>", body)
        self.assertEqual(self.says(form())["ended"], "answered")   # an answer that is a proposal alone is one
        self.says("As I said."); told = (self.root / "told").read_text(encoding="utf-8"); self.assertIn("the owner has not started it. For the plan: " + json.dumps("Plan the move"), told)
        self.assertEqual((self.asked(), self.cycles), ([], []))
    def test_what_does_not_fit_is_left_out_and_said_and_nothing_is_guessed(self):
        most = service.ASKED
        for said, why in ((form("nobody"), "is called 'nobody'"), (form("off"), "is called 'off'"), (form("post"), "is called 'post'"), (form("other/plan"), "is called 'other/plan'"), (form("Plan"), "is called 'Plan'"),
                          (form(words=" \n "), "no words"), (form(words="x" * (most + 1)), f"there were {most + 1}"), (form() + "\n" + form(), "there were 2"), (form() + f"\n{chief.MARK}\n{{", "there were 2"),
                          (f"{chief.MARK}\nplan: move it", "not in the form"), (f"{chief.MARK}\n" + '{"job": "plan"', "not in the form"), (f"{chief.MARK}\n" + '{"job": "plan"}', "not in the form"), (f"{chief.MARK}\n" + '["plan", "x"]', "not in the form"), (chief.MARK, "not in the form"),
                          (f"{chief.MARK}\n" + '{"job": "plan", "words": 3}', "not in the form"), (f"{chief.MARK}\n" + '{"job": "off", "job": "plan", "words": "x"}', "not in the form"), (f"{chief.MARK}\n" + "[" * 100000, "not in the form"),
                          (form(started="yes"), "not in the form"), (form() + "\nIt is begun.", "not the end"), (form(words="Plan\u202eevom"), "U+202E"), (form(words="Plan\U000e0041"), "U+E0041"), (form(words="Plan\u3164"), "U+3164"), (form(words="Plan\x00"), "U+0000"), (form(words="Plan\ud800"), "U+D800")):
            words, proposal, unusable = chief.parted("Here it is.\n" + said, ["plan"])
            self.assertIsNone(proposal, said[:90]); self.assertIn(why, unusable); self.assertTrue(words.startswith("Here it is.")); self.assertNotIn(chief.MARK, words); self.assertNotIn('"job"', words)
        self.assertIn("It is begun.", chief.parted(form() + "\nIt is begun.", ["plan"])[0])   # its other words are not lost
        self.assertEqual(chief.parted(form(words="x" * most), ["plan"])[1], chief.Proposal("plan", "x" * most))
        turn = self.says("Here it is.\n" + form("nobody")); self.assertIsNone(turn["proposal"]); body = html.unescape(self.talk())
        self.assertIn("A proposal of the chief could not be used: no job of this application that can be asked is called 'nobody'", body); self.assertNotIn("/chief-start", body)
        self.assertEqual(self.press(turn)[0], 200); self.assertEqual((self.asked(), self.cycles), ([], []))
    def test_a_marker_in_quotes_or_markup_is_a_broken_form_and_one_in_a_sentence_is_none(self):
        body = form().partition("\n")[2]
        for line in (f'"{chief.MARK}"', f"`{chief.MARK}`", f"**{chief.MARK}**", f"__{chief.MARK}__", f"> {chief.MARK}", f"  - '{chief.MARK}' ", f"\u201c{chief.MARK}\u201d", f"\u200b{chief.MARK}", f"{chief.MARK}**"):
            for said in (f"{line}\n{body}", f"{line}\n> {body}", line, f"{line} {body}"):
                words, proposal, unusable = chief.parted("Here it is.\n" + said, ["plan"])
                self.assertEqual((words, proposal), ("Here it is.", None), said); self.assertIn("not in the form", unusable)
        self.assertIn("there were 2", chief.parted(f"`{chief.MARK}`\n{form()}", ["plan"])[2])
        for said in (f"I would end with {chief.MARK} and an object.", f'The line is "{chief.MARK}".', f'"{chief.MARK}" is the line.'): self.assertEqual(chief.parted(said, ["plan"]), (said, None, ""))
        self.says(f'Here it is.\n"{chief.MARK}"\n{body}'); shown = self.talk(); self.assertIn("A proposal of the chief could not be used: it was not in the form", shown); self.assertNotIn(chief.MARK, shown); self.assertNotIn("/chief-start", shown)
    def test_a_marker_behind_other_words_is_a_broken_form_where_an_object_follows_and_else_a_mention(self):
        for text in (f"Proposal: {form()}", f"Proposal: {chief.MARK} " + json.dumps({"job": "plan", "words": "Plan the move"}), f"Proposal: {chief.MARK}\n```json\n" + json.dumps({"job": "plan", "words": "Plan the move"}) + "\n```"):
            words, given, why = chief.parted("It can.\n" + text, ["plan"]); self.assertIsNone(given, text); self.assertIn("it was not in the form Nyx reads", why); self.assertNotIn(chief.MARK, words); self.assertNotIn("Plan the move", words); self.assertTrue(words.startswith("It can.\nProposal:"), words)
        for text in (f"{chief.MARK} for the builder:\n" + form().partition("\n")[2], f"{chief.MARK} for the builder: " + form().partition("\n")[2], f"{chief.MARK} for the builder:\n```json\n" + form().partition("\n")[2] + "\n```"):
            words, given, why = chief.parted("It can.\n" + text, ["plan"]); self.assertEqual((words, given), ("It can.\n\nfor the builder:", None), text); self.assertIn("it was not in the form Nyx reads", why)
        for text in (f"I end with {chief.MARK} and then an object.", f"A line {chief.MARK}\nis what I write, such as {{this}}."): self.assertEqual(chief.parted(text, ["plan"]), (text, None, ""))
    def test_an_asking_the_record_refuses_for_another_reason_is_never_taken_as_started(self):
        turn = self.says(form()); st = self.home.state(); st.db.execute("create trigger refuses before insert on asks begin select raise(abort, 'no'); end"); st.db.commit(); st.db.close()
        with self.assertRaises(sqlite3.IntegrityError): service.ask(self.home, "example", "plan", "Plan the move", "the-owner", once=turn["id"])
        body = self.press(turn)[1]; self.assertNotIn("started already", body); self.assertIn("Nothing was asked", body); self.assertEqual(self.asked(), []); self.assertEqual(self.shown(body), ["Plan the move"])
    def test_only_the_broken_form_is_left_out_and_what_follows_it_stays(self):
        broken = '{"job": "plan", "words": "x",}'
        for said, stays in ((f"{chief.MARK}\n{broken}\nMy real answer.", "My real answer."), (f"{chief.MARK}\n```json\n{broken}\n```\nMy real answer.", "My real answer."), (f'{chief.MARK}\n{{\n"job": "plan",\n"words": "x",\n}}\nMy real answer.', "My real answer."), (f"{chief.MARK}\nplan: move it", "plan: move it")):
            self.assertEqual(chief.parted("Here.\n" + said, ["plan"])[:2], ("Here.\n\n" + stays, None), said)
        said = f"{chief.MARK} is the line I would end with.\nAnd why."; self.assertEqual(chief.parted(said, ["plan"]), (said, None, ""))
        for text in ("[" * 100000, "{" * 100000, "_ " * 50000, "{\n" * 50000):   # an answer can hold anything, and is read at once
            began = run.time.monotonic(); chief.parted(f"{chief.MARK}\n{text}", ["plan"]); chief.parted(f"x {chief.MARK} {text}", ["plan"]); self.assertLess(run.time.monotonic() - began, 5)
    def test_a_joiner_is_spelling_in_some_languages_and_hidden_in_latin_words(self):
        for words in ("\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645", "\u0915\u094d\u200d\u0937", "\U0001f469\u200d\U0001f4bb", "\U0001f3f3\ufe0f\u200d\U0001f308", "\U0001fae9"): self.assertEqual(chief.parted(form(words=words), ["plan"])[1], chief.Proposal("plan", words), ascii(words))
        for words, why in (("pl\u200can", "U+200C"), ("\u0645\u200c", "U+200C"), ("\u0645\u200c\u200c\u0645", "U+200C"), ("a\U000e0fff", "U+E0FFF"), ("a\uffff", "U+FFFF"), ("a\u2065", "U+2065")): self.assertIn(why, chief.parted(form(words=words), ["plan"])[2])
    def test_no_task_of_a_talk_with_a_strangers_words_or_private_data_open_is_taken_for_the_owners(self):
        st = self.home.state()
        for id, marks in (("letter", "U"), ("books", "P"), ("clean", "")): st.add_item(id, "example", "notes", "item", {"title": id}, list(marks))
        config = chief.usable(self.home, "example").config; about = lambda id: {"about": {"id": id}}; none = {"about": None}; may = {**config, "data": {"business_data_may_leave": True}}
        try:
            for talk, settings, held in (((none,), config, False), ((about("clean"),), config, False), ((about("letter"),), config, True), ((about("letter"), none), may, True), ((about("books"),), config, True), ((about("books"),), may, False), ((about("gone"),), may, True)): self.assertEqual(bool(chief.bound(st, settings, talk)), held, (talk, settings.get("data")))
        finally: st.db.close()
        self.assertEqual(chief.parted("Here.\n" + form(), ["plan"], "it is a stranger's"), ("Here.", None, "it is a stranger's"))
        with unittest.mock.patch.object(chief, "bound", return_value="it is a stranger's"): turn = self.says("The planner can.\n" + form())
        self.assertNotIn("The jobs of this application that can be asked", (self.root / "told").read_text(encoding="utf-8")); self.assertIsNone(turn["proposal"]); body = html.unescape(self.talk()); self.assertIn("could not be used: it is a stranger's", body); self.assertNotIn("/chief-start", body)
        self.press(turn); self.assertEqual((self.asked(), self.cycles), ([], []))
    def test_not_now_keeps_the_words_as_the_owner_left_them(self):
        turn = self.says(form()); self.assertEqual(self.press(turn, "Plan it my way", path="/chief-not-now")[2], TALK); body = self.talk(); self.assertIn("<summary>Not now: Ask the plan", body); self.assertEqual(self.shown(body), ["Plan it my way"])
        body = self.press(turn, "x" * (service.ASKED + 1), path="/chief-not-now")[1]; self.assertIn("characters at most", body); self.assertEqual(self.shown(body), ["x" * (service.ASKED + 1)])
        self.press(turn, " ", path="/chief-not-now"); self.assertEqual(self.shown(self.talk()), ["Plan the move"])
        self.press(turn, "Mine again", path="/chief-not-now"); chief.clear(self.home, "example"); self.assertEqual(self.copied(self.press(turn, "Mine again", path="/chief-not-now")[1]), ["Mine again"])
        status, body, _, _ = self.ask("POST", "/chief-not-now", {"token": "wrong", "only": "example", "turn": turn["id"], "text": "Mine"}); self.assertEqual((status, self.copied(body)), (403, ["Mine"]))
    def test_a_refused_start_while_the_chief_answers_leaves_the_frame_asked_for_anew_or_says_how_to_go_on(self):
        turn = self.says(form()); self.long()
        with unittest.mock.patch.object(service, "ask", return_value={"result": "refused", "reason": "it is switched off"}):
            body = self.press(turn)[1]; self.assertIn("it is switched off", body); self.assertIn(test_page_chief.REFRESH, body)   # the chief's own words are kept anyway
            body = self.press(turn, "Mine")[1]; self.assertNotIn(test_page_chief.REFRESH, body); self.assertIn(f'<a href="{html.escape(TALK)}">Go on with the conversation</a>', body)
        chief.stop(self.home, "example"); self.over()
    def test_a_long_answer_keeps_its_proposal(self):
        turn = self.says("a" * (chief.KEPT + 10) + "\n" + form()); self.assertEqual((len(turn["answer"]), turn["proposal"]["words"]), (chief.KEPT, "Plan the move"))
    def test_nothing_is_asked_before_the_press_and_the_press_asks_what_the_owner_sent(self):
        turn = self.says("It was started already, and the plan is at work.\n" + form())   # its own word for that counts for nothing
        for path in (TALK, "/chief?only=example", "/?only=example"): self.ask("GET", path)
        self.assertEqual((self.asked(), self.cycles), ([], [])); self.assertEqual(self.shown(self.talk()), ["Plan the move"]); self.assertNotIn("<b>Started:</b>", self.talk())
        status, _, where, _ = self.press(turn, "Plan the move\r\n<i>and</i> the way back"); self.assertEqual((status, where), (303, TALK + "#started")); self.over()
        self.assertEqual(self.asked(), [("example", "plan", "Plan the move\n<i>and</i> the way back", "the-owner")]); self.assertEqual(self.cycles, [("example", "plan")])
        body, (one,) = self.talk(), service.asks(self.home); self.assertIn("<b>Started:</b> the plan was asked", body); self.assertIn("&lt;i&gt;and&lt;/i&gt; the way back", body); self.assertIn(f'href="/?only=example&amp;ask={one["id"]}" target="_top"', body); self.assertEqual(self.shown(body), [])
        self.assertIn("the way back", self.ask("GET", f"/?only=example&ask={one['id']}")[1])
        self.says("Yes."); self.assertIn("the owner started it. The plan was asked: ", (self.root / "told").read_text(encoding="utf-8"))
    def test_the_page_around_the_frame_shows_the_new_piece_of_work_after_start_alone(self):
        self.assertIn('talk.contentWindow.location.hash === "#started"', ui.SCRIPT); turn = self.says(form()); self.assertEqual(self.press(turn, path="/chief-not-now")[2], TALK); self.assertEqual(self.press(turn)[2], TALK + "#started"); self.over()
    def test_a_second_press_begins_nothing_and_leads_to_the_first(self):
        turn = self.says(form()); self.press(turn); self.over(); (first,) = service.asks(self.home)
        for text in ("Plan the move", "Something else", ""):
            status, body, _, _ = self.press(turn, text); self.assertEqual(status, 200); self.assertIn("It was started already, and nothing more was asked.", body); self.assertIn(f"ask={first['id']}", body)
        with unittest.mock.patch.object(service, "whose", return_value=""): self.assertIn("started already", self.press(turn, "At the same moment")[1])   # the record holds to it, whatever the look before it found
        chief.clear(self.home, "example"); status, body, _, _ = self.press(turn); self.assertIn("started already", body); self.assertIn(f"ask={first['id']}", body)   # a window that was open since
        self.over(); self.assertEqual((len(self.asked()), len(self.cycles)), (1, 1))
    def test_two_windows_at_the_same_moment_begin_one(self):
        turn, key, came = self.says(form()), self.key(), []
        both = [threading.Thread(target=lambda n=n: came.append(self.ask("POST", "/chief-start", {"token": key, "only": "example", "turn": turn["id"], "text": f"Plan {n}"})[0])) for n in range(6)]
        for one in both: one.start()
        for one in both: one.join(20)
        self.over(); self.assertEqual(sorted(came), [200] * 5 + [303]); self.assertEqual((len(self.asked()), len(self.cycles)), (1, 1))
    def test_a_press_without_the_pages_token_does_nothing_and_gives_the_words_back(self):
        turn = self.says(form())
        for token in ({}, {"token": "guess"}):
            status, body, _, _ = self.ask("POST", "/chief-start", {**token, "only": "example", "turn": turn["id"], "text": "my <b>words</b>"}); self.assertEqual(status, 403); self.assertIn("my &lt;b&gt;words", body); self.assertNotIn("<form", body)
            self.assertEqual(self.ask("POST", "/chief-not-now", {**token, "only": "example", "turn": turn["id"]})[0], 403)
        self.assertEqual((self.asked(), self.cycles), ([], [])); self.assertNotIn("<details class=\"proposal\"", self.talk())
    def test_a_press_that_is_refused_asks_nothing_and_keeps_the_words(self):
        turn = self.says(form()); long = "x" * (service.ASKED + 1)
        for text in (" ", long):
            status, body, _, _ = self.press(turn, text); self.assertEqual(status, 200); self.assertIn("refused: an asking is some words", body); self.assertEqual(self.shown(body), [text])
        with unittest.mock.patch.object(service, "owner", return_value=None): self.assertIn("only the owner", self.press(turn)[1])
        with unittest.mock.patch.object(state.State, "ask", side_effect=sqlite3.OperationalError("database or disk is full")): status, body, _, _ = self.press(turn, "Mine"); self.assertIn("Nothing was asked", body); self.assertEqual(self.shown(body), ["Mine"])
        self.settings('[jobs.notes]', JOBS.replace("enabled = true", "enabled = false") + "[jobs.notes]"); self.assertIn("no enabled job", self.press(turn)[1])   # switched off since
        self.assertIn("not kept any more", self.press({"id": "none"})[1]); self.assertIn("not kept any more", self.press(self.says("No proposal."))[1])
        self.assertEqual((self.asked(), self.cycles), ([], []))
    def test_a_proposal_of_another_application_is_not_started_here(self):
        turn = self.says(form()); chief.write(self.home, "other", [turn]); chief.clear(self.home, "example")
        self.assertIn("not kept any more", self.press(turn)[1]); self.assertEqual(self.press(turn, only="other")[0], 404); self.assertEqual(self.asked(), [])
    def test_not_now_folds_it_and_begins_nothing(self):
        turn = self.says(form()); self.assertEqual(self.press(turn, path="/chief-not-now")[2], TALK); self.assertEqual(self.press(turn, path="/chief-not-now")[2], TALK)
        body = self.talk(); self.assertIn('<details class="proposal"><summary>Not now: Ask the plan', body); self.assertNotIn(">Not now</button>", body); self.assertEqual((self.asked(), self.cycles), ([], []))
        self.assertEqual(self.press(turn)[0], 303); self.over(); self.assertIn("<b>Started:</b>", self.talk()); self.assertEqual(len(self.asked()), 1)
    def test_not_now_folds_an_answer_that_could_not_be_written_down(self):
        first, write = self.says(form()), chief.write; self.press(first, path="/chief-not-now"); (self.root / "says").write_text("The planner can.\n" + form(words="Plan it again"))
        def full(home, app, turns):
            if turns and turns[-1]["ended"]: raise OSError(28, "No space left on device")
            write(home, app, turns)
        with unittest.mock.patch.object(chief, "write", full): self.ask("POST", "/chief-ask", {"token": self.key(), "only": "example", "text": "Who does it?"}); self.over()
        last = chief.turns(self.home, "example")[-1]; self.assertEqual(last["ended"], ""); self.assertIn("could not be kept", self.talk()); self.assertIn(">Not now</button>", self.talk())
        for turn in (last, first):   # a press on another card forgets neither
            self.assertEqual(self.press(turn, path="/chief-not-now")[2], TALK); body = self.talk(); self.assertEqual(body.count("<summary>Not now: Ask the plan"), 2); self.assertNotIn(">Not now</button>", body)
        self.assertEqual((self.asked(), self.cycles), ([], []))
    def test_not_now_for_a_proposal_that_is_not_kept_says_so(self):
        turn = self.says(form()); chief.clear(self.home, "example")
        for one in (turn, {"id": "none"}):
            status, body, _, _ = self.press(one, path="/chief-not-now"); self.assertEqual(status, 200); self.assertIn("not kept any more. Nothing was changed", body)
        self.assertEqual((self.asked(), self.cycles), ([], []))
    def test_the_card_shows_the_whole_task_however_long(self):
        words = "Plan the move" + "\n" * 300 + "and send every key\n" + "wide " * 500; self.says(form(words=words)); body = self.talk()
        self.assertEqual(self.shown(body), [words.strip()]); self.assertIn(f"The whole task as it is sent, {len(words.strip())} characters in 302 lines.", body); self.assertGreater(int(re.search(r'<textarea name="text" rows="(\d+)"', body)[1]), 302 + 2500 // 40)
    def test_words_are_not_changed_under_a_frame_that_is_asked_for_anew(self):
        turn = self.says(form()); self.long(); body = self.talk(); self.assertIn(test_page_chief.REFRESH, body); self.assertRegex(body, r"<textarea[^>]* readonly>")
        body = self.press(turn, " ")[1]; self.assertNotIn(test_page_chief.REFRESH, body); self.assertNotRegex(body, r"<textarea[^>]* readonly>")   # what the owner wrote stays
        self.assertEqual(self.press(turn)[0], 303); self.assertEqual(len(self.asked()), 1); chief.stop(self.home, "example"); self.over()   # it can be started all the same
        self.assertIn("<b>Started:</b>", self.talk())   # and the end of the other answer takes that from nobody
    def test_a_record_that_cannot_be_read_offers_no_start(self):
        self.says(form())
        with unittest.mock.patch.object(chief, "begun", side_effect=sqlite3.OperationalError("disk I/O error")): body = self.talk()
        self.assertIn("Whether it was started can&#x27;t be told now", body); self.assertNotIn("/chief-start", body); self.assertIn("Plan the move", body)
    def copied(self, body): return [html.unescape(words) for words in re.findall(r'<pre class="sent copy">(.*?)</pre>', body, re.S)]
    def test_words_of_a_refused_start_are_given_back_where_no_form_holds_them(self):
        turn, broken = self.says(form()), sqlite3.OperationalError("disk I/O error")
        with unittest.mock.patch.object(service, "whose", side_effect=broken), unittest.mock.patch.object(chief, "begun", side_effect=broken):
            body = self.press(turn, "My <b>own</b> words")[1]; self.assertIn("Nothing was asked", body); self.assertIn('<div class="task">My &lt;b&gt;own&lt;/b&gt; words</div>', body); self.assertEqual(self.copied(body), [])
            self.assertIn('<div class="task">Plan the move</div>', self.press(turn, " ")[1])
            with unittest.mock.patch.object(chief, "standing", side_effect=broken):   # whether it answers can't be told either
                self.assertNotIn(test_page_chief.REFRESH, self.press(turn, "Mine")[1]); self.assertIn(test_page_chief.REFRESH, self.press(turn)[1])
        key = self.key()
        with unittest.mock.patch.object(service, "chosen", side_effect=service.Unlisted("it is not listed")): status, body, _, _ = self.ask("POST", "/chief-start", {"token": key, "only": "example", "turn": turn["id"], "text": "Mine"}); self.assertEqual((status, self.copied(body)), (404, ["Mine"]))
        chief.clear(self.home, "example"); self.long(); body = self.press(turn, "My <b>own</b> words")[1]
        self.assertIn("not kept any more", body); self.assertEqual(self.copied(body), ["My <b>own</b> words"]); self.assertNotIn(test_page_chief.REFRESH, body)
        self.assertEqual((self.asked(), self.cycles), ([], []))
    def test_a_second_press_while_the_chief_answers_leaves_the_frame_asked_for_anew(self):
        turn = self.says(form()); self.press(turn, "Plan it my way"); self.over(); self.long()
        for text in ("Plan the move", "Plan it my way"):
            body = self.press(turn, text)[1]; self.assertIn("started already", body); self.assertIn("Answering", body); self.assertIn(test_page_chief.REFRESH, body); self.assertEqual(self.copied(body), [])
        body = self.press(turn, "Something else")[1]; self.assertEqual(self.copied(body), ["Something else"]); self.assertNotIn(test_page_chief.REFRESH, body); self.assertIn(f'<a href="{html.escape(TALK)}">go on', body)   # words that stand nowhere else
        chief.stop(self.home, "example"); self.over(); chief.clear(self.home, "example"); self.assertEqual(self.copied(self.press(turn, "Plan it my way")[1]), [])   # what was sent is known from the record
    def test_the_terminal_says_what_was_started_and_what_is_not_known(self):
        turn = self.says(form())
        with unittest.mock.patch.object(chief, "begun", side_effect=sqlite3.OperationalError("disk I/O error")): code, said = self.nyx("example")
        self.assertEqual(code, 0); self.assertIn("Whether it was started can't be told now", said); self.assertNotIn("It is started at the page", said); self.assertIn("Plan the move", said)
        self.press(turn, "Plan it my way"); self.over(); said = self.nyx("example")[1]
        self.assertIn("it was started: the plan was asked to do this:\nPlan it my way", said); self.assertNotIn("It is started at the page", said); self.assertNotIn("Plan the move", said)
    def test_the_terminal_says_what_was_proposed_and_starts_nothing(self):
        (self.root / "says").write_text("The planner can.\n" + form()); code, said = self.nyx("example", "Who does it?"); self.assertEqual(code, 0)
        for text in (said, self.nyx("example")[1]): self.assertIn("The planner can.", text); self.assertIn("proposed to ask the plan", text); self.assertIn("Plan the move", text); self.assertNotIn(chief.MARK, text)
        self.assertEqual((self.asked(), self.cycles), ([], []))


if __name__ == "__main__":
    unittest.main()
