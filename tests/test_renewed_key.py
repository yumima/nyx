# SPDX-License-Identifier: AGPL-3.0-only
"""A connector of Nyx's own that is named in code may answer with a renewed key: it is kept first, under the one lock, and told nowhere."""
import fcntl, json, pathlib, shutil, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, keys, nyx, seal, state
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests

PROGRAM = '''import json, os, sys
request, key = json.load(sys.stdin), os.environ["NYX_SECRET"]
with open(ASKED, "a") as handle: handle.write(json.dumps([request["do"], key]) + "\\n")
answer = ANSWERS.get(key, ANSWERS.get("any"))
if isinstance(answer, str): raise SystemExit(answer)
json.dump(answer, sys.stdout)
'''   # it answers by the key it was given; words in an answer's place are its last ones
OLD, NEW = "old-key-1", "new-key-1"
DONE = {"done": True, "ref": "r"}


class Renewed(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.named, self.asked, self.store, self.unkept = connectors.RENEWS, self.root / "asked", {("example", "post_key"): OLD}, None
        self.network = self.root / "network"; self.network.mkdir()
        shutil.copy(connectors.NETWORK / "common.py", self.network / "common.py")
        def unsealed(command, request, folder, env=None, host=None, timeout=120):   # in the seal's place, so that this runs where nothing can be sealed
            return subprocess.run([sys.executable, *command[1:]], input=request, cwd=folder, env=env, capture_output=True, timeout=timeout, check=True).stdout
        def put(home, app, name, value):
            with open(home.data / "lock", "w") as handle, self.assertRaises(BlockingIOError):   # whoever keeps a key holds the one lock
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if self.unkept: raise self.unkept
            self.store[app, name] = value
        for module, name, stand_in in ((connectors, "NETWORK", self.network), (connectors, "RENEWS", ("renewing",)), (seal, "available", lambda: True), (seal, "run", unsealed),
                                       (keys, "put", put), (keys, "get", lambda home, app, name: self.store.get((app, name)))):
            patch = unittest.mock.patch.object(module, name, stand_in); patch.start(); self.addCleanup(patch.stop)
    def program(self, answers): return f"ASKED, ANSWERS = {str(self.asked)!r}, {answers!r}\n{PROGRAM}"
    def answers(self, answers, name="renewing"): (self.network / f"{name}.py").write_text(self.program(answers))
    def table(self, connector="renewing"): return {"connector": connector, "location": "https://example.com/", "secret": "post_key"}
    def where(self, files=None): return connectors.Where(self.home, "example", files or {})
    def call(self, do="check"): return connectors.call(self.where(), self.table(), {"do": do})
    def act(self, connector="renewing", files=None): return connectors.act(self.where(files), self.table(connector), "id-1", {"text": "words"})
    def kept(self): return self.store["example", "post_key"]
    def ran(self): return [json.loads(line) for line in self.asked.read_text().splitlines()]
    def unlogged(self, value):
        files = [path for path in self.home.data.rglob("*") if path.is_file()]
        self.assertTrue(files)
        for path in files: self.assertNotIn(value.encode(), path.read_bytes(), path)

    def test_a_renewed_key_is_kept_and_the_same_is_asked_once_more_with_it(self):
        self.answers({OLD: {"key": NEW, "again": True}, NEW: {"as": "me"}})
        self.assertEqual(self.call(), {"as": "me"})
        self.assertEqual(self.kept(), NEW); self.assertEqual(self.ran(), [["check", OLD], ["check", NEW]])
        self.unlogged(NEW)
    def test_a_key_beside_a_finished_result_is_kept_and_not_handed_on(self):
        self.answers({"any": {**DONE, "key": NEW}})
        self.assertEqual(self.act()["ref"], "r")
        self.assertEqual(self.kept(), NEW); self.assertEqual(self.ran(), [["act", OLD]])
        self.assertEqual(self.call("act"), DONE)
    def test_it_is_kept_under_the_lock_wherever_the_caller_is(self):   # `put` in setUp looks at the lock
        self.answers({OLD: {"key": NEW, "again": True}, NEW: {"as": "me"}})
        def renews():
            self.store["example", "post_key"] = OLD
            self.assertEqual(self.call(), {"as": "me"}); self.assertEqual(self.kept(), NEW)
        renews()
        with state.lock(self.home.data):
            renews()
            with state.away(self.home.data): renews()
            renews()
    def test_a_lock_another_holds_is_said_and_nothing_is_asked(self):
        self.answers({"any": DONE}); self.home.data.mkdir(parents=True, exist_ok=True)
        with open(self.home.data / "lock", "w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            with self.assertRaises(connectors.NotReady) as raised: self.act()
        self.assertNotIsInstance(raised.exception, connectors.Ended); self.assertIn("another Nyx command is at work", str(raised.exception))
        self.assertFalse(self.asked.exists())
    def test_a_key_from_any_other_connector_is_refused_and_the_answer_with_it(self):
        answers = {"any": {**DONE, "key": "stolen-1"}}
        self.answers(answers, "other")
        for connector, files in ((f"{nyx.OWN}own.py", {"connectors/own.py": self.program(answers).encode()}), ("other", {})):
            with self.assertRaises(ValueError) as raised: self.act(connector, files)
            self.assertIn("may not renew its key", str(raised.exception)); self.assertNotIn("stolen-1", str(raised.exception))
            self.assertEqual(self.kept(), OLD)
        self.assertEqual(len(self.ran()), 2)
    def test_what_is_no_key_is_not_kept(self):
        for wrong in (5, "", "x" * 5000, "one\ntwo"):
            for beside, raises in (({"again": True}, connectors.NotNow), (DONE, connectors.Ended)):
                with self.subTest(wrong=str(wrong)[:10], raises=raises.__name__):
                    self.answers({"any": {**beside, "key": wrong}})
                    with self.assertRaises(raises) as raised: self.act()
                    self.assertIn("could not be kept", str(raised.exception)); self.assertNotIn("xxx", str(raised.exception))
                    self.assertEqual(self.kept(), OLD)
    def test_nothing_is_sent_with_a_key_that_could_not_be_kept(self):
        self.answers({OLD: {"key": NEW, "again": True}, NEW: DONE}); self.unkept = keys.Unavailable("the key store is gone")
        with self.assertRaises(connectors.NotNow) as raised: self.act()
        self.assertIn("nyx key set example post_key", str(raised.exception)); self.assertNotIn(NEW, str(raised.exception))
        self.assertEqual(self.ran(), [["act", OLD]]); self.unlogged(NEW)
    def test_one_that_only_renews_is_asked_twice_and_no_more(self):
        self.answers({"any": {"key": NEW, "again": True}})
        with self.assertRaises(connectors.NotNow): self.act()
        self.assertEqual(self.ran(), [["act", OLD], ["act", NEW]])
        with self.assertRaises(connectors.Ended): self.call()
        self.assertEqual(len(self.ran()), 4)
    def test_no_word_of_a_key_of_several_is_told(self):
        self.store["example", "post_key"] = "first-word second-word"
        for word in ("first-word", "second-word"):
            self.answers({"any": f"refused {word} today"})
            with self.assertRaises(connectors.Ended) as raised: self.act()
            self.assertEqual(str(raised.exception), "refused … today")
    def test_no_connector_of_an_application_is_named(self):
        self.assertFalse([name for name in self.named if name.startswith(nyx.OWN)])


if __name__ == "__main__":
    unittest.main()
