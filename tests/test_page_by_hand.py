# SPDX-License-Identifier: AGPL-3.0-only
"""What is a person's to post, at the page: its address, its words to copy, and the two answers that close it."""
import html, pathlib, sys, unittest, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service
import test_path, test_ui

LINE = "Drafted with AI, approved by a person."   # the disclosure line of the fixture's output
PLACE = "https://post.example.com/new?from=web"
TEXT = "It is <b>out</b> & here"
Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in {**vars(test_path.Path), **vars(test_ui.Page)}.items() if not name.startswith("test_")})


class PageByHand(Fixture):
    def by_hand(self):
        path = self.app / ".nyx/app.toml"; old = 'connector = "file"\nlocation = "outbox.jsonl"'; text = path.read_text(); self.assertIn(old, text)
        path.write_text(text.replace(old, f'connector = "by-hand"\nlocation = "{PLACE}"')); self.commit("by hand")
    def made(self):
        run.cycle(self.home, {"plain": lambda app, job, *a: [{"kind": "outbox", "content": {"title": "New", "text": TEXT}}] if job == "post" else []})
        return service.inbox(self.home)[0]
    def handed(self):
        self.by_hand(); item = self.made(); self.assertEqual(self.yes(item)["result"], run.YOURS)
        return item["id"]
    def now(self, id): return service.item(self.home, id)
    def post(self, path, **form):
        """What a button answers: its status and the words the page then says."""
        status, _, where, _ = self.ask("POST", path, form)
        return status, urllib.parse.unquote_plus(where)

    def test_it_shows_the_address_the_words_to_copy_and_the_two_answers(self):
        id = self.handed()
        for where in (f"/?item={id}", "/?view=needs"):
            body = self.ask("GET", where)[1]
            for text in ("Yours to post", f'href="{PLACE}"', "<h4>title</h4>", "<h4>text</h4>", '<pre class="sent copy">New</pre>', f'<pre class="sent copy">{html.escape(TEXT)}\n\n{LINE}</pre>', 'action="/posted"', 'action="/not-posted"'): self.assertIn(text, body, where)
            for text in ('action="/approve"', 'action="/reject"', "Was this right?", "<script", "<b>out"): self.assertNotIn(text, body, where)
    def test_the_bar_and_the_pipeline_tell_it_apart_from_what_waits_for_a_yes(self):
        self.by_hand(); item = self.made(); body = self.ask("GET", "/?view=pipeline")[1]
        self.assertIn("<h3>Waits for your yes</h3>", body)
        for text in ("1 yours to post", "<h3>Yours to post</h3>"): self.assertNotIn(text, body)
        self.yes(item); body = self.ask("GET", "/?view=pipeline")[1]; bar = body.partition("</header>")[0]
        self.assertIn('<a class="count due" href="/?view=pipeline">1 yours to post</a>', bar); self.assertIn("<h3>Nothing waits for your yes</h3>", body); self.assertNotIn("<h3>Waits for your yes</h3>", body)
        self.assertIn("<h3>Yours to post</h3>", body.partition("<nav>")[2].partition("</nav>")[0])
    def test_no_answer_is_taken_without_the_pages_token(self):
        id = self.handed()
        for path, form in (("/posted", {"address": ""}), ("/not-posted", {"why": "no time"})):
            for more in ({}, {"token": "guess"}): self.assertEqual(self.post(path, id=id, **form, **more)[0], 403, path)
        self.assertEqual(self.now(id)["status"], run.YOURS)
    def test_not_posted_says_why(self):
        id, token = self.handed(), self.token()
        status, said = self.post("/not-posted", token=token, id=id); self.assertEqual(status, 303); self.assertIn("refused: say why", said); self.assertEqual(self.now(id)["status"], run.YOURS)
        self.assertEqual(self.post("/not-posted", token=token, id=id, why="the site was down")[0], 303)
        self.assertEqual(self.now(id)["status"], run.NOT_POSTED); self.assertIn("the site was down", self.now(id)["reason"])
    def test_posted_takes_only_an_https_address_and_the_ledger_says_by_whom(self):
        id, token, where = self.handed(), self.token(), "https://post.example.com/1"
        self.assertIn("refused", self.post("/posted", token=token, id=id, address="http://post.example.com/1")[1]); self.assertEqual(self.now(id)["status"], run.YOURS)
        self.assertEqual(self.post("/posted", token=token, id=id, address=where)[0], 303)
        self.assertEqual((self.now(id)["status"], self.now(id)["ref"]), (run.DONE, where))
        last = service.timeline(self.home, id)[-1]; self.assertEqual((last["by"], last["result"]), ("the-owner", "posted"))
    def test_an_item_nyx_sends_itself_is_answered_as_before(self):
        item = self.made(); body = self.ask("GET", f"/?item={item['id']}")[1]
        for text in ('action="/approve"', 'action="/reject"'): self.assertIn(text, body)
        for text in ('action="/posted"', 'action="/not-posted"', "Yours to post"): self.assertNotIn(text, body)
        self.assertIn("<h3>Waits for your yes</h3>", self.ask("GET", "/?view=pipeline")[1])


if __name__ == "__main__":
    unittest.main()
