# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx's own connectors that reach a network, each asked as Nyx asks it, against a stand-in for the network it speaks to."""
import email.utils, http.server, json, pathlib, subprocess, sys, tempfile, threading, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, nyx, seal

FEED = """<?xml version="1.0"?><rss><channel><title>t</title>
<item><title>A release</title><link>https://example.com/1</link><guid>1</guid><description>&lt;p&gt;It is &lt;b&gt;out&lt;/b&gt;.&lt;/p&gt;</description></item>
<item><title>Another</title><link>https://example.com/2</link><guid>2</guid></item></channel></rss>"""
ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>An entry</title><link href="https://example.com/a"/><id>a</id><summary>short</summary><updated>2026-01-01T00:00:00Z</updated></entry></feed>"""


class Network(unittest.TestCase):
    """One stand-in server: `answers` says what each path answers, `asked` keeps what was asked of it."""
    def setUp(self):
        self.answers, self.asked = {}, []
        test = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def serve(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                plain = not body or "json" in self.headers.get("Content-Type", "json")   # a picture is sent as its bytes, or in a form
                test.asked.append((self.command, self.path, json.loads(body) if body and plain else body or None, dict(self.headers)))
                answer = test.answers.get((self.command, self.path.split("?")[0]))
                if answer is None:
                    self.send_response(404); self.end_headers(); return
                data = answer(json.loads(body) if body and plain else body or None) if callable(answer) else answer
                status, data, more = data if isinstance(data, tuple) else (200, data, {})
                data = data.encode() if isinstance(data, str) else json.dumps(data).encode()
                self.send_response(status)
                for name, value in more.items(): self.send_header(name, value)
                self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
            do_GET = do_POST = do_DELETE = serve
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.root = f"http://127.0.0.1:{self.server.server_address[1]}"
    def ask(self, name, request, key="the-key", fails=False):
        out = subprocess.run([sys.executable, str(connectors.NETWORK / f"{name}.py")], input=json.dumps(request), capture_output=True, text=True,
                             env={"PATH": "/usr/bin", "NYX_SECRET": key} if key else {"PATH": "/usr/bin"})
        if fails:
            self.assertNotEqual(out.returncode, 0); return out.stderr
        self.assertEqual(out.returncode, 0, out.stderr); return json.loads(out.stdout)

    def test_a_page_is_one_item_that_is_new_when_its_words_change(self):
        self.answers[("GET", "/page")] = "<html><script>ignore()</script><h1>Prices</h1><p>From 3 a month.</p></html>"
        (one,) = self.ask("web", {"do": "read", "location": self.root + "/page"}, key=None)["items"]
        self.assertEqual(one["text"], "Prices\nFrom 3 a month.")
        self.answers[("GET", "/page")] = "<h1>Prices</h1><p>From 4 a month.</p>"
        self.assertNotEqual(self.ask("web", {"do": "read", "location": self.root + "/page"})["items"][0]["id"], one["id"])
        self.answers[("GET", "/page")] = "<html><script>token('a1')</script><h1>Prices</h1><p>From 3 a month.</p><!-- served at 10:01 --></html>"
        self.assertEqual(self.ask("web", {"do": "read", "location": self.root + "/page"})["items"][0]["id"], one["id"])   # the same words in other markup are nothing new
        self.assertIn("doesn't act", self.ask("web", {"do": "act", "location": self.root + "/page", "id": "a", "content": {"text": "x"}}, fails=True))   # a source is only read
    def test_each_entry_of_a_feed_is_one_item(self):
        self.answers[("GET", "/rss")], self.answers[("GET", "/atom")] = FEED, ATOM
        first, second = self.ask("feed", {"do": "read", "location": self.root + "/rss"})["items"]
        self.assertEqual(first["text"], "A release\nhttps://example.com/1\n\nIt is out."); self.assertNotEqual(first["id"], second["id"])
        (entry,) = self.ask("feed", {"do": "read", "location": self.root + "/atom"})["items"]
        self.assertEqual((entry["text"], entry["at"]), ("An entry\nhttps://example.com/a\n\nshort", "2026-01-01T00:00:00Z"))
    def test_a_repositorys_issues_are_read_without_its_pull_requests(self):
        self.answers[("GET", "/repos/o/n/issues")] = [{"number": 7, "title": "It crashes", "body": "on start", "updated_at": "t1", "user": {"login": "someone"}, "labels": [{"name": "bug"}], "html_url": "u"},
                                                      {"number": 8, "title": "a change", "pull_request": {}, "updated_at": "t2"}]
        (one,) = self.ask("github-issues", {"do": "read", "location": self.root + "/repos/o/n"})["items"]
        self.assertEqual((one["id"], one["text"]), ("7@t1", "#7 It crashes\nby someone, labelled bug\nu\n\non start"))
        self.assertEqual(self.asked[-1][3]["Authorization"], "Bearer the-key")
        self.ask("github-issues", {"do": "read", "location": self.root + "/repos/o/n"}, key=None); self.assertNotIn("Authorization", self.asked[-1][3])   # a public repository is read without a key
    def test_a_mastodon_account_is_read_posted_to_found_again_and_undone(self):
        status = lambda id, words, at="2030-01-02T10:00:00.000Z", to=None: {"id": id, "url": f"https://social.example/@me/{id}", "content": f"<p>{words}</p>", "created_at": at, "account": {"acct": "someone"}, "in_reply_to_id": to, "visibility": "public"}
        started = 1893578400   # 2030-01-02 10:00, by the world's clock
        self.answers[("GET", "/api/v1/notifications")] = [{"type": "mention", "status": status("11", "does it run <b>offline</b>?")}]
        self.answers[("GET", "/api/v1/timelines/tag/selfhosted")] = [status("12", "looking for a tool")]
        (mention,) = self.ask("mastodon", {"do": "read", "location": self.root + "/@me"})["items"]
        self.assertEqual((mention["id"], mention["text"]), ("11", "status 11 by someone, https://social.example/@me/11, visibility public\n\ndoes it run offline?"))
        self.assertEqual(self.ask("mastodon", {"do": "read", "location": self.root + "/tags/selfhosted"})["items"][0]["id"], "12")
        posted = []
        self.answers[("POST", "/api/v1/statuses")] = lambda body: posted.append(body) or status("20", body["status"])
        self.answers[("GET", "/api/v1/statuses/11")] = status("11", "does it run <b>offline</b>?")
        content = {"text": "Yes, it runs offline.", "reply_to": "11", "disclosure": "Drafted with AI, approved by a person."}
        made = self.ask("mastodon", {"do": "act", "location": self.root + "/@me", "id": "action-1", "content": content})
        self.assertEqual(made, {"done": True, "ref": "https://social.example/@me/20", "undo": {"status": "20"}})
        self.assertEqual(posted, [{"status": "@someone Yes, it runs offline.\n\nDrafted with AI, approved by a person.", "in_reply_to_id": "11"}])   # the disclosure line is in what is sent
        self.assertEqual((self.asked[-1][3]["Idempotency-Key"], self.asked[-1][3]["Authorization"]), ("action-1", "Bearer the-key"))
        self.answers[("GET", "/api/v1/accounts/verify_credentials")] = {"id": "5"}
        sent = '<span class="h-card"><a href="https://social.example/@someone">@<span>someone</span></a></span> ' + "Yes, it runs offline.</p><p>Drafted with AI, approved by a person."
        find = lambda content, since=started: self.ask("mastodon", {"do": "find", "location": self.root + "/@me", "id": "a", "content": content, "since": since})
        self.answers[("GET", "/api/v1/accounts/5/statuses")] = [status("20", sent, to="11")]
        self.assertEqual(find(content), {"found": True, "ref": "https://social.example/@me/20", "undo": {"status": "20"}})
        self.assertEqual(find({"text": "another"}), {"found": False})
        self.assertEqual(find(content, None), {})                                # without the time it was started, nothing is said
        self.assertEqual(find({**content, "reply_to": "12"}), {"found": False})   # the same words under another post are another effect
        self.answers[("GET", "/api/v1/accounts/5/statuses")] = [status("19", sent, at="2030-01-01T10:00:00.000Z", to="11")]
        self.assertEqual(find(content), {"found": False})                        # and so are the same words from the day before
        self.answers[("GET", "/api/v1/accounts/5/statuses")] = [status("21", 'Thanks <a href="https://example.com/@someone">@<span>someone</span></a>, é')]
        self.assertEqual(find({"text": "Thanks @someone@example.com, é"}), {})   # which someone it went to is not said
        self.answers[("GET", "/api/v1/accounts/5/statuses")][0]["mentions"] = [{"acct": "someone@example.com"}]
        self.assertEqual(find({"text": "Thanks @someone" + "@other.example, é"}), {})
        self.assertEqual(find({"text": "Thanks @someone@example.com, é"})["undo"], {"status": "21"})   # the network writes a name its own way: the other words tell
        self.assertEqual(find({"text": "No thanks @someone@example.com, é"}), {"found": False})
        self.assertEqual(find({"text": "Thanks @another@example.com, é"}), {"found": False})   # the same words to another person are another effect
        self.assertEqual(find({"text": "@someone@example.com"}), {})             # nothing but a name: no words to know it by
        self.answers[("GET", "/api/v1/accounts/5/statuses")] = [status(str(n), "other") for n in range(40)]
        self.assertEqual(find({"text": "another"}), {})   # forty posts, all since it was started: past what was looked at it is unknown, never "not there"
        self.answers[("DELETE", "/api/v1/statuses/20")] = {}
        self.assertEqual(self.ask("mastodon", {"do": "undo", "location": self.root + "/@me", "undo": {"status": "20"}}), {"done": True})
        self.assertEqual(self.ask("mastodon", {"do": "act", "location": self.root + "/@me", "id": "a", "content": {"text": " "}}), {"done": False, "why": "an effect sent through this connector has a text"}); self.assertEqual(len(posted), 1)
        del self.answers[("POST", "/api/v1/statuses")]
        self.assertEqual(self.ask("mastodon", {"do": "act", "location": self.root + "/@me", "id": "a", "content": {"text": "x"}}), {"done": False, "why": "the network answered 404"})   # a refusal by the network is no "done"
    def test_a_mastodon_reply_keeps_a_closed_visibility_and_names_whom_it_answers(self):
        posted = []
        self.answers[("POST", "/api/v1/statuses")] = lambda body: posted.append(body) or {"id": "20"}
        act = lambda text: self.ask("mastodon", {"do": "act", "location": self.root + "/@me", "id": "a", "content": {"text": text, "reply_to": "11"}})
        for author, visibility, text, sent in (("bob@example.com", "direct", "Oui, é", {"status": "@bob@example.com Oui, é", "visibility": "direct"}),
                                               ("bob@example.com", "private", "é @Bob@example.com, yes", {"status": "é @Bob@example.com, yes", "visibility": "private"}),
                                               ("bob@example.com", "unlisted", "@bob yes", {"status": "@bob@example.com @bob yes"}),   # @bob alone is another account, of this instance
                                               ("me", "public", "more", {"status": "more"})):                                        # the account going on under its own post
            self.answers[("GET", "/api/v1/statuses/11")] = {"id": "11", "account": {"acct": author}, "visibility": visibility}
            self.assertTrue(act(text)["done"]); self.assertEqual(posted.pop(), {**sent, "in_reply_to_id": "11"})
        self.answers[("GET", "/api/v1/statuses/11")] = {"id": "11", "account": {"acct": "me"}, "visibility": "direct", "mentions": [{"acct": "bob@example.com"}]}
        self.assertTrue(act("more")["done"]); self.assertEqual(posted.pop()["status"], "@bob@example.com more")   # under its own direct post, to those that one went to
        self.answers[("GET", "/api/v1/statuses/11")] = {"id": "11", "account": {"acct": "me"}, "visibility": "direct"}
        self.assertIn("names nobody", act("more")["why"]); self.assertEqual(posted, [])
        self.answers[("GET", "/api/v1/statuses/11")] = (404, {"error": "Record not found"}, {})
        self.assertEqual(act("x"), {"done": False, "why": "the network answered 404: Record not found"}); self.assertEqual(posted, [])
    def test_a_refusal_by_the_network_is_certain_and_says_why(self):
        act = lambda fails=False: self.ask("mastodon", {"do": "act", "location": self.root + "/@me", "id": "action-1", "content": {"text": "x"}}, fails=fails)
        for status, answer, why in ((422, {"error": "Validation failed:\n Text is too long"}, "the network answered 422: Validation failed: Text is too long"),
                                    (401, {"error": "The access token is invalid"}, "the network answered 401: The access token is invalid"),
                                    (429, "slow down", "the network answered 429"),
                                    (422, {"error": "y" * 500}, "the network answered 422: " + "y" * 200),
                                    (403, {"error": "no: the-key"}, "the network answered 403"),       # words that repeat the key are left out
                                    (403, {"message": "no: action-1"}, "the network answered 403")):   # and so is what else the request carried
            self.answers[("POST", "/api/v1/statuses")] = (status, answer, {})
            self.assertEqual(act(), {"done": False, "why": why, **({"later": True} if status != 422 else {})})   # the post is at fault, or something that may pass
        for status in (500, 503, 408):   # it may have been posted all the same: unknown
            self.answers[("POST", "/api/v1/statuses")] = (status, {"error": "x"}, {})
            act(fails=True)
        self.answers[("POST", "/api/v1/statuses")] = (303, "", {"Location": self.root + "/elsewhere"})
        act(fails=True); self.assertEqual(self.asked[-1][:2], ("GET", "/elsewhere"))   # the 404 is another address's: it says nothing of the post
        self.answers[("GET", "/api/v1/accounts/verify_credentials")] = (401, {"error": "The access token is invalid"}, {})
        self.ask("mastodon", {"do": "check", "location": self.root + "/@me"}, fails=True)   # only act answers a refusal
    def test_what_fails_before_a_bluesky_post_is_sent_is_certain(self):
        session, parent, create = ("POST", "/xrpc/com.atproto.server.createSession"), ("GET", "/xrpc/app.bsky.feed.getPosts"), ("POST", "/xrpc/com.atproto.repo.createRecord")
        where, post = self.root + "/@me.example.com", "at://did:plc:x/app.bsky.feed.post/1"
        act = lambda fails=False: self.ask("bluesky", {"do": "act", "location": where, "id": "a1", "content": {"text": "x", "reply_to": post}}, fails=fails)
        made = []
        self.answers[create] = lambda body: made.append(body) or {"uri": "at://did:plc:me/app.bsky.feed.post/3k", "cid": "c"}
        refusal = (401, {"error": "AuthenticationRequired", "message": "Invalid identifier or password"}, {})
        for answer, why in ((refusal, "the network answered 401: AuthenticationRequired: Invalid identifier or password"),
                            ((500, "", {}), "the network answered 500"),
                            ("no JSON", "the network could not be asked: JSONDecodeError"),
                            ({}, "the network could not be asked: KeyError")):
            self.answers[session] = answer
            self.assertEqual(act(), {"done": False, "why": why, "later": True})
        self.answers[session] = {"did": "did:plc:me", "handle": "me.example.com", "accessJwt": "the-jwt"}
        for answer, why in (({"posts": []}, "the post it answers is not there any more"),
                            ((502, {"message": "bad the-jwt"}, {}), "the network answered 502"),
                            ((429, {"error": "RateLimitExceeded"}, {}), "the network answered 429: RateLimitExceeded")):
            self.answers[parent] = answer
            self.assertEqual(act(), {"done": False, "why": why, **({"later": True} if "network" in why else {})})
        self.assertEqual(made, [])   # nothing was sent in any of them
        self.answers[parent] = {"posts": [{"uri": post, "cid": "c1"}]}
        self.answers[create] = (400, {"error": "InvalidRequest", "message": "Bad record"}, {})
        self.assertEqual(act(), {"done": False, "why": "the network answered 400: InvalidRequest: Bad record"})
        self.answers[create] = (500, "", {})
        act(fails=True)   # it may have been posted: unknown
        self.answers[session] = refusal
        self.ask("bluesky", {"do": "read", "location": where}, fails=True)   # only act answers a refusal
    def test_of_an_applications_ci_only_the_newest_run_of_each_workflow_and_branch_is_news_and_only_when_it_failed(self):
        run = lambda id, workflow, branch, conclusion: {"id": id, "workflow_id": workflow, "name": f"w{workflow}", "run_number": id, "head_branch": branch, "head_sha": "abcdef1234", "event": "push", "conclusion": conclusion,
                                                         "html_url": f"https://example.com/runs/{id}", "updated_at": "t", "jobs_url": f"{self.root}/repos/o/n/actions/runs/{id}/jobs"}
        self.answers[("GET", "/repos/o/n/actions/runs")] = {"workflow_runs": [run(9, 1, "main", "failure"), run(8, 1, "main", "success"), run(7, 2, "main", "success"), run(6, 2, "main", "failure"), run(5, 1, "other", "timed_out")]}
        self.answers[("GET", "/repos/o/n/actions/runs/9/jobs")] = {"jobs": [{"name": "android", "conclusion": "failure", "steps": [{"name": "build", "conclusion": "success"}, {"name": "unit tests", "conclusion": "failure"}]},
                                                                            {"name": "ios", "conclusion": "success", "steps": []}]}
        first, second = self.ask("github-runs", {"do": "read", "location": self.root + "/repos/o/n/actions"})["items"]
        self.assertEqual(first["id"], "9@failure"); self.assertEqual(first["text"], "CI: workflow w1, run 9 on main at abcdef1, by push: failure\nhttps://example.com/runs/9\n\njob android: failure, at the step(s): unit tests")
        self.assertIn("its jobs could not be read", second["text"])   # the second workflow's newest run succeeded: an older failure of it is no news; what can't be read is said so
        self.answers[("GET", "/repos/o/n/actions/runs/5/jobs")] = {"jobs": [{"name": "lint", "conclusion": "timed_out", "steps": []}]}
        self.assertEqual([one["id"] for one in self.ask("github-runs", {"do": "read", "location": self.root + "/repos/o/n/actions"})["items"]], ["9@failure", "5@timed_out"])   # its jobs can be read now: a new item, with them
        self.assertEqual(second["id"], "5@timed_out@jobs-unread")
        fork = {**run(10, 1, "main", "success"), "head_repository": {"full_name": "stranger/n"}}; own = {**run(9, 1, "main", "failure"), "head_repository": {"full_name": "o/n"}}
        self.answers[("GET", "/repos/o/n/actions/runs")] = {"workflow_runs": [fork, own, {**run(4, 1, "main", "failure"), "head_repository": {"full_name": "other/n"}}]}
        mine, theirs = self.ask("github-runs", {"do": "read", "location": self.root + "/repos/o/n/actions"})["items"]   # a fork's passing run on a branch of the same name hides nothing, and a fork's failure is said as the fork's
        self.assertEqual(mine["id"], "9@failure"); self.assertIn("on main at", mine["text"]); self.assertIn("run 4 on main of other/n at", theirs["text"])
        self.answers[("GET", "/repos/o/n/actions/runs")] = {"workflow_runs": [run(9, 1, "main", "failure"), run(5, 1, "other", "failure")]}   # runs with more jobs than one answer holds
        self.answers[("GET", "/repos/o/n/actions/runs/9/jobs")] = {"total_count": 300, "jobs": [{"name": "android", "conclusion": "failure", "steps": []}]}
        self.answers[("GET", "/repos/o/n/actions/runs/5/jobs")] = {"total_count": 300, "jobs": [{"name": "lint", "conclusion": "success", "steps": []}]}
        some, none = self.ask("github-runs", {"do": "read", "location": self.root + "/repos/o/n/actions"})["items"]
        self.assertTrue(some["text"].endswith("job android: failure\n299 more job(s) of it were not read")); self.assertEqual(none["id"], "5@failure@jobs-unread")
        self.answers[("GET", "/repos/o/n/actions/runs/9/jobs")] = {"total_count": 3, "jobs": None}   # jobs that are no list, with a count beside them: not read, and the other run still is
        self.assertEqual([one["id"] for one in self.ask("github-runs", {"do": "read", "location": self.root + "/repos/o/n/actions"})["items"]], ["9@failure@jobs-unread", "5@failure@jobs-unread"])   # what was not read is never said as "none failed"
        self.ask("github-runs", {"do": "read", "location": self.root + "/repos/o/n/actions/workflows/tests.yml?branch=release/1"}, fails=True)   # another address, which this stand-in doesn't answer
        self.assertIn("/repos/o/n/actions/workflows/tests.yml/runs?status=completed&per_page=30&branch=release%2F1", self.asked[-1][1])
        self.assertEqual(self.asked[0][3].get("Authorization"), "Bearer the-key")
        self.assertIn("doesn't act", self.ask("github-runs", {"do": "act", "location": self.root + "/repos/o/n/actions", "id": "a", "content": {}}, fails=True))
        problems = lambda schedule, secret="": " ".join(nyx.shape(__import__("tomllib").loads((pathlib.Path(__file__).resolve().parents[1] / "examples/template/.nyx/app.toml").read_text().replace('connector = "github-issues"', 'connector = "github-runs"' + secret).replace('schedule = "hourly"', f'schedule = "{schedule}"'))))
        self.assertIn("is read hourly at most, or with a key", problems("every_5_minutes")); self.assertEqual(problems("hourly"), "")
    def test_an_account_says_who_its_key_signs_in_as_and_sends_nothing(self):
        self.answers[("GET", "/api/v1/accounts/verify_credentials")] = {"id": "1", "acct": "me"}
        self.ask("mastodon", {"do": "check", "location": self.root + "/@me"}, fails=True); del self.asked[:]   # a key without the right to read posts could send no reply
        self.answers[("GET", "/api/v1/accounts/1/statuses")] = []
        self.assertEqual(self.ask("mastodon", {"do": "check", "location": self.root + "/@me"}), {"as": "me"})
        self.answers[("POST", "/xrpc/com.atproto.server.createSession")] = {"did": "did:plc:1", "handle": "me.example.com", "accessJwt": "j"}
        self.assertEqual(self.ask("bluesky", {"do": "check", "location": self.root + "/@me.example.com"}), {"as": "me.example.com"})
        self.assertEqual([(method, path) for method, path, *_ in self.asked], [("GET", "/api/v1/accounts/verify_credentials"), ("GET", "/api/v1/accounts/1/statuses?limit=1"), ("POST", "/xrpc/com.atproto.server.createSession")])   # the sign-in, and no more
        del self.answers[("GET", "/api/v1/accounts/verify_credentials")]
        self.ask("mastodon", {"do": "check", "location": self.root + "/@me"}, fails=True)   # a key the network refuses is no answer
        where = type("Where", (), {"home": None, "app": "example", "files": {}})()
        asks = lambda answer: unittest.mock.patch.object(connectors, "call", lambda *args: answer if not isinstance(answer, Exception) else (_ for _ in ()).throw(answer))
        with asks({"as": " me \n"}): self.assertEqual(connectors.check(where, {"connector": "mastodon", "location": "https://social.example/@me"}), "me")
        for answer in ({"as": 7}, {}, ValueError("no answer")):
            with asks(answer), self.assertRaises(connectors.NotReady):   # a key the network refused is not connected, never "not tried"
                connectors.check(where, {"connector": "mastodon", "location": "https://social.example/@me"})
            with asks(answer): self.assertIsNone(connectors.check(where, {"connector": "./connectors/own.py", "location": "https://social.example/@me"}))   # an application's own may not know the request
        self.assertIsNone(connectors.check(where, {"connector": "file", "location": "out.jsonl"}))
        with unittest.mock.patch.object(connectors, "call", lambda *args: (_ for _ in ()).throw(connectors.NotReady("the key is not on this computer"))), self.assertRaises(connectors.NotReady):
            connectors.check(where, {"connector": "mastodon", "location": "https://social.example/@me"})
    def test_a_mastodon_accounts_figures_are_one_item_a_day_and_each_effects_figures_are_numbers(self):
        post = lambda id, **counts: {"id": id, "url": f"https://social.example/@me/{id}", "content": "<p>Version 2 is out</p>", "created_at": "2030-01-02T10:00:00.000Z", **counts}
        self.answers[("GET", "/api/v1/accounts/verify_credentials")] = {"id": "5", "followers_count": 120, "following_count": 4, "statuses_count": 31}
        self.answers[("GET", "/api/v1/accounts/5/statuses")] = [post("20", replies_count=3, reblogs_count=5, favourites_count=12)]
        (one,) = self.ask("mastodon", {"do": "read", "location": self.root + "/@me/figures"})["items"]
        self.assertRegex(one["id"], r"^figures@\d{4}-\d\d-\d\d$")   # one reading a day, whatever the numbers do within it
        self.assertIn("120 followers, 4 following, 31 posts", one["text"]); self.assertIn("status 20 of 2030-01-02, https://social.example/@me/20: 3 replies, 5 boosts, 12 favourites\nVersion 2 is out", one["text"])
        self.answers[("GET", "/api/v1/statuses/20")] = post("20", replies_count=4, reblogs_count=5, favourites_count="many")
        told = self.ask("mastodon", {"do": "figures", "location": self.root + "/@me", "of": [{"status": "20"}, {"status": "gone"}]})
        self.assertEqual(told, {"figures": [{"replies": 4, "boosts": 5}, None]})   # what is no number is left out, and a post that can't be read is not known
    def test_a_bluesky_accounts_figures_are_one_item_a_day_and_each_effects_figures_are_numbers(self):
        self.answers[("POST", "/xrpc/com.atproto.server.createSession")] = lambda body: {"did": "did:plc:me", "handle": body["identifier"], "accessJwt": "jwt"}
        self.answers[("GET", "/xrpc/app.bsky.actor.getProfile")] = {"followersCount": 80, "followsCount": 2, "postsCount": 9}
        mine = {"uri": "at://did:plc:me/app.bsky.feed.post/3k", "author": {"did": "did:plc:me"}, "record": {"text": "Version 2 is out", "createdAt": "2030-01-02T10:00:05Z"}, "replyCount": 1, "repostCount": 2, "quoteCount": 0, "likeCount": 7}
        self.answers[("GET", "/xrpc/app.bsky.feed.getAuthorFeed")] = {"feed": [{"post": mine}, {"post": {**mine, "uri": "at://did:plc:x/app.bsky.feed.post/9", "author": {"did": "did:plc:x"}}}]}
        (one,) = self.ask("bluesky", {"do": "read", "location": self.root + "/@me.example.com/figures"})["items"]
        self.assertEqual(self.asked[0][2]["identifier"], "me.example.com"); self.assertRegex(one["id"], r"^figures@\d{4}-\d\d-\d\d$")
        self.assertIn("80 followers, 2 following, 9 posts", one["text"]); self.assertIn("post at://did:plc:me/app.bsky.feed.post/3k of 2030-01-02: 1 replies, 2 reposts, 0 quotes, 7 likes\nVersion 2 is out", one["text"])
        self.assertNotIn("did:plc:x", one["text"])   # its own posts, not what it passed on
        self.answers[("GET", "/xrpc/app.bsky.feed.getPosts")] = {"posts": [mine]}
        told = self.ask("bluesky", {"do": "figures", "location": self.root + "/@me.example.com", "of": [{"rkey": "3k"}, {"rkey": "gone"}]})
        self.assertEqual(told, {"figures": [{"replies": 1, "reposts": 2, "quotes": 0, "likes": 7}, None]})
    def test_a_bluesky_account_is_read_posted_to_found_again_and_undone(self):
        self.answers[("POST", "/xrpc/com.atproto.server.createSession")] = lambda body: {"did": "did:plc:me", "handle": body["identifier"], "accessJwt": "jwt-for-" + body["password"]}
        self.answers[("GET", "/xrpc/app.bsky.notification.listNotifications")] = {"notifications": [
            {"reason": "mention", "uri": "at://did:plc:x/app.bsky.feed.post/1", "author": {"handle": "someone.example.com"}, "record": {"text": "is it free?"}, "indexedAt": "t"},
            {"reason": "like", "uri": "at://did:plc:x/app.bsky.feed.like/2"}]}
        where = self.root + "/@me.example.com"
        (mention,) = self.ask("bluesky", {"do": "read", "location": where})["items"]
        self.assertEqual(mention["text"], "post at://did:plc:x/app.bsky.feed.post/1 by someone.example.com\n\nis it free?")
        self.assertEqual((self.asked[0][2], self.asked[1][3]["Authorization"]), ({"identifier": "me.example.com", "password": "the-key"}, "Bearer jwt-for-the-key"))
        made = []
        self.answers[("POST", "/xrpc/com.atproto.repo.createRecord")] = lambda body: made.append(body) or {"uri": "at://did:plc:me/app.bsky.feed.post/3k", "cid": "c"}
        self.answers[("GET", "/xrpc/app.bsky.feed.getPosts")] = {"posts": [{"uri": "at://did:plc:x/app.bsky.feed.post/1", "cid": "c1", "record": {"reply": {"root": {"uri": "at://root", "cid": "c0"}}}}]}
        content = {"text": "Yes: é https://example.com/pricing", "reply_to": "at://did:plc:x/app.bsky.feed.post/1"}
        done = self.ask("bluesky", {"do": "act", "location": where, "id": "a1", "content": content})
        self.assertEqual(done, {"done": True, "ref": "https://bsky.app/profile/me.example.com/post/3k", "undo": {"rkey": "3k"}})
        (sent,) = made; record = sent["record"]
        self.assertEqual((sent["repo"], sent["collection"], record["text"]), ("did:plc:me", "app.bsky.feed.post", content["text"]))
        self.assertEqual(record["reply"], {"root": {"uri": "at://root", "cid": "c0"}, "parent": {"uri": "at://did:plc:x/app.bsky.feed.post/1", "cid": "c1"}})
        (link,) = record["facets"]; self.assertEqual(content["text"].encode()[link["index"]["byteStart"]:link["index"]["byteEnd"]].decode(), "https://example.com/pricing")   # counted in bytes, past the é
        asked = len(self.asked)
        long = self.ask("bluesky", {"do": "act", "location": where, "id": "a2", "content": {"text": "x" * 290, "disclosure": "Drafted with AI."}})
        self.assertEqual(long["done"], False); self.assertIn("at most 300", long["why"]); self.assertEqual((len(made), len(self.asked)), (1, asked))   # said before anything was asked of the network
        record = lambda words, at, to: {"uri": "at://did:plc:me/app.bsky.feed.post/3k", "value": {"text": words, "createdAt": at, "reply": {"parent": {"uri": to}}}}
        find = lambda content, since=1893578400: self.ask("bluesky", {"do": "find", "location": where, "id": "a1", "content": content, "since": since})
        self.answers[("GET", "/xrpc/com.atproto.repo.listRecords")] = {"records": [record(content["text"], "2030-01-02T10:00:05Z", content["reply_to"])]}
        self.assertEqual(find(content), {"found": True, "ref": "https://bsky.app/profile/me.example.com/post/3k", "undo": {"rkey": "3k"}})
        self.assertEqual(find({"text": "never sent"}), {"found": False})
        self.assertEqual(find({**content, "reply_to": "at://another"}), {"found": False})   # the same words under another post are another effect
        self.answers[("GET", "/xrpc/com.atproto.repo.listRecords")] = {"records": [record(content["text"], "2030-01-01T10:00:05Z", content["reply_to"])]}
        self.assertEqual(find(content), {"found": False}); self.assertEqual(find(content, None), {})   # nor the same words from the day before
        gone = []
        self.answers[("POST", "/xrpc/com.atproto.repo.deleteRecord")] = lambda body: gone.append(body) or {}
        self.assertEqual(self.ask("bluesky", {"do": "undo", "location": where, "undo": {"rkey": "3k"}}), {"done": True})
        self.assertEqual(gone, [{"repo": "did:plc:me", "collection": "app.bsky.feed.post", "rkey": "3k"}])
    def test_a_bluesky_account_reads_past_likes_and_marks_addresses_tags_and_names(self):
        self.answers[("POST", "/xrpc/com.atproto.server.createSession")] = {"did": "did:plc:me", "handle": "me.example.com", "accessJwt": "jwt"}
        where, listing = self.root + "/@me.example.com", "/xrpc/app.bsky.notification.listNotifications"
        queries = lambda: [path.partition("?")[2] for _, path, *_ in self.asked if path.startswith(listing)]
        page = lambda n, reason, **more: {"notifications": [{"reason": "like", "uri": f"at://did:plc:x/app.bsky.feed.like/{n}"}, {"reason": reason, "uri": f"at://did:plc:x/app.bsky.feed.post/{n}"}], **more}
        pages = [page(1, "mention", cursor="c&1"), page(2, "reply", cursor="c&2"), page(3, "quote")]
        self.answers[("GET", listing)] = lambda body: pages[len(queries()) - 1]
        self.assertEqual([one["id"] for one in self.ask("bluesky", {"do": "read", "location": where})["items"]], [f"at://did:plc:x/app.bsky.feed.post/{n}" for n in (1, 2, 3)])
        self.assertEqual(queries(), ["limit=100", "limit=100&cursor=c%261", "limit=100&cursor=c%262"])
        del self.asked[:]; old = page(1, "mention", cursor="more"); old["notifications"][1]["indexedAt"] = "2020-01-01T00:00:00Z"
        self.answers[("GET", listing)] = old
        self.assertEqual(self.ask("bluesky", {"do": "read", "location": where})["items"], []); self.assertEqual(len(queries()), 1); del self.asked[:]   # what is long past is no new work
        self.answers[("GET", listing)] = page(1, "mention", cursor="more")
        self.ask("bluesky", {"do": "read", "location": where}); self.assertEqual(len(queries()), 5)   # an account with no end of them is read so far and no further
        made, resolve = [], ("GET", "/xrpc/com.atproto.identity.resolveHandle")
        self.answers[("POST", "/xrpc/com.atproto.repo.createRecord")] = lambda body: made.append(body) or {"uri": "at://did:plc:me/app.bsky.feed.post/3k", "cid": "c"}
        self.answers[resolve] = lambda body: {"did": "did:plc:bob"} if self.asked[-1][1].endswith("?handle=bob.example") else (400, {"error": "InvalidRequest", "message": "Unable to resolve handle"}, {})
        text = "é @bob.example, see Https://example.com/a?b=c. #open-source! #été #2030 a#b @nobody.example"
        act = lambda: self.ask("bluesky", {"do": "act", "location": where, "id": "a1", "content": {"text": text}})
        self.assertTrue(act()["done"])
        (sent,) = made; kind = "app.bsky.richtext.facet#"
        self.assertEqual([(text.encode()[one["index"]["byteStart"]:one["index"]["byteEnd"]].decode(), one["features"]) for one in sent["record"]["facets"]],
                         [("@bob.example", [{"$type": kind + "mention", "did": "did:plc:bob"}]), ("Https://example.com/a?b=c", [{"$type": kind + "link", "uri": "https://example.com/a?b=c"}]),
                          ("#open-source", [{"$type": kind + "tag", "tag": "open-source"}]), ("#été", [{"$type": kind + "tag", "tag": "été"}])])   # a name nobody has stays plain text, and a number is no tag
        self.answers[resolve] = (503, "", {})
        self.assertTrue(act()["done"]); self.assertEqual([one["features"][0]["$type"] for one in made[1]["record"]["facets"]], [kind + "link", kind + "tag", kind + "tag"])   # whose name it is could not be asked: it is sent as it was approved, the name unmarked
        text = "@bob.example and @Bob.example"; before = len(self.asked); act(); self.assertEqual(len([1 for _, path, *_ in self.asked[before:] if "resolveHandle" in path]), 1)   # each name is asked for once
        def third(body): return pages[0] if len(queries()) == 1 else (502, "", {})
        del self.asked[:]; self.answers[("GET", listing)] = third
        told = self.ask("bluesky", {"do": "read", "location": where}); self.assertEqual((len(told["items"]), told["more"]), (1, "older notifications could not be read"))   # a later page that fails loses nothing that was read


class Mail(unittest.TestCase):
    """The mail connector's own part, with stand-ins for the two servers; the connection itself is the mail library's."""
    def setUp(self):
        import importlib.util, os
        sys.path.insert(0, str(connectors.NETWORK)); self.addCleanup(sys.path.remove, str(connectors.NETWORK))
        spec = importlib.util.spec_from_file_location("nyx_mail", connectors.NETWORK / "mail.py"); self.mail = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.mail)
        patch = unittest.mock.patch.dict(os.environ, {"NYX_SECRET": "support@example.com:the-password"}); patch.start(); self.addCleanup(patch.stop)
    def test_each_letter_is_one_item_and_the_mailbox_is_left_as_it_is(self):
        letter = b"From: A Customer <customer@example.com>\r\nSubject: It will not start\r\nMessage-ID: <m1@example.com>\r\nDate: Tue, 1 Jan 2030 10:00:00 +0000\r\nContent-Type: text/html\r\n\r\n<p>It <b>crashes</b>.</p>"
        broken = b"From: someone@example.com\r\nSubject: odd\r\nMessage-ID: <m2@example.com>\r\nContent-Type: text/plain; charset=x-nobody-knows\r\nContent-Transfer-Encoding: base64\r\n\r\n!!not base64!!"
        did, large = [], False
        class Box:
            def __init__(self, host, port): did.append(("connect", host, port))
            def login(self, account, password): did.append(("login", account, password))
            def select(self, mailbox, readonly): did.append(("select", mailbox, readonly))
            def search(self, charset, *criteria): did.append(("search", criteria[0])); return "OK", [b"4 9"]
            def fetch(self, number, what):
                did.append(("fetch", number, what))
                if what == "(RFC822.SIZE)": return "OK", [number + (b" (RFC822.SIZE 20000000)" if number == b"9" and large else b" (RFC822.SIZE 300)")]
                return "OK", [(b"", letter if what == "(BODY.PEEK[])" or number == b"9" else broken)]
            def logout(self): did.append(("logout",))
        first, second = self.mail.read({"location": "imaps://imap.example.com/Support"}, Box)["items"]
        self.assertEqual(first["text"], "letter <m1@example.com> from A Customer <customer@example.com>\nsubject: It will not start\n\nIt crashes."); self.assertEqual(first["id"], second["id"])
        self.assertEqual(did[:4], [("connect", "imap.example.com", 993), ("login", "support@example.com", "the-password"), ("select", "Support", True), ("search", "SINCE")])
        self.assertEqual((did[4:6], did[-1]), ([("fetch", b"4", "(RFC822.SIZE)"), ("fetch", b"4", "(BODY.PEEK[])")], ("logout",)))   # read without marking anything as read
        large = True; del did[:]
        _, big = self.mail.read({"location": "imaps://imap.example.com/Support"}, Box)["items"]
        self.assertIn(("fetch", b"9", "(BODY.PEEK[HEADER])"), did); self.assertNotIn(("fetch", b"9", "(BODY.PEEK[])"), did); self.assertIn("a letter of 20000000 bytes; only its head was read", big["text"])
        odd = self.mail.letter(broken); self.assertIn("letter <m2@example.com> from someone@example.com\nsubject: odd", odd["text"])   # a letter nobody can decode is still one item, and the others are read
    def test_a_reply_is_one_letter_to_one_address_from_the_account(self):
        sent = []
        class Post:
            def __init__(self, host, port): sent.append((host, port))
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def login(self, account, password): sent.append((account, password))
            def send_message(self, one): sent.append(one)
        content = {"to": "customer@example.com", "subject": "Re: It will\nnot start", "text": "Thank you. A fix is out.", "reply_to": "<m1@example.com>", "disclosure": "Drafted with AI, approved by a person."}
        done = self.mail.act({"location": "smtps://smtp.example.com", "id": "action-1", "content": content}, Post)
        self.assertEqual(done, {"done": True, "ref": "mail:action-1", "undo": None})
        where, signed, one = sent
        self.assertEqual((where, signed), (("smtp.example.com", 465), ("support@example.com", "the-password")))
        self.assertEqual((one["From"], one["To"], one["Subject"], one["In-Reply-To"]), ("support@example.com", "customer@example.com", "Re: It will not start", "<m1@example.com>"))
        self.assertLess(abs(email.utils.parsedate_to_datetime(one["Date"]).timestamp() - time.time()), 60)
        self.assertEqual(one.get_content().strip(), "Thank you. A fix is out.\n\nDrafted with AI, approved by a person.")
        for to in ("customer@example.com, another@example.com", "customer@example.com\nBcc: another@example.com", "nobody"):
            with self.assertRaises(self.mail.common.Unfit): self.mail.act({"location": "smtps://smtp.example.com", "id": "a", "content": {**content, "to": to}}, Post)
        self.assertEqual(len(sent), 3)   # nothing more was sent
        self.assertEqual((self.mail.find({}), self.mail.undo({})), ({}, {"done": False}))   # a letter is not asked after, and stays out
    def test_a_mailbox_says_who_signs_in_at_either_server_and_reads_or_sends_nothing(self):
        did = []
        class Box:
            def __init__(self, host, port): did.append(("imap", host, port))
            def login(self, account, password): did.append(("login", account, password))
            def logout(self): did.append("logout")
        class Post:
            def __init__(self, host, port): did.append(("smtp", host, port))
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def login(self, account, password): did.append(("login", account, password))
        self.assertEqual(self.mail.check({"location": "imaps://imap.example.com/Support"}, Box, Post), {"as": "support@example.com"})
        self.assertEqual(self.mail.check({"location": "smtps://smtp.example.com"}, Box, Post), {"as": "support@example.com"})
        self.assertEqual(did, [("imap", "imap.example.com", 993), ("login", "support@example.com", "the-password"), "logout", ("smtp", "smtp.example.com", 465), ("login", "support@example.com", "the-password")])


class Mcp(unittest.TestCase):
    """A stand-in for a server that speaks the Model Context Protocol over HTTP, answering plainly or as a stream of events."""
    def setUp(self):
        self.asked, self.stream, self.result = [], False, {"content": [{"type": "text", "text": "one line"}]}
        self.tools = [{"name": "create", "inputSchema": {"type": "object", "properties": {"title": {}, "body": {}, "project": {}}, "required": ["title"]}}]
        self.status, self.listing = 200, 200   # of the answers to tools/call and to tools/list
        test = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_DELETE(self): test.asked.append(("DELETE", None, self.headers)); self.send_response(200); self.send_header("Content-Length", "0"); self.end_headers()
            def do_POST(self):
                message = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
                test.asked.append((message.get("method"), message, self.headers))
                if "id" not in message:
                    self.send_response(202); self.send_header("Content-Length", "0"); self.end_headers(); return
                result = {"protocolVersion": "2025-03-26", "capabilities": {"tools": {}}, "serverInfo": {"name": "stand-in", "version": "1"}} if message["method"] == "initialize" else {"tools": test.tools} if message["method"] == "tools/list" else test.result
                answer = json.dumps({"jsonrpc": "2.0", "id": message["id"], **({"error": result["error"]} if "error" in result else {"result": result})})
                data = (f"event: message\ndata: {json.dumps({'jsonrpc': '2.0', 'method': 'notifications/progress'})}\n\nevent: message\ndata: {answer}\n\n" if test.stream else answer).encode()
                self.send_response({"tools/call": test.status, "tools/list": test.listing}.get(message["method"], 200)); self.send_header("Content-Type", "text/event-stream" if test.stream else "application/json"); self.send_header("Content-Length", str(len(data)))
                if message["method"] == "initialize": self.send_header("Mcp-Session-Id", "session-1")
                self.end_headers(); self.wfile.write(data)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.where = f"http://127.0.0.1:{self.server.server_address[1]}/mcp"
    def read(self, fails=False, **more):
        out = subprocess.run([sys.executable, str(connectors.NETWORK / "mcp.py")], input=json.dumps({"do": "read", "location": self.where, "tool": "list_errors", **more}), capture_output=True, text=True, env={"PATH": "/usr/bin", "NYX_SECRET": "the-key"})
        self.assertEqual(out.returncode != 0, fails, out.stderr)
        return out.stderr if fails else json.loads(out.stdout)["items"]
    def ask(self, do, **more):
        out = subprocess.run([sys.executable, str(connectors.NETWORK / "mcp.py")], input=json.dumps({"do": do, "location": self.where, "tool": "create", "id": "a", **more}), capture_output=True, text=True, env={"PATH": "/usr/bin", "NYX_SECRET": "the-key"})
        return out.returncode, out.stdout, out.stderr
    def answer(self, do, **more):
        code, out, err = self.ask(do, **more)
        self.assertEqual(code, 0, err)
        return json.loads(out)
    def methods(self): return [method for method, _, _ in self.asked]

    def test_one_tool_is_called_and_each_text_it_answers_with_is_an_item(self):
        (one,) = self.read(arguments={"project": "example", "limit": 5})
        self.assertEqual(one["text"], "one line")
        self.assertEqual([method for method, _, _ in self.asked], ["initialize", "notifications/initialized", "tools/call", "DELETE"])
        self.assertEqual(self.asked[2][1]["params"], {"name": "list_errors", "arguments": {"project": "example", "limit": 5}})
        headers = self.asked[2][2]; self.assertEqual((headers["Authorization"], headers["Mcp-Session-Id"], headers["MCP-Protocol-Version"]), ("Bearer the-key", "session-1", "2025-03-26"))   # the session and the version the server named
        self.assertNotIn("Mcp-Session-Id", self.asked[0][2]); self.assertIn("text/event-stream", self.asked[0][2]["Accept"])
        self.result = {"content": [{"type": "text", "text": json.dumps([{"id": 7, "message": "it crashed"}, {"id": 8, "message": "again"}, "a plain one"])}, {"type": "image", "data": "…"}]}
        first, second, third = self.read()
        self.assertTrue(first["id"].startswith("7@")); self.assertEqual((json.loads(first["text"]), third["text"]), ({"id": 7, "message": "it crashed"}, "a plain one"))   # a list is an item for each entry
        self.result = {"content": [{"type": "text", "text": json.dumps([{"id": 7, "message": "it crashed twice"}])}]}
        self.assertNotEqual(self.read()[0]["id"], first["id"])   # an entry whose words changed is new
        self.stream = True; self.assertEqual(self.read()[0]["text"], json.dumps({"id": 7, "message": "it crashed twice"}, sort_keys=True))   # the same, answered as a stream of events
    def test_an_error_is_no_answer(self):
        self.result = {"content": [{"type": "text", "text": "no such project"}], "isError": True}
        self.assertIn("answered with an error", self.read(fails=True))
        self.result = {"error": {"code": -32602, "message": "Unknown tool"}}; self.read(fails=True)
    def test_check_says_what_the_tool_takes_and_calls_none(self):
        self.assertEqual(self.answer("check"), {"there": True, "takes": ["title", "body", "project"], "needs": ["title"], "others": False})
        self.tools = []; self.assertEqual(self.answer("check"), {"there": False})
        self.assertIn("tools/list", self.methods()); self.assertNotIn("tools/call", self.methods())
    def test_an_effect_is_one_call_with_its_content_and_what_the_settings_fix(self):
        for self.stream in (False, True):
            self.asked.clear()
            done = self.answer("act", content={"title": "t"}, arguments={"project": "p"})
            self.assertIs(done["done"], True); self.assertTrue(done["ref"].endswith("#create")); self.assertNotIn("undo", done)
            self.assertEqual(self.methods(), ["initialize", "notifications/initialized", "tools/list", "tools/call", "DELETE"])
            self.assertEqual(self.asked[3][1]["params"], {"name": "create", "arguments": {"title": "t", "project": "p"}})
    def test_a_content_cant_give_an_argument_the_settings_fix(self):
        refused = self.answer("act", content={"title": "t", "project": "mine"}, arguments={"project": "p"})
        self.assertIs(refused["done"], False); self.assertIn("the settings fix", refused["why"]); self.assertEqual(self.asked, [])
    def test_an_effect_without_an_argument_the_tool_needs_is_not_sent(self):
        refused = self.answer("act", content={"body": "b"})
        self.assertIs(refused["done"], False); self.assertIn("title", refused["why"]); self.assertNotIn("later", refused); self.assertNotIn("tools/call", self.methods())
    def test_an_effect_with_an_argument_the_tool_doesnt_know_is_not_sent(self):
        refused = self.answer("act", content={"title": "t", "colour": "red"})
        self.assertIs(refused["done"], False); self.assertIn("colour", refused["why"]); self.assertNotIn("later", refused); self.assertNotIn("tools/call", self.methods())
    def test_without_the_tool_an_effect_may_be_taken_later(self):
        self.tools = []
        refused = self.answer("act", content={"title": "t"})
        self.assertEqual((refused["done"], refused["later"]), (False, True)); self.assertNotIn("tools/call", self.methods())
    def test_a_tool_whose_arguments_cant_be_read_is_not_called(self):
        self.tools = [{"name": "create", "inputSchema": "a title"}]
        refused = self.answer("act", content={"title": "t"})
        self.assertIs(refused["done"], False); self.assertIn("doesn't say which arguments", refused["why"]); self.assertNotIn("tools/call", self.methods())
    def test_a_tool_that_says_it_takes_others_is_given_them_and_one_that_cant_be_judged_is_not_called(self):
        schema = self.tools[0]["inputSchema"]
        for more in (True, {"type": "string"}): schema["additionalProperties"] = more; self.assertIs(self.answer("act", content={"title": "t", "colour": "red"})["done"], True)
        self.assertIs(self.answer("check")["others"], True); self.asked.clear()
        self.tools[0]["inputSchema"] = {"$ref": "#/$defs/Input"}
        self.assertIn("doesn't say which arguments", self.answer("act", content={"title": "t"})["why"]); self.assertNotIn("tools/call", self.methods())
    def test_a_session_the_server_let_go_before_the_call_may_be_tried_later(self):
        self.listing = 404
        refused = self.answer("act", content={"title": "t"}); self.assertEqual((refused["done"], refused["later"]), (False, True)); self.assertNotIn("tools/call", self.methods())
    def test_every_failure_of_the_call_is_unknown_and_it_is_not_sent_again(self):
        fine = self.result
        for self.result, self.status in (({**fine, "isError": True}, 200), ({"error": {"code": -32603, "message": "internal"}}, 200), ({"error": {"code": -32602, "message": "the output did not fit"}}, 200), ({"error": {"code": -32602, "message": "x"}}, 400), (fine, 500), (fine, 401)):
            with self.subTest(result=self.result, status=self.status):
                self.asked.clear()
                code, out, _ = self.ask("act", content={"title": "t"})
                self.assertNotEqual(code, 0); self.assertEqual(out, ""); self.assertEqual(self.methods().count("tools/call"), 1)
    def test_a_server_that_cant_be_reached_was_sent_nothing(self):
        self.server.shutdown(); self.server.server_close()
        refused = self.answer("act", content={"title": "t"})
        self.assertEqual((refused["done"], refused["later"]), (False, True))
    def test_an_effect_cant_be_looked_up_or_undone(self):
        for do in ("find", "undo"):
            code, out, err = self.ask(do, content={"title": "t"})
            self.assertNotEqual(code, 0); self.assertEqual(out, ""); self.assertIn(f"doesn't {do}", err)
        self.assertEqual(self.asked, [])


class Figures(unittest.TestCase):
    def test_what_a_connector_tells_of_an_effect_is_taken_as_numbers_or_not_at_all(self):
        where, output = type("Where", (), {"home": None, "app": "example", "files": {}})(), {"connector": "mastodon", "location": "https://social.example/@me"}
        def told(answer):
            with unittest.mock.patch.object(connectors, "call", lambda *args: answer if not isinstance(answer, Exception) else (_ for _ in ()).throw(answer)): return connectors.figures(where, output, [{"status": "1"}, {"status": "2"}])
        self.assertEqual(told({"figures": [{"replies": 3}, None]}), [{"replies": 3}, None])
        for odd in ({"replies": "3"}, {"replies": True}, {"replies": -1}, {"Follow me": 3}, {}, {str(n) * 2: n for n in range(9)}, "3 replies", {"replies": 3.5}):
            self.assertEqual(told({"figures": [odd, {"likes": 1}]}), [None, {"likes": 1}], odd)   # words never come in as figures
        self.assertEqual(told({"figures": [{"replies": 3}]}), [None, None])                # an answer for fewer than were asked after says nothing of any
        self.assertEqual(told({}), [None, None]); self.assertEqual(told(connectors.NotReady("no key")), [None, None]); self.assertEqual(told(ValueError()), [None, None])
        self.assertEqual(connectors.figures(where, {"connector": "file", "location": "out.jsonl"}, [{"id": "a"}]), [None])   # a file on this computer has no figures


class Shipped(unittest.TestCase):
    def test_every_connector_nyx_names_is_a_program_it_has(self):
        for name in (*nyx.SOURCE_CONNECTORS, *nyx.OUTPUT_CONNECTORS):
            self.assertTrue(name in (*nyx.LOCAL, nyx.BY_HAND) or (connectors.NETWORK / f"{name}.py").is_file(), name)
    @unittest.skipUnless(seal.available(), "this computer can't seal a program")
    def test_it_is_run_sealed_with_what_it_shares_and_reaches_no_host_but_its_own(self):
        with tempfile.TemporaryDirectory() as tmp:
            where = type("Where", (), {"home": None, "app": "example", "files": {}})()
            with self.assertRaises(connectors.Ended) as failed: connectors.call(where, {"connector": "feed", "location": "https://feed.example.com/rss"}, {"do": "act"})
            self.assertIn("this connector doesn't act", str(failed.exception))   # the program and what it shares were both there, sealed
            self.assertEqual(connectors.not_ready(where, {"connector": "feed", "location": "https://feed.example.com/rss"}), "")
            self.assertIn("not built", connectors.not_ready(where, {"connector": "elsewhere", "location": "https://example.com"}))


if __name__ == "__main__":
    unittest.main()
