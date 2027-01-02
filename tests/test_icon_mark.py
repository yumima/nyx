# SPDX-License-Identifier: AGPL-3.0-only
"""The mark the installer keeps of Nyx's icon: what failed and could still be done is tried again at the next install,
there alone, and an icon that was taken off stays off. The real installer runs the real Nyx."""
import os, pathlib, shutil, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
OPEN = "Open Nyx from its icon."
DEAF = "not put in the dock: gsettings did not change its list"

GSETTINGS = '''#!/bin/sh
if [ -e "$TOP/no-gnome" ]; then echo "No such schema" >&2; exit 1; fi
case "$1" in
    get) cat "$TOP/dock" ;;
    set) [ -e "$TOP/deaf" ] || printf '%s\\n' "$4" > "$TOP/dock" ;;
esac
'''
TOOLS = {"xdg-user-dir": '#!/bin/sh\necho "$HOME/Desktop"\n', "gio": "#!/bin/sh\n", "bwrap": "#!/bin/sh\n", "systemctl": "#!/bin/sh\nexit 1\n", "gsettings": GSETTINGS}
ACCOUNT = "import os, pwd, types\npwd.getpwuid = lambda number: types.SimpleNamespace(pw_dir=os.environ['HOME'])\n"   # read by Python at its start: the home here is the account's own, and its dock a stand-in


@unittest.skipIf(sys.platform == "darwin", "the stand-ins are those of a Linux desktop")
class IconMark(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.top = pathlib.Path(folder.name).resolve(); source, tools, home = self.top / "source", self.top / "tools", self.top / "home"
        self.desk = home / "Desktop"; self.desk.mkdir(parents=True); source.mkdir(); tools.mkdir()
        self.program, self.dock = home / ".local/share/nyx", self.top / "dock"
        self.icon, self.entry = self.desk / "nyx.desktop", home / ".local/share/applications/nyx.desktop"
        self.dock.write_text("['files.desktop']\n")
        for name, text in TOOLS.items(): (tools / name).write_text(text); (tools / name).chmod(0o755)
        (tools / "python3").symlink_to(sys.executable); (self.top / "account").mkdir(); (self.top / "account/sitecustomize.py").write_text(ACCOUNT)
        (self.top / "gitconfig").write_text(f'[user]\n\tname = t\n\temail = t@example.com\n[url "file://{source}"]\n\tinsteadOf = https://github.com/hanlexon/nyx\n')
        self.env = {"PATH": f"{tools}:/usr/bin:/bin", "HOME": str(home), "TOP": str(self.top), "GIT_CONFIG_GLOBAL": str(self.top / "gitconfig"),
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_ALLOW_PROTOCOL": "file", "DISPLAY": ":0", "PYTHONPATH": str(self.top / "account")}
        for path in ROOT.glob("*.py"): shutil.copy(path, source)
        (source / ".gitignore").write_text("__pycache__/\n")
        for words in (("init", "-q", "-b", "main"), ("add", "."), ("commit", "-q", "-m", "one"), ("tag", "v0.0.1")): self.git(source, *words, check=True)
    def git(self, folder, *words, check=False):
        return subprocess.run(["git", "-C", str(folder), *words], env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=check).stdout.strip()
    def install(self):
        done = subprocess.run(["sh", str(ROOT / "site/install.sh")], env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, start_new_session=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout.splitlines()
    def mark(self): return self.git(self.program, "config", "--get", "nyx.icon")

    def test_what_failed_is_tried_again_and_what_was_taken_off_is_not(self):
        deaf = self.top / "deaf"; deaf.touch()
        self.desk.chmod(0o500); self.addCleanup(self.desk.chmod, 0o700)
        if os.access(self.desk, os.W_OK): self.skipTest("this account writes to a folder that takes no writing")
        said = self.install()
        self.assertTrue(any(line.startswith("no icon was put on the desktop: ") for line in said), said)
        self.assertIn(DEAF, said); self.assertNotIn(OPEN, said); self.assertEqual(self.mark(), "desktop dock"); self.assertTrue(self.entry.is_file())
        self.desk.chmod(0o700); said = self.install()   # the desktop takes it now, the dock does not
        self.assertTrue(self.icon.is_file(), said); self.assertIn(DEAF, said); self.assertIn(OPEN, said); self.assertEqual(self.mark(), "dock")
        deaf.unlink(); said = self.install()
        self.assertIn("in the dock", said); self.assertIn("nyx.desktop", self.dock.read_text()); self.assertEqual(self.mark(), "yes")
        self.icon.unlink(); self.dock.write_text("[]\n"); said = self.install()
        self.assertFalse(self.icon.exists()); self.assertEqual(self.dock.read_text(), "[]\n"); self.assertNotIn(OPEN, said)

    def test_the_newest_version_is_taken_and_a_tag_of_another_form_is_none(self):
        source = self.top / "source"
        for tag in ("v0.0.2", "v0.0.2.1", "v9", "v9.0.0-rc1", "v1.2.3.4.5"): self.git(source, "commit", "-q", "--allow-empty", "-m", tag, check=True); self.git(source, "tag", tag, check=True)
        self.assertIn("Installing v0.0.2.1...", self.install()); self.assertEqual(self.git(self.program, "describe", "--tags"), "v0.0.2.1")

    def test_no_place_for_an_icon_is_no_failure(self):
        (self.top / "no-gnome").touch(); self.desk.rmdir(); said = self.install()
        self.assertIn("no desktop folder here: no icon was put on the desktop", said); self.assertIn("no GNOME here: Nyx was put in no dock", said)
        self.assertNotIn(OPEN, said); self.assertEqual(self.mark(), "yes")

    def test_one_taken_off_stays_off_while_the_other_place_is_tried_again(self):
        deaf = self.top / "deaf"; deaf.touch(); self.install(); self.assertTrue(self.icon.is_file()); self.assertEqual(self.mark(), "dock")
        self.icon.unlink(); said = self.install()
        self.assertFalse(self.icon.exists(), said); self.assertIn(DEAF, said); self.assertNotIn(OPEN, said); self.assertEqual(self.mark(), "dock")
        deaf.unlink(); said = self.install()
        self.assertFalse(self.icon.exists(), said); self.assertIn("in the dock", said); self.assertIn(OPEN, said); self.assertEqual(self.mark(), "yes")

    def test_a_copy_from_before_the_mark_gets_its_icons_though_it_was_listed(self):
        self.install(); self.git(self.program, "config", "--unset-all", "nyx.icon", check=True); self.icon.unlink(); self.dock.write_text("[]\n"); said = self.install()   # as a version that only listed itself left it
        self.assertTrue(self.icon.is_file(), said); self.assertIn("nyx.desktop", self.dock.read_text()); self.assertEqual(self.mark(), "yes")


if __name__ == "__main__":
    unittest.main()
