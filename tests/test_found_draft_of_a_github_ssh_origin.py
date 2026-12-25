# SPDX-License-Identifier: Apache-2.0
"""A draft of an application whose git origin is at GitHub names that repository's issues, not a stranger's:
origin_repo(path, host) promises "only where the address is at that host", and drafted() passes github=bool(...) from it,
yet the ssh form of a GitHub address (git@github.com:owner/name) is refused by that check, so the draft keeps owner/name.
"""
import pathlib
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import run          # noqa: E402
import service      # noqa: E402

AT = chr(64)
COMMIT = "0123456789abcdef" * 4 + "0123456789abcdef"


class OriginAtGitHub(unittest.TestCase):
    def test_an_ssh_origin_at_github_is_read_as_that_repository(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = pathlib.Path(temporary) / "app"
            folder.mkdir()
            run.git(folder, "init", "-q")
            for address in ("git" + AT + "github.com:owner/name.git", "ssh://git" + AT + "github.com/owner/name.git",
                           "https://github.com/owner/name.git"):
                run.git(folder, "config", "remote.origin.url", address)
                self.assertEqual(service.origin_repo(folder), "owner/name", address)          # the repository is read
                self.assertEqual(service.origin_repo(folder, "github.com"), "owner/name", address)   # and it is at GitHub
                files, wrong = service.draft_files("bare", "owner/name", "make test", COMMIT,
                                                  github=bool(service.origin_repo(folder, "github.com")))
                self.assertIsNotNone(files, (address, wrong))
                text = files["app.toml"].decode("utf-8")
                self.assertIn('location = "https://api.github.com/repos/owner/name"\n', text,
                              f"{address}: the draft reads a stranger's issues, not this application's own repository")


if __name__ == "__main__":
    unittest.main()
