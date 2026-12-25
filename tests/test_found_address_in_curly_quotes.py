# SPDX-License-Identifier: AGPL-3.0-only
"""A Bluesky post's address that stands in typographic quotes, or has a typographic apostrophe after its host, takes the sentence's mark into the link, which then leads elsewhere."""
import importlib.util, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors


class AddressInCurlyQuotes(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(connectors.NETWORK)); self.addCleanup(sys.path.remove, str(connectors.NETWORK))
        import common
        spec = importlib.util.spec_from_file_location("nyx_bluesky", connectors.NETWORK / "bluesky.py"); self.bluesky = importlib.util.module_from_spec(spec)
        with unittest.mock.patch.object(common, "serve"):   # loading it answers a request on standard input
            spec.loader.exec_module(self.bluesky)

    def test_the_sentences_own_marks_are_not_in_the_link(self):
        for text, address in (("See \u201chttps://example.com/a\u201d today", "https://example.com/a"),      # double quotes around it
                              ("See \u2018https://example.com/a\u2019 today", "https://example.com/a"),      # single quotes around it
                              ("See https://example.com\u2019s new page", "https://example.com")):           # an apostrophe after the host
            with self.subTest(text=text):
                self.assertEqual([one["features"][0]["uri"] for one in self.bluesky.facets(text, lambda handle: None)], [address])


if __name__ == "__main__":
    unittest.main()
