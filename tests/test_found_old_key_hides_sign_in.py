# SPDX-License-Identifier: AGPL-3.0-only
"""What an output's own trial found with an earlier key says nothing of the key kept since, so it doesn't hide that the account signed in with the new one."""
import pathlib, sys, tempfile, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, keys, state

SOCIAL = {"connector": "mastodon", "location": "https://social.example/@me", "secret": "social_key"}
REFUSED, KEPT, SIGNED_IN = 100.0, 200.0, 300.0   # the output's trial with the earlier key, the new key kept, the account's sign-in with it


class OldKeyHidesSignIn(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.st = state.State(pathlib.Path(folder.name) / "state.db"); self.addCleanup(self.st.db.close)
    def signed_in(self, at, *given):
        with unittest.mock.patch.object(state.time, "time", return_value=at):
            self.st.signed_in("example", SOCIAL, *given)
    def output(self):
        with unittest.mock.patch.object(keys, "kept_at", return_value=KEPT):
            stands = connect.standing(None, self.st, "example", [("outputs", "social", SOCIAL)], {"social_key"})
        return stands["ok"], stands["said"]

    def test_a_trial_with_the_earlier_key_does_not_hide_a_sign_in_with_the_new_one(self):
        self.signed_in(SIGNED_IN, "me")
        self.assertEqual(self.output(), (True, "connected as me"))   # the account's sign-in tells of an output that was not tried itself
        self.signed_in(REFUSED, "", "it answered 401", "social")   # the output's own trial, from before the key was kept
        self.assertEqual(self.output(), (True, "connected as me"), "a trial with the earlier key hides the sign-in with the new one")


if __name__ == "__main__":
    unittest.main()
