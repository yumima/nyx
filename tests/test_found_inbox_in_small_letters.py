# SPDX-License-Identifier: AGPL-3.0-only
"""connect.place takes imaps://<server>/inbox and imaps://<server>/INBOX for two places, though IMAP (RFC 3501, 5.1) knows INBOX in any case as one mailbox."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect


class InboxInSmallLetters(unittest.TestCase):
    def test_inbox_is_one_place_however_its_letters_are_written(self):
        inbox = connect.place("imaps://imap.example.com/INBOX")
        self.assertNotEqual(connect.place("imaps://imap.example.com/Archive"), inbox)   # another mailbox stays another place
        for location in ("imaps://imap.example.com/inbox", "imaps://imap.example.com/Inbox/"):
            with self.subTest(location):
                self.assertEqual(connect.place(location), inbox, "the same mailbox is found to be two places")


if __name__ == "__main__":
    unittest.main()
