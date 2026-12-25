# SPDX-License-Identifier: AGPL-3.0-only
"""A server of neither network that answers every path with a JSON object is taken for Bluesky, so its owner is asked for a key to send there."""
import io, json, pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect


def answering(found):
    """In the place of the network: every path is answered with 200 and this."""
    return lambda request, timeout: io.BytesIO(json.dumps(found).encode())


class AnyJsonTakenAsBluesky(unittest.TestCase):
    def test_a_server_that_only_says_not_found_in_json_is_of_neither_network(self):
        real = {"did": "did:web:pds.example.com", "availableUserDomains": [".pds.example.com"]}   # what describeServer answers
        self.assertEqual(connect.network_of("pds.example.com", answering(real)), "bluesky")
        for found in ({"error": "not found"}, {}):
            with self.subTest(found), self.assertRaises(connect.Refused):
                connect.network_of("shop.example.com", answering(found))


if __name__ == "__main__":
    unittest.main()
