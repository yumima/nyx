# SPDX-License-Identifier: AGPL-3.0-only
"""One effect in full at the page: shown as it is sent, its words changed there, and a yes for now or for a time."""
import html, pathlib, re, sys, unittest, urllib.parse
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "network")]
import common, connectors, run, service, ui
import test_path, test_ui

LINE = "Drafted with AI, approved by a person."   # the disclosure line of the fixture's output
Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in {**vars(test_path.Path), **vars(test_ui.Page)}.items() if not name.startswith("test_")})


class Effect(Fixture):
    def made(self, **content):
        run.cycle(self.home, {"plain": lambda app, job, *a: [{"kind": "outbox", "content": content}] if job == "post" else []})
        return service.inbox(self.home)[0]
    def settings(self, old, new):
        path = self.app / ".nyx/app.toml"; text = path.read_text(); self.assertIn(old, text)
        path.write_text(text.replace(old, new)); self.commit("settings")
    def bluesky(self): self.settings('connector = "file"\nlocation = "outbox.jsonl"', 'connector = "bluesky"\nlocation = "https://bsky.social/@name.example.com"')
    def shown(self, item): return self.ask("GET", f"/?item={item['id']}")[1]
    def post(self, path, **form):
        """What a button answers: its status and the words the page then says."""
        status, _, where, _ = self.ask("POST", path, form)
        return status, urllib.parse.unquote_plus(where)

    def test_an_effect_is_shown_as_its_connector_sends_it(self):
        self.bluesky(); item = self.made(text=" <b>New</b> & out ", reply_to="at://did/post/1", claims=["it <i>works</i>"])
        words = f"<b>New</b> & out\n\n{LINE}"; body = self.shown(item); box = f'<pre class="sent">{html.escape(words)}</pre>'
        for text in (box, f"{len(words)} of 300 characters", "to https://bsky.social/@name.example.com · an answer to at://did/post/1"): self.assertIn(text, body)
        self.assertLess(body.index(box), body.index("<h3>Why</h3>")); self.assertLess(body.index("<h3>Why</h3>"), body.index("<dt>claims</dt>"))
        for text in ("<dt>text</dt>", "<b>New", "<i>works", "is given these fields too"): self.assertNotIn(text, body)
        self.assertEqual(service.sending(self.home, item)["words"], common.words({**item["content"], "disclosure": LINE}))   # the page and the connector put the same words together
        (longest,) = re.findall(r"^POST, LONGEST, SEEN = [^,]+, (\d+), \d+$", (pathlib.Path(connectors.NETWORK) / "bluesky.py").read_text(), re.M)
        self.assertEqual(service.WORDS_ALONE["bluesky"], int(longest))
    def test_a_terminal_shows_what_is_sent_too_and_nothing_it_would_act_on(self):
        self.bluesky(); item = self.made(text="New \x1b[2J& out", reply_to="at://did/post/1"); said = service.as_sent(self.home, item)
        self.assertEqual(said, [f"what is sent, to https://bsky.social/@name.example.com, an answer to at://did/post/1 ({len(LINE) + 15} of 300 characters):", "│ New  [2J& out", "│ ", f"│ {LINE}"])
        service.reject(self.home, item["id"], "the-owner"); self.assertEqual(service.as_sent(self.home, service.item(self.home, item["id"])), [])
    def test_without_a_disclosure_line_or_other_fields_only_the_words_are_shown(self):
        self.settings(f'disclosure = "{LINE}"\n', ""); body = self.shown(self.made(text="New"))
        self.assertIn('<pre class="sent">New</pre>', body); self.assertIn("3 characters", body)
        self.assertNotIn("an answer to", body); self.assertNotIn("<h3>Why</h3>", body)
    def test_what_is_too_long_for_its_connector_has_no_yes_and_says_why(self):
        self.bluesky(); text = "x" * (300 - len(f"\n\n{LINE}")); item = self.made(text=text)
        sent = service.sending(self.home, item); self.assertEqual((sent["length"], sent["problem"]), (300, "")); self.assertIn('action="/approve"', self.shown(item))
        service.edit(self.home, item["id"], {"text": text + "x"}, "the-owner"); item = service.item(self.home, item["id"])
        self.assertTrue(service.sending(self.home, item)["problem"]); body = self.shown(item)
        self.assertNotIn('action="/approve"', body); self.assertIn("at most 300 characters, and this one has 301", body)
        self.assertIn('action="/reject"', body); self.assertIn('action="/edit"', body)
    def test_the_words_are_changed_at_the_page_and_wait_for_a_yes_to_the_new_ones(self):
        item, token = self.made(text="old", claims=["one"]), self.token(); form = {"id": item["id"], "fingerprint": item["fingerprint"], "text": "new"}
        self.assertEqual(self.post("/edit", **form)[0], 403); self.assertEqual(self.post("/edit", **form, token="guess")[0], 403)
        form["token"] = token
        self.assertIn("not the one you were shown", self.post("/edit", **{**form, "fingerprint": "0" * 64})[1])
        for text in ("  ", "old"): self.assertIn("no new words", self.post("/edit", **{**form, "text": text})[1])
        self.assertEqual(self.post("/edit", **{**form, "text": "x" * ui.LONGEST_FORM})[0], 413)   # refused whole, never cut and kept
        self.assertEqual(service.item(self.home, item["id"])["content"], {"text": "old", "claims": ["one"]})
        self.assertEqual(self.post("/edit", **{**form, "text": "new\r\nwords"})[0], 303)
        now = service.item(self.home, item["id"]); self.assertEqual((now["status"], now["content"]), ("waiting", {"text": "new\nwords", "claims": ["one"]}))
        self.assertIn(f'<pre class="sent">new\nwords\n\n{LINE}</pre>', self.shown(item))
        self.assertIn("refused", self.post("/approve", token=token, id=item["id"], fingerprint=item["fingerprint"])[1]); self.assertEqual(self.sent(), [])
        self.assertIn("done", self.post("/approve", token=token, id=item["id"], fingerprint=now["fingerprint"])[1])
        (line,) = self.sent(); self.assertEqual(line["content"]["text"], "new\nwords")
    def test_a_yes_for_a_time_has_its_own_button_and_a_jobs_freedom_is_taken_at_its_box(self):
        item, token = self.made(text="New"), self.token(); body = self.shown(item)
        for text in ("Approve now", "Reject", "Approve for a time", 'name="at" required', 'aria-label="The time to send it at: New"'): self.assertIn(text, body)
        for text in ("Was this right?", 'action="/demote"'): self.assertNotIn(text, body)
        self.assertIn("no time was given", self.post("/approve", token=token, id=item["id"], fingerprint=item["fingerprint"], timed="yes")[1])
        self.assertEqual(self.sent(), []); self.assertEqual(service.item(self.home, item["id"])["status"], "waiting")
        self.assertIn("Put post in shadow", self.ask("GET", "/?app=example&box=job%2Fpost")[1])
        status, _, where, _ = self.ask("POST", "/demote", {"token": token, "app": "example", "job": "post"}); self.assertEqual(status, 303)
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(where).query); self.assertEqual((query["app"], query["box"]), (["example"], ["job/post"]))
        self.assertNotIn("Put post in shadow", self.ask("GET", where)[1]); self.assertIn(":focus-visible", ui.STYLE)
        service.reject(self.home, item["id"], "the-owner"); self.assertIn("Was this right?", self.shown(item))


if __name__ == "__main__":
    unittest.main()
