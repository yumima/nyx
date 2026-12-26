# SPDX-License-Identifier: AGPL-3.0-only
"""A 400 that says "the temperature parameter is not supported" names temperature: the model is asked again without it, whatever noun stands
between the name and the verb."""
import json, pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1])]
import engines


class NamedBeforeItsNoun(unittest.TestCase):
    def test_the_word_parameter_after_the_name_does_not_hide_it(self):
        self.assertEqual(engines.unfit(json.dumps({"error": {"message": "temperature is not supported with this model."}})), "temperature")   # the same words without the noun are understood
        for name in engines.PARAMETERS:
            for words in (f"The {name} parameter is not supported with this model.", f"The '{name}' parameter is not supported with this model.", f"{name} option is unsupported"):
                with self.subTest(words=words):
                    self.assertEqual(engines.unfit(json.dumps({"error": {"message": words}})), name)
        self.assertIsNone(engines.unfit(json.dumps({"error": {"message": "The max_tokens parameter must be at most 32768; more is not supported."}})))   # its value is refused, not the parameter


if __name__ == "__main__":
    unittest.main()
