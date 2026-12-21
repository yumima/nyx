# SPDX-License-Identifier: AGPL-3.0-only
"""The guard: every write passes here first, and it refuses when unsure. See docs/DESIGN.md, sections 4 to 7.

    decision = guard.decide(action, config, situation)
    if not decision.allowed: record decision.reason, and do nothing

An action is a dict: app, job, kind (one of nyx.WRITES), id, and for a pull request its branch and the
paths it changes. `approved_by` names who said yes, `undoable` says whether its connector can undo it.
The situation is what only the running system knows: whether a stop is on, how many pull requests are
open, how many coding tasks ran today, and how far a job was demoted on this computer. Anything the
situation doesn't know is unknown, and unknown is refused, never taken as 0.

Nothing an application writes can loosen these rules: its settings may only add to what is guarded.
"""
import dataclasses
import fnmatch
import pathlib
import posixpath

import nyx

STOP_FILE = pathlib.Path("~/.config/nyx/STOP").expanduser()   # exists: everything stops
STOP_LABEL = "nyx:stop"
NEVER = {"merge", "approve", "release"}                       # no job may do these, whatever its settings
GUARDED = (".nyx/**", ".github/**", ".gitlab-ci.yml", "**/.git/**")   # always refused in a pull request
TESTS = ("**/test/**", "**/tests/**", "**/__tests__/**", "**/test_*", "**/*_test.*", "**/*.test.*", "**/*.spec.*", "**/*Test.java", "**/*Tests.java")
LIMITS = {"open_pull_requests": 2, "coding_tasks_a_day": 5}
RANK = ["shadow", "draft", "approve", "auto"]                 # from least to most freedom
PROPOSALS = {"queue", "report", "pull-request", "content-draft"}   # things the authority looks at before anyone else does
PUBLIC = {"reply", "post"}                                    # reach customers or the public: never auto


@dataclasses.dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str
    to_authority: bool = False   # allowed, but labelled for the authority and never counted as a success


def refuse(reason): return Decision(False, reason)


def stop_reason(app=None, stop_file=None, stop_issues=None):
    """Why everything, or this application, must stop now; None when nothing stops it.

    stop_issues is a function that returns the open issues labelled nyx:stop by the authority. When it
    can't be asked, or fails, the answer is "stop": a stop that can't be checked is a stop."""
    stop_file = STOP_FILE if stop_file is None else stop_file
    try:
        if stop_file.exists():
            return f"{stop_file} exists"
    except OSError as error:
        return f"can't check {stop_file}: {error}"
    if app is None:
        return None
    if stop_issues is None:
        return f"can't check {app} for {STOP_LABEL}"
    try:
        issues = stop_issues(app)
    except Exception as error:   # any failure to look is a stop
        return f"can't check {app} for {STOP_LABEL}: {error!r}"
    return f"{app} has an open {STOP_LABEL} issue" if issues else None


def clean(path):
    """A changed path, normalised; None when it tries to leave the repository or hide what it is."""
    if not isinstance(path, str) or not path or "\\" in path or "\x00" in path or path.startswith("/"):
        return None
    path = posixpath.normpath(path)
    return None if path == ".." or path.startswith("../") else path


def matches(path, patterns):
    """Glob match where ** may also stand for nothing, case ignored: guarding too much is safe, too little isn't."""
    path = path.lower()
    for pattern in patterns:
        pattern = pattern.lower()
        if fnmatch.fnmatchcase(path, pattern) or (pattern.startswith("**/") and fnmatch.fnmatchcase(path, pattern[3:])):
            return True
    return False


def decide(action, config, situation):
    """May this action happen now? The first rule that refuses decides."""
    kind, name = action.get("kind"), action.get("job")
    if situation.get("stop", "unknown") is not None:
        return refuse(f"stopped: {situation.get('stop', 'unknown whether a stop is on')}")
    if kind in NEVER or kind not in nyx.WRITES:
        return refuse(f"no job may {kind!r}")
    if not action.get("id"):
        return refuse("an action needs an id, so a second attempt does nothing")
    job = config.get("jobs", {}).get(name)
    if not isinstance(job, dict) or job.get("enabled") is not True:
        return refuse(f"job {name!r} is not enabled")
    if kind not in job.get("writes", []):
        return refuse(f"job {name!r} doesn't list {kind!r} in its writes")
    mode = job.get("mode")
    if mode not in RANK:
        return refuse(f"job {name!r} has an unknown mode")
    demoted = situation.get("demoted", {})
    if not isinstance(demoted, dict):
        return refuse("this computer's record of demotions is unreadable")
    if name in demoted:
        if demoted[name] not in RANK:
            return refuse(f"job {name!r} was demoted to an unknown mode")
        if RANK.index(demoted[name]) < RANK.index(mode):
            mode = demoted[name]   # this computer's record wins when it is stricter, never when it is looser
    authority = config.get("authority")
    authority = [a for a in authority if isinstance(a, str) and a] if isinstance(authority, list) else []
    approved = action.get("approved_by") in authority

    if mode == "shadow" and kind != "report":
        return refuse(f"job {name!r} is in shadow: it records what it would do, and does nothing")
    if mode == "draft" and kind not in PROPOSALS:
        return refuse(f"job {name!r} drafts: {kind!r} goes to the authority as a draft")
    if mode == "approve" and kind not in ("report",) and not approved:
        return refuse(f"job {name!r} waits for a yes from the authority")
    if mode == "auto" and not approved:
        if nyx.risks(job, config) == {"U", "P", "C"}:
            return refuse("the rule of two: strangers' text, private data and a visible change need the authority's yes")
        if kind in PUBLIC:
            return refuse(f"{kind!r} reaches customers or the public, so it is never sent alone")
        if action.get("undoable") is not True:
            return refuse(f"{kind!r} can't be undone, so it is never done alone")

    if kind == "pull-request":
        return pull_request(action, config, situation)
    return Decision(True, "allowed")


def pull_request(action, config, situation):
    if not str(action.get("branch", "")).startswith("nyx/"):
        return refuse("Nyx pushes only to nyx/* branches")
    paths = action.get("paths")
    if not isinstance(paths, list) or not paths:
        return refuse("a pull request must say which paths it changes")
    cleaned = [clean(p) for p in paths]
    if None in cleaned:
        return refuse("a changed path leaves the repository or hides what it is")
    review = config.get("review", {})
    refused = [p for p in cleaned if matches(p, GUARDED + tuple(review.get("refused_paths", [])))]
    if refused:
        return refuse(f"changes guarded paths: {', '.join(refused)}")
    for limit, most in LIMITS.items():
        count = situation.get(limit)
        if not isinstance(count, int) or isinstance(count, bool):
            return refuse(f"{limit.replace('_', ' ')} is unknown")
        if count >= most:
            return refuse(f"{limit.replace('_', ' ')}: {count} of {most}")
    flagged = [p for p in cleaned if matches(p, TESTS + tuple(review.get("owner_paths", [])))]
    if flagged:
        return Decision(True, f"for the authority: changes tests or owner paths: {', '.join(flagged)}", to_authority=True)
    return Decision(True, "allowed")
