# SPDX-License-Identifier: AGPL-3.0-only
"""A key that is there but cannot be read is not said to be gone: keys.get returns None for a value the key store
could not answer for, and drop() then says it was held and removes its file, so the value is lost.
"""
import pathlib
import tempfile
import unittest

import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "examples" / "template"))

import keys


class Home:
    def __init__(self, root):
        self.config = pathlib.Path(root) / ".nyx"


class KeyNotReadIsNotGone(unittest.TestCase):
    def test_a_key_that_cannot_be_read_is_not_dropped(self):
        with tempfile.TemporaryDirectory() as root:
            home = Home(root)
            keys.put(home, "app", "token", "a value")
            self.assertEqual(keys.get(home, "app", "token"), "a value")

            # the key store now fails for every question asked of it: nothing is missing, it just cannot answer
            def refuse(*args, **kwargs):
                raise keys.Unavailable("the key store failed")

            real_asked = keys.asked
            keys.asked = refuse
            try:
                self.assertIsNone(keys.get(home, "app", "token"))   # None: it could not be read, not that it is gone
                held = keys.drop(home, "app", "token")
            finally:
                keys.asked = real_asked

            self.assertFalse(held, "a key the computer could not answer for was said to be held and its file removed")
            self.assertTrue(keys.place(home, "app", "token").is_file(),
                            "the file of a key that was only unreadable is gone: the value cannot come back")


if __name__ == "__main__":
    unittest.main()
