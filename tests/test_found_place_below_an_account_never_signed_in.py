# SPDX-License-Identifier: AGPL-3.0-only
"""A place below an account's page, such as https://<host>/@name/tagged/news, is no account's address, but signing in again
takes all that follows its "/@" for the account's name: the right account is refused and the owner is never asked."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect
import test_signin

Fixture = type("Fixture", test_signin.Account.__bases__, {name: value for name, value in vars(test_signin.Account).items() if not name.startswith("test_")})   # its set-up, without its tests

PLACE = test_signin.TOOT + "/tagged/news"


class PlaceBelowAnAccount(Fixture):
    def test_the_right_account_signs_in_again_for_a_place_below_its_page(self):
        with self.assertRaises(connect.Refused): connect.account_at(PLACE)   # it names no account, as a search does
        self.merged("[sources.social]\n", PLACE)
        try:
            self.account(PLACE, ask=lambda question: "y" if "signs in as name" in question else "n")   # the owner says it is the right one
        except connect.Refused as error:
            self.fail(f"the right account was refused: {error}")
        self.assertEqual((self.now()["refresh"], self.now()["why"]), ("refresh-new", ""))


if __name__ == "__main__":
    unittest.main()
