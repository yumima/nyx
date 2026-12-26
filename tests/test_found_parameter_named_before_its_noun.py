# SPDX-License-Identifier: AGPL-3.0-only
"""A 400 that says "the temperature parameter is not supported" names temperature as not supported, but engines.unfit finds no parameter in it,
because the word "parameter" stands between the name and the verb: the model is never asked without it, and every job it is given fails."""
import json, pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1])]
import engines


class NamedBeforeItsNoun(unittest.TestCase):
    def test_the_word_parameter_after_the_name_does_not_hide_it(self):
        self.assertEqual(engines.unfit(json.dumps({"error": {"message": "temperature is not supported with this model."}})), "temperature")   # the same words without the noun are understood
        for name in engines.PARAMETERS:
            for words in (f"The {name} parameter is not supported with this model.", f"The '{name}' parameter is not supported with this model."):
                with self.subTest(words=words):
                    self.assertEqual(engines.unfit(json.dumps({"error": {"message": words}})), name)


if __name__ == "__main__":
    unittest.main()
