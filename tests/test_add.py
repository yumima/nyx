# SPDX-License-Identifier: AGPL-3.0-only
"""An application is added straight from its repository. A bare repository on this computer stands in for the code host."""
import contextlib, io, os, pathlib, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, ops, run
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class Hosted(Fixture):
    """The fixture's application, pushed to a bare repository that git is told to use in place of https://github.com/."""
    def setUp(self):
        Fixture.setUp(self)
        self.bare = self.root / "host/owner/example.git"
        subprocess.run(["git", "clone", "--quiet", "--bare", str(self.app), str(self.bare)], check=True, capture_output=True)
        rewrite = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.{self.root}/host/.insteadOf", "GIT_CONFIG_VALUE_0": "https://github.com/"}
        patch = unittest.mock.patch.dict(os.environ, rewrite); patch.start(); self.addCleanup(patch.stop)
        self.new = run.Home(self.root / "new/config", self.root / "new/data")
        self.where = self.new.data / "checkouts" / "owner-example"
    def push(self, message):
        self.commit(message); self.git("push", "--quiet", str(self.bare), "HEAD:main")


class Clone(Hosted):
    def test_a_repository_is_cloned_once_then_fetched_and_a_failed_clone_leaves_nothing(self):
        where, wrong = ops.clone(self.new, "owner/example")
        self.assertEqual((where, wrong), (self.where, []))
        self.assertTrue((where / ".nyx/app.toml").is_file())

        (self.app / "later.txt").write_text("later\n"); self.push("later")
        (where / "left.txt").write_text("kept\n")
        self.assertEqual(ops.clone(self.new, "https://github.com/owner/example.git"), (self.where, []))
        self.assertTrue((where / "later.txt").is_file()) and self.assertTrue((where / "left.txt").is_file())

        gone, wrong = ops.clone(self.new, "owner/missing")
        self.assertIsNone(gone)
        self.assertIn("was not cloned", wrong[0])
        self.assertFalse((self.new.data / "checkouts/owner-missing").exists())

        self.assertIn("is not a clone of", ops.clone(self.new, "https://example.com/owner/example")[1][0])
        self.assertTrue(self.where.exists())

        with unittest.mock.patch.object(subprocess, "run", side_effect=AssertionError("git was started")):
            for wrong in ("--upload-pack=x/y", "file:///tmp/owner/example", "https://someone:word@example.com/owner/example"):
                self.assertIsNone(ops.clone(self.new, wrong)[0])


class Address(unittest.TestCase):
    def test_only_owner_name_and_https_addresses_are_repositories(self):
        self.assertEqual(ops.repository("owner/example"), ("https://github.com/owner/example", "owner-example", ""))
        self.assertEqual(ops.repository("https://example.com/owner/example.git"), ("https://example.com/owner/example", "owner-example", ""))
        for wrong in ("-owner/example", "--upload-pack=x/y", "https://someone:word@example.com/owner/example",
                      "https://someone@example.com/owner/example", "file:///tmp/owner/example", "/tmp/owner/example",
                      "./owner/example", "../owner/example", "~/owner/example", "owner/..", "owner/.git",
                      "http://example.com/owner/example", "ssh://example.com/owner/example",
                      "example.com:owner/example", "https://example.com/owner", "owner/example\n", "owner", "", None):
            address, folder, why = ops.repository(wrong)
            self.assertEqual((address, folder), (None, None), wrong)
            self.assertIn("is not a repository", why)


if __name__ == "__main__":
    unittest.main()
