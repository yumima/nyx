# SPDX-License-Identifier: AGPL-3.0-only
"""An owner finds a word again in what Nyx keeps: in the record of one application or of all, on the page, in a terminal and through the interface for a program."""
import html, json, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, chief, run, search, service, ui
from test_one_application import Two

MONTH = 30 * 86400


class Search(Two):
    def keep(self, id, kind="outbox", app="example", status=run.DONE, marks=(), at=None, **content):
        st = self.home.state()
        try:
            st.add_item(id, app, "post" if kind == "outbox" else "notes", kind, content, marks); st.set_item(id, status, "")
            if at: st.db.execute("update items set changed = ? where id = ?", (at, id))
        finally: st.db.close()
    def ids(self, words, *more): return [one["id"] for one in search.found(self.home, words, *more)["shown"]]
    def page(self, words="", kind="", only="example"): return ui.page(self.home, "token", only=only, view="search", words=words, kind=kind)

    def test_a_post_of_a_month_ago_is_found_among_thousands_with_the_same_few_questions(self):
        """The work is counted, not timed: how often the database is asked, and how often a text is read through."""
        self.keep("old", text="Our ferry sails on Sunday", at=time.time() - MONTH)
        def work():
            asked, read, real, plain = [], [], self.home.state, search.plain
            def state():
                st = real(); st.db.set_trace_callback(asked.append); return st
            with unittest.mock.patch.object(type(self.home), "state", lambda home: state()), unittest.mock.patch.object(search, "plain", lambda text: read.append(len(text)) or plain(text)):
                self.assertEqual(self.ids("ferry", "example"), ["old"])
            return len(asked), sum(read)
        few = work(); st = self.home.state(); st.db.execute("begin"); text = "a newer post about something else " * 6
        for n in range(3000): st.add_item(f"n{n}", "example", "post", "outbox", {"text": text}, ())
        st.db.execute("commit"); st.db.close(); many = work()
        self.assertEqual(many[0], few[0]); self.assertLessEqual(many[1] - few[1], 3000 * (len(text) + 1))   # each text once
    def test_capitals_accents_and_words_without_spaces_make_no_difference(self):
        self.keep("a", text="Die FÄHRE nach Łódź"); self.keep("b", text="明天开会，请准时到"); self.keep("c", text="Cafe\u0301 at STRASSE nine")
        for words, id in (("fahre", "a"), ("Fähre NACH", "a"), ("nach die", "a"), ("开会", "b"), ("café", "c"), ("CAFE straße", "c")):
            with self.subTest(words): self.assertEqual(self.ids(words, "example"), [id])
        self.assertEqual(self.ids("fähre 开会"), [])   # every word, in one thing
        self.assertIn("<mark>FÄHRE</mark>", self.page("fahre")); self.assertIn("<mark>Cafe\u0301</mark>", self.page("cafe"))
    def test_nothing_of_another_application_is_shown_where_one_is_chosen(self):
        self.keep("here", text="a lantern here"); self.keep("there", app="another", text="a lantern there")
        for app, text in (("example", "a lantern asked here"), ("another", "a lantern asked there")):
            st = self.home.state(); st.ask(f"ask-{app}", app, "notes", text, "the-owner"); st.db.close(); self.talk(app, f"a lantern in {app}", "yes")
        self.assertEqual({one["app"] for one in search.found(self.home, "lantern", "example")["shown"]}, {"example"}); self.assertEqual(search.found(self.home, "lantern", "example")["found"], 3)
        self.assertEqual(search.found(self.home, "lantern")["found"], 6)
        one, every = self.page("lantern"), self.page("lantern", only=""); self.assertNotIn("lantern there", one.split('class="found"')[1]); self.assertIn("there", every.split('class="found"')[1]); self.assertIn("another</small>", every)
        with self.assertRaises(service.Unlisted): search.found(self.home, "lantern", "nothing")
    def talk(self, app, words, answer):
        path = chief.file_of(self.home, app); path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"turns": [{"id": "ab12", "at": time.time(), "words": words, "about": "", "engine": "strong", "answer": answer, "ended": "answered", "why": "", "ended_at": time.time(), "stale": "", "proposal": None, "unusable": ""}]}))
    def test_each_kind_is_found_says_what_it_is_and_opens_where_it_stands(self):
        self.keep("task1", "item", status=run.WAITING, title="Paint the harbour", spec="blue"); self.keep("change1", "pull-request", title="The harbour is blue", branch="nyx/harbour-only-here"); self.keep("post1", text="See the harbour"); self.keep("report1", "report", title="Weekly", body="first line\nthe harbour is quiet\nlast line")
        st = self.home.state(); st.ask("ask1", "example", "notes", "make the harbour shine", "the-owner"); st.db.close(); self.talk("example", "how is it?", "The harbour is fine")
        shown = {one["kind"]: one for one in search.found(self.home, "harbour", "example")["shown"]}; self.assertEqual(set(shown), set(search.KINDS))
        self.assertEqual((shown["report"]["title"], shown["report"]["line"]), ("Weekly", "the harbour is quiet")); self.assertEqual((shown["task"]["stands"], shown["change"]["stands"], shown["talk"]["line"]), ("waiting", service.ENDED[run.DONE], "The harbour is fine"))
        page = self.page("harbour"); self.assertEqual([part in page for part in ("item=task1", "ask=ask1", "turn=ab12", "6 found")], [True] * 4)
        for kind, one in shown.items(): self.assertEqual(self.ids("harbour", "example", kind), [one["id"]])
        self.assertEqual(self.ids("harbour-only-here"), [])   # a branch's name is no word of it
        self.assertIn('#turn-ab12"', ui.chief_page(self.home, "token", "example", turn="ab12")); self.assertNotIn("<i>odd", ui.chief_page(self.home, "token", "example", turn='"><i>odd'))
        with self.assertRaises(service.Unlisted): search.found(self.home, "harbour", "example", "nothing")
    def test_words_of_strangers_are_text_and_marked(self):
        self.keep("bad", "item", status=run.WAITING, marks=("U",), title="A wish", report="post 12 by eve, 1 May:\n<script>alert(1)</script> anchor \x1b[31m"); st = self.home.state(); st.say("owners/bad", "mentions"); st.db.close()
        self.keep("made", marks=("U",), text="Thanks for the anchor")
        one = {one["id"]: one for one in search.found(self.home, "anchor")["shown"]}; self.assertEqual((one["bad"]["by"], one["made"]["by"], one["made"]["outside"]), ("eve", "", True))
        page = self.page("anchor"); self.assertNotIn("<script>alert", page); self.assertIn("&lt;script&gt;", page); self.assertIn("eve wrote</small>", page); self.assertIn(search.OUTSIDE, page)
        said = self.command("search", "anchor")[1]; self.assertIn("eve wrote: ", said); self.assertIn(search.OUTSIDE, said); self.assertNotIn("\x1b", said)
        self.assertNotIn("<img", self.page('"><img src=x>'))   # nor is what was typed anything but text
    def test_it_says_how_many_there_are_and_what_is_no_longer_kept(self):
        for n in range(search.MOST + 7): self.keep(f"p{n}", text=f"buoy number {n}", at=1000 + n)
        self.keep("gone", forgotten=True)
        found = search.found(self.home, "buoy", "example"); self.assertEqual((found["found"], len(found["shown"]), found["shown"][0]["id"], found["gone"]), (search.MOST + 7, search.MOST, f"p{search.MOST + 6}", 1))
        page = html.unescape(self.page("buoy")); self.assertIn(f"{search.MOST + 7} found. The newest {search.MOST} are shown", page); self.assertIn("1 closed item is not searched", page); self.assertIn(f"kept for {run.KEEP_DAYS} days", page)
        chief.file_of(self.home, "example").parent.mkdir(parents=True, exist_ok=True); chief.file_of(self.home, "example").write_text("not json")
        self.assertIn("Not searched: example: what was said before can't be read", html.unescape(self.page("nowhere")))   # unknown, and not "nothing"
    def test_an_empty_search_says_what_can_be_searched_and_finds_nothing(self):
        page = html.unescape(self.page("  ")); self.assertIn("Words are looked for in: tasks and plans, changes, posts and replies", page); self.assertNotIn('<ul class="found">', page)
        self.assertEqual(search.found(self.home, "")["found"], 0); self.assertIn("Words are looked for in", self.command("search")[1])
    def test_a_long_line_is_cut_around_the_word(self):
        self.keep("long", text="word " * 200 + "lighthouse " + "more " * 200); line = search.found(self.home, "lighthouse")["shown"][0]["line"]
        self.assertIn("lighthouse", line); self.assertLessEqual(len(line), search.LINE + 2); self.assertEqual((line[0], line[-1]), ("…", "…")); self.assertTrue(line.startswith("…word"))
        self.keep("solid", text="海" * 500 + "灯塔" + "海" * 500); self.assertIn("灯塔", search.found(self.home, "灯塔")["shown"][0]["line"])
    def test_a_terminal_and_a_program_are_answered_the_same_and_no_engine_is_asked(self):
        self.keep("here", text="a compass here"); self.keep("there", app="another", text="a compass there")
        with unittest.mock.patch.object(run, "cycle", side_effect=AssertionError), unittest.mock.patch("engines.available", side_effect=AssertionError), unittest.mock.patch("socket.socket.connect", side_effect=AssertionError):
            code, said = self.command("search", "a", "compass", "--in", "another"); self.assertEqual(code, 0); self.assertIn("compass there", said); self.assertNotIn("compass here", said)
            code, said = self.command("search", "compass", "--kind", "post", "--in", "example", "--json"); self.assertEqual(code, 0)
            self.assertEqual(json.loads(said), json.loads(json.dumps(api.answer(self.home, "/search", {"words": ["compass"], "app": ["example"], "kind": ["post"]})))); self.assertEqual([one["id"] for one in json.loads(said)["shown"]], ["here"])
        self.assertIn("/search?words=", api.PATHS); self.assertEqual(self.command("search", "compass", "--nothing")[0], 2); self.assertEqual(self.command("search", "x", "--in", "nobody")[0], 4)
    def test_it_is_reached_from_the_left_column_and_from_the_details(self):
        self.assertIn('view=search">', ui.page(self.home, "token", only="example", view="new").split('class="side"')[1].split("</nav>")[0]); self.assertIn('href="/?view=search">Search</a>', ui.page(self.home, "token", view="agents"))


if __name__ == "__main__":
    unittest.main()
