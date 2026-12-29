# SPDX-License-Identifier: AGPL-3.0-only
"""Every button and every fold the page offers is pressed, in Nyx's real window with a real mouse, on sample data: each button answers on a page of Nyx, and each fold opens."""
import unittest
import test_window_walked


class Pressed(test_window_walked.Walked):
    test_every_link_leads_where_it_says_and_the_window_stays_with_nyx = None
    def test_every_button_answers_on_a_page_of_nyx(self): self.walked("buttons", [], pages=20, buttons=8)
    def test_every_fold_opens(self): self.walked("folds", [], pages=20, folds=25)


del test_window_walked   # or its own test runs here again

if __name__ == "__main__":
    unittest.main()
