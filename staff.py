# SPDX-License-Identifier: AGPL-3.0-only
"""Who does what for an application: which engine is right for which job, and how many tasks are built side by side. See docs/DESIGN.md, section 5.

    staff.suggested(home, "shop")      # for each job the engine Nyx would take, and why
    staff.chosen(home, "shop", {...})  # the owner's own choice, written into host.toml

An engine is suggested from what the job needs and from what the engine is: work that is read, sorted or answered by rule goes to a model on
this computer, which costs nothing and lets nothing leave; planning and judging go to a strong one; what is built from a spec goes to a model
here, with a coding agent behind it, where a chief reviews. Once an engine has a record here its record counts more than what it is. The owner's
choice stands over any suggestion. Nothing here decides what an engine may do: that is the guard's, asked before each piece of work.
"""
import os

import connect
import engines
import nyx
import run
import service

ENOUGH = 5         # finished tasks before an engine's own record is taken for what it can do
MOST = 4           # tasks side by side that are suggested at most: what one chief can still review and bring together
EACH = 6 * 2 ** 30   # bytes of this computer's memory for each task beside another: an agent, and what its tests start
SMALL = "small"

TOLD = """

Who builds what you plan: %(who)s%(behind)s

%(who)s is a small model on the owner's computer. It writes files and runs nothing, not even the tests, and it sees only the parts of files it asks for. It does well what is spelled out and gets wrong what it has to work out. So, for each task it is to build:

- One thing in it: one new file of at most 150 lines and its test, or a few places in files that are there. Make up to eight tasks instead of four.
- In `spec`, give each function its name, its arguments, what it returns and one worked example with real values. Write out every formula, address, fixed text and order of steps it needs, and name each function of another file that it calls, with that file.
- Put what can be worked out without a screen or a network into files of their own, and have the tests call those. No test starts a browser or reaches an address, unless the project's tests do so already.
- A spec is at most %(room)d characters, with its code: the builder is shown no more. What needs more is two tasks.
- Check the numbers of your examples yourself before you write them: the builder can't tell a wrong one.
"""
BEHIND = """ builds what is small, and %(spare)s, a stronger coding agent, takes what is hard and what %(who)s can't finish. Give each item one more field:

- `level`: "small" for what can be spelled out to the last name and number, "hard" for what can't: a change that reaches through many files, a fault whose cause is not known, a part whose look or timing has to be tried. Most tasks of a good plan are small."""
BESIDE = """

Up to %d tasks are built at the same time. Two are, where neither comes after the other and their `files` name nothing in common. So give `after` only to a task that really needs another's change, name the nearest one it needs, and keep what has nothing to do with each other in files of its own."""


def builds(config, job):
    return "pull-request" in config["jobs"][job]["makes"]


def ready(home):
    """The engines of this computer that can be asked at all: {name: its table}."""
    host = home.host() or {}
    return {name: host["engines"][name] for name in engines.available(host, home) if host["engines"][name]["runs"] == "local" or nyx.cap_of(host["engines"][name])}


def small(table):
    """Is this a model of this computer that is not called strong?"""
    return table["kind"] == "model" and table["runs"] == "local" and table.get("strong") is not True


def records(home, app=None, lines=None):
    """What became of what each engine built here, of one application or of all: {engine: {"merged", "closed", "handed over"}}. Counted from Nyx's own record."""
    found, st = {}, home.state()
    count = lambda name, what: found.setdefault(name, {"merged": 0, "closed": 0, "handed over": 0}).update({what: found[name][what] + 1})
    try:
        makers = st.makers()
        for item in st.items(run.DONE, run.REJECTED, app=app):
            if item["kind"] == "pull-request" and item["id"] in makers:
                count(makers[item["id"]][0], "merged" if item["status"] == run.DONE else "closed")
    finally:
        st.db.close()
    for line in service.log(home, limit=None) if lines is None else lines:
        if line.get("stage") == "hand over" and app in (None, line.get("app")) and not line["reason"].endswith(f": {run.AWAY}"):
            count(line["reason"].removeprefix("from ").partition(":")[0], "handed over")
    return found


def weak(record):
    """Did this engine finish less than half of enough tasks by itself? False while too little is known."""
    done, lost = record.get("merged", 0), record.get("closed", 0) + record.get("handed over", 0)
    return done + lost >= ENOUGH and done < lost


def said(record):
    """A record in a few words, "" where there is none."""
    return ", ".join(f"{count} {'sent back or turned down' if what == 'closed' else what}" for what, count in record.items() if count)


def together():
    """How many tasks this computer has room to build side by side: by its processors and its memory, 1 where they can't be told."""
    try:
        memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError, AttributeError):
        return 1
    return max(1, min(MOST, (os.cpu_count() or 1) // 4, memory // EACH))


def builder(tables, chief, known):
    """Who builds, who stands behind them, and why: (engine or "", engine or "", words)."""
    here = [name for name, table in tables.items() if small(table)]
    agents = [name for name, table in tables.items() if table["kind"] == "coding"]
    others = [name for name, table in tables.items() if table["kind"] == "model" and name not in here]
    first = next(iter(agents or others), "")
    if here and chief and first:
        if weak(known.get(here[0], {})):
            return first, "", f"{here[0]} finished too few tasks by itself here: {said(known[here[0]])}"
        return here[0], first, "free and on this computer, and the chief reviews what it builds"
    if here and not first:
        return here[0], "", "the only one that can build"
    return first, "", "a coding agent, which runs and tests what it writes" if agents else "the only one that can build"


def plain(tables, known=None):
    """Who reads, sorts and answers what is spelled out: (engine or "", words)."""
    here = [name for name, table in tables.items() if small(table)]
    rest = [name for name, table in tables.items() if table["kind"] == "model" and name not in here]
    return (here[0], "on this computer: nothing leaves it, and it costs nothing") if here else (next(iter(sorted(rest, key=lambda name: tables[name].get("strong") is True)), ""), "the only model there is")


def strong(tables):
    """Who plans and judges: (engine or "", words)."""
    found = [name for name, table in tables.items() if table["kind"] == "model" and table.get("strong") is True]
    return (found[0], "a strong engine, and everything after rests on this") if found else (next((name for name, table in tables.items() if table["kind"] == "model"), ""), "no strong engine is connected")


def suggested(home, app):
    """For each enabled job of an application the engine Nyx would take: {job: {"engine", "spare", "why"}}. An engine the guard refuses for a job is never suggested for it."""
    application, host = run.applications(home)[app], home.host() or {}
    tables, known, chief = ready(home), records(home), host.get("applications", {}).get(app, {}).get("chief", "")
    found = {}
    for job, table in application.config["jobs"].items():
        if table["enabled"]:
            may = {name: one for name, one in tables.items() if run.refused_name(application.config, host, job, name) == "" and (builds(application.config, job) or one["kind"] == "model")}
            engine, spare, why = builder(may, chief, known) if builds(application.config, job) else (strong(may)[0], "", strong(may)[1]) if table.get("strong") else (plain(may)[0], "", plain(may)[1])
            found[job] = {"engine": engine, "spare": spare, "why": why, "could": list(may)}
    return found


def chosen(home, app, who, jobs, spares=None, chief=None, at_once=None, lessons=None):
    """Write the owner's choice: `jobs` {job: engine, or "" for the order of host.toml}, `spares` {job: engine or ""}, the chief, how many tasks at once, and `lessons` {engine outside
    this computer: may it be told the application's lessons}, of what the owner changed alone. All of it or nothing. Returns service.answer's."""
    application, host = run.applications(home).get(app), home.host() or {}
    if not who or who != service.owner(home):
        return service.answer(run.REFUSED, "only the owner of this computer chooses who does what")
    if application is None or application.config is None:
        return service.answer(run.REFUSED, f"{app} is not open here, or its settings can't be used")
    for job, name in [*jobs.items(), *(spares or {}).items()]:
        if job not in application.config["jobs"]:
            return service.answer(run.REFUSED, f"{app} has no job {job!r}")
        why = run.refused_name(application.config, host, job, name) if name in host.get("engines", {}) else f"no engine is named {name!r}" if name else ""
        if why:
            return service.answer(run.REFUSED, f"{name} can't do {job}: {why}")
    if any(name and not builds(application.config, job) for job, name in (spares or {}).items()):
        return service.answer(run.REFUSED, "an engine stands behind another only for a job that builds")
    if chief and not judges(host.get("engines", {}).get(chief)):
        return service.answer(run.REFUSED, f"{chief} can't be the chief: that is a strong, sealed program that is let read and nothing else")
    if at_once is not None and not (type(at_once) is int and 1 <= at_once <= nyx.TASKS_AT_ONCE):
        return service.answer(run.REFUSED, f"how many tasks at once is a whole number, 1 to {nyx.TASKS_AT_ONCE}")
    for name, may in (lessons or {}).items():   # taking a name away is never refused for what became of its engine
        if may and name not in host.get("engines", {}):
            return service.answer(run.REFUSED, f"no engine is named {name!r}")
        if may and host["engines"][name].get("runs") != "outside":
            return service.answer(run.REFUSED, f"{name} runs on this computer and is told the lessons already")
    let = []   # the names that were put in or taken out, as the file stood when it was written
    def write(text, host):
        before = text
        for table, names in (("engines", jobs), ("spare", spares or {})):
            for job, name in names.items():
                text = connect.naming(text, run.nyx.tomllib.loads(text), app, job, name or None, table) or text
        for key, value in (("chief", chief), ("at_once", at_once)):
            if value is not None:
                text = connect.setting(text, run.nyx.tomllib.loads(text), app, key, value)
        now = run.nyx.tomllib.loads(text)
        listed = now.get("applications", {}).get(app, {}).get("lessons", [])
        let[:] = [(name, may) for name, may in (lessons or {}).items() if may != (name in listed)]
        if let:
            text = connect.setting(text, now, app, "lessons", [*(name for name in listed if (name, False) not in let), *(name for name, may in let if may)])
        return text if text != before else None
    try:
        connect.renewed(home, write)
    except (connect.Refused, service.state.Busy, OSError) as error:
        return service.answer(run.REFUSED, str(error) or type(error).__name__)
    run.record(home, app=app, stage="team", result="done", by=who)
    for name, may in let:
        run.record(home, app=app, stage="team", result="done", by=who, engine=name, reason="may be told the lessons" if may else "is told no lessons any more")
    return service.answer(run.DONE, "from the next piece of work on")


def judges(table):
    """May this engine be a chief? A strong program that is sealed and can be let read alone."""
    return bool(table) and table["kind"] == "model" and table.get("strong") is True and bool(table.get("command")) and table.get("sealed") is True and bool(table.get("only_reads"))


def told(host, config, job_name):
    """What a job that plans is told of who builds its plans, from the owner's settings as they are now; "" where no small model builds, and it needs no telling."""
    if "item" not in config["jobs"][job_name]["makes"]:
        return ""
    grant, listed = (host or {}).get("applications", {}).get(config["name"], {}), (host or {}).get("engines", {})
    for job, table in config["jobs"].items():
        if table["enabled"] and builds(config, job) and job_name in table["reads"]:
            first, spare, beside = grant.get("engines", {}).get(job), grant.get("spare", {}).get(job), grant.get("at_once", 1)
            words = ""
            if first in listed and small(listed[first]):
                words = TOLD % {"who": called(first), "behind": BEHIND % {"who": called(first), "spare": called(spare)} if spare in listed and spare != first else ".", "room": listed[first].get("room", engines.ROOM) * 2 // 3}
            return words + (BESIDE % beside if beside > 1 else "")
    return ""


def called(name):
    """An engine as a person calls it: "claude-code-strong" and "claude-code" are one program."""
    return " ".join(word.capitalize() for word in name.removesuffix("-strong").split("-"))
