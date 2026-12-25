# SPDX-License-Identifier: AGPL-3.0-only
"""The ledger: one line per stage and per action, only ever added to. See docs/DESIGN.md, section 3.

    head = ledger.append(path, {"app": "shop", "job": "feedback", "stage": "guard", "decision": "refused", "reason": "..."})
    problems = ledger.verify(path, head)      # [] when nothing was edited, deleted or cut off

Each line carries the hash of the line before it, so a changed or missing line breaks the chain.
A cut-off tail still makes a valid chain, and so does a ledger rewritten from some line on and chained
again. So the newest hash (the head) is sent outside with every heartbeat, and `verify` takes every head
reported so far: each must still be a line of the chain.

An entry is flat and short: names, numbers and references (an id, a path, a hash), never a text. An
entry in which a key or an address is recognised is refused too, but that check is a net, not the rule.
"""
import fcntl
import hashlib
import json
import os
import time

import nyx

START = "0" * 64   # what the first line names as the line before it
LONGEST = 200      # characters in one value: room for a reason or a path, not for a message
CUT = "the ledger's last line is incomplete; nyx ledger repair moves it aside"


class Broken(ValueError):
    """The ledger is not whole, so what was asked is not done."""


class Incomplete(Broken):
    """The ledger ends in a line that was not written whole. Nothing is added after such a line until it is repaired."""


def ready(path):
    """Raises Incomplete when nothing can be added to the ledger: asked before something is changed that is to be recorded."""
    try:
        with open(path, "rb") as handle:
            fcntl.flock(handle, fcntl.LOCK_SH)   # a line another program is writing just now is not a cut one
            if handle.seek(0, os.SEEK_END):
                handle.seek(-1, os.SEEK_END)
                if handle.read(1) != b"\n":
                    raise Incomplete(CUT)
    except FileNotFoundError:
        pass


def digest(line):
    return hashlib.sha256(line).hexdigest()


def last_line(handle):
    """The last complete line of an open file, or None when it is empty."""
    handle.seek(0, os.SEEK_END)
    end = handle.tell()
    if end == 0:
        return None
    start = max(0, end - 65536)
    while True:
        handle.seek(start)
        lines = handle.read(end - start).split(b"\n")
        if len(lines) > 2 or start == 0:   # a full last line is in view (the file ends with a newline)
            return lines[-2] if len(lines) > 1 else lines[0]
        start = max(0, start - 65536)


def append(path, entry):
    """Add one line and return its hash, the new head. Refuses an entry that holds a key or an address."""
    fit(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        return added(handle, entry)


def fit(entry):
    """Raises ValueError for an entry the ledger doesn't take."""
    if not isinstance(entry, dict) or "prev" in entry or "ts" in entry:
        raise ValueError("an entry is a dict, and the ledger sets its ts and prev")
    for field, value in entry.items():
        if not isinstance(value, (str, int, float, bool, type(None))) or (isinstance(value, str) and len(value) > LONGEST):
            raise ValueError(f"refused: {field!r} must be a number or a text of at most {LONGEST} characters; record a reference instead")
    text = json.dumps(entry, sort_keys=True, ensure_ascii=False)
    found = [what for what, pattern in nyx.SECRETS.items() if pattern.search(text)]
    if found:
        raise ValueError(f"refused: the entry holds {' and '.join(found)}; record a reference instead")


def added(handle, entry):
    """Add a fit entry to the ledger, opened to be added to and locked by who calls; the new head."""
    last = last_line(handle)
    if last is not None and handle.seek(-1, os.SEEK_END) and handle.read(1) != b"\n":
        raise Incomplete(CUT)
    line = json.dumps({**entry, "ts": round(time.time(), 3), "prev": digest(last) if last is not None else START},
                      sort_keys=True, ensure_ascii=False).encode()
    # Written past the handle's own buffer, which would otherwise be written again when the handle closes.
    size, left = os.fstat(handle.fileno()).st_size, line + b"\n"
    try:
        while left:
            left = left[os.write(handle.fileno(), left):]
        os.fsync(handle.fileno())
    except BaseException:   # a full disk: the line is whole in the ledger, or nothing of it is
        os.ftruncate(handle.fileno(), size)
        raise
    return digest(line)


def repair(path):
    """Make a ledger whose last line was cut, by a power loss for instance, one that can be added to again, and record that.
    Only an incomplete last line is moved, into a file beside the ledger; no whole line is touched. A repair that can't be
    recorded is taken back. Returns in words what was done."""
    aside = path.with_name(path.name + ".cut")
    try:
        open(path, "rb").close()   # never made here
        handle = open(path, "a+b")
    except FileNotFoundError:
        return "there is no ledger; nothing was changed"
    with handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        handle.seek(0)
        data = handle.read()
        start = data.rfind(b"\n") + 1
        last = data[start:]
        if not last:
            return "the ledger's last line is whole; nothing was changed"
        try:
            entry = json.loads(last.decode("utf-8"))
        except ValueError:
            entry = None
        whole = isinstance(entry, dict) and entry.get("prev") == (digest(data[:start].split(b"\n")[-2]) if start else START)
        if not whole:
            with open(aside, "ab") as kept:   # kept safely before it is taken out of the ledger
                kept.write(last + b"\n")
                kept.flush()
                os.fsync(kept.fileno())
        try:
            if whole:
                os.write(handle.fileno(), b"\n")
            else:
                os.ftruncate(handle.fileno(), start)
            added(handle, {"stage": "ledger", "result": "repaired", "bytes": 0 if whole else len(last),
                           "reason": "the last line lacked only its end" if whole else f"an incomplete last line was moved to {aside.name}"})
        except BaseException:   # as it was, so the next repair does it and says so
            os.ftruncate(handle.fileno(), start)
            os.write(handle.fileno(), last)
            raise
    return "the last line was whole and lacked only its end, which was added" if whole else f"an incomplete last line of {len(last)} bytes was moved to {aside}"


def whole(path):
    """What the ledger holds, read while nothing is added to it; b"" when there is none."""
    try:
        with open(path, "rb") as handle:
            fcntl.flock(handle, fcntl.LOCK_SH)
            return handle.read()
    except FileNotFoundError:
        return b""


def head(path):
    """The hash of the newest line, to send outside; START for an empty or missing ledger."""
    try:
        with open(path, "rb") as handle:
            last = last_line(handle)
    except FileNotFoundError:
        return START
    return digest(last) if last is not None else START


def verify(path, reported=()):
    """What is wrong with the ledger; empty when the chain holds and every head reported outside is still a line of it."""
    reported = [reported] if isinstance(reported, str) else list(reported)
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        data = b""
    found, prev, seen = [], START, {START}
    if data and not data.endswith(b"\n"):
        found.append(CUT)
    for number, line in enumerate(data.split(b"\n")[:-1] if data.endswith(b"\n") else data.split(b"\n") if data else [], 1):
        try:
            entry = json.loads(line)
            named = entry.get("prev") if isinstance(entry, dict) else None
        except ValueError:
            named = None
        if named != prev:
            found.append(f"line {number} doesn't follow the line before it: edited, deleted or inserted")
        prev = digest(line)
        seen.add(prev)
    if any(one not in seen for one in reported):
        found.append("a line reported outside is no longer in the ledger: lines were cut off or changed")
    return found
