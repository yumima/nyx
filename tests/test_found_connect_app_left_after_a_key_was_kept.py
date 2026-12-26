# SPDX-License-Identifier: AGPL-3.0-only
"""`nyx connect app <name>` keeps each key as it is typed, and an owner who leaves at the second key's question is told "nothing was changed", though the first key is kept."""
import contextlib, io, os, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, nyx, seal
import test_connect
from test_path import APP

TWO_KEYS = '''[secrets]
first_key = "the token of the first account"
second_key = "the token of the second account"
[outputs.first]
connector = "mastodon"
location = "https://social.example/@me"
max_a_day = 1
secret = "first_key"
[outputs.second]
connector = "mastodon"
location = "https://other.example/@me"
max_a_day = 1
secret = "second_key"
'''


class LeftAfterAKeyWasKept(test_connect.Fixture):
    setUp = test_connect.Connect.setUp   # keys are kept in self.kept, not on this computer

    def test_a_key_that_was_kept_is_not_said_to_be_no_change(self):
        (self.app / ".nyx/app.toml").write_text(APP + TWO_KEYS); self.commit("two accounts")
        for left in (EOFError, KeyboardInterrupt):
            self.kept.clear(); out = io.StringIO()
            with contextlib.redirect_stdout(out), unittest.mock.patch.object(sys, "stdin", unittest.mock.Mock(isatty=lambda: True)), \
                    unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), \
                    unittest.mock.patch("getpass.getpass", side_effect=["a value", left]):   # the first key is typed, the second question is left
                nyx.main(["connect", "app", "example"])
            self.assertEqual(self.kept, {("example", "first_key"): "a value"})   # the first key was kept, and stays so
            self.assertIn("key first_key: kept", out.getvalue())
            self.assertNotIn("nothing was changed", out.getvalue())
            self.assertIn("what was typed stays kept (first_key): nyx connect app example goes on", out.getvalue())
    @unittest.skipUnless(seal.available(), "a sign-in is tried by a sealed program, and this computer can't seal")
    def test_what_was_tried_is_noted_once_also_when_it_is_left_at_the_end(self):
        (self.app / ".nyx/app.toml").write_text(APP + TWO_KEYS); self.commit("two accounts")
        with unittest.mock.patch.object(connect, "given", side_effect=KeyboardInterrupt), unittest.mock.patch.object(connect, "noted") as noted, self.assertRaises(connect.Left):
            connect.application(self.home, "example", say=lambda line: None, secret=lambda prompt: "a value")
        (call,) = noted.call_args_list; self.assertEqual([one[0] for one in call.args[2]].count("key_changed"), 2); self.assertEqual([one[0] for one in call.args[2]].count("signed_in"), 2)
    def test_leaving_at_the_first_question_changes_nothing(self):
        (self.app / ".nyx/app.toml").write_text(APP + TWO_KEYS); self.commit("two accounts"); out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.object(sys, "stdin", unittest.mock.Mock(isatty=lambda: True)), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), \
                unittest.mock.patch("getpass.getpass", side_effect=EOFError): self.assertEqual(nyx.main(["connect", "app", "example"]), 4)
        self.assertEqual(self.kept, {}); self.assertIn("left as it was; nothing was changed", out.getvalue())


if __name__ == "__main__":
    unittest.main()
