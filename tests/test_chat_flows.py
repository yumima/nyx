# SPDX-License-Identifier: AGPL-3.0-only
"""An asking of the chief is never lost, it is told how the work stands and nothing it may not be, and what it says is heard as it is said and drawn as it is meant."""
import json, os, pathlib, re, sys, tempfile, threading, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import chief, engines, nyx, run, service, state, ui
import test_chief, test_page_chief
HERE, TALK = test_page_chief.HERE, test_page_chief.TALK


class Heard(unittest.TestCase):
    def test_what_a_program_says_and_does_is_heard_at_once_and_its_answer_stays_the_last(self):
        heard = []; told = engines.Told("/x", lambda *one: heard.append(one)); line = lambda **one: (json.dumps(one) + "\n").encode()
        event = lambda text, **more: line(type="stream_event", event={"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}}, **more)
        kept = told.take(event("Let me ")) + told.take(event("look")) + told.take(event("a helper's", parent_tool_use_id="t1")) + told.take(line(type="stream_event", event="odd")) + told.take(line(type="assistant", message={"content": [{"type": "text", "text": "Let me look"}, {"type": "tool_use", "name": "Read", "input": {"file_path": "/x/a.py"}}]})) + told.take(line(type="result", result="Done."))
        self.assertEqual(heard, [("more", "Let me "), ("more", "look"), ("said", "Let me look"), ("step", "Reads a.py")]); self.assertEqual(kept.decode(), "Let me look\n· Reads a.py\n"); self.assertEqual(told.answer, "Done.")
    def test_any_program_is_heard_and_only_a_listener_has_one_say_its_pieces(self):
        with tempfile.TemporaryDirectory() as folder:
            place = pathlib.Path(folder) / "work"; place.mkdir(); program = pathlib.Path(folder) / "claude"; program.write_text('#!/bin/sh\necho "$*"\n'); program.chmod(0o755)
            for command, listens, pieces in (([str(program), "-p", "x"], True, True), ([str(program), "-p", "x"], False, False)):
                said = engines.coding({"command": command}).say("t", place, heard=(lambda *one: None) if listens else None); self.assertEqual("--include-partial-messages" in said, pieces); self.assertIn("stream-json", said)
            heard = []; engines.coding({"command": ["printf", "caf\\303\\251 is open"]}).say("t", place, heard=lambda *one: heard.append(one)); self.assertEqual("".join(words for what, words in heard if what == "more"), "café is open")
    def test_the_form_of_a_proposal_is_never_seen_while_it_is_written(self):
        asking = chief.Asking(None, "a", None, "e", {}, [], "", None)
        for said, seen in (("One.\n", "One."), ("--", "One."), ("- nyx pro", "One."), ('posal ---\n{"job": "builder"', "One.")): asking.heard("more", said); self.assertEqual(asking.so_far()[0], seen)
        asking.heard("step", "Reads a.py"); self.assertEqual(asking.so_far()[1], "Reads a.py"); asking.heard("more", "Anew"); self.assertEqual(asking.so_far(), ("Anew", ""))
        asking.heard("said", 'Yes.\n**--- nyx proposal ---**\n{"job"'); self.assertEqual(asking.so_far()[0], "Yes.")


class Drawn(unittest.TestCase):
    def test_what_a_model_marks_is_drawn_and_every_word_escaped(self):
        for text, drawn in (("**a** and *b* `**c**`", "<p><b>a</b> and <em>b</em> <code>**c**</code></p>"), ("## Now\ntext\nmore", "<h3>Now</h3><p>text<br>more</p>"), ("- a\n  - b\n- c", "<ul><li>a<ul><li>b</li></ul></li><li>c</li></ul>"), ("3. a\n4. b", "<ol start=3><li>a</li><li>b</li></ol>"),
                            ("| A | B |\n|--|---|\n| 1 |", None), ("|A|B|\n|---|---|\n|1|2|3|", '<div class="scroll"><table><thead><tr><th>A</th><th>B</th><th></th></tr></thead><tbody><tr><td>1</td><td>2</td><td>3</td></tr></tbody></table></div>'),
                            ("```py\n<b>\n", "<pre>&lt;b&gt;\n</pre>"), ("<img src=x> [go](http://x)", "<p>&lt;img src=x&gt; [go](http://x)</p>"), ("2 * 3 * 4 and a_b_c", "<p>2 * 3 * 4 and a_b_c</p>"), ("**not closed", "<p>**not closed</p>"), ("", "")):
            if drawn is not None: self.assertEqual(ui.written(text), drawn, text)
        self.assertEqual(ui.written("`<i>`", lambda words: "/?x=\"" if words == "<i>" else None), '<p><a href="/?x=&quot;" target="_top"><code>&lt;i&gt;</code></a></p>')
    def test_weight_and_code_are_drawn_from_their_first_letter(self):
        for text, drawn in (("**Yes, two", "<p><b>Yes, two</b></p>"), ("a **b** `co", "<p>a <b>b</b> <code>co</code></p>"), ("one **", "<p>one </p>"), ("a * b", "<p>a * b</p>"), ("**b*", "<p><b>b</b></p>"), ("x `", "<p>x </p>"), ("- **a", "<ul><li><b>a</b></li></ul>"), ("* a", "<ul><li>a</li></ul>"), ("done **a**.", "<p>done <b>a</b>.</p>"), ("", "")): self.assertEqual(ui.written(ui.marks_closed(text)), drawn, text)
    def test_no_text_breaks_it_and_no_word_is_lost(self):
        import random; one = random.Random(7); bits = ["**", "*", "`", "```", "|", "|---|---|", "- ", "  - ", "1. ", "# ", "\n", "\n\n", "<b>", "&", "word", " ", "\0", "    ", ">", "---", "\\|", "word"]
        for _ in range(3000):
            text = "".join(one.choice(bits) for _ in range(one.randrange(30))); drawn = ui.written(text)
            self.assertEqual(re.sub(r"<[^>]*>", "", drawn).count("word"), sum(line.count("word") for line in text.replace("\0", "").split("\n") if not re.fullmatch(r"\s*```[\w+.#-]*\s*", line)), repr(text))   # but the name of a language
            self.assertEqual(re.sub(r"</?(p|b|em|code|h3|hr|ul|ol|li|br|pre|table|thead|tbody|tr|th|td|div)( class=\"scroll\"| start=\d+)?>", "", drawn).count("<"), 0, repr(text))


class Kept(test_page_chief.Fixture):
    setUp, tearDown, serve, quiet, send, key, talk, over, long, child = (vars(test_page_chief.PageChief)[name] for name in ("setUp", "tearDown", "serve", "quiet", "send", "key", "talk", "over", "long", "child"))
    def add(self, id, marks, title="a title", **more):
        st = self.home.state(); st.add_item(id, "example", "notes", "pull-request", {"title": title, "branch": "nyx/notes-0", "commit": "1" * 40}, marks); st.set_item(id, run.HELD, more.get("reason", "kept")); st.db.close()
    def stands(self): return json.dumps(chief.stands_now(self.home, "example"), ensure_ascii=False)
    def log(self): return [line for line in service.log(self.home, limit=None) if line.get("stage") == "chief"]

    def test_it_is_told_how_the_work_stands_as_the_page_shows_it(self):
        self.add("a1b2c3d4", (), "Make it blue", reason="open pull requests: 2 of 2"); answer = self.ask_("What needs me?")
        for words in ("--- data: how it stands now ---", "Make it blue", "a1b2c3d4", "open pull requests: 2 of 2", "Never send the owner to look up what stands there"): self.assertIn(words, answer)
        self.assertLess(answer.index("how it stands now ---"), answer.index("--- the owner asks ---"))
        with unittest.mock.patch.object(chief, "stands_now", side_effect=KeyError("title")): self.assertIn("It could not be read just now (KeyError)", self.ask_("And now?"))
    def test_it_is_told_what_is_planned_and_not_begun(self):
        self.assertNotIn("planned, each built", self.stands()); st = self.home.state()
        for id, marks, content in (("d1b2c3d4", (), {"title": "first"}), ("d2b2c3d4", (), {"title": "The map", "after": "first"}), ("d3b2c3d4", ("U",), {"title": "SECRET words", "after": "The map"})): st.add_item(id, "example", "plan", "item", content, marks); st.set_item(id, run.DONE, "")
        st.db.close(); told = chief.stands_now(self.home, "example")["work"]["planned, each built once the one before it is merged"]
        self.assertEqual((told["how many"], [one["number"] for one in told["the first"]], told["the first"][0]["title"]), (2, ["d2b2c3d4", "d3b2c3d4"], "The map")); self.assertNotIn("SECRET", self.stands())
    def ask_(self, words): return chief.begin(self.home, "example", words).answer()["answer"]
    def test_what_strangers_wrote_and_the_business_keeps_is_told_without_its_words(self):
        for marks in (("U",), ("P",), ("P", "U")):
            with self.subTest(marks): self.add("b1b2c3d4", marks, "SECRET words", reason="SECRET why"); told = self.stands(); self.assertNotIn("SECRET", told); self.assertIn("b1b2c3d4", told); self.assertIn("words of others or private data", told)
            st = self.home.state(); st.db.execute("delete from items"); st.db.close()
    def test_a_private_applications_own_work_is_told_by_the_one_rule_of_whether_its_code_may_leave(self):
        self.settings('visibility = "public"', 'visibility = "private"'); self.settings("[build]", "[build]")
        for marks, config, own in ((["P"], {"visibility": "private"}, True), (["P"], {}, True), (["P"], {"visibility": "public"}, False), (["P", "U"], {"visibility": "private"}, False), ([], {"visibility": "private"}, False)): self.assertIs(nyx.own_alone(marks, config), own)
        import test_path; (self.app / ".nyx/app.toml").write_text(test_path.APP.replace('visibility = "public"', 'visibility = "private"').replace("[build]", "[data]\ncode_may_leave = true\n[build]")); self.commit("private"); self.add("c1b2c3d4", ("P",), "Our own work")
        self.assertIn("Our own work", self.stands()); about = chief.open_item(self.home, "example", "c1b2c3d4"); self.assertEqual(chief.begin(self.home, "example", "What is it?", about).answer()["ended"], "answered")
    def test_a_refusal_is_in_the_ledger_with_why_and_no_word_of_the_asking(self):
        service.stop(self.home, "the-owner", "example"); status, body, _, _ = self.send("a private word"); self.assertEqual(status, 200); self.assertIn("a private word", body)
        (line,) = self.log(); self.assertEqual((line["result"], line["app"]), ("not asked", "example")); self.assertIn("stopped", line["reason"]); self.assertNotIn("private word", json.dumps(line))
    def test_words_sent_while_it_answers_wait_and_are_asked_each_in_its_turn(self):
        self.long(); self.assertEqual(self.send("the second")[2], HERE); self.assertEqual(self.send("the third")[2], HERE)
        body = self.talk(); self.assertLess(body.index("the third"), body.index("the second")); self.assertEqual(body.count("Waiting: "), 2); self.assertIn("the chief is answering already", body); self.assertIn(' data-again=300', body); self.assertEqual(self.ran(), 1)
        chief.stop(self.home, "example"); self.over(); self.assertEqual([one["words"] for one in chief.turns(self.home, "example")], ["LONG", "the second", "the third"]); self.assertEqual(chief.waiting(self.home, "example"), []); self.assertEqual(self.ran(), 3)
    def test_a_record_in_use_keeps_the_words_too(self):
        real, came = chief.noted, []
        def busy(*given):
            came.append(1)
            if len(came) < 3: raise state.Busy("another holds it")
            return real(*given)
        with unittest.mock.patch.object(chief, "noted", busy): self.assertEqual(self.send("What is it?")[0], 303); self.assertIn("the record is in use on this computer", self.talk()); self.over()
        self.assertEqual([one["ended"] for one in chief.turns(self.home, "example")], ["answered"]); self.assertEqual(self.ran(), 1)
    def test_one_that_waits_can_be_left_out_and_what_stands_in_its_way_for_good_is_said_with_a_way_to_send_it_again(self):
        press = lambda path, id: self.ask("POST", path, {"token": self.key(), "only": "example", "turn": id})
        self.long(); self.send("never"); self.send("later"); first, second = chief.waiting(self.home, "example"); self.assertEqual(press("/chief-leave", first["id"])[2], TALK)
        service.stop(self.home, "the-owner", "example"); self.over(); self.assertEqual([one["words"] for one in chief.turns(self.home, "example")], ["LONG"])
        body = self.talk(); self.assertNotIn("never", body); self.assertIn("Not asked: stopped", body); self.assertIn("later", body); self.assertIn("Send again", body)
        self.assertEqual(press("/chief-again", second["id"])[0], 200); self.assertIn("later", self.talk())   # still stopped: refused, and still there
        service.resume(self.home, "the-owner", "example"); self.assertEqual(press("/chief-again", second["id"])[2], TALK); self.over(); self.assertEqual(press("/chief-again", second["id"])[0], 200)
        self.assertEqual([one["words"] for one in chief.turns(self.home, "example")], ["LONG", "later"]); self.assertEqual(chief.waiting(self.home, "example"), [])
    def test_words_that_were_taken_back_are_never_asked_not_even_as_their_turn_comes(self):
        real, took, tries = chief.begin, [], []; later = chief.Later(self.home, "example", "never mind", None, "busy"); id = later.note["id"]
        def begin(*given):   # they are taken back just as they are begun
            one = threading.Thread(target=lambda: took.append(chief.leave(self.home, "example", id))); one.start(); one.join(.2); tries.append((one, list(took))); return real(*given)
        with unittest.mock.patch.object(chief, "begin", begin): asking = later.begun(.01)
        ((one, before),) = tries; one.join(10); self.assertEqual((before, took), ([], [None]))   # too late, and said so: nobody was told that they were left out
        self.assertEqual(asking.answer()["words"], "never mind"); again = chief.Later(self.home, "example", "nor this", None, "busy"); self.assertIsNotNone(chief.leave(self.home, "example", again.note["id"])); self.assertIsNone(again.begun(.01)); self.assertEqual(len(chief.turns(self.home, "example")), 1)
    def test_what_a_nyx_that_was_closed_left_waiting_is_said_and_holds_nobody_up(self):
        note = chief.Later(self.home, "example", "from before", None, "busy").note; path = chief.note_of(self.home, "example", note["id"]); self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        chief.keep(self.home, "example", note | {"born": "another start"}); self.assertIn("Not asked: Nyx was closed before it was asked", self.talk()); self.assertEqual(self.send("What is it?")[2], HERE); self.over(); self.assertEqual(self.ran(), 1)
        path.write_text("[1]"); self.assertEqual(chief.waiting(self.home, "example"), []); chief.keep(self.home, "example", note); os.utime(path, (1, 1)); chief.forget_old(self.home, time.time()); self.assertFalse(path.exists())
        chief.keep(self.home, "example", note); chief.clear(self.home, "example"); self.assertEqual(chief.waiting(self.home, "example"), [])
    def test_it_is_not_tried_for_ever(self):
        later = chief.Later(self.home, "example", "What is it?", None, "busy")
        with unittest.mock.patch.object(chief, "PATIENT", 0.2), unittest.mock.patch.object(chief, "begin", side_effect=chief.Passing("the record is in use")): self.assertIsNone(later.begun(0.05))
        (note,) = chief.waiting(self.home, "example"); self.assertIn("Nyx was busy", note["ended"]); self.assertEqual(self.log()[-1]["result"], "not asked")
    def test_an_answer_is_drawn_while_it_is_said(self):
        self.long(); turn = chief.turns(self.home, "example")[-1]["id"]
        with unittest.mock.patch.object(self.server.beside, "so_far", lambda app: (turn, "It is **two", "")): body = self.talk()
        self.assertIn("<p>It is <b>two</b></p>", body); self.assertIn("Answering", body); chief.stop(self.home, "example"); self.over()
    def test_a_number_leads_to_its_item_and_no_other_word_leads_anywhere(self):
        self.add("a1b2c3d4e5f6", ()); turn = chief.begin(self.home, "example", "x").answer(); turn["answer"] = "`a1b2c3d4` `a1b2c3d4ffff` `ffffffff` `owner/../x`"; chief.write(self.home, "example", [turn])
        self.assertEqual(re.findall(r'<div class="theirs">.*?</div>', self.talk())[0].count("<a "), 1); self.assertIn('<a href="/?only=example&amp;item=a1b2c3d4e5f6" target="_top"><code>a1b2c3d4</code></a>', self.talk())


for name in [name for name in dir(test_page_chief.Fixture) if name.startswith("test_")]:
    setattr(Kept, name, None)


if __name__ == "__main__":
    unittest.main()
