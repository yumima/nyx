# SPDX-License-Identifier: AGPL-3.0-only
"""A connector's last words still hold an address the ledger refuses, when it is joined to another by a hyphen: taking out the first uncovers the second."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, nyx


class JoinedAddresses(unittest.TestCase):
    def test_last_words_hold_nothing_the_ledger_would_refuse(self):
        one, other = "me" + "@" + "customer.example", "you" + "@" + "customer.example"
        said = connectors.last_words(f"no thread {one}-{other}".encode())
        self.assertTrue(said.startswith("no thread …"), said)
        self.assertEqual([what for what, pattern in nyx.SECRETS.items() if pattern.search(said)], [], said)   # what ledger.append looks for


if __name__ == "__main__":
    unittest.main()
