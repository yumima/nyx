# SPDX-License-Identifier: AGPL-3.0-only
"""What an application still needs before it is built, marketed and operated with Nyx. See docs/DESIGN.md, section 6.

    ready.found(home, "shop")   # for each of the three kinds of work: works, not yet or not asked for, and what is missing

Told from the settings and Nyx's own record alone: no engine is started, no network is asked and nothing is changed.
What was never tried is said so, and never taken for working.
"""
import json
import shlex
import time

import codehost
import connect
import connectors
import engines
import guard
import keys
import nyx
import run
import service

KINDS = ("build", "market", "operate")
WORKS, NOT_YET, NOT_ASKED = "works", "not yet", "not asked for"
NEVER = "never tried for real"
SOCIAL = ("mastodon", "bluesky", "x", "facebook", "tiktok", nyx.BY_HAND)   # the connectors through which an application speaks to the public
OFF, ENGINE, REACH, TESTS, HOST, CASES, MODE, REAL = range(8)   # what can be missing, in the order it is shown
SETTINGS = "in .nyx/app.toml, merged into the main branch: "


def day(at): return time.strftime("%Y-%m-%d", time.localtime(at))


def kind_of(job, config):
    """Which kind of work a job is, from what it reads and makes, never from its name."""
    outputs, sources = config.get("outputs", {}), config.get("sources", {})
    makes = {outputs[one]["connector"] for one in job["makes"] if one in outputs}
    reads = {sources[one]["connector"] for one in guard.readings(job, config) or [] if one in sources}
    if "pull-request" in job["makes"]:
        return "build"
    if makes & set(SOCIAL):
        return "market"
    if makes or reads - {*SOCIAL, "github-runs"}:
        return "operate"
    return "market" if "draft" in job["makes"] or reads & set(SOCIAL) else "build"


def found(home, app=None):
    """How each application stands, or the one named: [{"app", "problem", "kinds"}], kinds as `of_kind` tells each. problem
    says why its settings are not usable, or "". A name nothing is known by raises service.Unlisted."""
    apps, host = service.chosen(home, app), home.host() or {}
    ready, st = engines.available(host, home), home.state()
    try:
        return [{"app": name, "problem": (one.problems or ["its settings are not usable"])[0], "kinds": []} if one.config is None
                else {"app": name, "problem": "", "kinds": [of_kind(home, st, name, one, host, ready, kind) for kind in KINDS]} for name, one in apps.items()]
    finally:
        st.db.close()


def of_kind(home, st, name, application, host, ready, kind):
    """One kind of work of one application: {"kind", "state", "proof": what shows that it works, in words, "missing":
    [{"what", "next"}]}, the most important first, each with its one next step."""
    config, missing, proof = application.config, [], []
    outputs, path = config.get("outputs", {}), shlex.quote(str(application.path))
    jobs = {job: values for job, values in config["jobs"].items() if kind_of(values, config) == kind}
    urls = list(dict.fromkeys(config["monitor"]["urls"])) if kind == "operate" else []
    if not jobs and not urls:
        return {"kind": kind, "state": NOT_ASKED, "proof": "", "missing": []}
    def lacks(rank, what, then):
        missing.append((rank, what, then))
    stop = run.stopped(home, name)
    if stop is not None:
        lacks(OFF, f"stopped: {stop}", f"nyx resume {name}" if run.stopped_alone(home, name) else "nyx resume")
    acting = [job for job, values in jobs.items() if kind == "operate" or ("pull-request" in values["makes"] if kind == "build" else any(one in outputs for one in values["makes"]))]
    if kind == "build" and not acting:
        lacks(OFF, "no job of it makes pull requests", SETTINGS + 'a job with makes = ["pull-request"], its instructions and its cases')
    if kind == "market" and not acting:
        lacks(OFF, "no job of it posts: what is written stays a draft", f"nyx connect account {name} <address>")
    on = [job for job in acting if jobs[job]["enabled"]]
    if acting and not on:
        lacks(OFF, f"switched off: {', '.join(acting)}", SETTINGS + "enabled = true under " + " and ".join(f"[jobs.{job}]" for job in acting))
    looked = [job for job, values in jobs.items() if values["enabled"] or job in (on or acting)]
    without, ungraded, demoted = {}, {}, st.demoted(name)   # why, and the jobs it holds for: those with one reason share a line
    for job in looked:
        by = service.engine_of(ready, job, config, host, st, name)
        if by["problem"]:
            without.setdefault(by["problem"], []).append(job)
        elif why := uncased(home, st, application, job, host, by["engine"]):
            ungraded.setdefault(why, []).append(job)
        wanted = "approve" if any(one in outputs for one in jobs[job]["makes"]) else "draft"
        lower = lambda mode: nyx.MODES.index(mode) < nyx.MODES.index(wanted)
        if lower(jobs[job]["mode"]):
            lacks(MODE, f"{job} is in {jobs[job]['mode']}", SETTINGS + f'mode = "{wanted}" under [jobs.{job}]')
        elif job in demoted and lower(demoted[job]):
            lacks(MODE, f"{job} was put in {demoted[job]} on this computer", f"nyx restore {name} {job}")
    for why, those in without.items():
        lacks(ENGINE, f"no engine for {', '.join(those)}: {why}", "nyx connect")
    for why, those in ungraded.items():
        lacks(CASES, f"the cases of {', '.join(those)}: {why}", f"nyx cases {path}")
    held = keys.held(home, name)
    for section, field in (("sources", "reads"), ("outputs", "makes")):
        tables = config.get(section, {})
        for one in dict.fromkeys(one for job in looked for one in jobs[job][field] if one in tables):
            user = next(job for job in looked if one in jobs[job][field])
            reached(st, home, name, section, one, tables[one], held, f"nyx run {name} {user}", lacks, proof)
    if kind == "build":
        built(home, st, application, host, on or acting, lacks, proof)
    for url in urls:
        if st.tries(name, url, 0)[0]:
            proof.append(f"{connect.shown(url)} is asked by the monitor")
        else:
            lacks(REAL, f"the address {connect.shown(url)}: {NEVER}, or it never answered", "nyx run --once")
    missing.sort(key=lambda one: one[0])
    return {"kind": kind, "state": NOT_YET if missing else WORKS, "proof": "; ".join(proof), "missing": [{"what": what, "next": then} for _, what, then in missing]}


def uncased(home, st, application, job, host, engine):
    """Why a job's last grading, as `nyx cases` kept it, doesn't show that it does its work as it is now; "" when it does."""
    said = st.said_of(f"cases/{application.config['name']}/{job}")
    if said is None:
        return "never run here"
    kept = json.loads(said)
    if kept["result"] != "passed":
        return f"{kept['result']} on {day(kept['at'])} with {kept['engine']}: {kept['reason']}"
    if kept["maker"] != list(run.maker_of(host, engine)):
        return f"passed with {kept['engine']}, and {engine} does it now, or another model"
    return "" if kept["mark"] == run.marked(home, st, application, job) else "passed before what the job is told was changed"


def newest(items): return max(items, key=lambda item: item["changed"], default=None)


def reached(st, home, name, section, one, table, held, tries, lacks, proof):
    """Whether one source or output is reached, and was used for real, from Nyx's record alone. `tries` is the command that tries it."""
    local, output = table["connector"] in (*connectors.LOCAL, nyx.BY_HAND), section == "outputs"
    word = f"{'output' if output else 'source'} {one}"
    stands = {"ok": None} if local and output else connect.standing(home, st, name, [(section, one, table)], held)   # a local output has no sign-in
    read = None if output else st.last_read(name, one, table["location"])
    if stands["ok"] is False:
        signed = [st.sign_in(name, table), st.sign_in(name, table, one) if output else None]
        failed = None if output else st.last_failed(name, one, table["location"])
        at = max([each[2] for each in signed if each] + [each for each in (read, failed and failed[0]) if each], default=None)
        lacks(REACH, f"{word}: {stands['said']}" + (f", asked on {day(at)}" if at else ""), tries if local else connect.mends(name, table, stands))
        return
    if not output:
        if read:
            proof.append(f"{word} was read on {day(read)}")
        else:
            lacks(REAL, f"{word}: {NEVER}", tries)
        return
    if not local and stands["ok"] is None:
        lacks(REACH, f"{word}: its sign-in was not tried", f"nyx connect app {name}")
    items = [item for item in st.items(app=name) if item["kind"] == one and item["job"] != nyx.MONITOR]
    done, waits = newest(item for item in items if item["status"] == run.DONE), newest(item for item in items if item["status"] in service.OPEN)
    if done:
        proof.append(f"{one} was carried out on {day(done['changed'])}")
    else:
        lacks(REAL, f"{word}: {NEVER}", f"nyx show {waits['id'][:8]}" if waits else tries)


def built(home, st, application, host, acting, lacks, proof):
    """What building needs besides its jobs: tests that run here, a code host, and a pull request that was merged. `acting` are the jobs that make one."""
    config, path, file = application.config, shlex.quote(str(application.path)), home.config / "host.toml"
    name, live = config["name"], run.live(host, config)
    if not config["tests"]["on_commit"]:
        lacks(TESTS, "no command tests it", SETTINGS + "on_commit under [tests]")
    elif live:
        lacks(TESTS, live, f"nyx check {path}")
    elif host.get("applications", {}).get(name, {}).get("tests") not in ("open", "sealed"):
        lacks(TESTS, "its tests may not run on this computer", f'in {file}: tests = "sealed" under [applications.{name}]')
    word, why = codehost.lacking(home, application, host)
    if word:
        lacks(HOST, f"code host: {why}", {"code_host": SETTINGS + "[code_host]", "proposals": f'in {file}: proposals = "open" under [applications.{name}]', "key": f"nyx connect app {name}",
                                          "remote": f"git -C {path} remote add origin <address>", "program": "install gh, and sign in with gh auth login"}[word])
    pulls = [item for item in st.items(app=name) if item["kind"] == "pull-request"]
    merged = newest(item for item in pulls if item["status"] == run.DONE and item["reason"] != run.TAKEN_OVER)   # one a person took over is not the job's own work
    if merged:
        proof.append(f"a pull request was merged on {day(merged['changed'])}")
    elif acting:
        waits, job = newest(item for item in pulls if item["status"] in service.OPEN), acting[0]
        lacks(REAL, f"a merged pull request: {NEVER}",
              (f"at the code host: review and merge {waits['ref']}" if service.linked(waits["ref"]) else f"nyx show {waits['id'][:8]}") if waits
              else f'nyx ask {name} {job} "<words>"' if "owner" in config["jobs"][job]["reads"] else f"nyx run {name} {job}")


def lines(told):
    """What `found` told, in lines for a terminal."""
    if not told:
        return ["no application is listed. nyx add <folder | owner/name>"]
    said = []
    for one in told:
        said.append(f"{one['app']}: NOT USABLE: {one['problem']}. nyx check says why" if one["problem"] else f"{one['app']}:")
        for kind in one["kinds"]:
            said.append(f"  {kind['kind']:<8} {kind['state']}" + (f": {kind['proof']}" if kind["state"] == WORKS else ""))
            for lack in kind["missing"]:
                said += [f"    - {lack['what']}", f"      {lack['next']}"]
    return said
