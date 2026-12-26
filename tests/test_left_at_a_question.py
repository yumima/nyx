# SPDX-License-Identifier: AGPL-3.0-only
"""Leaving a command at its question, with Ctrl-D or Ctrl-C, is a no that is said: nothing is approved, and no key is kept."""
import contextlib, io, os, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import keys, nyx, run, service
import test_needs


class LeftAtAQuestion(test_needs.Kept):
    def typed(self, *words):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.object(sys, "stdin", unittest.mock.Mock(isatty=lambda: True)), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): return nyx.main(list(words)), out.getvalue()

    def test_an_item_is_not_approved(self):
        self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING)
        for left in (EOFError, KeyboardInterrupt):
            with unittest.mock.patch("builtins.input", side_effect=left): code, said = self.typed("approve", "e1")
            self.assertEqual(code, 3); self.assertIn("waiting: not approved", said); self.assertEqual((service.item(self.home, "e1")["status"], self.sent()), ("waiting", []))
    def test_no_key_is_kept(self):
        for left in (EOFError, KeyboardInterrupt):
            with unittest.mock.patch("getpass.getpass", side_effect=left), unittest.mock.patch.object(keys, "put") as put: code, said = self.typed("key", "set", "example", "post")
            self.assertEqual(code, 4); self.assertIn("nothing was kept", said); put.assert_not_called()
    def test_what_is_ended_while_a_key_is_being_kept_is_not_said_to_have_kept_none(self):
        with unittest.mock.patch("getpass.getpass", return_value="a value"), unittest.mock.patch.object(keys, "put", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.typed("key", "set", "example", "post")


if __name__ == "__main__":
    unittest.main()
