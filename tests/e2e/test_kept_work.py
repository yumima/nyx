# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx is killed while the tests of a finished change run, end to end: the next run goes on from that change, its engine was asked once, and there is one pull request."""
import os, pathlib, signal, sqlite3, subprocess, sys, time, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class KeptWork(world.World):
    def test_killed_during_the_tests_it_is_gone_on_with(self):
        waits, began = self.top / "waits", self.top / "began"; (self.app / "test.sh").write_text(f'touch "{began}"\nwhile test -e "{waits}"; do sleep 0.1; done\ntest "$(cat price.txt)" -gt 0\n'); self.merge()
        self.begin(); self.agent(); host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\n'); self.nyx("connect", "engine", "claude-code"); waits.touch()
        process = subprocess.Popen([sys.executable, str(world.ROOT / "nyx.py"), "ask", "shop", "builder", "Make the price 12."], env=self.env, cwd=self.home, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            until = time.monotonic() + 40
            while not began.exists() and time.monotonic() < until: time.sleep(0.05)
            self.assertTrue(began.exists()); self.assertIsNone(process.poll())
        finally: os.killpg(process.pid, signal.SIGKILL); process.wait(); waits.unlink()
        self.nyx("run", "shop", "builder"); (pull,) = self.items("pull-request"); self.assertIn("1 passed", pull["content"]["tests"]); self.nyx("run", "shop", "builder"); self.assertEqual(len(self.items("pull-request")), 1)
        with sqlite3.connect(self.data / "state.db") as db: self.assertEqual(db.execute("select count(*) from askings where job = 'builder'").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
