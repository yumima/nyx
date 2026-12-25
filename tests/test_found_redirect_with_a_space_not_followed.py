# SPDX-License-Identifier: AGPL-3.0-only
"""A redirect within its own host is not followed when its path has a space in it: the address is called up, and the page it leads to, which is down, is never asked."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import monitor
from test_monitor import serving


class RedirectWithASpace(unittest.TestCase):
    def test_a_redirect_on_the_same_host_is_followed_also_when_its_path_has_a_space(self):
        site, answers, asked = serving(self)
        answers.update({"/plain": (301, "/down%20page"), "/raw": (301, "/down page"), "/down%20page": (503, None)})
        self.assertEqual(monitor.ask(f"{site}/plain"), ("answered 503", None))   # the same page, written with %20, is followed
        self.assertEqual(monitor.ask(f"{site}/raw"), ("answered 503", None), f"the page it leads to was not asked: {asked}")


if __name__ == "__main__":
    unittest.main()
