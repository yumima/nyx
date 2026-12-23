# SPDX-License-Identifier: AGPL-3.0-only
"""An application is added straight from its repository. A bare repository on this computer stands in for the code host."""
import contextlib, io, os, pathlib, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, ops, run
import test_path


class Address(unittest.TestCase):
    def test_only_owner_name_and_https_addresses_are_repositories(self):
        self.assertEqual(ops.repository("owner/example"), ("https://github.com/owner/example", "owner-example", ""))
        self.assertEqual(ops.repository("https://example.com/owner/example.git"), ("https://example.com/owner/example", "owner-example", ""))
        for wrong in ("-owner/example", "--upload-pack=x/y", "https://someone:word@example.com/owner/example",
                      "https://someone@example.com/owner/example", "file:///tmp/owner/example", "/tmp/owner/example",
                      "./owner/example", "../owner/example", "~/owner/example", "owner/..", "owner/.git",
                      "http://example.com/owner/example", "ssh://example.com/owner/example",
                      "example.com:owner/example", "https://example.com/owner", "owner/example\n", "owner", "", None):
            address, folder, why = ops.repository(wrong)
            self.assertEqual((address, folder), (None, None), wrong)
            self.assertIn("is not a repository", why)


if __name__ == "__main__":
    unittest.main()
