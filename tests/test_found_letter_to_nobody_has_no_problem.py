# SPDX-License-Identifier: AGPL-3.0-only
"""A letter its connector is certain to refuse, for it names no one address, is shown by service.sending as one with no problem, so a yes is offered for it."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent), str(pathlib.Path(__file__).resolve().parents[1] / "network")]
import common, mail, run, service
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


if __name__ == "__main__":
    unittest.main()
