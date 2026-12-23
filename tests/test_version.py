# SPDX-License-Identifier: AGPL-3.0-only
"""`nyx --version` says the newest tag of this checkout, or `untagged`."""
import contextlib, io, pathlib, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1])]
import nyx


class Version(unittest.TestCase):
    def said(self, tag):
        out = io.StringIO()
        with unittest.mock.patch.object(nyx, "get_git_tag", lambda: tag), contextlib.redirect_stdout(out):
            self.assertEqual(nyx.main(["--version"]), 0)
        return out.getvalue().strip()

    def test_a_tag_is_said_and_no_tag_is_said_as_untagged(self):
        self.assertEqual(self.said("v1.2.3"), "v1.2.3"); self.assertEqual(self.said("untagged"), "untagged")

    def test_a_checkout_git_cant_describe_is_untagged(self):
        def fails(*args, **more): raise subprocess.CalledProcessError(128, args[0])
        with unittest.mock.patch.object(nyx.subprocess, "run", fails):
            self.assertEqual(nyx.get_git_tag(), "untagged")
        with unittest.mock.patch.object(nyx.subprocess, "run", lambda *args, **more: subprocess.CompletedProcess(args[0], 0, "v9.9.9\n", "")):
            self.assertEqual(nyx.get_git_tag(), "v9.9.9")


if __name__ == "__main__":
    unittest.main()
