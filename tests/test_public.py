# SPDX-License-Identifier: AGPL-3.0-only
"""This repository is public. Nothing about anyone's own applications may be in it."""
import pathlib, re, subprocess, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import nyx

PRIVATE = {"a home folder": re.compile(r"/(?:home|Users)/[a-z]"), **nyx.SECRETS}


def leaks(text, app_names=()):
    found = [what for what, pattern in PRIVATE.items() if pattern.search(text)]
    return found + [f"the private app {name}" for name in app_names if re.search(re.escape(name), text, re.I)]


def repository(path):
    """The repository a folder belongs to, the same for a checkout and for every other working copy of it."""
    done = subprocess.run(["git", "-C", str(path), "rev-parse", "--git-common-dir"], capture_output=True, text=True)
    return (path / done.stdout.strip()).resolve() if done.returncode == 0 else path.resolve()


class Public(unittest.TestCase):
    def test_no_file_that_git_would_publish_is_private(self):
        names = [app.name for app in nyx.app_paths() if repository(app) != repository(ROOT)]   # this repository, when Nyx looks after itself, is no private application
        files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
        files = [f for f in files if f and (ROOT / f).is_file()]
        self.assertIn("nyx.py", files)
        self.assertEqual({f: found for f in files if (found := leaks(f + "\n" + (ROOT / f).read_text(encoding="utf-8"), names))}, {})

    def test_it_can_fail(self):
        self.assertEqual(leaks("see /ho" + "me/sam/notes"), ["a home folder"])
        self.assertEqual(leaks("sam" + "@corp.com"), ["an email address"])
        self.assertEqual(leaks("AKIA" + "A" * 16), ["a key"])
        self.assertEqual(leaks("tested on My-Shop", ["my-shop"]), ["the private app my-shop"])


if __name__ == "__main__":
    unittest.main()
