# SPDX-License-Identifier: AGPL-3.0-only
"""A code host that sends a question on to itself is followed however it writes its own address: with the usual port or without it, in capitals
or not. What names another server, or can't be read, is not followed."""
import pathlib, sys, unittest, urllib.request
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1])]
import engines


class SameServerWrittenOtherwise(unittest.TestCase):
    def sent_on(self, first, there):
        """Where a question to the first address is asked next when the answer points there; None when it is not followed."""
        request = urllib.request.Request(first, headers={"Authorization": "Bearer a-token"})
        following = engines.Within().redirect_request(request, None, 301, "Moved Permanently", {}, there)
        return following and following.full_url

    def test_the_same_server_is_followed_however_its_address_is_written(self):
        for first, there in (("https://code.example/repos/a", "https://code.example/repos/b"),   # written the same way: this one is followed
                             ("https://code.example/repos/a", "https://code.example:443/repos/b"),
                             ("https://code.example:443/repos/a", "https://code.example/repos/b"),
                             ("http://localhost/repos/a", "http://localhost:80/repos/b"),
                             ("https://code.example/repos/a", "https://Code.Example/repos/b")):
            with self.subTest(first=first, there=there):
                self.assertEqual(self.sent_on(first, there), there)

    def test_another_server_is_still_not_followed(self):
        for there in ("https://other.example/repos/b", "https://code.example:8443/repos/b", "http://code.example/repos/b", "http://code.example:443/repos/b",
                      f"https://code.example{chr(64)}other.example/b", f"https://someone{chr(64)}code.example/b", "https://code.example:none/b", "https://code.example.other.example/b", "https:///b", "https://code.example:0/b"):
            with self.subTest(there=there):
                self.assertIsNone(self.sent_on("https://code.example/repos/a", there))
        self.assertEqual(self.sent_on("http://[::1]/a", "http://[::1]:80/b"), "http://[::1]:80/b")
        for first, there in (("http://[::1]/a", "http://[::1].evil.example/b"), ("http://localhost/a", "http://[localhost].evil.example/b")):   # an older Python reads the name between the brackets alone
            with self.subTest(there=there):
                try: following = self.sent_on(first, there)
                except ValueError: following = None   # a newer one takes neither for an address
                self.assertIsNone(following)


if __name__ == "__main__":
    unittest.main()
