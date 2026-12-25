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
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
AGAIN = 0.5   # seconds before the key store is asked once more
BUSY = (1, 2, 4)   # and then again, while it turns askers away
TURNED_AWAY = b"varlink call"   # systemd's key store takes only so many askers at once, and its program says this of a call that didn't get through; of a value it can't read it says something else
MAC = sys.platform == "darwin"
NEEDS = "security" if MAC else "systemd-creds"   # the program that is this computer's key store
KEYCHAIN = None   # on macOS, the keychain file that holds the values; None is the account's own
SERVICE = "nyx"
RENEWED = "nyx-renewed:"   # how a value begins that holds a sign-in Nyx renews: see renewal.py
MARK = re.compile(r"[0-9a-f]{32}")
PIECE, PIECES = 1000, 64   # characters of one piece of a value in the keychain, and how many pieces a value may have


class Unavailable(Exception):
    """This computer can't keep a key safely, so it was not kept."""
    code = None   # the exit code of the key store's program, where it ended with one


def place(home, app, name):
    if not NAME.fullmatch(app) or not NAME.fullmatch(name):
        raise ValueError("an application's name and a key's name are plain words")
    return home.config / "keys" / app / f"{name}.cred"


def asked(words, value=None):
    """What the key store answers. A busy computer makes it fail now and then: it is asked once more before a key
    counts as not there, and a few times more while it turned this asker away and so said nothing about the key."""
    if shutil.which(words[0]) is None:
        raise Unavailable(f"{words[0]} is not installed")
    waits = [AGAIN, *BUSY]
    while True:
        try:
            return subprocess.run(words, input=value, capture_output=True, check=True, timeout=30).stdout
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            if len(waits) > len(BUSY) or waits and TURNED_AWAY in (error.stderr or b""):
                time.sleep(waits.pop(0))
                continue
            failed = Unavailable(f"{words[0]} failed: {type(error).__name__}")   # never its output: it may hold the value
            failed.code = getattr(error, "returncode", None)
            raise failed from None


def creds(*args, value=None):
    return asked(["systemd-creds", "--user", *args], value)


def keychain(*args, entered=None):
    """Ask the keychain. Words that hold a value are `entered`: read from its input, so that no other program sees them."""
    where = [KEYCHAIN] if KEYCHAIN else []
    if entered is None:
        return asked(["security", *args, *where])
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


def read(accounts):
    return bytes.fromhex("".join(keychain("find-generic-password", "-a", one, "-s", SERVICE, "-w").decode("ascii").strip() for one in accounts)[2:]).decode("utf-8")


@contextlib.contextmanager
def alone(folder, wait=None):
    """Hold a folder for what only one program at a time may do there; it leaves no file behind. With `wait`, tried for that many seconds at most, and then Unavailable."""
    folder.mkdir(parents=True, exist_ok=True)
    until, handle = None if wait is None else time.monotonic() + wait, os.open(folder, os.O_RDONLY)
    try:
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | (0 if until is None else fcntl.LOCK_NB))
                break
            except BlockingIOError:
                if time.monotonic() >= until:
                    raise Unavailable("another Nyx program is using this key") from None
                time.sleep(0.05)
        yield
    finally:
        os.close(handle)   # and with it the hold ends


def writing(home): return alone(home.config)   # around each change of what is kept: a moment, and never while a network is asked


def turn(home, app, name, wait=10):
    """The turn to use a key its network renews: two programs that renewed it at once would each be left with a dead one."""
    return alone(place(home, app, name).parent, wait)


def replace(home, app, name, old, value):
    """Keep a renewed value in the old one's place; False when the owner kept another or dropped it since, which then stands. Raises when that can't be told, or the value not kept."""
    with writing(home):
        if fetch(home, app, name) != old:
            return False
        write(home, app, name, value)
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


def fetch(home, app, name):
    """The value, or None when this computer doesn't hold it. Raises when it is there and can't be read now."""
    path = place(home, app, name)
    if MAC:
        accounts = kept(path, app, name)
        return read(accounts) if accounts else None
    return creds("decrypt", f"--name={app}.{name}", str(path), "-").decode("utf-8") if path.is_file() else None


def get(home, app, name, renewed=False):
    """The value, or None when this computer doesn't hold it or can't read it. A sign-in Nyx renews is given only to who
    asks with `renewed`: the code host, an engine or another connector is never handed a refresh token."""
    try:
        value = fetch(home, app, name)
    except (Unavailable, ValueError):
        return None
    return None if value is not None and value.startswith(RENEWED) and not renewed else value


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


def every(home):
    """Every key this computer holds, as (application, name)."""
    folder = home.config / "keys"
    return [(one.name, name) for one in sorted(folder.iterdir()) if one.is_dir() for name in held(home, one.name)] if folder.is_dir() else []
