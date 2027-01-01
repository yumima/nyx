# SPDX-License-Identifier: AGPL-3.0-only
"""The picture of a post: taken from the application's main branch or from its live address, and kept as it was shown to whoever says yes to it.

A job names a picture, by its path in the main branch or by the name of one Nyx took, and says in words what it shows. Nyx reads it itself and keeps
a copy under the digest of its bytes; the item holds that digest, so a yes is to this very picture, and another one under the same name is not sent for it."""
import contextlib
import hashlib
import os
import pathlib
import re
import shutil
import signal
import struct
import subprocess
import tempfile
import time
import urllib.parse

import nyx
import run

MOST = 5_000_000       # bytes: the least that a network here which names a limit takes, but for Bluesky
TAKE = {"x": MOST, "bluesky": 1_000_000, "mastodon": MOST, "facebook": MOST, nyx.BY_HAND: MOST}   # the outputs whose posts can have one, and the bytes of the largest
NO_LINK = ("facebook",)   # where a post with a picture has no link of its own
SAYS = 1000            # characters of what it shows in words
LISTED = 30            # as many as a job is told of
LEAST = 320            # pixels across, for one that is offered: a smaller one is an icon
KEPT = 180 * 86400     # seconds a copy is kept after it was last used: a yes names a time at most 60 days ahead
WIDE, HIGH, PATIENCE = 1280, 800, 45
SHOT = re.compile(r"live-[0-9]{8}-[0-9]{6}\.png")


class Unusable(Exception):
    """Why a picture can't be used, in words for the owner."""


def kind(data):
    """What a picture is, read from its own bytes and never from its name: (its type, its width, its height). Raises Unusable for anything else."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR" and len(data) > 32:
        wide, high = struct.unpack(">II", data[16:24])
        found = "image/png"
    elif data[:3] == b"\xff\xd8\xff":
        found, at, wide, high = "image/jpeg", 2, 0, 0
        while at + 9 < len(data) and data[at] == 0xFF and not wide:
            mark = data[at + 1]
            if 0xC0 <= mark <= 0xCF and mark not in (0xC4, 0xC8, 0xCC):   # the frame's own header
                high, wide = struct.unpack(">HH", data[at + 5:at + 9])
            at += 1 if mark == 0xFF else 2 + struct.unpack(">H", data[at + 2:at + 4])[0]
    else:
        raise Unusable("it is no PNG and no JPEG")
    if not (0 < wide < 20_000 and 0 < high < 20_000):
        raise Unusable("its size can't be read")
    return found, wide, high


def place(home, app):
    return home.data / "pictures" / app


def taken(home, app):
    """The names of the pictures Nyx took of an application, the newest first."""
    folder = place(home, app)
    return sorted((one.name for one in folder.glob("live-*.png") if SHOT.fullmatch(one.name)), reverse=True) if folder.is_dir() else []


def found(home, application, name):
    """The bytes of the picture a job named. Raises Unusable."""
    if not isinstance(name, str) or not name.strip():
        raise Unusable("it has no name")
    if SHOT.fullmatch(name):
        try:
            return (place(home, application.config["name"]) / name).read_bytes()
        except OSError:
            raise Unusable(f"Nyx has none named {name}") from None
    parts = pathlib.PurePosixPath(name).parts
    if name.startswith("/") or ".." in parts or ".nyx" in parts or any(ord(one) < 32 for one in name):
        raise Unusable("its name is no path in the main branch")
    try:
        size = int(run.git(application.path, "cat-file", "-s", f"{application.ref}:{name}"))
        if size > MOST:
            raise Unusable(f"it is larger than {MOST // 1_000_000} MB")
        return subprocess.run(["git", "-C", str(application.path), "cat-file", "blob", f"{application.ref}:{name}"], check=True, capture_output=True, timeout=60).stdout
    except (subprocess.SubprocessError, OSError, ValueError):
        raise Unusable(f"the main branch has no file {name[:200]}") from None


def keep(home, application, content, connector):
    """A post's content with its picture read and kept: what a job named becomes {"name", "sha256", "type", "width", "height", "bytes", "shows"}. One without a picture
    comes back as it is. Raises Unusable."""
    if not content.get("picture"):
        return {name: value for name, value in content.items() if name not in ("picture", "shows")}
    shows = content.get("shows")
    if not isinstance(shows, str) or not shows.strip():
        raise Unusable("it does not say in words what it shows, for those who can't see it")
    if len(shows) > SAYS:
        raise Unusable(f"what it shows is said in more than {SAYS} characters")
    data = found(home, application, content["picture"])
    if len(data) > TAKE[connector]:
        raise Unusable(f"it is larger than the {TAKE[connector] // 1_000_000} MB that account takes")
    if connector in NO_LINK and content.get("link"):
        raise Unusable("a post with a picture there has no link of its own: the address goes into its text")
    type_, wide, high = kind(data)
    sha, folder = hashlib.sha256(data).hexdigest(), place(home, application.config["name"]) / "kept"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.iterdir():
        if old.stat().st_mtime < time.time() - KEPT:
            old.unlink(missing_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder, prefix=".", delete=False) as file:   # whole or not at all
        file.write(data)
    pathlib.Path(file.name).replace(folder / sha)
    return {**{name: value for name, value in content.items() if name != "shows"},
            "picture": {"name": content["picture"], "sha256": sha, "type": type_, "width": wide, "height": high, "bytes": len(data), "shows": " ".join(shows.split())}}


def shown(home, app, sha):
    """The kept picture with this digest, as (its bytes, its type); None where there is none, or where its bytes are no longer those."""
    if not re.fullmatch(r"[0-9a-f]{64}", sha or ""):
        return None
    try:
        data = (place(home, app) / "kept" / sha).read_bytes()
        return (data, kind(data)[0]) if hashlib.sha256(data).hexdigest() == sha else None
    except (OSError, Unusable):
        return None


def latest(home, app, name):
    """One Nyx took, by its name, as (its bytes, its type); None for any other."""
    try:
        data = (place(home, app) / name).read_bytes() if SHOT.fullmatch(name or "") else b""
        return data, kind(data)[0]
    except (OSError, Unusable):
        return None


TAKING = {}   # application -> "busy", or why the last one could not be taken: of this start of Nyx alone


def page_of(address, page):
    """The address of one page of what is live, as its owner typed it, such as `/#sample`; the live address itself for "". Raises Unusable for anything that is not there."""
    page = page.strip() if isinstance(page, str) else ""
    try:
        if not page or not address:
            return address
        whole = urllib.parse.urljoin(address, page)
        if len(page) > 500 or any(ord(one) <= 32 or ord(one) == 127 or one == "\\" for one in page) or urllib.parse.urlsplit(whole)[:2] != urllib.parse.urlsplit(address)[:2]:
            raise ValueError
    except ValueError:
        raise Unusable("that is no page of its live address") from None
    return whole


def press(home, app, address, who, go, page=""):
    """Its owner has a picture taken of the live page, or of the `page` of it that they name. It is taken beside. Returns service.answer's."""
    import service   # here, not at the top: it reads this module's neighbours
    if not who or who != service.owner(home):
        return service.answer(run.REFUSED, "only the owner of this computer has one taken")
    try:
        address = page_of(address, page)
    except Unusable as error:
        return service.answer(run.REFUSED, str(error))
    if TAKING.get(app) == "busy":
        return service.answer(run.REFUSED, "one is being taken")
    TAKING[app] = "busy"
    def work():
        why = "it ended on an error"
        try:
            take(home, app, address)
            why = ""
        except Unusable as error:
            why = str(error)
        finally:
            TAKING[app] = why
    try:
        go(work)
    except RuntimeError:
        TAKING[app] = "this computer can't start the work now"
    return service.answer(run.DONE, "a picture is being taken")


def of(item):
    """What an item holds of its picture, as `keep` wrote it; None for one without."""
    one = item["content"].get("picture") if isinstance(item["content"], dict) else None
    texts, numbers = ("name", "sha256", "type", "shows"), ("width", "height", "bytes")
    return one if isinstance(one, dict) and all(isinstance(one.get(name), str) for name in texts) and all(type(one.get(name)) is int for name in numbers) else None


def shown_at(home, config, name):
    """The address of the page that a picture Nyx took shows, behind a space; "" where it is not kept."""
    try:
        address = (place(home, config["name"]) / f"{name}.page").read_text(encoding="utf-8")
    except (OSError, ValueError):
        return ""
    return f" {address}" if address and address.isprintable() else ""


def offered(home, application, job):
    """What a job that posts is told of the pictures it may use; "" where its posts can't have one."""
    config = application.config
    if not any(config.get("outputs", {}).get(one, {}).get("connector") in TAKE for one in job["makes"]):
        return ""
    names = [f"{name}: Nyx's own picture of its live page{shown_at(home, config, name)}, taken on {name[5:9]}-{name[9:11]}-{name[11:13]}" for name in taken(home, config["name"])[:3]]
    try:
        files = [one for one in run.git(application.path, "-c", "core.quotePath=false", "ls-tree", "-r", "--name-only", application.ref).splitlines() if one.lower().endswith((".png", ".jpg", ".jpeg")) and not one.startswith(".nyx/")]
    except (subprocess.SubprocessError, OSError):
        files = []
    for name in files[:200]:
        if len(names) >= LISTED:
            break
        try:
            data = found(home, application, name)
            _, wide, high = kind(data)
        except (Unusable, struct.error):
            continue
        if wide >= LEAST:
            names.append(f"{name}: {wide} by {high}, {max(1, len(data) // 1000)} kB, in the main branch")
    if not names:
        return ""
    limits = "".join([f" At `{name}` it has at most {TAKE[table['connector']] // 1000} kB." for name, table in config["outputs"].items() if name in job["makes"] and TAKE.get(table["connector"], MOST) < MOST]
                     + [f" At `{name}` a post with a picture has no field `link`: put the address in its text." for name, table in config["outputs"].items() if name in job["makes"] and table["connector"] in NO_LINK])
    return ("\n\nPictures. A post may have one of these, where it shows what the words are about. Put its name, exactly as it stands before the colon, in the field `picture`, and in the field `shows` "
            "say in one sentence what can be seen on it, for those who can't see it. What Nyx's own picture shows is the page it names, as the application's files and the owner describe that page: where the owner asks for that page to be shown, use the picture. Say nothing of it that you were not told; where you can't tell what one shows, leave both fields out." + limits + "\n- " + "\n- ".join(names))


def take(home, app, address, browsers=None):
    """Take a picture of an application's live page with a browser of this computer, in a profile of its own that is thrown away. Returns its name. Raises Unusable."""
    import desktop   # here, not at the top: it reads the modules this one does
    path = next((one for one in (desktop.found_browsers() if browsers is None else browsers) if one), None)
    if path is None:
        raise Unusable("no browser of the Chrome family is on this computer")
    if not re.match(r"https?://[^\s/]+", address or ""):
        raise Unusable("no address is named where it can be seen")
    import monitor   # here, not at the top: it reads modules that read this one
    if wrong := monitor.ask(address)[0]:
        raise Unusable(f"the page does not answer as it should: {wrong}")
    folder = place(home, app)
    folder.mkdir(parents=True, exist_ok=True)
    profile = tempfile.mkdtemp(prefix="nyx-picture-")
    try:
        out = pathlib.Path(profile) / "page.png"
        browser = subprocess.Popen([path, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check", "--disable-background-networking", f"--user-data-dir={profile}/profile",
                        f"--window-size={WIDE},{HIGH}", "--virtual-time-budget=8000", f"--screenshot={out}", address], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            browser.wait(PATIENCE)
        finally:   # it starts programs of its own, and they end with it
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(browser.pid, signal.SIGKILL)
            browser.wait()
        data = out.read_bytes()
        kind(data)
    except subprocess.TimeoutExpired:
        raise Unusable(f"the browser took longer than {PATIENCE} seconds") from None
    except (OSError, struct.error):
        raise Unusable("the browser made no picture") from None
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    name = f"live-{time.strftime('%Y%m%d-%H%M%S')}.png"
    (folder / f"{name}.page").write_text(address, encoding="utf-8")   # first: a picture is never there without the page it shows
    (folder / name).write_bytes(data)
    for old in taken(home, app)[10:]:
        (folder / old).unlink(missing_ok=True)
        (folder / f"{old}.page").unlink(missing_ok=True)
    return name
