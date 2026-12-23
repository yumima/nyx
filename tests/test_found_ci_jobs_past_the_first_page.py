# SPDX-License-Identifier: AGPL-3.0-only
"""`github-runs` asks for a failed run's jobs once, 50 of them, and reads no further. Of a run with more jobs, whose
failed job is not among the first 50, it says "no job of it is said to have failed": what it did not read is said as
known, where it is unknown, and the item is not marked as one whose jobs are unread."""
import http.server, json, pathlib, subprocess, sys, threading, unittest, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors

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


if __name__ == "__main__":
    unittest.main()
