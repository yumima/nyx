# SPDX-License-Identifier: AGPL-3.0-only
"""A Bluesky post's address that has parentheses of its own is cut at the closing one, so the link shown leads to another page than the approved text names."""
import importlib.util, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors


class AddressWithParentheses(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(connectors.NETWORK)); self.addCleanup(sys.path.remove, str(connectors.NETWORK))
        import common
        spec = importlib.util.spec_from_file_location("nyx_bluesky", connectors.NETWORK / "bluesky.py"); self.bluesky = importlib.util.module_from_spec(spec)
        with unittest.mock.patch.object(common, "serve"):   # loading it answers a request on standard input
            spec.loader.exec_module(self.bluesky)

    def test_the_link_is_the_whole_address(self):
        address = "https://example.com/wiki/Nyx_(goddess)"
        text = f"The name is from {address} and it stayed."
        (link,) = self.bluesky.facets(text, lambda handle: None)
        self.assertEqual(link["features"][0]["uri"], address)
        self.assertEqual(text.encode()[link["index"]["byteStart"]:link["index"]["byteEnd"]].decode(), address)

    def test_what_belongs_to_the_sentence_is_no_part_of_it(self):
        for text in ("(see https://example.com/a)", "(see https://example.com/a).", "https://example.com/a), and", "https://example.com/a!?", "(https://example.com/a)\u2014and"):
            self.assertEqual([one["features"][0]["uri"] for one in self.bluesky.facets(text, lambda handle: None)], ["https://example.com/a"], text)
        self.assertEqual([one["features"][0]["uri"] for one in self.bluesky.facets("(https://a.example)(https://b.example)", lambda handle: None)], ["https://a.example", "https://b.example"])
        within = "https://web.example/2020/https://example.com/x"; self.assertEqual([one["features"][0]["uri"] for one in self.bluesky.facets(f"see {within}.", lambda handle: None)], [within])
        for text in ("it starts with https://...", "(or https://)"): self.assertEqual(self.bluesky.facets(text, lambda handle: None), [])


if __name__ == "__main__":
    unittest.main()
