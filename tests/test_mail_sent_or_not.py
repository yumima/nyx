# SPDX-License-Identifier: AGPL-3.0-only
"""The mail connector tells what is certain from what is not, gives its password only to the server it was asked to reach, and names no address where the ledger would refuse it."""
import contextlib, importlib.util, os, pathlib, shutil, smtplib, socket, ssl, subprocess, sys, tempfile, threading, unittest, unittest.mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import connectors, nyx


class Mail(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(connectors.NETWORK)); self.addCleanup(sys.path.remove, str(connectors.NETWORK))
        spec = importlib.util.spec_from_file_location("nyx_mail_told", connectors.NETWORK / "mail.py"); self.mail = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.mail)
        patch = unittest.mock.patch.dict(os.environ, {"NYX_SECRET": "support@" + "corp.test:the-password", "HTTPS_PROXY": ""}); patch.start(); self.addCleanup(patch.stop)
    def act(self, connect=None, login=None, send=None, leave=None, given=True):
        """One letter through a server that fails at the step given."""
        def step(error):
            if error is not None: raise error
        class Post:
            begun = given
            def __init__(self, host, port): step(connect)
            def __enter__(self): return self
            def __exit__(self, *args): step(leave)
            def login(self, account, password): step(login)
            def send_message(self, one): step(send)
        return self.mail.act({"location": "smtps://smtp.example.com", "id": "one", "content": {"to": "sam@" + "customer.test", "text": "Thank you."}}, Post)
    def test_where_nothing_was_sent_it_says_so_and_whether_it_may_be_sent_later(self):
        for passing, step in ((True, {"connect": ConnectionRefusedError()}), (True, {"connect": ssl.SSLCertVerificationError()}), (True, {"login": smtplib.SMTPAuthenticationError(535, b"no")}),
                              (True, {"send": smtplib.SMTPDataError(451, b"later")}), (True, {"send": smtplib.SMTPRecipientsRefused({"sam": (450, b"later")})}),
                              (False, {"send": smtplib.SMTPRecipientsRefused({"sam": (550, b"nobody")}), "leave": smtplib.SMTPResponseException(421, b"bye")}), (False, {"send": smtplib.SMTPSenderRefused(552, b"5.3.4 too large", "me")}),
                              (True, {"send": smtplib.SMTPServerDisconnected("gone"), "given": False}), (True, {"send": smtplib.SMTPRecipientsRefused({"sam": (252, b"odd")}), "given": False}),
                              (False, {"send": smtplib.SMTPDataError(554, b"no")}), (False, {"send": smtplib.SMTPRecipientsRefused({"sam": (550, b"nobody")})}), (True, {"send": smtplib.SMTPSenderRefused(550, b"no", "me")}), (True, {"send": smtplib.SMTPDataError(550, b"5.4.5 Daily user sending limit exceeded")}), (True, {"send": smtplib.SMTPDataError(530, b"sign in")}), (False, {"send": smtplib.SMTPDataError(550, b"5.7.1 taken for spam")}),
                              (False, {"send": smtplib.SMTPSenderRefused(501, b"5.5.4 invalid parameter", "me")}), (True, {"send": smtplib.SMTPRecipientsRefused({"sam": (553, b"5.7.1 Sender address rejected: not owned by user")})}),
                              (False, {"send": UnicodeEncodeError("ascii", "\u00e9", 0, 1, "no")}), (False, {"send": smtplib.SMTPNotSupportedError()})):
            with self.subTest(step=step):
                with self.assertRaises(self.mail.common.Unfit) as said: self.act(**step)
                self.assertEqual(said.exception.passing, passing)
    def test_a_letter_that_no_header_can_hold_is_refused_before_any_server_is_asked(self):
        for wrong in ({"subject": "odd \ud800"}, {"reply_to": "<\ud800@example.com>"}):
            with self.subTest(wrong=wrong), self.assertRaises(self.mail.common.Unfit) as said:
                self.mail.act({"location": "smtps://smtp.example.com", "id": "one", "content": {"to": "sam@example.com", "text": "Thank you.", **wrong}}, lambda host, port: self.fail("it was asked"))
            self.assertFalse(said.exception.passing); self.assertIn("can't be written", str(said.exception))
    def test_where_it_broke_off_nothing_certain_is_said_and_a_letter_that_was_taken_is_done(self):
        for error in (smtplib.SMTPServerDisconnected("gone"), TimeoutError(), ConnectionResetError(), smtplib.SMTPDataError(-1, b"garbled"), smtplib.SMTPDataError(252, b"odd")):
            with self.assertRaises(type(error)): self.act(send=error)
        self.assertTrue(self.act(leave=smtplib.SMTPResponseException(500, b"odd"))["done"])
    def test_a_letter_is_begun_only_when_its_own_words_are_given(self):
        for breaks, begun in ((b"MAIL", False), (b"RCPT", False), (b".", True)):
            with self.subTest(breaks=breaks):
                ours, theirs = socket.socketpair(); self.addCleanup(ours.close); post = self.mail.Post.__new__(self.mail.Post); smtplib.SMTP.__init__(post, local_hostname="here"); post.sock = ours
                def serve():
                    with theirs, theirs.makefile("rb") as read:
                        for line in read:
                            if line.strip().upper().startswith(breaks) and (breaks != b"." or line == b".\r\n"): return
                            if line.startswith((b"ehlo", b"mail", b"rcpt", b"MAIL", b"RCPT")): theirs.sendall(b"250 done\r\n")
                            elif line.lower().startswith(b"data"): theirs.sendall(b"354 go on\r\n")
                threading.Thread(target=serve, daemon=True).start()
                with self.assertRaises(smtplib.SMTPServerDisconnected): post.sendmail("me@example.com", ["sam@example.com"], b"Subject: x\r\n\r\nThank you.\r\n")
                self.assertEqual(post.begun, begun)
    def test_a_server_the_seals_door_can_not_open_is_one_that_was_not_reached(self):
        with socket.create_server(("127.0.0.1", 0)) as door:
            def shut():
                with door.accept()[0] as one: one.recv(4096)   # as the door does: it closes, and says nothing
            threading.Thread(target=shut, daemon=True).start()
            with unittest.mock.patch.dict(os.environ, {"HTTPS_PROXY": f"http://127.0.0.1:{door.getsockname()[1]}"}), self.assertRaises(self.mail.common.Unfit) as said:
                self.mail.act({"location": "smtps://smtp.example.com", "id": "one", "content": {"to": "sam@example.com", "text": "Thank you."}})
        self.assertTrue(said.exception.passing); self.assertIn("could not be reached", str(said.exception))
    def test_a_password_that_is_not_taken_is_said_in_words(self):
        with self.assertRaises(self.mail.common.Unfit) as said: self.act(login=smtplib.SMTPAuthenticationError(535, b"no"))
        self.assertIn("did not take the account and its password", str(said.exception))
    def test_its_reference_is_one_the_ledger_takes(self):
        ref = self.act()["ref"]; self.assertEqual(ref, "mail:one"); self.assertFalse([what for what, pattern in nyx.SECRETS.items() if pattern.search(ref)])
    @unittest.skipUnless(shutil.which("openssl"), "needs openssl")
    def test_a_server_that_does_not_prove_its_name_is_told_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            pem, key = f"{folder}/a.pem", f"{folder}/a.key"
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", pem, "-days", "2", "-subj", "/CN=other", "-addext", "subjectAltName=DNS:other.example.com"], check=True, capture_output=True)
            for trusted in (None, pem):   # one that nobody vouches for, and one that is vouched for under another name
                for reach, greeting in ((self.mail.Mailbox, b"* OK ready\r\n"), (self.mail.Post, b"220 ready\r\n")):
                    with self.subTest(trusted=bool(trusted), reach=reach.__name__):
                        heard, door = [], socket.create_server(("127.0.0.1", 0)); context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); context.load_cert_chain(pem, key)
                        def serve():
                            with contextlib.suppress(OSError), door.accept()[0] as raw, context.wrap_socket(raw, server_side=True) as one: one.sendall(greeting); heard.append(one.recv(100))
                        thread = threading.Thread(target=serve, daemon=True); thread.start()
                        with unittest.mock.patch.dict(os.environ, {"SSL_CERT_FILE": trusted} if trusted else {}), unittest.mock.patch.object(self.mail, "tunnel", lambda host, port: socket.create_connection(door.getsockname(), timeout=10)):
                            with self.assertRaises(ssl.SSLCertVerificationError): reach("mail.example.com", 1)
                        thread.join(10); door.close(); self.assertFalse(any(heard), heard)


if __name__ == "__main__":
    unittest.main()
