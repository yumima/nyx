# SPDX-License-Identifier: AGPL-3.0-only
"""What is asked of an address on this computer never goes through a proxy the account has set, and no address with a password is repeated."""
import http.client, http.server, json, os, pathlib, subprocess, sys, tempfile, threading, tomllib, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, ops
from test_path import APP

ASKED = """import sys; sys.path.insert(0, sys.argv[1]); url = sys.argv[2]
import codehost, engines, run
engines.model({"kind": "model", "runs": "local", "model": "m", "url": url})("app", "job", "the words that stay here", [{"id": "1", "text": "a customer's letter"}])
assert codehost.ask({"api": url}, "a-token", "GET", "/repos")[0] == 200
assert run.answers(url)
"""


class PastTheProxy(unittest.TestCase):
    def served(self):
        """A server on this computer that takes anything: (its address, the paths it was asked)."""
        asked = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0)); asked.append(self.path)
                said = json.dumps({"choices": [{"message": {"content": '{"proposals": []}'}, "finish_reason": "stop"}]}).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(said))); self.end_headers(); self.wfile.write(said)
            do_POST = do_GET
            def log_message(self, *said): pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler); threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}", asked
    def test_a_model_a_code_host_and_an_application_on_this_computer_are_asked_past_it(self):
        (here, asked), (proxy, through) = self.served(), self.served()
        env = {name: value for name, value in os.environ.items() if not name.lower().endswith("_proxy")} | {"http_proxy": proxy, "https_proxy": proxy}
        done = subprocess.run([sys.executable, "-c", ASKED, str(pathlib.Path(nyx.__file__).parent), here], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-600:]); self.assertEqual(through, []); self.assertEqual(len(asked), 3)
    def test_an_address_elsewhere_still_goes_through_it(self):
        proxy, through = self.served()
        env = {name: value for name, value in os.environ.items() if not name.lower().endswith("_proxy")} | {"http_proxy": proxy}
        subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import run; assert run.answers('http://shop.example/')", str(pathlib.Path(nyx.__file__).parent)], env=env, check=True, timeout=60)
        self.assertEqual(through, ["http://shop.example/"])
    def test_no_password_of_an_address_is_repeated(self):
        with tempfile.TemporaryDirectory() as folder:
            home = types.SimpleNamespace(host=lambda: {"heartbeat": "https://watch.example"}, ledger=pathlib.Path(folder) / "ledger.jsonl")
            for error in (http.client.InvalidURL("nonnumeric port: 'opensesame@x'"), ValueError("netloc 'me:opensesame@x'")):
                said = ops.beat(home, send=unittest.mock.Mock(side_effect=error)); self.assertIn("the watcher was not told", said); self.assertNotIn("opensesame", said)
        for url, right in (("http://me:" + "opensesame@127.0.0.1:8000/", False), ("http://127.0.0.1:8000/health", True)):
            said = " ".join(nyx.shape(tomllib.loads(APP.replace("[build]\n", f'[build]\nserve = "true"\nready_url = "{url}"\n')))); self.assertNotIn("opensesame", said); self.assertEqual("build.ready_url must be" not in said, right)


if __name__ == "__main__":
    unittest.main()
