# SPDX-License-Identifier: AGPL-3.0-only
"""An account whose location in the settings names the port https has anyway is not found to be there, so it is added a second time and what is written to it is answered twice."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, service
from test_path import APP

TOOT = "https://social.example.com/@name"
WITH_PORT = "https://social.example.com:443/@name"   # the same place: 443 is where https goes when no port is named


class AccountAddedTwiceWithItsPort(unittest.TestCase):
    def test_an_account_that_is_there_with_its_port_is_not_added_again(self):
        files = {"app.toml": APP.encode(), "jobs/notes.md": b"what to do\n", "jobs/post.md": b"what to do\n", "cases/notes.toml": b"", "cases/post.toml": b""}
        name, made, why = service.account_files(files, "mastodon", TOOT)
        self.assertEqual((name, why), ("mastodon", ""))
        files |= made
        self.assertIn("is there already", service.account_files(files, "mastodon", TOOT)[2])   # written the same way, it is found
        files["app.toml"] = files["app.toml"].replace(TOOT.encode(), WITH_PORT.encode())
        config, wrong = nyx.load(files)
        self.assertEqual(wrong, [])   # settings Nyx takes as they are
        self.assertEqual(config["sources"]["mastodon-mentions"]["location"], WITH_PORT)
        name, made, why = service.account_files(files, "mastodon", TOOT)
        self.assertIsNone(made, f"one account stands in the settings twice, the second time as {name}")
        self.assertIn("is there already", why)


if __name__ == "__main__":
    unittest.main()
