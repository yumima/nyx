# SPDX-License-Identifier: AGPL-3.0-only
"""`run.cleared` promises to remove a copy of the main branch "whatever was done to it", by hand where git refuses.
It gives back the right to change a folder only as it walks the copy, and a copy whose own top folder was left without
any right (`chmod 0 .` by the program started there) can't be walked at all: nothing is given back, nothing is removed,
and the copy stays, in the way of every later asking of the same job."""
import contextlib
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import run


class CopyLeftUnreadableAtItsTop(unittest.TestCase):
    def setUp(self):
        if os.geteuid() == 0:
            self.skipTest("the administrator reads a folder whatever its rights are")
        top = tempfile.TemporaryDirectory()
        self.addCleanup(top.cleanup)
        root = pathlib.Path(top.name).resolve()
        self.repository, self.folder = root / "app", root / "work" / "look-plan"
        self.repository.mkdir()
        self.folder.parent.mkdir()

        def git(*args):
            subprocess.run(["git", "-C", str(self.repository), *args], check=True, capture_output=True)
        git("init")
        (self.repository / "kept.txt").write_text("on main\n")
        git("add", "-A")
        git("-c", "user.name=t", "-c", "user.email=t" + "@example.invalid", "commit", "-m", "one")
        git("worktree", "add", "--quiet", "--force", "--detach", str(self.folder), "HEAD")

        def restore():   # so that the test's own folder can be removed, whatever the code did
            with contextlib.suppress(OSError):
                os.chmod(self.folder, 0o700)
        self.addCleanup(restore)

    def test_a_copy_whose_top_folder_was_left_without_any_right_is_removed(self):
        self.assertTrue((self.folder / "kept.txt").exists())   # the copy is there, as the program found it
        os.chmod(self.folder, 0)   # what a program started there can do: chmod 0 .
        run.cleared(self.repository, self.folder)
        self.assertFalse(os.path.lexists(self.folder), "the copy of the main branch was not removed")


if __name__ == "__main__":
    unittest.main()
