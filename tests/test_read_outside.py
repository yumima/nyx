# SPDX-License-Identifier: AGPL-3.0-only
"""What is read from outside is read whole, or said to be unknown: failed runs, files of a bucket, redirects, pull requests that were turned."""
import http.server, importlib.util, json, pathlib, subprocess, sys, threading, types, unittest, unittest.mock, urllib.parse, urllib.request
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, connectors, engines, monitor
from test_monitor import serving


class AJobWithNoStepsList(unittest.TestCase):
    """A stand-in for the code host: two failed runs, one of them with a job whose steps are null."""
    def setUp(self):
        test = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                answer = test.answers.get(self.path.split("?")[0])
                if answer is None:
                    self.send_response(404); self.end_headers(); return
                data = json.dumps(answer).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.root = f"http://127.0.0.1:{self.server.server_address[1]}"
        def run(number, branch):
            return {"id": number, "workflow_id": 1, "name": "tests", "run_number": number, "head_branch": branch, "head_sha": "abcdef1234", "event": "push", "conclusion": "failure",
                    "html_url": f"https://example.com/runs/{number}", "updated_at": "t", "jobs_url": f"{self.root}/repos/o/n/actions/runs/{number}/jobs"}
        self.answers = {
            "/repos/o/n/actions/runs": {"total_count": 2, "workflow_runs": [run(9, "main"), run(5, "other")]},
            "/repos/o/n/actions/runs/9/jobs": {"total_count": 1, "jobs": [{"name": "android", "conclusion": "cancelled", "steps": None}]},   # steps that are no list
            "/repos/o/n/actions/runs/5/jobs": {"total_count": 1, "jobs": [{"name": "lint", "conclusion": "failure", "steps": [{"name": "flake", "conclusion": "failure"}]}]},
        }

    def test_a_job_whose_steps_cant_be_read_is_said_so_and_the_other_runs_are_still_read(self):
        out = subprocess.run([sys.executable, str(connectors.NETWORK / "github-runs.py")], input=json.dumps({"do": "read", "location": self.root + "/repos/o/n/actions"}),
                             capture_output=True, text=True, env={"PATH": "/usr/bin", "NYX_SECRET": "the-key"})
        self.assertEqual(out.returncode, 0, "one run's jobs that can't be read ended the whole reading, where they are to be said as unknown:\n" + out.stderr)
        odd, other = json.loads(out.stdout)["items"]
        self.assertIn("job lint: failure, at the step(s): flake", other["text"])   # the run beside it is read as ever
        self.assertTrue(odd["id"].startswith("9@failure"), odd["id"])
        self.assertTrue("job android: cancelled" in odd["text"] or odd["id"].endswith("@jobs-unread"), odd)   # the job is named without steps, or the item says its jobs were not read


JOBS = [{"name": f"shard-{number}", "conclusion": "failure" if number == 55 else "success",
         "steps": [{"name": "unit tests", "conclusion": "failure" if number == 55 else "success"}]} for number in range(1, 61)]


class JobsPastTheFirstPage(unittest.TestCase):
    """A stand-in for the code host that answers a run's jobs a page at a time, as GitHub does."""
    def setUp(self):
        test = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                path, _, query = self.path.partition("?")
                query = urllib.parse.parse_qs(query)
                size, page = int(query.get("per_page", ["30"])[0]), int(query.get("page", ["1"])[0])
                links = []
                if path == "/repos/o/n/actions/runs":
                    answer = {"total_count": 1, "workflow_runs": [test.failed_run]}
                elif path == "/repos/o/n/actions/runs/9/jobs":
                    answer = {"total_count": len(JOBS), "jobs": JOBS[(page - 1) * size:page * size]}
                    if page * size < len(JOBS):
                        links.append(f'<{test.root}{path}?per_page={size}&page={page + 1}>; rel="next"')
                else:
                    self.send_response(404); self.end_headers(); return
                data = json.dumps(answer).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(data)))
                for link in links:
                    self.send_header("Link", link)
                self.end_headers(); self.wfile.write(data)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.root = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.failed_run = {"id": 9, "workflow_id": 1, "name": "tests", "run_number": 9, "head_branch": "main", "head_sha": "abcdef1234", "event": "push", "conclusion": "failure",
                    "html_url": "https://example.com/runs/9", "updated_at": "t", "jobs_url": f"{self.root}/repos/o/n/actions/runs/9/jobs"}

    def test_a_failed_job_past_the_first_fifty_is_named_or_said_as_unread_never_as_none(self):
        out = subprocess.run([sys.executable, str(connectors.NETWORK / "github-runs.py")], input=json.dumps({"do": "read", "location": self.root + "/repos/o/n/actions"}),
                             capture_output=True, text=True, env={"PATH": "/usr/bin", "NYX_SECRET": "the-key"})
        self.assertEqual(out.returncode, 0, out.stderr)
        (one,) = json.loads(out.stdout)["items"]
        self.assertTrue(one["id"].startswith("9@failure"), one["id"])
        self.assertNotIn("no job of it is said to have failed", one["text"])   # job 55 of 60 failed: the first 50 alone can't say that none did
        self.assertTrue("shard-55" in one["text"] or one["id"].endswith("@jobs-unread"), one)   # either every job was read, or the item says its jobs were not


def loaded(test):
    """network/s3.py as a module."""
    sys.path.insert(0, str(connectors.NETWORK)); test.addCleanup(sys.path.remove, str(connectors.NETWORK))
    import common
    spec = importlib.util.spec_from_file_location("nyx_s3", connectors.NETWORK / "s3.py"); module = importlib.util.module_from_spec(spec)
    with unittest.mock.patch.object(common, "serve"):   # loading it answers a request on standard input
        spec.loader.exec_module(module)
    return module


class WordsInUtf16(unittest.TestCase):
    def test_a_file_in_utf16_is_shown_in_its_own_words_or_said_to_be_none(self):
        s3, words = loaded(self), '{"text": "It crashes"}'
        data = words.encode("utf-16")
        self.assertEqual(s3.shown(words.encode(), [], {}), (words, ""))
        self.assertEqual(json.loads(s3.shown(data, ["text"], {})[0] or words), {"text": "It crashes"})   # with fields the same file is read rightly
        self.assertIn(s3.shown(data, [], {}), ((words, ""), (None, "no JSON")))   # its words, or why nothing can be shown: never broken letters


class RedirectWithASpace(unittest.TestCase):
    def test_a_redirect_on_the_same_host_is_followed_also_when_its_path_has_a_space(self):
        site, answers, asked = serving(self)
        answers.update({"/plain": (301, "/down%20page"), "/raw": (301, "/down page"), "/down%20page": (503, None)})
        self.assertEqual(monitor.ask(f"{site}/plain"), ("answered 503", None))   # the same page, written with %20, is followed
        self.assertEqual(monitor.ask(f"{site}/raw"), ("answered 503", None), f"the page it leads to was not asked: {asked}")


MADE = 1_700_000_000   # 2023-11-14T22:13:20Z
BRANCH = "nyx/finder-0123456789"
EARLIER = {"html_url": "https://code.example/owner/example/pull/1", "state": "closed", "merged_at": None, "created_at": "2023-01-01T00:00:00Z", "base": "main"}
TURNED = {"html_url": "https://code.example/owner/example/pull/2", "state": "closed", "merged_at": "2023-11-16T00:00:00Z", "created_at": "2023-11-15T00:00:00Z", "base": "release"}


class RetargetedAfterEarlier(unittest.TestCase):
    def standing(self, *there):
        """How the proposal stands, with these pull requests at the code host, the newest first as it lists them."""
        def ask(table, token, method, path, body=None):
            into = urllib.parse.parse_qs(urllib.parse.urlsplit(path).query).get("base")
            return 200, [one for one in there if into is None or one["base"] == into[0]]
        config = {"name": "example", "repo": "owner/example", "code_host": {"connector": "github"}}
        application = types.SimpleNamespace(config=config, ref="origin/main", path=pathlib.Path("/nowhere"))
        home = types.SimpleNamespace(host=lambda: {})
        item = {"kind": "pull-request", "id": "a1", "made": MADE, "ref": TURNED["html_url"], "content": {"branch": BRANCH}}
        with unittest.mock.patch.object(codehost, "ask", ask):
            return codehost.standing(home, application, item)

    def test_a_pull_request_turned_to_another_branch_tells_how_it_stands(self):
        self.assertEqual(self.standing(TURNED), "merged")

    def test_an_earlier_changes_pull_request_does_not_hide_it(self):
        self.assertEqual(self.standing(TURNED, EARLIER), "merged", "an earlier change's pull request into the main branch hid this item's own")


class SameServerWrittenOtherwise(unittest.TestCase):
    def sent_on(self, first, there):
        """Where a question to the first address is asked next when the answer points there; None when it is not followed."""
        request = urllib.request.Request(first, headers={"Authorization": "Bearer a-token"})
        following = engines.Within().redirect_request(request, None, 301, "Moved Permanently", {}, there)
        return following and following.full_url

    def test_the_same_server_is_followed_however_its_address_is_written(self):
        for first, there in (("https://code.example/repos/a", "https://code.example/repos/b"),   # written the same way: this one is followed
                             ("https://code.example/repos/a", "https://code.example:443/repos/b"),
                             ("https://code.example:443/repos/a", "https://code.example/repos/b"),
                             ("http://localhost/repos/a", "http://localhost:80/repos/b"),
                             ("https://code.example/repos/a", "https://Code.Example/repos/b")):
            with self.subTest(first=first, there=there):
                self.assertEqual(self.sent_on(first, there), there)

    def test_another_server_is_still_not_followed(self):
        for there in ("https://other.example/repos/b", "https://code.example:8443/repos/b", "http://code.example/repos/b", "http://code.example:443/repos/b",
                      f"https://code.example{chr(64)}other.example/b", f"https://someone{chr(64)}code.example/b", "https://code.example:none/b", "https://code.example.other.example/b", "https:///b", "https://code.example:0/b"):
            with self.subTest(there=there):
                self.assertIsNone(self.sent_on("https://code.example/repos/a", there))
        self.assertEqual(self.sent_on("http://[::1]/a", "http://[::1]:80/b"), "http://[::1]:80/b")
        for first, there in (("http://[::1]/a", "http://[::1].evil.example/b"), ("http://localhost/a", "http://[localhost].evil.example/b")):   # an older Python reads the name between the brackets alone
            with self.subTest(there=there):
                try: following = self.sent_on(first, there)
                except ValueError: following = None   # a newer one takes neither for an address
                self.assertIsNone(following)


class NamedBeforeItsNoun(unittest.TestCase):
    def test_the_word_parameter_after_the_name_does_not_hide_it(self):
        self.assertEqual(engines.unfit(json.dumps({"error": {"message": "temperature is not supported with this model."}})), "temperature")   # the same words without the noun are understood
        for name in engines.PARAMETERS:
            for words in (f"The {name} parameter is not supported with this model.", f"The '{name}' parameter is not supported with this model.", f"{name} option is unsupported"):
                with self.subTest(words=words):
                    self.assertEqual(engines.unfit(json.dumps({"error": {"message": words}})), name)
        self.assertIsNone(engines.unfit(json.dumps({"error": {"message": "The max_tokens parameter must be at most 32768; more is not supported."}})))   # its value is refused, not the parameter


if __name__ == "__main__":
    unittest.main()
