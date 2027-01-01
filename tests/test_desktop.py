# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx as a program on a Linux desktop: the page served for a window, and the entry that lists it."""
import contextlib, http.client, io, os, pathlib, re, signal, socket, subprocess, sys, tempfile, threading, time, unittest, unittest.mock, urllib.request
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import desktop, run, service, state, ui
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class Desktop(Fixture):
    def setUp(self):
        super().setUp(); quick = unittest.mock.patch.object(desktop, "READY", 0.05); quick.start(); self.addCleanup(quick.stop)
    def started(self, show):
        """What was started while `show` ran, in order: a page's server, a loop."""
        notes, real = [], ui.server
        def server(*given, **named): time.sleep(0.2); notes.append("server"); return real(*given, **named)
        def loop(*given, **named): notes.append("loop"); return unittest.mock.Mock()
        with unittest.mock.patch.object(ui, "server", server), unittest.mock.patch.object(desktop, "tied", loop): show()
        return notes
    def test_the_window_is_given_the_home_of_a_page_served_to_this_computer_only(self):
        seen = []
        def window(url, folder, shown):
            with urllib.request.build_opener(urllib.request.HTTPCookieProcessor()).open(url, timeout=10) as answer: seen.append((url, answer.status, answer.read().decode()))
        self.assertEqual(desktop.run(self.home, port=0, loop=False, show=window), 0)
        (url, status, body), = seen
        self.assertTrue(url.startswith("http://127.0.0.1:")); self.assertTrue(url.endswith("&view=work")); self.assertEqual(status, 200); self.assertIn("New task</a>", body); self.assertIn('action="/chief-ask"', body)
        with self.assertRaises(OSError): urllib.request.urlopen(url, timeout=2)   # the window is closed, and the page with it
    def test_a_computer_with_no_window_of_its_own_is_still_shown_the_first_that_opens(self):
        tried = []
        def none(url, folder, shown): tried.append("none"); return False
        def opens(url, folder, shown): tried.append("opens"); return True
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
    def test_a_second_start_shows_the_open_window_and_makes_no_server_and_no_loop(self):
        for raised in (True, False):   # a window of the system's own web view comes to the front; a browser is asked for the page once more
            with self.subTest(raised=raised):
                seen, came = [], []
                def second(url, folder, stays=True, shown=None): seen.append((url, stays))
                def first(url, folder, stays=True, shown=None):
                    seen.append((url, stays)); self.assertTrue(desktop.opened(self.home))
                    shown.opened(shut=None, present=came.append if raised else None)
                    self.assertEqual(desktop.run(self.home, port=0, show=second), 0)
                with unittest.mock.patch.dict(os.environ, {"XDG_ACTIVATION_TOKEN": "gnome-1_TIME2"}):
                    self.assertEqual(self.started(lambda: desktop.run(self.home, port=0, show=first)), ["server", "loop"])
                self.assertEqual([stays for _, stays in seen], [True] if raised else [True, False]); self.assertEqual(len({url for url, _ in seen}), 1)
                self.assertEqual(came, ["gnome-1_TIME2"] if raised else []); self.assertFalse(desktop.opened(self.home))
        with unittest.mock.patch.object(desktop.webbrowser, "open") as asked:   # in the default browser, a second start has nothing to stay for
            self.assertEqual(desktop.show("http://127.0.0.1:1/", self.root, views=(), stays=False), "browser")
        asked.assert_called_once_with("http://127.0.0.1:1/")
    def test_a_window_open_without_the_loop_gets_it_from_a_second_start_that_wants_it(self):
        for wants, notes in ((False, ["server"]), (True, ["server", "loop"])):
            def first(url, folder, stays=True, shown=None):
                for _ in range(2): desktop.run(self.home, port=0, loop=wants, show=lambda *a, **b: None)   # and never a second loop
            self.assertEqual(self.started(lambda: desktop.run(self.home, port=0, loop=False, show=first)), notes)
    def test_a_note_of_a_dead_program_and_a_page_that_does_not_answer_count_for_nothing(self):
        there = desktop.Shown(self.home); page = ui.server(self.home, 0, window=there); self.addCleanup(page.server_close); self.addCleanup(page.shutdown)
        threading.Thread(target=page.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        silent = socket.create_server(("127.0.0.1", 0)); self.addCleanup(silent.close)
        other = subprocess.Popen(["sleep", "60"]); self.addCleanup(other.wait); self.addCleanup(other.kill)   # another living program
        real, mute = (f"http://127.0.0.1:{port}/?door={page.door}&view=work" for port in (page.server_address[1], silent.getsockname()[1]))
        note, mark = self.home.data / "windows" / str(other.pid), run.born(other.pid); note.parent.mkdir(parents=True, exist_ok=True)
        shown = []
        def show(url, folder, stays=True, **more): shown.append((url, stays))
        for left in (f"not {mark}\n{real}\n", f"{mark}\n{mute}\n", mark):
            note.write_text(left); shown.clear(); began = time.monotonic()
            self.assertEqual(self.started(lambda: desktop.run(self.home, port=0, show=show)), ["server", "loop"], left)
            self.assertLess(time.monotonic() - began, 6); (url, stays), = shown
            self.assertTrue(stays); self.assertNotIn(url, (real, mute))
        there.opened(shut=None); note.write_text(f"{mark}\n{real}\n"); shown.clear()
        self.assertEqual(self.started(lambda: desktop.run(self.home, port=0, loop=False, show=show)), []); self.assertEqual(shown, [(real, False)])
    def test_two_starts_at_the_same_moment_leave_one(self):
        shown, second = [], threading.Event()
        def show(url, folder, stays=True, shown=None, seen=shown):
            seen.append((url, stays))
            if shown: shown.opened(shut=None)
            if stays: second.wait(5)
            else: second.set()
        def both():
            starts = [threading.Thread(target=desktop.run, args=(self.home, 0), kwargs={"show": show}) for _ in range(2)]
            for one in starts: one.start()
            for one in starts: one.join()
        self.assertEqual(sorted(self.started(both)), ["loop", "server"])
        self.assertEqual(sorted(stays for _, stays in shown), [False, True]); self.assertEqual(len({url for url, _ in shown}), 1)
    def test_a_window_closed_while_something_is_at_work_comes_back_once_to_ask(self):
        def closed(*answers, busy="a job is at work (example · notes)"):
            """The addresses the window was opened with, when each time it opens the owner does the next of these and closes it."""
            left, seen = list(answers), []
            def show(url, folder, stays=True, shown=None):
                seen.append(url.rpartition("=")[2]); opens = urllib.request.build_opener(urllib.request.HTTPCookieProcessor()).open   # a browser, which keeps the cookie it is given
                with opens(url, timeout=10) as answer: page = answer.read().decode()
                if seen[-1] == "closing": self.assertIn("A job is at work (example · notes). Closing Nyx ends it", page); self.assertIn("Keep Nyx open", page)
                did = left.pop(0) if left else ""
                if did: opens(url.partition("?")[0] + did, data=b"token=" + re.search(r'name="token" value="([^"]+)"', page)[1].encode(), timeout=10).close()
                opens(url.replace("closing", "agents"), timeout=10).close()   # another window's page, which keeps itself current, answers nothing
            with unittest.mock.patch.object(desktop.Shown, "work", lambda self: busy): self.started(lambda: desktop.run(self.home, port=0, show=show))
            return seen
        self.assertEqual(closed(busy=""), ["work"]); self.assertEqual(closed(), ["work", "closing"])
        self.assertEqual(closed("", "keep", "keep", ""), ["work", "closing", "closing", "closing"]); self.assertEqual(closed("close"), ["work"])   # kept open, it asks again when it is closed again
        seen = []   # a window that never opened its page is not opened for ever
        with unittest.mock.patch.object(desktop.Shown, "work", lambda self: "a job is at work"): self.started(lambda: desktop.run(self.home, port=0, show=lambda url, *a, **b: seen.append(url)))
        self.assertEqual(len(seen), 1)
    def test_the_question_is_answered_by_a_button_and_only_from_the_page_itself(self):
        shown = desktop.Shown(self.home); shut = []; shown.shut = lambda: shut.append(True)
        page = ui.server(self.home, 0, window=shown); self.addCleanup(page.server_close); self.addCleanup(page.shutdown)
        threading.Thread(target=page.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        def ask(method, path, body=None, **headers):
            asked = http.client.HTTPConnection("127.0.0.1", page.server_address[1], timeout=10); asked.request(method, path, body, {"Cookie": f"nyx-{page.server_address[1]}={page.door}"} | headers); answer = asked.getresponse()
            return answer.status, answer.read().decode(), answer.headers["Content-Security-Policy"]
        status, body, policy = ask("GET", "/?view=closing"); token = re.search(r'name="token" value="([^"]+)"', body)[1]
        self.assertIn("Nothing is under way", body); self.assertNotIn("<script", body); self.assertEqual(policy, "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'")
        self.assertEqual(ask("POST", "/window")[0], 403); self.assertEqual(ask("POST", "/window", **{"X-Nyx": "alone", "Host": "evil.example.com"})[0], 403)
        self.assertEqual(ask("POST", "/close", "token=wrong")[0], 403); self.assertEqual(shut, [])
        self.assertEqual(ask("POST", "/close", f"token={token}")[0], 200); self.assertEqual((shut, shown.answer), ([True], "end"))
        self.assertNotIn("Nyx was updated", ask("GET", "/?view=work")[1])
        with unittest.mock.patch.object(desktop, "written", return_value=1): self.assertIn("Nyx was updated since this window was opened", ask("GET", "/?view=work")[1])
        plain = ui.server(self.home, 0); self.addCleanup(plain.server_close); self.addCleanup(plain.shutdown); threading.Thread(target=plain.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        page = plain; self.assertEqual(ask("POST", "/window", **{"X-Nyx": "alone"})[0], 403); self.assertNotIn("Nothing is under way", ask("GET", "/?view=closing")[1])   # `nyx ui` has no window
    def test_only_work_that_closing_would_end_is_asked_about(self):
        shown = desktop.Shown(self.home)
        with run.noted(self.home, "example", "notes"): self.assertEqual(shown.work(), "a job is at work (example · notes)")   # begun from the page itself, with no loop
        self.assertEqual(shown.work(), "")
        page = ui.server(self.home, 0, window=shown); self.addCleanup(page.server_close); done = threading.Event()   # a job asked for at the page, before it is noted, and a yes being carried out
        page.beside.go(done.wait); self.assertEqual(shown.work(), "what you asked for here is still being done"); done.set(); page.beside.started[0].join(); self.assertEqual(shown.work(), "")
        with page.beside.answering(): self.assertTrue(shown.work())
        self.assertEqual(shown.work(), "")
        other = subprocess.Popen(["sleep", "60"], start_new_session=True); self.addCleanup(other.wait); self.addCleanup(other.kill)
        self.assertTrue(desktop.within(other.pid)); self.assertFalse(desktop.within(1)); self.assertFalse(desktop.within(os.getppid()))
        shown.cycles = unittest.mock.Mock(poll=lambda: None)
        with unittest.mock.patch.object(service, "doing", return_value=[{"app": "example", "job": "notes", "pid": os.getppid()}]): self.assertEqual(shown.work(), "")   # a terminal's
        terminals = [{"app": "example", "job": "notes", "pid": os.getppid()}]
        with unittest.mock.patch.object(service, "doing", return_value=terminals), state.working(self.home.data, "example"):
            self.assertEqual(shown.work(), "")                                       # the lock is the terminal's too
            with state.working(self.home.data, "other"): self.assertEqual(shown.work(), "a cycle is at work")
    def test_a_start_that_comes_before_the_window_waits_for_it(self):
        shown, came = desktop.Shown(self.home), []
        with unittest.mock.patch.object(desktop, "READY", 5):
            threading.Timer(0.1, lambda: shown.opened(shut=None, present=came.append)).start(); self.assertEqual(shown.again(False, "t"), "raised")
        self.assertEqual(came, ["t"]); shown.closed(); self.assertEqual(shown.again(False), "raised")   # slow to come up, it is on its way: no second one is opened
        shown.ending = True; shown.ready.set(); self.assertEqual(shown.again(False), "ending")
    def test_a_signal_ends_what_was_started_too(self):
        code = ("import pathlib, sys, threading, time; sys.path.insert(0, sys.argv[1]); import desktop, run, ui, subprocess\n"
                "real = ui.server\n"
                "def server(*a, **b):\n    made = real(*a, **b); end = made.beside.end; made.beside.end = lambda: (print('ended', flush=True), end()); return made\n"
                "ui.server = server\n"
                "def show(url, folder, stays=True, shown=None):\n    left = threading.Event(); WAYS[sys.argv[2]](shown, left); print('open', flush=True); left.wait()\n"
                "WAYS = {'window': lambda shown, left: shown.opened(shut=left.set), 'none yet': lambda shown, left: None}\n"
                "desktop.run(run.Home(pathlib.Path(sys.argv[3]), pathlib.Path(sys.argv[4])), 0, loop=False, show=show)")
        for way in ("window", "none yet"):
            for sign in (signal.SIGTERM, signal.SIGHUP):
                with self.subTest(way=way, sign=sign):
                    one = subprocess.Popen([sys.executable, "-c", code, str(pathlib.Path(desktop.__file__).parent), way, str(self.home.config), str(self.home.data)], stdout=subprocess.PIPE, text=True,
                                           preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_DFL))   # tests started with `nohup` hand on that it is ignored
                    self.addCleanup(one.stdout.close); self.addCleanup(one.kill); self.assertEqual(one.stdout.readline(), "open\n"); one.send_signal(sign)
                    self.assertEqual(one.stdout.readline(), "ended\n"); self.assertEqual(one.wait(20), 0); self.assertFalse(desktop.opened(self.home))
    def test_a_signal_that_was_to_be_ignored_still_is(self):
        before = signal.signal(signal.SIGHUP, signal.SIG_IGN); self.addCleanup(signal.signal, signal.SIGHUP, before); term = signal.getsignal(signal.SIGTERM)
        with desktop.ended_by_signal(lambda: self.fail("ended")): self.assertEqual(signal.getsignal(signal.SIGHUP), signal.SIG_IGN); self.assertNotEqual(signal.getsignal(signal.SIGTERM), term)
        self.assertEqual((signal.getsignal(signal.SIGHUP), signal.getsignal(signal.SIGTERM)), (signal.SIG_IGN, term))
    def test_a_window_opens_also_where_no_lock_can_be_written(self):
        self.home.data.mkdir(parents=True, exist_ok=True); (self.home.data / "windows").write_text("no folder"); opened = []
        self.assertEqual(desktop.run(self.home, port=0, loop=False, show=lambda url, *a, **b: opened.append(url)), 0); self.assertEqual(len(opened), 1)
    def test_a_start_that_finds_a_window_closing_opens_its_own(self):
        there = desktop.Shown(self.home); self.addCleanup(there.end); there.ending = True; there.ready.set(); page = ui.server(self.home, 0, window=there); self.addCleanup(page.server_close); self.addCleanup(page.shutdown)
        threading.Thread(target=page.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start(); self.assertIsNone(desktop.again(page.opens, True))
    def test_where_the_page_is_in_the_default_browser_the_button_ends_it(self):
        shown = desktop.Shown(self.home)
        with unittest.mock.patch.object(desktop.webbrowser, "open"), contextlib.redirect_stdout(io.StringIO()):
            threading.Timer(0.1, lambda: shown.shut()).start(); self.assertEqual(desktop.show("http://127.0.0.1:1/", self.root, views=(), shown=shown), "browser")
    @unittest.skipUnless(sys.platform.startswith("linux"), "only Linux ends a program with the thread that started it")
    def test_a_loop_asked_for_by_a_passing_thread_outlives_it(self):
        shown = desktop.Shown(self.home); real = desktop.tied
        with unittest.mock.patch.object(desktop, "tied", lambda words, **more: real(["sleep", "60"], **more)):
            asks = threading.Thread(target=shown.loop); asks.start(); asks.join(); time.sleep(0.2); self.assertIsNone(shown.cycles.poll()); shown.end()
        self.assertIsNotNone(shown.cycles.poll())
    def test_a_loop_that_fails_is_started_again_and_one_that_was_ended_is_not(self):
        begun = []
        def tied(*given, **named):
            if not begun: begun.append(None); raise OSError("no program can be started now")
            begun.append(subprocess.Popen(["false"] if len(begun) < 3 else ["sleep", "60"])); return begun[-1]
        shown = desktop.Shown(self.home)
        with unittest.mock.patch.object(desktop, "tied", tied), unittest.mock.patch.object(desktop, "PAUSE", 0.01):
            shown.loop(); shown.loop(); began = time.monotonic()
            while len(begun) < 4 and time.monotonic() - began < 10: time.sleep(0.01)
            time.sleep(0.05); self.assertEqual(len(begun), 4); shown.end(); time.sleep(0.1); self.assertEqual(len(begun), 4); self.assertIsNotNone(begun[3].poll())
    def test_a_loop_works_for_the_home_of_its_window_and_no_other(self):
        started = []
        with unittest.mock.patch.object(desktop.subprocess, "Popen", lambda words, **more: started.append((words, more["env"])) or unittest.mock.Mock(wait=lambda *a, **b: 0, poll=lambda: 0)), \
             unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": "/of/another", "NYX_DATA": "/of/another"}):
            shown = desktop.Shown(self.home); shown.loop(); shown.end()
        ((words, env),) = started; self.assertEqual(words[-1], "run"); self.assertEqual((env["NYX_CONFIG"], env["NYX_DATA"]), (str(self.home.config), str(self.home.data)))
    def test_every_program_this_one_starts_is_tied_by_one_pipe(self):
        import os
        before = len(os.listdir("/dev/fd"))
        for _ in range(5): desktop.tied(["true"]).wait()
        self.assertLessEqual(len(os.listdir("/dev/fd")) - before, 2)                                      # the pipe's two ends, however many were started
    def test_the_entry_starts_this_nyx_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as share:
            entry = desktop.install(share, mac=False).read_text()
            self.assertIn("\nExec=env ", entry); self.assertIn("Terminal=false", entry)
            (line,) = [line for line in entry.splitlines() if line.startswith("Exec=")]; self.assertTrue(line.endswith(f" {sys.executable} {pathlib.Path(desktop.__file__).with_name('nyx.py')} desktop"), line)
            self.assertTrue((pathlib.Path(share) / "icons/hicolor/scalable/apps/nyx.svg").read_text().startswith("<svg"))


if __name__ == "__main__":
    unittest.main()
