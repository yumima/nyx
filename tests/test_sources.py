# SPDX-License-Identifier: AGPL-3.0-only
"""Sources: one that fails is unknown by itself, what comes back is new again, and the connectors say what they left unread."""
import contextlib, http.server, json, pathlib, subprocess, sys, threading, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, run, service
import test_path
from test_path import APP

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
SETTINGS = APP + '''[sources.site]
connector = "web"
location = "https://site.example.com/"
[sources.inbox]
connector = "folder"
location = "inbox"
[jobs.sort]
enabled = true
purpose = "sort"
reads = ["site", "inbox"]
makes = ["item"]
mode = "draft"
schedule = "on_new"
'''
LINE = "urllib.error.HTTPError: HTTP Error 503: secret words"
DOWN = subprocess.CalledProcessError(1, ["python3"], stderr=f"Traceback\n{LINE}\n".encode())


class Sources(Fixture):
    def setUp(self):
        super().setUp()
        self.page, self.given = {"items": []}, []
        (self.app / ".nyx/jobs/sort.md").write_text("x"); (self.app / ".nyx/cases/sort.toml").write_text(""); self.settings(SETTINGS)
        self.folder = self.home.files("example") / "inbox"; self.folder.mkdir(parents=True)
        def call(where, source, request):
            if isinstance(self.page, Exception): raise self.page
            return self.page
        for where, name, value in ((connectors, "call", call), (run, "LATER", 0), (run, "RETURN", 0)):
            patch = unittest.mock.patch.object(where, name, value); patch.start(); self.addCleanup(patch.stop)
    def settings(self, text): (self.app / ".nyx/app.toml").write_text(text); self.commit("settings")
    def engine(self, app, job, brief, inputs):
        self.given += [one["id"] for one in inputs]; return []
    def cycle(self, **more): return run.cycle(self.home, {"plain": self.engine}, **(more or {"only": ("example", "sort")}))
    def failing(self):
        st = self.home.state()
        try: return st.failing("example", "site")
        finally: st.db.close()

    def test_a_source_that_fails_is_unknown_by_itself_and_an_item_after_three_reads(self):
        self.page = DOWN; (self.folder / "a.txt").write_text("a report")
        self.cycle(); self.assertEqual([one.split("@")[0] for one in self.given], ["inbox/a.txt"])   # the job goes on with what it can read
        self.cycle(); self.assertEqual(service.inbox(self.home), [])
        self.cycle(); self.cycle()
        (item,) = service.inbox(self.home)
        self.assertEqual(item["rank"], 2); self.assertIn("it answered 503", item["reason"]); self.assertIn("nyx connect app example", item["reason"])
        lines = lambda result: [line for line in service.log(self.home, limit=None) if line.get("stage") == "sense" and line.get("result") == result]
        self.assertEqual([line["reason"] for line in lines("unknown")], ["source site: it answered 503"])   # said once
        self.assertNotIn("secret words", self.home.ledger.read_text() + json.dumps(item))
        self.page = {"items": [{"id": "h1", "text": "words"}], "more": "only  a part\nwas read"}; self.cycle(); self.cycle()
        self.assertEqual(service.inbox(self.home), []); self.assertTrue(service.item(self.home, item["id"])["reason"].startswith("it is read again, after "))
        self.assertEqual(len(lines("read again")), 1); self.assertEqual([line["reason"] for line in lines("not all read")], ["source site: only a part was read"]); self.assertIsNone(self.failing())
    def test_a_job_left_with_nothing_to_read_is_skipped_and_an_item_nobody_reads_for_is_closed(self):
        alone = SETTINGS.replace('reads = ["site", "inbox"]', 'reads = ["site"]'); self.settings(alone); self.page = DOWN
        for _ in range(3): self.assertEqual(self.cycle(), [("example", "sort", "skipped: source site can't be read: it answered 503")])
        (item,) = service.inbox(self.home)
        self.settings(alone.replace('enabled = true\npurpose = "sort"', 'enabled = false\npurpose = "sort"')); self.cycle()
        self.assertEqual(service.inbox(self.home), []); self.assertTrue(service.item(self.home, item["id"])["reason"].startswith("no enabled job reads it any more")); self.assertIsNone(self.failing())
    def test_a_source_that_failed_is_left_alone_for_a_while_unless_a_person_asks(self):
        self.page = DOWN
        with unittest.mock.patch.object(run, "LATER", 600):
            for _ in range(2): self.cycle(app="example")
            self.assertEqual(self.failing()[0], 1)
            self.cycle(); self.assertEqual(self.failing()[0], 2)
            with unittest.mock.patch.object(run.time, "time", return_value=run.time.time() - 86400): self.cycle(app="example")   # the clock was set back since
            self.assertEqual(self.failing()[0], 3)
            self.settings(SETTINGS.replace('schedule = "on_new"\n', 'schedule = "nightly"\n')); self.cycle(app="example"); self.assertEqual(self.failing()[0], 4)   # one that looks once a night tries it
    def test_what_failed_is_forgotten_when_nobody_reads_it_any_more(self):
        import monitor
        self.page = DOWN; self.cycle(); self.assertEqual(self.failing()[0], 1)
        self.settings(SETTINGS.replace('reads = ["site", "inbox"]', 'reads = ["inbox"]')); self.cycle(); self.assertIsNone(self.failing())   # also before an item says so
        self.settings(SETTINGS)
        for _ in range(3): self.cycle()
        self.assertEqual(len(service.inbox(self.home)), 1); (self.home.config / "apps").write_text(""); monitor.watch(self.home)
        self.assertEqual(service.inbox(self.home), []); self.assertIsNone(self.failing())
    def test_a_page_that_shows_its_words_in_turn_is_not_new_at_every_look(self):
        with unittest.mock.patch.object(run, "RETURN", 3600):
            for id in ("h1", "h2", "h1", "h2", "h1"): self.page = {"items": [{"id": id, "text": id}]}; self.cycle()
            self.assertEqual(self.given, ["site/h1", "site/h2"])
            with unittest.mock.patch.object(run.time, "time", return_value=run.time.time() + 4000): self.cycle()
        self.assertEqual(self.given, ["site/h1", "site/h2", "site/h1#2"])   # it stands, or is back after a while: new once more
    def test_what_an_applications_own_connector_left_unread_is_said_in_nyxs_words(self):
        for connector, said in (("./connectors/own.py", "its connector left something unread"), ("web", "next page: x")):
            self.page = {"items": [], "more": "next page: x"}; self.assertEqual(connectors.reading(None, {"connector": connector})[1], said)
    def test_what_a_source_says_again_after_something_else_is_new_again(self):
        for id in ("h1", "h1", "h2", "h1", "h1", "h2", "h1"): self.page = {"items": [{"id": id, "text": id}]}; self.cycle()
        self.assertEqual(self.given, ["site/h1", "site/h2", "site/h1#2", "site/h2#2", "site/h1#3"])
        self.given.clear(); note = self.folder / "a.txt"
        for text in ("x", "y", "x"): note.write_text(text); self.cycle()
        self.assertEqual(len(self.given), 3); self.assertEqual(self.given[2], self.given[0] + "#2")
        note.unlink(); self.cycle(); note.write_text("x"); self.cycle(); self.assertEqual(len(self.given), 3)   # away for a while and back as it was: nothing new
        names = lambda connector, *ids: [thing for thing, item in connectors.things({"connector": connector}, [{"id": id, "text": ""} for id in ids])]
        self.assertEqual(names("mcp", "7@a", "b"), ["7", ""]); self.assertEqual(names("mcp", "a", "b"), [None, None]); self.assertEqual(names("feed", "7@a"), [None])
        self.assertEqual(names("mcp", "7@a", "7@b", "8@c"), [None, None, "8"])   # two of one name in one reading would take turns, and be new at every look
    def test_why_a_source_fails_is_said_in_nyxs_own_words(self):
        web, own = {"connector": "web"}, {"connector": "./connectors/own.py"}
        for line, said in ((LINE, "it answered 503"), ("urllib.error.URLError: <urlopen error [SSL: CERTIFICATE_VERIFY_FAILED] x>", "its certificate is not valid"), ("TimeoutError: The read operation timed out", "it gave no answer in time"),
                           ("the tool answered with an error", "its tool answered with an error"), ("urllib.error.URLError: <urlopen error [Errno -2] x>", "it could not be reached"), ("ConnectionResetError: x", "it could not be reached"),
                           ("xml.etree.ElementTree.ParseError: x", "it answered with something its connector can't read"), ("KeyError: 'secret words'", "it answered with something its connector can't read"), ("secret words", "its connector ended with an error")):
            for error in (connectors.Ended(line), subprocess.CalledProcessError(1, "x", stderr=line.encode())):   # as a connector's call raises it, and as the seal does
                self.assertEqual(connectors.why(web, error), said); self.assertEqual(connectors.why(own, error), "its connector ended with an error")
        for error, said in ((connectors.NotReady("no key"), "no key"), (subprocess.TimeoutExpired("x", 1), "it gave no answer in time"), (PermissionError(), "it can't be opened on this computer"),
                            (ValueError("secret words"), "it answered with something that is no list of items"), (subprocess.CalledProcessError(1, "x"), "its connector ended with an error")):
            self.assertEqual(connectors.why(web, error), said)


class Programs(unittest.TestCase):
    """The connectors run as programs, against a server that answers by full path: {path: (what, its Link header or None)}."""
    def setUp(self):
        self.answers, self.asked = {}, []
        test = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                test.asked.append(self.path); what, link = test.answers.get(self.path, (None, None))
                data = what.encode() if isinstance(what, str) else json.dumps(what).encode()
                self.send_response(404 if what is None else 200)
                if link: self.send_header("Link", link)
                self.send_header("Content-Length", str(len(data))); self.end_headers()
                with contextlib.suppress(ConnectionError): self.wfile.write(data)   # a reader that has enough hangs up
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.root = f"http://127.0.0.1:{self.server.server_address[1]}"
    def read(self, name, path, fails=False):
        out = subprocess.run([sys.executable, str(connectors.NETWORK / f"{name}.py")], input=json.dumps({"do": "read", "location": self.root + path}), capture_output=True, text=True, env={"PATH": "/usr/bin"})
        self.assertEqual(out.returncode != 0, fails, out.stderr)
        return out.stderr if fails else json.loads(out.stdout)
    def feed(self, text, **more): self.answers["/feed"] = (text, None); return self.read("feed", "/feed", **more)

    def test_issues_are_read_page_by_page_without_what_nyx_opened_and_what_is_left_is_said(self):
        def page(number, link=True):
            entries = [{"number": number * 1000 + n, "title": "t", "body": "<!-- nyx:abc -->" if n == 0 else None, "updated_at": "t1"} for n in range(100)]
            self.answers[f"/repos/o/n/issues?state=open&sort=updated&per_page=100&page={number}"] = (entries, f'<{self.root}/next>; rel="next", <{self.root}/last>; rel="last"' if link else None)
        for number in (1, 2, 3): page(number)
        told = self.read("github-issues", "/repos/o/n")
        self.assertEqual((len(told["items"]), len(self.asked)), (297, 3)); self.assertIn("300", told["more"])
        self.asked.clear(); page(2, link=False); told = self.read("github-issues", "/repos/o/n")
        self.assertEqual((len(told["items"]), len(self.asked)), (198, 2)); self.assertNotIn("more", told)
    def test_a_cancelled_run_is_passed_over_and_the_one_before_it_counts(self):
        run_ = lambda id, conclusion: {"id": id, "workflow_id": 1, "head_branch": "main", "conclusion": conclusion}
        for before, ids in (("failure", ["2@failure@jobs-unread"]), ("success", [])):
            self.answers["/repos/o/n/actions/runs?status=completed&per_page=30"] = ({"workflow_runs": [run_(3, "cancelled"), run_(2, before), run_(1, "failure")]}, None)
            self.assertEqual([one["id"] for one in self.read("github-runs", "/repos/o/n/actions")["items"]], ids)
            self.assertIsNone(self.read("github-runs", "/repos/o/n/actions").get("more"))
        page = "/repos/o/n/actions/runs?status=completed&per_page=30"; hung = {**run_(4, "cancelled"), "jobs_url": f"{self.root}/repos/o/n/actions/runs/4/jobs"}
        self.answers[page] = ({"workflow_runs": [run_(3, "cancelled")]}, None); told = self.read("github-runs", "/repos/o/n/actions"); self.assertEqual(told["items"], []); self.assertIn("only cancelled runs", told["more"])
        self.answers[page] = ({"workflow_runs": [hung, run_(2, "success")]}, None); self.answers["/repos/o/n/actions/runs/4/jobs?per_page=100"] = ({"jobs": [{"name": "ios", "conclusion": "timed_out", "steps": []}]}, None)
        (one,) = self.read("github-runs", "/repos/o/n/actions")["items"]; self.assertEqual(one["id"], "4@cancelled"); self.assertIn("job ios: timed_out", one["text"])   # it did not pass because it was stopped
    def test_a_later_page_that_fails_loses_nothing_that_was_read(self):
        entry = lambda n: {"number": n, "title": "t", "updated_at": "u"}
        self.answers["/repos/o/n/issues?state=open&sort=updated&per_page=100&page=1"] = ([entry(1)], '<https://x>; rel="next"')
        told = self.read("github-issues", "/repos/o/n"); self.assertEqual(([one["id"] for one in told["items"]], told["more"]), (["1@u"], "the older ones could not be read"))
    def test_a_feed_in_a_namespace_of_its_own_is_read_and_an_entry_is_known_by_its_short_text(self):
        (one,) = self.feed('<rss version="2.0" xmlns="http://backend.userland.com/rss2"><channel><item><title>T</title><guid>g</guid><description>short</description></item></channel></rss>')["items"]
        self.assertIn("T\n", one["text"])
        (whole,) = self.feed('<rss version="2.0" xmlns:c="http://purl.org/rss/1.0/modules/content/"><channel><item><title>T</title><guid>g</guid><description>short</description><c:encoded>the whole of it</c:encoded></item></channel></rss>')["items"]
        self.assertEqual(whole["id"], one["id"]); self.assertIn("the whole of it", whole["text"])
    def test_a_feeds_names_count_with_their_namespace_and_the_whole_text_is_read(self):
        (one,) = self.feed('<feed xmlns="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/"><entry><media:title>A picture</media:title><title>An entry</title><id>a</id>'
                           '<link rel="self" href="https://example.com/self"/><link rel="alternate" href="https://example.com/a"/><summary>short</summary>'
                           '<content type="xhtml"><div xmlns="http://www.w3.org/1999/xhtml"><p>One  line.</p><p>Another <b>one</b>.</p><script>no()</script></div></content></entry></feed>')["items"]
        self.assertEqual(one["text"], "An entry\nhttps://example.com/a\n\nOne line.\nAnother one.")
        (one,) = self.feed('<rss xmlns:atom="http://www.w3.org/2005/Atom" xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item><title>A release</title><atom:link href="https://example.com/feed"/>'
                           '<link>https://example.com/1</link><description>short</description><content:encoded><![CDATA[<p>The whole of it.</p>]]></content:encoded></item></channel></rss>')["items"]
        self.assertEqual(one["text"], "A release\nhttps://example.com/1\n\nThe whole of it.")
    def test_a_feed_that_is_too_long_gives_what_came_whole_and_a_broken_one_fails(self):
        item = lambda n, text="": f"<item><title>{n}</title><guid>{n}</guid><description>{text}</description></item>"
        told = self.feed("<rss><channel>" + "".join(item(n, "x" * 700_000) for n in range(4)) + "</channel></rss>")
        self.assertEqual([one["text"].split("\n")[0] for one in told["items"]], ["0", "1"]); self.assertIn("longer than 2000000 bytes", told["more"])
        told = self.feed("<rss><channel>" + "".join(item(n) for n in range(103)) + "</channel></rss>"); self.assertEqual(len(told["items"]), 100); self.assertIn("3 entries", told["more"])
        self.assertIn("ParseError", self.feed("<rss><channel>" + item(1) + "<item><title>B", fails=True))


if __name__ == "__main__":
    unittest.main()
