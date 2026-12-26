# SPDX-License-Identifier: AGPL-3.0-only
"""A mail server that puts a sign-in off for now, 454 by RFC 4954, has said nothing of the password: the owner must not be told that it was not taken and to keep another."""
import importlib.util, os, pathlib, smtplib, sys, unittest, unittest.mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import connectors


class PutOff(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(connectors.NETWORK)); self.addCleanup(sys.path.remove, str(connectors.NETWORK))
        spec = importlib.util.spec_from_file_location("nyx_mail_put_off", connectors.NETWORK / "mail.py"); self.mail = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.mail)
        patch = unittest.mock.patch.dict(os.environ, {"NYX_SECRET": "support@" + "example.com:the-password"}); patch.start(); self.addCleanup(patch.stop)
    def test_a_sign_in_put_off_for_now_is_not_told_as_a_wrong_password(self):
        class Post:
            begun = False
            def __init__(self, host, port): pass
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def login(self, account, password): raise smtplib.SMTPAuthenticationError(454, b"4.7.0 Temporary authentication failure")   # what smtplib raises for every answer that signs nobody in
        with self.assertRaises(self.mail.common.Unfit) as said:
            self.mail.act({"location": "smtps://smtp.example.com", "id": "one", "content": {"to": "sam@example.com", "text": "Thank you."}}, Post)
        self.assertTrue(said.exception.passing)
        self.assertNotIn("did not take the account and its password", str(said.exception))


if __name__ == "__main__":
    unittest.main()
