# SPDX-License-Identifier: AGPL-3.0-only
"""A key that is kept and can't be read now is said to be just that, and never not to be kept."""
import pathlib, subprocess, sys, tempfile, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, connect, connectors, engines, keys, run, seal, service
import test_codehost
from test_flow import coder

VALUE = "s3cret-value-123"
AWAY = b"Failed to call Decrypt() varlink call. " + VALUE.encode()   # a store that says too much: none of it may be repeated
OTHER = b"Bad credential format. " + VALUE.encode()
WORDS = "the key 'host' is kept, and this computer could not read it now; it is read again by itself. If this stays so, keep it anew with `nyx key set`"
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
        for where, name, stand_in in ((keys, "MAC", False), (keys.shutil, "which", lambda name: "/usr/bin/" + name), (keys.subprocess, "run", store), (keys.time, "sleep", self.slept.append), (seal, "available", lambda: True)):
            patch = unittest.mock.patch.object(where, name, stand_in); patch.start(); self.addCleanup(patch.stop)
        self.application = types.SimpleNamespace(config=CONFIG, path=root); self.where = connectors.Where(self.home, "example", {})
    def keep(self, app="example", name="host"):
        path = keys.place(self.home, app, name); path.parent.mkdir(parents=True); path.write_text("kept")
    def store(self, *said): self.said = list(said); self.asked.clear(); self.slept.clear()
    def three(self): return [codehost.missing(self.home, self.application, HOST), codehost.unsigned(self.home, CONFIG, ""), connectors.not_ready(self.where, TABLE)]

    def test_a_store_that_turns_away_until_the_last_wait_gives_the_value(self):
        self.keep(); self.store(*[AWAY] * 4, None)
        self.assertEqual(keys.get(self.home, "example", "host"), VALUE); self.assertEqual(len(self.asked), 5)
        self.store(*[AWAY] * 4, None); self.assertEqual(keys.lacking(self.home, "example", "host"), ""); self.assertEqual(len(self.asked), 5)   # read once
    def test_each_wait_is_a_random_share_between_half_and_the_whole(self):
        self.keep(); seen = set()
        for _ in range(20):
            self.store(AWAY); keys.get(self.home, "example", "host"); self.assertEqual(len(self.slept), 4); seen.add(tuple(self.slept))
            for wait, whole in zip(self.slept, (1, 2, 4, 8)): self.assertTrue(whole / 2 <= wait <= whole, self.slept)
        self.assertGreater(len(seen), 1)   # not in step
    def test_a_store_that_always_turns_away_is_told_as_a_key_that_is_kept(self):
        self.keep(); self.store(AWAY); self.assertEqual(keys.lacking(self.home, "example", "host"), "unread"); self.assertEqual(len(self.asked), 5)
        self.store(AWAY); self.three(); self.assertEqual(len(self.asked), 15)   # each of the three reads it once
        self.assertEqual(self.three(), [("key", WORDS), WORDS, WORDS]); self.assertNotIn("nyx key set example", str(self.three())); self.assertNotIn(VALUE, str(self.three()))
    def test_no_key_is_told_as_before(self):
        self.assertEqual(keys.lacking(self.home, "example", "host"), "not kept"); self.assertEqual(self.asked, [])
        self.assertEqual(self.three(), [("key", "the key 'host' is not kept on this computer: nyx key set example host"), "the key 'host' is not kept on this computer", "the key 'host' is not on this computer: nyx key set example host"])
    def test_another_failure_is_asked_twice_only(self):
        self.keep(); self.store(OTHER); self.assertEqual(keys.lacking(self.home, "example", "host"), "unread"); self.assertEqual((len(self.asked), self.slept), (2, [keys.AGAIN]))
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


Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in {**vars(test_codehost.Fixture), **vars(test_codehost.CodeHost)}.items() if not name.startswith("test_")})


class Shown(Fixture):
    def test_what_waits_for_a_key_that_cant_be_read_doesnt_ask_for_it_again(self):
        self.token = None; self.flow(coder); (item,) = service.needs(self.home)
        self.assertIn("nyx key set example host_token", str(item["need"]))
        path = keys.place(self.home, "example", "host_token"); path.parent.mkdir(parents=True); path.write_text("kept")
        (item,) = service.needs(self.home)
        self.assertIn("the key 'host_token' is kept, and this computer could not read it now", item["need"]["ask"]); self.assertNotIn("key set example", str(item["need"]))


if __name__ == "__main__":
    unittest.main()
