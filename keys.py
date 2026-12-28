# SPDX-License-Identifier: AGPL-3.0-only
"""Key values on this computer. See docs/DESIGN.md, section 8.

An application's .nyx names its keys; the values live here, kept by this computer's own key store and bound to
this computer and this account: encrypted by systemd-creds on Linux, held in the account's keychain on macOS.
A value is read only to hand it to the one sealed program that needs it. It is never written unencrypted, never
passed as an argument and never recorded.
"""
import contextlib
import fcntl
import os
import pathlib
import random
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
AGAIN = 0.5   # seconds before the key store is asked once more
BUSY = (0.5, 1, 1, 1.5, 1.5, 2)   # and while it turns askers away: a random share of each, half of it at least, so that they don't all come back at once. Together less than state.WAIT: a key is read under the one lock too
REST = 20   # seconds in which this program's next readings wait only the first two of these, once one was turned away to the end: many keys read in a row are not all waited for in full
TURNED_AWAY = b"varlink call"   # systemd's key store takes only so many askers at once, and its program says this of a call that didn't get through; of a value it can't read it says something else
MAC = sys.platform == "darwin"
NEEDS = "security" if MAC else "systemd-creds"   # the program that is this computer's key store
KEYCHAIN = None   # on macOS, the keychain file that holds the values; None is the account's own
SERVICE = "nyx"
RENEWED = "nyx-renewed:"   # how a value begins that holds a sign-in Nyx renews: see renewal.py
MARK = re.compile(r"[0-9a-f]{32}")
LAST = threading.local()   # .why, of each thread its own: (settings' folder, application, key) -> why `get` gave it no value of a key that is kept: see `withheld`; never a value
TIRED = [0.0]   # until when this program's readings wait less
PIECE, PIECES = 1000, 64   # characters of one piece of a value in the keychain, and how many pieces a value may have


class Unavailable(Exception):
    """This computer can't keep a key safely, so it was not kept."""
    code = None   # the exit code of the key store's program, where it ended with one
    passing = True   # it says nothing about the key: Nyx was turned away, got no answer in time, or could not ask at all


def place(home, app, name):
    if not NAME.fullmatch(app) or not NAME.fullmatch(name):
        raise ValueError("an application's name and a key's name are plain words")
    return home.config / "keys" / app / f"{name}.cred"


def asked(words, value=None, fully=False):
    """What the key store answers. A busy computer makes it fail now and then: it is asked once more before a key
    counts as one that can't be read, and a few times more while it turned this asker away and so said nothing about the key."""
    if shutil.which(words[0]) is None:
        raise Unavailable(f"{words[0]} is not installed")
    again, busy = [AGAIN], [*BUSY] if fully or value is not None or time.monotonic() >= TIRED[0] else [*BUSY[:2]]   # one that is kept is always waited for
    while True:
        try:
            return subprocess.run(words, input=value, capture_output=True, check=True, timeout=30).stdout
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            away = TURNED_AWAY in (error.stderr or b"")
            if busy if away else again:
                time.sleep(busy.pop(0) * random.uniform(0.5, 1) if away else again.pop(0))
                continue
            if away:
                TIRED[0] = time.monotonic() + REST
            failed = Unavailable(f"{words[0]} failed: {type(error).__name__}")   # never its output: it may hold the value
            failed.code, failed.passing = getattr(error, "returncode", None), away or isinstance(error, subprocess.TimeoutExpired) or MAC and error.returncode != 44   # of the keychain only "not found" is told of the key: a locked one says something else
            raise failed from None


def creds(*args, value=None, fully=False):
    return asked(["systemd-creds", "--user", *args], value, fully)


def keychain(*args, entered=None, fully=False):
    """Ask the keychain. Words that hold a value are `entered`: read from its input, so that no other program sees them."""
    where = [KEYCHAIN] if KEYCHAIN else []
    if entered is None:
        return asked(["security", *args, *where], fully=fully)
    return asked(["security", "-i"], " ".join([*entered, *where]).encode() + b"\n")


def kept(path, app, name):
    """Under what the keychain holds a value, piece by piece: the application, the key, a mark that only the file at
    `path` holds, and the piece's number. A file moved to another name opens nothing, and two Nyx folders on one
    computer keep their keys apart. An empty list when the file is not one this wrote."""
    words = path.read_text(encoding="ascii", errors="replace").split() if path.is_file() else []
    if len(words) != 2 or not MARK.fullmatch(words[0]) or not words[1].isdigit() or not 0 < int(words[1]) <= PIECES:
        return []
    return [f"{app}.{name}.{words[0]}.{number}" for number in range(int(words[1]))]


def forget(accounts):
    for one in accounts:
        try:
            keychain("delete-generic-password", "-a", one, "-s", SERVICE)
        except Unavailable:
            pass   # the keychain held none under this mark: the file alone opens nothing


def remains(account):
    """Does the keychain still hold a value under this name? Raises Unavailable when it doesn't say."""
    try:
        keychain("find-generic-password", "-a", account, "-s", SERVICE)   # without -w: the value is never asked for
        return True
    except Unavailable as error:
        if error.code != 44:   # "not found"; any other failure says nothing of what it holds
            raise
        return False


def read(accounts, fully=False):
    return bytes.fromhex("".join(keychain("find-generic-password", "-a", one, "-s", SERVICE, "-w", fully=fully).decode("ascii").strip() for one in accounts)[2:]).decode("utf-8")


@contextlib.contextmanager
def writing(home):
    """Around each change of what is kept, one program at a time: a moment, and never while a network is asked. It holds the settings' folder itself, so no file is left behind."""
    home.config.mkdir(parents=True, exist_ok=True)
    handle = os.open(home.config, os.O_RDONLY)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)   # and with it the hold ends


def replace(home, app, name, old, value, since=0):
    """Keep a renewed value in the old one's place; False when the owner kept another or dropped it since, which then stands. Raises when that can't be told, or the value not kept.
    With `since`, what `kept_at` said of the key before, it goes on saying that: a renewal is no new key."""
    with writing(home):
        if fetch(home, app, name, fully=True) != old:   # waited for in full: a sign-in whose old value is spent already would be lost with this one
            return False
        write(home, app, name, value)
        if since:
            with contextlib.suppress(OSError):   # the value is kept, whatever becomes of its file's time
                os.utime(place(home, app, name), (since, since))
        return True


def put(home, app, name, value):
    with writing(home):
        write(home, app, name, value)


def write(home, app, name, value):
    path = place(home, app, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if MAC:   # the value goes in as hexadecimal, in pieces the keychain's program takes on one line each: whatever it holds, each is one plain word
        said = "00" + value.encode("utf-8").hex()
        pieces = [said[start:start + PIECE] for start in range(0, len(said), PIECE)]
        if len(pieces) > PIECES:
            raise Unavailable(f"the value is longer than the {PIECE * PIECES // 2 - 1:,} bytes a key may be")
        mark, earlier = secrets.token_hex(16), kept(path, app, name)
        accounts = [f"{app}.{name}.{mark}.{number}" for number in range(len(pieces))]
        try:   # the new one first, and asked for back: the earlier value is there until the new one is
            for one, piece in zip(accounts, pieces):
                keychain(entered=["add-generic-password", "-a", one, "-s", SERVICE, "-w", piece, "-U"])
            if read(accounts) != value:
                raise Unavailable("the keychain did not keep the value")
            fresh = path.with_name(path.name + ".new")   # written beside it and moved over it: the file names the earlier value until it names the new one
            fresh.write_text(f"{mark} {len(pieces)}\n", encoding="ascii")
            fresh.chmod(0o600)
            os.replace(fresh, path)
        except (Unavailable, ValueError, OSError):
            with contextlib.suppress(OSError):
                path.with_name(path.name + ".new").unlink()
            forget(accounts)
            raise Unavailable("the keychain did not keep the value") from None
        forget(earlier)
        return
    with tempfile.TemporaryDirectory(dir=path.parent) as beside:   # written beside it and moved over it: the earlier value is there until the new one is
        fresh = pathlib.Path(beside) / "new"
        creds("encrypt", f"--name={app}.{name}", "-", str(fresh), value=value.encode("utf-8"))
        fresh.chmod(0o600)
        os.replace(fresh, path)


def fetch(home, app, name, fully=False):
    """The value, or None when this computer doesn't hold it. Raises when it is there and can't be read now; `fully`, only after every wait."""
    path = place(home, app, name)
    if MAC:
        accounts = kept(path, app, name)
        return read(accounts, fully) if accounts else None
    return creds("decrypt", f"--name={app}.{name}", str(path), "-", fully=fully).decode("utf-8") if path.is_file() else None


def get(home, app, name, renewed=False):
    """The value, or None when this computer doesn't hold it or can't read it. A sign-in Nyx renews is given only to who
    asks with `renewed`: the code host, an engine or another connector is never handed a refresh token."""
    try:
        value, why = fetch(home, app, name), "unopened"   # said only where a file is there and names no value
    except (Unavailable, ValueError) as error:
        value, why = None, "unread" if getattr(error, "passing", False) else "unopened"
    renews = value is not None and value.startswith(RENEWED)
    if renews and not renewed:   # by the value itself, never by what is noted beside it
        value, why = None, "renewed"
    noted = LAST.__dict__.setdefault("why", {})
    noted.pop((str(home.config), app, name), None)
    if value is None:
        noted[str(home.config), app, name] = why
    return value


def lacking(home, app, name):
    """Why `get` gives no value, which is read once for it: "" when it gives one, else what `withheld` says."""
    return "" if get(home, app, name) else withheld(home, app, name)   # an empty one is no key: `nyx key set` keeps none


def withheld(home, app, name):
    """Why `get` gave this thread no value a moment ago, with nothing read again: "not kept" when this computer holds none; "unread" when the key
    store turned Nyx away, so that nothing is known of the key it holds; "unopened" when it answered and could not open it; and
    "renewed" when it is a sign-in Nyx renews, which `get` hands to nobody who asks like this."""
    why = getattr(LAST, "why", {}).get((str(home.config), app, name), "unread")
    return why if why == "renewed" or name in held(home, app) else "not kept"


def told(app, name, lack):
    """What is said of a key this computer holds and could not hand over, by what `lacking` says of it. Only one that can't be opened is to be kept anew."""
    return (f"the key {name!r} is a sign-in Nyx renews for another connector, and is handed to that one alone" if lack == "renewed"
            else f"the key {name!r} is kept, and this computer can't open it: keep it anew with nyx key set {app} {name}" if lack == "unopened"
            else f"the key {name!r} is kept, and this computer could not read it now; it is read again by itself")


def drop(home, app, name, sure=False):
    """Drop a key's value; whether there was one. With `sure`, one the keychain still holds is said, and its file stays to name it."""
    path = place(home, app, name)
    with writing(home) if path.is_file() else contextlib.nullcontext():
        held = path.is_file()
        if MAC and held:
            accounts = kept(path, app, name)
            forget(accounts)
            if sure and any(remains(one) for one in accounts):
                raise Unavailable("the keychain still holds it")
        path.unlink(missing_ok=True)
    return held


def held(home, app):
    folder = home.config / "keys" / app
    return sorted(path.stem for path in folder.glob("*.cred") if NAME.fullmatch(path.stem)) if NAME.fullmatch(app) and folder.is_dir() else []


def kept_at(home, app, name):
    """When a key's value was last kept, by its file's own time; 0 when there is none. The value is not read. A renewal that went well leaves it as it was."""
    try:
        return place(home, app, name).stat().st_mtime
    except (OSError, ValueError):
        return 0


def every(home):
    """Every key this computer holds, as (application, name)."""
    folder = home.config / "keys"
    return [(one.name, name) for one in sorted(folder.iterdir()) if one.is_dir() for name in held(home, one.name)] if folder.is_dir() else []
