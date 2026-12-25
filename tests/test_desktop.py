# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx as a program on a Linux desktop: the page served for a window, and the entry that lists it."""
import pathlib, socket, subprocess, sys, tempfile, threading, time, unittest, unittest.mock, urllib.request
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import desktop, run, ui
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class Desktop(Fixture):
    def started(self, show):
        """What was started while `show` ran, in order: a page's server, a loop."""
        notes, real = [], ui.server
        def server(*given, **named): time.sleep(0.2); notes.append("server"); return real(*given, **named)
        def loop(*given, **named): notes.append("loop"); return unittest.mock.Mock()
        with unittest.mock.patch.object(ui, "server", server), unittest.mock.patch.object(desktop, "tied", loop): show()
        return notes
    def test_the_window_is_given_the_workbench_of_a_page_served_to_this_computer_only(self):
        seen = []
        def window(url, folder):
            with urllib.request.urlopen(url, timeout=10) as answer: seen.append((url, answer.status, answer.read().decode()))
        self.assertEqual(desktop.run(self.home, port=0, loop=False, show=window), 0)
        (url, status, body), = seen
        self.assertTrue(url.startswith("http://127.0.0.1:")); self.assertTrue(url.endswith("/?view=work")); self.assertEqual(status, 200); self.assertIn("+ New task", body)
        with self.assertRaises(OSError): urllib.request.urlopen(url, timeout=2)   # the window is closed, and the page with it
    def test_a_computer_with_no_window_of_its_own_is_still_shown_the_first_that_opens(self):
        tried = []
        def none(url, folder): tried.append("none"); return False
        def opens(url, folder): tried.append("opens"); return True
        self.assertEqual(desktop.show("http://127.0.0.1:1/", self.root, views=(none, opens)), "opens"); self.assertEqual(tried, ["none", "opens"])
    def test_the_loop_ends_with_the_windows_program_however_that_went(self):
        import os, signal, subprocess, time
        child = "import sys, time; sys.path.insert(0, sys.argv[1]); import desktop; desktop.watch(); time.sleep(60)"   # what `nyx run` does first
        code = ("import sys, time; sys.path.insert(0, sys.argv[1]); import desktop\n"
                f"print(desktop.tied([sys.executable, '-c', {child!r}, sys.argv[1]]).pid, flush=True); time.sleep(60)")
        parent = subprocess.Popen([sys.executable, "-c", code, str(pathlib.Path(desktop.__file__).parent)], stdout=subprocess.PIPE, text=True)
        child = int(parent.stdout.readline()); parent.kill(); parent.wait(); parent.stdout.close()
        def gone():
            try: os.kill(child, 0)
            except ProcessLookupError: return True
            return subprocess.run(["ps", "-o", "stat=", "-p", str(child)], capture_output=True, text=True).stdout.strip()[:1] in ("", "Z")   # ended, or ended and not yet collected
        for _ in range(50):
            if gone(): break
            time.sleep(0.1)
        else:
            os.kill(child, signal.SIGKILL); self.fail("the loop outlived the program that started it")
    def test_on_macos_the_application_starts_this_nyx_and_its_browsers_are_found_by_their_applications(self):
        import os, unittest.mock
        with tempfile.TemporaryDirectory() as folder:
            app = desktop.install(folder, mac=True); start = app / "Contents/MacOS/nyx"
            self.assertEqual(app.name, "Nyx.app"); self.assertTrue(os.access(start, os.X_OK)); self.assertIn("<string>nyx</string>", (app / "Contents/Info.plist").read_text())
            self.assertTrue(start.read_text().rstrip().endswith(f"exec {sys.executable} {pathlib.Path(desktop.__file__).with_name('nyx.py')} desktop"))
            self.assertEqual(desktop.install(folder, mac=True), app)                                      # asked again, the same one
            with unittest.mock.patch.dict(os.environ, {"PATH": "/opt/an agent/bin:/usr/bin"}):
                self.assertIn("PATH='/opt/an agent/bin:/usr/bin'\n", desktop.install(folder, mac=True).joinpath("Contents/MacOS/nyx").read_text())   # what the owner's terminal finds, the application finds
            browser = pathlib.Path(folder) / "Chromium.app/Contents/MacOS/Chromium"; browser.parent.mkdir(parents=True); browser.write_text("")
            with unittest.mock.patch.object(desktop, "MAC", True), unittest.mock.patch.object(desktop.shutil, "which", lambda name: None):
                self.assertEqual([path for path in desktop.found_browsers((folder,)) if path], [str(browser)])
            with unittest.mock.patch.object(desktop, "MAC", False), unittest.mock.patch.object(desktop.shutil, "which", lambda name: None):
                self.assertEqual([path for path in desktop.found_browsers((folder,)) if path], [])
    def test_a_second_start_shows_the_open_page_and_makes_no_server_and_no_loop(self):
        shown, ended, inside = [], [], []
        def second(url, folder, stays=True): shown.append((url, stays))
        def first(url, folder, stays=True):
            shown.append((url, stays)); inside.append(desktop.opened(self.home))
            ended.append(desktop.run(self.home, port=0, show=second))
        self.assertEqual(self.started(lambda: desktop.run(self.home, port=0, show=first)), ["server", "loop"])
        self.assertEqual(ended, [0]); self.assertEqual([stays for _, stays in shown], [True, False]); self.assertEqual(shown[0][0], shown[1][0])
        self.assertEqual(inside, [True]); self.assertFalse(desktop.opened(self.home))
        with unittest.mock.patch.object(desktop.webbrowser, "open") as asked:   # in the default browser, a second start has nothing to stay for
            self.assertEqual(desktop.show("http://127.0.0.1:1/", self.root, views=(), stays=False), "browser")
        asked.assert_called_once_with("http://127.0.0.1:1/")
    def test_a_note_of_a_dead_program_and_a_page_that_does_not_answer_count_for_nothing(self):
        page = ui.server(self.home, 0, window=True); self.addCleanup(page.server_close); self.addCleanup(page.shutdown)
        threading.Thread(target=page.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        silent = socket.create_server(("127.0.0.1", 0)); self.addCleanup(silent.close)
        other = subprocess.Popen(["sleep", "60"]); self.addCleanup(other.wait); self.addCleanup(other.kill)   # another living program
        real, mute = (f"http://127.0.0.1:{port}/?view=work" for port in (page.server_address[1], silent.getsockname()[1]))
        note, mark = self.home.data / "windows" / str(other.pid), run.born(other.pid); note.parent.mkdir(parents=True, exist_ok=True)
        shown = []
        def show(url, folder, stays=True): shown.append((url, stays))
        for left in (f"not {mark}\n{real}\n", f"{mark}\n{mute}\n", mark):
            note.write_text(left); shown.clear(); began = time.monotonic()
            self.assertEqual(self.started(lambda: desktop.run(self.home, port=0, show=show)), ["server", "loop"], left)
            self.assertLess(time.monotonic() - began, 6); (url, stays), = shown
            self.assertTrue(stays); self.assertNotIn(url, (real, mute))
        note.write_text(f"{mark}\n{real}\n"); shown.clear()
        self.assertEqual(self.started(lambda: desktop.run(self.home, port=0, show=show)), []); self.assertEqual(shown, [(real, False)])
    def test_two_starts_at_the_same_moment_leave_one(self):
        shown, second = [], threading.Event()
        def show(url, folder, stays=True):
            shown.append((url, stays))
            if stays: second.wait(5)
            else: second.set()
        def both():
            starts = [threading.Thread(target=desktop.run, args=(self.home, 0), kwargs={"show": show}) for _ in range(2)]
            for one in starts: one.start()
            for one in starts: one.join()
        self.assertEqual(sorted(self.started(both)), ["loop", "server"])
        self.assertEqual(sorted(stays for _, stays in shown), [False, True]); self.assertEqual(len({url for url, _ in shown}), 1)
    def test_every_program_this_one_starts_is_tied_by_one_pipe(self):
        import os
        before = len(os.listdir("/dev/fd"))
        for _ in range(5): desktop.tied(["true"]).wait()
        self.assertLessEqual(len(os.listdir("/dev/fd")) - before, 2)                                      # the pipe's two ends, however many were started
    def test_the_entry_starts_this_nyx_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as share:
            entry = desktop.install(share, mac=False).read_text()
            self.assertIn(f"Exec={sys.executable} {pathlib.Path(desktop.__file__).with_name('nyx.py')} desktop\n", entry); self.assertIn("Terminal=false", entry)
            self.assertTrue((pathlib.Path(share) / "icons/hicolor/scalable/apps/nyx.svg").read_text().startswith("<svg"))


if __name__ == "__main__":
    unittest.main()
