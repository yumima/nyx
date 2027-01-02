# SPDX-License-Identifier: AGPL-3.0-only
"""Which version of Nyx is here, and whether a newer one is known. Only `look` and `fetched` ask a network, and nothing here installs anything."""
import json
import pathlib
import re
import time
import typing

import ops

HERE = pathlib.Path(__file__).resolve().parent
LOOKED = "looked.json"   # when a newer version was last looked for, and why it could not be asked for
LONGEST = 4000   # characters that are shown of what is new


class Running(typing.NamedTuple):
    """What a copy of Nyx holds: its newest version or "", the time of that one or None, whether the copy is another commit than it, and its commit or ""."""
    version: str
    at: float | None
    ahead: bool
    commit: str


def git(repo, *words):
    return ops.asked("git", "-C", HERE if repo is None else repo, *words, wait=300)


def number(tag):
    """The numbers of a version's tag, by which two are compared."""
    return tuple(map(int, ops.VERSION.fullmatch(tag)[1].split(".")))


def newest(repo, *which):
    """The highest version among the tags that `git tag` names with these words, or None."""
    return max(filter(ops.VERSION.fullmatch, git(repo, "tag", *which)[1].split()), key=lambda tag: (number(tag), tag), default=None)


def fetched(repo):
    """Ask where this copy was cloned from for its versions: "", or why that can't be done."""
    remotes = git(repo, "remote")[1].split()
    if not remotes:
        return "this copy was cloned from nowhere (git remote names nothing), so a newer version can't be asked for"
    code, _, wrong = git(repo, "fetch", "--quiet", "--no-tags", "origin" if "origin" in remotes else remotes[0], "refs/tags/v*:refs/tags/v*")   # versions alone: another tag that moved is no reason to stay behind
    return f"the newest version can't be asked for: {wrong}" if code != 0 else ""


def unnamed(failed):
    """A reason without the name and password that an address in it may hold."""
    return re.sub(r"//[^/@\s]+@", "//", failed)


def noted(home, failed):
    """Keep that a newer version was looked for just now, and why it could not be asked for. Written beside and then put in place, so that it is always whole. False where it can't be."""
    try:
        home.data.mkdir(parents=True, exist_ok=True)
        new = home.data / f".{LOOKED}.new"
        new.write_text(json.dumps({"at": time.time(), "failed": unnamed(failed)}), encoding="utf-8")
        new.replace(home.data / LOOKED)
    except OSError:
        return False
    return True


def kept(home):
    """What `noted` kept last: None where nothing was, {"unread": True} where it can't be read."""
    try:
        note = json.loads((home.data / LOOKED).read_text(encoding="utf-8"))
        if type(note["at"]) in (int, float) and note["at"] > 0 and isinstance(note["failed"], str):
            time.localtime(note["at"])   # refuses a number that is no time
            return note
    except FileNotFoundError:
        return None
    except (OSError, ValueError, LookupError, TypeError, OverflowError):
        pass
    return {"unread": True}


def look(home, repo=None):
    """Ask for the newest version and keep when that was: (why it could not be asked for or "", whether it was kept)."""
    failed = fetched(repo)
    return failed, noted(home, failed)


def running(repo=None):
    """What this copy holds, as git tells it. No network is asked."""
    commit, tag = git(repo, "rev-parse", "HEAD"), newest(repo, "--merged", "HEAD")
    commit = commit[1].strip() if commit[0] == 0 else ""
    tagged = git(repo, "rev-parse", f"{tag}^{{commit}}")[1].strip() if commit and tag else ""
    if not tagged:
        return Running("", None, False, commit)
    at = git(repo, "for-each-ref", "--format=%(creatordate:unix)", f"refs/tags/{tag}")[1].strip()
    return Running(tag, int(at) if at.isdecimal() else None, tagged != commit, commit)


def newer(repo=None):
    """The newest version this copy knows of, where it is newer than what is here, with what its own tag says of it: (tag, words), or ("", "")."""
    latest, here = newest(repo), newest(repo, "--merged", "HEAD")
    if not latest or here and number(latest) <= number(here):
        return "", ""
    kind, _, text = git(repo, "for-each-ref", "--format=%(objecttype)%0a%(contents:subject)%0a%0a%(contents:body)", f"refs/tags/{latest}")[1].partition("\n")
    if kind != "tag":   # one without words of its own would give its commit's
        return latest, ""
    return latest, "".join(one for one in text if one == "\n" or one.isprintable()).strip()[:LONGEST]
