# SPDX-License-Identifier: AGPL-3.0-only
"""The code host: Nyx pushes its own branch and opens one pull request, only where a review is required, and never merges."""
import http.server, json, pathlib, shutil, subprocess, sys, threading, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, nyx, run, service
import test_flow
from test_flow import analyst, coder


class Host:
    """A code host in miniature: it answers the few requests Nyx makes, and keeps what was asked."""
    def __init__(self):
        self.lost = False; self.asked, self.pulls, self.said, self.review, self.broken, self.bypass, self.refuse = [], [], [], True, False, "never", 0
        host = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def answer(self, status, body):
                data = json.dumps(body).encode(); self.send_response(status); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
            def handle_one(self, method):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"null")
                host.asked.append((method, self.path, body, self.headers.get("Authorization")))
                if host.broken and method == "POST": return self.answer(500, {"message": "down"})
                if "/rules/branches/" in self.path: return self.answer(200, [{"type": "pull_request", "ruleset_id": 7, "parameters": {"required_approving_review_count": 1}}] if host.review else [])
                if self.path.endswith("/rulesets/7"): return self.answer(200, {"enforcement": "active", "current_user_can_bypass": host.bypass})
                if self.path.endswith("/protection"): return self.answer(404, {"message": "Branch not protected" if host.review is not None else "Not Found"})
                if host.refuse and method == "POST": return self.answer(host.refuse, {"message": "Resource not accessible"})
                if method == "GET" and "/pulls?" in self.path: return self.answer(200, [{**one, "head": {"ref": one["head"], "sha": one.get("sha")}} for one in host.pulls if one["head"] in self.path.replace("%3A", ":").replace("%2F", "/") and ("&base=" not in self.path or self.path.endswith(f"&base={one['base']}"))])
                if method == "POST" and self.path.endswith("/comments"): host.said.append(body["body"]); return self.answer(500 if host.lost else 201, {})
                if method == "GET" and "/issues/" in self.path and "/comments?" in self.path: return self.answer(200, [{"body": one} for one in host.said])
                if method == "POST" and self.path.endswith("/pulls"):
                    host.pulls.append({"number": len(host.pulls) + 1, "html_url": f"https://code.example/owner/example/pull/{len(host.pulls) + 1}", "state": "open", "merged_at": None, "head": body["head"], **body})
                    return self.answer(201, host.pulls[-1])
                if method == "PATCH": host.pulls[int(self.path.rsplit("/", 1)[1]) - 1].update(body); return self.answer(200, {})
                if method == "DELETE": return self.answer(204, None)
                self.answer(404, {})
            do_GET = lambda self: self.handle_one("GET"); do_POST = lambda self: self.handle_one("POST")
            do_PATCH = lambda self: self.handle_one("PATCH"); do_DELETE = lambda self: self.handle_one("DELETE")
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
    def made(self, method): return [one for one in self.asked if one[0] == method]


Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in {**vars(test_flow.Fixture), **vars(test_flow.Flow)}.items() if not name.startswith("test_")})


class CodeHost(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.host = Host(); self.addCleanup(self.host.server.shutdown); self.addCleanup(self.host.server.server_close)
        self.bare = self.root / "host/owner/example.git"; subprocess.run(["git", "init", "-q", "--bare", str(self.bare)], check=True)
        self.settings("[jobs.finder]", f'[secrets]\nhost_token = "the code host\'s token"\n[code_host]\nconnector = "github"\nsecret = "host_token"\n[jobs.finder]')
        self.grant(); self.token = "t0ken"
        kept = codehost.keys.get; codehost.keys.get = lambda home, app, name: self.token; self.addCleanup(setattr, codehost.keys, "get", kept)
    def grant(self, text='proposals = "open"\n', api=None): (self.home.config / "host.toml").write_text(test_flow.HOST + text + f'web = "file://{self.root}/host"\napi = "{api or self.host.url}"\n')
    def there(self): return subprocess.run(["git", "-C", str(self.bare), "branch", "--format=%(refname:short)"], capture_output=True, text=True).stdout.split()
    def proposal(self):
        self.flow(coder); (item,) = service.inbox(self.home)
        return item

    @unittest.skipUnless(shutil.which("openssl"), "openssl is not installed")
    def test_an_app_makes_a_token_for_the_one_repository_and_its_private_key_goes_nowhere(self):
        import base64, tempfile
        pem = subprocess.run(["openssl", "genrsa", "2048"], capture_output=True, text=True, check=True).stdout
        head, body, mark = codehost.signed(4242, pem).split(".")
        unpacked = lambda part: base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
        self.assertEqual((json.loads(unpacked(head)), json.loads(unpacked(body))["iss"]), ({"alg": "RS256", "typ": "JWT"}, "4242"))
        with tempfile.TemporaryDirectory() as tmp:   # the statement was really signed with that key
            (pathlib.Path(tmp) / "key").write_text(pem); (pathlib.Path(tmp) / "mark").write_bytes(unpacked(mark))
            subprocess.run(["openssl", "rsa", "-in", "key", "-pubout", "-out", "pub"], cwd=tmp, capture_output=True, check=True)
            self.assertEqual(subprocess.run(["openssl", "dgst", "-sha256", "-verify", "pub", "-signature", "mark"], cwd=tmp, input=f"{head}.{body}".encode(), capture_output=True).returncode, 0)
        self.assertEqual(codehost.signed(4242, "not a key"), "")
        asked, answers = [], [(200, {"id": 77}), (201, {"token": "made-for-an-hour"})]
        def ask(table, token, method, path, body=None): asked.append((token, method, path, body)); return answers.pop(0) if answers else (404, None)
        config = {"name": "example", "repo": "owner/example", "code_host": {"connector": "github", "secret": "host_token", "app": 4242}}
        self.token = pem; codehost.MINTED.clear(); self.addCleanup(codehost.MINTED.clear)
        with unittest.mock.patch.object(codehost, "ask", ask):
            self.assertEqual(codehost.token_of(self.home, config), "made-for-an-hour"); self.assertEqual(codehost.token_of(self.home, config), "made-for-an-hour")
            self.assertEqual([(method, path) for _, method, path, _ in asked], [("GET", "/repos/owner/example/installation"), ("POST", "/app/installations/77/access_tokens")])   # made once, used again
            self.assertEqual(asked[1][3], {"repositories": ["example"], "permissions": {"contents": "write", "pull_requests": "write", "issues": "write", "metadata": "read"}})
            self.assertNotIn(pem[:60], json.dumps(asked)); self.assertEqual(asked[0][0].count("."), 2)        # the code host is shown the signed statement, never the key
            codehost.MINTED.clear(); self.assertEqual(codehost.token_of(self.home, config), "")                 # a code host that makes none: nothing to sign in with, and nothing is opened
            self.assertIn("the App is not installed on owner/example", codehost.UNMADE[("owner/example", 4242)])
        self.assertEqual(codehost.signed(4242, "k" * 200_000), "")                                              # no key is that long: refused before a pipe could fill and wait
        self.settings('connector = "github"\nsecret = "host_token"', 'connector = "github"\nsecret = "host_token"\napp = 4242'); self.token = "not a key"
        item = self.proposal(); self.assertIn("the App's token could not be made: the key kept for it is no private key openssl can sign with", item["reason"]); self.assertEqual(self.there(), [])
        self.token = ""; run.cycle(self.home, {"plain": analyst, "coder": coder}); self.assertIn("is not kept on this computer", service.item(self.home, item["id"])["reason"])
        problems = lambda table: " ".join(codehost.problems({"repo": "owner/example", "secrets": {"host_token": "x"}, "code_host": {"connector": "github", **table}}))
        self.assertEqual(problems({"secret": "host_token", "app": 4242}), "")
        for wrong in ({"app": 4242}, {"secret": "host_token", "app": "4242"}, {"secret": "host_token", "app": 0}): self.assertIn("code_host.app is the number of a GitHub App", problems(wrong))
    def test_what_is_opened_says_who_has_it_merged(self):
        with unittest.mock.patch.object(codehost, "merges", return_value=True): self.proposal()
        ((_, _, body, _),) = self.host.made("POST"); self.assertIn("It is merged once its owner, or the chief they named, says yes", body["body"]); self.assertNotIn("Nyx does not merge", body["body"])
    def test_an_allowed_proposal_is_pushed_and_opened_once_for_the_authority(self):
        item = self.proposal()
        self.assertEqual(item["status"], "held"); self.assertIn("open for the authority at https://code.example/owner/example/pull/1", item["reason"])
        self.assertEqual(self.there(), [item["content"]["branch"]])                                             # Nyx's branch, and nothing else
        ((method, path, body, key),) = self.host.made("POST")
        self.assertEqual((path, body["head"], body["base"], key), ("/repos/owner/example/pulls", item["content"]["branch"], "main", "Bearer t0ken"))
        self.assertIn(f"<!-- nyx:{item['id']} -->", body["body"]); self.assertIn("Nyx does not merge", body["body"])
        for _ in range(2): run.cycle(self.home, {"plain": analyst, "coder": coder})
        self.assertEqual(len(self.host.made("POST")), 1); self.assertEqual(self.host.made("PATCH") + self.host.made("DELETE"), [])
        self.assertIn("a yes changes nothing", service.approve(self.home, item["id"], item["fingerprint"], "the-owner")["reason"])
    def test_nothing_is_pushed_where_the_main_branch_can_change_without_a_review(self):
        self.host.review = False; item = self.proposal()
        for change, said in ((lambda: None, "does not require a review"), (lambda: setattr(self.host, "review", None), "did not say whether it requires a review"),   # it could not read the rule
                             (lambda: (setattr(self.host, "review", True), setattr(self.host, "bypass", "always")), "did not say whether it requires a review")):   # a rule this sign-in can step around
            with self.subTest(said):
                change(); run.cycle(self.home, {"plain": analyst, "coder": coder})
                self.assertIn(said, service.item(self.home, item["id"])["reason"]); self.assertEqual(self.there(), []); self.assertEqual(self.host.made("POST"), [])
        self.assertIn("did not say", [line.get("reason", "") for line in service.timeline(self.home, item["id"]) if line["stage"] == "act"][-1])   # and the record says what stood in the way
    def test_nothing_is_pushed_without_the_owners_word_or_without_the_key(self):
        self.grant(""); item = self.proposal()
        self.assertIn('proposals = "open"', item["reason"]); self.assertEqual(self.there(), [])
        self.grant(); self.token = None; run.cycle(self.home, {"plain": analyst, "coder": coder})
        self.assertIn("is not kept on this computer", service.item(self.home, item["id"])["reason"]); self.assertEqual(self.there(), []); self.assertEqual(self.host.asked, [])
        self.token = "t0ken"; run.cycle(self.home, {"plain": analyst, "coder": coder})                          # what was in the way is gone
        self.assertIn("open for the authority", service.item(self.home, item["id"])["reason"])
    def test_what_the_authority_did_at_the_code_host_ends_the_proposal(self):
        for change, status in (({"merged_at": "2030-01-01T00:00:00Z", "state": "closed"}, "done"), ({"state": "closed"}, "rejected")):
            with self.subTest(status):
                self.tearDown(); self.doCleanups(); self.setUp()
                item = self.proposal(); self.host.pulls[0].update(change)
                run.cycle(self.home, {"plain": analyst, "coder": coder})
                self.assertEqual(service.item(self.home, item["id"])["status"], status); self.assertEqual(self.branches(), []); self.assertEqual(service.inbox(self.home), [])
    def test_a_no_in_nyx_closes_what_nyx_opened(self):
        item = self.proposal()
        self.assertEqual(service.reject(self.home, item["id"], "the-owner")["result"], "rejected")
        self.assertEqual([(method, path, body) for method, path, body, key in self.host.made("PATCH")], [("PATCH", "/repos/owner/example/pulls/1", {"state": "closed"})])
        self.assertEqual(len(self.host.made("DELETE")), 1); self.assertEqual(self.branches(), [])
    def test_when_the_code_host_gives_no_clear_answer_the_proposal_is_unknown_and_not_opened_twice(self):
        self.host.broken = True; self.flow(coder)
        st = self.home.state(); (item,) = [one for one in st.items("unknown")]; st.db.close()
        self.assertIn("can't be told", item["reason"])
        self.assertIn("unknown", [line.get("result") for line in service.timeline(self.home, item["id"])])
        self.host.broken = False; run.cycle(self.home, {"plain": analyst, "coder": coder})                      # asked again: it is not there, so it is opened, once
        self.assertEqual(len(self.host.pulls), 1); self.assertIn("open for the authority", service.item(self.home, item["id"])["reason"])
    def test_a_refused_pull_request_leaves_no_branch_at_the_code_host(self):
        self.host.refuse = 403; item = self.proposal()
        self.assertIn("refused the pull request (403)", item["reason"]); self.assertEqual(self.there(), [])
    def test_no_hook_of_the_checkout_runs_when_nyx_pushes(self):
        hook = self.app / ".git/hooks/pre-push"; hook.write_text(f"#!/bin/sh\nenv > {self.root}/seen\n"); hook.chmod(0o755)
        self.assertIn("open for the authority", self.proposal()["reason"]); self.assertFalse((self.root / "seen").exists())
    def test_the_main_branch_is_named_as_the_code_host_names_it(self):
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        application = type("A", (), {"path": self.app, "ref": "origin/HEAD"})
        self.assertEqual(codehost.main_branch(application), "main"); application.ref = "main"; self.assertEqual(codehost.main_branch(application), "main")
    def test_a_no_that_the_code_host_didnt_hear_is_not_over(self):
        item = self.proposal(); self.grant(api="http://127.0.0.1:9")
        said = service.reject(self.home, item["id"], "the-owner")
        self.assertEqual(said["result"], "held"); self.assertEqual(service.item(self.home, item["id"])["status"], "held"); self.assertEqual(self.branches(), [item["content"]["branch"]])
        self.grant()
        self.assertEqual(service.reject(self.home, item["id"], "the-owner")["result"], "rejected"); self.assertEqual(self.host.pulls[0]["state"], "closed")
    def test_what_is_pushed_is_the_change_the_item_describes_or_nothing(self):
        self.grant(""); item = self.proposal()
        self.git("checkout", "-q", item["content"]["branch"]); (self.app / "more.txt").write_text("x"); self.git("add", "-A"); self.git("commit", "-qm", "moved on"); self.git("checkout", "-q", "--detach", "origin/main")
        self.grant(); run.cycle(self.home, {"plain": analyst, "coder": coder})
        self.assertIn("no longer holds the change", service.item(self.home, item["id"])["reason"]); self.assertEqual(self.there(), [])
    def test_a_no_to_a_proposal_that_may_be_open_closes_it_there(self):
        item = self.proposal(); st = self.home.state(); st.set_item(item["id"], "unknown", "it can't be told whether it was opened", None); st.db.close()
        self.assertEqual(service.reject(self.home, item["id"], "the-owner")["result"], "rejected"); self.assertEqual(self.host.pulls[0]["state"], "closed")
    def test_a_proposal_that_may_be_open_is_looked_for_before_anything_else_and_counted(self):
        item = self.proposal(); st = self.home.state(); st.set_item(item["id"], "unknown", "it can't be told whether it was opened", None); st.db.close()
        self.grant(api="http://127.0.0.1:9"); before = len(service.timeline(self.home, item["id"]))
        for _ in range(2): run.cycle(self.home, {"plain": analyst, "coder": coder})
        self.assertEqual(service.item(self.home, item["id"])["status"], "unknown"); self.assertEqual(len(service.timeline(self.home, item["id"])), before)   # nothing new to say, nothing written
        self.grant(); run.cycle(self.home, {"plain": analyst, "coder": coder})
        found = service.item(self.home, item["id"]); self.assertEqual(found["status"], "held"); self.assertIn("pull/1", found["ref"]); self.assertEqual(len(self.host.made("POST")), 1)
    def test_a_classic_rule_someone_may_step_around_is_not_taken_as_binding(self):
        kept = codehost.ask; self.addCleanup(setattr, codehost, "ask", kept)
        def classic(allowances):
            codehost.ask = lambda table, token, method, path, body=None: (200, []) if "/rules/" in path else (200, {"required_pull_request_reviews": {"required_approving_review_count": 1, "bypass_pull_request_allowances": allowances}, "enforce_admins": {"enabled": True}})
            return codehost.reviewed({}, "t", "owner/example", "main")
        self.assertIs(classic({"users": [], "teams": [], "apps": []}), True); self.assertIsNone(classic({"users": [{"login": "someone"}], "teams": [], "apps": []}))
    def test_the_page_draws_an_application_with_no_enabled_job(self):
        import ui
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text().replace("enabled = true", "enabled = false")); self.commit("all off")
        self.assertIn("No job is enabled", ui.page(self.home, "t", view="pipeline"))
    def test_a_plain_remote_gets_the_branch_and_nothing_else(self):
        self.settings('connector = "github"\nsecret = "host_token"', 'connector = "git"')
        self.git("remote", "add", "origin", str(self.bare)); self.git("push", "-q", "origin", "HEAD:refs/heads/main")
        item = self.proposal(); self.assertIn('review_rule = "waived"', item["reason"]); self.assertEqual(self.there(), ["main"])   # a plain remote can't be asked: the owner's word is needed
        self.grant('proposals = "open"\nreview_rule = "waived"\n'); run.cycle(self.home, {"plain": analyst, "coder": coder}); item = service.item(self.home, item["id"])
        self.assertIn(f"open for the authority at {item['content']['branch']} at the checkout's remote", item["reason"]); self.assertEqual(sorted(self.there()), sorted(["main", item["content"]["branch"]]))
        self.assertEqual(self.host.asked, [])
        away = self.bare.with_name("away"); self.bare.rename(away)                                              # a remote that can't be reached says nothing
        run.cycle(self.home, {"plain": analyst, "coder": coder}); self.assertEqual(service.item(self.home, item["id"])["status"], "held"); self.assertEqual(self.branches(), [item["content"]["branch"]])
        away.rename(self.bare)
        subprocess.run(["git", "-C", str(self.bare), "branch", "-q", "-D", item["content"]["branch"]], check=True)   # the authority declined it and removed it there
        run.cycle(self.home, {"plain": analyst, "coder": coder})                                                # which is their no, read from the remote
        found = service.item(self.home, item["id"]); self.assertEqual(found["status"], "rejected"); self.assertIn("without a merge", found["reason"]); self.assertEqual(self.branches(), [])
    def test_the_owner_can_accept_a_main_branch_with_no_review_rule_and_no_one_else_can(self):
        self.host.review = False; item = self.proposal(); self.assertEqual(self.there(), [])
        self.assertIn('review_rule = "waived"', item["reason"])
        self.settings("[jobs.finder]", "[jobs.finder]\n# the application can't waive it: only host.toml can"); self.grant('proposals = "open"\nreview_rule = "waived"\n')
        run.cycle(self.home, {"plain": analyst, "coder": coder})
        self.assertIn("open for the authority", service.item(self.home, item["id"])["reason"]); self.assertEqual(self.there(), [item["content"]["branch"]])
        self.assertTrue(nyx.host_problems({"owner": "o", "applications": {"example": {"review_rule": "open"}}}))
    def test_without_a_key_named_this_computers_own_sign_in_is_used(self):
        self.settings('secret = "host_token"\n', "")
        asked, real = [], codehost.subprocess.run
        def fake(command, **more):
            if command[0] != "gh": return real(command, **more)
            asked.append(command)
            status, body = codehost.ask({"api": self.host.url}, "from-gh", command[4], "/" + command[5], __import__("json").loads(more["input"]) if more.get("input") else None)
            return subprocess.CompletedProcess(command, 0, f"HTTP/2.0 {status} X\r\nA: b\r\n\r\n{__import__('json').dumps(body)}", "")
        codehost.subprocess.run = fake; self.addCleanup(setattr, codehost.subprocess, "run", real)
        kept = codehost.shutil.which; codehost.shutil.which = lambda name: "/usr/bin/gh"; self.addCleanup(setattr, codehost.shutil, "which", kept)
        item = self.proposal()
        self.assertIn("open for the authority at https://code.example", item["reason"]); self.assertIn(item["content"]["branch"], self.there())
        self.assertTrue(asked); self.assertEqual({key for method, path, body, key in self.host.asked}, {"Bearer from-gh"})   # the test's stand-in for gh signed in; Nyx held no key
    def test_an_issue_is_opened_once_for_one_failure(self):
        self.settings('makes = ["item", "report"]', 'makes = ["item", "report", "issue"]\nsame = ["command"]')
        kept = self.host.asked
        both = lambda app, job, brief, inputs: [] if job != "finder" else analyst(app, job, brief, inputs) + [{"kind": "issue", "content": {"title": "fixed.txt is missing", "command": "test -f fixed.txt", "evidence": "exit 1"}}] * ("result: failed" in inputs[0]["text"])
        seen = self.host.pulls
        import http.server
        opened = []
        handler = self.host.server.RequestHandlerClass; plain = handler.handle_one
        def with_issues(request, method):
            if "/issues" not in request.path: return plain(request, method)
            body = __import__("json").loads(request.rfile.read(int(request.headers.get("Content-Length", 0))) or b"null")
            self.host.asked.append((method, request.path, body, request.headers.get("Authorization")))
            if method == "POST": opened.append({"html_url": f"https://code.example/owner/example/issues/{len(opened) + 1}", **body}); return request.answer(201, opened[-1])
            return request.answer(200, {"state": "open", **opened[0]} if request.path.endswith("/issues/1") else opened)
        handler.handle_one = with_issues
        engines = {"plain": both, "coder": coder}
        self.happened(engines); self.again(engines, "a"); self.again(engines, "b")
        (issue,) = opened
        self.assertEqual(issue["title"], "fixed.txt is missing"); self.assertIn("**evidence**", issue["body"]); self.assertIn("<!-- nyx:", issue["body"])
        st = self.home.state(); (item,) = [one for one in st.items("done") if one["kind"] == "issue"]; st.db.close()
        self.assertIn("opened for the authority at https://code.example/owner/example/issues/1", item["reason"])
        (self.app / "fixed.txt").write_text("x\n"); self.commit("fixed"); run.cycle(self.home, engines)             # gone: a whole look no longer shows it
        self.git("rm", "-q", "fixed.txt"); self.commit("broken again")
        with open(self.app / ".nyx/app.toml", "a") as file: file.write("# being edited\n")                         # a checkout that is not main's own commit
        run.cycle(self.home, engines); self.assertEqual(len(opened), 1)
        self.assertTrue(any("not the main branch's own commit" in line.get("reason", "") for line in service.log(self.home, limit=None)))
        self.git("checkout", "-q", "--", ".nyx/app.toml"); (self.app / "c.txt").write_text("c\n"); self.commit("c"); run.cycle(self.home, engines)
        self.assertEqual(len(opened), 1)                                                                            # back, under the issue it has: that one is still open
        refused = lambda: sum("not the main branch's own commit" in line.get("reason", "") for line in service.log(self.home, limit=None))
        (self.app / "d.txt").write_text("d\n"); self.commit("d"); before, tests, looked = refused(), run.tested, []
        def merged_meanwhile(*given, **named):   # the main branch is fetched anew in the middle of a cycle: the checkout still stands at the commit it began with
            new = run.git(self.app, "-c", "user.name=T", "-c", "user.email=t@example.com", "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "merged meanwhile"); self.git("update-ref", "refs/remotes/origin/main", new); looked.append(1); return tests(*given, **named)
        with unittest.mock.patch.object(run, "tested", merged_meanwhile): run.cycle(self.home, engines)
        self.assertTrue(looked); self.assertEqual(refused(), before)
        self.assertEqual([line["result"] for line in service.timeline(self.home, item["id"])][-1], "seen again")
        application = run.applications(self.home)["example"]
        leaky = {"id": "x" * 40, "job": "finder", "content": {"title": "t", "evidence": "write to someone" + "@" + "customer.example"}}
        with self.assertRaises(codehost.NotReady): codehost.open_issue(self.home, application, leaky)                # an issue is public: no address or key goes out in one
        codehost.open_issue(self.home, application, leaky | {"content": {"title": "t", "evidence": f"File {pathlib.Path.home()}/x.py"}})
        self.assertIn("File ~/x.py", opened[-1]["body"]); self.assertNotIn(str(pathlib.Path.home()), opened[-1]["body"])
    def test_the_summary_is_one_issue_opened_once_and_written_again_when_what_it_says_changed(self):
        issues = []
        handler = self.host.server.RequestHandlerClass; plain = handler.handle_one
        def with_issues(request, method):
            if "/issues" not in request.path: return plain(request, method)
            body = json.loads(request.rfile.read(int(request.headers.get("Content-Length", 0))) or b"null")
            self.host.asked.append((method, request.path, body, request.headers.get("Authorization")))
            if method == "POST": issues.append({"html_url": f"https://code.example/owner/example/issues/{len(issues) + 1}", **body}); return request.answer(201, issues[-1])
            if method == "PATCH" and self.gone: return request.answer(404, {"message": "Not Found"})
            if method == "PATCH": issues[0].update(body); return request.answer(200, issues[0])
            return request.answer(200, issues)
        handler.handle_one, self.gone = with_issues, False
        now = 1_900_000_000
        run.cycle(self.home, {"plain": analyst}, now=now); self.assertEqual(issues, [])                 # the application did not ask for one
        self.settings('connector = "github"', 'connector = "github"\nsummary = true')
        run.cycle(self.home, {"plain": analyst}, now=now); (issue,) = issues
        self.assertEqual(issue["title"], "Nyx: what it is doing for example"); self.assertIn("| finder | draft |", issue["body"]); self.assertIn("<!-- nyx:", issue["body"])
        self.assertIn("It is read-only", issue["body"]); self.assertNotIn("fixed.txt", issue["body"])   # names and numbers: nothing a job read or wrote
        written = lambda: [line for line in service.log(self.home, limit=None) if line.get("stage") == "summary"]
        self.assertEqual([(line["result"], line["ref"]) for line in written()], [("written", "https://code.example/owner/example/issues/1")])
        run.cycle(self.home, {"plain": analyst}, now=now + 7200); self.assertEqual(len(self.host.made("PATCH")), 0)   # it says the same: nothing is written
        st = self.home.state(); item = next(one for one in st.items() if one["kind"] == "item"); st.judge(item["id"], "right", "the-owner", ""); st.db.close()
        run.cycle(self.home, {"plain": analyst}, now=now + 7300)
        (again,) = self.host.made("PATCH"); self.assertEqual(again[1], "/repos/owner/example/issues/1"); self.assertEqual(set(again[2]), {"body"})   # its text and nothing else
        self.assertEqual(len(issues), 1); self.assertRegex(issues[0]["body"], r"\| finder \| draft \| \S+ \| 1 \| 0 \|")
        st = self.home.state(); st.judge(item["id"], "wrong", "the-owner", ""); st.db.close()
        run.cycle(self.home, {"plain": analyst}, now=now + 7400); self.assertEqual(len(self.host.made("PATCH")), 1)   # changed again within the hour: not yet
        run.cycle(self.home, {"plain": analyst}, now=now + 7300 + 3700); self.assertEqual(len(self.host.made("PATCH")), 2)
        (self.home.config / "STOP").touch(); st = self.home.state(); st.judge(item["id"], "right", "the-owner", ""); st.db.close()
        run.cycle(self.home, {"plain": analyst}, now=now + 30000); self.assertEqual(len(self.host.made("PATCH")), 2)   # a stop holds it like everything else
        (self.home.config / "STOP").unlink(); self.grant("")
        run.cycle(self.home, {"plain": analyst}, now=now + 40000); self.assertEqual(len(self.host.made("PATCH")), 2)   # and so does an owner who doesn't let Nyx open things there
        self.assertIn("proposals = \"open\"", written()[-1]["reason"]); self.assertEqual(written()[-1]["result"], "skipped")
        self.grant(); self.gone = True
        run.cycle(self.home, {"plain": analyst}, now=now + 50000); self.assertIn("no longer at the code host", written()[-1]["reason"])
        self.gone = False
        run.cycle(self.home, {"plain": analyst}, now=now + 60000); self.assertEqual(len(issues), 2)   # removed there: the next one is a new issue
        application = run.applications(self.home)["example"]
        with self.assertRaises(codehost.NotReady): codehost.summary(self.home, application, "x", "write to someone" + "@" + "customer.example")
        self.assertEqual(len(issues), 2)
    def waiting(self):
        """A proposal that waits for a place, whose branch a person pushed and opened themselves: (the item, their pull request)."""
        self.settings("[jobs.finder]", "[limits]\nopen_pull_requests = 0\n[jobs.finder]")
        item = self.proposal(); self.assertEqual((item["status"], item["ref"]), ("held", None))
        self.host.pulls.append({"number": 1, "html_url": "https://code.example/owner/example/pull/1", "state": "open", "merged_at": None, "head": item["content"]["branch"], "base": "main"})
        return item, self.host.pulls[0]
    def look(self, item):
        """One more look, with a place free: (the item after it, what was asked for its branch)."""
        self.settings("open_pull_requests = 0", "open_pull_requests = 2"); self.host.asked.clear()
        st = self.home.state()
        try: run.carry(self.home, st, run.applications(self.home)["example"], st.item(item["id"]))
        finally: st.db.close()
        return service.item(self.home, item["id"]), [path for method, path, body, key in self.host.asked if method == "GET" and "/pulls?" in path]
    def nothing_opened(self): self.assertEqual(self.host.made("POST"), []); self.assertEqual(self.there(), [])
    def test_one_a_person_opened_and_merged_with_more_in_it_is_done_and_not_opened_again(self):
        item, pull = self.waiting(); pull.update(state="closed", merged_at="2030-01-01T00:00:00Z")
        found, asked = self.look(item)
        self.assertEqual((found["status"], found["ref"]), ("done", pull["html_url"])); self.assertIn(pull["html_url"], found["reason"])
        self.assertEqual(len(asked), 1); self.nothing_opened(); self.assertEqual(self.branches(), [])
    def test_one_a_person_opened_is_taken_as_its_own(self):
        item, pull = self.waiting(); found, asked = self.look(item)
        self.assertEqual((found["status"], found["ref"]), ("held", pull["html_url"])); self.assertIn("open for the authority at", found["reason"]); self.assertEqual(len(asked), 1); self.nothing_opened()
        pull.update(state="closed", merged_at="2030-01-01T00:00:00Z"); found, asked = self.look(item)
        self.assertEqual(found["status"], "done"); self.assertEqual(len(asked), 1); self.nothing_opened()
    def test_one_a_person_closed_without_a_merge_is_said_to_them_and_not_opened_again(self):
        item, pull = self.waiting(); pull["state"] = "closed"
        for _ in range(2):
            found, asked = self.look(item)
            self.assertEqual((found["status"], found["ref"]), ("held", None)); self.assertIn("closed at the code host without a merge", found["reason"]); self.assertEqual(len(asked), 1); self.nothing_opened()
        self.assertEqual(len([line for line in service.timeline(self.home, item["id"]) if "without a merge" in line.get("reason", "")]), 1)
        need = service.need(self.home, found, run.applications(self.home)); self.assertTrue(need["yours"]); self.assertIn("without a merge", need["ask"]); self.assertEqual(need["place"], pull["html_url"])
        pull["state"] = "open"; found, _ = self.look(item)
        self.assertEqual((found["status"], found["ref"]), ("held", pull["html_url"])); self.nothing_opened()
    def test_one_merged_into_another_branch_is_not_done(self):
        item, pull = self.waiting(); pull.update(state="closed", merged_at="2030-01-01T00:00:00Z", base="develop")
        found, _ = self.look(item); self.assertEqual(found["status"], "held"); self.assertIn("/pull/2", found["ref"])   # proposed for the main branch, where it is not
    def test_one_a_person_turned_to_another_branch_is_followed_there(self):
        item, pull = self.waiting(); self.look(item); pull["base"] = "develop"
        self.assertEqual(self.look(item)[0]["status"], "held"); pull.update(state="closed", merged_at="2030-01-01T00:00:00Z"); self.assertEqual(self.look(item)[0]["status"], "done")
    def test_a_closed_one_turned_to_another_branch_leaves_no_mark(self):
        item, pull = self.waiting(); pull["state"] = "closed"; self.look(item); pull["base"] = "develop"; found, _ = self.look(item); self.assertIn("/pull/2", found["ref"]); st = self.home.state()
        try: self.assertEqual(len(run.ahead(st, {"app": "example", "made": item["made"] + 1, "id": "z"})), 1)
        finally: st.db.close()
    def test_one_made_before_the_proposal_is_an_earlier_changes(self):
        item, pull = self.waiting(); pull.update(state="closed", merged_at="2020-01-02T00:00:00Z", created_at="2020-01-01T00:00:00Z")
        found, _ = self.look(item); self.assertEqual(found["status"], "held"); self.assertIn("/pull/2", found["ref"]); self.assertEqual(self.branches(), [item["content"]["branch"]])
        self.assertEqual(self.look(item)[0]["status"], "held")   # and the earlier one says nothing of it later
    def before(self, item, seconds): return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(item["made"] - seconds))   # the code host's time, that long before the item was made by this computer's clock
    OPEN, SQUASHED = {"state": "open", "merged_at": None}, {"state": "closed", "merged_at": "2030-01-01T00:00:00Z"}
    def test_with_a_clock_three_minutes_ahead_what_nyx_opened_is_found_after_a_start_cut_short(self):
        for change, status in ((self.OPEN, "held"), (self.SQUASHED, "done")):
            with self.subTest(status):
                self.tearDown(); self.doCleanups(); self.setUp()
                item = self.proposal(); (pull,) = self.host.pulls; pull.update(change, sha=item["content"]["commit"], created_at=self.before(item, 180))
                if status == "done": subprocess.run(["git", "-C", str(self.bare), "branch", "-q", "-D", item["content"]["branch"]], check=True)
                st = self.home.state()   # cut short after it was opened and before that was kept
                st.db.execute("update items set status = 'unknown', ref = null where id = ?", (item["id"],)); st.db.execute("update actions set status = 'intended', result = null where id = ?", (item["id"],)); st.db.close()
                run.cycle(self.home, {"plain": analyst, "coder": coder})
                found = service.item(self.home, item["id"]); self.assertEqual((found["status"], found["ref"]), (status, pull["html_url"])); self.assertEqual(len(self.host.made("POST")), 1)
    def test_with_a_clock_three_minutes_ahead_what_became_of_it_is_still_read(self):
        item = self.proposal(); (pull,) = self.host.pulls; pull["created_at"] = self.before(item, 180); application = run.applications(self.home)["example"]
        (kept,) = [one for one in self.state_items() if one["id"] == item["id"]]; self.assertEqual(kept["ref"], pull["html_url"])
        stands = lambda one: codehost.standing(self.home, application, one)
        for change, word in ((self.OPEN, "open"), (self.SQUASHED, "merged")):
            with self.subTest(word):
                if word == "merged": subprocess.run(["git", "-C", str(self.bare), "branch", "-q", "-D", item["content"]["branch"]], check=True)
                pull.update(change, sha=kept["content"]["commit"]); self.assertEqual(stands({**kept, "ref": None}), word)   # told by its commit alone
                pull["sha"] = "b" * 40; self.assertEqual(stands(kept), word)                                               # and by Nyx's mark in it alone: a person added to it
                marked, pull["body"] = pull["body"], "nothing"; self.assertIsNone(stands(kept)); pull["body"] = marked      # where neither tells, its time does, and an address kept for it proves nothing
        run.cycle(self.home, {"plain": analyst, "coder": coder})
        found = service.item(self.home, item["id"]); self.assertEqual((found["status"], found["reason"]), ("done", "merged at the code host"))
    def test_an_earlier_changes_on_the_same_branch_name_is_told_apart_with_a_clock_ahead(self):
        item, earlier = self.waiting(); earlier.update(self.SQUASHED, sha="a" * 40, created_at=self.before(item, 600))
        found, _ = self.look(item); self.assertEqual(found["status"], "held"); self.assertIn("/pull/2", found["ref"])
        own = self.host.pulls[1]; own.update(sha=item["content"]["commit"], created_at=self.before(item, 180))
        (kept,) = [one for one in self.state_items() if one["id"] == item["id"]]; application = run.applications(self.home)["example"]
        self.assertEqual(codehost.standing(self.home, application, kept), "open"); self.assertEqual(codehost.find(self.home, application, kept), {"ref": own["html_url"], "stands": "open"})
        own["state"] = "closed"; self.assertEqual(codehost.standing(self.home, application, kept), "closed")   # the earlier one's merge is not its own
    def test_a_refused_pull_request_never_takes_an_earlier_changes_address(self):
        item, earlier = self.waiting(); earlier.update(self.SQUASHED, sha="a" * 40, created_at=self.before(item, 600)); self.host.refuse = 403
        found, _ = self.look(item)
        self.assertEqual((found["status"], found["ref"]), ("held", None)); self.assertIn("refused the pull request (403)", found["reason"]); self.assertEqual(self.there(), [])
    def test_one_reopened_beside_a_newer_closed_one_stays_open(self):
        item, pull = self.waiting(); self.host.pulls.insert(0, {**pull, "number": 2, "html_url": pull["html_url"][:-1] + "2", "state": "closed"})
        for _ in range(2): found, _ = self.look(item); self.assertEqual((found["status"], found["ref"]), ("held", pull["html_url"]))
    def test_a_name_that_is_not_one_of_nyxs_is_never_looked_for(self):
        item, _ = self.waiting(); st = self.home.state(); self.host.asked.clear()
        try:
            for job, branch in ((item["job"], "release"), (item["job"], "main"), ("finder", item["content"]["branch"])):
                st.add_item(f"odd-{job}-{branch}", "example", job, "pull-request", {**item["content"], "branch": branch}, ()); one = st.item(f"odd-{job}-{branch}")
                status, _ = run.carry(self.home, st, run.applications(self.home)["example"], one); self.assertNotIn(status, ("done",), branch); self.assertIsNone(st.item(one["id"])["ref"])
        finally: st.db.close()
        self.assertEqual([path for method, path, *_ in self.host.asked if "/pulls" in path], [])
    def test_one_closed_takes_no_place_and_a_no_to_it_is_done_at_the_code_host_too(self):
        item, pull = self.waiting(); pull["state"] = "closed"; self.look(item); st = self.home.state()
        try: self.assertEqual(run.ahead(st, {"app": "example", "made": item["made"] + 1, "id": "z"}), [])
        finally: st.db.close()
        pull["state"] = "open"; self.assertEqual(service.reject(self.home, item["id"], "the-owner")["result"], "rejected"); self.assertEqual(pull["state"], "closed"); self.assertTrue(self.host.made("DELETE"))
    def test_where_the_code_host_cant_tell_it_stays_held_and_nothing_is_opened(self):
        item, _ = self.waiting(); self.host.pulls.clear()
        with unittest.mock.patch.object(codehost, "pulls", return_value=None): found, _ = self.look(item)
        self.assertEqual((found["status"], found["ref"]), ("held", None)); self.assertIn("can't tell", found["reason"]); self.nothing_opened()
        found, asked = self.look(item)
        self.assertIn("open for the authority", found["reason"]); self.assertEqual(len(asked), 1); self.assertEqual(len(self.host.made("POST")), 1)
    def test_settings_that_cant_work_are_refused(self):
        config = {"repo": "owner/example", "secrets": {"host_token": "x"}}
        good = {"connector": "github", "secret": "host_token"}
        self.assertEqual(codehost.problems(config | {"code_host": good}), []); self.assertEqual(codehost.problems(config), [])
        self.assertEqual(codehost.problems(config | {"code_host": {"connector": "github"}}), [])   # no key named: this computer's own sign-in
        for wrong in ({"connector": "elsewhere"}, {"connector": "github", "secret": "unlisted"}, {"connector": "git", "secret": "host_token"}):
            self.assertTrue(codehost.problems(config | {"code_host": wrong}), wrong)
        self.assertTrue(codehost.problems({"repo": "not a repository", "secrets": {"host_token": "x"}, "code_host": good}))
        self.assertTrue(nyx.host_problems({"owner": "o", "applications": {"example": {"proposals": "shut"}}})); self.assertTrue(nyx.host_problems({"owner": "o", "applications": {"example": {"merge": "open"}}}))
        self.assertTrue(nyx.host_problems({"owner": "o", "applications": {"example": {"api": "http://code.example"}}})); self.assertEqual(nyx.host_problems({"owner": "o", "applications": {"example": {"api": "https://code.example"}}}), [])
        files = lambda text: {"app.toml": text.encode(), **{f"{kind}/{job}.{ext}": b"x" if ext == "md" else b"" for job in ("notes", "post", "finder", "fix") for kind, ext in (("jobs", "md"), ("cases", "toml"))}}
        self.assertIn("unknown setting: code_host.api", nyx.load(files(test_flow.APP + '[code_host]\nconnector = "github"\napi = "https://elsewhere.example"\n'))[1])   # where the code host is, is not the application's to say
        for wrong in (["open"], {"a": 1}, True): self.assertTrue(nyx.host_problems({"owner": "o", "applications": {"example": {"tests": wrong}}}))


if __name__ == "__main__":
    unittest.main()
