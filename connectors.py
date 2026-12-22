# SPDX-License-Identifier: AGPL-3.0-only
"""Connectors: how a job reads a source and how an approved effect is carried out. See docs/DESIGN.md, section 4.

Nyx's own, which need nothing but this computer:

  folder   a source: each file in a folder is one item
  file     an output: each effect is one line added to a file

An application's own, named ./connectors/<file> in its .nyx: one program, taken from the main branch and run
sealed, with the one key its table names and the network limited to the host of its location.

Every connector answers the same four requests: read, act, find, undo. Whatever a source returns counts
as a stranger's text. `act` leaves the action's id where `find` can see it, so an action sent twice
happens once. Any answer that doesn't fit counts as unknown.
"""
import dataclasses
import hashlib
import json
import pathlib
import tempfile
import urllib.parse

import keys
import nyx
import seal
import state

LOCAL = nyx.LOCAL


class NotReady(Exception):
    """A connector can't be used now, and nothing was started."""


@dataclasses.dataclass(frozen=True)
class Where:
    """What a connector works with, for one application."""
    home: object          # run.Home
    app: str
    files: dict           # the application's .nyx, from its main branch

    @property
    def base(self): return self.home.files(self.app)


def own(table): return table["connector"].startswith(nyx.OWN)


def not_ready(where, table):
    """Why this connector can't be used now, or "" when it can. Asked before anything is started."""
    if table["connector"] in LOCAL:
        return ""
    if not own(table):
        return f"connector {table['connector']!r} is not built"
    if not seal.available():
        return "this computer can't seal a program: bubblewrap is not installed"
    try:
        urllib.parse.urlsplit(table["location"]).port
    except ValueError:
        return f"the location of {table['connector']!r} is not an address"
    if "secret" in table and keys.get(where.home, where.app, table["secret"]) is None:
        return f"the key {table['secret']!r} is not on this computer: nyx key set {where.app} {table['secret']}"
    return ""


def place(base, table):
    """Where a local connector works: inside the folder Nyx keeps for this application, and nowhere else."""
    path = (base / table["location"]).resolve()
    if base.resolve() not in path.parents:
        raise ValueError(f"{table['location']!r} leaves the application's folder")
    return path


def call(where, table, request):
    """One request to an application's own connector, sealed. Returns its answer, which must be a JSON object."""
    reason = not_ready(where, table)
    if reason:
        raise NotReady(reason)
    name = table["connector"][len(nyx.OWN):]
    location = urllib.parse.urlsplit(table["location"])
    host = (location.hostname, location.port or 443) if location.scheme == "https" and location.hostname else None   # no address, no network
    with tempfile.TemporaryDirectory() as folder:
        (pathlib.Path(folder) / "connector").write_bytes(where.files[f"connectors/{name}"])
        (pathlib.Path(folder) / "connector").chmod(0o755)
        env = {"NYX_SECRET": keys.get(where.home, where.app, table["secret"])} if "secret" in table else {}
        command = ["python3", "connector"] if name.endswith(".py") else ["./connector"]
        answer = json.loads(seal.run(command, json.dumps({**request, "location": table["location"]}).encode(), folder, env=env, host=host))
    if not isinstance(answer, dict):
        raise ValueError("a connector answers with one JSON object")
    return answer


def read(where, source):
    """What a source holds: a list of {id, text}. The id changes when the text does; the cycle hands a job only ids it hasn't seen."""
    if source["connector"] == "folder":
        found, folder = [], place(where.base, source)
        for path in sorted(folder.glob("*")) if folder.is_dir() else []:
            if path.is_file():
                data = path.read_bytes()
                found.append({"id": f"{path.name}@{hashlib.sha256(data).hexdigest()[:12]}", "text": data.decode("utf-8", errors="replace")})
        return found
    items = call(where, source, {"do": "read", "since": None}).get("items")
    if not isinstance(items, list) or not all(isinstance(one, dict) and isinstance(one.get("id"), str) and isinstance(one.get("text"), str) for one in items):
        raise ValueError("a source answers with items, each with an id and a text")
    return [{"id": one["id"], "text": one["text"]} for one in items]


def act(where, output, id, content):
    """Carry out one approved effect: {"ref": where it is, "undo": what undoing it needs}. Raises when that can't be told."""
    if output["connector"] == "file":
        path = place(where.base, output)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"id": id, "content": content}, sort_keys=True, ensure_ascii=False) + "\n")
        return {"ref": f"{path}#{id}", "undo": {"id": id}}
    answer = call(where, output, {"do": "act", "id": id, "content": content})
    if answer.get("done") is not True or not isinstance(answer.get("ref"), str):
        raise ValueError("the connector didn't say it was done")
    return {"ref": answer["ref"], "undo": answer.get("undo")}


def find(where, output, id):
    """After a crash: the earlier result, state.ABSENT when it certainly didn't happen, None when that can't be told."""
    try:
        if output["connector"] == "file":
            path = place(where.base, output)
            lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
            return {"ref": f"{path}#{id}", "undo": {"id": id}} if any(json.loads(line).get("id") == id for line in lines) else state.ABSENT
        answer = call(where, output, {"do": "find", "id": id})
        if answer.get("found") is True and isinstance(answer.get("ref"), str):
            return {"ref": answer["ref"], "undo": answer.get("undo")}
        return state.ABSENT if answer.get("found") is False else None
    except Exception:
        return None


def undo(where, output, how):
    """Take one effect back. True only when the connector says it is gone."""
    if output["connector"] == "file":
        path = place(where.base, output)
        lines = path.read_text(encoding="utf-8").splitlines()
        kept = [line for line in lines if json.loads(line).get("id") != how["id"]]
        path.write_text("".join(line + "\n" for line in kept), encoding="utf-8")
        return len(kept) < len(lines)
    return call(where, output, {"do": "undo", "undo": how}).get("done") is True
