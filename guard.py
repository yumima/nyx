# SPDX-License-Identifier: AGPL-3.0-only
"""The guard: every write passes here first, and it refuses when unsure. See docs/DESIGN.md, sections 4, 7 and 8.

    decision = guard.decide(action, config, situation)
    if not decision.allowed: record decision.reason, and do nothing

An action is a dict: app, job, kind, id, and for a pull request its branch and the paths it changes.
The caller takes those paths from git, never from the stage that wrote the change. `approved_by` names
the person who said yes to the item this action belongs to.
The situation is what only the running system knows: whether a stop is on, how many pull requests are
open, how many coding tasks ran today, how often each output was used today, what each engine has cost
this month, and how far a job was demoted on this computer. `approved_by` comes from state.approved_by,
which gives a name only for the exact content that person saw. Anything the
situation doesn't know is unknown, and unknown is refused, never taken as 0.

The guard knows no job. It knows three kinds of action, and each mode adds one, so a demotion can only
take freedom away:
  inside    stays with Nyx and the people it answers to (item, report, draft)    from draft; a report from shadow
  proposal  waits for the authority, outside Nyx (issue, pull-request)           from draft
  effect    takes effect when done (any output the application declares)         from approve, each with a yes
A yes is also needed for a proposal of a job that reads strangers' text: what a stranger wrote never
causes a change others can see until a person has confirmed it.

Nothing an application writes can loosen these rules: its settings may only add to what is guarded.
"""
import dataclasses
import fnmatch
import pathlib
import posixpath

import nyx

STOP_FILE = pathlib.Path("~/.config/nyx/STOP").expanduser()   # exists: everything stops
STOP_LABEL = "nyx:stop"
GUARDED = (".nyx/**", ".github/**", ".gitlab-ci.yml", "**/.git/**", ".gitmodules", "**/.gitattributes")   # always refused in a pull request
TESTS = ("**/test/**", "**/tests/**", "**/__tests__/**", "**/test_*", "**/*_test.*", "**/*.test.*", "**/*.spec.*", "**/*Test.java", "**/*Tests.java")
DEPENDENCIES = ("**/package.json", "**/requirements*.txt", "**/pyproject.toml", "**/pom.xml", "**/build.gradle*", "**/go.mod", "**/Cargo.toml", "**/Gemfile", "**/*.lock", "**/*-lock.*", "**/go.sum")
LIMITS = {"open_pull_requests": 2, "coding_tasks_a_day": 5}   # pull requests per application; coding tasks on this computer
# An effect has its own limit: each output's max_a_day, never above nyx.EFFECTS_A_DAY.
RANK = list(nyx.MODES)                                       # from least to most freedom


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
    outputs = config.get("outputs")
    effects = set(outputs) if isinstance(outputs, dict) else set()
    if not isinstance(kind, str) or kind in nyx.NEVER or kind not in {*nyx.INSIDE, *nyx.PROPOSALS, *effects}:
        return refuse(f"no job may {kind!r}")
    if not action.get("id"):
        return refuse("an action needs an id, so a second attempt does nothing")
    job = config.get("jobs", {}).get(name)
    if not isinstance(job, dict) or job.get("enabled") is not True:
        return refuse(f"job {name!r} is not enabled")
    makes = job.get("makes")
    if not isinstance(makes, list) or kind not in makes:
        return refuse(f"job {name!r} doesn't list {kind!r} in what it makes")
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
    people = authority.get("people") if isinstance(authority, dict) else None
    approved = action.get("approved_by") in [who for who in people if isinstance(who, str) and who] if isinstance(people, list) else False

    if mode == "shadow" and kind != "report":
        return refuse(f"job {name!r} is in shadow: it records what it would do, and does nothing")
    if kind in effects:
        if mode == "draft":
            return refuse(f"job {name!r} drafts: {kind!r} goes to the authority as a draft")
        if not approved:   # nothing that takes effect outside is done without a person
            return refuse(f"{kind!r} takes effect outside Nyx: it waits for a yes from a person in the authority")
        most, today = whole(outputs[kind].get("max_a_day") if isinstance(outputs[kind], dict) else None), situation.get("effects_today")
        done = whole(today.get(kind)) if isinstance(today, dict) else None
        if most is None or done is None:
            return refuse(f"how often {kind!r} was used today, or may be, is unknown")
        if done >= min(most, nyx.EFFECTS_A_DAY):
            return refuse(f"{kind!r}: {done} of {min(most, nyx.EFFECTS_A_DAY)} today")
    elif kind in nyx.PROPOSALS and not approved and "U" in nyx.risks(job, config):
        return refuse("strangers' text never causes a visible change until the authority has confirmed the item")

    if kind == "pull-request":
        return pull_request(action, config, situation)
    return Decision(True, "allowed")


def whole(value):
    """A count, or None when it isn't one. True is not 1."""
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def engine(name, job, config, host, situation):
    """May this engine do this job's work? Asked before the engine is started.

    A local engine may read anything. An engine that runs outside this computer gets a job's reading only
    when the application said that data may leave, and only within the owner's monthly cap for it.
    Whatever isn't known to be local counts as outside.
    """
    engines = host.get("engines") if isinstance(host, dict) else None
    chosen = engines.get(name) if isinstance(engines, dict) and isinstance(name, str) else None
    if not isinstance(chosen, dict) or chosen.get("kind") not in nyx.ENGINE_KINDS:
        return refuse(f"engine {name!r} is not set up on this computer")
    allowed = config.get("engines")
    if allowed is not None:   # the application narrows the owner's choice
        names = allowed.get(chosen["kind"]) if isinstance(allowed, dict) else None
        if not isinstance(names, list) or name not in names:
            return refuse(f"the application doesn't allow engine {name!r}")
    if chosen.get("runs") == "local":
        return Decision(True, "allowed")
    reads, data = job.get("reads") if isinstance(job, dict) else None, config.get("data")
    data = data if isinstance(data, dict) else {}
    if not isinstance(reads, list):
        return refuse("what the job reads is unknown, so nothing may leave this computer")
    for source in reads:
        if source == "code" and config.get("visibility") == "public":
            continue
        if data.get("code_may_leave" if source == "code" else "business_data_may_leave") is not True:
            return refuse(f"engine {name!r} runs outside this computer, and the application doesn't let {'its code' if source == 'code' else 'its business data'} leave")
    cap, spent = whole(chosen.get("monthly_cap", 0)), situation.get("spent_this_month")
    spent = spent.get(name) if isinstance(spent, dict) else None
    if cap is None or not isinstance(spent, (int, float)) or isinstance(spent, bool):
        return refuse(f"what engine {name!r} has cost this month is unknown")   # an unknown cost is not 0
    if spent >= cap:
        return refuse(f"engine {name!r}: {spent} of {cap} spent this month")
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
    paths = config.get("paths")
    if not isinstance(paths, dict) or not all(isinstance(paths.get(k), list) for k in ("refused", "to_authority")):
        return refuse("the application's guarded paths are unreadable")
    refused = [p for p in cleaned if matches(p, GUARDED + tuple(paths["refused"]))]
    if refused:
        return refuse(f"changes guarded paths: {', '.join(refused)}")
    for limit, most in LIMITS.items():
        count = whole(situation.get(limit))
        if count is None:
            return refuse(f"{limit.replace('_', ' ')} is unknown")
        if count >= most:
            return refuse(f"{limit.replace('_', ' ')}: {count} of {most}")
    flagged = [p for p in cleaned if matches(p, TESTS + DEPENDENCIES + tuple(paths["to_authority"]))]
    if flagged:
        return Decision(True, f"for the authority: changes tests, dependencies or marked paths: {', '.join(flagged)}", to_authority=True)
    return Decision(True, "allowed")
