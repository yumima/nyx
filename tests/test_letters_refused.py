# SPDX-License-Identifier: AGPL-3.0-only
"""What a mail server and a mail connector refuse is told for what it is: a letter that can't go is said before the yes, and a sign-in put off is no wrong password."""
import importlib.util, os, pathlib, smtplib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent), str(pathlib.Path(__file__).resolve().parents[1] / "network")]
import common, connectors, mail, run, service
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests


class Letter(Fixture):
    def sending(self, **content):
        """What the service says of one waiting letter with this content."""
        item = service.item(self.home, self.id)
        service.edit(self.home, item["id"], content, "the-owner")
        item = service.item(self.home, self.id); self.assertEqual(item["content"], content)
        return service.sending(self.home, item)

    def test_a_letter_without_one_address_says_why_it_cant_be_sent(self):
        self.id = self.waiting()["id"]   # made while the output is a file, which the settings then change to a mailbox
        path = self.app / ".nyx/app.toml"; text = path.read_text(); old = 'connector = "file"\nlocation = "outbox.jsonl"'; self.assertIn(old, text)
        path.write_text(text.replace(old, 'connector = "mail"\nlocation = "smtps://mail.example.com"')); self.commit("letters")
        good = {"to": "reader@example.com", "text": "New"}
        mail.written({"id": "1", "content": good}, "sender@example.com")   # the connector takes this one
        sent = self.sending(**good); self.assertIsNotNone(sent); self.assertEqual((sent["to"], sent["problem"]), ("reader@example.com", ""))
        for content in ({"text": "New"}, {"text": "New", "to": "one@example.com, two@example.com"}):
            with self.subTest(content=content):
                with self.assertRaises(common.Unfit): mail.written({"id": "1", "content": content}, "sender@example.com")
                self.assertNotEqual(self.sending(**content)["problem"], "", "the connector refuses this letter, and nothing says so before the yes")


class TwoAddresses(unittest.TestCase):
    def refused(self, to):
        """Whether the connector finds a letter to this unfit before it sends anything."""
        try:
            mail.written({"id": "1", "content": {"to": to, "text": "New"}}, "sender@example.com")
        except common.Unfit:
            return True
        return False

    def test_a_letter_to_two_addresses_is_refused_whatever_stands_between_them(self):
        for to in ("reader@example.com", "A Reader <reader@example.com>"):   # one address, also with a name before it
            self.assertEqual((self.refused(to), service.one_address(to)), (False, True), to)
        self.assertEqual(mail.ONE, service.ONE)
        for to in ('"Reader, A" <reader@example.com>', '"reader@example.com" <reader@example.com>', " <reader@example.com> ", '"Jo \\"Bo\\" Doe" <reader@example.com>'): self.assertEqual((self.refused(to), service.one_address(to)), (False, True), to)
        for to in ("one@example.com <two@example.com>", "<one@example.com> <two@example.com>", '"a" one@example.com', "reader@example.com\n", "@", "a@", None): self.assertEqual((self.refused(to), service.one_address(to)), (True, False), to)
        self.assertEqual((self.refused("one@example.com, two@example.com"), service.one_address("one@example.com, two@example.com")), (True, False))
        two = "one@example.com two@example.com"
        self.assertEqual((self.refused(two), service.one_address(two)), (True, False), "a letter to more than one address is taken as one to one address")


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
