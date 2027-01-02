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

    def test_a_loop_ended_by_ctrl_c_counts_for_nothing_and_by_a_signal_counts_as_one(self):
        """Ctrl-C reaches the loop and its programs at once, and the loop's own signal comes behind it."""
        import json
        waits, began = self.top / "waits", self.top / "began"; (self.app / "test.sh").write_text(f'touch "{began}"\nwhile test -e "{waits}"; do sleep 0.1; done\ntest "$(cat price.txt)" -gt 0\n'); self.merge()
        self.begin(); self.agent(); host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\n'); self.nyx("connect", "engine", "claude-code"); waits.touch(); import run, service
        home = run.Home(self.config, self.data); self.assertEqual(service.ask(home, "shop", "builder", "Make the price 12.", service.owner(home))["result"], "asked"); seen = []
        def note():
            with sqlite3.connect(self.data / "state.db") as db: (what,) = db.execute("select what from said where about like 'built/%'").fetchone()
            return json.loads(what)
        for end in (lambda loop: loop.terminate(), lambda loop: os.killpg(loop.pid, signal.SIGINT), lambda loop: os.killpg(loop.pid, signal.SIGINT), lambda loop: loop.terminate()):   # the first ends the run that made it, which is no going on
            began.unlink(missing_ok=True); loop = subprocess.Popen([sys.executable, str(world.ROOT / "nyx.py"), "run"], env=self.env, cwd=self.home, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.default_int_handler))
            until = time.monotonic() + 40
            try:
                while not began.exists() and time.monotonic() < until: time.sleep(0.05)
                self.assertTrue(began.exists())
            finally: end(loop); loop.wait(90)
            time.sleep(0.2); one = note(); seen.append((one["resumed"], one["signalled"]))
        waits.unlink(); self.assertEqual(seen, [(0, 0), (0, 0), (0, 0), (0, 1)])

    def test_a_change_whose_own_tests_kill_nyx_is_set_aside_and_the_next_has_its_turn(self):
        """Its test.sh ends every Nyx that runs it, for real, with SIGKILL."""
        (self.app / "test.sh").write_text('''if test "$(cat price.txt)" = 12; then p=$$; while test "$p" -gt 1; do p=$(ps -o ppid= -p $p | tr -d ' '); if ps -o args= -p $p | grep -q "nyx.py run shop builder"; then kill -9 $p; fi; done; fi\ntest "$(cat price.txt)" -gt 0\n'''); self.merge()
        self.begin(); self.agent(); host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\n'); self.nyx("connect", "engine", "claude-code"); import run, service
        home = run.Home(self.config, self.data)
        for words in ("Make the price 12.", "Say ok in ok.txt."): self.assertEqual(service.ask(home, "shop", "builder", words, service.owner(home))["result"], "asked")
        go = lambda: subprocess.run([sys.executable, str(world.ROOT / "nyx.py"), "run", "shop", "builder"], env=self.env, cwd=self.home, capture_output=True, stdin=subprocess.DEVNULL, timeout=120).returncode
        codes = []
        while len(codes) < 9 and (not codes or codes[-1]): codes.append(go())
        self.assertEqual(codes[-1], 0); self.assertEqual(set(codes[:-1]), {-signal.SIGKILL}); self.assertLessEqual(len(codes), 6)   # the other may have had its turn first
        waiting = self.items(); (aside,) = [one for one in waiting if one["content"].get("what") == "task"]; self.assertIn("Its tests may be what ends Nyx", aside["content"]["why"]); (pull,) = [one for one in waiting if one["kind"] == "pull-request"]; self.assertEqual(pull["content"]["paths"], ["ok.txt"])
        kept = [one for one in self.git("branch", "--list", "nyx/*", "--format=%(refname:short)").split() if one != pull["content"]["branch"]]; self.assertEqual(len(kept), 1); self.assertIn(kept[0], aside["content"]["why"])


if __name__ == "__main__":
    unittest.main()
