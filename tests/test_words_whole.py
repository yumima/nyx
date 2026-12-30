# SPDX-License-Identifier: AGPL-3.0-only
"""What is shown in short ends at a word: titles, the cards that begin with a change's own name, and the tags of a job's card."""
import html, pathlib, re, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service, ui
from test_one_application import Two

NAME = "The page says in `ui.py` which application is chosen and answers every question about it, wherever it stands"
TITLE = "notes: " + NAME
SUGGESTED = {"came": "suggested", "label": "", "does": "", "then": "it is built", "why": "It mends `ui.py` <i>", "wrong_if": "`x` is gone", "missing": "", "cut": "", "engine": "wise", "measured": "", "careful": ["It touches `keys` <i>."]}


class Whole(Two):
    def setUp(self):
        Two.setUp(self); self.keep("held", {"title": TITLE, "branch": "b"}); self.keep("past", {"title": TITLE, "branch": "c"}, run.DONE)
    def keep(self, id, content, status=run.HELD, kind="pull-request"):
        st = self.home.state()
        try: st.add_item(id, "example", "notes", kind, content, ()); st.set_item(id, status, "kept by the test"); st.say(f"closed/{id}", "https://code.example/o/r/pull/1")   # closed at the code host: what is to come of it is the owner's to say
        finally: st.db.close()
    def shown(self, **how): return ui.page(self.home, "t", only="example", **how)
    def one(self, id="held"): return next(item for item in service.needs(self.home) if item["id"] == id)
    def card(self, item): return ui.card(self.home, "t", item, run.applications(self.home))

    def test_a_long_text_ends_behind_a_word_and_parts_no_pair_of_backticks(self):
        for most in range(31, len(TITLE)):
            short = ui.shortly(TITLE, most); kept = short[:-1]
            self.assertLessEqual(len(short), most); self.assertTrue(short.endswith("…")); self.assertEqual(short.count("`") % 2, 0, most)
            self.assertTrue(TITLE.startswith(kept)); self.assertIn(TITLE[len(kept)], " `", most)
        self.assertEqual(ui.shortly(TITLE, len(TITLE)), TITLE)
    def test_no_style_cuts_a_heading_a_second_time(self):
        rules = [(of, rule) for of, rule in re.findall(r"([^{}]+)\{([^{}]*)\}", ui.STYLE) if re.search(r"\bh2\b", of)]; self.assertTrue(any(".work h2" in of for of, _ in rules))
        for of, rule in rules: self.assertNotRegex(rule, "line-clamp|ellipsis|nowrap|hidden|max-height", of)   # in a narrow column it takes the lines it needs
    def test_one_run_of_letters_is_cut_hard(self):
        self.assertEqual(ui.shortly("x" * 60, 56), "x" * 55 + "…"); self.assertEqual(ui.shortly("a " + "x" * 60, 56), "a " + "x" * 53 + "…")
    def test_every_view_shows_the_name_without_its_job_and_its_code_as_code(self):
        for what, how in {"the home": {}, "needs": {"view": "needs"}, "done": {"view": "done"}, "pipeline": {"view": "pipeline"}, "its own address": {"chosen": "held"}}.items():
            body = re.sub(r'<title>.*?</title>|<p class="about">.*?</p>', "", self.shown(**how), flags=re.S)   # but for what the browser and the chief are told of it, by the title that is kept
            self.assertIn("The page says in <code>ui.py</code>", body, what); self.assertNotIn("notes: The page", body, what)
        self.assertIn(f'<b title="{html.escape(NAME)}">The page says in <code>ui.py</code> which application is chosen…</b>', self.shown())
        self.assertIn(f'<h2><span title="{html.escape(NAME)}">', self.shown(chosen="held"))
    def test_what_stands_between_backticks_is_escaped(self):
        self.keep("odd", {"title": "`<b>x</b>`", "branch": "d"})
        for how in ({"view": "needs"}, {"view": "pipeline"}, {"chosen": "odd"}):
            body = self.shown(**how); self.assertIn("<code>&lt;b&gt;x&lt;/b&gt;</code>", body, how); self.assertNotIn("<b>x</b>", body, how)
        self.assertEqual(ui.tabled("see `<b>` & <i>"), "see <code>&lt;b&gt;</code> &amp; &lt;i&gt;")
    def test_a_card_says_the_name_then_the_question_then_the_warning_then_the_answers(self):
        item = self.one(); self.assertTrue(item["need"]["yours"]); card = self.card(item | {"suggestion": SUGGESTED})
        places = [card.index(words) for words in ("<h2>The page says in <code>ui.py</code>", f'<p>{html.escape(item["need"]["ask"])}</p>', 'class="closely"', "Suggested: ", 'class="ways"')]; self.assertEqual(places, sorted(places))
        self.assertIn("Nyx notes: It touches <code>keys</code> &lt;i&gt;.", re.sub(r"<details.*?</details>", "", card, flags=re.S))
        told = re.search(r'<div class="suggested">(.*?)</div>', card, re.S)[1]; opened = re.search(r"<details>.*?</details>", told, re.S)[0]
        for words in ("Its reason: “It mends <code>ui.py</code> &lt;i&gt;”", "Wrong if, it says: “<code>x</code> is gone”"): self.assertIn(words, opened); self.assertNotIn(words, told.replace(opened, ""))
    def test_an_effect_keeps_its_question_and_its_exact_words_and_every_form_its_token_and_fingerprint(self):
        (item,) = [one for one in service.needs(self.home, "example") if one["kind"] == "outbox"]; words = service.sending(self.home, item)["words"]
        for body in (self.card(item), ui.whole(self.home, "t", item)):
            self.assertIn(f'<h2>{html.escape(item["need"]["ask"])}', body); self.assertIn(html.escape(words), body)
            forms = re.findall(r'<form method="post" action="/approve">.*?</form>', body, re.S); self.assertTrue(forms)
            for form in forms: self.assertIn('name="token" value="t"', form); self.assertIn(f'name="fingerprint" value="{item["fingerprint"]}"', form)
    def test_a_name_is_said_once_over_the_work_it_is_of(self):
        read = lambda *under: re.sub(r"<[^>]*>", "", ui.whole(self.home, "t", self.one(), *under)).count("The page says in")   # what is read on it, without what a screen reader is told of its buttons
        self.assertEqual((read(NAME), read(TITLE), read("another piece of work"), read()), (0, 0, 1, 1))
    def test_a_card_of_the_picture_grows_for_its_tags_and_cuts_none(self):
        node = {"id": "job/notes", "name": "notes", "kind": "job", "state": "idle", "problem": "", "last": "", "open": 0, "right": 0, "wrong": 0, "engine": "", "mode": "draft", "schedule": "nightly", "ran": 1.0, "column": 0}
        high = lambda **more: int(re.search(r'<rect class="card job"[^>]* height="(\d+)"', ui.drawn({"app": "example", "nodes": [node | more], "edges": []}, "t"))[1])
        self.assertEqual(ui.tags_on(node), [("tag", "no engine"), ("tag mode", "draft")]); self.assertEqual(ui.tags_on(node | {"open": 2, "right": 44})[2:], [("tag open", "2 open"), ("tag right", "44 right")])
        self.assertEqual((high(), high(open=2, right=44), high(engine="e" * 60)), (ui.HIGH, ui.HIGH + ui.TAGS, ui.HIGH + 3 * ui.TAGS))   # 60 letters take three rows, and the mode one of its own
        self.assertEqual(ui.rows_of([("tag", "W" * 16)], ui.CLOSE[0]), 2)   # wide letters are counted as wide
        self.assertNotRegex(re.search(r"\.in \.tag \{([^}]*)\}", ui.STYLE)[1], "ellipsis|hidden|nowrap")
    def test_an_item_with_no_title_is_called_by_its_kind(self):
        for id, content in (("bare", {"paths": ["x"]}), ("only", {"title": "notes: "})):
            self.keep(id, content); item = self.one(id); self.assertEqual((ui.title_of(item), ui.called(item)), ("", "pull-request")); self.assertIn(">pull-request</b>", self.card(item))
            self.assertIn('<b title="pull-request">pull-request</b>', self.shown())
    def test_a_card_reads_the_same_a_second_time_and_under_a_stop(self):
        first = self.card(self.one()); self.assertEqual(self.card(self.one()), first)
        service.stop(self.home, "the-owner"); begins = lambda card: re.search(r"<h2>.*?</h2>", card, re.S)[0]
        self.assertEqual(begins(self.card(self.one())), begins(first)); self.assertEqual(self.card(self.one()), self.card(self.one()))
    def test_the_terminal_says_the_title_as_it_is_kept(self):
        self.assertIn(f"“{TITLE[:60]}”", self.command("inbox")[1]); self.assertEqual(service.title(self.one()), TITLE)


if __name__ == "__main__":
    unittest.main()
