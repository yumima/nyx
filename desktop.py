# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx as a program on a desktop, Linux or macOS: the admin page in a window of its own, with the loop running behind it.

`nyx desktop` serves the page to this computer only, starts the loop as a program of its own, and opens the page's
workbench in a window. Closing the window ends all three. Started again while a window is open on the same home, it
shows that window's page and starts nothing else. The window is the system's own web view where Python can reach it
(GTK with WebKit, on Linux), else a browser of the Chrome family in its application mode, else the default browser.
None of them is needed: without any, the address is printed and the page is served until Ctrl-C.

`nyx desktop --install` lists Nyx among the desktop's applications, for this account only: an entry under
~/.local/share on Linux, an application in ~/Applications on macOS.

On macOS a browser goes on running when its last window is closed, so there the window's browser is quit to end
Nyx; and where the page is in the default browser, Nyx runs until its program is ended.
"""
import contextlib
import fcntl
import http.client
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import urllib.parse
import webbrowser

BROWSERS = ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser")   # each opens one address as a window with --app
MAC_BROWSERS = ("Google Chrome", "Chromium", "Microsoft Edge", "Brave Browser")                   # the same on macOS, each an application under its own name
MAC = sys.platform == "darwin"
ANSWERS = 2   # seconds an open window's page is given to answer a second start
PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Nyx</string>
<key>CFBundleIdentifier</key><string>io.github.yumima.nyx</string>
<key>CFBundleExecutable</key><string>nyx</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
<key>CFBundleShortVersionString</key><string>1</string>
</dict></plist>
"""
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
    window.connect("delete-event", lambda *told: view.try_close() or True)   # the page is asked first: it may have a question
    view.connect("close", lambda *told: window.destroy())
    view.connect("notify::title", lambda *told: window.set_title(view.get_title() or "Nyx"))
    view.load_uri(url)
    window.show_all()
    Gtk.main()
    return True


def found_browsers(applications=("/Applications", "~/Applications")):
    """Each browser here that has an application mode: by its command, and on macOS by its application."""
    for name in BROWSERS:
        yield shutil.which(name)
    for name in MAC_BROWSERS if MAC else ():
        for folder in applications:
            path = pathlib.Path(folder).expanduser() / f"{name}.app/Contents/MacOS/{name}"
            yield str(path) if path.is_file() else None


def browser_window(url, folder):
    """Show the address as a window of a browser that has an application mode, with a profile of its own, until that window is closed."""
    for path in found_browsers():
        if path:
            subprocess.run([path, f"--app={url}", "--class=nyx", f"--user-data-dir={folder}", "--no-first-run", "--no-default-browser-check"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    return False


def show(url, folder, views=(web_view, browser_window), stays=True):
    """Open the page in the first kind of window this computer has, and return when it is closed. With none, the default
    browser is asked and the page stays up until Ctrl-C."""
    for view in views:
        if view(url) if view is web_view else view(url, folder):
            return view.__name__
    webbrowser.open(url)
    if not stays:   # another program serves the page: nothing here has to stay for it
        return "browser"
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
    if not TIE:   # one pipe for every program this one starts: its writing end is closed by nothing but this program's end
        TIE.extend(os.pipe())
    return subprocess.Popen(words, pass_fds=(TIE[0],), env={**os.environ, "NYX_TIED": str(TIE[0])}, preexec_fn=ends_with_this, **more)


TIE = []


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


def pages(home):
    """The address in the note of each window that is open on this home, "" where its note gives none. Read from the notes
    `run` leaves; one left by a program that died says nothing."""
    from run import born
    for note in (home.data / "windows").glob("*"):
        try:
            mark, _, address = note.read_text().partition("\n")
        except (OSError, ValueError):
            continue
        if mark and born(note.name) == mark:
            yield address.strip()


def opened(home):
    """Is a window of Nyx open on this home?"""
    return any(True for address in pages(home))


def answers(address):
    """Does a page of this computer answer at the address within ANSWERS seconds? Asked straight, whatever proxy the account has set."""
    try:
        asked = http.client.HTTPConnection("127.0.0.1", urllib.parse.urlsplit(address).port, timeout=ANSWERS)
        with contextlib.closing(asked):
            asked.request("GET", "/style.css")   # the least the page serves: nothing of the record is read for it
            return asked.getresponse().status == 200
    except (OSError, ValueError, http.client.HTTPException):
        return False


@contextlib.contextmanager
def starting(home):
    """The right to start a window on this home, one start at a time: a second waits here, then finds the first one's page."""
    folder = home.data / "windows"
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "lock", "w") as handle:   # closing it lets it go
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def run(home, port=8717, loop=True, show=show):
    """The page, the loop and the window, until the window is closed. The loop is `nyx run`, a program of its own: ended
    from here, it stops what it started, as it does when ended from a terminal. Where a window is open on this home and
    its page answers, that page is shown again and nothing else is started."""
    import ui
    from run import born
    note = home.data / "windows" / str(os.getpid())   # says that a window is open and where its page is, for `pages`
    with starting(home):
        address = next((one for one in pages(home) if one and answers(one)), None)
        if address is None:
            try:
                made = ui.server(home, port, window=True)
            except OSError:   # the port is taken, by anything else: this one serves its own
                made = ui.server(home, 0, window=True)
            threading.Thread(target=made.serve_forever, daemon=True).start()
            here = f"http://127.0.0.1:{made.server_address[1]}/?view=work"
            with contextlib.suppress(OSError):
                note.write_text(f"{born(os.getpid()) or ''}\n{here}\n")
    if address is not None:   # the lock is let go: this may stay open for as long as the owner likes
        show(address, home.data / "desktop", stays=False)
        return 0
    cycles = None
    try:
        if loop:
            cycles = tied([sys.executable, str(pathlib.Path(__file__).with_name("nyx.py")), "run"], stdout=subprocess.DEVNULL)
        show(here, home.data / "desktop")
    finally:
        with contextlib.suppress(OSError):
            note.unlink(missing_ok=True)
        made.shutdown()
        made.server_close()
        if cycles:
            cycles.terminate()
            try:
                cycles.wait(timeout=60)
            except subprocess.TimeoutExpired:
                cycles.kill()
    return 0


def install(share=None, mac=None):
    """List Nyx among this account's desktop applications: on Linux an entry and an icon under ~/.local/share, on macOS
    an application in ~/Applications that starts this Nyx. Returns the path of what was made."""
    if MAC if mac is None else mac:
        return install_mac(share)
    share = pathlib.Path(share) if share else pathlib.Path.home() / ".local/share"
    icon, entry = share / "icons/hicolor/scalable/apps/nyx.svg", share / "applications/nyx.desktop"
    for path in (icon, entry):
        path.parent.mkdir(parents=True, exist_ok=True)
    icon.write_text(ICON)
    entry.write_text(ENTRY.format(python=sys.executable, script=pathlib.Path(__file__).with_name("nyx.py"), icon=icon))
    return entry


def install_mac(applications=None):
    """Nyx.app: the least that macOS takes for an application, and all it does is start `nyx desktop` with this Python."""
    import shlex
    app = (pathlib.Path(applications) if applications else pathlib.Path.home() / "Applications") / "Nyx.app"
    (app / "Contents/MacOS").mkdir(parents=True, exist_ok=True)
    (app / "Contents/Info.plist").write_text(PLIST)
    start = app / "Contents/MacOS/nyx"   # started from the desktop, a program has little on its PATH: it is given the one this was written with
    start.write_text(f"#!/bin/sh\nPATH={shlex.quote(os.environ.get('PATH', '/usr/bin:/bin'))}\nexport PATH\nexec {shlex.quote(sys.executable)} {shlex.quote(str(pathlib.Path(__file__).with_name('nyx.py')))} desktop\n")
    start.chmod(0o755)
    return app


def listed(share=None, mac=None):
    """What `install` made that starts this Nyx, as paths; an entry or an application that starts another is not among them."""
    import shlex
    scripts = {pathlib.Path(__file__).with_name("nyx.py"), pathlib.Path(__file__).resolve().with_name("nyx.py")}
    def ours(path, ends):
        try:
            return any(line.startswith(("Exec=", "exec ")) and line.endswith(ends) for line in path.read_text(encoding="utf-8").splitlines())
        except (OSError, ValueError):
            return False
    if MAC if mac is None else mac:
        app = (pathlib.Path(share) if share else pathlib.Path.home() / "Applications") / "Nyx.app"
        return [app] if not app.is_symlink() and ours(app / "Contents/MacOS/nyx", tuple(f" {shlex.quote(str(one))} desktop" for one in scripts)) else []
    share = pathlib.Path(share) if share else pathlib.Path.home() / ".local/share"
    icon, entry = share / "icons/hicolor/scalable/apps/nyx.svg", share / "applications/nyx.desktop"
    mine = ours(entry, tuple(f" {one} desktop" for one in scripts))
    picture = icon.is_file() and (mine or not entry.exists() and icon.read_text(errors="replace") == ICON)
    return [path for path, is_ours in ((entry, mine), (icon, picture)) if is_ours]
