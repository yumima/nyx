# SPDX-License-Identifier: AGPL-3.0-only
"""A failure says its cause: a coding engine's own last line, and the last words of a connector's program."""
import pathlib, subprocess, sys, tempfile, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, connectors, engines, keys, ledger, run, seal, service
import test_path
from test_path import APP

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests

BROKEN = 'import sys, urllib.error\nprint("a warning", file=sys.stderr)\nraise urllib.error.HTTPError("u", 404, "Not Found", {}, None)\n'
QUIET = "raise SystemExit(3)\n"
TELLS = 'import os\nkey = os.environ["NYX_SECRET"]\nraise SystemExit("refused " + key + " and " + key.partition(":")[2] + "x" * 300)\n'
KEY = "me:pass-word"


class Engine(unittest.TestCase):
    def fails(self, script):
        with tempfile.TemporaryDirectory() as top:
            folder = pathlib.Path(top) / "task"; folder.mkdir()
            with self.assertRaises(engines.Failed) as failed:
                engines.coding({"command": ["sh", "-c", script]})("example", "builder", "do it", [], folder)
        return str(failed.exception)
    def test_its_last_line_is_said_and_where_there_are_two_both_are(self):
        self.assertEqual(self.fails("echo a rule is odd >&2; echo working; echo the limit is reached; exit 1"), "the coding engine ended with 1: the limit is reached; and on its error output: a rule is odd")
        self.assertEqual(self.fails("echo the limit is reached; exit 1"), "the coding engine ended with 1: the limit is reached")
        self.assertEqual(self.fails("echo not signed in >&2; exit 3"), "the coding engine ended with 3: not signed in")
        self.assertEqual(self.fails("exit 2"), "the coding engine ended with 2")
    def test_both_fit_one_line_of_the_ledger(self):
        for one, other in ((300, 300), (300, 20), (20, 300)):
            said = self.fails(f"echo {'a' * one}; echo {'b' * other} >&2; exit 1")
            self.assertLessEqual(len(said), ledger.LONGEST); self.assertGreaterEqual(min(said.count("a" * 20), said.count("b" * 20)), 1)
    def test_the_last_line_is_the_last_however_much_was_said(self):
        with unittest.mock.patch.object(engines, "LONGEST_SAID", 10):
            self.assertEqual(self.fails("echo a long beginning; echo the limit is reached; exit 1"), "the coding engine ended with 1: the limit is reached")


class Words(unittest.TestCase):
    def test_no_form_of_a_key_is_told(self):
        secret = "me:p/ss w\u00f6rd+1"
        import base64, urllib.parse
        for form in (secret, secret[3:], repr(secret), urllib.parse.quote(secret), urllib.parse.quote_plus(secret[3:]), "Basic " + base64.b64encode(secret.encode()).decode()):
            said = connectors.last_words(f"refused {form} here".encode(), secret)
            self.assertIn("…", said, form); self.assertNotIn("ss", said); self.assertTrue(said.startswith("refused "))
            self.assertNotIn(base64.b64encode(secret.encode()).decode()[:8], said)
    def test_a_short_password_withholds_the_whole_line(self):
        self.assertEqual(connectors.last_words(b"login failed for abc12", "me:abc12"), "its last words may hold its key, and are not told")
        self.assertEqual(connectors.last_words(b"login failed", "me:abc12"), "login failed")
    def test_an_address_is_taken_out_and_a_reason_the_ledger_refuses_leaves_the_result(self):
        address = "me" + "@" + "customer.example"
        self.assertEqual(connectors.last_words(f"LOGIN failed for {address}".encode()), "LOGIN failed for …")
        with tempfile.TemporaryDirectory() as top:
            home = run.Home(pathlib.Path(top) / "config", pathlib.Path(top) / "data"); home.data.mkdir()
            run.record(home, app="example", stage="read", result="skipped", reason=f"no {address}")
            line = service.log(home, limit=None)[-1]
        self.assertEqual(line["result"], "skipped"); self.assertIn("its reason is not told", line["reason"]); self.assertNotIn(address, line["reason"])


class Connector(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        def unsealed(command, request, folder, env=None, host=None, timeout=120):   # in the seal's place, so that this runs where nothing can be sealed
            return subprocess.run([sys.executable, *command[1:]], input=request, cwd=folder, env=env, capture_output=True, timeout=timeout, check=True).stdout
        for module, name, stand_in in ((seal, "available", lambda: True), (seal, "run", unsealed), (keys, "get", lambda home, app, name: KEY)):
            patch = unittest.mock.patch.object(module, name, stand_in); patch.start(); self.addCleanup(patch.stop)
        folder = self.app / ".nyx/connectors"; folder.mkdir()
        for name, program in (("broken", BROKEN), ("quiet", QUIET), ("tells", TELLS)): (folder / f"{name}.py").write_text(program)
        self.commit("its own connectors")
        self.where = run.applications(self.home)["example"].where(self.home)
    def table(self, name, **more): return {"connector": f"./connectors/{name}.py", "location": "https://example.com/", **more}
    def settings(self, text): (self.app / ".nyx/app.toml").write_text(text); self.commit("other settings")
    def broken_output(self): self.settings(APP.replace('connector = "file"', 'connector = "./connectors/broken.py"'))
    def unread(self, table):
        with self.assertRaises(connectors.NotReady) as raised: connectors.read(self.where, table)
        return str(raised.exception)

    def test_a_connector_that_ended_says_its_last_line_or_that_it_said_nothing(self):
        said = self.unread(self.table("broken"))
        self.assertIn("HTTP Error 404: Not Found", said); self.assertNotIn("a warning", said)
        self.assertEqual(self.unread(self.table("quiet")), "its connector ended with 3 and said nothing")
    def test_its_last_words_hold_no_key_and_are_cut_and_printable(self):
        said = self.unread(self.table("tells", secret="post_key"))
        self.assertTrue(said.startswith("refused … and …xxx"), said); self.assertEqual(len(said), 200); self.assertNotIn("pass-word", said)
        self.assertEqual(connectors.last_words(b"one\n\x1b[31mtwo\x07\n \n"), "[31mtwo")
    def test_a_connector_with_no_answer_to_check_cant_say_and_nyxs_own_was_not_signed_in(self):
        self.assertIsNone(connectors.check(self.where, self.table("quiet")))
        with unittest.mock.patch.object(connectors, "call", side_effect=connectors.Ended("HTTP Error 401: Unauthorized")), self.assertRaises(connectors.NotReady) as raised:
            connectors.check(self.where, {"connector": "mastodon", "location": "https://social.example/@me"})
        self.assertNotIsInstance(raised.exception, connectors.Ended); self.assertEqual(str(raised.exception), "the sign-in failed: HTTP Error 401: Unauthorized")
    def test_the_owner_who_connects_an_application_reads_the_cause(self):
        self.settings(APP + '[sources.news]\nconnector = "./connectors/broken.py"\nlocation = "https://example.com/"\n')
        said = []
        self.assertEqual(connect.application(self.home, "example", said.append), 1)
        (line,) = [line for line in said if "source news" in line]
        self.assertIn("not connected: ", line); self.assertIn("HTTP Error 404: Not Found", line); self.assertNotIn("CalledProcessError", line)
    def test_an_effect_whose_taking_back_ended_is_unknown_and_never_held(self):
        item = self.waiting(); self.assertEqual(self.yes(item)["result"], "done")
        self.broken_output()
        answer = service.undo(self.home, item["id"], "the-owner")
        self.assertEqual(answer["result"], "unknown"); self.assertIn("HTTP Error 404: Not Found", answer["reason"])
        self.assertEqual(service.item(self.home, item["id"])["status"], "unknown")
    def test_an_effect_whose_connector_ended_is_unknown(self):
        self.broken_output()
        self.assertEqual(self.yes(self.waiting())["result"], "unknown")


if __name__ == "__main__":
    unittest.main()
