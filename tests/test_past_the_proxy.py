# SPDX-License-Identifier: AGPL-3.0-only
"""What is asked of an address on this computer never goes through a proxy the account has set, and no address with a password is repeated."""
import http.client, http.server, json, os, pathlib, subprocess, sys, tempfile, threading, tomllib, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, engines, nyx, ops, run
from test_path import APP

AT = chr(64)   # written whole, an address with one would read as a private one
ASKED = """import sys; sys.path.insert(0, sys.argv[1]); url = sys.argv[2]
import codehost, engines, run
engines.model({"kind": "model", "runs": "local", "model": "m", "url": url})("app", "job", "the words that stay here", [{"id": "1", "text": "a customer's letter"}])
assert codehost.ask({"api": url}, "a-token", "GET", "/repos")[0] == 200
assert run.answers(url)
"""
PUSHED = """import pathlib, sys, types; sys.path.insert(0, sys.argv[1]); import codehost
try: codehost.push(types.SimpleNamespace(path=pathlib.Path(sys.argv[3]), config={"repo": "owner/name"}), {"connector": "github", "web": sys.argv[2]}, sys.argv[4] or None, "HEAD:refs/heads/x")
except Exception as error: print(type(error).__name__)
"""


class PastTheProxy(unittest.TestCase):
    def served(self):
        """A server on this computer that takes anything: (its address, the paths it was asked)."""
        asked, outer = [], self
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0)); asked.append(self.path)
                if self.path == "/away": self.send_response(302); self.send_header("Location", outer.sends); self.send_header("Content-Length", "0"); self.end_headers(); return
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
    def test_a_push_to_this_computer_goes_past_it_and_one_elsewhere_through_it(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(["git", "init", "--quiet", folder], check=True); subprocess.run(["git", "-C", folder, "-c", "user.name=a", "-c", "user.email=a@localhost", "commit", "--no-gpg-sign", "--quiet", "--allow-empty", "-m", "x"], check=True)
            for local, token in ((True, "a-token"), (True, ""), (False, "a-token")):   # with no token, this computer's own sign-in
                (here, asked), (proxy, through) = self.served(), self.served()
                env = {name: value for name, value in os.environ.items() if not name.lower().endswith("_proxy")} | {"http_proxy": proxy}
                subprocess.run([sys.executable, "-c", PUSHED, str(pathlib.Path(nyx.__file__).parent), here if local else "http://shop.example", folder, token], env=env, check=True, capture_output=True, timeout=60)
                self.assertEqual((bool(asked), bool(through)), (local, not local))
    def test_a_wish_for_no_proxy_at_all_stays_whole(self):
        for known, wanted in (("*", "*"), (" *", "*"), ("shop.example", "shop.example,127.0.0.1,localhost,::1"), ("", "127.0.0.1,localhost,::1")):
            with unittest.mock.patch.dict(os.environ, {"no_proxy": known, "NO_PROXY": known}): self.assertEqual(engines.near().get("no_proxy"), wanted)
        self.assertFalse(run.answers("http://127.0.0.1:9/a b"))
    def test_a_clone_from_this_computer_goes_past_it(self):
        (here, asked), (proxy, through) = self.served(), self.served()
        with tempfile.TemporaryDirectory() as folder, unittest.mock.patch.dict(os.environ, {"http_proxy": proxy, "no_proxy": "", "NO_PROXY": ""}):
            ops.asked("git", "clone", "--quiet", here + "/a/b", str(pathlib.Path(folder) / "x"))   # where it is asked is what counts: this server holds no repository
        self.assertTrue(asked); self.assertEqual(through, [])
    def test_a_sign_in_follows_within_one_server_and_goes_to_no_other(self):
        (here, asked), (other, reached) = self.served(), self.served()
        for place, status in ((here + "/moved", 200), (other + "/taken", 302)):
            self.sends = place
            self.assertEqual(codehost.ask({"api": here}, "a-token", "GET", "/away")[0], status)
        self.assertEqual((asked, reached), (["/away", "/moved", "/away"], []))
        self.sends = here + "/moved"; self.assertEqual(codehost.ask({"api": here}, "a-token", "POST", "/away", {})[0], 302)   # what was to be written is not turned into a question
    def test_an_address_elsewhere_still_goes_through_it(self):
        proxy, through = self.served()
        env = {name: value for name, value in os.environ.items() if not name.lower().endswith("_proxy")} | {"http_proxy": proxy}
        subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import run; assert run.answers('http://shop.example/')", str(pathlib.Path(nyx.__file__).parent)], env=env, check=True, timeout=60)
        self.assertEqual(through, ["http://shop.example/"])
    def test_no_password_of_an_address_is_repeated(self):
        with tempfile.TemporaryDirectory() as folder:
            home = types.SimpleNamespace(host=lambda: {"heartbeat": "https://watch.example"}, ledger=pathlib.Path(folder) / "ledger.jsonl")
            for error in (http.client.InvalidURL("nonnumeric port: 'opensesame" + AT + "x'"), ValueError("netloc 'me:opensesame" + AT + "x'")):
                said = ops.beat(home, send=unittest.mock.Mock(side_effect=error)); self.assertIn("the watcher was not told", said); self.assertNotIn("opensesame", said)
            signed = "https://me:" + "opensesame" + AT + "watch.example/"
            for wrong in (nyx.host_problems({"owner": "me", "heartbeat": signed}), nyx.host_problems({"owner": "me", "engines": {"far": {"kind": "model", "runs": "outside", "model": "m", "url": signed}}}), codehost.addresses_problems({"api": signed})):
                self.assertIn("with no sign-in in it", " ".join(wrong)); self.assertNotIn("opensesame", " ".join(wrong))
        config, wrong = nyx.load({"app.toml": (APP + f'[sources.news]\nconnector = "feed"\nlocation = "{signed}"\n').encode()}); self.assertIsNone(config)
        self.assertIn("sources.news.location must be an address with no sign-in in it", " ".join(wrong)); self.assertNotIn("opensesame", " ".join(wrong))
        for url, right in (("http://me:" + "opensesame" + AT + "127.0.0.1:8000/", False), ("http://127.0.0.1:8000/health", True), ("HTTP://web_app:8080/a#b", True), ("http://127.0.0.1:8000/a b", False), ("http://127.0.0.1:8000/sant\u00e9", False)):
            said = " ".join(nyx.shape(tomllib.loads(APP.replace("[build]\n", f'[build]\nserve = "true"\nready_url = "{url}"\n')))); self.assertNotIn("opensesame", said); self.assertEqual("build.ready_url must be" not in said, right)


if __name__ == "__main__":
    unittest.main()
