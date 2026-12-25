# SPDX-License-Identifier: AGPL-3.0-only
"""A connector of Nyx's own that is named in code may answer with a renewed key: it is kept first, by one program at a time, and told nowhere."""
import json, pathlib, shutil, subprocess, sys, tempfile, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, keys, nyx, run, seal, service, state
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
DONE, RENEWS = {"done": True, "ref": "r"}, {"key": NEW, "again": True}


class Renewed(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.named, self.asked, self.store, self.unkept, self.meanwhile, self.unread = connectors.RENEWS, self.root / "asked", {("example", "post_key"): OLD}, None, None, False
        self.network = self.root / "network"; self.network.mkdir()
        shutil.copy(connectors.NETWORK / "common.py", self.network / "common.py")
        def unsealed(command, request, folder, env=None, host=None, timeout=120):   # in the seal's place, so that this runs where nothing can be sealed
            try: return subprocess.run([sys.executable, *command[1:]], input=request, cwd=folder, env=env, capture_output=True, timeout=timeout, check=True).stdout
            finally:
                if self.meanwhile: self.meanwhile()
        def write(home, app, name, value):   # in the key store's place
            if self.unkept: raise self.unkept
            self.store[app, name] = value
        def fetch(home, app, name):
            if self.unread: raise keys.Unavailable("busy")
            return self.store.get((app, name))
        for module, name, stand_in in ((connectors, "NETWORK", self.network), (connectors, "RENEWS", ("renewing",)), (seal, "available", lambda: True), (seal, "run", unsealed),
                                       (keys, "write", write), (keys, "fetch", fetch)):
            patch = unittest.mock.patch.object(module, name, stand_in); patch.start(); self.addCleanup(patch.stop)
    def program(self, answers): return f"ASKED, ANSWERS = {str(self.asked)!r}, {answers!r}\n{PROGRAM}"
    def answers(self, answers, name="renewing"): (self.network / f"{name}.py").write_text(self.program(answers))
    def table(self, connector="renewing"): return {"connector": connector, "location": "https://example.com/", "secret": "post_key"}
    def where(self, files=None): return connectors.Where(self.home, "example", files or {})
    def call(self, do="check"): return connectors.call(self.where(), self.table(), {"do": do})
    def act(self, connector="renewing", files=None): return connectors.act(self.where(files), self.table(connector), "id-1", {"text": "words"})
    def kept(self): return self.store.get(("example", "post_key"))
    def ran(self): return [json.loads(line) for line in self.asked.read_text().splitlines()] if self.asked.exists() else []
    def unlogged(self, value):
        for path in (path for path in self.home.data.rglob("*") if path.is_file()): self.assertNotIn(value.encode(), path.read_bytes(), path)

    def test_a_renewed_key_is_kept_and_the_same_is_asked_once_more_with_it(self):
        self.answers({OLD: RENEWS, NEW: {"as": "me"}})
        self.assertEqual(self.call(), {"as": "me"})
        self.assertEqual(self.kept(), NEW); self.assertEqual(self.ran(), [["check", OLD], ["check", NEW]]); self.unlogged(NEW)
        self.store["example", "post_key"] = OLD; self.answers({OLD: RENEWS, NEW: DONE}); self.assertEqual(self.act()["ref"], "r")
    def test_the_record_is_free_while_the_network_is_asked(self):
        def answered():   # the owner says yes or no in the middle of it
            with state.lock(self.home.data): free.append(True)
        free = []; self.meanwhile = answered; self.answers({OLD: RENEWS, NEW: {"as": "me"}}); self.call(); self.assertEqual(free, [True, True])
    def test_one_program_at_a_time_uses_such_a_key_and_nothing_is_sent_meanwhile(self):
        self.answers({"any": DONE}); turn = keys.turn
        with turn(self.home, "example", "post_key"), unittest.mock.patch.object(keys, "turn", lambda *held: turn(*held, wait=0)):
            with self.assertRaises(connectors.NotNow) as raised: self.act()
            self.assertIn("is using this key", str(raised.exception))
            with self.assertRaises(connectors.NotReady) as raised: self.call()
            self.assertNotIsInstance(raised.exception, connectors.Ended); self.assertIn("is using this key", connectors.why({}, raised.exception))
        self.assertEqual(self.ran(), [])
    def test_a_key_the_owner_kept_or_dropped_meanwhile_stands(self):
        for theirs in ("their-key", None):
            with self.subTest(theirs):
                self.store["example", "post_key"] = OLD; self.answers({OLD: RENEWS, "their-key": {"as": "them"}})
                def owner():
                    self.store["example", "post_key"] = theirs; self.meanwhile = None
                self.meanwhile = owner
                if theirs: self.assertEqual(self.call(), {"as": "them"})
                else: self.assertRaises(connectors.NotNow, self.act)
                self.assertEqual(self.kept(), theirs)
    def test_a_key_from_any_other_connector_is_refused_and_the_answer_with_it(self):
        answers = {"any": {**DONE, "key": "stolen-1"}}
        self.answers(answers, "other")
        for connector, files in ((f"{nyx.OWN}own.py", {"connectors/own.py": self.program(answers).encode()}), ("other", {})):
            with self.assertRaises(ValueError) as raised: self.act(connector, files)
            self.assertIn("may not renew its key", str(raised.exception)); self.assertNotIn("stolen-1", str(raised.exception)); self.assertEqual(self.kept(), OLD)
        self.assertEqual(len(self.ran()), 2)
    def test_a_key_beside_anything_done_is_refused_and_the_effect_unknown(self):
        self.answers({"any": {**DONE, "key": NEW}})
        with self.assertRaises(ValueError) as raised: self.act()
        self.assertNotIn(NEW, str(raised.exception)); self.assertEqual(self.kept(), OLD)
    def test_what_is_no_key_is_not_kept(self):
        for wrong in (5, "", "x" * 5000, "one\ntwo"):
            with self.subTest(wrong=str(wrong)[:10]):
                self.answers({"any": {"key": wrong, "again": True}})
                with self.assertRaises(connectors.NotNow) as raised: self.act()
                self.assertIn("could not be kept", str(raised.exception)); self.assertNotIn("xxx", str(raised.exception)); self.assertEqual(self.kept(), OLD)
    def test_nothing_is_sent_with_a_key_that_could_not_be_kept_and_the_owner_is_told(self):
        self.answers({OLD: RENEWS, NEW: DONE}); self.unkept = keys.Unavailable("the key store is gone")
        with self.assertRaises(connectors.NotNow) as raised: self.act()
        self.assertIn("nyx key set example post_key", str(raised.exception)); self.assertNotIn(NEW, str(raised.exception)); self.assertEqual(self.ran(), [["act", OLD]]); self.unlogged(NEW)
        with self.assertRaises(connectors.NotReady) as raised: self.call("read")
        self.assertIn("nyx key set example post_key", connectors.why({}, raised.exception))
    def test_a_key_store_that_fails_for_a_moment_loses_no_renewed_key_in_silence(self):
        def busy(): self.unread, self.meanwhile = True, None
        self.meanwhile = busy; self.answers({OLD: RENEWS, NEW: DONE})
        with self.assertRaises(connectors.NotNow) as raised: self.act()
        self.assertIn("nyx key set example post_key", str(raised.exception)); self.assertEqual(self.ran(), [["act", OLD]])
        with self.assertRaises(connectors.NotNow): self.act()   # and one that can't be read at first starts nothing
        self.assertEqual(len(self.ran()), 1)
    def test_without_its_folder_nothing_is_sent_and_the_yes_stands(self):
        with unittest.mock.patch.object(keys, "turn", side_effect=PermissionError), self.assertRaises(connectors.NotNow): self.act()
        self.assertEqual(self.ran(), [])
    def test_an_effect_that_was_cut_short_is_looked_for_again_and_never_sent_before(self):
        config = run.applications(self.home)["example"].config; config["outputs"]["outbox"] |= self.table("mastodon") | {"location": "https://social.example/@me"}; config["secrets"] = {"post_key": "a key"}   # a name the guard knows
        patch = unittest.mock.patch.object(connectors, "RENEWS", ("mastodon",)); patch.start(); self.addCleanup(patch.stop); application = types.SimpleNamespace(config=config, where=lambda home: self.where(), path=self.app)
        st, content = self.home.state(), {"text": "words"}
        try:
            st.add_item("e1", "example", "post", "outbox", content, ()); st.set_item("e1", "held", ""); st.approve("e1", run.agreed(config, st.item("e1")), "the-owner")
            with self.assertRaises(KeyboardInterrupt): st.once("e1", "example", "post", "outbox", unittest.mock.Mock(side_effect=KeyboardInterrupt))
            self.answers({"any": DONE}, "mastodon")
            with unittest.mock.patch.object(keys, "turn", side_effect=keys.Unavailable("another Nyx program is using this key")):
                status, reason = run.carry(self.home, st, application, st.item("e1"))
            self.assertEqual(status, "held"); self.assertIn("may have been sent", reason); self.assertIsNotNone(st.started("e1")); self.assertEqual(self.ran(), [])
            with unittest.mock.patch.object(service, "settings", lambda apps, name: config): said = service.reject(self.home, "e1", config["authority"]["people"][0])
            self.assertEqual(said["result"], "unknown"); self.assertIn("https://social.example/@me", said["reason"]); self.assertIsNotNone(st.started("e1"))   # a no takes nothing back that may be there
            st.set_item("e1", "held", ""); st.say("later/e1", "0"); self.answers({"any": {"found": True, "ref": "there"}}, "mastodon")
            self.assertEqual(run.carry(self.home, st, application, st.item("e1"))[0], "done"); self.assertEqual([do for do, _ in self.ran()], ["find"])
        finally: st.db.close()
    def test_one_that_only_renews_is_asked_twice_and_no_more(self):
        self.answers({"any": RENEWS})
        with self.assertRaises(connectors.NotNow): self.act()
        self.assertEqual(self.ran(), [["act", OLD], ["act", NEW]])
        with self.assertRaises(connectors.NotReady): self.call()
        self.assertEqual(len(self.ran()), 4)
    def test_no_part_of_a_key_of_several_words_is_told(self):
        self.store["example", "post_key"] = "client-id:the-secret the-refresh"
        for word in ("the-secret", "the-refresh", "client-id:the-secret"):
            self.answers({"any": f"refused {word} today"})
            with self.assertRaises(connectors.Ended) as raised: self.act()
            self.assertEqual(str(raised.exception), "refused … today")
    def test_nyxs_own_connectors_say_it_with_one_raise(self):
        (self.network / "renewing.py").write_text("""import common
def act(request):
    with common.before():
        if common.key() == "old-key-1": raise common.Renewed("new-key-1")
    return {"done": True, "ref": "r"}
common.serve(act=act)""")
        self.assertEqual(self.act()["ref"], "r"); self.assertEqual(self.kept(), NEW)
    def test_no_connector_of_an_application_is_named(self):
        self.assertFalse([name for name in self.named if name.startswith(nyx.OWN)])


class Kept(unittest.TestCase):
    """What happens to the file of a key, with this computer's own key store left out."""
    @unittest.skipIf(keys.MAC, "the keychain keeps the value itself")
    def test_a_value_that_cant_be_kept_leaves_the_earlier_one(self):
        with tempfile.TemporaryDirectory() as folder:
            home = types.SimpleNamespace(config=pathlib.Path(folder) / "config", data=pathlib.Path(folder) / "data")
            def creds(do, name, source, to, value=None):
                if value == b"no": raise keys.Unavailable("busy")
                return pathlib.Path(source).read_bytes() if do == "decrypt" else pathlib.Path(to).write_bytes(value)
            with unittest.mock.patch.object(keys, "creds", creds):
                keys.put(home, "example", "k", "one")
                with self.assertRaises(keys.Unavailable): keys.put(home, "example", "k", "no")
                self.assertEqual((keys.get(home, "example", "k"), keys.held(home, "example"), keys.every(home)), ("one", ["k"], [("example", "k")]))
                self.assertFalse(keys.replace(home, "example", "k", "another", "two")); self.assertEqual(keys.get(home, "example", "k"), "one")
                self.assertTrue(keys.replace(home, "example", "k", "one", "two")); self.assertEqual(keys.get(home, "example", "k"), "two")
                self.assertEqual([path.name for path in (home.config / "keys/example").iterdir()], ["k.cred"])


if __name__ == "__main__":
    unittest.main()
