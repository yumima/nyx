# SPDX-License-Identifier: AGPL-3.0-only
"""`nyx connect app <name>` notes in Nyx's record what each trial showed, also when it is left in the middle, and an owner who leaves after the first trial, with no key typed, is told "nothing was changed", though the record was."""
import contextlib, io, os, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, nyx
import test_connect
from test_path import APP

TWO_KEYS = '''[secrets]
first_key = "the token of the first account"
second_key = "the token of the second account"
[outputs.first]
connector = "mastodon"
location = "https://social.example/@me"
max_a_day = 1
secret = "first_key"
[outputs.second]
connector = "mastodon"
location = "https://other.example/@me"
max_a_day = 1
secret = "second_key"
'''


class LeftAfterATrialWasNoted(test_connect.Fixture):
    setUp = test_connect.Connect.setUp   # keys are kept in self.kept, not on this computer

    def signed(self):
        st = self.home.state()
        try:
            return st.db.execute("select connector, location, who, why from signed order by connector, location").fetchall()
        finally:
            st.db.close()

    def test_a_record_that_changed_is_not_said_to_be_no_change(self):
        (self.app / ".nyx/app.toml").write_text(APP + TWO_KEYS); self.commit("two accounts")
        self.kept.update({("example", "first_key"): "a value", ("example", "second_key"): "a value"})   # both are held already, so nothing is asked for
        before, out = self.signed(), io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.object(sys, "stdin", unittest.mock.Mock(isatty=lambda: True)), \
                unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), \
                unittest.mock.patch.object(connectors, "check", side_effect=["@me", KeyboardInterrupt]):   # the first account answers, the second trial is left
            self.assertEqual(nyx.main(["connect", "app", "example"]), 4)
        self.assertIn("output first: signs in as @me", out.getvalue())   # the first trial was done
        changed = self.signed() != before
        self.assertFalse(changed and "nothing was changed" in out.getvalue(), "the record of the sign-ins changed, and the owner was told that nothing was changed")


if __name__ == "__main__":
    unittest.main()
