# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx as a program on a desktop, Linux or macOS: the admin page in a window of its own, with the loop running behind it.

`nyx desktop` serves the page to this computer only, starts the loop as a program of its own, and opens the
page in a window. Closing the window ends all three; while something is at work, the window comes back once and
asks. Started again while a window is open on the same home, it shows that one and starts nothing else. The window is the system's own web view where Python can reach it
(GTK with WebKit, on Linux), else a browser of the Chrome family in its application mode, else the default browser.
A link that leads out of Nyx opens in the default browser, never in that window, which has no way back.
None of them is needed: without any, the address is printed and the page is served until Ctrl-C.

`nyx desktop --install` lists Nyx among the desktop's applications, for this account only: an entry under
~/.local/share on Linux, an application in ~/Applications on macOS. It also puts the icon on the desktop and in the
dock. An update does not, so an icon that was taken off stays off.

On macOS a browser goes on running when its last window is closed, so there the window's browser is quit to end
Nyx; and where the page is in the default browser, Nyx runs until its program is ended.
"""
import ast
import contextlib
import fcntl
import http.client
import os
import pathlib
import plistlib
import pwd
import re
import shlex
import shutil
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
import xml.parsers.expat

BROWSERS = ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser")   # each opens one address as a window with --app
MAC_BROWSERS = ("Google Chrome", "Chromium", "Microsoft Edge", "Brave Browser")                   # the same on macOS, each an application under its own name
MAC = sys.platform == "darwin"
ANSWERS = 5   # seconds an open window's page is given to answer a second start
READY = 3     # of these, how long it waits for its own window to be there: a double click starts Nyx twice at once
PAUSE = 60    # seconds before a loop that failed is started again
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
# The goddess of night: her face is the crescent moon, her crown the roof of a factory, her brain a chip; before her a hammer and a ruler.
ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs><linearGradient id="night" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2a2560"/>'
        '<stop offset="1" stop-color="#0d0d1c"/></linearGradient></defs><rect width="128" height="128" rx="28" fill="url(#night)"/><g transform="translate(64 64) scale(0.8) translate(-72 -62)">'
        '<path d="M95 38 C80 40 73 45 73 52 C73 54 75 56 77 59 L85 69 C86 71 84 72.5 80 73 C79 75 83 76 83 78 C83 79.5 80 80 80 81 C80 82 82.5 83 82 85 C81 87 78 87 78 90 C78 95 84 100 95 101 A43 43 0 1 1 95 38 z" fill="#f4f2ff"/>'
        '<path d="M54 57 L54 44 M62 57 L62 51 L69 46 M46 57 L46 52 L39 46 M42 64 L30 64 M42 73 L35 73 L30 80 M47 80 L47 88 L40 95 M60 80 L60 92" fill="none" stroke="#2a2560" stroke-width="2.8" stroke-linejoin="round"/>'
        '<circle cx="54" cy="44" r="3.4" fill="#2a2560"/><circle cx="69" cy="46" r="3.4" fill="#2a2560"/><circle cx="39" cy="46" r="3.4" fill="#2a2560"/><circle cx="30" cy="64" r="3.4" fill="#2a2560"/>'
        '<circle cx="30" cy="80" r="3.4" fill="#2a2560"/><circle cx="40" cy="95" r="3.4" fill="#2a2560"/><circle cx="60" cy="92" r="3.4" fill="#2a2560"/>'
        '<rect x="39" y="54" width="30" height="28" rx="5" fill="#2a2560"/><rect x="47.5" y="61.5" width="13" height="13" rx="2.5" fill="#ffd479"/>'
        '<path transform="translate(44 25) rotate(-22) scale(0.95)" d="M-27 6 V-20 L-9 -5 V-20 L9 -5 V-20 L27 -5 V6 Q0 -7 -27 6 z" fill="#ffd479"/><g transform="translate(114 72) scale(0.8)">'
        '<g transform="rotate(45)"><rect x="-5.5" y="-22" width="11" height="44" rx="1.5" fill="#ffd479"/><rect x="-5.5" y="-17" width="5.5" height="2.2" fill="#1a183b"/>'
        '<rect x="-5.5" y="-11" width="3.6" height="2.2" fill="#1a183b"/><rect x="-5.5" y="-5" width="5.5" height="2.2" fill="#1a183b"/><rect x="-5.5" y="7" width="3.6" height="2.2" fill="#1a183b"/>'
        '<rect x="-5.5" y="13" width="5.5" height="2.2" fill="#1a183b"/></g><g transform="rotate(-45)">'
        '<path d="M-3 -13 H3 V22 Q3 24.5 0 24.5 Q-3 24.5 -3 22 z M-14 -26 H-7 V-24 H7 L15 -21 V-17 L7 -13 H-7 V-11 H-14 z" fill="#1a183b" stroke="#1a183b" stroke-width="6" stroke-linejoin="round"/>'
        '<path d="M-3 -13 H3 V22 Q3 24.5 0 24.5 Q-3 24.5 -3 22 z M-14 -26 H-7 V-24 H7 L15 -21 V-17 L7 -13 H-7 V-11 H-14 z" fill="#ffd479"/></g></g></g></svg>\n')
ENTRY = """[Desktop Entry]
Type=Application
Name=Nyx
Comment=Agents that build a software application and operate its business, on this computer
Exec=env {path} {python} {script} desktop
Icon={icon}
Terminal=false
Categories=Development;
StartupNotify=true
StartupWMClass=nyx
"""


def leads(address, url):
    """Where a link in Nyx's own window goes: "in" for a page of this Nyx, "out" for an address a browser opens, "" for what nobody opens."""
    try:
        there, here = urllib.parse.urlsplit(address), urllib.parse.urlsplit(url)
    except ValueError:
        return ""
    if there.scheme == "about" or (there.scheme, there.netloc) == (here.scheme, here.netloc):
        return "in"
    return "out" if there.scheme in ("http", "https") and there.netloc or there.scheme == "mailto" else ""


def toolkit():
    """What the window is made with: (Gdk, GLib, Gtk, WebKit2), each in the version that goes with the others. None, said on the terminal, where this Python can't reach them."""
    try:
        import gi
        gi.require_version("Gdk", "3.0")
        gi.require_version("Gtk", "3.0")
        try:
            gi.require_version("WebKit2", "4.1")
        except ValueError:
            gi.require_version("WebKit2", "4.0")
        from gi.repository import Gdk, GLib, Gtk, WebKit2
    except (ImportError, ValueError) as error:
        print(f"The system's own window can't be used ({error}); a browser's is tried.", file=sys.stderr)
        return None
    return Gdk, GLib, Gtk, WebKit2


def web_view(url, folder, shown):
    """Show the address in a window of the system's own web view, until the window is closed. False when this Python can't reach one."""
    if not (found := toolkit()):
        return False
    Gdk, GLib, Gtk, WebKit2 = found
    GLib.set_prgname("nyx")   # the name the desktop knows the window by: the one its entry gives
    own = WebKit2.WebsiteDataManager(base_data_directory=str(folder / "data"), base_cache_directory=str(folder / "cache"))   # by itself it would keep them under the window's name, which is where the installer puts the program
    window, view = Gtk.Window(title="Nyx"), WebKit2.WebView(web_context=WebKit2.WebContext(website_data_manager=own))
    window.set_default_size(1500, 950)
    window.add(view)
    window.connect("destroy", Gtk.main_quit)
    view.connect("notify::title", lambda *told: window.set_title(view.get_title() or "Nyx"))
    def follow(_, decision, kind):
        """The window has no way back and no address to read, so it shows this Nyx and nothing else: what leads out is the default browser's."""
        if kind == WebKit2.PolicyDecisionType.RESPONSE:
            return False
        address = decision.get_navigation_action().get_request().get_uri()
        way, anew = leads(address, url), kind == WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION
        if way == "in" and not anew:
            return False
        decision.ignore()
        if way == "in":
            view.load_uri(address)
        elif way == "out":
            try:
                Gtk.show_uri_on_window(window, address, Gdk.CURRENT_TIME)
            except GLib.Error:   # the desktop names no program for it
                threading.Thread(target=webbrowser.open, args=(address,), daemon=True).start()
        return True
    view.connect("decide-policy", follow)
    view.get_settings().set_enable_media_stream(True)   # for the voice: the page asks for the microphone only where its owner switched that on
    def asks(_, wish):
        """The microphone, for this Nyx's own page; never the camera, and nothing else a page can wish for."""
        only_sound = isinstance(wish, WebKit2.UserMediaPermissionRequest) and wish.get_property("is-for-audio-device") and not wish.get_property("is-for-video-device")
        wish.allow() if only_sound and leads(view.get_uri() or "", url) == "in" else wish.deny()
        return True
    view.connect("permission-request", asks)
    view.load_uri(url)
    window.show_all()
    if shown:   # asked for by the page's threads, done by the window's own
        def front(token):
            if token:   # the desktop's word that a person asked for this: without it, some only say that the window is ready
                window.set_startup_id(token)
            window.present()
        shown.opened(shut=lambda: GLib.idle_add(window.destroy), present=lambda token: GLib.idle_add(front, token))
    Gtk.main()
    return True


def screen():
    """Is there a screen here to open a window on? Not where this terminal is of another computer."""
    return not os.environ.get("SSH_CONNECTION") and (MAC or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")))


def found_browsers(applications=("/Applications", "~/Applications")):
    """Each browser here that has an application mode: by its command, and on macOS by its application."""
    for name in BROWSERS:
        yield shutil.which(name)
    for name in MAC_BROWSERS if MAC else ():
        for folder in applications:
            path = pathlib.Path(folder).expanduser() / f"{name}.app/Contents/MacOS/{name}"
            yield str(path) if path.is_file() else None


def browser_window(url, folder, shown):
    """Show the address as a window of a browser that has an application mode, with a profile of its own, until that window is closed."""
    for path in found_browsers():
        if path:
            opened = subprocess.Popen([path, f"--app={url}", "--class=nyx", f"--user-data-dir={folder}", "--no-first-run", "--no-default-browser-check"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if shown:   # a second start opens one more window of the same browser: nothing brings the first to the front
                shown.opened(shut=opened.terminate)
            opened.wait()
            return True
    return False


def show(url, folder, views=(web_view, browser_window), stays=True, shown=None):
    """Open the page in the first kind of window this computer has, and return when it is closed. With none, the default
    browser is asked and the page stays up until Ctrl-C; not where another program serves it, `stays` False."""
    for view in views:
        if shown:
            shown.hands_out = view is browser_window   # its profile is Nyx's own, where the owner is signed in to nothing: what leads out is not opened in it
        if view(url, folder, shown):
            return view.__name__
    webbrowser.open(url)
    if shown:
        shown.hands_out = False
        shown.opened(shut=shown.left.set)
    if stays:
        url = url if sys.stdout.isatty() else url.partition("?")[0]   # what is not a terminal may be a log that others read, and the whole address lets a browser in
        print(f"{url}  (no window of its own could be opened; Ctrl-C ends it)", flush=True)
        try:
            (shown.left if shown else threading.Event()).wait()
        except KeyboardInterrupt:
            pass
    return "browser"


def ends_with_this():
    """Run in the loop's own process before it starts: Linux ends it when the window's program is gone, however that went."""
    if sys.platform.startswith("linux"):
        import ctypes, signal
        ctypes.CDLL(None).prctl(1, signal.SIGTERM)   # 1 is PR_SET_PDEATHSIG


def tied(words, home=None, **more):
    """Start one of Nyx's own programs so that it ends when this one is gone, however that went, on every system: it is
    handed the reading end of a pipe only this program holds the other end of, and `watch` in it sees that end close.
    With `home`, it works for that home and no other, whatever this program's own environment names."""
    if not TIE:   # one pipe for every program this one starts: its writing end is closed by nothing but this program's end
        TIE.extend(os.pipe())
    return subprocess.Popen(words, pass_fds=(TIE[0],), env={**os.environ, "NYX_TIED": str(TIE[0]), **({"NYX_CONFIG": str(home.config), "NYX_DATA": str(home.data)} if home else {})}, preexec_fn=ends_with_this, **more)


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


def again(address, loop):
    """Tell the page at this address that Nyx was started once more: "raised" when its window came to the front or is on its way there, "open"
    when it can't be brought there, None when no page of a window answers within ANSWERS seconds, or its window is closing. Asked straight,
    whatever proxy the account has set."""
    try:
        token = os.environ.get("XDG_ACTIVATION_TOKEN") or os.environ.get("DESKTOP_STARTUP_ID") or ""
        there = urllib.parse.urlsplit(address)
        asked = http.client.HTTPConnection("127.0.0.1", there.port, timeout=ANSWERS)
        with contextlib.closing(asked):
            asked.request("POST", "/window", headers={"X-Nyx": "with its loop" if loop else "alone", "X-Nyx-Door": urllib.parse.parse_qs(there.query).get("door", [""])[0], "X-Token": token if token.isascii() and token.isprintable() else "", "Content-Length": "0"})   # no other site's page can send this header
            answer = asked.getresponse()
            said = answer.read(20).decode("ascii", "replace")
            return said if answer.status == 200 and said in ("raised", "open") else None
    except (OSError, ValueError, http.client.HTTPException):
        return None


@contextlib.contextmanager
def starting(home):
    """The right to start a window on this home, one start at a time: a second waits here, then finds the first one's page."""
    folder = home.data / "windows"
    with contextlib.ExitStack() as kept:   # what it holds is let go at the end
        with contextlib.suppress(OSError):   # where no lock can be written, a window opens all the same
            folder.mkdir(parents=True, exist_ok=True)
            fcntl.flock(kept.enter_context(open(folder / "lock", "w")), fcntl.LOCK_EX)
        yield


def written():
    """When this Nyx's program was last changed, by an update or by hand."""
    return max((path.stat().st_mtime_ns for path in pathlib.Path(__file__).resolve().parent.glob("*.py")), default=0)


def within(pid):
    """Is this program, or one it started, the one with this number?"""
    for _ in range(20):
        if pid == os.getpid():
            return True
        try:
            pid = int(subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True, timeout=5).stdout)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return False
        if pid <= 1:
            return False
    return False


class Shown:
    """One open window: what its page may ask of it, and the loop behind it."""

    def __init__(self, home):
        self.home, self.since, self.cycles, self.over, self.lock = home, written(), None, threading.Event(), threading.Lock()
        self.ready, self.left, self.ending = threading.Event(), threading.Event(), False
        self.outside = False   # was this program asked to end by something other than its owner at the window
        self.beside = None     # what the page's own buttons started, given by the page
        self.heard = threading.Event()   # cleared only while the answer to the button that closes the window is on its way
        self.heard.set()
        self.hands_out = False   # is a link that leads out opened by this program, since the window would open it in a browser of its own
        self.looping = False   # is the loop looked after, whether or not it runs right now
        self.closed()

    def told(self):
        """This program was asked to end from outside: the window is closed, and nothing is asked."""
        self.outside = True
        self.answer = "end"
        if not self.shut:
            raise SystemExit(0)
        self.shut()

    def closed(self):
        """No window is open now, or not yet."""
        self.ready.clear()
        self.present = self.shut = None    # what brings the window to the front and what closes it, where its kind can
        self.loaded, self.answer = False, ""   # did it ask for its page, and what the owner answered with a button: "keep" or "end"

    def opened(self, shut, present=None):
        self.shut, self.present = shut, present
        self.ready.set()

    def out(self, address):
        """Open an address in the owner's default browser, with the profile they use there."""
        threading.Thread(target=webbrowser.open, args=(address,), daemon=True).start()   # some wait until that browser is closed

    def changed(self):
        """Was Nyx updated since this window was opened? It goes on running what it was started with."""
        try:
            return written() != self.since
        except OSError:   # an update is at it
            return False

    def work(self):
        """What closing the window would end, in words; "" when nothing is at work, or only what another program started."""
        import ops, service, state
        jobs = service.doing(self.home)
        for one in jobs:
            if within(one["pid"]):
                return f"a job is at work ({one['app']} · {one['job']})"
        if self.beside and self.beside.busy():
            return "what you asked for here is still being done"
        return "a cycle is at work" if self.cycles and self.cycles.poll() is None and ops.held(self.home) - {state.lock_of(one["app"]) for one in jobs} else ""   # one that carries out what was said yes to names no job

    def again(self, loop, token=""):
        """Nyx was started once more while this window is open."""
        if loop:
            self.loop()
        there, present = self.ready.wait(READY), self.present
        if self.ending:
            return "ending"
        if there and present:
            present(token)
        return "open" if there and not present else "raised"   # one that is slow to come up is on its way

    def loop(self):
        """Start the loop, once, and start it again when it fails: nobody would see that it had."""
        with self.lock:
            if not self.looping and not self.over.is_set():
                self.looping = True
                begun = threading.Event()
                threading.Thread(target=self.watch, args=(begun,), daemon=True).start()
                begun.wait()

    def start(self):
        self.cycles = tied([sys.executable, str(pathlib.Path(__file__).with_name("nyx.py")), "run"], home=self.home, stdout=subprocess.DEVNULL)

    def watch(self, begun):
        """The loop's own thread: Linux ends a program tied to this one when the thread that started it ends."""
        with contextlib.suppress(OSError):   # no program can be started now: tried again after the pause
            self.start()
        begun.set()
        while (self.cycles is None or self.cycles.wait() != 0) and not self.over.wait(PAUSE):
            with self.lock:
                if not self.over.is_set():
                    with contextlib.suppress(OSError):   # no program can be started now: tried again after the next pause
                        self.start()

    def end(self):
        with self.lock:
            self.over.set()
            if self.cycles is None:
                return
            self.cycles.terminate()
        try:
            self.cycles.wait(timeout=60)
        except subprocess.TimeoutExpired:
            self.cycles.kill()


@contextlib.contextmanager
def ended_by_signal(end, *more):
    """While this lasts, a signal that asks this program to end calls `end` first, so that what it started is ended too. `more` are other signals that do the same."""
    import signal
    if threading.current_thread() is not threading.main_thread():   # only there can a signal be taken
        yield
        return
    before = {one: signal.signal(one, lambda *told: end()) for one in (signal.SIGTERM, signal.SIGHUP, *more) if signal.getsignal(one) != signal.SIG_IGN}   # `nohup` has it go on when its terminal closes
    try:
        yield
    finally:
        for one, was in before.items():
            signal.signal(one, was)


def run(home, loop=True, show=show):
    """The page, the loop and the window, until the window is closed. The loop is `nyx run`, a program of its own: ended
    from here, it stops what it started, as it does when ended from a terminal. Closed while something is at work, the
    window comes back once, to ask. Where a window is open on this home already, that one is shown and nothing else is
    started, but for the loop where it had none."""
    import ops, ui
    from run import born
    note, folder, shown = home.data / "windows" / str(os.getpid()), home.data / "desktop", Shown(home)   # the note says that a window is open and where its page is, for `pages`
    with starting(home):
        address, found = next(((one, said) for one in pages(home) if one and (said := again(one, loop))), (None, None))
        if address is None:
            for line in ops.settled(home):
                print(line, file=sys.stderr)
            made = ui.server(home, window=shown)
            threading.Thread(target=made.serve_forever, daemon=True).start()
            here = f"{made.opens}&view="
            with contextlib.suppress(OSError):
                note.touch(mode=0o600)   # its address is what lets a browser in
                note.chmod(0o600)
                note.write_text(f"{born(os.getpid()) or ''}\n{here}work\n")
    if address is not None:   # the lock is let go: this may stay open for as long as the owner likes
        if found == "open":
            show(address, folder, stays=False)
        return 0
    closed = False   # did the window end as its owner closed it, and by no error
    try:
        with ended_by_signal(shown.told):
            if loop:
                shown.loop()
            view = "work"
            while True:
                shown.closed()
                how = show(here + view, folder, shown=shown)
                shown.ready.clear()   # a start that comes now waits for what becomes of this one
                told = shown.answer == "end" or view == "closing" and shown.answer != "keep"
                if how == "browser" or told or not shown.loaded or not shown.work():   # `loaded`: a window that never came up is not opened for ever
                    break
                view = "closing"
        closed = True
    finally:
        with contextlib.suppress(OSError):
            note.unlink(missing_ok=True)
        shown.ending = True
        shown.ready.set()
        made.shutdown()
        made.server_close()
        def told():
            if shown.cycles is not None and (shown.outside or closed):
                ops.ended(home, "it was told to end from outside" if shown.outside else "owner", [shown.cycles.pid, os.getpid()])
        told()   # before what works for it is ended, which hears only a signal and asks there whose it was
        made.beside.end()
        shown.end()
        told()   # and when the loop was over: it may have noted one more minute in between
        shown.heard.wait(ANSWERS)   # a page in the default browser still hears that Nyx is closing
    return 0


class Another(Exception):
    """What would be written over starts another Nyx, or is none of Nyx's."""


def asked(*words):
    """Ask one of the desktop's programs, the one way every program that places or removes an icon is called:
    (whether it did, what it said, the last line of what it complained of)."""
    try:
        done = subprocess.run(words, capture_output=True, encoding="utf-8", errors="replace", timeout=20, stdin=subprocess.DEVNULL,
                              cwd=pathlib.Path.home(), env={**os.environ, "LC_ALL": "C.UTF-8"})   # not plain C: a name in the dock's list may hold any letter
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, "", f"{words[0]}: {type(error).__name__}"
    said = [line.strip() for line in done.stderr.splitlines() if line.strip()] or [f"{words[0]} failed" if done.returncode else ""]
    return done.returncode == 0, done.stdout, said[-1][:200]


def exec_word(text):
    """A word as the Exec line of a desktop entry takes it whole: the quoting of the Desktop Entry Specification."""
    text = str(text).replace("%", "%%")
    if re.search(r"[\s\"'\\><~|&;$*?#()`]", text):
        text = '"' + re.sub(r'(["`$\\])', r"\\\1", text) + '"'
    return text.replace("\\", "\\\\")


def scripts():
    """This Nyx's nyx.py, by the path it was started from and by where that really is."""
    return {pathlib.Path(__file__).with_name("nyx.py"), pathlib.Path(__file__).resolve().with_name("nyx.py")}


def ours(path):
    """Does this entry, or this application's program, start this Nyx?"""
    ends = tuple(f" {word} desktop" for one in scripts() for word in (str(one), exec_word(one), shlex.quote(str(one))))
    try:
        return any(line.startswith(("Exec=", "exec ")) and line.endswith(ends) for line in path.read_text(encoding="utf-8").splitlines())
    except (OSError, ValueError):
        return False


def exec_words(line):
    """The words of an Exec line, the inverse of `exec_word`. ValueError where they can't be told with certainty."""
    text, words = line.removeprefix("Exec=").replace("\\\\", "\\"), []
    if re.sub(r'"(?:[^"\\]|\\["`$\\])*"|[^\s"\\]+|\s', "", text):
        raise ValueError(line)
    for quoted, plain in re.findall(r'"((?:[^"\\]|\\.)*)"|([^\s"]+)', text):
        word = re.sub(r"\\(.)", r"\1", quoted) or plain
        if "%" in word.replace("%%", ""):
            raise ValueError(line)
        words.append(word.replace("%%", "%"))
    return words


def free(path):
    """May this file be written? Yes when nothing is there, when it starts this Nyx, or a Nyx that is gone."""
    if not os.path.lexists(path) or ours(path):
        return True
    try:
        line, = [line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith(("Exec=", "exec "))]
        *_, script, last = exec_words(line) if line.startswith("Exec=") else shlex.split(line)
    except (OSError, ValueError):
        return False
    script = pathlib.Path(script)
    return last == "desktop" and script.name == "nyx.py" and script.is_absolute() and not script.exists()


def put(path, text):
    """Write a file whole or not at all: one that is cut short would not be known for Nyx's own again."""
    beside = path.with_name(f".{path.name}.new")
    try:
        beside.write_text(text, encoding="utf-8")
        beside.replace(path)
    finally:
        beside.unlink(missing_ok=True)


def programs():
    """The PATH this was called with, as an entry can hold it: started from the desktop, a program has little on its own."""
    return ":".join(one for one in os.environ.get("PATH", "/usr/bin:/bin").split(":") if one.isprintable())


def install(share=None, mac=None):
    """List Nyx among this account's desktop applications: on Linux an entry and an icon under ~/.local/share, on macOS
    an application in ~/Applications that starts this Nyx. Returns the path of what was made. Another Nyx's is not written over."""
    if MAC if mac is None else mac:
        return install_mac(share)
    share = pathlib.Path(share) if share else pathlib.Path.home() / ".local/share"
    icon, entry = share / "icons/hicolor/scalable/apps/nyx.svg", share / "applications/nyx.desktop"
    if not free(entry):
        raise Another(entry)
    for path in (icon, entry):
        path.parent.mkdir(parents=True, exist_ok=True)
    put(icon, ICON)
    put(entry, ENTRY.format(path=exec_word("PATH=" + programs()), python=exec_word(sys.executable), script=exec_word(pathlib.Path(__file__).with_name("nyx.py")), icon=icon))
    return entry


def install_mac(applications=None):
    """Nyx.app: the least that macOS takes for an application, and all it does is start `nyx desktop` with this Python."""
    app = (pathlib.Path(applications) if applications else pathlib.Path.home() / "Applications") / "Nyx.app"
    start, about = app / "Contents/MacOS/nyx", app / "Contents/Info.plist"
    if os.path.lexists(app) and not (free(start) if os.path.lexists(start) else about.is_file() and about.read_text(errors="replace") == PLIST):   # another program's, whatever its own is called
        raise Another(app)
    (app / "Contents/MacOS").mkdir(parents=True, exist_ok=True)
    put(about, PLIST)
    put(start, f"#!/bin/sh\nPATH={shlex.quote(programs())}\nexport PATH\nexec {shlex.quote(sys.executable)} {shlex.quote(str(pathlib.Path(__file__).with_name('nyx.py')))} desktop\n")
    start.chmod(0o755)
    return app


def place():
    """Where `install` lists Nyx on this system."""
    return pathlib.Path.home() / ("Applications/Nyx.app" if MAC else ".local/share/applications/nyx.desktop")


def desk():
    """The folder this account's desktop shows, or None where there is none."""
    if MAC:
        folder = pathlib.Path.home() / "Desktop"
    else:
        did, said, _ = asked("xdg-user-dir", "DESKTOP")
        said = said.removesuffix("\n")
        if not did or not said:
            return None
        folder = pathlib.Path(said)
    return folder if folder.is_dir() and folder.resolve() != pathlib.Path.home().resolve() else None   # an account without one is told its home folder


def on_desk(made):
    """Put the icon of what `install` made on the desktop: a copy of the entry on Linux, a link to the application on
    macOS. Returns (the line that says what became of it, whether something failed that a later install could still do)."""
    try:
        folder = desk()
        if folder is None:
            return "no desktop folder here: no icon was put on the desktop", False
        icon = folder / made.name
        there = os.path.lexists(icon)
        if MAC:
            if there:
                return (f"already on the desktop: {icon}" if icon.is_symlink() and os.readlink(icon) == str(made) else f"left alone, it is not this Nyx's: {icon}"), False
            icon.symlink_to(made)
            return f"on the desktop: {icon}", False
        if not free(icon):
            return f"left alone, it is not this Nyx's: {icon}", False
        text = made.read_text(encoding="utf-8")
        if not there or icon.read_text(encoding="utf-8") != text:
            put(icon, text)
        if not os.access(icon, os.X_OK):
            icon.chmod(0o755)
    except (OSError, ValueError) as error:
        return f"no icon was put on the desktop: {error}", True
    did, _, why = asked("gio", "set", str(icon), "metadata::trusted", "true")
    return f"{'already on' if there else 'on'} the desktop: {icon}" + ("" if did else f" (not marked as trusted, so the desktop may ask before it starts it: {why})"), False


def account_home():
    """The home folder the system names for this account, whatever HOME says; None where it names none."""
    try:
        return pathlib.Path(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError:
        return None


def elsewhere():
    """Why the list read here is not the live dock's, or "". It is read from the folders this program's environment names, and
    written by the live session to its own: where the two differ, the list written back would replace what the owner put there."""
    own, home = account_home(), pathlib.Path.home()
    if own is None or home.resolve() != own.resolve():
        return "the home folder in use is not this account's own"
    if MAC:
        return ""
    did, said, _ = asked("systemctl", "--user", "show-environment")   # what the program that writes the list was started with
    session = next((line.partition("=")[2] for line in said.splitlines() if line.startswith("XDG_CONFIG_HOME=")), "") if did else ""
    here, there = ((home / (config or ".config")).resolve() for config in (os.environ.get("XDG_CONFIG_HOME", ""), session))   # one that is not absolute counts from the home folder, where `asked` runs
    return "" if here == there else "XDG_CONFIG_HOME names another folder here than in the desktop's session"


def dock():
    """What the dock holds, GNOME's or macOS's: (the list, ""), (None, "") where there is no GNOME, or (None, why it can't be read)."""
    did, said, why = asked("defaults", "export", "com.apple.dock", "-") if MAC else asked("gsettings", "get", "org.gnome.shell", "favorite-apps")
    if not did:
        return None, "" if not MAC and re.search("FileNotFoundError|No such (schema|key)", why) else why   # any other failure says nothing of what the dock holds
    if other := elsewhere():
        return None, other
    try:
        held = plistlib.loads(said.encode())["persistent-apps"] if MAC else ast.literal_eval(said.strip().removeprefix("@as "))
    except (ValueError, TypeError, SyntaxError, KeyError, MemoryError, RecursionError, plistlib.InvalidFileException, xml.parsers.expat.ExpatError):
        held = None
    if not isinstance(held, list) or not all(isinstance(one, dict if MAC else str) for one in held):
        return None, "its list is not written in a way Nyx can read"
    return held, ""


def nyx_in(one):
    """Is this entry of the dock's list Nyx's?"""
    if not MAC:
        return one == "nyx.desktop"
    try:
        address = one["tile-data"]["file-data"]["_CFURLString"]
        if address.startswith("file:"):   # as the dock itself writes it
            address = urllib.parse.unquote(urllib.parse.urlsplit(address).path)
        return address.removesuffix("/") == str(pathlib.Path.home() / "Applications/Nyx.app")
    except (KeyError, TypeError, AttributeError, ValueError):
        return False


def names(held):
    """A list of names as gsettings takes it. Python's own writing of one is not it: GNOME knows no \\x."""
    word = lambda one: "".join("\\" + letter if letter in "\\'" else letter if letter.isprintable() else f"\\U{ord(letter):08x}" for letter in one)
    return "[" + ", ".join(f"'{word(one)}'" for one in held) + "]"


def redock(wanted, *words):
    """Have the dock's list changed by these words, and read it back: gsettings says it did also when it could not write.
    Returns "" when the list is as wanted, else why not."""
    did, _, why = asked(*words)
    if not did or dock()[0] != wanted:
        return why or f"{words[0]} did not change its list"
    if MAC:   # it reads its list only when it starts, and macOS starts it again
        asked("killall", "Dock")
    return ""


def fragment(tile):
    """One entry of macOS's dock as `defaults write` takes it."""
    return plistlib.dumps(tile).decode().partition('<plist version="1.0">')[2].rpartition("</plist>")[0].strip()


def in_dock():
    """Put Nyx at the end of the dock, unless it is in it. Returns (the line that says what became of it, whether something failed that a later install could still do)."""
    held, why = dock()
    if held is None:
        return (f"the dock is left alone: {why}", True) if why else ("no GNOME here: Nyx was put in no dock", False)
    if any(map(nyx_in, held)):
        return "already in the dock", False
    if MAC:
        tile = {"tile-data": {"file-data": {"_CFURLString": str(pathlib.Path.home() / "Applications/Nyx.app"), "_CFURLStringType": 0}}}
        wrong = redock([*held, tile], "defaults", "write", "com.apple.dock", "persistent-apps", "-array-add", fragment(tile))
    else:
        wanted = [*held, "nyx.desktop"]
        wrong = redock(wanted, "gsettings", "set", "org.gnome.shell", "favorite-apps", names(wanted))
    return (f"not put in the dock: {wrong}", True) if wrong else ("in the dock", False)


def undock():
    """Take Nyx out of the dock and leave the rest as it is. Returns "" when it is not in it, else why it still is, or may be."""
    held, why = dock()
    if not any(map(nyx_in, held or [])):
        return why
    kept = [one for one in held if not nyx_in(one)]
    if MAC:
        return redock(kept, "defaults", "write", "com.apple.dock", "persistent-apps", "-array", *map(fragment, kept))
    return redock(kept, "gsettings", "set", "org.gnome.shell", "favorite-apps", names(kept))


def listed(share=None, mac=None):
    """What `install` and `on_desk` made that starts this Nyx, as paths; an entry or an application that starts another is not among them."""
    folder = desk()
    if MAC if mac is None else mac:
        app = (pathlib.Path(share) if share else pathlib.Path.home() / "Applications") / "Nyx.app"
        mine = not app.is_symlink() and ours(app / "Contents/MacOS/nyx")
        link = folder / "Nyx.app" if folder else None
        linked = link is not None and link.is_symlink() and os.readlink(link) == str(app) and (mine or not os.path.lexists(app))
        return [path for path, is_ours in ((app, mine), (link, linked)) if is_ours]
    share = pathlib.Path(share) if share else pathlib.Path.home() / ".local/share"
    icon, entry = share / "icons/hicolor/scalable/apps/nyx.svg", share / "applications/nyx.desktop"
    mine = ours(entry)
    picture = icon.is_file() and (mine or not entry.exists() and icon.read_text(errors="replace") == ICON)
    copy = folder / "nyx.desktop" if folder else None
    return [path for path, is_ours in ((entry, mine), (icon, picture), (copy, copy is not None and ours(copy))) if is_ours]
