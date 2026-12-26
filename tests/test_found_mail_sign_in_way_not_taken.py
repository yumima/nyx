# SPDX-License-Identifier: AGPL-3.0-only
"""A mail server that doesn't take the way of signing in, 504 by RFC 4954, has said nothing of the password: the owner must not be told that it was not taken and to keep another."""
import importlib.util, os, pathlib, smtplib, sys, unittest, unittest.mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import connectors


class WayNotTaken(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(connectors.NETWORK)); self.addCleanup(sys.path.remove, str(connectors.NETWORK))
        spec = importlib.util.spec_from_file_location("nyx_mail_way_not_taken", connectors.NETWORK / "mail.py"); self.mail = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.mail)
        patch = unittest.mock.patch.dict(os.environ, {"NYX_SECRET": "support@" + "example.com:the-password"}); patch.start(); self.addCleanup(patch.stop)
    def test_a_way_of_signing_in_that_is_not_taken_is_not_told_as_a_wrong_password(self):
        class Post:
            begun = False
            def __init__(self, host, port): pass
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def login(self, account, password): raise smtplib.SMTPAuthenticationError(504, b"5.5.4 Unrecognized authentication type")   # what smtplib raises for every answer that signs nobody in
        with self.assertRaises(self.mail.common.Unfit) as said:
            self.mail.act({"location": "smtps://smtp.example.com", "id": "one", "content": {"to": "sam@example.com", "text": "Thank you."}}, Post)
        self.assertNotIn("did not take the account and its password", str(said.exception)); self.assertIn("answered 504", str(said.exception))
    def test_only_the_answers_that_are_of_the_password_are_told_as_that(self):
        for code, words in ((535, "its password"), (534, "its password"), (530, "its password"), (454, "for now"), (421, "for now"), (504, "answered 504"), (554, "or the account or its password"), (-1, "can't be read")):
            with self.subTest(code=code): self.assertIn(words, self.mail.unsigned(smtplib.SMTPAuthenticationError(code, b"no")))


if __name__ == "__main__":
    unittest.main()
