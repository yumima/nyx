# SPDX-License-Identifier: AGPL-3.0-only
"""What one application's agents made, by kind, from Nyx's own record, and how its page lists it."""
import pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, run, service, ui
from test_one_application import Two


class Made(Two):
    def keep(self, id, job, kind, content, status, ref=None, app="another"):
        st = self.home.state()
        try:
            with st.db:
                st.add_item(id, app, job, kind, content, []); st.set_item(id, status, "kept by the test", ref)
        finally:
            st.db.close()
    def test_what_an_application_made_is_listed_by_kind_newest_first_with_the_rest_counted(self):
        self.settings(lambda text: text.replace('reads = ["code"]\nmakes = ["outbox"]', 'reads = ["code", "notes"]\nmakes = ["outbox"]'))   # its job post reads what notes makes: a task
        for n in range(23): self.keep(f"pr{n:02}", "post", "pull-request", {"title": f"change {n}"}, run.DONE, f"https://example.com/pull/{n}")
        self.keep("pr-closed", "post", "pull-request", {"title": "closed one"}, run.REJECTED, "https://example.com/pull/90")
        self.keep("pr-open", "post", "pull-request", {"title": "open one"}, run.HELD, "https://example.com/pull/91")
        self.keep("pr-unknown", "post", "pull-request", {"title": "unknown one"}, run.UNKNOWN)
        self.keep("pr-refused", "post", "pull-request", {"title": "refused one"}, run.REFUSED)
        self.keep("pr-waits", "post", "pull-request", {"title": "waits for a yes"}, run.WAITING)   # not opened anywhere yet: never said as open
        self.keep("report1", "post", "report", {"summary": "a report"}, run.DONE); self.keep("item1", "post", "item", {"title": "an item"}, run.DONE)
        self.keep("sent1", "post", "outbox", {"text": "sent"}, run.DONE); self.keep("theirs", "post", "report", {"summary": "theirs"}, run.DONE, app="example")
        before = (self.home.data / "ledger.jsonl").read_bytes()
        with unittest.mock.patch.object(codehost, "ask", side_effect=AssertionError), unittest.mock.patch.object(codehost, "standing", side_effect=AssertionError):   # nothing is asked of a code host
            found = service.made(self.home, "another")
        self.assertEqual([(one["kind"], len(one["shown"]), one["more"]) for one in found], [("pull requests", 20, 7), ("tasks", 1, 0), ("items", 1, 0), ("reports", 1, 0), ("outbox sent", 1, 0)])
        pulls = found[0]["shown"]
        self.assertEqual([one["id"] for one in pulls[:4]], ["pr-waits", "pr-unknown", "pr-open", "pr-closed"]); self.assertEqual([one["end"] for one in pulls[:5]], ["waiting", "unknown", "open", "closed", "merged"]); pulls = pulls[1:]   # unknown stays unknown
        self.assertEqual(pulls[1], {"id": "pr-open", "job": "post", "title": "open one", "at": pulls[1]["at"], "ref": "https://example.com/pull/91", "end": "open"})
        self.assertEqual([one["at"] for one in pulls], sorted((one["at"] for one in pulls), reverse=True)); self.assertNotIn("pr-refused", [one["id"] for one in pulls])
        self.assertEqual(found[1]["shown"][0]["job"], "notes"); self.assertNotIn("theirs", [one["id"] for group in found for one in group["shown"]])
        self.assertEqual([one["kind"] for one in service.made(self.home, "example")], ["items", "reports"])
        with self.assertRaises(service.Unlisted) as refused: service.made(self.home, "nothing")
        self.assertIn("another", str(refused.exception)); self.assertEqual((self.home.data / "ledger.jsonl").read_bytes(), before)
    def test_an_applications_page_lists_what_it_made_by_kind_and_every_word_is_text(self):
        for n in range(22): self.keep(f"pr{n:02}", "post", "pull-request", {"title": f"<b>change {n}</b>"}, run.DONE if n else run.REJECTED, f"https://example.com/pull/{n}?a=1&b=<i>")
        self.keep("odd", "<i>job</i>", "report", {"summary": "<script>alert(1)</script>"}, run.DONE, "<u>not a link</u>")
        before = (self.home.data / "ledger.jsonl").read_bytes()
        found = service.made(self.home, "another"); about = next(one for one in service.projects(self.home) if one["name"] == "another")
        body = ui.project(about, [], [], found)
        for text in ("<h2>What its agents made</h2>", "<h3>pull requests</h3>", "<h3>items</h3>", "<h3>reports</h3>", "and 2 more", "&lt;b&gt;change 21&lt;/b&gt;", "<td>merged</td>", '<a href="/?item=pr21">',
                     '<a href="https://example.com/pull/21?a=1&amp;b=&lt;i&gt;" target="_blank" rel="noreferrer noopener">', "&lt;script&gt;alert(1)&lt;/script&gt;", "&lt;i&gt;job&lt;/i&gt;", "&lt;u&gt;not a link&lt;/u&gt;"): self.assertIn(text, body)
        for text in ("<b>change", "<script", "<i>", "<u>", "<h3>tasks</h3>", "change 0&lt;", "closed"): self.assertNotIn(text, body)   # the two oldest are counted, not listed
        self.assertLess(body.index("<h3>pull requests</h3>"), body.index("<h3>items</h3>")); self.assertLess(body.index("change 21"), body.index("change 20"))
        self.assertNotIn("What its agents made", ui.project(about, [], []))
        page = ui.page(self.home, "token", view="applications", only="another")
        self.assertIn("<h3>pull requests</h3>", page); self.assertNotIn('action="/resume"', page); self.assertNotIn('name="app"', page); self.assertIn('<a href="/?only=another&amp;item=pr21">', page)   # an item opened from there stays with its application
        theirs = ui.page(self.home, "token", view="applications", only="example"); self.assertNotIn("<h3>pull requests</h3>", theirs); self.assertIn("<h3>items</h3>", theirs)
        self.assertEqual((self.home.data / "ledger.jsonl").read_bytes(), before)
    def test_what_waits_is_called_as_everywhere(self):
        for id, ref in (("m1", None), ("m2", None), ("m3", None), ("m4", "https://example.com/pull/4")): self.keep(id, "post", "pull-request", {"title": id}, run.HELD, ref)
        needs = {"m1": {"yours": True}, "m2": {"yours": False, "chief": "wise"}, "m3": {"yours": False}, "m4": {"yours": False}}
        about, found = next(one for one in service.projects(self.home) if one["name"] == "another"), service.made(self.home, "another")
        body = ui.project(about, "", [], found, inbox=[{"id": id, "app": "another", "job": "post", "need": need} for id, need in needs.items()])
        for id, word in (("m1", "needs you"), ("m2", "with the chief"), ("m3", "waiting"), ("m4", "open")): self.assertIn(f'<a href="/?item={id}">{id}</a></td><td>{word}</td>', body)
        self.assertNotIn("<td>held</td>", body)
        body = ui.project(about, "", [], found); self.assertEqual((body.count("<td>held</td>"), body.count("<td>open</td>")), (3, 1))   # with no inbox the words of the record stand


if __name__ == "__main__":
    unittest.main()
