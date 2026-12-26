# SPDX-License-Identifier: AGPL-3.0-only
"""connect.account_at knows X and TikTok only by a server's name in small letters: https://X.com/@acme and https://www.TikTok.com/@acme
name an account at a server of an unknown network, and https://X.com/acme is refused, though a capital in a server's name means nothing."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect


class CapitalsInAServerName(unittest.TestCase):
    def at(self, address):
        try: return connect.account_at(address)
        except connect.Refused as error: return f"refused: {error}"

    def test_a_server_is_the_same_whatever_the_case_of_its_name(self):
        self.assertEqual(self.at("https://Social.Example/@acme"), (None, "social.example", "acme"))   # any other server's name is read so
        x, tiktok = ("x", "api.x.com", "acme"), ("tiktok", "open.tiktokapis.com", "acme")
        for small, typed, account in (("https://x.com/acme", "https://X.com/acme", x), ("https://x.com/@acme", "https://X.com/@acme", x),
                                      ("https://www.tiktok.com/@acme", "https://www.TikTok.com/@acme", tiktok), ("https://x.com/acme", "Https://x.com/acme", x),
                                      ("https://graph.facebook.com/1000", "Https://Graph.Facebook.com/1000", ("facebook", "graph.facebook.com", "1000"))):
            with self.subTest(typed):
                self.assertEqual(self.at(small), account)
                self.assertEqual(self.at(typed), account, "a capital in the server's name makes it another account, or none")


if __name__ == "__main__":
    unittest.main()
