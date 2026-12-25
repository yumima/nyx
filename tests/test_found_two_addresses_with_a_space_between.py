# SPDX-License-Identifier: AGPL-3.0-only
"""A letter to two addresses with only a space between them is taken as one to one address: the mail connector doesn't refuse it, and the service sees no problem before the yes."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent), str(pathlib.Path(__file__).resolve().parents[1] / "network")]
import common, mail, service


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
        self.assertEqual((self.refused("one@example.com, two@example.com"), service.one_address("one@example.com, two@example.com")), (True, False))
        two = "one@example.com two@example.com"
        self.assertEqual((self.refused(two), service.one_address(two)), (True, False), "a letter to more than one address is taken as one to one address")


if __name__ == "__main__":
    unittest.main()
