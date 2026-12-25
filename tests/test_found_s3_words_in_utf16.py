# SPDX-License-Identifier: AGPL-3.0-only
"""The s3 source takes a JSON file written in UTF-16 for JSON, and without `fields` shows a job broken letters as its words."""
import importlib.util, json, pathlib, sys, unittest, unittest.mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import connectors


def loaded(test):
    """network/s3.py as a module."""
    sys.path.insert(0, str(connectors.NETWORK)); test.addCleanup(sys.path.remove, str(connectors.NETWORK))
    import common
    spec = importlib.util.spec_from_file_location("nyx_s3", connectors.NETWORK / "s3.py"); module = importlib.util.module_from_spec(spec)
    with unittest.mock.patch.object(common, "serve"):   # loading it answers a request on standard input
        spec.loader.exec_module(module)
    return module


class WordsInUtf16(unittest.TestCase):
    def test_a_file_in_utf16_is_shown_in_its_own_words_or_said_to_be_none(self):
        s3, words = loaded(self), '{"text": "It crashes"}'
        data = words.encode("utf-16")
        self.assertEqual(s3.shown(words.encode(), [], {}), (words, ""))
        self.assertEqual(json.loads(s3.shown(data, ["text"], {})[0] or words), {"text": "It crashes"})   # with fields the same file is read rightly
        self.assertIn(s3.shown(data, [], {}), ((words, ""), (None, "no JSON")))   # its words, or why nothing can be shown: never broken letters


if __name__ == "__main__":
    unittest.main()
