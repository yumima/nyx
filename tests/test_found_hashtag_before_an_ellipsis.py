# SPDX-License-Identifier: AGPL-3.0-only
"""A Bluesky post's hashtag that ends before a typographic ellipsis takes it into the tag, which is then another tag; three full stops are left out."""
import importlib.util, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors


class HashtagBeforeAnEllipsis(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(connectors.NETWORK)); self.addCleanup(sys.path.remove, str(connectors.NETWORK))
        import common
        spec = importlib.util.spec_from_file_location("nyx_bluesky", connectors.NETWORK / "bluesky.py"); self.bluesky = importlib.util.module_from_spec(spec)
        with unittest.mock.patch.object(common, "serve"):   # loading it answers a request on standard input
            spec.loader.exec_module(self.bluesky)

    def test_the_ellipsis_is_not_in_the_tag(self):
        for text in ("Next week: #export... and more",         # three full stops: right already
                     "Next week: #export\u2026 and more"):     # the one letter that stands for them
            with self.subTest(text=text):
                self.assertEqual([one["features"][0]["tag"] for one in self.bluesky.facets(text, lambda handle: None)], ["export"])
        (link,) = self.bluesky.facets("See https://example.com/a\u2026", lambda handle: None); self.assertEqual(link["features"][0]["uri"], "https://example.com/a")


if __name__ == "__main__":
    unittest.main()
