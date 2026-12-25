# SPDX-License-Identifier: AGPL-3.0-only
"""A Bluesky post's address that has an apostrophe of its own is cut at it, so the link shown leads to another page than the approved text names."""
import importlib.util, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors


class AddressWithAnApostrophe(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(connectors.NETWORK)); self.addCleanup(sys.path.remove, str(connectors.NETWORK))
        import common
        spec = importlib.util.spec_from_file_location("nyx_bluesky", connectors.NETWORK / "bluesky.py"); self.bluesky = importlib.util.module_from_spec(spec)
        with unittest.mock.patch.object(common, "serve"):   # loading it answers a request on standard input
            spec.loader.exec_module(self.bluesky)

    def test_the_link_is_the_whole_address(self):
        address = "https://example.com/wiki/Newton's_laws"
        text = f"The rule is from {address} and it stayed."
        (link,) = self.bluesky.facets(text, lambda handle: None)
        self.assertEqual(link["features"][0]["uri"], address)
        self.assertEqual(text.encode()[link["index"]["byteStart"]:link["index"]["byteEnd"]].decode(), address)

    def test_one_in_quotes_ends_with_them(self):
        for text in ("'https://example.com/a'", "see 'https://example.com/a', and", "'https://example.com/a's", "https://example.com/a'"):
            self.assertEqual([one["features"][0]["uri"] for one in self.bluesky.facets(text, lambda handle: None)], ["https://example.com/a"], text)

    def test_no_host_has_one_and_a_path_may_end_with_one(self):
        for text, address in (("See https://example.com's new page", "https://example.com"), ("of https://example.com/wiki/McDonald's today", "https://example.com/wiki/McDonald's")):
            self.assertEqual([one["features"][0]["uri"] for one in self.bluesky.facets(text, lambda handle: None)], [address])


if __name__ == "__main__":
    unittest.main()
