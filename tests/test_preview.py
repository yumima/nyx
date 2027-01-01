# SPDX-License-Identifier: AGPL-3.0-only
"""An application is seen running before its change is merged: the very commit, on its owner's press, for this computer alone, and nothing of it is left."""
import pathlib, sys, threading, time, unittest, unittest.mock, urllib.error, urllib.request
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import preview, run, service, ui
import test_decide

OWNER = "the-owner"


class Preview(test_decide.Decide):
    def setUp(self): super().setUp(); self.addCleanup(lambda: preview.over(self.home))
    def change(self, id="1", links=(), **more):
        for name, to in links: (self.app / name).symlink_to(to)   # it is committed with the rest of the change
        return super().change(id, **more)
    def go(self, commit=None, who=OWNER): return preview.start(self.home, "example", commit or self.at(), who)
    def read(self, url, **headers):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=5) as said: return said.read().decode()
        except urllib.error.HTTPError as error: error.close(); return error.code
    def copies(self): return [one for one in run.git(self.app, "worktree", "list").splitlines() if "/preview-" in one]
    def pages(self): (self.app / "index.html").write_text("<h1>first</h1>"); (self.app / ".secret").write_text("x"); self.commit("a page"); return self.at()
    def serves(self, command, port):
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text().replace("[build]", f"[build]\nserve = '{command}'\nready_url = \"http://127.0.0.1:{port}/x\"") if "[build]" in path.read_text() else path.read_text() + f"\n[build]\nserve = '{command}'\nready_url = \"http://127.0.0.1:{port}/x\"\n"); self.commit("how it starts")
    def free(self):
        import socket
        with socket.socket() as one: one.bind(("127.0.0.1", 0)); return one.getsockname()[1]

    def test_plain_pages_of_a_change_are_shown_and_its_copy_is_gone_afterwards(self):
        self.pages(); item = self.change(files=(("index.html", "<h1>second</h1>"),), links=(("out.txt", "/etc/hostname"),)); came = self.go(item["content"]["commit"]); self.assertEqual(came["result"], run.DONE); url = came["reason"]
        self.assertEqual(self.read(url), "<h1>second</h1>"); self.assertEqual((self.app / "index.html").read_text(), "<h1>first</h1>"); self.assertEqual(len(self.copies()), 1); self.assertEqual(self.go(item["content"]["commit"])["reason"], url)   # pressed twice it is one
        for path in (".secret", ".git", "%2egit", "%2e%2e/x", "out.txt", "no"): self.assertIn(self.read(url + path), (404, 400), path)
        self.assertEqual(self.read(url, Host="elsewhere.example"), 404); preview.stop(self.home, "example"); self.assertEqual(self.copies(), []); self.assertIsNone(preview.now(self.home, "example"))
        with self.assertRaises(OSError): self.read(url)
    def test_nobody_else_no_other_way_and_no_stop_is_passed_over(self):
        self.assertIn("name no way", self.go()["reason"]); self.pages()
        for how, words in (({"who": ""}, "only the owner"), ({"who": "chief"}, "only the owner"), ({"commit": "main"}, "no commit"), ({"commit": "f" * 40}, "not there")): came = self.go(**how); self.assertEqual(came["result"], run.REFUSED); self.assertIn(words, came["reason"])
        service.stop(self.home, OWNER); self.assertIn("stopped", self.go()["reason"]); self.assertEqual(self.copies(), [])
    def test_its_own_program_is_started_only_where_its_programs_may_run(self):
        port = self.free(); self.serves(f"exec {sys.executable} -m http.server {port} --bind 127.0.0.1", port); came = self.go(); self.assertEqual(came, service.answer(run.DONE, f"http://localhost:{port}/")); preview.stop(self.home, "example"); self.assertEqual(self.copies(), [])
        with self.assertRaises(OSError): self.read(f"http://127.0.0.1:{port}/")
        path = self.home.config / "host.toml"; path.write_text(path.read_text().replace('tests = "open"\n', "")); self.assertIn('tests = "open"', self.go()["reason"])
    def test_one_that_does_not_start_says_why_and_leaves_nothing(self):
        self.serves("exit 3", self.free()); self.assertIn("didn't answer", self.go()["reason"]); self.assertEqual(preview.now(self.home, "example")["stands"], "failed"); self.assertEqual(self.copies(), [])
    def test_one_ended_while_it_starts_is_ended(self):
        self.pages(); held, goes = threading.Event(), threading.Event(); real = preview.run.git
        def slow(path, *words):
            if "add" in words: held.set(); goes.wait(5)
            return real(path, *words)
        with unittest.mock.patch.object(preview.run, "git", slow):
            came = []; beside = threading.Thread(target=lambda: came.append(self.go())); beside.start(); held.wait(5); self.assertEqual(preview.now(self.home, "example")["stands"], "starting"); self.assertIn("being started", self.go()["reason"]); preview.stop(self.home, "example"); goes.set(); beside.join(10)
        self.assertEqual(came[0]["result"], run.REFUSED); self.assertEqual(self.copies(), []); self.assertIsNone(preview.now(self.home, "example"))
    def test_the_page_offers_it_shows_where_it_runs_and_ends_it(self):
        self.pages(); item = self.change(); commit = item["content"]["commit"]; seen = lambda: self.ask("GET", "/?item=1")[1]; self.assertIn("See it running", seen()); token = self.token()
        self.assertEqual(self.ask("POST", "/preview", {"token": token, "app": "example", "commit": commit, "back": "/?item=1"})[2], "/?item=1"); self.assertIn("Open it", seen())
        self.assertEqual(self.ask("POST", "/preview", {"token": token, "app": "example", "commit": commit, "back": "https://elsewhere.example", "ended": "yes"})[2], "/")
        until = time.monotonic() + 5
        while preview.now(self.home, "example") and time.monotonic() < until: time.sleep(0.02)
        self.assertIn("See it running", seen())


for name in [name for name in dir(Preview) if name.startswith("test") and name not in vars(Preview)]: setattr(Preview, name, None)   # those of the class it stands on run there
if __name__ == "__main__": unittest.main()
