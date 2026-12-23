# SPDX-License-Identifier: AGPL-3.0-only
"""`github-runs` promises that a failed run's jobs are "said as unknown where they can't be read", and guards only the
asking. A job that did not succeed and whose `steps` is null, not a list, is read outside that guard: the connector
ends with a TypeError, and with it every other failed run of the same reading is lost, where the one run's jobs
should be said as not read, or the job named without steps."""
import http.server, json, pathlib, subprocess, sys, threading, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors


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


if __name__ == "__main__":
    unittest.main()
