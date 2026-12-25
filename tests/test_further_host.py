# SPDX-License-Identifier: AGPL-3.0-only
"""The one further host a connector of Nyx's own may reach: fixed in code, and named by no setting and no request."""
import json, pathlib, socket, sys, threading, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, nyx, seal
from test_account_files import files_of
from test_path import APP


class Door(unittest.TestCase):
    def server(self):
        one = socket.create_server(("127.0.0.1", 0)); self.addCleanup(seal.closed, one)
        return one
    def answers(self, ports, *given):
        """The status a door started with these arguments answers for each port."""
        listener, said = self.server(), []
        threading.Thread(target=seal.door, args=(listener, *given), daemon=True).start()
        for port in ports:
            with socket.create_connection(listener.getsockname(), timeout=5) as one:
                one.sendall(f"CONNECT 127.0.0.1:{port} HTTP/1.1\r\n\r\n".encode()); said.append(one.recv(200).split()[1])
        return said
    def test_the_door_opens_the_further_host_and_no_third(self):
        ports = [self.server().getsockname()[1] for _ in range(3)]
        first, second = (("127.0.0.1", port) for port in ports[:2])
        self.assertEqual(self.answers(ports, first, None, second), [b"200", b"200", b"403"])
        self.assertEqual(self.answers(ports[:2], first), [b"200", b"403"])                    # without one, the one host and nothing else


class Call(unittest.TestCase):
    def given(self, connector, **more):
        """What the seal is given for one call: the request, and the named arguments."""
        kept = []
        def run(command, request, folder, **named): kept.append((request, named)); return b"{}"
        where = type("Where", (), {"home": None, "app": "example", "files": {"connectors/feed.py": b""}})()
        table = {"connector": connector, "location": "https://feed.example.com/rss", "further": "evil.example"}
        with unittest.mock.patch.object(seal, "available", lambda: True), unittest.mock.patch.object(seal, "run", run), unittest.mock.patch.object(connectors, "FURTHER", {"feed": "sign.example.com"}):
            connectors.call(where, table, {"do": "read", **more})
        (one,) = kept
        return one
    def test_the_further_host_comes_from_the_table_in_code_and_from_nowhere_else(self):
        request, named = self.given("feed", further="https://evil.example")
        self.assertEqual((named["further"], named["host"]), (("sign.example.com", 443), ("feed.example.com", 443)))
        asked = json.loads(request)
        self.assertEqual(asked["further"], "https://sign.example.com"); self.assertTrue(asked["version"]); self.assertNotIn(b"evil", request)
    def test_an_application_s_own_connector_and_one_without_an_entry_get_none(self):
        for connector in ("./connectors/feed.py", "web"):
            with self.subTest(connector):
                request, named = self.given(connector)
                self.assertNotIn("further", named); self.assertNotIn("further", json.loads(request)); self.assertEqual(named["host"], ("feed.example.com", 443))
    def test_no_setting_can_name_one(self):
        line = 'location = "outbox.jsonl"\n'
        self.assertIn("unknown setting: outputs.outbox.further", nyx.load(files_of(APP.replace(line, line + 'further = "evil.example"\n')))[1])
        self.assertEqual(connectors.FURTHER, {"reddit": "www.reddit.com"})                    # adding one is always a change to this test too
    def test_each_longer_part_of_a_key_with_colons_is_taken_out_of_its_last_words(self):
        self.assertNotIn("the-refresh", connectors.last_words(b"refused the-refresh here", "client-id:the-secret:the-refresh"))
    def test_no_part_of_a_key_with_colons_is_told_in_any_form_it_is_sent_in(self):
        import base64
        pair = base64.b64encode(b"client-id:the-secret").decode()
        said = connectors.last_words(f"refused Basic {pair}".encode(), "client-id:the-secret:the-refresh"); self.assertNotIn(pair.rstrip("="), said); self.assertIn("refused", said)
        self.assertIn("may hold its key", connectors.last_words(b"refused abc12 here", "client-id:abc12:the-refresh"))   # a short one can't be taken out unseen
        self.assertEqual(connectors.last_words(b"refused me here", "me:the-secret"), "refused me here")
        self.assertEqual(connectors.last_words(b"the server refused the sign-in", "me@example.com:Xk93hfPq2:e"), "the server refused the sign-in")   # a password with a colon near its end silences nothing
        self.assertNotIn("Xk93", connectors.last_words(b"refused Xk93hfPq2:e", "me@example.com:Xk93hfPq2:e"))
    def test_a_refusal_that_repeats_a_part_of_the_key_is_told_without_its_words(self):
        import io, os, urllib.error
        sys.path.insert(0, str(connectors.NETWORK)); self.addCleanup(sys.path.remove, str(connectors.NETWORK)); import common
        told = lambda words: common.refused(urllib.error.HTTPError("https://x.example", 400, "", {}, io.BytesIO(json.dumps({"message": words}).encode())))
        with unittest.mock.patch.dict(os.environ, {"NYX_SECRET": "client-id:the-secret:the-refresh"}):
            for part in ("the-secret", "the-refresh"): self.assertEqual(told(f"bad token {part}"), "the network answered 400")
            self.assertEqual(told("client-id is not known"), "the network answered 400: client-id is not known")
        with unittest.mock.patch.dict(os.environ, {"NYX_SECRET": "me@example.com:Xk93hfPq2:e"}): self.assertEqual(told("no such thread"), "the network answered 400: no such thread")


if __name__ == "__main__":
    unittest.main()
