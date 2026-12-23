# SPDX-License-Identifier: AGPL-3.0-only
"""`run.cleared` promises to remove a copy of the main branch, and nothing else. Where git refuses, it gives back the
right to change every folder it meets as it walks the copy, and `os.walk` names a link to a folder among the folders:
`os.chmod` follows the link. A program started in the copy that leaves a link to a folder outside it (`ln -s <folder> .`)
has that folder's rights set to 0700 by Nyx: a folder the owner closed to writing is opened, one shared is closed."""
import contextlib
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import run


class ClearingACopyChangesRightsOutsideIt(unittest.TestCase):
    def setUp(self):
        top = tempfile.TemporaryDirectory()
        self.addCleanup(top.cleanup)
        root = pathlib.Path(top.name).resolve()
        self.repository, self.folder, self.outside = root / "app", root / "work" / "look-plan", root / "owners"
        self.repository.mkdir()
        subprocess.run(["git", "-C", str(self.repository), "init"], check=True, capture_output=True)
        self.folder.mkdir(parents=True)   # a copy git no longer knows: it refuses, and the folder is removed by hand
        (self.folder / "kept.txt").write_text("on main\n")
        self.outside.mkdir()
        os.chmod(self.outside, 0o500)   # the owner's own folder, closed to writing

        def restore():   # so that the test's own folder can be removed, whatever the code did
            with contextlib.suppress(OSError):
                os.chmod(self.outside, 0o700)
        self.addCleanup(restore)

    def test_a_link_left_in_the_copy_does_not_change_the_rights_of_the_folder_it_names(self):
        os.symlink(self.outside, self.folder / "way-out")   # what a program started there can do: ln -s <folder> way-out
        run.cleared(self.repository, self.folder)
        self.assertFalse(os.path.lexists(self.folder), "the copy of the main branch was not removed")
        self.assertTrue(self.outside.is_dir(), "the folder outside the copy is gone")
        self.assertEqual(stat.S_IMODE(os.stat(self.outside).st_mode), 0o500,
                         "removing the copy changed the rights of a folder outside it, through a link left in the copy")


if __name__ == "__main__":
    unittest.main()
