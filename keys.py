# SPDX-License-Identifier: AGPL-3.0-only
"""Key values on this computer. See docs/DESIGN.md, section 8.

An application's .nyx names its keys; the values live here, kept by this computer's own key store and bound to
this computer and this account: encrypted by systemd-creds on Linux, held in the account's keychain on macOS.
A value is read only to hand it to the one sealed program that needs it. It is never written unencrypted, never
passed as an argument and never recorded.
"""
import re
import secrets
import shutil
import subprocess
import sys
import time

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
AGAIN = 0.5   # seconds before the key store is asked once more
MAC = sys.platform == "darwin"
NEEDS = "security" if MAC else "systemd-creds"   # the program that is this computer's key store
KEYCHAIN = None   # on macOS, the keychain file that holds the values; None is the account's own
SERVICE = "nyx"
MARK = re.compile(r"[0-9a-f]{32}")


class Unavailable(Exception):
    """This computer can't keep a key safely, so it was not kept."""


def place(home, app, name):
    if not NAME.fullmatch(app) or not NAME.fullmatch(name):
        raise ValueError("an application's name and a key's name are plain words")
    return home.config / "keys" / app / f"{name}.cred"


def asked(words, value=None):
    """What the key store answers. A busy computer makes it fail now and then: it is asked once more before a key counts as not there."""
    if shutil.which(words[0]) is None:
        raise Unavailable(f"{words[0]} is not installed")
    for again in (True, False):
        try:
            return subprocess.run(words, input=value, capture_output=True, check=True, timeout=30).stdout
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            if again:
                time.sleep(AGAIN)
                continue
            raise Unavailable(f"{words[0]} failed: {type(error).__name__}") from None   # never its output: it may hold the value


def creds(*args, value=None):
    return asked(["systemd-creds", "--user", *args], value)


def keychain(*args, entered=None):
    """Ask the keychain. Words that hold a value are `entered`: read from its input, so that no other program sees them."""
    where = [KEYCHAIN] if KEYCHAIN else []
    if entered is None:
        return asked(["security", *args, *where])
    return asked(["security", "-i"], " ".join([*entered, *where]).encode() + b"\n")


def account(path, app, name):
    """Under what the keychain holds a value: the application, the key, and a mark that only the file at `path` holds.
    A file moved to another name opens nothing, and two Nyx folders on one computer keep their keys apart."""
    mark = path.read_text(encoding="ascii", errors="replace").strip() if path.is_file() else ""
    return f"{app}.{name}.{mark}" if MARK.fullmatch(mark) else None


def put(home, app, name, value):
    path = place(home, app, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if MAC:
        drop(home, app, name)
        mark = secrets.token_hex(16)   # the value goes in as hexadecimal: whatever it holds, it is one plain word
        keychain(entered=["add-generic-password", "-a", f"{app}.{name}.{mark}", "-s", SERVICE, "-w", value.encode("utf-8").hex() or "00", "-U"])
        path.write_text(mark + "\n", encoding="ascii")
        path.chmod(0o600)
        if get(home, app, name) != value:   # asked for it back: the keychain's program does not always say that it failed
            path.unlink(missing_ok=True)
            raise Unavailable("the keychain did not keep the value")
        return
    path.unlink(missing_ok=True)
    creds("encrypt", f"--name={app}.{name}", "-", str(path), value=value.encode("utf-8"))
    path.chmod(0o600)


def get(home, app, name):
    """The value, or None when this computer doesn't hold it or can't read it."""
    try:
        path = place(home, app, name)
        if MAC:
            named = account(path, app, name)
            if named is None:
                return None
            kept = keychain("find-generic-password", "-a", named, "-s", SERVICE, "-w").decode("ascii").strip()
            return "" if kept == "00" else bytes.fromhex(kept).decode("utf-8")
        return creds("decrypt", f"--name={app}.{name}", str(path), "-").decode("utf-8") if path.is_file() else None
    except (Unavailable, ValueError):
        return None


def drop(home, app, name):
    path = place(home, app, name)
    held = path.is_file()
    if MAC and held:
        named = account(path, app, name)
        if named:
            try:
                keychain("delete-generic-password", "-a", named, "-s", SERVICE)
            except Unavailable:
                pass   # the keychain held none under this mark: the file alone opens nothing
    path.unlink(missing_ok=True)
    return held


def held(home, app):
    folder = home.config / "keys" / app
    return sorted(path.stem for path in folder.glob("*.cred")) if NAME.fullmatch(app) and folder.is_dir() else []
