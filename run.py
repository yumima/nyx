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
import tomllib

import connectors
import guard
import ledger
import nyx
import state

WAITING, HELD, DONE, DRAFT, REFUSED, REJECTED, UNKNOWN = "waiting", "held", "done", "draft", "refused", "rejected", "unknown"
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


def record(home, **entry):
    """One ledger line. Values are cut to the ledger's length; a line the ledger refuses is recorded as refused."""
    entry = {key: value[:ledger.LONGEST] if isinstance(value, str) else value for key, value in entry.items()}
    try:
        ledger.append(home.ledger, entry)
    except ValueError as error:
        ledger.append(home.ledger, {key: entry.get(key) for key in ("app", "job", "stage", "item") if key in entry} | {"result": "not recorded", "reason": str(error)[:80]})


def git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True, timeout=120).stdout.strip()


def main_ref(path):
    """The application's main branch as its remote has it, fetched now; without a remote, its local main branch.
    Never the branch that happens to be checked out: that may be one of Nyx's own."""
    fetched = True
    if "origin" in git(path, "remote").split():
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


def applications(home):
    """Each application this computer manages, read from its main branch: name -> (checkout, ref, settings or None, problems).
    Two applications with one name would be judged by each other's settings, so neither is usable."""
    found, names = {}, {}
    for path in nyx.app_paths(home.config / "apps"):
        try:
            ref, fetched = main_ref(path)
            config, wrong = nyx.load(nyx.read_main(path, ref))
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            ref, config, wrong = None, None, [f"its .nyx can't be read from its main branch: {type(error).__name__}"]
        name = config["name"] if config else path.name
        names.setdefault(name, []).append(path)
        found[name if len(names[name]) == 1 else f"{name} ({path})"] = (path, ref, config, wrong)
    for name, paths in names.items():
        if len(paths) > 1:
            for key in [key for key, value in found.items() if value[0] in paths]:
                found[key] = (found[key][0], found[key][1], None, [f"{len(paths)} applications are named {name!r}; each needs its own name"])
    return found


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


def carry(home, st, config, item):
    """Ask the guard about one item and do what it allows. Returns the item's new state and the reason."""
    app, job, kind, id = item["app"], item["job"], item["kind"], item["id"]
    if kind == "pull-request":   # its branch and paths come from git, through the code host's connector
        st.set_item(id, HELD, NO_CODE_HOST)
        return HELD, NO_CODE_HOST
    decision = guard.decide({"job": job, "kind": kind, "id": id}, config, situation(home, st, config, item))
    status = DONE if decision.allowed else {"yes": WAITING, "later": HELD, "draft": DRAFT}.get(decision.waits, REFUSED)
    reason, ref = decision.reason, None
    record(home, app=app, job=job, stage="guard", item=id, kind=kind, result="allowed" if decision.allowed else status, reason=reason)
    output = config.get("outputs", {}).get(kind)
    if decision.allowed and kind in nyx.PROPOSALS:
        status, reason = HELD, NO_CODE_HOST
    elif decision.allowed and output and output["connector"] not in connectors.BUILT:   # certain: nothing was started
        status, reason = HELD, f"nothing can carry this out yet: connector {output['connector']!r} is not built"
    elif decision.allowed and output:
        base, content = home.files(app), {**item["content"], "disclosure": output["disclosure"]} if "disclosure" in output else item["content"]
        try:
            ref = st.once(id, app, job, kind, lambda: connectors.act(base, output, id, content), lambda id: connectors.find(base, output, id))["ref"]
            reason = "carried out"
        except Exception as error:   # started, and it can't be told whether it happened: never repeated without a person
            status, reason = UNKNOWN, f"it can't be told whether it happened: {type(error).__name__}"
        record(home, app=app, job=job, stage="act", item=id, kind=kind, result=status, ref=ref or "")
    st.set_item(id, status, reason, ref)
    return status, reason


def sense(path, ref, home, config, job):
    """What a job could work on: a list of {id, ...}. Reading code means the main branch's current commit."""
    found = []
    for name in job["reads"]:
        if name == "code":
            commit = git(path, "rev-parse", ref)
            found.append({"id": f"code@{commit}", "commit": commit})
        else:
            found += [{"source": name, **one, "id": f"{name}/{one['id']}"} for one in connectors.read(home.files(config["name"]), config["sources"][name])]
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


def work(home, st, path, ref, files, config, job_name, engines, host):
    """One job, once: sense, decide, and take each proposal to the guard. Returns what happened, in a few words."""
    app, job = config["name"], config["jobs"][job_name]
    engine, chosen = choose(engines, job_name, config, host)
    if engine is None:
        record(home, app=app, job=job_name, stage="decide", result="skipped", reason=chosen)
        return f"skipped: {chosen}"
    inputs = sense(path, ref, home, config, job)
    new = st.unseen(app, job_name, [one["id"] for one in inputs])
    if not new:
        return "nothing new"
    record(home, app=app, job=job_name, stage="sense", result="done", count=len(new), engine=chosen)
    # The engine's answer is saved before anything is made from it. After a crash the same inputs give the same run,
    # the saved answer is used again, and every proposal is taken up where it was left.
    run_id = state.action_id(app, job_name, "run", new)
    proposals = st.step(run_id, "decide", lambda: engine(app, job_name, files[f"jobs/{job_name}.md"].decode("utf-8", "replace"), [one for one in inputs if one["id"] in new]))
    made = [propose(home, st, config, job_name, one) for one in proposals] if isinstance(proposals, list) else []
    st.saw(app, job_name, new)
    record(home, app=app, job=job_name, stage="decide", result="done", count=len(made))
    return ", ".join(made) or "made nothing"


def cycle(home, engines=None):
    """Run every enabled job of every application once. Returns one line per job: (app, job, what happened).
    One job that fails is recorded and skipped; the others still run."""
    happened = []
    with state.lock(home.data):
        st, host = home.state(), home.host()
        try:
            for name, (path, ref, config, wrong) in applications(home).items():
                if config is None:
                    record(home, app=name, stage="load", result="skipped", reason=wrong[0])
                    happened.append((name, "", f"skipped: {wrong[0]}"))
                    continue
                stop = guard.stop_reason(name, home.stop_file, lambda app: [])
                if stop:   # nothing is read, and no engine is started, while a stop is on
                    record(home, app=name, stage="load", result="skipped", reason=f"stopped: {stop}")
                    happened.append((name, "", "skipped: stopped"))
                    continue
                for item in st.items(HELD, app=name):   # whatever was in the way may be gone
                    carry(home, st, config, item)
                files = nyx.read_main(path, ref)
                for job_name, job in config["jobs"].items():
                    if not job["enabled"]:
                        continue
                    try:
                        happened.append((name, job_name, work(home, st, path, ref, files, config, job_name, engines, host)))
                    except Exception as error:   # an engine that fails, a source that can't be read: this job only
                        record(home, app=name, job=job_name, stage="decide", result="skipped", reason=type(error).__name__)
                        happened.append((name, job_name, f"skipped: {type(error).__name__}"))
        finally:
            st.db.close()
    return happened


def propose(home, st, config, job_name, proposal):
    """Keep one proposal as an item and take it to the guard. A proposal of the wrong shape is dropped and recorded."""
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
    return carry(home, st, config, st.item(id))[0]
