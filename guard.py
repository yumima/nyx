# SPDX-License-Identifier: AGPL-3.0-only
"""The guard: every write passes here first, and it refuses when unsure. See docs/DESIGN.md, sections 4, 7 and 8.

    decision = guard.decide(action, config, situation)
    if not decision.allowed: record decision.reason, and do nothing

An action is a dict: app, job, kind, id, and for a pull request its repository, its branch and the paths
it changes. The caller takes those paths from git with changed_paths, never from the stage that wrote the change.
The situation is what only the running system knows: whether a stop is on, how many pull requests are
open, how many coding tasks ran today, how often each output was used today, what each engine has cost
this month, how far a job was demoted on this computer, who said yes (`approved_by`, from
state.approved_by, which gives names only for the exact content they saw) and what the item was made
from (`marks`). None of these is taken from the action, which a stage wrote. Anything the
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
import math
import re
import subprocess
import pathlib
import posixpath

import nyx

STOP_FILE = pathlib.Path("~/.config/nyx/STOP").expanduser()   # exists: everything stops
STOP_LABEL = "nyx:stop"
# Always refused in a pull request: Nyx's own settings, every CI system, who must review, hooks, and the
# files that instruct other agents. A change to any of them changes who checks the next change.
GUARDED = (".nyx/**", ".github/**", ".gitlab-ci.yml", ".circleci/**", ".buildkite/**", "**/Jenkinsfile", "**/bitrise.yml",
           "**/azure-pipelines*.yml", "**/.travis.yml", "**/CODEOWNERS", ".husky/**", ".githooks/**", "**/.pre-commit-config.yaml",
           "**/AGENTS.md", "**/CLAUDE.md", "**/GEMINI.md", "**/.claude/**", "**/.cursor/**", "**/.cursorrules",
           "**/.git/**", ".gitmodules", "**/.gitattributes")
# Allowed, but marked for the authority: what decides how the code is built and tested.
BUILD = ("**/Makefile", "**/conftest.py", "**/pytest.ini", "**/tox.ini", "**/setup.cfg", "**/jest.config.*", "**/vitest.config.*",
         "**/playwright.config.*", "**/karma.conf.*", "**/Dockerfile*", "**/docker-compose*", "**/fastlane/**", "**/Podfile",
         "**/pubspec.yaml", "**/*.xcodeproj/**", "**/AndroidManifest.xml", "**/Info.plist")
BRANCH = re.compile(r"nyx/[a-z0-9][a-z0-9._-]*")
TESTS = ("**/test/**", "**/tests/**", "**/__tests__/**", "**/test_*", "**/*_test.*", "**/*.test.*", "**/*.spec.*", "**/*Test.java", "**/*Tests.java")
DEPENDENCIES = ("**/package.json", "**/requirements*.txt", "**/pyproject.toml", "**/pom.xml", "**/build.gradle*", "**/go.mod", "**/Cargo.toml", "**/Gemfile", "**/*.lock", "**/*-lock.*", "**/go.sum")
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
        for one in (pattern, pattern[3:]) if pattern.startswith("**/") else (pattern,):
            if fnmatch.fnmatchcase(path, one) or (one.endswith("/**") and fnmatch.fnmatchcase(path, one[:-3])):   # the folder itself, too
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
    demoted = situation.get("demoted")
    if not isinstance(demoted, dict):
        return refuse("this computer's record of demotions is unreadable")
    if name in demoted:
        if demoted[name] not in RANK:
            return refuse(f"job {name!r} was demoted to an unknown mode")
        if RANK.index(demoted[name]) < RANK.index(mode):
            mode = demoted[name]   # this computer's record wins when it is stricter, never when it is looser
    authority = config.get("authority")
    people = authority.get("people") if isinstance(authority, dict) else None
    # Who said yes comes from this computer's own record (state.approved_by), never from the action a stage handed over.
    said, people = situation.get("approved_by"), people if isinstance(people, list) else []
    yeses = {who for who in said if isinstance(who, str) and who and who in people} if isinstance(said, list) else set()
    approved = bool(yeses)
    # What the item this action belongs to was made from. A coder that reads only code still carries a stranger's
    # text when the item it works on began as one. Unknown counts as both.
    marks = situation.get("marks")
    marks = set(marks) if isinstance(marks, (list, tuple, set, frozenset)) and set(marks) <= {"U", "P"} else {"U", "P"}

    if mode == "shadow" and kind != "report":
        return refuse(f"job {name!r} is in shadow: it records what it would do, and does nothing")
    if kind in effects:
        if mode == "draft":
            return refuse(f"job {name!r} drafts: {kind!r} goes to the authority as a draft")
        need = outputs[kind].get("approvals", 1) if isinstance(outputs[kind], dict) else None
        if need not in (1, 2) or isinstance(need, bool):
            return refuse(f"how many people must say yes to {kind!r} is unreadable")
        if len(yeses) < need:   # nothing that takes effect outside is done without a person
            return refuse(f"{kind!r} takes effect outside Nyx: it waits for a yes from {'a person' if need == 1 else 'two people'} in the authority")
        most, today = whole(outputs[kind].get("max_a_day") if isinstance(outputs[kind], dict) else None), situation.get("effects_today")
        done = whole(today.get(kind)) if isinstance(today, dict) else None
        if most is None or done is None:
            return refuse(f"how often {kind!r} was used today, or may be, is unknown")
        if done >= min(most, nyx.EFFECTS_A_DAY):
            return refuse(f"{kind!r}: {done} of {min(most, nyx.EFFECTS_A_DAY)} today")
    elif kind in nyx.PROPOSALS and not approved and "U" in nyx.risks(job, config) | marks:
        return refuse("strangers' text never causes a visible change until the authority has confirmed the item")
    if kind == "issue":
        refusal = over("issues_a_day", config, situation)
        if refusal:
            return refusal

    if kind == "pull-request":
        return pull_request(action, config, situation)
    return Decision(True, "allowed")


def over(limit, config, situation):
    """A refusal when a limit is reached or its count is unknown. An application's own limit counts only when it is lower."""
    most, limits = nyx.LIMITS[limit], config.get("limits")
    own = whole(limits.get(limit)) if isinstance(limits, dict) and limit in limits else None
    if isinstance(limits, dict) and limit in limits and own is None:
        return refuse(f"the application's limit for {limit.replace('_', ' ')} is unreadable")
    most = min(most, own) if own is not None else most
    count = whole(situation.get(limit))
    if count is None:
        return refuse(f"{limit.replace('_', ' ')} is unknown")
    return refuse(f"{limit.replace('_', ' ')}: {count} of {most}") if count >= most else None


def changed_paths(repo, base, head):
    """The paths a change touches, read with git. A rename shows as both its old and its new path, so moving a guarded file away is seen."""
    out = subprocess.run(["git", "-C", str(repo), "diff", "--no-renames", "--name-only", "-z", f"{base}...{head}"],
                         check=True, capture_output=True).stdout
    return [path.decode("utf-8", "surrogateescape") for path in out.split(b"\0") if path]


def whole(value):
    """A count, or None when it isn't one. True is not 1."""
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def engine(name, job, config, host, situation):
    """May this engine do this job's work? Asked before the engine is started.

    `runs` says where the model runs, not where the program runs: a coding agent on this computer that
    sends the code to a paid model runs outside. A local engine may read anything. An engine that runs outside this computer gets a job's reading only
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
    marks = situation.get("marks")   # what the item being worked on was made from; unknown counts as business data
    if not (isinstance(marks, (list, tuple, set, frozenset)) and not set(marks)) and data.get("business_data_may_leave") is not True:
        return refuse(f"engine {name!r} runs outside this computer, and the item it would work on carries business data")
    for source in reads:
        if source == "code" and config.get("visibility") == "public":
            continue
        if data.get("code_may_leave" if source == "code" else "business_data_may_leave") is not True:
            return refuse(f"engine {name!r} runs outside this computer, and the application doesn't let {'its code' if source == 'code' else 'its business data'} leave")
    cap, spent = whole(chosen.get("monthly_cap", 0)), situation.get("spent_this_month")
    spent = spent.get(name) if isinstance(spent, dict) else None
    if cap is None or not isinstance(spent, (int, float)) or isinstance(spent, bool) or not math.isfinite(spent) or spent < 0:
        return refuse(f"what engine {name!r} has cost this month is unknown")   # an unknown cost is not 0
    if spent >= cap:
        return refuse(f"engine {name!r}: {spent} of {cap} spent this month")
    return Decision(True, "allowed")


def pull_request(action, config, situation):
    branch = action.get("branch")
    if not isinstance(branch, str) or not BRANCH.fullmatch(branch) or ".." in branch:
        return refuse("Nyx pushes only to nyx/* branches")
    repos = config.get("repos", [])
    if action.get("repo", config.get("repo")) not in [config.get("repo"), *(repos if isinstance(repos, list) else [])]:
        return refuse(f"{action.get('repo')!r} is not one of the application's repositories")
    paths = action.get("paths")
    if not isinstance(paths, list) or not paths:
        return refuse("a pull request must say which paths it changes")
    cleaned = [clean(p) for p in paths]
    if None in cleaned:
        return refuse("a changed path leaves the repository or hides what it is")
    paths = config.get("paths")
    if not isinstance(paths, dict) or not all(isinstance(paths.get(k), list) and all(isinstance(p, str) for p in paths[k]) for k in ("refused", "to_authority")):
        return refuse("the application's guarded paths are unreadable")
    refused = [p for p in cleaned if matches(p, GUARDED + tuple(paths["refused"]))]
    if refused:
        return refuse(f"changes guarded paths: {', '.join(refused)}")
    for limit in ("open_pull_requests", "coding_tasks_a_day"):
        refusal = over(limit, config, situation)
        if refusal:
            return refusal
    flagged = [p for p in cleaned if matches(p, TESTS + DEPENDENCIES + BUILD + tuple(paths["to_authority"]))]
    if flagged:
        return Decision(True, f"for the authority: changes tests, dependencies, the build or marked paths: {', '.join(flagged)}", to_authority=True)
    return Decision(True, "allowed")
