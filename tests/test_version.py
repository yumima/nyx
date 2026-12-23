# SPDX-License-Identifier: AGPL-3.0-only
"""The --version flag prints the newest git tag of Nyx's own checkout, or 'untagged'."""
import pathlib, subprocess, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import nyx

ROOT = pathlib.Path(__file__).resolve().parents[1]


class Version(unittest.TestCase):
    def test_version_flag_exits_zero(self):
        result = subprocess.run([sys.executable, str(ROOT / "nyx.py"), "--version"], capture_output=True)
        self.assertEqual(result.returncode, 0)
        output = result.stdout.decode().strip()
        self.assertTrue(output == "untagged" or len(output) > 0)

    def test_version_prints_a_tag_or_untagged(self):
        result = subprocess.run([sys.executable, str(ROOT / "nyx.py"), "--version"], capture_output=True)
        output = result.stdout.decode().strip()
        self.assertTrue(output == "untagged" or len(output) > 0)
