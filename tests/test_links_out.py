# SPDX-License-Identifier: AGPL-3.0-only
"""A link that leads out of Nyx opens in the owner's browser, and Nyx's own window stays with Nyx: it has no way back."""
import os, pathlib, re, shutil, subprocess, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]
import desktop, ui

WINDOW = r'''
import http.server, pathlib, sys, threading
sys.path.insert(0, sys.argv[1])
import desktop, gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk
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
    return ["env", "-i", f"PATH={os.environ['PATH']}", f"HOME={folder}", f"XDG_RUNTIME_DIR={run}", "GDK_BACKEND=x11", "NO_AT_BRIDGE=1", "GIO_USE_VFS=local", "dbus-run-session", "--", "xvfb-run", "-a", "-s", "-screen 0 1600x1000x24", *words]


def reaches():
    return bool(shutil.which("xvfb-run") and shutil.which("dbus-run-session")) and subprocess.run([sys.executable, "-c", "import gi, ctypes; gi.require_version('Gtk', '3.0'); gi.require_version('WebKit2', '4.1'); ctypes.CDLL('libXtst.so.6')"], capture_output=True).returncode == 0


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
    @unittest.skipUnless(reaches(), "needs GTK with WebKit, xvfb-run and dbus-run-session")
    def test_the_real_window_stays_with_nyx(self):
        for blank in ("", ui.OUT):   # a link that asks for a tab of its own, and one that does not
            with tempfile.TemporaryDirectory() as folder:
                script = pathlib.Path(folder) / "window.py"; script.write_text(WINDOW)
                done = subprocess.run(hidden(folder, sys.executable, str(script), str(ROOT), folder, blank), capture_output=True, text=True, timeout=60)
                self.assertIn("stays True", done.stdout, done.stderr[-600:]); self.assertIn("opened True outside asked 0", done.stdout)


if __name__ == "__main__":
    unittest.main()
