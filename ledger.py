# SPDX-License-Identifier: AGPL-3.0-only
"""The ledger: one line per stage and per action, only ever added to. See docs/DESIGN.md, section 3.

    head = ledger.append(path, {"app": "shop", "job": "feedback", "stage": "guard", "decision": "refused", "reason": "..."})
    problems = ledger.verify(path, head)      # [] when nothing was edited, deleted or cut off

Each line carries the hash of the line before it, so a changed or missing line breaks the chain.
A cut-off tail still makes a valid chain, so the newest hash (the head) is also sent outside with every
heartbeat, and `verify` compares against it.

A line never holds a key or an address, and so never a customer's contact: such an entry is refused.
Inputs are recorded by reference (an id, a path, a hash), never by their text.
"""
import fcntl
import hashlib
import json
import os
import time

import nyx

START = "0" * 64   # what the first line names as the line before it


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
    if not isinstance(entry, dict) or "prev" in entry or "ts" in entry:
        raise ValueError("an entry is a dict, and the ledger sets its ts and prev")
    text = json.dumps(entry, sort_keys=True, ensure_ascii=False)
    found = [what for what, pattern in nyx.SECRETS.items() if pattern.search(text)]
    if found:
        raise ValueError(f"refused: the entry holds {' and '.join(found)}; record a reference instead")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        last = last_line(handle)
        if last is not None and handle.seek(-1, os.SEEK_END) and handle.read(1) != b"\n":
            raise ValueError("refused: the ledger's last line is incomplete; run verify, and repair it by hand")
        line = json.dumps({**entry, "ts": round(time.time(), 3), "prev": digest(last) if last is not None else START},
                          sort_keys=True, ensure_ascii=False).encode()
        handle.write(line + b"\n")
        handle.flush()
        os.fsync(handle.fileno())
    return digest(line)


def head(path):
    """The hash of the newest line, to send outside; START for an empty or missing ledger."""
    try:
        with open(path, "rb") as handle:
            last = last_line(handle)
    except FileNotFoundError:
        return START
    return digest(last) if last is not None else START


def verify(path, expected_head=None):
    """What is wrong with the ledger; empty when the chain holds and, if given, the head matches."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        data = b""
    found, prev = [], START
    if data and not data.endswith(b"\n"):
        found.append("the last line is incomplete")
    for number, line in enumerate(data.split(b"\n")[:-1] if data.endswith(b"\n") else data.split(b"\n"), 1):
        try:
            entry = json.loads(line)
            named = entry.get("prev") if isinstance(entry, dict) else None
        except ValueError:
            named = None
        if named != prev:
            found.append(f"line {number} doesn't follow the line before it: edited, deleted or inserted")
        prev = digest(line)
    if expected_head is not None and prev != expected_head:
        found.append("the newest line is not the one last reported outside: lines were cut off or changed")
    return found
