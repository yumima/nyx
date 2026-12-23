# SPDX-License-Identifier: AGPL-3.0-only
"""The .nyx folder read from git: every file as it is, with two programs and not one per file."""
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import nyx

FILES = {
    "app.toml": b'name = "x"\n',
    "jobs/a job.md": b"two\nlines",
    "cases/empty.toml": b"",
    "notes/raw.md": b"\x00\n\xff\n\n",
}


class ReadMain(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = pathlib.Path(folder.name)

        def git(*args):
            subprocess.run(["git", "-C", str(self.path), *args], check=True, capture_output=True)
        git("init")
        for name, data in FILES.items():
            file = self.path / ".nyx" / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        (self.path / "README.md").write_bytes(b"outside\n")
        git("add", "-A")
        git("-c", "user.name=t", "-c", "user.email=t" + "@example.invalid","commit", "-m", "one")

    def test_every_file_under_nyx_with_its_bytes(self):
        files = nyx.read_main(self.path, ref="HEAD")
        self.assertEqual(files, FILES)
        self.assertNotIn("README.md", files)

    def test_two_programs_however_many_files(self):
        with mock.patch.object(nyx.subprocess, "run", wraps=subprocess.run) as ran:
            nyx.read_main(self.path, ref="HEAD")
        self.assertEqual(ran.call_count, 2)

    def test_a_branch_that_is_not_there_is_refused(self):
        with self.assertRaises(subprocess.CalledProcessError):
            nyx.read_main(self.path, ref="no-such-branch")


if __name__ == "__main__":
    unittest.main()
