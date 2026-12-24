# SPDX-License-Identifier: AGPL-3.0-only
"""`ops.add_repository` promises "Nothing is listed, and the clone is removed, when its .nyx is not usable", but it removes the clone only when the path was never listed: a repository that was already listed keeps its unusable checkout on disk, so nothing is removed."""
import os, pathlib, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, ops, run
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class Hosted(Fixture):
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


class Added(Hosted):
    def test_the_clone_is_removed_when_its_nyx_is_not_usable_even_if_it_was_already_listed(self):
        config, wrong = ops.add_repository(self.new, "owner/example")   # listed once, while its .nyx is usable
        self.assertIsNotNone(config, wrong)
        (self.app / ".nyx/app.toml").write_text("not = 'usable'\n")
        self.push("broken")
        config, wrong = ops.add_repository(self.new, "owner/example")   # the same repository, now unusable
        self.assertIsNone(config)
        self.assertTrue(wrong)
        self.assertFalse(self.where.exists(), "the clone of an unusable .nyx is left on disk in Nyx's own folder")


if __name__ == "__main__":
    unittest.main()
