# SPDX-License-Identifier: AGPL-3.0-only
"""connect.account_at takes a TikTok account whose name begins with a dot as https://www.tiktok.com/@.acme, and refuses the same account at the address Nyx itself writes for it."""
import pathlib, re, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect

ROW = connect.NETWORKS["tiktok"]


class LeadingDot(unittest.TestCase):
    def at(self, address):
        try: return connect.account_at(address)
        except connect.Refused as error: return f"refused: {error}"

    def test_the_address_nyx_writes_names_the_account_that_was_typed(self):
        ((_, _, allowed),) = ROW["asks"]
        for name in ("acme", "ac.me", ".acme"):
            with self.subTest(name):
                self.assertTrue(re.fullmatch(allowed, name))   # the list of accounts takes this name
                account = ("tiktok", "open.tiktokapis.com", name)
                self.assertEqual(self.at(f"https://www.tiktok.com/@{name}"), account)
                self.assertEqual(self.at(ROW["address"].format(handle=name)), account)   # as `sign in again` and the list's last step name it


if __name__ == "__main__":
    unittest.main()
