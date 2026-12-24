# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx as a program on a Linux desktop: the admin page in a window of its own, with the loop running behind it.

`nyx desktop` serves the page to this computer only, starts the loop as a program of its own, and opens the page's
workbench in a window. Closing the window ends all three. The window is the system's own web view where Python can
reach it (GTK with WebKit), else a browser of the Chrome family in its application mode, else the default browser.
None of them is needed: without any, the address is printed and the page is served until Ctrl-C.

`nyx desktop --install` lists Nyx among the desktop's applications, for this account only.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import webbrowser

BROWSERS = ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser")   # each opens one address as a window with --app
ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><rect width="128" height="128" rx="28" fill="#12131a"/>'
        '<path d="M84 26a40 40 0 1 0 18 62 32 32 0 0 1-18-62z" fill="#f5f5f7"/><circle cx="92" cy="40" r="5" fill="#0a84ff"/></svg>\n')
ENTRY = """[Desktop Entry]
Type=Application
Name=Nyx
Comment=Agents that build a software application and operate its business, on this computer
Exec={python} {script} desktop
Icon={icon}
Terminal=false
Categories=Development;
StartupWMClass=nyx
"""


def web_view(url):
    """Show the address in a window of the system's own web view, until the window is closed. False when this Python can't reach one."""
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        try:
            gi.require_version("WebKit2", "4.1")
        except ValueError:
            gi.require_version("WebKit2", "4.0")
        from gi.repository import GLib, Gtk, WebKit2
    except (ImportError, ValueError):
        return False
    GLib.set_prgname("nyx")   # the name the desktop knows the window by: the one its entry gives
    window, view = Gtk.Window(title="Nyx"), WebKit2.WebView()
    window.set_default_size(1500, 950)
    window.add(view)
    window.connect("destroy", Gtk.main_quit)
    view.connect("notify::title", lambda *told: window.set_title(view.get_title() or "Nyx"))
    view.load_uri(url)
    window.show_all()
    Gtk.main()
    return True


def browser_window(url, folder):
    """Show the address as a window of a browser that has an application mode, with a profile of its own, until that window is closed."""
    for name in BROWSERS:
        path = shutil.which(name)
        if path:
            subprocess.run([path, f"--app={url}", "--class=nyx", f"--user-data-dir={folder}", "--no-first-run", "--no-default-browser-check"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    return False


def show(url, folder, views=(web_view, browser_window)):
    """Open the page in the first kind of window this computer has, and return when it is closed. With none, the default
    browser is asked and the page stays up until Ctrl-C."""
    for view in views:
        if view(url) if view is web_view else view(url, folder):
            return view.__name__
    webbrowser.open(url)
    print(f"{url}  (no window of its own could be opened; Ctrl-C ends it)", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    return "browser"


def ends_with_this():
    """Run in the loop's own process before it starts: Linux ends it when the window's program is gone, however that went."""
    if sys.platform.startswith("linux"):
        import ctypes, signal
        ctypes.CDLL(None).prctl(1, signal.SIGTERM)   # 1 is PR_SET_PDEATHSIG


def tied(words, **more):
    """Start one of Nyx's own programs so that it ends when this one is gone, however that went, on every system: it is
    handed the reading end of a pipe only this program holds the other end of, and `watch` in it sees that end close."""
    reads, writes = os.pipe()
    try:
        process = subprocess.Popen(words, pass_fds=(reads,), env={**os.environ, "NYX_TIED": str(reads)}, preexec_fn=ends_with_this, **more)
    except BaseException:
        os.close(writes)
        raise
    finally:
        os.close(reads)
    process.tie = writes   # held for as long as this program lives, and closed by nothing else
    return process


def watch():
    """In a program started by `tied`: end it, as a signal from outside would, once the program that started it is gone."""
    import signal, threading
    try:
        reads = int(os.environ.pop("NYX_TIED", ""))
    except ValueError:
        return
    def wait():
        try:
            while os.read(reads, 1):
                pass
        except OSError:
            pass
        os.kill(os.getpid(), signal.SIGTERM)
    threading.Thread(target=wait, daemon=True).start()


def run(home, port=8717, loop=True, show=show):
    """The page, the loop and the window, until the window is closed. The loop is `nyx run`, a program of its own: ended
    from here, it stops what it started, as it does when ended from a terminal."""
    import ui
    try:
        made = ui.server(home, port)
    except OSError:   # the port is taken, by another Nyx or by anything else: this one serves its own
        made = ui.server(home, 0)
    cycles = tied([sys.executable, str(pathlib.Path(__file__).with_name("nyx.py")), "run"], stdout=subprocess.DEVNULL) if loop else None
    threading.Thread(target=made.serve_forever, daemon=True).start()
    try:
        show(f"http://127.0.0.1:{made.server_address[1]}/?view=work", home.data / "desktop")
    finally:
        made.shutdown()
        made.server_close()
        if cycles:
            cycles.terminate()
            try:
                cycles.wait(timeout=60)
            except subprocess.TimeoutExpired:
                cycles.kill()
    return 0


def install(share=None):
    """List Nyx among this account's desktop applications: an entry and an icon under ~/.local/share. Returns the entry's path."""
    share = pathlib.Path(share) if share else pathlib.Path.home() / ".local/share"
    icon, entry = share / "icons/hicolor/scalable/apps/nyx.svg", share / "applications/nyx.desktop"
    for path in (icon, entry):
        path.parent.mkdir(parents=True, exist_ok=True)
    icon.write_text(ICON)
    entry.write_text(ENTRY.format(python=sys.executable, script=pathlib.Path(__file__).with_name("nyx.py"), icon=icon))
    return entry
