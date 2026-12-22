# SPDX-License-Identifier: AGPL-3.0-only
"""One cycle: for each application, each job senses, decides, is checked by the guard, and acts. See docs/DESIGN.md, section 4.

    run.cycle(home, {"plain": function})

An engine here is any function (app, job, instructions, inputs) -> a list of proposals, each
{"kind": ..., "content": {...}} and optionally "from": the id of the item it was made from. It is used
only under a name the owner listed in host.toml, and only where the guard allows that engine for the job.
Everything it returns is only a proposal: the guard decides, and Nyx's own record says who approved.
"""
import dataclasses
import datetime
import os
import pathlib
import subprocess
import time
import tomllib

import cases
import connectors
import guard
import ledger
import nyx
import state

WAITING, HELD, DONE, DRAFT, REFUSED, REJECTED, UNDONE, UNKNOWN = "waiting", "held", "done", "draft", "refused", "rejected", "undone", "unknown"
NO_CODE_HOST = "nothing can carry this out yet: the code host's connector is not built"


@dataclasses.dataclass(frozen=True)
class Home:
    """Where Nyx keeps its things on this computer."""
    config: pathlib.Path   # apps, host.toml, STOP
    data: pathlib.Path     # state.db, ledger.jsonl, lock, and files/<application>/ for the local connectors

    @classmethod
    def default(cls):
        return cls(pathlib.Path(os.environ.get("NYX_CONFIG", "~/.config/nyx")).expanduser(),
                   pathlib.Path(os.environ.get("NYX_DATA", "~/.local/state/nyx")).expanduser())

    @property
    def stop_file(self): return self.config / "STOP"
    @property
    def ledger(self): return self.data / "ledger.jsonl"
    def state(self): return state.State(self.data / "state.db")
    def files(self, app): return self.data / "files" / app

    def host(self):
        """The owner's settings on this computer, or None when they are missing or unusable."""
        try:
            host = tomllib.loads((self.config / "host.toml").read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            return None
        return None if nyx.host_problems(host) else host


@dataclasses.dataclass(frozen=True)
class App:
    """One application as this computer sees it now, from its main branch."""
    path: pathlib.Path
    ref: str | None
    config: dict | None   # None when its settings are not usable
    problems: list
    files: dict           # its .nyx: {relative path: bytes}

    def where(self, home): return connectors.Where(home, self.config["name"], self.files)


def record(home, **entry):
    """One ledger line. Values are cut to the ledger's length; a line the ledger refuses is recorded as refused."""
    entry = {key: value[:ledger.LONGEST] if isinstance(value, str) else value for key, value in entry.items()}
    try:
        ledger.append(home.ledger, entry)
    except ValueError as error:
        ledger.append(home.ledger, {key: entry.get(key) for key in ("app", "job", "stage", "item") if key in entry} | {"result": "not recorded", "reason": str(error)[:80]})


def git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True, timeout=120).stdout.strip()


def main_ref(path, fetch):
    """The application's main branch as its remote has it; without a remote, its local main branch. A cycle fetches it
    first; a query reads it as last fetched. Never the branch that happens to be checked out: that may be one of Nyx's own."""
    fetched = True
    if fetch and "origin" in git(path, "remote").split():
        try:
            git(path, "fetch", "--quiet", "origin")
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            fetched = False   # offline: go on with what was fetched last, and say so
    for ref in ("origin/HEAD", "origin/main", "origin/master", "main", "master"):
        try:
            git(path, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
            return ref, fetched
        except subprocess.CalledProcessError:
            continue
    raise OSError("no main branch found")


def applications(home, fetch=False):
    """Each application this computer manages, read from its main branch: name -> App.
    Two applications with one name would be judged by each other's settings, so neither is usable."""
    found, names = {}, {}
    for path in nyx.app_paths(home.config / "apps"):
        try:
            ref, fetched = main_ref(path, fetch)
            files = nyx.read_main(path, ref)
            config, wrong = nyx.load(files)
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            ref, files, config, wrong = None, {}, None, [f"its .nyx can't be read from its main branch: {type(error).__name__}"]
        name = config["name"] if config else path.name
        names.setdefault(name, []).append(path)
        found[name if len(names[name]) == 1 else f"{name} ({path})"] = App(path, ref, config, wrong, files)
    for name, paths in names.items():
        if len(paths) > 1:
            for key in [key for key, value in found.items() if value.path in paths]:
                found[key] = dataclasses.replace(found[key], config=None, problems=[f"{len(paths)} applications are named {name!r}; each needs its own name"])
    return found


KEEP_DAYS = 90          # how long a closed item keeps a customer's words
EVERY = {"every_5_minutes": 300, "hourly": 3600}
NIGHT = 2               # the hour nightly and weekly work starts


AGAIN = 900             # how long a job that looks each time waits after a try that failed
BATCH = 10              # how many inputs an engine is handed at once
MOST = 30000            # how many characters of a change a job that reads code is shown


def due(schedule, last, now, ok=True):
    """Is a job due? A job that missed any number of runs is due once, not once for each, and one that failed waits for its next time."""
    if last is None:
        return True
    if schedule in ("on_commit", "on_new"):   # these look each time; with nothing new, no engine is started
        return ok or now - last >= AGAIN
    if schedule in EVERY:
        return now - last >= EVERY[schedule]
    start = datetime.datetime.fromtimestamp(now).replace(hour=NIGHT, minute=0, second=0, microsecond=0)
    if start.timestamp() > now:
        start -= datetime.timedelta(days=1)
    if schedule == "weekly":
        start -= datetime.timedelta(days=start.weekday())
    return last < start.timestamp()


def situation(home, st, config, item):
    """What only this computer knows, for the guard."""
    app, day = config["name"], datetime.datetime.combine(datetime.date.today(), datetime.time()).timestamp()
    return {
        "stop": guard.stop_reason(app, home.stop_file, lambda app: []),   # no code host connector yet: only the stop file
        "demoted": st.demoted(app),
        "approved_by": st.approved_by(item["id"], item["content"]),
        "marks": list(item["marks"]),
        "issues_a_day": st.started_since("issue", day, app),
        "effects_today": {name: st.started_since(name, day, app) for name in config.get("outputs", {})},
        # open_pull_requests and coding_tasks_a_day come from the code host: unknown until its connector exists
    }


def carry(home, st, application, item):
    """Ask the guard about one item and do what it allows. Returns the item's new state and the reason."""
    config, where = application.config, application.where(home)
    app, job, kind, id = item["app"], item["job"], item["kind"], item["id"]
    if kind == "pull-request":   # its branch and paths come from git, through the code host's connector
        st.set_item(id, HELD, NO_CODE_HOST)
        return HELD, NO_CODE_HOST
    decision = guard.decide({"job": job, "kind": kind, "id": id}, config, situation(home, st, config, item))
    status = DONE if decision.allowed else {"yes": WAITING, "later": HELD, "draft": DRAFT}.get(decision.waits, REFUSED)
    reason, ref = decision.reason, None
    if st.news(f"guard/{id}", f"{decision.allowed}/{status}/{reason}/{state.digest(item['content'])}"):   # an item held for the same reason is recorded once
        record(home, app=app, job=job, stage="guard", item=id, kind=kind, result="allowed" if decision.allowed else status, reason=reason)
    output = config.get("outputs", {}).get(kind)
    if decision.allowed and kind in nyx.PROPOSALS:
        status, reason = HELD, NO_CODE_HOST
    elif decision.allowed and output and connectors.not_ready(where, output):   # certain: nothing was started
        status, reason = HELD, f"nothing can carry this out yet: {connectors.not_ready(where, output)}"
    elif decision.allowed and output:
        content = {**item["content"], "disclosure": output["disclosure"]} if "disclosure" in output else item["content"]
        try:
            ref = st.once(id, app, job, kind, lambda: connectors.act(where, output, id, content), lambda id: connectors.find(where, output, id))["ref"]
            reason = "carried out"
        except Exception as error:   # started, and it can't be told whether it happened: never repeated without a person
            status, reason = UNKNOWN, f"it can't be told whether it happened: {type(error).__name__}"
        record(home, app=app, job=job, stage="act", item=id, kind=kind, result=status, ref=ref or "")
    st.set_item(id, status, reason, ref)
    return status, reason


def sense(application, home, job):
    """What a job could work on: a list of {id, ...}. Reading code means the main branch's current commit."""
    found, config = [], application.config
    for name in job["reads"]:
        if name == "code":
            commit = git(application.path, "rev-parse", application.ref)
            found.append({"id": f"code@{commit}", "commit": commit})   # what changed is added in `work`, for a commit not yet seen
        else:
            found += [{"source": name, **one, "id": f"{name}/{one['id']}"} for one in connectors.read(application.where(home), config["sources"][name])]
    return found


def choose(engines, job_name, config, host):
    """The first engine the owner listed that is here and that the guard allows for this job; or the reason there is none."""
    reason = "no engine is set up"
    for name in (host or {}).get("engines", {}):
        if name in (engines or {}):
            decision = guard.engine(name, job_name, config, host, {"marks": [], "spent_this_month": {}})
            if decision.allowed:
                return engines[name], name
            reason = decision.reason
    return None, reason


def work(home, st, application, job_name, engines, host):
    """One job, once: sense, decide, and take each proposal to the guard. Returns what happened, in a few words."""
    config, files = application.config, application.files
    app, job = config["name"], config["jobs"][job_name]
    engine, chosen = choose(engines, job_name, config, host)
    if engine is None:
        if st.news(f"engine/{app}/{job_name}", chosen):
            record(home, app=app, job=job_name, stage="decide", result="skipped", reason=chosen)
        return f"skipped: {chosen}"
    st.news(f"engine/{app}/{job_name}", "")
    inputs = sense(application, home, job)
    unseen = set(st.unseen(app, job_name, [one["id"] for one in inputs]))
    new = [changes(application, st, job_name, one) if "commit" in one else one for one in inputs if one["id"] in unseen]
    if not new:
        return "nothing new"
    record(home, app=app, job=job_name, stage="sense", result="done", count=len(new), engine=chosen)
    brief, made = cases.brief(config, job_name, files[f"jobs/{job_name}.md"].decode("utf-8", "replace")), []
    for start in range(0, len(new), BATCH):   # a few at a time, so one answer is never too long, and what is done stays done
        batch = new[start:start + BATCH]
        ids = [one["id"] for one in batch]
        # The engine's answer is saved before anything is made from it. After a crash the same inputs give the same run,
        # the saved answer is used again, and every proposal is taken up where it was left.
        proposals = st.step(state.action_id(app, job_name, "run", ids), "decide", lambda: engine(app, job_name, brief, batch))
        made += [propose(home, st, application, job_name, one) for one in proposals] if isinstance(proposals, list) else []
        st.saw(app, job_name, ids)
    record(home, app=app, job=job_name, stage="decide", result="done", count=len(made))
    return ", ".join(made) or "made nothing"


def changes(application, st, job_name, one):
    """What a job that reads code is shown for a new commit: the commits since the one it last saw, and what they changed."""
    last = st.last_seen(application.config["name"], job_name, "code@")
    try:
        since = last[len("code@"):] if last else git(application.path, "rev-parse", "--verify", "--quiet", f"{one['commit']}~1")
        text = git(application.path, "log", "--format=%h %s%n%b", f"{since}..{one['commit']}") + "\n" + git(application.path, "diff", "--stat", "--patch", since, one["commit"], "--", ".", ":(exclude).nyx")
    except subprocess.CalledProcessError:   # the first commit of a repository: there is nothing before it
        text = git(application.path, "show", "--stat", "--patch", "--format=%h %s%n%b", one["commit"], "--", ".", ":(exclude).nyx")
    return {**one, "text": text[:MOST] + ("\n(cut here: the change is longer)" if len(text) > MOST else "")}


def cycle(home, engines=None, now=None, due_only=False):
    """Run every enabled job of every application once; with due_only, only the jobs whose schedule says so.
    Returns one line per job: (app, job, what happened). One job that fails is recorded and skipped; the others still run."""
    happened, now = [], time.time() if now is None else now
    with state.lock(home.data):
        st, host = home.state(), home.host()
        try:
            forgotten = st.forget_items(now - KEEP_DAYS * 86400, (WAITING, HELD, UNKNOWN)) + st.forget(now - KEEP_DAYS * 86400)
            if forgotten:
                record(home, stage="forget", result="done", count=forgotten)
            for name, application in applications(home, fetch=True).items():
                config, wrong = application.config, application.problems
                stop = guard.stop_reason(name, home.stop_file, lambda app: [])
                standing = wrong[0] if config is None else f"stopped: {stop}" if stop else ""
                if st.news(f"load/{name}", standing, unsaid=""):
                    record(home, app=name, stage="load", result="skipped" if standing else "running", reason=standing)
                if standing:   # nothing is read, and no engine is started, while a stop is on or the settings are not usable
                    happened.append((name, "", "skipped: stopped" if config is not None else f"skipped: {standing}"))
                    continue
                for item in st.items(HELD, app=name):   # whatever was in the way may be gone
                    carry(home, st, application, item)
                for job_name, job in config["jobs"].items():
                    if not job["enabled"] or due_only and not due(job["schedule"], st.last_ran(name, job_name)[0], now, st.last_ran(name, job_name)[1]):
                        continue
                    try:
                        happened.append((name, job_name, work(home, st, application, job_name, engines, host)))
                        st.ran(name, job_name, now)
                    except Exception as error:   # an engine that fails, a source that can't be read: this job only
                        reason = str(error) if isinstance(error, connectors.NotReady) else type(error).__name__
                        st.ran(name, job_name, now, ok=False)   # it waits for its next time; it is not tried again each minute
                        record(home, app=name, job=job_name, stage="decide", result="skipped", reason=reason)
                        happened.append((name, job_name, f"skipped: {reason}"))
        finally:
            st.db.close()
    return happened


def propose(home, st, application, job_name, proposal):
    """Keep one proposal as an item and take it to the guard. A proposal of the wrong shape is dropped and recorded."""
    config = application.config
    app, job = config["name"], config["jobs"][job_name]
    kind, content = (proposal.get("kind"), proposal.get("content")) if isinstance(proposal, dict) else (None, None)
    if kind not in (*nyx.INSIDE, *nyx.PROPOSALS, *config.get("outputs", {})) or not isinstance(content, dict):
        record(home, app=app, job=job_name, stage="decide", result="dropped", reason="a proposal needs a kind this application has, and a content")
        return "dropped"   # the kind itself is not recorded: it is whatever the engine wrote
    # An item keeps the marks of what it was made from: its job's reading, and the item it came from.
    parent = st.item(proposal["from"]) if isinstance(proposal.get("from"), str) else None
    marks = nyx.risks(job, config) | (set(parent["marks"]) if parent else set("UP") if "from" in proposal else set())
    id = state.action_id(app, job_name, kind, content)
    if not st.add_item(id, app, job_name, kind, content, marks) and st.item(id)["status"] != "new":
        return "seen before"
    return carry(home, st, application, st.item(id))[0]
