# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx's own connectors that need nothing but this computer. See docs/DESIGN.md, section 4.

  folder   a source: each file in a folder is one item
  file     an output: each effect is one line added to a file

Every connector answers the same four requests: read, act, find, undo. Whatever a source returns counts
as a stranger's text. `act` leaves the action's id where `find` can see it, so an action sent twice
happens once.
"""
import hashlib
import json
import pathlib

import state


BUILT = ("folder", "file")


def place(base, table):
    """Where a local connector works: inside the folder Nyx keeps for this application, and nowhere else."""
    path = (base / table["location"]).resolve()
    if base.resolve() not in path.parents:
        raise ValueError(f"{table['location']!r} leaves the application's folder")
    return path


def read(base, source):
    """What a source holds: a list of {id, text}. The id changes when the text does; the cycle hands a job only ids it hasn't seen."""
    if source["connector"] != "folder":
        raise NotImplementedError(f"connector {source['connector']!r} is not built yet")
    found, folder = [], place(base, source)
    for path in sorted(folder.glob("*")) if folder.is_dir() else []:
        if path.is_file():
            data = path.read_bytes()
            found.append({"id": f"{path.name}@{hashlib.sha256(data).hexdigest()[:12]}", "text": data.decode("utf-8", errors="replace")})
    return found


def act(base, output, id, content):
    """Carry out one approved effect and say where it is."""
    if output["connector"] != "file":
        raise NotImplementedError(f"connector {output['connector']!r} is not built yet")
    path = place(base, output)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"id": id, "content": content}, sort_keys=True, ensure_ascii=False) + "\n")
    return {"ref": f"{path}#{id}"}


def find(base, output, id):
    """After a crash: the earlier result, state.ABSENT when it certainly didn't happen, None when that can't be told."""
    if output["connector"] != "file":
        return None
    try:
        path = place(base, output)
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return {"ref": f"{path}#{id}"} if any(json.loads(line).get("id") == id for line in lines) else state.ABSENT
    except (OSError, ValueError):
        return None
