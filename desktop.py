# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx as a program on a desktop, Linux or macOS: the admin page in a window of its own, with the loop running behind it.

`nyx desktop` serves the page to this computer only, starts the loop as a program of its own, and opens the page's
workbench in a window. Closing the window ends all three. The window is the system's own web view where Python can
reach it (GTK with WebKit, on Linux), else a browser of the Chrome family in its application mode, else the default
browser. None of them is needed: without any, the address is printed and the page is served until Ctrl-C.

`nyx desktop --install` lists Nyx among the desktop's applications, for this account only: an entry under
~/.local/share on Linux, an application in ~/Applications on macOS. It also puts the icon on the desktop and in the
dock. Nothing else does but the installer's first install, so an icon that was taken off stays off.

On macOS a browser goes on running when its last window is closed, so there the window's browser is quit to end
Nyx; and where the page is in the default browser, Nyx runs until its program is ended.
"""
import ast
import contextlib
import os
import pathlib
import plistlib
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
Exec=env {path} {python} {script} desktop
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


def opened(home):
    """Is a window of Nyx open on this home? Read from the notes `run` leaves; one left by a program that died says nothing."""
    from run import born
    for note in (home.data / "windows").glob("*"):
        try:
            if note.read_text() and born(note.name) == note.read_text():
                return True
        except OSError:
            continue
    return False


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
    from run import born
    note = home.data / "windows" / str(os.getpid())   # says that a window is open, for `opened`
    with contextlib.suppress(OSError):
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text(born(os.getpid()) or "")
    try:
        show(f"http://127.0.0.1:{made.server_address[1]}/?view=work", home.data / "desktop")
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
    macOS. Returns the line that says what became of it."""
    try:
        folder = desk()
        if folder is None:
            return "no desktop folder here: no icon was put on the desktop"
        icon = folder / made.name
        there = os.path.lexists(icon)
        if MAC:
            if there:
                return f"already on the desktop: {icon}" if icon.is_symlink() and os.readlink(icon) == str(made) else f"left alone, it is not this Nyx's: {icon}"
            icon.symlink_to(made)
            return f"on the desktop: {icon}"
        if not free(icon):
            return f"left alone, it is not this Nyx's: {icon}"
        text = made.read_text(encoding="utf-8")
        if not there or icon.read_text(encoding="utf-8") != text:
            put(icon, text)
        if not os.access(icon, os.X_OK):
            icon.chmod(0o755)
    except (OSError, ValueError) as error:
        return f"no icon was put on the desktop: {error}"
    did, _, why = asked("gio", "set", str(icon), "metadata::trusted", "true")
    return f"{'already on' if there else 'on'} the desktop: {icon}" + ("" if did else f" (not marked as trusted, so the desktop may ask before it starts it: {why})")


def dock():
    """What the dock holds, GNOME's or macOS's: (the list, ""), (None, "") where there is no GNOME, or (None, why it can't be read)."""
    did, said, why = asked("defaults", "export", "com.apple.dock", "-") if MAC else asked("gsettings", "get", "org.gnome.shell", "favorite-apps")
    if not did:
        return None, "" if not MAC and re.search("FileNotFoundError|No such (schema|key)", why) else why   # any other failure says nothing of what the dock holds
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
    """Put Nyx at the end of the dock, unless it is in it. Returns the line that says what became of it."""
    held, why = dock()
    if held is None:
        return f"the dock is left alone: {why}" if why else "no GNOME here: Nyx was put in no dock"
    if any(map(nyx_in, held)):
        return "already in the dock"
    if MAC:
        tile = {"tile-data": {"file-data": {"_CFURLString": str(pathlib.Path.home() / "Applications/Nyx.app"), "_CFURLStringType": 0}}}
        wrong = redock([*held, tile], "defaults", "write", "com.apple.dock", "persistent-apps", "-array-add", fragment(tile))
    else:
        wanted = [*held, "nyx.desktop"]
        wrong = redock(wanted, "gsettings", "set", "org.gnome.shell", "favorite-apps", names(wanted))
    return f"not put in the dock: {wrong}" if wrong else "in the dock"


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
