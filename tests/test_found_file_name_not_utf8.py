# SPDX-License-Identifier: AGPL-3.0-only
"""A file under .nyx whose name is not UTF-8 makes read_main raise UnicodeDecodeError, which applications() does not
catch: one application's file name stops the reading of every application, instead of that one being read or refused."""
import os
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import run


class FileNameNotUtf8(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name).resolve()
        self.app = root / "app"
        (self.app / ".nyx").mkdir(parents=True)
        config = root / "config"
        config.mkdir()
        (config / "apps").write_text(f"{self.app}\n", encoding="utf-8")
        self.home = types.SimpleNamespace(config=config)

        def git(*args):
            subprocess.run(["git", "-C", str(self.app), *args], check=True, capture_output=True)
        git("init")
        (self.app / ".nyx" / "app.toml").write_bytes(b'name = "x"\n')
        try:
            with open(os.path.join(os.fsencode(self.app / ".nyx"), b"note-\xff.md"), "wb") as file:   # a name git keeps as these bytes
                file.write(b"a note\n")
        except OSError:
            self.skipTest("this computer's files take no name that is not UTF-8")
        git("add", "-A")
        git("-c", "user.name=t", "-c", "user.email=t" + "@example.invalid", "commit", "-m", "one")
        git("update-ref", "refs/remotes/origin/main", "HEAD")

    def test_the_application_is_read_or_refused_and_the_others_go_on(self):
        try:
            found = run.applications(self.home)
        except ValueError as error:
            self.fail(f"a file name under .nyx that is not UTF-8 stopped every application: {type(error).__name__}")
        self.assertEqual([app.path for app in found.values()], [self.app])


if __name__ == "__main__":
    unittest.main()
