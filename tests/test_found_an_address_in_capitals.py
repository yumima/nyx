# SPDX-License-Identifier: AGPL-3.0-only
"""An address whose https:// has a capital letter, as a phone's keyboard writes it, is counted letter by letter, though
common.weighed promises 23 for an address: a post that fits is refused as too long, and one too long is let through."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import service

REST = "://example.com/" + "a" * 100


class AnAddressInCapitals(unittest.TestCase):
    def test_an_address_is_23_whatever_the_case_of_its_scheme(self):
        weighed = service.shared().weighed
        self.assertEqual(weighed("https" + REST), 23)   # the same address in small letters
        for scheme in ("Https", "HTTPS", "Http"):
            with self.subTest(scheme):
                self.assertEqual(weighed(scheme + REST), 23, "an address is 23, and a scheme's case means nothing")
        self.assertEqual(weighed("x" * 260 + " Https://a.com"), 284, "a post longer than X takes is counted as one that fits")


if __name__ == "__main__":
    unittest.main()
