# SPDX-License-Identifier: AGPL-3.0-only
"""A failure says its cause: a coding engine's own last line, and the last words of a connector's program."""
import pathlib, subprocess, sys, tempfile, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, connectors, engines, keys, run, seal, service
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
    def test_its_own_last_line_comes_first_and_what_it_said_aside_is_called_so(self):
        self.assertEqual(self.fails("echo a rule is odd >&2; echo working; echo the limit is reached; exit 1"), "the coding engine ended with 1: the limit is reached; aside: a rule is odd")
        self.assertEqual(self.fails("echo the limit is reached; exit 1"), "the coding engine ended with 1: the limit is reached")
        self.assertEqual(self.fails("echo not signed in >&2; exit 3"), "the coding engine ended with 3; aside: not signed in")
        self.assertEqual(self.fails("exit 2"), "the coding engine ended with 2")
    def test_each_of_the_two_is_cut(self):
        self.assertEqual(self.fails(f"echo {'a' * 300}; echo {'b' * 300} >&2; exit 1"), f"the coding engine ended with 1: {'a' * 200}; aside: {'b' * 200}")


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
