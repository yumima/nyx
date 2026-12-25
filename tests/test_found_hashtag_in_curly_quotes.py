# SPDX-License-Identifier: AGPL-3.0-only
"""A Bluesky post's hashtag that ends a typographic quotation takes the closing mark into the tag, which is then another tag; a straight quotation mark is left out."""
import importlib.util, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors


class HashtagInCurlyQuotes(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(connectors.NETWORK)); self.addCleanup(sys.path.remove, str(connectors.NETWORK))
        import common
        spec = importlib.util.spec_from_file_location("nyx_bluesky", connectors.NETWORK / "bluesky.py"); self.bluesky = importlib.util.module_from_spec(spec)
        with unittest.mock.patch.object(common, "serve"):   # loading it answers a request on standard input
            spec.loader.exec_module(self.bluesky)

    def test_the_closing_mark_is_not_in_the_tag(self):
        for text in ('We call it "the new #export" today',               # straight quotes: right already
                     "We call it \u201cthe new #export\u201d today",     # double typographic quotes
                     "We call it \u2018the new #export\u2019 today"):    # single typographic quotes
            with self.subTest(text=text):
                self.assertEqual([one["features"][0]["tag"] for one in self.bluesky.facets(text, lambda handle: None)], ["export"])


if __name__ == "__main__":
    unittest.main()
