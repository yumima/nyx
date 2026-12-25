# SPDX-License-Identifier: AGPL-3.0-only
"""The connector for Reddit, asked as Nyx asks it, against a stand-in for Reddit's API and for the host its sign-in is asked at."""
import base64, http.server, json, pathlib, subprocess, sys, threading, time, tomllib, unittest, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, nyx
from test_path import APP

KEY = "client-id:client-secret:refresh-token"
TOKEN, ME, SUBMIT, COMMENT, INFO = ("POST", "/api/v1/access_token"), ("GET", "/api/v1/me"), ("POST", "/api/submit"), ("POST", "/api/comment"), ("GET", "/api/info")
LINE = "Drafted with AI, approved by a person."
CONTENT = {"subreddit": "apps", "title": "Version 2", "text": "It is out.", "disclosure": LINE}


def listing(*things):
    return {"kind": "Listing", "data": {"children": [{"kind": one["name"][:2], "data": one} for one in things]}}


def thread(name="t3_d", **more):
    return {"name": name, "author": "me", "subreddit": "apps", "title": "Version 2", "selftext": f"It is out.\n\n{LINE}", "created_utc": time.time(), "permalink": f"/r/apps/comments/{name[3:]}/x/", "score": 5, "num_comments": 2, **more}


class Reddit(unittest.TestCase):
    """`answers` says what each path answers, `asked` keeps what was asked, each body read as the form it is."""
    def setUp(self):
        self.asked = []
        self.answers = {TOKEN: {"access_token": "the-token"}, ME: {"name": "me", "total_karma": -3, "link_karma": 4}}
        test = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def serve(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
                test.asked.append((self.command, self.path, dict(urllib.parse.parse_qsl(body)), dict(self.headers)))
                answer = test.answers.get((self.command, self.path.split("?")[0]), (404, {}))
                status, data = answer if isinstance(answer, tuple) else (200, answer)
                data = json.dumps(data).encode()
                self.send_response(status); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
            do_GET = do_POST = serve
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.root = f"http://127.0.0.1:{self.server.server_address[1]}"
    def ask(self, do, at="/user/me", key=KEY, fails=False, **more):
        request = {"do": do, **more, "location": self.root + at, "further": self.root, "version": "v1.2.3"}
        out = subprocess.run([sys.executable, str(connectors.NETWORK / "reddit.py")], input=json.dumps(request), capture_output=True, text=True, env={"PATH": "/usr/bin", "NYX_SECRET": key})
        for secret in ("client-secret", "refresh-token", "the-token"): self.assertNotIn(secret, out.stdout + out.stderr)
        if fails:
            self.assertNotEqual(out.returncode, 0); self.assertEqual(out.stdout, ""); return out.stderr
        self.assertEqual(out.returncode, 0, out.stderr); return json.loads(out.stdout)
    def paths(self): return [(method, path.split("?")[0]) for method, path, *_ in self.asked]
    def query(self, path):
        """What the one request to this path asked with."""
        (one,) = [asked for _, asked, *_ in self.asked if asked.split("?")[0] == path]
        return dict(urllib.parse.parse_qsl(one.partition("?")[2]))

    def test_check_signs_in_with_the_key_and_says_who_it_is(self):
        self.assertEqual(self.ask("check"), {"as": "me"})
        self.assertEqual(self.paths(), [TOKEN, ME])
        (_, _, form, first), (_, _, _, second) = self.asked
        self.assertEqual(first["Authorization"], "Basic " + base64.b64encode(b"client-id:client-secret").decode())
        self.assertEqual(form, {"grant_type": "refresh_token", "refresh_token": "refresh-token"}); self.assertEqual(first["Content-Type"], "application/x-www-form-urlencoded")
        self.assertEqual(second["Authorization"], "Bearer the-token")
        self.assertEqual([one["User-Agent"] for one in (first, second)], ["python:nyx-connector:v1.2.3"] * 2)
    def test_new_answers_are_items_and_nothing_is_marked_as_read(self):
        comment = lambda name, ago=60: {"name": name, "author": "sam", "subreddit": "apps", "link_title": "Version 2", "body": "is it free?", "context": "/r/apps/comments/d/x/a/", "created_utc": time.time() - ago}
        self.answers[("GET", "/message/inbox")] = listing(comment("t1_a"), comment("t4_b"), comment("t1_c", 15 * 86400))
        told = self.ask("read")
        (one,) = told["items"]; self.assertNotIn("more", told)
        self.assertEqual(one["id"], "t1_a"); self.assertTrue(one["text"].startswith("post t1_a by sam in r/apps, "), one["text"]); self.assertIn("is it free?", one["text"])
        self.assertEqual(self.query("/message/inbox")["mark"], "false")
        self.assertEqual([one for one in self.paths() if one[0] == "POST"], [TOKEN])
    def test_a_search_gives_each_thread_with_the_subreddits_rules_before_it(self):
        self.answers[("GET", "/r/apps/search")] = listing(thread("t3_a", author="sam", title="How do you back up?", selftext="I lost a disk."))
        self.answers[("GET", "/r/apps/about/rules")] = {"rules": [{"short_name": "Be kind", "description": "No\n\ninsults."}, {"short_name": "No ads", "description": ""}]}
        (one,) = self.ask("read", at="/r/apps/search?q=back%20up")["items"]
        asked = self.query("/r/apps/search"); self.assertEqual((asked["q"], asked["restrict_sr"], asked["sort"]), ("back up", "1", "new"))
        self.assertIn("\n\nrules of r/apps:\nBe kind: No insults.\nNo ads\n\nHow do you back up?\n\nI lost a disk.", one["text"])
    def test_the_figures_are_one_item_a_day_and_may_be_below_0(self):
        self.answers[("GET", "/user/me/submitted")] = listing(thread(score=-1, num_comments=2))
        today = lambda: time.strftime("figures@%Y-%m-%d", time.gmtime())
        before = today(); (one,) = self.ask("read", at="/user/me/figures")["items"]
        self.assertIn(one["id"], (before, today()))
        self.assertIn("-3 karma", one["text"]); self.assertIn("-1 score, 2 comments", one["text"])
    def test_a_post_and_a_reply_are_sent_as_approved(self):
        self.answers[SUBMIT] = {"json": {"errors": [], "data": {"name": "t3_d", "id": "d"}}}
        made = self.ask("act", id="a", content=CONTENT)
        self.assertEqual(made, {"done": True, "ref": "https://www.reddit.com/comments/d", "undo": {"name": "t3_d"}})
        method, path, form, headers = self.asked[-1]
        self.assertEqual((method, path), SUBMIT); self.assertEqual(headers["Authorization"], "Bearer the-token")
        self.assertEqual({name: form[name] for name in ("sr", "title", "kind", "text")}, {"sr": "apps", "title": "Version 2", "kind": "self", "text": f"It is out.\n\n{LINE}"})
        self.answers[COMMENT] = {"json": {"errors": [], "data": {"things": [{"kind": "t1", "data": {"name": "t1_e", "permalink": "/r/apps/comments/d/x/e/"}}]}}}
        made = self.ask("act", id="a", content={"reply_to": "t1_a", "text": "Yes, it is."})
        self.assertEqual(made, {"done": True, "ref": "https://www.reddit.com/r/apps/comments/d/x/e/", "undo": {"name": "t1_e"}})
        method, path, form, _ = self.asked[-1]
        self.assertEqual((method, path), COMMENT); self.assertEqual((form["thing_id"], form["text"]), ("t1_a", "Yes, it is."))
    def test_what_cant_be_sent_as_it_is_is_refused_before_anything_is_asked(self):
        link = {"subreddit": "apps", "title": "t", "link": "https://example.com/a"}
        for what, content, why in (("no subreddit", {"title": "t", "text": "x"}, "names its subreddit"),
                                   ("no title", {"subreddit": "apps", "text": "x"}, "has a title"),
                                   ("a long title", {"subreddit": "apps", "title": "t" * 301, "text": "x"}, "at most 300"),
                                   ("text and link", {**link, "text": "x"}, "not both"),
                                   ("a link with a disclosure line", {**link, "disclosure": LINE}, "no room for the disclosure line"),
                                   ("a reply to no name", {"reply_to": "https://example.com/a", "text": "x"}, "reply_to is the name"),
                                   ("a long reply", {"reply_to": "t1_a", "text": "x" * 10_001}, "at most 10000")):
            with self.subTest(what):
                told = self.ask("act", id="a", content=content)
                self.assertIs(told["done"], False); self.assertIn(why, told["why"]); self.assertNotIn("later", told); self.assertEqual(self.asked, [])
    def test_a_limit_or_a_refused_sign_in_may_pass(self):
        for answer in ((429, {}), {"json": {"errors": [["RATELIMIT", "you are doing that too much", "ratelimit"]]}}):
            with self.subTest(submit=answer):
                self.answers[SUBMIT] = answer
                told = self.ask("act", id="a", content=CONTENT); self.assertEqual((told["done"], told.get("later")), (False, True))
        self.asked.clear()
        for status in (400, 401, 429, 500):
            with self.subTest(token=status):
                self.answers[TOKEN] = (status, {"error": "invalid_grant"})
                told = self.ask("act", id="a", content=CONTENT); self.assertEqual((told["done"], told.get("later")), (False, True)); self.assertIn(str(status), told["why"])
        self.assertEqual(self.paths(), [TOKEN] * 4)   # nothing was sent in any of them
    def test_a_refusal_of_the_post_itself_is_final(self):
        self.answers[SUBMIT] = {"json": {"errors": [["SUBREDDIT_NOEXIST", "that subreddit doesn't exist", "sr"]]}}
        self.assertEqual(self.ask("act", id="a", content=CONTENT), {"done": False, "why": "the network refused it: SUBREDDIT_NOEXIST"})
    def test_an_answer_that_doesnt_tell_leaves_the_effect_unknown(self):
        for answer in ((500, {}), {"json": {"errors": [], "data": {}}}):
            with self.subTest(answer): self.answers[SUBMIT] = answer; self.ask("act", id="a", content=CONTENT, fails=True); self.assertEqual(self.paths()[-1], SUBMIT)
    def test_a_post_is_found_again_by_its_place_title_and_words(self):
        self.answers[("GET", "/user/me/submitted")] = listing(thread(subreddit="Apps"))
        since = time.time() - 10
        self.assertEqual(self.ask("find", id="a", content=CONTENT, since=since), {"found": True, "ref": "https://www.reddit.com/r/apps/comments/d/x/", "undo": {"name": "t3_d"}})
        self.assertEqual(self.ask("find", id="a", content={**CONTENT, "title": "Version 3"}, since=since), {"found": False})
        self.assertEqual(self.ask("find", id="a", content=CONTENT), {})   # without the time it was started, nothing is said
    def test_undone_is_said_only_when_the_post_is_gone(self):
        self.answers[("POST", "/api/del")] = {}
        for author, done in (("[deleted]", True), ("me", False)):
            with self.subTest(author):
                self.answers[INFO] = listing(thread(author=author))
                self.assertEqual(self.ask("undo", undo={"name": "t3_d"}), {"done": done})
                self.assertEqual([form for method, path, form, _ in self.asked if path == "/api/del"][-1], {"id": "t3_d"})
    def test_each_effects_figures_are_numbers_or_not_known(self):
        self.answers[INFO] = listing(thread())
        self.assertEqual(self.ask("figures", of=[{"name": "t3_d"}, {"name": "t3_gone"}]), {"figures": [{"score": 5, "comments": 2}, None]})
        self.assertEqual(self.query("/api/info")["id"], "t3_d,t3_gone")
    def test_the_rules_are_those_of_the_place_an_effect_goes_to(self):
        for place in ("apps", "other"): self.answers[("GET", f"/r/{place}/about/rules")] = {"rules": [{"short_name": f"Rule of {place}", "description": "Be kind."}]}
        self.answers[INFO] = listing(thread("t1_a", subreddit="other"))
        self.assertEqual(self.ask("rules", content=CONTENT), {"of": "r/apps", "rules": ["Rule of apps: Be kind."]})
        self.assertEqual(self.ask("rules", content={"reply_to": "t1_a", "text": "x"}), {"of": "r/other", "rules": ["Rule of other: Be kind."]})
        self.asked.clear()
        self.assertEqual(self.ask("rules", content={**CONTENT, "subreddit": "u_me"}), {"of": "r/u_me", "rules": []})
        self.assertFalse([path for _, path in self.paths() if path.endswith("/about/rules")])
    def test_another_location_and_a_key_without_its_parts_end_with_an_error(self):
        for at in ("/r/apps/new", "/r/apps/search", "/"):
            with self.subTest(at): self.assertIn("neither an account nor a search", self.ask("read", at=at, fails=True))
        for key in ("client-id:client-secret", "refresh-token", "client-id::refresh-token"):
            with self.subTest(key): self.assertIn("the key is <client id>", self.ask("read", key=key, fails=True))
        self.assertEqual(self.asked, [])
        self.answers[("GET", "/message/inbox")] = (403, {}); self.ask("read", fails=True); self.assertEqual(self.paths()[-1], ("GET", "/message/inbox"))   # a failure after the sign-in shows neither the key nor the token: `ask` looks
    def test_settings_can_name_it_as_a_source_at_reddits_own_host_alone(self):
        found = lambda host: " ".join(nyx.shape(tomllib.loads(APP + f'[sources.reddit]\nconnector = "reddit"\nlocation = "https://{host}/user/me"\n')))
        self.assertIn("https://oauth.reddit.com/", found("evil.example")); self.assertIn("https://oauth.reddit.com/", found("oauth.reddit.com.evil.example"))
        self.assertEqual(found("oauth.reddit.com"), "")
        self.assertIn("reddit", connectors.CHECKS)


if __name__ == "__main__":
    unittest.main()
