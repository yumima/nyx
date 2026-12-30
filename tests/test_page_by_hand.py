# SPDX-License-Identifier: AGPL-3.0-only
"""What is a person's to post, at the page: its address, its words to copy, and the two answers that close it."""
import html, pathlib, sys, unittest, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service, ui
import test_path, test_ui

LINE = "Drafted with AI, approved by a person."   # the disclosure line of the fixture's output
PLACE = "https://post.example.com/new?from=web"
TEXT = "It is <b>out</b> & here"
OLD = ("aits for your yes</h3>", "<h3>Yours to post</h3>", "<h3>Not known: say what became of it</h3>", "<h3>Held</h3>")   # groups by status, which the Pipeline has none of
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
    def given(self):
        """One more item that is the person's to post, straight into the record."""
        self.count = getattr(self, "count", 0) + 1; id = f"hand{self.count}"
        if self.count == 1: self.by_hand()
        st = self.home.state(); st.add_item(id, "example", "post", "outbox", {"title": "New", "text": f"{TEXT} {id}"}, []); st.set_item(id, run.YOURS, "post it yourself"); st.db.close()
        return id
    def now(self, id): return service.item(self.home, id)
    def post(self, path, **form):
        """What a button answers: its status and the words the page then says."""
        status, _, where, _ = self.ask("POST", path, form)
        return status, urllib.parse.unquote_plus(where)

    def test_it_shows_the_address_the_words_to_copy_and_the_two_answers(self):
        id = self.handed()
        for where in (f"/?item={id}", "/?view=needs"):
            body = self.ask("GET", where)[1].replace(f"<script>{ui.SCRIPT}</script>", "")   # the page's own
            for text in ("Post this yourself at post.example.com, then say so.", "One click in a box", f'href="{PLACE}"', "<h4>title</h4>", "<h4>text</h4>", '<pre class="sent copy">New</pre>', f'<pre class="sent copy">{html.escape(TEXT)}\n\n{LINE}</pre>', 'action="/posted"', 'action="/not-posted"'): self.assertIn(text, body, where)
            self.assertLess(body.index('<pre class="sent copy">'), body.index('action="/posted"'), where)   # what is to be posted, then the question whether it was
            for text in ('action="/approve"', 'action="/reject"', "Was this right?", "<script", "<b>out"): self.assertNotIn(text, body, where)
    def test_the_bar_and_the_pipeline_tell_it_apart_from_what_waits_for_a_yes(self):
        self.by_hand(); item = self.made(); body = self.ask("GET", "/?view=pipeline")[1]
        self.assertIn("<h3>Needs you</h3>", body)
        for old in OLD: self.assertNotIn(old, body)
        self.yes(item); body = self.ask("GET", "/?view=pipeline")[1]; bar = body.partition("</header>")[0]
        self.assertIn('>1 needs you</a>', bar); self.assertNotIn("yours to post", bar)
        self.assertIn("<h3>Needs you</h3>", body.partition("<nav>")[2].partition("</nav>")[0])
        for old in OLD: self.assertNotIn(old, body)
    def test_no_answer_is_taken_without_the_pages_token(self):
        id = self.handed()
        for path, form in (("/posted", {"address": ""}), ("/not-posted", {"why": "no time"})):
            for more in ({}, {"token": "guess"}): self.assertEqual(self.post(path, id=id, **form, **more)[0], 403, path)
        self.assertEqual(self.now(id)["status"], run.YOURS)
    def test_not_posted_says_why(self):
        id, token = self.handed(), self.token()
        self.assertEqual(self.post("/not-posted", token=token, id=id, why="the site was down")[0], 303)
        self.assertEqual(self.now(id)["status"], run.NOT_POSTED); self.assertIn("the site was down", self.now(id)["reason"])
    def test_one_press_skips_it(self):
        id = self.handed(); self.assertEqual(self.post("/not-posted", token=self.token(), id=id, why="")[0], 303); self.assertEqual(self.now(id)["status"], run.NOT_POSTED); self.assertIn("skipped", self.now(id)["reason"])
    def test_where_the_network_can_begin_a_post_its_words_are_filled_in_there(self):
        self.assertEqual(service.begun("https://x.com/name", [("text", "a & b\nhttps://e.example/?c=d")]), "https://x.com/intent/post?text=a%20%26%20b%0Ahttps%3A%2F%2Fe.example%2F%3Fc%3Dd")
        for address, fields in (("https://post.example.com/n", [("text", "a")]), ("https://x.com.example.com/n", [("text", "a")]), ("https://x.com/n", [("title", "t"), ("text", "a")])): self.assertEqual(service.begun(address, fields), "")
        drawn = ui.posting({"address": "https://x.com/name", "fields": [("text", "<b>")], "begun": "https://x.com/intent/post?text=%3Cb%3E"}); self.assertIn("Open it at x.com</a>", drawn); self.assertNotIn("<b>", drawn)
    def test_posted_takes_only_an_https_address_and_the_ledger_says_by_whom(self):
        id, token, where = self.handed(), self.token(), "https://post.example.com/1"
        self.assertIn("refused", self.post("/posted", token=token, id=id, address="http://post.example.com/1")[1]); self.assertEqual(self.now(id)["status"], run.YOURS)
        self.assertEqual(self.post("/posted", token=token, id=id, address=where)[0], 303)
        self.assertEqual((self.now(id)["status"], self.now(id)["ref"]), (run.DONE, where))
        last = service.timeline(self.home, id)[-1]; self.assertEqual((last["by"], last["result"]), ("the-owner", "posted"))
    def test_what_came_of_each_answer_is_said_on_top_of_what_needs_the_owner(self):
        for path, form, words in (("/posted", {"address": "https://post.example.com/1"}, ("Kept: you posted it.", 'href="https://post.example.com/1"')), ("/posted", {"address": ""}, ("Kept: you posted it.", "no address kept")),
                                  ("/not-posted", {"why": "no time"}, ("Kept: you did not post it.",)), ("/not-posted", {}, ("Kept: you did not post it.",))):
            with self.subTest(path=path, form=form):
                where = self.ask("POST", path, {"token": self.token(), "id": self.given(), **form})[2]; self.assertIn("view=needs", where); body = self.ask("GET", where)[1]
                for text in words: self.assertIn(text, body)
                self.assertNotIn("Sent to", body)
    def test_an_address_that_is_too_long_is_refused_and_never_cut(self):
        id = self.given(); long = "https://post.example.com/" + "x" * 240; self.assertIn('name="address" maxlength="2000"', self.ask("GET", "/?view=needs")[1])
        self.assertIn("at most 200 characters", self.post("/posted", token=self.token(), id=id, address=long)[1]); self.assertEqual(self.now(id)["status"], run.YOURS)
    def test_what_a_person_posted_is_never_called_sent_when_the_output_has_changed_since(self):
        id = self.given(); path = self.app / ".nyx/app.toml"; path.write_text(path.read_text().replace('connector = "by-hand"', 'connector = "mastodon"')); self.commit("another way")
        where = self.ask("POST", "/posted", {"token": self.token(), "id": id, "address": ""})[2]; body = self.ask("GET", where)[1]; self.assertIn("Kept: you posted it.", body); self.assertNotIn("Sent to", body)
    def test_an_item_nyx_sends_itself_is_answered_as_before(self):
        item = self.made(); body = self.ask("GET", f"/?item={item['id']}")[1]
        for text in ('action="/approve"', 'action="/reject"'): self.assertIn(text, body)
        for text in ('action="/posted"', 'action="/not-posted"', "Post this yourself"): self.assertNotIn(text, body)
        body = self.ask("GET", "/?view=pipeline")[1]; self.assertIn("<h3>Needs you</h3>", body)
        for old in OLD: self.assertNotIn(old, body)


if __name__ == "__main__":
    unittest.main()
