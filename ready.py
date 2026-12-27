# SPDX-License-Identifier: AGPL-3.0-only
"""What an application still needs before it is built, marketed and operated with Nyx. See docs/DESIGN.md, section 6.

    ready.found(home, "shop")   # for each of the three kinds of work: works, not yet or not asked for, and what is missing

Told from the settings and Nyx's own record alone: no engine is started, no network is asked and nothing is changed.
What was never tried is said so, and never taken for working.
"""
import json
import shlex
import time
import tomllib

import codehost
import connect
import connectors
import engines
import guard
import keys
import nyx
import run
import seal
import service
import state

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
    apps, (host, wrong) = service.chosen(home, app), home.read_host()
    host = host or {}
    ready, st = engines.available(host, home), home.state()
    try:
        return [{"app": name, "problem": (one.problems or ["its settings are not usable"])[0], "kinds": []} if one.config is None
                else {"app": name, "problem": "", "kinds": [of_kind(home, st, name, one, host, ready, kind, wrong) for kind in KINDS]} for name, one in apps.items()]
    finally:
        st.db.close()


def of_kind(home, st, name, application, host, ready, kind, wrong=()):
    """One kind of work of one application: {"kind", "state", "proof": what shows that it works, in words, "missing":
    [{"what", "next"}]}, the most important first, each with its one next step. `wrong` says why host.toml can't be used:
    then nothing runs, and what else is missing can't be told."""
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
        lacks(OFF, f"stopped: {stop}", "nyx resume" if run.stopped(home) is not None else f"nyx resume {name}")   # what stops everything is named first, and ended first
    if wrong:
        lacks(OFF, f"this computer's settings, host.toml, can't be used: {wrong[0]}", "nyx check")
        return {"kind": kind, "state": NOT_YET, "proof": "", "missing": [{"what": what, "next": then} for _, what, then in missing]}
    acting = [job for job, values in jobs.items() if kind == "operate" or ("pull-request" in values["makes"] if kind == "build" else any(one in outputs for one in values["makes"]))]
    if kind == "build" and not acting:
        lacks(OFF, "no job of it makes pull requests", SETTINGS + 'a job with makes = ["pull-request"], its instructions and its cases')
    if kind == "market" and not acting:
        lacks(OFF, "no job of it posts: what is written stays a draft", f"nyx connect account {name} <address>")
    on = [job for job in acting if jobs[job]["enabled"]]
    if acting and not on:
        lacks(OFF, f"switched off: {', '.join(acting)}", SETTINGS + "enabled = true under " + " and ".join(f"[jobs.{job}]" for job in acting))
    looked = [job for job, values in jobs.items() if values["enabled"] or job in (on or acting)]
    def runs(job):
        """The command that gives a job something to do: one that takes the owner's words has nothing to do until it is asked."""
        return f'nyx ask {name} {job} "<words>"' if "owner" in jobs[job]["reads"] else f"nyx run {name} {job}"
    without, ungraded, demoted = {}, {}, st.demoted(name)   # why, and the jobs it holds for: those with one reason share a line
    for job in looked:
        by = service.engine_of(ready, job, config, host, st, name)
        if by["problem"]:
            without.setdefault(by["problem"], []).append(job)
        elif by["engine"] in host.get("engines", {}) and (lack := connect.lacking(home, by["engine"], host["engines"][by["engine"]], ready)):
            lacks(ENGINE, f"engine {by['engine']}, which does {job}: {lack}", f"nyx connect engine {by['engine']}")
        elif not written(application, job):
            lacks(CASES, f"{job} has no cases, so nothing shows that it does its work", f".nyx/cases/{job}.toml, merged into the main branch: each case an input and what is right; then nyx cases {path}")
        elif why := uncased(home, st, application, job, host, by["engine"]):
            ungraded.setdefault(why, []).append(job)
        wanted = "approve" if any(one in outputs for one in jobs[job]["makes"]) else "draft"
        lower = lambda mode: nyx.MODES.index(mode) < nyx.MODES.index(wanted)
        if lower(jobs[job]["mode"]):
            lacks(MODE, f"{job} is in {jobs[job]['mode']}", SETTINGS + f'mode = "{wanted}" under [jobs.{job}]')
        elif job in demoted and lower(demoted[job]):
            lacks(MODE, f"{job} was put in {demoted[job]} on this computer", f"nyx restore {name} {job}")
    for why, those in without.items():
        lacks(ENGINE, f"no engine for {', '.join(those)}: {why}", engine_next(home, name, those[0], why))
    for why, those in ungraded.items():
        lacks(CASES, f"the cases of {', '.join(those)}: {why}", f"nyx cases {path}")
    held = keys.held(home, name)
    for section, field in (("sources", "reads"), ("outputs", "makes")):
        tables = config.get(section, {})
        for one in dict.fromkeys(one for job in looked for one in jobs[job][field] if one in tables):
            user = next(job for job in looked if one in jobs[job][field])
            reached(st, home, name, section, one, tables[one], held, runs(user), lacks, proof)
    if kind == "build":
        built(home, st, application, host, on or acting, lacks, proof, runs)
    elif any("issue" in jobs[job]["makes"] for job in looked):   # an issue is opened where a pull request is
        opens(home, application, host, lacks)
    fallen = service.down(st, name).get(name, [])
    for place, url in enumerate(urls, 1):
        called = connect.shown(url, path=True) + (f" (number {place} in [monitor] urls)" if len({connect.shown(one, path=True) for one in urls}) < len(urls) else "")
        if url in fallen:
            lacks(REACH, f"the address {called} is down", f"nyx inbox {name}")
        elif st.tries(name, url, 0)[0]:
            proof.append(f"{called} is asked by the monitor")
        else:
            lacks(REAL, f"the address {called}: {NEVER}, or it never answered", "nyx run --once")
    if kind == "operate" and config["monitor"].get("alarm"):
        alarmed(home, st, name, config["monitor"]["alarm"], config["outputs"][config["monitor"]["alarm"]], host, held, lacks, proof)
    missing.sort(key=lambda one: one[0])
    return {"kind": kind, "state": NOT_YET if missing else WORKS, "proof": "; ".join(proof), "missing": [{"what": what, "next": then} for _, what, then in missing]}


def alarmed(home, st, name, output, table, host, held, lacks, proof):
    """Whether a letter tells the owner that an address is down: that it has an address to go to, that its output stands well, and that one was sent as it is set now."""
    if not host.get("applications", {}).get(name, {}).get("alarm_to"):
        lacks(REACH, "no address for its alarm: an outage is said in the inbox alone", f'in {home.config / "host.toml"}: alarm_to = "<your address>" under [applications.{name}]')
        return
    stands = connect.standing(home, st, name, [("outputs", output, table)], held)
    if stands["ok"] is False:
        lacks(REACH, f"the alarm through {output}: {stands['said']}", connect.mends(name, table, stands))
        return
    letters = [item for item in st.items(app=name) if item["job"] == nyx.MONITOR and item["kind"] == output]
    sent, last = newest(item for item in letters if item["status"] == run.DONE and same_way(st, item, table)), newest(item for item in letters if item["status"] != run.DONE)
    if sent:
        proof.append(f"an alarm was sent on {day(sent['changed'])}")
    else:
        lacks(REAL, f"the alarm through {output}: " + ("not known to be tried as it is set now" if any(item["status"] == run.DONE for item in letters) else NEVER) + (f"; the last one was {last['status']}: {last['reason']}" if last else ""), f"nyx show {last['id'][:8]}" if last else f"nyx connect app {name}")


def engine_next(home, name, job, why):
    """The one step that gives a job an engine, by why it has none, as the guard and `run.choose` say it."""
    file = home.config / "host.toml"
    for words, then in (("named for this job", f"nyx connect job {name} {job} --order"),
                        ("doesn't let its code leave", SETTINGS + "code_may_leave = true under [data]; or an engine on this computer: nyx connect"),
                        ("doesn't let its business data leave", SETTINGS + "business_data_may_leave = true under [data]; or an engine on this computer: nyx connect"),
                        ("doesn't allow engine", SETTINGS + "the engine's name in engines"),
                        ("is for a strong engine", f"in {file}: strong = true under the [engines] table of your strongest; or nyx connect engine claude-code-strong"),
                        ("this month", f"in {file}: a higher monthly_cap; or wait for the next month")):
        if words in why:
            return then
    return "nyx connect"


def written(application, job):
    """Does the main branch hold a case for this job?"""
    try:
        return bool(tomllib.loads(application.files.get(f"cases/{job}.toml", b"").decode("utf-8", "replace")).get("case"))
    except tomllib.TOMLDecodeError:
        return False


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
    if kept.get("cases") != state.digest(application.files.get(f"cases/{job}.toml", b"").decode("utf-8", "replace")):
        return "passed before its cases were changed"
    return "" if kept["mark"] == run.marked(home, st, application, job, run.near(host, engine)) else "passed before what the job is told was changed"


def newest(items): return max(items, key=lambda item: item["changed"], default=None)


def same_way(st, item, table):
    """Whether an effect went out through its output as that is set now."""
    kept = st.said_of(f"way/{item['id']}")
    return kept is not None and json.loads(kept) == {field: table[field] for field in run.WAY if field in table}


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
        if table.get("secret") and stands["ok"] is None and read:   # read before the key that is there now was kept
            lacks(REACH, f"{word}: not tried since its key was kept", f"nyx connect app {name}")
        elif read:
            proof.append(f"{word} was read on {day(read)}")
        else:
            lacks(REAL, f"{word}: {NEVER}", tries)
        return
    if table["connector"] in (*connectors.CHECKS, "mcp") and stands["ok"] is None:   # one that can't say who it signs in as has only what it did
        lacks(REACH, f"{word}: its sign-in was not tried", f"nyx connect app {name}")
    items = [item for item in st.items(app=name) if item["kind"] == one and item["job"] != nyx.MONITOR]
    carried = [item for item in items if item["status"] in (run.DONE, run.UNDONE)]   # one that was taken back went out all the same
    done, waits = newest(item for item in carried if same_way(st, item, table)), newest(item for item in items if item["status"] in service.OPEN or service.doubtful(item))
    if done:
        proof.append(f"{one} was carried out on {day(done['changed'])}")
    else:
        lacks(REAL, f"{word}: " + ("not known to be tried as it is set now" if carried else NEVER), f"nyx show {waits['id'][:8]}" if waits else tries)


def opens(home, application, host, lacks):
    """What is missing before anything can be opened at the code host."""
    name, path = application.config["name"], shlex.quote(str(application.path))
    word, why = codehost.lacking(home, application, host)
    if word:
        lacks(HOST, f"code host: {why}", {"code_host": SETTINGS + "[code_host]", "proposals": f'in {home.config / "host.toml"}: proposals = "open" under [applications.{name}]', "key": f"nyx connect app {name}",
                                          "remote": f"git -C {path} remote add origin <address>", "program": "install gh, and sign in with gh auth login"}[word])


def built(home, st, application, host, acting, lacks, proof, runs):
    """What building needs besides its jobs: tests that run here, a code host, and a pull request that was merged. `acting` are the jobs that make one."""
    config, path, file = application.config, shlex.quote(str(application.path)), home.config / "host.toml"
    name, live = config["name"], run.live(host, config)
    if not config["tests"]["on_commit"]:
        lacks(TESTS, "no command tests it", SETTINGS + "on_commit under [tests]")
    elif live:
        lacks(TESTS, live, f"nyx check {path}")
    elif host.get("applications", {}).get(name, {}).get("tests") not in ("open", "sealed"):
        lacks(TESTS, "its tests may not run on this computer", f'in {file}: tests = "sealed" under [applications.{name}]')
    elif host["applications"][name]["tests"] == "sealed" and not seal.available():
        lacks(TESTS, f"its tests are to run sealed, and {seal.MISSING}", f"see that {seal.NEEDS} is there and may start; or in {file}: tests = \"open\" under [applications.{name}]")
    opens(home, application, host, lacks)
    pulls = [item for item in st.items(app=name) if item["kind"] == "pull-request"]
    merged = newest(item for item in pulls if item["status"] == run.DONE and item["reason"] != run.TAKEN_OVER)   # one a person took over is not the job's own work
    if merged:
        proof.append(f"a pull request was merged on {day(merged['changed'])}")
    elif acting:
        waits = newest(item for item in pulls if item["status"] in service.OPEN)
        lacks(REAL, f"a merged pull request: {NEVER}",
              (f"at the code host: review and merge {waits['ref']}" if service.linked(waits["ref"]) else f"nyx show {waits['id'][:8]}") if waits
              else runs(acting[0]))


def lines(told, name=None, certain=True):
    """What `found` told, in lines for a terminal. `name` is the one application that was asked about, if
    one was, and `certain` whether it is sure that no listed one has that name."""
    if not told and name:   # known by what the record holds of it
        return [f"{name} is not listed on this computer any more. nyx add <folder | owner/name>" if certain
                else f"no listed application calls itself {name} now, and one whose settings can't be read may be it. nyx check says what is wrong with them"]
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
