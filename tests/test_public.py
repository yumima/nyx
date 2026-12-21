# SPDX-License-Identifier: AGPL-3.0-only
"""This repository is public. Nothing about anyone's own applications may be in it."""
import pathlib, re, subprocess, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PRIVATE = {
    "a home folder": re.compile(r"/(?:home|Users)/[a-z]"),
    "an email address": re.compile(r"[\w.+-]+@(?!example\.com)[\w-]+\.[a-z]{2,}", re.I),
    "a key": re.compile(r"AKIA[0-9A-Z]{16}|gh[pousr]_\w{20,}|github_pat_\w{20,}|sk-[\w-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY"),
}


def leaks(text, app_names=()):
    found = [what for what, pattern in PRIVATE.items() if pattern.search(text)]
    return found + [f"the private app {name}" for name in app_names if re.search(re.escape(name), text, re.I)]


class Public(unittest.TestCase):
    def test_no_file_that_git_would_publish_is_private(self):
        names = [p.name for p in (ROOT / "apps").glob("*") if p.is_dir()]
        files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
        files = [f for f in files if f and (ROOT / f).is_file()]
        self.assertIn("nyx.py", files)
        self.assertEqual([f for f in files if f == "apps" or f.startswith("apps/")], [])
        self.assertEqual({f: found for f in files if (found := leaks(f + "\n" + (ROOT / f).read_text(encoding="utf-8"), names))}, {})

    def test_it_can_fail(self):
        self.assertEqual(leaks("see /ho" + "me/sam/notes"), ["a home folder"])
        self.assertEqual(leaks("sam" + "@corp.com"), ["an email address"])
        self.assertEqual(leaks("AKIA" + "A" * 16), ["a key"])
        self.assertEqual(leaks("tested on My-Shop", ["my-shop"]), ["the private app my-shop"])


if __name__ == "__main__":
    unittest.main()
