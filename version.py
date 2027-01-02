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
LONGEST = 4000   # characters that are shown of what is new; where there are more, the page says so


class Running(typing.NamedTuple):
    """What a copy of Nyx holds: its newest version or "", the time of that one or None, whether the copy is another commit than it, its commit or "", and why git could not tell its version or ""."""
    version: str
    at: float | None
    ahead: bool
    commit: str
    wrong: str = ""


def git(repo, *words):
    return ops.asked("git", "-C", HERE if repo is None else repo, *words, wait=300)


def number(tag):
    """The numbers of a version's tag, by which two are compared."""
    return tuple(map(int, ops.VERSION.fullmatch(tag)[1].split(".")))


def highest(repo, *which):
    """(the highest version among the tags that `git tag` names with these words or None, why git could not name them or "")."""
    code, tags, wrong = git(repo, "tag", *which)
    return max(filter(ops.VERSION.fullmatch, tags.split()), key=lambda tag: (number(tag), tag), default=None), "" if code == 0 else wrong


def newest(repo, *which):
    """The highest version alone, for who needs no reason where there is none."""
    return highest(repo, *which)[0]


def fetched(repo):
    """Ask where this copy was cloned from for its versions: "", or why that can't be done."""
    code, named, wrong = git(repo, "remote")
    remotes = named.split()
    if code == 0 and not remotes:
        return "this copy was cloned from nowhere (git remote names nothing), so a newer version can't be asked for"
    if code == 0:
        code, _, wrong = git(repo, "fetch", "--quiet", "--no-tags", "origin" if "origin" in remotes else remotes[0], "refs/tags/v*:refs/tags/v*")   # versions alone: another tag that moved is no reason to stay behind
    return f"the newest version can't be asked for: {unnamed(wrong)}" if code != 0 else ""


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
    code, commit, wrong = git(repo, "rev-parse", "HEAD")
    if code != 0:
        return Running("", None, False, "", unnamed(wrong))
    commit, (tag, wrong) = commit.strip(), highest(repo, "--merged", "HEAD")
    if wrong or not tag:
        return Running("", None, False, commit, unnamed(wrong))
    code, tagged, wrong = git(repo, "rev-parse", f"{tag}^{{commit}}")
    if code != 0:
        return Running("", None, False, commit, unnamed(wrong))
    at = git(repo, "for-each-ref", "--format=%(creatordate:unix)", f"refs/tags/{tag}")[1].strip()
    return Running(tag, int(at) if at.isdecimal() else None, tagged.strip() != commit, commit)


def newer(repo=None):
    """The newest version this copy knows of, where it is newer than what is here, with what its own tag says of it: (tag, words), or ("", "").
    Where git can't name the versions it is (None, why), and where it can't read that tag (tag, None): neither is the same as nothing."""
    (latest, wrong), (here, unread) = highest(repo), highest(repo, "--merged", "HEAD")
    if wrong or unread:
        return None, unnamed(wrong or unread)
    if not latest or here and number(latest) <= number(here):
        return "", ""
    code, said, _ = git(repo, "for-each-ref", "--format=%(objecttype)%0a%(contents:subject)%0a%0a%(contents:body)", f"refs/tags/{latest}")
    if code != 0:
        return latest, None
    kind, _, text = said.partition("\n")
    if kind != "tag":   # one without words of its own would give its commit's
        return latest, ""
    return latest, "".join(one for one in text if one == "\n" or one.isprintable()).strip()
