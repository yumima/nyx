# SPDX-License-Identifier: AGPL-3.0-only
"""What a post links and counts: addresses and hashtags end where the reader sees them end, and a text is counted as its network counts it."""
import importlib.util, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, nyx, service


class Bluesky(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(connectors.NETWORK)); self.addCleanup(sys.path.remove, str(connectors.NETWORK))
        import common
        spec = importlib.util.spec_from_file_location("nyx_bluesky", connectors.NETWORK / "bluesky.py"); self.bluesky = importlib.util.module_from_spec(spec)
        with unittest.mock.patch.object(common, "serve"):   # loading it answers a request on standard input
            spec.loader.exec_module(self.bluesky)


class AddressInCurlyQuotes(Bluesky):
    def test_the_sentences_own_marks_are_not_in_the_link(self):
        for text, address in (("See \u201chttps://example.com/a\u201d today", "https://example.com/a"),      # double quotes around it
                              ("See \u2018https://example.com/a\u2019 today", "https://example.com/a"),      # single quotes around it
                              ("See https://example.com\u2019s new page", "https://example.com")):           # an apostrophe after the host
            with self.subTest(text=text):
                self.assertEqual([one["features"][0]["uri"] for one in self.bluesky.facets(text, lambda handle: None)], [address])


class AddressWithAnApostrophe(Bluesky):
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


class AddressWithParentheses(Bluesky):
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


class HashtagBeforeAnEllipsis(Bluesky):
    def test_the_ellipsis_is_not_in_the_tag(self):
        for text in ("Next week: #export... and more",         # three full stops: right already
                     "Next week: #export\u2026 and more"):     # the one letter that stands for them
            with self.subTest(text=text):
                self.assertEqual([one["features"][0]["tag"] for one in self.bluesky.facets(text, lambda handle: None)], ["export"])
        (link,) = self.bluesky.facets("See https://example.com/a\u2026", lambda handle: None); self.assertEqual(link["features"][0]["uri"], "https://example.com/a")


class HashtagInCurlyQuotes(Bluesky):
    def test_the_closing_mark_is_not_in_the_tag(self):
        for text in ('We call it "the new #export" today',               # straight quotes: right already
                     "We call it \u201cthe new #export\u201d today",     # double typographic quotes
                     "We call it \u2018the new #export\u2019 today"):    # single typographic quotes
            with self.subTest(text=text):
                self.assertEqual([one["features"][0]["tag"] for one in self.bluesky.facets(text, lambda handle: None)], ["export"])


REST = "://example.com/" + "a" * 100


class AnAddressInCapitals(unittest.TestCase):
    def test_an_address_is_23_whatever_the_case_of_its_scheme(self):
        weighed = service.shared().weighed
        self.assertEqual(weighed("https" + REST), 23)   # the same address in small letters
        for scheme in ("Https", "HTTPS", "Http"):
            with self.subTest(scheme):
                self.assertEqual(weighed(scheme + REST), 23, "an address is 23, and a scheme's case means nothing")
        self.assertEqual(weighed("x" * 260 + " Https://a.com"), 284, "a post longer than X takes is counted as one that fits")


METRO = "\u24C2\uFE0F"   # the circled M, drawn as an emoji


class AnEmojiCountedTwice(unittest.TestCase):
    def test_the_circled_m_counts_as_any_other_emoji(self):
        weighed = service.shared().weighed
        self.assertEqual(weighed("\u2764\uFE0F"), 2)   # a heart, put together the same way
        self.assertEqual(weighed(METRO), 2, "an emoji is 2, however it is put together")
        self.assertEqual(weighed("x" * 278 + METRO), 280, "a post of just the length X takes is counted as longer")


class JoinedAddresses(unittest.TestCase):
    def test_last_words_hold_nothing_the_ledger_would_refuse(self):
        one, other = "me" + "@" + "customer.example", "you" + "@" + "customer.example"
        said = connectors.last_words(f"no thread {one}-{other}".encode())
        self.assertTrue(said.startswith("no thread …"), said)
        self.assertEqual([what for what, pattern in nyx.SECRETS.items() if pattern.search(said)], [], said)   # what ledger.append looks for


if __name__ == "__main__":
    unittest.main()
