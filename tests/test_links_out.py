# SPDX-License-Identifier: AGPL-3.0-only
"""A link that leads out of Nyx opens in the owner's browser, and Nyx's own window stays with Nyx: it has no way back."""
import functools, os, pathlib, re, shutil, subprocess, sys, tempfile, unittest, unittest.mock
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import desktop, ui
from browser import Browser
from test_page_reads_once import Kept

WINDOW = r'''
import http.server, pathlib, sys, threading
sys.path.insert(0, sys.argv[1])
import desktop
Gdk, GLib, Gtk, WebKit2 = desktop.toolkit()
asked = {"home": [], "outside": []}
def serve(name, page):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *told): pass
        def do_GET(self):
            asked[name].append(self.path); body = page(self.path).encode()
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler); threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}"
outside, blank, opened = serve("outside", lambda path: "outside"), sys.argv[3], []
home = serve("home", lambda path: f'<title>{path}</title><a href="{outside}/pull/1" {blank} style="position:fixed;inset:0">out</a>' if path == "/" else "own")
Gtk.show_uri_on_window = lambda window, address, at: opened.append(address)
def window(): return next(one for one in Gtk.Window.list_toplevels() if hasattr(one.get_child(), "get_uri"))
import ctypes
x11, xtst = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXtst.so.6"); x11.XOpenDisplay.restype = ctypes.c_void_p; screen = ctypes.c_void_p(x11.XOpenDisplay(None))
def press():   # a real press of the mouse in the middle of the page, once it is drawn; again until it was heard
    if opened or asked["outside"]: return False
    one = window()
    if one.get_title() != "/": return True
    _, left, top = one.get_window().get_origin(); size = one.get_allocation()
    xtst.XTestFakeMotionEvent(screen, -1, left + size.width // 2, top + size.height // 2, 0)
    for down in (1, 0): xtst.XTestFakeButtonEvent(screen, 1, down, 60)
    x11.XFlush(screen); return True
GLib.timeout_add(700, press)
def look():
    if not opened and not asked["outside"]: return True
    GLib.timeout_add(700, lambda: (print("stays", window().get_child().get_uri() == home + "/", flush=True), window().destroy()) and False)
    return False
GLib.timeout_add(200, look); GLib.timeout_add_seconds(15, Gtk.main_quit)
desktop.web_view(home + "/", pathlib.Path(sys.argv[2]), None)
print("opened", opened == [outside + "/pull/1"] , "outside asked", len(asked["outside"]), flush=True)
'''


def hidden(folder, *words):
    """The words that start a program with a screen nobody sees and none of the person's session: no display, no bus, no settings of theirs. With theirs left in, the window would open before their eyes."""
    run = pathlib.Path(folder) / "run"; run.mkdir(mode=0o700, exist_ok=True)
    return ["env", "-i", f"PATH={os.environ['PATH']}", f"HOME={folder}", f"XDG_RUNTIME_DIR={run}", "GDK_BACKEND=x11", "NO_AT_BRIDGE=1", "GIO_USE_VFS=local", "dbus-run-session", "--", "xvfb-run", "-a", "-s", "-screen 0 1600x1000x24 -extension GLX", *words]


NO_WINDOW = "no window can be started here: it needs GTK with WebKit, xvfb-run and dbus-run-session, and a place that lets a screen start"
SCREEN = "import gi; gi.require_version('Gtk', '3.0'); from gi.repository import Gtk; print('screen', Gtk.init_check([])[0])"   # a screen and nothing of Nyx: a fault of Nyx is never the reason why a test is skipped


@functools.lru_cache(maxsize=None)
def reaches():
    """Can a window be started here? The programs it needs are there, and a screen does come up: a room that lets no program listen has them all and no screen. One that is only slow counts as there."""
    if not (shutil.which("xvfb-run") and shutil.which("dbus-run-session")) or subprocess.run([sys.executable, "-c", "import gi, ctypes; gi.require_version('Gtk', '3.0'); gi.require_version('WebKit2', '4.1'); ctypes.CDLL('libXtst.so.6')"], capture_output=True).returncode: return False
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        try: return "screen True" in subprocess.run(hidden(folder, sys.executable, "-c", SCREEN), capture_output=True, text=True, timeout=60).stdout
        except subprocess.TimeoutExpired: return True


class Starts(unittest.TestCase):
    """Whether a window can be started is found by starting one. No screen is needed here: what starts it is replaced."""
    def told(self, *words, slow=False):
        real = subprocess.run
        def ran(given, **how):
            if given == ["the screen"]:
                if slow: raise subprocess.TimeoutExpired(given, how["timeout"])
                return real([sys.executable, "-c", *words], **how)
            return subprocess.CompletedProcess(given, 0)   # the parts it needs are there, on any computer
        with unittest.mock.patch.object(shutil, "which", lambda name: name), unittest.mock.patch.object(subprocess, "run", ran), unittest.mock.patch.dict(globals(), hidden=lambda folder, *given: ["the screen"]): return reaches.__wrapped__()
    def test_no_window_is_said_to_start_where_no_screen_does(self):
        self.assertIs(self.told("print('screen False')"), False); self.assertIs(self.told("raise SystemExit(1)"), False)
    def test_where_a_screen_starts_the_tests_run(self): self.assertIs(self.told("print('screen True')"), True)
    def test_a_computer_that_is_only_slow_skips_nothing(self): self.assertIs(self.told(slow=True), True)


class LinksOut(unittest.TestCase):
    def test_where_each_address_leads(self):
        here = "http://127.0.0.1:8717/"
        for address in ("http://127.0.0.1:8717/?view=needs", "about:blank"): self.assertEqual(desktop.leads(address, here), "in", address)
        for address in ("https://github.com/x/y/pull/1", "http://127.0.0.1:9/", "http://127.0.0.1:8717" + chr(64) + "else.example/", "mailto:a", "https://127.0.0.1:8717/"): self.assertEqual(desktop.leads(address, here), "out", address)
        for address in ("file:///etc/passwd", "javascript:1", "data:text/html,x", "ssh://x", "http://[", ""): self.assertEqual(desktop.leads(address, here), "", address)
    def test_every_link_out_opens_beside_the_page(self):
        self.assertIn('target="_blank"', ui.OUT); text = (ROOT / "ui.py").read_text()
        self.assertEqual(text.count("noreferrer"), 1)   # said once, in OUT, which every link out carries
        for link in re.findall(r'<a [^>]*href="\{e\((?:address|item\["ref"\]|one\["ref"\]|need\["place"\]|told\["place"\]|hand\["address"\]|unsure\["place"\])\)\}"[^>]*>', text): self.assertIn("{OUT}", link)
    @unittest.skipUnless(reaches(), NO_WINDOW)
    def test_the_real_window_stays_with_nyx(self):
        for blank in ("", ui.OUT):   # a link that asks for a tab of its own, and one that does not
            with tempfile.TemporaryDirectory() as folder:
                script = pathlib.Path(folder) / "window.py"; script.write_text(WINDOW)
                done = subprocess.run(hidden(folder, sys.executable, str(script), str(ROOT), folder, blank), capture_output=True, text=True, timeout=60)
                self.assertIn("stays True", done.stdout, done.stderr[-600:]); self.assertIn("opened True outside asked 0", done.stdout)

    @unittest.skipUnless(reaches(), NO_WINDOW)
    def test_a_program_just_started_has_the_systems_own_window(self):   # with nothing of it loaded before, as nyx desktop starts: a part whose version nobody named took the wrong one, and a browser's window came up instead
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run(hidden(folder, sys.executable, "-c", f"import sys; sys.path.insert(0, {str(ROOT)!r}); import desktop; print('has it', desktop.toolkit() is not None)"), capture_output=True, text=True, timeout=30)
            self.assertIn("has it True", done.stdout, done.stderr[-600:]); self.assertNotIn("Warning", done.stderr)

    @unittest.skipUnless(reaches(), NO_WINDOW)
    def test_the_screen_nobody_sees_has_no_glx(self):   # with it, the screen's own program crashes where the graphics card can't be reached, and no window comes up
        asks = "import ctypes; x = ctypes.CDLL('libX11.so.6'); x.XOpenDisplay.restype = ctypes.c_void_p; at = ctypes.c_void_p(x.XOpenDisplay(None)); a, b, c = ctypes.c_int(), ctypes.c_int(), ctypes.c_int(); print('screen', bool(at), 'glx', bool(at) and x.XQueryExtension(at, b'GLX', ctypes.byref(a), ctypes.byref(b), ctypes.byref(c)))"
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run(hidden(folder, sys.executable, "-c", asks), capture_output=True, text=True, timeout=30)
            self.assertIn("screen True glx 0", done.stdout, done.stderr[-600:])


SERVE = r'''
import pathlib, sys, threading
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
import desktop, run, ui
from test_page_reads_once import Kept
kept = Kept("setUp"); kept.setUp(); st = kept.home.state(); st.add_item("gone", "example", "post", "outbox", {"text": "a post"}, ()); st.set_item("gone", run.DONE, "posted", ref="https://social.example/@me/1?a=1&b=2"); st.db.close()
shown = desktop.Shown(kept.home); server = ui.server(kept.home, 0, window=shown); threading.Thread(target=server.serve_forever, daemon=True).start()
def press():
    import ctypes, time
    x11, xtst = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXtst.so.6"); x11.XOpenDisplay.restype = ctypes.c_void_p; screen = ctypes.c_void_p(x11.XOpenDisplay(None)); told = pathlib.Path(sys.argv[2]) / "told"; end = time.monotonic() + 30
    while not told.exists() and time.monotonic() < end:   # down the page until the link is met: where it stands is the browser's to say
        for down in range(100, 940, 12):
            if told.exists(): break
            xtst.XTestFakeMotionEvent(screen, -1, X, down, 0)
            for one in (1, 0): xtst.XTestFakeButtonEvent(screen, 1, one, 5)
            x11.XFlush(screen); time.sleep(0.05)
    time.sleep(1); print("asked for", told.read_text().split() if told.exists() else None, flush=True); shown.shut()
'''


@unittest.skipUnless(reaches() and shutil.which("xdg-open"), "needs xvfb-run, dbus-run-session and xdg-open")
class DefaultBrowser(unittest.TestCase):
    """The owner's default browser is asked by the system's own way: here it is a program that writes down what it was given."""
    def opened(self, words):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            home = pathlib.Path(folder); (home / ".local/share/applications").mkdir(parents=True); (home / ".config").mkdir(); (home / "browser").write_text(f'#!/bin/sh\necho "$@" >> {folder}/told\n'); (home / "browser").chmod(0o755)
            (home / ".local/share/applications/theirs.desktop").write_text(f"[Desktop Entry]\nType=Application\nName=Theirs\nExec={folder}/browser %U\nMimeType=x-scheme-handler/https;x-scheme-handler/http;text/html;\n")
            (home / ".config/mimeapps.list").write_text("[Default Applications]\nx-scheme-handler/https=theirs.desktop\nx-scheme-handler/http=theirs.desktop\ntext/html=theirs.desktop\n"); script = home / "script.py"; script.write_text(words)
            done = subprocess.run(hidden(folder, sys.executable, str(script), str(ROOT), folder), capture_output=True, text=True, timeout=90); told = home / "told"
            return told.read_text().split() if told.exists() else [], done
    def test_the_systems_own_window_asks_it(self):
        words = WINDOW.replace("Gtk.show_uri_on_window = lambda window, address, at: opened.append(address)\n", "real = Gtk.show_uri_on_window\nGtk.show_uri_on_window = lambda *given: (opened.append(given[1]), real(*given))\n").replace("sys.argv[3]", "''")
        given, done = self.opened(words); self.assertEqual(len(given), 1, done.stderr[-600:]); self.assertRegex(given[0], r"^http://127\.0\.0\.1:\d+/pull/1$")
    @unittest.skipUnless(next(filter(None, desktop.found_browsers()), None), "no browser of the Chrome family is installed")
    def test_a_browsers_window_asks_it_too_and_stays(self):
        """Its profile is Nyx's own, signed in to nothing: the link is opened by Nyx, not by it."""
        words = SERVE.replace("X, down", "450, down") + "\nthreading.Timer(4, press).start(); print(desktop.show(server.opens + '&only=example&item=gone', pathlib.Path(sys.argv[2]) / 'profile', views=(desktop.browser_window,), shown=shown), flush=True)\n"
        given, done = self.opened(words); self.assertEqual(set(given), {"https://social.example/@me/1?a=1&b=2"}, done.stdout + done.stderr[-900:])


class HandedOut(Kept):
    def test_nyx_opens_only_what_it_drew(self):
        import http.client, threading, html as text
        shown, asked = desktop.Shown(self.home), []; shown.out = asked.append; server = ui.server(self.home, 0, window=shown); self.addCleanup(server.server_close); self.addCleanup(server.shutdown); threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        def get(path):
            there = Browser(server, timeout=20); there.request("GET", path); answer = there.getresponse(); body = answer.read().decode(); there.close(); return answer.status, body
        self.record(lambda st: (st.add_item("gone", "example", "post", "outbox", {"text": "a post"}, ()), st.set_item("gone", "done", "posted", ref="https://social.example/@me/1")))
        self.assertIn('href="https://social.example/@me/1" target="_blank"', get("/?only=example&item=gone")[1]); shown.hands_out = True; body = get("/?only=example&item=gone")[1]; self.assertNotIn('target="_blank"', body)
        way = text.unescape(re.search(r'href="(/out[^"]*)"', body)[1]); self.assertEqual(get(way), (204, "")); self.assertEqual(asked, ["https://social.example/@me/1"])
        for path in (way.replace("social", "evil"), way[:-1] + ("0" if way[-1] != "0" else "1"), "/out", "/out?to=https://evil.example/", "/out?to=file:///etc/passwd&key=" + "0" * 32): self.assertEqual(get(path)[0], 403, path)
        self.assertEqual(len(asked), 1)


for name in [name for name in dir(Kept) if name.startswith("test_")]:
    setattr(HandedOut, name, None)   # its set-up, without its tests


if __name__ == "__main__":
    unittest.main()
