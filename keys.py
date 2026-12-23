# SPDX-License-Identifier: AGPL-3.0-only
"""Key values on this computer. See docs/DESIGN.md, section 8.

An application's .nyx names its keys; the values live here, encrypted by systemd-creds and bound to this
computer and this account. A value is decrypted only to hand it to the one sealed program that needs it.
It is never written unencrypted, never passed as an argument and never recorded.
"""
import re
import shutil
import subprocess
import time

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
AGAIN = 0.5   # seconds before systemd-creds is asked once more


class Unavailable(Exception):
    """This computer can't keep a key safely, so it was not kept."""


def place(home, app, name):
    if not NAME.fullmatch(app) or not NAME.fullmatch(name):
        raise ValueError("an application's name and a key's name are plain words")
    return home.config / "keys" / app / f"{name}.cred"


def creds(*args, value=None):
    if shutil.which("systemd-creds") is None:
        raise Unavailable("systemd-creds is not installed")
    for again in (True, False):   # a busy computer makes it fail now and then: asked once more before a key counts as not there
        try:
            return subprocess.run(["systemd-creds", "--user", *args], input=value, capture_output=True, check=True, timeout=30).stdout
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            if again:
                time.sleep(AGAIN)
                continue
            raise Unavailable(f"systemd-creds failed: {type(error).__name__}") from None   # never its output: it may hold the value


def put(home, app, name, value):
    path = place(home, app, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    path.unlink(missing_ok=True)
    creds("encrypt", f"--name={app}.{name}", "-", str(path), value=value.encode("utf-8"))
    path.chmod(0o600)


def get(home, app, name):
    """The value, or None when this computer doesn't hold it or can't read it."""
    try:
        path = place(home, app, name)
        return creds("decrypt", f"--name={app}.{name}", str(path), "-").decode("utf-8") if path.is_file() else None
    except (Unavailable, ValueError):
        return None


def drop(home, app, name):
    path = place(home, app, name)
    held = path.is_file()
    path.unlink(missing_ok=True)
    return held


def held(home, app):
    folder = home.config / "keys" / app
    return sorted(path.stem for path in folder.glob("*.cred")) if NAME.fullmatch(app) and folder.is_dir() else []
