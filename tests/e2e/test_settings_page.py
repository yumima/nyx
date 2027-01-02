# SPDX-License-Identifier: AGPL-3.0-only
"""The page Settings, end to end: Nyx runs from a copy that came from somewhere, its owner presses "Check now", and reads that a newer version is out and what is new in it. Nothing is installed."""
import pathlib, re, subprocess, sys, time, unittest, unittest.mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class SettingsPage(world.World):
    def copied(self):
        """A copy of this checkout in the test's home, tagged v0.0.1, whose origin also holds v0.0.2. Returns it, and what asks git in it."""
        copy, far = self.home / "nyx", self.top / "nyx.git"; listed = subprocess.run(["git", "-C", str(world.ROOT), "ls-files", "-z", "-co", "--exclude-standard"], check=True, capture_output=True, text=True).stdout.split("\0")
        for name in listed:
            if name and not name.startswith("tests/") and (world.ROOT / name).is_file(): there = copy / name; there.parent.mkdir(parents=True, exist_ok=True); there.write_bytes((world.ROOT / name).read_bytes())
        (copy / "tests").mkdir(); (copy / "tests/__main__.py").write_text('print("1 of 1 files")\n')
        def git(*words): return subprocess.run(["git", "-C", str(copy), *words], check=True, capture_output=True, text=True, env=self.env).stdout.strip()
        subprocess.run(["git", "init", "-q", "--bare", str(far)], check=True, env=self.env); git("init", "-q"); git("remote", "add", "origin", str(far)); git("add", "-A"); git("commit", "-qm", "a version"); git("tag", "-a", "v0.0.1", "-m", "Nyx 0.0.1")
        git("commit", "-q", "--allow-empty", "-m", "another"); git("tag", "-a", "v0.0.2", "-m", "Nyx 0.0.2\n\nIt tells the time, in <b>any</b> town."); git("push", "-q", "origin", "v0.0.1", "v0.0.2"); git("tag", "-d", "v0.0.2"); git("reset", "-q", "--hard", "v0.0.1")
        return copy, git

    def test_the_owner_reads_which_version_runs_and_what_is_new(self):
        self.begin(); copy, git = self.copied(); before = git("rev-parse", "HEAD")
        with unittest.mock.patch.object(world, "ROOT", copy): _, ask = self.page()   # Nyx is started from the copy
        status, text = ask("GET", "/"); self.assertEqual(status, 200); self.assertIn('view=settings">Settings</a>', text)
        status, text = ask("GET", "/?view=settings"); self.assertEqual(status, 200); self.assertIn("This is Nyx 0.0.1, of ", text); self.assertIn("Nyx has not looked for a newer version yet.", text); self.assertNotIn("is out.", text); self.assertEqual(git("tag"), "v0.0.1")
        self.assertEqual(ask("POST", "/look-newer", token=re.search(r'name="token" value="([^"]+)"', text)[1])[0], 303); end = time.monotonic() + 60
        while "Looking for a newer version." in (text := ask("GET", "/?view=settings")[1]): self.assertLess(time.monotonic(), end); time.sleep(0.2)
        self.assertIn("Nyx last looked ", text); self.assertIn("Nyx 0.0.2 is out.", text); self.assertIn("It tells the time, in &lt;b&gt;any&lt;/b&gt; town.", text); self.assertNotIn("up to date", text.lower())
        self.assertEqual((git("rev-parse", "HEAD"), git("status", "--porcelain")), (before, ""))   # nothing was installed


if __name__ == "__main__":
    unittest.main()
