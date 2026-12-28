# SPDX-License-Identifier: AGPL-3.0-only
"""A key that is kept and can't be read now is said to be just that, and never not to be kept."""
import pathlib, re, subprocess, sys, tempfile, threading, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, connect, connectors, engines, keys, run, seal, service, state
import test_codehost
from test_flow import coder

VALUE = "s3cret-value-123"
AWAY = b"Failed to call Decrypt() varlink call. " + VALUE.encode()   # a store that says too much: none of it may be repeated
OTHER = b"Bad credential format. " + VALUE.encode()
WORDS = "the key 'host' is kept, and this computer could not read it now; it is read again by itself"
SHUT = "the key 'host' is kept, and this computer can't open it: keep it anew with nyx key set example host"
CONFIG = {"name": "example", "repo": "owner/example", "code_host": {"connector": "github", "secret": "host"}}
TABLE = {"connector": "mastodon", "location": "https://social.example.com/@name", "secret": "host"}
HOST = {"applications": {"example": {"proposals": "open"}}}


class Unread(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup); root = pathlib.Path(self.dir.name)
        self.home, self.said, self.asked, self.slept = run.Home(root / "config", root / "data"), [None], [], []
        real = subprocess.run
        def store(words, **more):   # in the key store's place: what it says to each asker in turn, and its last word to all after; None is the value
            if words[0] != "systemd-creds": return real(words, **more)
            self.asked.append(words); word = self.said[min(len(self.asked), len(self.said)) - 1]
            if isinstance(word, bytes): raise subprocess.CalledProcessError(1, words, VALUE.encode(), word)
            return subprocess.CompletedProcess(words, 0, (word or VALUE).encode(), b"")
        for where, name, stand_in in ((keys, "MAC", False), (keys.shutil, "which", lambda name: "/usr/bin/" + name), (keys.subprocess, "run", store), (keys.time, "sleep", self.slept.append), (seal, "available", lambda: True), (keys, "TIRED", [0.0]), (keys, "LAST", threading.local())):
            patch = unittest.mock.patch.object(where, name, stand_in); patch.start(); self.addCleanup(patch.stop)
        self.application = types.SimpleNamespace(config=CONFIG, path=root); self.where = connectors.Where(self.home, "example", {})
    def keep(self, app="example", name="host"):
        path = keys.place(self.home, app, name); path.parent.mkdir(parents=True); path.write_text("kept")
    def store(self, *said): self.said = list(said); self.asked.clear(); self.slept.clear(); keys.TIRED[0] = 0.0
    def three(self): return [codehost.missing(self.home, self.application, HOST), codehost.unsigned(self.home, CONFIG, ""), connectors.not_ready(self.where, TABLE)]

    def test_a_store_that_turns_away_until_the_last_wait_gives_the_value(self):
        self.keep(); self.store(*[AWAY] * 6, None)
        self.assertEqual(keys.get(self.home, "example", "host"), VALUE); self.assertEqual(len(self.asked), 7)
        self.store(*[AWAY] * 6, None); self.assertEqual(keys.lacking(self.home, "example", "host"), ""); self.assertEqual(len(self.asked), 7)   # read once
    def test_each_wait_is_a_random_share_between_half_and_the_whole(self):
        self.keep(); seen = set()
        for _ in range(20):
            self.store(AWAY); keys.get(self.home, "example", "host"); self.assertEqual(len(self.slept), 6); seen.add(tuple(self.slept))
            for wait, whole in zip(self.slept, keys.BUSY): self.assertTrue(whole / 2 <= wait <= whole, self.slept)
        self.assertGreater(len(seen), 1)   # not in step
    def test_a_store_that_always_turns_away_is_told_as_a_key_that_is_kept(self):
        self.keep(); self.store(AWAY); self.assertEqual(keys.lacking(self.home, "example", "host"), "unread"); self.assertEqual(len(self.asked), 7)
        self.store(AWAY); self.three(); self.assertEqual((len(self.asked), len(self.slept)), (13, 10))   # each of the three reads it once, and only the first waits in full
        self.assertEqual(self.three(), [("key", WORDS), WORDS, WORDS]); self.assertNotIn("nyx key set example", str(self.three())); self.assertNotIn(VALUE, str(self.three()))
    def test_many_keys_in_a_row_wait_less_and_never_longer_than_others_wait_for_the_lock(self):
        self.assertLess(sum(keys.BUSY) + keys.AGAIN, int(re.search(r"(?m)^WAIT = (\d+)", pathlib.Path(state.__file__).read_text())[1])); self.keep(); self.store(AWAY)
        for _ in range(5): keys.get(self.home, "example", "host")
        self.assertEqual(len(self.slept), 6 + 4 * 2)
        with self.assertRaises(keys.Unavailable): keys.creds("encrypt", value=b"v")
        self.assertEqual(len(self.slept), 14 + 6)   # one that is kept is waited for in full all the same
        keys.TIRED[0] = 0.0; keys.get(self.home, "example", "host"); self.assertEqual(len(self.slept), 20 + 6)   # and so is each after its rest
    def test_a_key_that_cant_be_opened_is_to_be_kept_anew(self):
        self.keep(); self.store(OTHER); self.assertEqual(self.three(), [("key", SHUT), SHUT, SHUT])
        with unittest.mock.patch.object(keys.subprocess, "run", side_effect=subprocess.TimeoutExpired("systemd-creds", 30)): self.assertEqual(keys.lacking(self.home, "example", "host"), "unread")   # no answer says nothing of the key
    def test_what_another_thread_read_meanwhile_changes_neither_the_value_nor_the_reason(self):
        self.keep(); fetch, turn = keys.fetch, []
        def elsewhere(*said):   # another thread reads the same key to its end
            self.store(*said); other = threading.Thread(target=keys.get, args=(self.home, "example", "host")); other.start(); other.join()
        def between(home, app, name, **more):
            try: return fetch(home, app, name, **more)
            finally:
                if threading.current_thread() is threading.main_thread(): elsewhere(*turn)
        with unittest.mock.patch.object(keys, "fetch", between):
            self.store(keys.RENEWED + VALUE); turn[:] = [AWAY]; self.assertIsNone(keys.get(self.home, "example", "host")); self.assertEqual(keys.withheld(self.home, "example", "host"), "renewed")   # a sign-in is never handed out
            self.store(AWAY); turn[:] = [None]; self.assertEqual(keys.lacking(self.home, "example", "host"), "unread")   # a good key is not told as one that can't be opened
        self.store(AWAY); self.assertIsNone(keys.get(self.home, "example", "host")); elsewhere(None); self.assertEqual(keys.withheld(self.home, "example", "host"), "unread")
    def test_a_renewed_sign_in_is_waited_for_in_full_whatever_was_turned_away_before(self):
        self.keep(); self.store(*[AWAY] * 6, "old"); keys.TIRED[0] = keys.time.monotonic() + keys.REST
        with unittest.mock.patch.object(keys, "write") as write: self.assertTrue(keys.replace(self.home, "example", "host", "old", "new"))
        self.assertEqual(len(self.slept), 6); write.assert_called_once()
    def test_only_a_known_answer_says_that_a_key_cant_be_opened(self):
        self.keep()
        with unittest.mock.patch.object(keys.shutil, "which", lambda name: None): self.assertEqual(keys.lacking(self.home, "example", "host"), "unread")   # no key store to ask
        keys.place(self.home, "example", "host").write_text("a" * 32 + " 1")
        for code, word in ((51, "unread"), (36, "unread"), (44, "unopened")):   # a keychain that is locked or may not ask, and one that holds none
            with unittest.mock.patch.object(keys, "MAC", True), unittest.mock.patch.object(keys.subprocess, "run", side_effect=subprocess.CalledProcessError(code, "security", b"", b"no")): self.assertEqual(keys.lacking(self.home, "example", "host"), word)
    def test_no_key_is_told_as_before(self):
        self.assertEqual(keys.lacking(self.home, "example", "host"), "not kept"); self.assertEqual(self.asked, [])
        self.assertEqual(self.three(), [("key", "the key 'host' is not kept on this computer: nyx key set example host"), "the key 'host' is not kept on this computer", "the key 'host' is not on this computer: nyx key set example host"])
    def test_another_failure_is_asked_twice_only(self):
        self.keep(); self.store(OTHER); self.assertEqual(keys.lacking(self.home, "example", "host"), "unopened"); self.assertEqual((len(self.asked), self.slept), (2, [keys.AGAIN]))
        self.store(AWAY, OTHER); self.assertIsNone(keys.get(self.home, "example", "host")); self.assertEqual(len(self.asked), 3)   # once more after it, whatever came before
        self.assertNotIn(VALUE, str(self.three()))
        with self.assertRaises(keys.Unavailable) as raised: keys.fetch(self.home, "example", "host")
        self.assertNotIn(VALUE, str(raised.exception))
    def test_a_token_that_could_not_be_had_a_moment_ago_is_not_told_as_a_missing_key(self):
        self.keep(); self.store(None); self.assertEqual(codehost.unsigned(self.home, CONFIG, ""), WORDS)
        app = {**CONFIG, "code_host": {**CONFIG["code_host"], "app": 99}}
        self.assertEqual(codehost.unsigned(self.home, app, ""), WORDS)   # nor as an App whose token was refused: none was asked for
        with unittest.mock.patch.dict(codehost.UNMADE, {("owner/example", 99): "the code host answered 500"}): self.assertIn("could not be made: the code host answered 500", codehost.unsigned(self.home, app, ""))
    def test_a_sign_in_nyx_renews_keeps_its_own_words(self):
        self.keep(); self.store(keys.RENEWED + VALUE); self.assertEqual(keys.lacking(self.home, "example", "host"), "renewed"); self.assertEqual(len(self.asked), 1)
        for said in (connectors.not_ready(self.where, TABLE), codehost.missing(self.home, self.application, HOST)[1]):
            self.assertIn("handed to that one alone", said); self.assertNotIn(VALUE, said)
        self.store("another"); self.assertEqual(keys.lacking(self.home, "example", "host"), "")   # the owner kept a plain key since
        self.store(AWAY); self.assertEqual(keys.lacking(self.home, "example", "host"), "unread")
    def test_an_effect_whose_key_cant_be_read_is_known_not_to_be_sent(self):
        self.keep()
        with unittest.mock.patch.object(seal, "run") as sealed:
            for said in ((AWAY,), (None, AWAY)):   # at the look before it, and between that look and the start
                self.store(*said)
                with self.assertRaises(connectors.NotNow) as raised: connectors.act(self.where, TABLE, "id-1", {})
                self.assertEqual(str(raised.exception), WORDS)
        sealed.assert_not_called()
    def test_an_engine_whose_key_cant_be_read_says_so_and_its_key_is_not_asked_for_again(self):
        setting = {"kind": "model", "runs": "outside", "url": "https://127.0.0.1:1", "model": "m", "key": "host", "monthly_cap": 5}
        model = engines.available({"engines": {"far": setting}}, self.home)["far"]
        with self.assertRaises(engines.NotAsked) as raised: model.ask("system", [])
        self.assertIn("doesn't hold the engine's key", str(raised.exception))
        self.keep(engines.OWNERS); self.store(AWAY)
        with self.assertRaises(engines.NotAsked) as raised: model.ask("system", [])
        self.assertEqual(str(raised.exception), WORDS)
        (self.home.config / "host.toml").write_text('owner = "the-owner"\n' + connect.table("far", setting)); questions = []
        with self.assertRaises(connect.Refused) as raised: connect.engine(self.home, "far", say=questions.append, secret=lambda question: questions.append(question) or "new")
        self.assertEqual((str(raised.exception), questions), (WORDS, []))
    def test_a_first_connection_looks_at_the_key_before_it_asks_or_tries_and_writes_over_one_that_cant_be_opened(self):
        (self.home.config).mkdir(parents=True); (self.home.config / "host.toml").write_text('owner = "the-owner"\n'); did = []
        name, setting = next((name, one) for name, one in connect.KNOWN.items() if "key" in one)
        go = lambda: connect.engine(self.home, name, model="m", cap=5, say=did.append, secret=lambda question: did.append("asked") or "new", tried=lambda *_: did.append("tried") or "")
        self.keep(engines.OWNERS, setting["key"]); self.store(AWAY)
        with self.assertRaises(connect.Refused) as raised: go()
        self.assertIn("read again by itself", str(raised.exception)); self.assertEqual(did, [])
        self.store(OTHER)
        with unittest.mock.patch.object(keys, "put") as put: go()
        def kept_meanwhile(*_): self.store("the owner's newer one"); return ""
        with unittest.mock.patch.object(keys, "put") as again, unittest.mock.patch.object(connect, "renewed", side_effect=connect.Refused("no room")), self.assertRaises(connect.Refused):
            self.store(OTHER); (self.home.config / "host.toml").write_text('owner = "the-owner"\n')
            connect.engine(self.home, name, model="m", cap=5, say=lambda _: None, secret=lambda question: "new", tried=kept_meanwhile)
        self.assertEqual([call.args[3] for call in again.call_args_list], ["new", "the owner's newer one"])   # put back, not dropped
        self.assertEqual([one for one in did if one in ("asked", "tried")], ["asked", "tried"]); self.assertEqual(put.call_args.args[2:], (setting["key"], "new"))


Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in {**vars(test_codehost.Fixture), **vars(test_codehost.CodeHost)}.items() if not name.startswith("test_")})


class Shown(Fixture):
    def test_what_waits_for_a_key_that_cant_be_read_doesnt_ask_for_it_again(self):
        self.token = None; self.flow(coder); (item,) = service.needs(self.home)
        self.assertIn("nyx key set example host_token", str(item["need"]))
        path = keys.place(self.home, "example", "host_token"); path.parent.mkdir(parents=True); path.write_text("kept")
        with unittest.mock.patch.object(codehost, "lacking", lambda *_: ("key", keys.told("example", "host_token", "unread"))): items = service.needs(self.home)
        self.assertEqual([one for one in items if one["need"]["yours"]], [])   # nothing is asked of the owner
        with unittest.mock.patch.object(codehost, "lacking", lambda *_: ("key", keys.told("example", "host_token", "unopened"))): (item,) = service.needs(self.home)
        self.assertTrue(item["need"]["yours"]); self.assertIn("can't open it", item["need"]["ask"]); self.assertIn("nyx key set example host_token", str(item["need"]["options"]))


if __name__ == "__main__":
    unittest.main()
