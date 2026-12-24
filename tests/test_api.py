# SPDX-License-Identifier: AGPL-3.0-only
"""The read-only interface: the queries as JSON, to this computer and to whoever names the token, and no command at all."""
import http.client, json, pathlib, stat, sys, threading, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, service
import test_path
from test_one_application import Two

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class Api(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.server = api.server(self.home, 0); self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.key = api.token(self.home)
    def ask(self, path, method="GET", key=None, host=None, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, body, {"Host": host or f"127.0.0.1:{self.port}", **({"Authorization": f"Bearer {self.key if key is None else key}"} if key != "" else {})})
        answer = conn.getresponse(); told = json.loads(answer.read()); conn.close()
        return answer.status, told, answer.getheader("Access-Control-Allow-Origin")

    def test_it_answers_the_queries_to_whoever_names_the_token(self):
        item = self.waiting()
        status, told, elsewhere = self.ask("/status")
        self.assertEqual((status, told["items"]["waiting"], told["applications"]["example"]["jobs"], elsewhere), (200, 1, {"notes": "draft", "post": "approve"}, None))   # and no other site's page is let read it
        self.assertEqual([one["id"] for one in self.ask("/inbox")[1]], [item["id"]])
        one = self.ask(f"/items/{item['id'][:8]}")[1]
        self.assertEqual((one["item"]["fingerprint"], one["change"]), (item["fingerprint"], None)); self.assertIn("guard", [line["stage"] for line in one["timeline"]])
        self.assertEqual(len(self.ask("/log?limit=2")[1]), 2); self.assertIn("example · post", self.ask("/report?days=1")[1]["counted"])
        self.assertIn("example · notes", self.ask("/records")[1]); self.assertEqual(self.ask("/")[1]["nyx"], "read-only")
        for path in ("/drafts", "/jobs", "/agents", "/asks", "/lessons", "/commits"): self.assertEqual(self.ask(path)[0], 200, path)
        self.assertEqual((self.ask("/items/none")[0], self.ask("/approve")[0], self.ask("/items/../x")[0]), (404, 404, 404))
    def test_without_the_token_or_from_another_name_nothing_is_answered(self):
        self.waiting()
        for key in ("", "guess", self.key + "x"):
            status, told, _ = self.ask("/inbox", key=key); self.assertEqual(status, 401); self.assertEqual(list(told), ["refused"])
        self.assertEqual(self.ask("/inbox", host="evil.example.com")[0], 403)   # another site's name for this computer
        self.assertEqual(stat.S_IMODE(api.token_file(self.home).stat().st_mode), 0o600); self.assertEqual(api.token(self.home), self.key)   # made once, and read by this account only
    def test_it_only_reads(self):
        item = self.waiting(); before = (self.home.data / "ledger.jsonl").read_bytes()
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            for path in ("/approve", f"/items/{item['id']}", "/stop"):
                status, told, _ = self.ask(path, method, body=json.dumps({"id": item["id"], "fingerprint": item["fingerprint"]})); self.assertEqual(status, 405); self.assertIn("only reads", told["refused"])
        for path in ("/status", "/inbox", "/agents", "/report", f"/items/{item['id']}"): self.ask(path)
        self.assertEqual(service.item(self.home, item["id"])["status"], "waiting"); self.assertEqual(self.sent(), []); self.assertFalse(self.home.stop_file.exists())
        self.assertEqual((self.home.data / "ledger.jsonl").read_bytes(), before)   # a look leaves no line and changes none


class Asked(Two):
    def setUp(self):
        Two.setUp(self)
        self.server = api.server(self.home, 0); self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.key = api.token(self.home)
    def ask(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", path, None, {"Host": f"127.0.0.1:{self.port}", "Authorization": f"Bearer {self.key}"})
        answer = conn.getresponse(); told = json.loads(answer.read()); conn.close()
        return answer.status, told
    def test_status_inbox_log_and_report_answer_for_one_application_and_refuse_a_name_not_listed(self):
        before = (self.home.data / "ledger.jsonl").read_bytes()
        status, told = self.ask("/status?app=another"); self.assertEqual((status, told["items"]["waiting"], list(told["applications"])), (200, 1, ["another"]))
        self.assertEqual(self.ask("/status")[1]["items"]["waiting"], 2)
        self.assertEqual([one["app"] for one in self.ask("/inbox?app=another")[1]], ["another"]); self.assertEqual(len(self.ask("/inbox")[1]), 2)
        self.assertEqual({line.get("app") for line in self.ask("/log?app=another&limit=1000")[1]}, {"another"}); self.assertEqual(len(self.ask("/log?app=another&limit=2")[1]), 2)
        told = self.ask("/report?app=another&days=1")[1]; self.assertEqual((told["waiting"], [key for key in told["counted"] if not key.startswith("another")]), (1, []))
        for path in ("/status", "/inbox", "/log", "/report"):
            status, told = self.ask(path + "?app=nothing"); self.assertEqual(status, 404, path); self.assertIn("another", told["refused"]); self.assertIn("example", told["refused"]); self.assertEqual(list(told), ["refused"])
        self.assertEqual((self.home.data / "ledger.jsonl").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
