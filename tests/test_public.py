# SPDX-License-Identifier: AGPL-3.0-only
"""This repository is public. Nothing about anyone's own applications may be in it."""
import os, pathlib, re, shutil, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import nyx
from ops import VERSION as nyx_version

PRIVATE = {"a home folder": re.compile(r"/(?:home|Users)/[a-z]"), **nyx.SECRETS}


def leaks(text, app_names=()):
    found = [what for what, pattern in PRIVATE.items() if pattern.search(text)]
    return found + (["a private application's name"] if any(re.search(re.escape(name), text, re.I) for name in app_names) else [])   # never which: what a test says can end in a public issue


def publisher():
    """The account this working copy came from."""
    url = subprocess.run(["git", "-C", str(ROOT), "config", "--get", "remote.origin.url"], capture_output=True, text=True).stdout.strip()
    return match[1] if (match := re.search(r"github\.com[/:]([A-Za-z0-9-]+)/", url)) else ""


def without_addresses(text, account):
    """The text without that account where it is part of a public address or the link home: an application may be called as the account is, and is still looked for everywhere else."""
    return re.sub(rf"(?<![\w-]){re.escape(account)}(?=/[\w.-]|\.github\.io|</(?:a|span)>|\|yumima\)/nyx)", "", text) if account else text


def repository(path):
    """The repository a folder belongs to, the same for a checkout and for every other working copy of it."""
    done = subprocess.run(["git", "-C", str(path), "rev-parse", "--git-common-dir"], capture_output=True, text=True)
    return (path / done.stdout.strip()).resolve() if done.returncode == 0 else path.resolve()


def published(root):
    """Whether this working copy is a version of Nyx as it was published, with nothing changed: an update runs these tests on one, on the computer of someone whose application may be called by any word."""
    asked = lambda *args: subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True).stdout.split("\n")
    return any(nyx_version.fullmatch(one) for one in asked("tag", "--points-at", "HEAD")) and asked("status", "--porcelain") == [""]


def names(apps):
    """What the applications listed there are called, by their folders and by their own settings; this repository, when Nyx looks after itself, is no private application."""
    found = set()
    for app in nyx.app_paths(apps):
        if repository(app) != repository(ROOT):
            kept = nyx.settings_folder(app, apps)
            found |= {app.name, *(config["name"] for config in (nyx.load(files)[0] for files in (nyx.read_folder(kept), nyx.on_main(kept)) if files) if config)}
    return sorted(found)


class Public(unittest.TestCase):
    def test_this_repository_holds_no_settings_of_its_own(self):
        """Whoever clones Nyx gets Nyx, and not the application its maintainer looks after with it."""
        listed = subprocess.run(["git", "ls-files", "-c", ".nyx"], cwd=ROOT, capture_output=True, text=True, check=True).stdout; self.assertEqual(listed, ""); self.assertIn("/.nyx/", (ROOT / ".gitignore").read_text().split())
    def test_no_file_that_git_would_publish_is_private(self):
        self.assertEqual(self.found(()), {})
    def test_no_file_that_git_would_publish_names_a_private_application(self):
        apps = pathlib.Path(os.environ.get("NYX_OWNERS") or os.environ.get("NYX_CONFIG", "~/.config/nyx")).expanduser() / "apps"
        if not apps.is_file(): self.skipTest("no list of applications is on this computer, so no name was looked for")
        if published(ROOT): self.skipTest("this is a version as it was published, whatever the applications here are called")
        self.assertEqual(self.found(names(apps)), {})
    def found(self, private):
        files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
        files = [f for f in files if f and (ROOT / f).is_file()]
        self.assertIn("nyx.py", files)
        account = publisher()
        return {f: found for f in files if (found := leaks(without_addresses(f + "\n" + (ROOT / f).read_text(encoding="utf-8"), account), private))}

    def test_an_application_is_looked_for_by_its_folder_and_by_its_own_name(self):
        with tempfile.TemporaryDirectory() as folder:
            app = pathlib.Path(folder) / "someone-shop-copy"; shutil.copytree(ROOT / "examples/template/.nyx", app / ".nyx")
            settings = app / ".nyx/app.toml"; settings.write_text(re.sub(r'(?m)^name = .*$', 'name = "my-shop"', settings.read_text(encoding="utf-8"), count=1), encoding="utf-8")
            (pathlib.Path(folder) / "apps").write_text(f"{app}\n{ROOT}\n", encoding="utf-8")
            self.assertEqual(names(pathlib.Path(folder) / "apps"), ["my-shop", "someone-shop-copy"])
    def test_the_runner_tells_where_the_owners_list_is(self):
        if "NYX_OWNERS" in os.environ: self.assertNotEqual(os.environ["NYX_OWNERS"], os.environ["NYX_CONFIG"])
        self.assertIn('"NYX_OWNERS": os.environ.get("NYX_CONFIG", "~/.config/nyx")', (ROOT / "tests/__main__.py").read_text(encoding="utf-8"))

    def test_the_names_on_a_computer_say_nothing_of_a_version_that_is_published(self):
        with tempfile.TemporaryDirectory() as folder:
            git = lambda *args: subprocess.run(["git", "-C", folder, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)
            git("init", "-q"); git("commit", "-q", "--allow-empty", "-m", "one"); self.assertFalse(published(folder))
            git("tag", "try"); self.assertFalse(published(folder)); git("tag", "v1.2.3"); self.assertTrue(published(folder))
            (pathlib.Path(folder) / "new.py").write_text("shop"); self.assertFalse(published(folder))   # what is written since is looked at
            git("add", "-A"); git("commit", "-q", "-m", "two"); self.assertFalse(published(folder))

    def test_the_publishers_account_is_no_private_name_in_an_address_and_is_one_elsewhere(self):
        told = lambda text: leaks(without_addresses(text, "my-shop"), ["my-shop"])
        for address in ("https://github.com/my-shop/nyx", "https://my-shop.github.io/nyx/", '<a href="/">my-shop</a>'): self.assertEqual(told(address), [])
        for text in ("tested on my-shop", "My-Shop's orders", "my-shop.com", "see not-my-shop/x"): self.assertEqual(told(text), ["a private application's name"])

    def test_it_can_fail(self):
        self.assertEqual(leaks("see /ho" + "me/sam/notes"), ["a home folder"])
        self.assertEqual(leaks("sam" + "@corp.com"), ["an email address"])
        self.assertEqual(leaks("AKIA" + "A" * 16), ["a key"])
        self.assertEqual(leaks("tested on My-Shop", ["my-shop"]), ["a private application's name"])


if __name__ == "__main__":
    unittest.main()
