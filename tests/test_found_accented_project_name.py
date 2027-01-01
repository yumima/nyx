# SPDX-License-Identifier: AGPL-3.0-only
"""A project takes the name its owner begins with, but not where that name begins with an accented capital: the words behind it are added."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import opening


class AccentedName(unittest.TestCase):
    def test_a_name_that_begins_with_an_accented_capital_is_taken_alone_like_any_other(self):
        self.assertEqual(opening.titled("Cafélia: a web page for cyclists"), "cafelia")   # an accent further on is taken already
        for idea, name in (("Élan: a web page for cyclists", "elan"), ("Übersicht: a web page for cyclists", "ubersicht")):
            with self.subTest(idea): self.assertEqual(opening.titled(idea), name)


if __name__ == "__main__":
    unittest.main()
