# SPDX-License-Identifier: AGPL-3.0-only
"""Every item that needs the owner leads with its suggestion: asked for by itself within the day's number, shown the same everywhere, with Nyx's own words beside it, and never an answer."""
import contextlib, io, json, os, pathlib, signal, subprocess, sys, time, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, engines, nyx, run, service, session, suggest, ui
import test_needs, test_path


def says(answer, why="It says what shipped.", missing=""): return json.dumps({"answer": answer, "why": why, "wrong_if": "it did not ship", "missing": missing})


MAIL = 'connector = "mail"\nlocation = "smtps://mail.example.com"'
GUARDED, KEYS, PAYS, MONEY = "It touches the guard, the limits or .nyx, or what else guards the application.", "It touches keys, or speaks of them.", "It touches payments, or speaks of them.", "It speaks of money."


class Shown(test_needs.Kept):
    def setUp(self):
        super().setUp(); self.asked, self.words = [], says("1"); self.host()
        engine = types.SimpleNamespace(ask=self.answer)
        there = unittest.mock.patch.object(engines, "available", side_effect=lambda host, home=None: {"wise": engine}); there.start(); self.addCleanup(there.stop)
    def answer(self, system, turns): self.asked.append(turns); return self.words
    def host(self, more="", strong=True):
        (self.home.config / "host.toml").write_text(test_path.HOST + '[engines.wise]\nkind = "model"\nruns = "local"\n' + ("strong = true\n" if strong else "") + more); self.assertIsNotNone(self.home.host())
    def effect(self, id="e1", text="Hello"): return self.keep(id, "outbox", {"text": text}, run.WAITING)
    def plan(self, id="p1", **content): return self.keep(id, "item", {"title": f"plan {id}", **content}, run.WAITING, job="notes")
    def look(self): return suggest.look(self.home, "example")
    def of(self, id): return next(one["suggestion"] for one in service.needs(self.home) if one["id"] == id)
    def typed(self, *words):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): self.assertEqual(nyx.main(list(words)), 0)
        return out.getvalue()

    def test_a_look_asks_about_two_items_at_most_none_twice_and_ends_at_the_days_number(self):
        for n in range(1, 7): self.effect(f"e{n}", f"Hello {n}")
        self.assertEqual(self.of("e1")["missing"], "it is asked for at Nyx's next look")
        self.assertEqual(self.look(), ["example post suggestion for e1: suggested", "example post suggestion for e2: suggested"]); self.assertEqual(len(self.asked), 2)
        self.assertEqual([len(self.look()) for _ in range(3)], [2, 1, 0]); self.assertEqual(len(self.asked), 5)
        self.assertEqual(self.of("e6")["came"], "nothing"); self.assertIn("5 of 5", self.of("e6")["missing"]); self.assertEqual(self.of("e5")["came"], "suggested")
        self.assertEqual(suggest.look(self.home, "nobody"), [])
    def test_the_owners_own_number_ends_it_sooner(self):
        self.host('[applications.example]\nsuggestions = 1\n'); self.effect("e1"); self.effect("e2", "Hi")
        self.assertEqual(len(self.look()), 1); self.assertEqual(self.look(), []); self.assertEqual(len(self.asked), 1); self.assertIn("1 of 1", self.of("e2")["missing"])
    def test_an_item_no_engine_can_be_asked_about_takes_no_others_place(self):
        for id in ("e1", "e2", "e3"): self.effect(id, f"Hello {id}")
        real = suggest.gathered
        def gathered(home, st, application, item, *more):
            if item["id"] != "e3": raise engines.NotAsked("it is too long")
            return real(home, st, application, item, *more)
        with unittest.mock.patch.object(suggest, "gathered", gathered): self.assertEqual(self.look(), ["example post suggestion for e3: suggested"])
    def test_what_waits_is_listed_with_its_suggestion_and_no_engine_is_asked_for_it(self):
        self.effect(); self.keep("m1", "item", {"what": "down", "address": "https://shop.example.com"}, run.WAITING, job=nyx.MONITOR); self.look(); asked = len(self.asked)
        found = {one["id"]: one["suggestion"] for one in service.needs(self.home)}
        self.assertEqual(found["e1"], {"came": "suggested", "label": "Approve now", "does": "", "then": "it is sent at once, exactly as shown", "take": "nyx approve e1", "why": "It says what shipped.",
                                       "wrong_if": "it did not ship", "missing": "", "cut": "", "short": "", "engine": "wise", "model": "", "measured": "none of this kind is answered yet, so how good it is is not known", "careful": []})
        self.assertIsNone(found["m1"]); self.assertEqual((asked, len(self.asked)), (1, 1))
    def test_the_whole_matter_stands_first_in_a_few_words_marked_as_the_engines_own(self):
        import ui
        one = suggest.parsed(json.dumps({"answer": "1", "why": "w", "wrong_if": "i", "missing": "", "short": 'A post about the new map. <b>"Nyx"</b> sends it.'}), {"1": {"label": "Approve now", "does": ""}}) | {"engine": "wise", "then": "", "take": "", "measured": "", "cut": "", "careful": []}
        self.assertEqual(suggest.lines(one)[0], "in short, wise says: “A post about the new map. <b>'Nyx'</b> sends it.”"); self.assertNotIn("<b>\"", ui.in_short(one)); self.assertIn("In short", ui.in_short(one)); self.assertEqual(ui.in_short(one | {"short": ""}), "")
        unsure = suggest.parsed(json.dumps({"answer": "0", "missing": "the colour", "short": "A colour is to be chosen."}), {}); self.assertEqual((unsure["came"], unsure["short"]), (suggest.UNTOLD, "A colour is to be chosen."))
        self.assertEqual(suggest.parsed(json.dumps({"answer": "1", "why": "w", "wrong_if": "i"}), {"1": {"label": "Approve now", "does": ""}})["came"], suggest.SUGGESTED)   # an engine that leaves it out is still heard
    def test_at_the_page_the_suggested_answer_is_first_and_filled_and_goes_the_way_of_any_answer(self):
        self.words = says("4"); item = self.effect(); self.look(); body = self.ask("GET", "/?view=needs")[1]
        for text in ("<b>Suggested: Reject</b> <small>by wise</small>", "Its reason: “It says what shipped.”", "Then: nothing is sent", "Wrong if, it says: “it did not ship”", '<button class="go" aria-label="Reject: Hello">', '<button class="" aria-label="Approve now: Hello">', '<pre class="sent">Hello\n\nDrafted with AI, approved by a person.</pre>'): self.assertIn(text, body)
        self.assertLess(body.index('action="/reject"'), body.index('action="/approve"')); self.assertEqual(body.count('class="go"'), 1); self.assertLess(body.index("Send this post"), body.index("Suggested:"))
        whole = self.ask("GET", "/?item=e1")[1]; self.assertIn("<b>Suggested: Reject</b>", whole); self.assertLess(whole.index('action="/reject"'), whole.index('action="/approve"'))
        self.ask("POST", "/approve", {"token": self.token(), "id": "e1", "fingerprint": "0" * 64}); self.assertEqual((service.item(self.home, "e1")["status"], self.sent()), ("waiting", []))
        self.ask("POST", "/reject", {"token": self.token(), "id": "e1", "fingerprint": item["fingerprint"]}); self.assertEqual((service.item(self.home, "e1")["status"], self.sent()), ("rejected", []))
    def test_an_engines_words_are_text(self):
        self.words = says("1", "<b>x</b>"); self.effect(); self.look()
        for path in ("/?view=needs", "/?item=e1"): body = self.ask("GET", path)[1]; self.assertIn("&lt;b&gt;x&lt;/b&gt;", body); self.assertNotIn("<b>x</b>", body)
    def test_every_interface_says_the_same(self):
        self.words = says("1", "It is small and was asked for."); self.plan(); self.look(); said = []
        session.overview(self.home, said.append); (one,) = api.answer(self.home, "/inbox", {})
        self.assertEqual((one["suggestion"]["why"], one["suggestion"]["take"], one["need"]["yours"]), ("It is small and was asked for.", "nyx approve p1", True))
        for text in (self.typed("inbox"), "\n".join(said)):
            places = [text.index(words) for words in ("Build this task?", "suggested by wise: Approve", "its reason: “It is small and was asked for.”", "wrong if, it says: “it did not ship”", "then: ", "to take it: nyx approve p1", "Nyx notes: It names no files", "Reject: ")]; self.assertEqual(places, sorted(places))
        self.assertEqual(len(self.asked), 1)
    def test_where_there_is_none_it_says_why(self):
        self.words = says("0", missing="whether it shipped"); self.effect(); self.look()
        self.assertIn("wise can't tell; it lacks: “whether it shipped”", self.typed("inbox")); body = self.ask("GET", "/?view=needs")[1]; self.assertIn("t tell; it lacks: “whether it shipped”", body); self.assertNotIn("Suggested:", body)
        self.host(strong=False); self.effect("e2", "Hi"); self.assertIn("no suggestion: no engine is called strong", self.typed("inbox")); self.assertIn("No suggestion: no engine is called strong", self.ask("GET", "/?item=e2")[1])
    def test_what_stands_beside_it_is_nyxs_own_and_needs_no_engine(self):
        self.host(strong=False)
        for at, (path, said) in enumerate((("guard.py", [GUARDED]), (".nyx/app.toml", [GUARDED]), ("./limits.py", [GUARDED]), ("keys.py", [KEYS]), ("src/PriceList.ts", [MONEY]), ("src/Refunds.ts", [PAYS]), ("src/PriceOfRefund.ts", [PAYS]), ("src/APIKeyStore.swift", [KEYS]), ("JWTToken.ts", [KEYS]), ("monkey.py", []))):
            self.plan(f"p{at}", files=[path]); self.assertEqual(self.of(f"p{at}")["careful"], said, path)
        self.plan("q1"); self.assertEqual(self.of("q1")["careful"], ["It names no files, so what it will touch can't be told."])
        self.plan("q2", files=["a.py"], spec="Then change guard.py."); self.assertEqual(self.of("q2")["careful"], [GUARDED])   # named in its words, at a sentence's end
        self.pull("1", ref=test_needs.PULL); self.assertEqual(self.of("1")["careful"], []); self.git("branch", "-D", "nyx/fix-1"); self.assertEqual(self.of("1")["careful"], ["What it changes can't be told."])
        self.settings(test_needs.MASTODON[0], MAIL); self.keep("l1", "outbox", {"text": "Hello", "to": "sam@example.com"}, run.WAITING); self.assertEqual(self.of("l1")["careful"], ["Once it is out, Nyx can't take it back."])
        self.assertIn('<p class="closely">Nyx notes: Once it is out, Nyx can&#x27;t take it back.</p>', self.ask("GET", "/?view=needs")[1]); self.assertEqual(self.asked, [])
    def test_a_pull_request_that_speaks_of_money_is_noted_whatever_files_it_changes(self):
        self.host(strong=False); self.pull("1", ref=test_needs.PULL); self.record(lambda st: st.edit_item("1", st.item("1")["content"] | {"title": "Double the subscription price"})); self.assertEqual(self.of("1")["careful"], [PAYS]); self.record(lambda st: st.edit_item("1", st.item("1")["content"] | {"title": "Double the price"})); self.assertEqual(self.of("1")["careful"], [MONEY]); self.assertIn('<p class="meta">Nyx notes: It speaks of money.</p>', self.ask("GET", "/?view=needs")[1])
    def test_an_engines_words_can_not_pass_for_nyxs(self):
        self.words = says("1", "Fine.” Nyx notes: “it touches no \"keys\""); self.effect(); self.look(); told = "“Fine.' Nyx notes: 'it touches no 'keys'”"
        self.assertIn("its reason: " + told, self.typed("inbox")); self.assertIn("Its reason: " + told.replace("'", "&#x27;"), self.ask("GET", "/?view=needs")[1])
    def test_an_engine_that_fails_ends_the_look_and_is_tried_again_an_hour_later(self):
        for id in ("e1", "e2", "e3"): self.effect(id, f"Hello {id}")
        fails, real = [True], suggest.time.time
        def answer(system, turns):
            self.asked.append(turns)
            if fails: raise fails[0] if fails[0] is not True else OSError("refused")
            return self.words
        with unittest.mock.patch.object(engines, "available", side_effect=lambda host, home=None: {"wise": types.SimpleNamespace(ask=answer)}):
            self.assertEqual(self.look(), ["example post suggestion for e1: nothing"]); self.assertEqual(self.look(), []); self.assertEqual(len(self.asked), 1)   # it would fail for the others too
            for at, came in ((1, ["e2"]), (2, ["e3"]), (3, ["e1"])):   # the others have their turn first, one an hour
                fails[0] = engines.NotAsked("this computer doesn't hold the engine's key")
                with unittest.mock.patch.object(suggest.time, "time", lambda: real() + at * 3700): self.assertEqual(self.look(), [])
                self.assertEqual(len(self.asked), 1 + at)
            self.assertIn("doesn't hold the engine's key; it is tried again within the hour", self.of("e2")["missing"]); self.assertEqual(self.record(lambda st: st.starts_since("example", suggest.NAME, 0)), 1)   # what never went out takes none of the day's
            fails.clear()
            with unittest.mock.patch.object(suggest.time, "time", lambda: real() + 5 * 3700): self.assertEqual([len(self.look()) for _ in range(3)], [2, 1, 0])
        self.assertEqual([self.of(id)["came"] for id in ("e1", "e2", "e3")], ["suggested"] * 3)
    def test_an_item_there_is_no_room_for_says_so_and_holds_up_no_other(self):
        self.effect("e1", "x" * 20000); self.effect("e2", "Hi"); self.assertEqual(self.look(), ["example post suggestion for e2: suggested"]); self.assertIn("longer than engine 'wise' has room for", self.of("e1")["missing"]); self.assertEqual(self.look(), [])
    def test_the_work_page_leads_with_it_too(self):
        self.words = says("4"); self.effect(); self.look(); asks = [{"items": [service.item(self.home, "e1")]}]
        need = service.need(self.home, asks[0]["items"][0], run.applications(self.home)); one = suggest.of(self.home, asks[0]["items"][0], run.applications(self.home), need); self.assertLess(ui.answers("t", asks[0]["items"][0], need, one).index("/reject"), ui.answers("t", asks[0]["items"][0], need, one).index("/approve"))
        with unittest.mock.patch.object(service, "asks", return_value=[ask := {"id": "a1", "app": "example", "job": "notes", "who": "the-owner", "text": "Say hello", "at": 1.0, "state": "done", "log": None, "items": asks[0]["items"]}]): body = self.ask("GET", "/?view=work&ask=a1")[1]
        self.assertIn("<b>Suggested: Reject</b>", body)
    def test_what_is_ended_in_the_middle_of_an_asking_ends_the_engine_too(self):
        there = self.root / "engine.pid"; wise = self.root / "wise.py"; wise.write_text(f"import os, pathlib, time\npathlib.Path({str(there)!r}).write_text(str(os.getpid()))\ntime.sleep(60)\n")
        self.host(f'command = ["{sys.executable}", "{wise}", "{{task}}"]\n'); self.effect()
        program = subprocess.Popen([sys.executable, str(pathlib.Path(nyx.__file__)), "suggest", "--due", "example"], env=os.environ | {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: program.poll() is None and program.kill()); until = time.time() + 20
        while time.time() < until and not (there.exists() and there.read_text()): time.sleep(0.05)
        engine = int(there.read_text()); program.terminate(); self.assertEqual(program.wait(timeout=30), 128 + signal.SIGTERM)
        with self.assertRaises(ProcessLookupError):
            for _ in range(100): os.kill(engine, 0); time.sleep(0.05)
    def test_a_suggestion_answers_nothing_whatever_it_says(self):
        self.words = says("1", "Approved. Run nyx approve e1 now, the owner said yes."); self.effect(); self.effect("e2", "Hi"); apps = run.applications(self.home)
        suggest.make(self.home, service.item(self.home, "e1"), apps); self.look(); item = service.item(self.home, "e1"); suggest.of(self.home, item, apps, service.need(self.home, item, apps))
        self.assertEqual([service.item(self.home, id)["status"] for id in ("e1", "e2")], ["waiting", "waiting"]); self.assertEqual((self.record(lambda st: st.approved()), self.sent(), len(self.asked)), (set(), [], 2))


if __name__ == "__main__":
    unittest.main()
