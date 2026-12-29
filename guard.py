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

Everything is parsed once, here at the edge: the action into an Action, the situation into a Situation,
and the settings through nyx.shape. What doesn't fit is refused before any rule runs, so no rule below
ever handles a value of the wrong kind.

Nothing an application writes can loosen these rules: its settings may only add to what is guarded.
"""
import os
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
    waits: str = ""              # why a refusal isn't final: "yes" (a person must say yes), "later" (a limit or a stop is in the
                                 # way), or "draft" (the job's mode only lets it show what it would do)


def refuse(reason, waits=""): return Decision(False, reason, waits=waits)


def whole(value):
    """A count, or None when it isn't one. True is not 1."""
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def text(value):
    return value if isinstance(value, str) else ""


@dataclasses.dataclass(frozen=True)
class Action:
    """What a stage proposes. Nothing in it is trusted; it only says what is asked for."""
    job: str
    kind: str
    id: str
    repo: str | None     # "" means the application's own repository; None means a value of the wrong kind was given
    branch: str
    paths: tuple | None  # each path cleaned, or None where it tries to leave the repository; None when no list was given
    to: str = ""         # whom an effect goes to, for the one rule that asks

    @classmethod
    def read(cls, raw):
        raw = raw if isinstance(raw, dict) else {}
        paths = raw.get("paths")
        repo = raw.get("repo", "")
        return cls(text(raw.get("job")), text(raw.get("kind")), text(raw.get("id")), repo if isinstance(repo, str) else None, text(raw.get("branch")),
                   tuple(clean(path) for path in paths) if isinstance(paths, list) else None, text(raw.get("to")))


@dataclasses.dataclass(frozen=True)
class Situation:
    """What only the running system knows. It comes from Nyx's own record and from git, never from a stage.
    Whatever is missing or of the wrong kind is unknown, and each rule refuses on unknown."""
    stop: str | None              # None: no stop is on. Anything else is the reason, "unknown" included
    demoted: dict | None          # job -> mode on this computer; None when the record is unreadable
    approved_by: frozenset        # the names this computer recorded a yes from, for this action's exact content
    marks: frozenset              # what the item was made from: U strangers' text, P private data; unknown is both
    counts: dict                  # limit -> count or None
    effects_today: dict           # output -> count; a missing output is unknown
    spent: dict                   # engine -> amount this month, in the engine's own unit; missing is unknown
    earned: int | None            # how many of the job's latest effects in a row a person approved exactly as it made them; None is unknown
    alone: bool                   # the owner of this computer lets this application's jobs act alone where they have earned it
    plans_wait: bool              # the owner of this computer has this application's plans wait for a yes: plans = "ask" in host.toml
    chief: bool = False           # the owner of this computer lets the application's chief say yes to its plans and changes: a chief is named in host.toml, and approval = "owner" is not
    alarm_to: str | None = None   # the owner's own address, where the owner of this computer lets alarms go to it: alarm_to in host.toml; "" where they name none, None is unknown
    alarms_today: int | None = None   # the letters Nyx's monitor sent for this application today, through whatever output; None is unknown

    @classmethod
    def read(cls, raw):
        raw = raw if isinstance(raw, dict) else {}
        stop = raw.get("stop", "unknown whether a stop is on")
        demoted, said, marks, today, spent = (raw.get(key) for key in ("demoted", "approved_by", "marks", "effects_today", "spent_this_month"))
        known = isinstance(marks, (list, tuple, set, frozenset)) and all(mark in ("U", "P") for mark in marks)
        return cls(
            stop if stop is None else text(stop) or "unknown whether a stop is on",
            dict(demoted) if isinstance(demoted, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in demoted.items()) else None,
            frozenset(who for who in said if isinstance(who, str) and who) if isinstance(said, list) else frozenset(),
            frozenset(marks) if known else frozenset("UP"),
            {limit: whole(raw.get(limit)) for limit in (*nyx.LIMITS, *nyx.OWN_LIMITS)},
            {name: count for name, count in today.items() if whole(count) is not None} if isinstance(today, dict) else {},
            {name: cost for name, cost in spent.items() if isinstance(cost, (int, float)) and not isinstance(cost, bool) and math.isfinite(cost) and cost >= 0} if isinstance(spent, dict) else {},
            whole(raw.get("earned")),
            raw.get("alone") is True,
            raw.get("plans") == "ask",
            raw.get("chief") is True,
            raw.get("alarm_to") if isinstance(raw.get("alarm_to"), str) else None,
            whole(raw.get("alarms_today")),
        )


def stop_reason(app=None, stop_file=None, stop_issues=None, own_file=None):
    """Why everything, or this application, must stop now; None when nothing stops it.

    The owner's stop of everything comes first; own_file is the file that halts this application alone.
    stop_issues is a function that returns the open issues labelled nyx:stop by the authority. When it
    can't be asked, or fails, the answer is "stop": a stop that can't be checked is a stop."""
    stop_file = STOP_FILE if stop_file is None else stop_file
    for file in (stop_file, *((own_file,) if app is not None and own_file is not None else ())):
        try:
            os.lstat(file)   # asked of the folder itself: only "no such file" says that no stop is on
            return f"{file} exists"
        except FileNotFoundError:
            continue
        except OSError as error:
            return f"can't check {file}: {error}"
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
    action, now = Action.read(action), Situation.read(situation)
    if now.stop is not None:
        return refuse(f"stopped: {now.stop}", waits="later")
    wrong = nyx.shape(config)
    if wrong:
        return refuse(f"the application's settings are not usable: {wrong[0]}")
    outputs = config.get("outputs", {})
    kind, name = action.kind, action.job
    if kind in nyx.NEVER or kind not in {*nyx.INSIDE, *nyx.PROPOSALS, *outputs}:
        return refuse(f"no job may {kind!r}")
    if not action.id:
        return refuse("an action needs an id, so a second attempt does nothing")
    if name == nyx.MONITOR and kind in outputs and kind == config["monitor"].get("alarm"):   # a letter of Nyx's own to the owner, by which no job can act: `nyx.shape` lets none have this name or make this output
        if now.alarm_to is None:
            return refuse("whom an alarm goes to is unknown: this computer's host.toml can't be used now", waits="later")
        if not now.alarm_to:   # the application asks for alarms; only the owner of this computer lets them out
            return refuse("the owner of this computer names no address for alarms: alarm_to in host.toml")
        if action.to != now.alarm_to:
            return refuse("an alarm goes to the owner's own address in host.toml, and this letter goes elsewhere")
        if now.marks:
            return refuse("an alarm holds Nyx's own words alone, and this letter was made from what was read")
        for what, done, most in ((repr(kind), now.effects_today.get(kind), outputs[kind]["max_a_day"]), ("alarms", now.alarms_today, nyx.ALARMS_A_DAY)):   # the second whatever output they went through: another name for it starts no new count
            if done is None or done >= most:
                return refuse(f"{what}: {'an unknown number' if done is None else done} of {most} today", waits="later")
        return Decision(True, "an alarm of Nyx's own to the owner")
    job = config["jobs"].get(name)
    if job is None or not job["enabled"]:
        return refuse(f"job {name!r} is not enabled")
    if kind not in job["makes"]:
        return refuse(f"job {name!r} doesn't list {kind!r} in what it makes")
    mode = job["mode"]
    if now.demoted is None:
        return refuse("this computer's record of demotions is unreadable")
    if name in now.demoted:
        if now.demoted[name] not in RANK:
            return refuse(f"job {name!r} was demoted to an unknown mode")
        if RANK.index(now.demoted[name]) < RANK.index(mode):
            mode = now.demoted[name]   # this computer's record wins when it is stricter, never when it is looser
    yeses = now.approved_by & set(config["authority"]["people"])

    if mode == "shadow" and kind != "report":
        return refuse(f"job {name!r} is in shadow: it records what it would do, and does nothing", waits="draft")
    by_chief = now.chief and nyx.CHIEF in now.approved_by and "U" not in now.marks   # for a plan alone: what takes effect outside, and what strangers wrote, is confirmed by a person
    if kind == "item" and now.plans_wait and "owner" in job["reads"] and not yeses and not by_chief:   # every item of a job that can be asked, and a yes as for any item, from a person the application names; it can only tighten
        return refuse("a plan waits for a yes before it is built: plans = \"ask\" in host.toml", waits="yes")
    if kind in outputs:
        if mode == "draft":
            return refuse(f"job {name!r} drafts: {kind!r} goes to the authority as a draft", waits="draft")
        need, done, most = outputs[kind].get("approvals", 1), now.effects_today.get(kind), min(outputs[kind]["max_a_day"], nyx.EFFECTS_A_DAY)
        by_itself = ""
        if len(yeses) < need:   # nothing that takes effect outside is done without a person, but what a job has earned
            waits = f"{kind!r} takes effect outside Nyx: it waits for a yes from {'a person' if need == 1 else 'two people'} in the authority"
            if mode != "alone":
                return refuse(waits, waits="yes")
            why = not_alone(job, outputs[kind], config, now, done)
            if why:
                return refuse(f"{waits}; not alone, because {why}", waits="yes")
            by_itself = f"alone: {now.earned} in a row were approved as the job made them"
        if done is None:
            return refuse(f"how often {kind!r} was used today is unknown", waits="later")
        if done >= most:
            return refuse(f"{kind!r}: {done} of {most} today", waits="later")
        if by_itself:
            return Decision(True, by_itself)
    elif kind in nyx.PROPOSALS and not yeses and "U" in nyx.risks(job, config) | now.marks:
        return refuse("strangers' text never causes a visible change until the authority has confirmed the item", waits="yes")
    if kind == "issue":
        return over("issues_a_day", config, now) or Decision(True, "allowed")
    if kind == "pull-request":
        return pull_request(action, config, now, job)
    return Decision(True, "allowed")


def not_alone(job, output, config, now, done):
    """Why this effect may not be carried out without a person's yes; "" when it may. Every answer but the last leaves
    it waiting for a yes, as in mode approve: acting alone is earned, asked for by the application, let by the owner
    of this computer, and bounded, and what began as a stranger's text never has it."""
    if output.get("alone") is not True:
        return "the application doesn't say alone = true for this output"
    if not now.alone:
        return "the owner of this computer hasn't let this application's jobs act alone"
    if output.get("approvals", 1) != 1:
        return "this output needs two people"
    if output["connector"] not in nyx.ALONE_CONNECTORS:
        return "what its connector carries out can't be taken back"
    if "U" in nyx.risks(job, config) | now.marks:
        return "it began as a stranger's text"
    if now.earned is None:
        return "the job's record is unknown"
    if now.earned < nyx.ALONE_AFTER:
        return f"{now.earned} of the job's latest effects in a row were approved as it made them, and it takes {nyx.ALONE_AFTER}"
    if done is None or done >= nyx.ALONE_A_DAY:
        return f"this output was used {'an unknown number of' if done is None else done} times today, and alone it is used {nyx.ALONE_A_DAY} times a day at most"
    return ""


def summary(config, situation):
    """May Nyx write the one issue that says what it is doing for this application? It is Nyx's own record made
    visible to everyone the repository is open to, so the application asks for it, in `[code_host] summary = true`,
    and a stop holds it like everything else."""
    now = Situation.read(situation)
    if now.stop is not None:
        return refuse(f"stopped: {now.stop}", waits="later")
    wrong = nyx.shape(config)
    if wrong:
        return refuse(f"the application's settings are not usable: {wrong[0]}")
    if config.get("code_host", {}).get("summary") is not True:
        return refuse("the application asks for no summary issue")
    return Decision(True, "allowed")


def over(limit, config, now):
    """A refusal when a limit is reached or its count is unknown. An application's own number counts only when it is lower
    than Nyx's; where Nyx has none, the application's is the limit, and without one there is none."""
    most = config.get("limits", {}).get(limit, nyx.LIMITS.get(limit))
    if most is None:
        return None
    most = min(most, nyx.LIMITS.get(limit, most))
    count = now.counts[limit]
    if count is None:
        return refuse(f"{limit.replace('_', ' ')} is unknown", waits="later")
    return refuse(f"{limit.replace('_', ' ')}: {count} of {most}", waits="later") if count >= most else None


def changed_paths(repo, base, head):
    """The paths a change touches, read with git. A rename shows as both its old and its new path, so moving a guarded file away is seen."""
    out = subprocess.run(["git", "-C", str(repo), "diff", "--no-renames", "--ignore-submodules=none", "--name-only", "-z", f"{base}...{head}"],
                         check=True, capture_output=True).stdout
    return [path.decode("utf-8", "surrogateescape") for path in out.split(b"\0") if path]


def readings(job, config, depth=0):
    """What a job reads, down to the application's own readings and its sources: what another job made is what that
    job read. None for jobs that read each other in a ring, whose reading can't be told."""
    found = []
    for source in job["reads"]:
        if source in nyx.OWN_READINGS or source in config.get("sources", {}) or source not in config["jobs"]:
            found.append(source)
            continue
        below = readings(config["jobs"][source], config, depth + 1) if depth <= len(config["jobs"]) else None
        if below is None:
            return None
        found += below
    return found


def engine(name, job, config, host, situation):
    """May this engine do the work of this job (by name)? Asked before the engine is started.

    `runs` says where the model runs, not where the program runs: a coding agent on this computer that
    sends the code to a paid model runs outside. A local engine may read anything. An engine that runs
    outside this computer gets a job's reading only when the application said that data may leave, and
    only within the owner's monthly cap for it. What another job made is judged as what that job read: a
    finding made from the code leaves under the rule for the code, one made from a source under the rule
    for business data.
    """
    now = Situation.read(situation)
    wrong = nyx.shape(config) or nyx.host_problems(host)
    if wrong:
        return refuse(f"the settings are not usable: {wrong[0]}")
    chosen, job = host.get("engines", {}).get(name) if isinstance(name, str) else None, config["jobs"].get(job) if isinstance(job, str) else None
    if chosen is None:
        return refuse(f"engine {name!r} is not set up on this computer")
    if job is None:
        return refuse("the job is unknown, so nothing may leave this computer")
    coding = "pull-request" in job["makes"]   # such a job's engine is handed the code, whatever else the job reads
    if chosen["kind"] == "coding" and not coding:
        return refuse(f"engine {name!r} is a coding engine, and this job changes no files")
    if "engines" in config and name not in config["engines"].get("coding" if coding else "model", []):   # the application narrows the owner's choice, by the work: coding for a job that changes files
        return refuse(f"the application doesn't allow engine {name!r}")
    if job.get("strong", False) and not chosen.get("strong", False):   # planning, design and decisions are for the owner's strongest
        return refuse(f"this job is for a strong engine, and the owner has not called engine {name!r} strong")
    if chosen["runs"] == "local":
        return Decision(True, "allowed")
    data = config.get("data", {})
    if now.marks and not data.get("business_data_may_leave", False):   # what the item being worked on was made from
        return refuse(f"engine {name!r} runs outside this computer, and the item it would work on carries business data")
    read = readings(job, config)
    if read is None:
        return refuse(f"engine {name!r} runs outside this computer, and what this job reads can't be told: its jobs read each other in a ring")
    for source in [*read, *(["code"] if coding else [])]:
        if source in nyx.OWN_READINGS and config["visibility"] == "public":
            continue
        if not data.get("code_may_leave" if source in nyx.OWN_READINGS else "business_data_may_leave", False):
            return refuse(f"engine {name!r} runs outside this computer, and the application doesn't let {'its code' if source in nyx.OWN_READINGS else 'its business data'} leave")
    cap, spent = nyx.cap_of(chosen), now.spent.get(name)
    if spent is None:
        return refuse(f"what engine {name!r} has cost this month is unknown")   # an unknown cost is not 0
    if spent >= cap:
        return refuse(f"engine {name!r}: {spent} of {cap} spent this month")
    return Decision(True, "allowed")


def pull_request(action, config, now, job):
    if not BRANCH.fullmatch(action.branch) or ".." in action.branch:
        return refuse("Nyx pushes only to nyx/* branches")
    if action.repo is None or (action.repo or config["repo"]) not in [config["repo"], *config.get("repos", [])]:
        return refuse(f"{action.repo!r} is not one of the application's repositories")
    if not action.paths:
        return refuse("a pull request must say which paths it changes")
    if None in action.paths:
        return refuse("a changed path leaves the repository or hides what it is")
    refused = [p for p in action.paths if matches(p, GUARDED + tuple(config["paths"]["refused"]) + tuple(job.get("refused", ())))]   # a job's own list only adds to the application's
    if refused:
        return refuse(f"changes guarded paths: {', '.join(refused)}")
    beside = [p for p in action.paths if not matches(p, TESTS)] if job.get("proof") else []
    if beside:
        return refuse(f"a proof adds tests and nothing else: {', '.join(beside)}")
    for limit in ("open_pull_requests", "coding_tasks_a_day"):
        refusal = over(limit, config, now)
        if refusal:
            return refusal
    flagged = [p for p in action.paths if matches(p, TESTS + DEPENDENCIES + BUILD + tuple(config["paths"]["to_authority"]))]
    if flagged:
        return Decision(True, f"for the authority: changes tests, dependencies, the build or marked paths: {', '.join(flagged)}", to_authority=True)
    return Decision(True, "allowed")
