# SPDX-License-Identifier: AGPL-3.0-only
"""An effect whose start was cut short, a key no connector may hand over, and what the file of a key goes through."""
import pathlib, sys, tempfile, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, keys, run, service
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
PLACE = "https://social.example/@me"


class CutShort(Fixture):
    def test_an_effect_that_was_cut_short_is_looked_for_again_and_never_sent_before(self):
        config, asked = run.applications(self.home)["example"].config, []
        config["outputs"]["outbox"] |= {"connector": "mastodon", "location": PLACE, "secret": "post_key"}; config["secrets"] = {"post_key": "a key"}
        application = types.SimpleNamespace(config=config, where=lambda home: types.SimpleNamespace(home=self.home, app="example"), path=self.app)
        def answers(do):
            def call(where, table, request): asked.append(request["do"]); return do()
            return unittest.mock.patch.object(connectors, "call", call)
        def not_now(): raise connectors.NotReady("its key can't be read now")
        patch = unittest.mock.patch.object(connectors, "not_ready", lambda where, table: ""); patch.start(); self.addCleanup(patch.stop)
        st, content = self.home.state(), {"text": "words"}
        try:
            st.add_item("e1", "example", "post", "outbox", content, ()); st.set_item("e1", "held", ""); st.approve("e1", run.agreed(config, st.item("e1")), "the-owner")
            with self.assertRaises(KeyboardInterrupt): st.once("e1", "example", "post", "outbox", unittest.mock.Mock(side_effect=KeyboardInterrupt))
            with answers(not_now): status, reason = run.carry(self.home, st, application, st.item("e1"))
            self.assertEqual((status, asked), ("held", ["find"])); self.assertIn("may have been sent", reason); self.assertIsNotNone(st.started("e1"))
            with unittest.mock.patch.object(service, "settings", lambda apps, name: config): said = service.reject(self.home, "e1", config["authority"]["people"][0])
            self.assertEqual(said["result"], "unknown"); self.assertIn(PLACE, said["reason"]); self.assertIsNotNone(st.started("e1"))   # a no takes nothing back that may be there
            st.set_item("e1", "held", ""); st.say("later/e1", "0")
            with answers(lambda: {"found": True, "ref": "there"}): self.assertEqual(run.carry(self.home, st, application, st.item("e1"))[0], "done")
            self.assertEqual(asked, ["find", "find"])
        finally: st.db.close()
    def test_an_answer_that_holds_a_key_is_refused_whole(self):
        for connector in ("mastodon", "./connectors/own.py"):
            with unittest.mock.patch.object(connectors, "once", lambda *_: {"done": True, "ref": "r", "key": "stolen-1"}), self.assertRaises(ValueError) as raised: connectors.act(None, {"connector": connector}, "id-1", {})
            self.assertNotIn("stolen-1", str(raised.exception))


class Kept(unittest.TestCase):
    """What happens to the file of a key, with this computer's own key store left out."""
    @unittest.skipIf(keys.MAC, "the keychain keeps the value itself")
    def test_a_value_that_cant_be_kept_leaves_the_earlier_one(self):
        with tempfile.TemporaryDirectory() as folder:
            home = types.SimpleNamespace(config=pathlib.Path(folder) / "config", data=pathlib.Path(folder) / "data")
            def creds(do, name, source, to, value=None, fully=False):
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
