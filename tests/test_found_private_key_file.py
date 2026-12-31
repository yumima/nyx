# SPDX-License-Identifier: AGPL-3.0-only
"""A plan that touches a private key's own file, such as certs/server.key, is left to the chief, though docs/DESIGN.md says it never decides about files that hold keys."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import decide


def why(path):
    """Why only the owner decides about a plan that touches this one file. For a plan nothing but the item itself is read."""
    return decide.barred(None, None, None, {"kind": "item", "marks": ("P",), "content": {"title": "renew it", "spec": "do it", "files": [path]}})


class PrivateKeyFile(unittest.TestCase):
    def test_a_file_that_ends_in_key_is_the_owners(self):
        self.assertEqual(why("certs/key.pem"), "it touches files about keys")   # the same kind of file under another name is kept from the chief
        self.assertEqual(why("src/HotKeyMap.ts"), "")                           # and a key of a keyboard is not
        for path in ("certs/server.key", "server.key"):
            self.assertEqual(why(path), "it touches files about keys", path)


if __name__ == "__main__":
    unittest.main()
