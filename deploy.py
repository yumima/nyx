# SPDX-License-Identifier: AGPL-3.0-only
"""Putting an application live, and back, on its owner's word alone. See docs/DESIGN.md, section 5.

    deploy.set_up(home, "shop", "npm run deploy", "https://shop.example", who)   # the owner's command, kept in host.toml
    deploy.carried(home, "shop", commit, who)                                    # exactly this commit of the main branch

The command is the owner's: it stands in host.toml, which no agent reads or writes, and never in the application's `.nyx`. It is run
in a copy of exactly the commit the owner was shown, with their own sign-ins, after the project's tests held there. Nothing but a
person's press leads here: no job, no schedule, no engine, and not the chief. What came of it is what the command and the address
answered: one that did not end is not known, and is never called live. Going back is the same command on an earlier commit that was live.
"""
import ipaddress
import json
import re
import time
import urllib.parse

import connect
import monitor
import nyx
import run
import service
import state

LONGEST = 1800      # seconds the command may take
KEPT = 20           # how many of an application's deployments are told of
TAIL = 4000         # characters of what the command wrote that are kept
LIVE, FAILED, SILENT, UNKNOWN, REFUSED, RUNS = "live", "failed", "does not answer", "unknown", "refused", "running"
KNOWN = (("deploy.sh", "sh deploy.sh"), ("vercel.json", "vercel deploy --prod --yes"), ("netlify.toml", "netlify deploy --prod"), ("fly.toml", "fly deploy"), ("wrangler.toml", "npx wrangler deploy"), ("firebase.json", "firebase deploy"))   # a file at the top of a project, and the command its host is known for


def guessed(application):
    """The command this project seems to be put live with, from its main branch's own files; "" where nothing says."""
    try:
        names = set(run.git(application.path, "ls-tree", "--name-only", application.ref).splitlines())
        if "package.json" in names and isinstance(json.loads(run.git(application.path, "show", f"{application.ref}:package.json")).get("scripts", {}).get("deploy"), str):
            return "npm run deploy"
    except (OSError, ValueError, AttributeError, run.subprocess.SubprocessError):
        return ""
    return next((command for name, command in KNOWN if name in names), "")


def way(host, app):
    """The owner's command and the address it puts the application at: ("", "") where none is named."""
    table = (host or {}).get("applications", {}).get(app, {})
    return table.get("deploy", ""), table.get("address", "")


def wrote(home, app, **fields):
    """Write these fields into the application's table in host.toml, each in the place of what stood there."""
    header = f"[applications.{connect.toml_key(app)}]"
    def change(text, host):
        if app not in host.get("applications", {}):
            text = text.rstrip("\n") + f"\n\n{header}\n"
        lines = text.split("\n")
        if header not in lines:
            raise connect.Refused(f"its table in host.toml is not written as {header}: write deploy and address there by hand")
        at = lines.index(header) + 1
        end = next((number for number in range(at, len(lines)) if lines[number].lstrip().startswith("[")), len(lines))
        own = [line for line in lines[at:end] if not re.match(rf"\s*({'|'.join(fields)})\s*=", line)]
        return "\n".join([*lines[:at], *(f"{name} = {json.dumps(value, ensure_ascii=False)}" for name, value in fields.items() if value), *own, *lines[end:]])
    connect.renewed(home, change)


def set_up(home, app, command, address, who):
    """Keep how the owner puts this application live. Nothing is run."""
    command, address = command.strip(), address.strip()
    if not who or who != service.owner(home):
        return service.answer(run.REFUSED, "only the owner of this computer says how it goes live")
    if app not in run.applications(home):
        return service.answer(run.REFUSED, f"{app} is not open here")
    if not command or len(command) > 300 or not command.isprintable():
        return service.answer(run.REFUSED, "the command is one line of 300 characters at most")
    if address and not nyx.askable_address(address):
        return service.answer(run.REFUSED, "the address must be an http or https address, with no sign-in in it")
    try:
        wrote(home, app, deploy=command, address=address)
    except connect.Refused as error:
        return service.answer(run.REFUSED, str(error))
    return service.answer(run.DONE, "nothing was run yet")


def told(home, config, job):
    """What a job that posts is told of the application: its name, and the address people use it at, where Nyx's own record says it is live there; "" for any other job."""
    if not set(job["makes"]) & set(config.get("outputs", {})):
        return ""
    address = way(home.host(), config["name"])[1]
    host = urllib.parse.urlsplit(address).hostname or ""
    try:
        seen = ipaddress.ip_address(host).is_global
    except ValueError:   # a name: one that others can find has a dot in it, and is none of a home's or an office's own
        seen = "." in host and not host.endswith((".local", ".localhost", ".lan", ".internal", ".home", ".test", ".home.arpa"))
    address = address if seen and live_at(home, config["name"], address) else ""
    return f"\n\nThe application's name is {config['name']}." + (f" People use it at {address}, and a post may link there." if address else "")


def live_at(home, app, address):
    """Whether the newest deployment is live and it was this address that answered. A record that can't be read says nothing is."""
    if home.host()["applications"][app].get("watch") != address:   # written when the address answered: one named since then was never asked
        return False
    st = home.state()
    try:
        now = live(history(home, st, app))
    except (ValueError, TypeError, LookupError):   # no JSON, or JSON that is no list of deployments
        return False
    finally:
        st.db.close()
    return now is not None and now["came"] == LIVE and now.get("address", address) == address   # `watch` outlives the deployment that wrote it; an entry that does not say what was asked leaves it to `watch`


def history(home, st, app):
    """What was put live and what came of each, the newest first. One that was begun and is at work no more ended nobody knows how."""
    kept = json.loads(st.said_of(f"deploys/{app}") or "[]")
    if kept and kept[0]["came"] == RUNS and not state.worked_on(home.data / "deploys", app):
        kept[0] |= {"came": UNKNOWN, "why": "Nyx ended while it ran: look at the address itself"}
    return kept


def live(kept):
    """The deployment that is there now as far as is known, or None."""
    for one in kept:
        if one["came"] in (UNKNOWN, FAILED, RUNS):   # whether it changed what is there can't be told
            return None
        if one["came"] in (LIVE, SILENT):
            return one
    return None


def stands(home, st, application):
    """What the page shows of an application's way to its users: the command, the address, the newest commit, what of it is not live yet, and what came before."""
    app = application.config["name"]
    command, address = way(home.host(), app)
    kept = history(home, st, app)
    now, newest = live(kept), run.git(application.path, "rev-parse", application.ref)
    waiting, touched = [], []
    try:
        base = next((one["commit"] for one in kept if one["came"] == LIVE), "")
        if base != newest:
            waiting = run.git(application.path, "log", "--format=%s", "--max-count=20", f"{base}..{newest}" if base else newest).splitlines()
            waiting = [one for one in waiting if one != service.IDEA]   # the words it began with are nothing that goes live
            changed = run.git(application.path, "diff", "--name-only", base, newest).splitlines() if base else []
            touched = [name for name in changed if name in command.split() or name in ("package.json", "deploy.sh", "Makefile")]   # what the command itself may run
    except run.subprocess.SubprocessError:   # a commit that is gone
        pass
    return {"command": command, "address": address, "guess": "" if command else guessed(application), "commit": newest, "live": now, "waiting": waiting, "touched": touched, "history": kept, "runs": bool(kept) and kept[0]["came"] == RUNS}


def carried(home, app, commit, who, ask=None):
    """Put exactly this commit live, now. Returns the answer; the record holds what came of it."""
    if not who or who != service.owner(home):
        return service.answer(run.REFUSED, "only the owner of this computer puts an application live")
    stop = run.stopped(home, app)
    if stop is not None:
        return service.answer(run.REFUSED, f"stopped: {stop}")
    application = run.applications(home).get(app)
    if application is None or application.config is None:
        return service.answer(run.REFUSED, f"{app} is not open here, or its settings can't be used")
    command, address = way(home.host(), app)
    if not command:
        return service.answer(run.REFUSED, "how it goes live is not said yet")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        return service.answer(run.REFUSED, "no commit was named")
    st = home.state()
    try:
        with state.working(home.data / "deploys", app):
            before = [one | {"came": UNKNOWN, "why": "Nyx ended while it ran"} if one["came"] == RUNS else one for one in history(home, st, app)]   # this one holds the right to run it, so none of them runs
            again = any(one["commit"] == commit and one["came"] == LIVE for one in before)
            if not again and run.git(application.path, "rev-parse", application.ref) != commit:
                return service.answer(run.REFUSED, "the main branch went on since you were shown it: look again")
            entry = {"commit": commit, "at": time.time(), "came": RUNS, "why": "", "by": who, "words": "", "back": again, "address": address}   # the address it is asked at, "" where nobody looks
            def keep(**more):
                entry.update(more)
                with state.keeping(st) as record:
                    record.say(f"deploys/{app}", json.dumps([entry, *(one for one in before)][:KEPT], ensure_ascii=False))
                    run.record(home, app=app, stage="deploy", ref=commit, result=entry["came"], by=who)
            keep()
            came, why, words = done(home, application, command, address, commit, again, ask or monitor.tries)
            keep(came=came, why=why, words=words, ended=time.time())
            if came == LIVE and address and (home.host() or {}).get("applications", {}).get(app, {}).get("watch") != address:
                try:
                    wrote(home, app, watch=address)   # from now on the monitor asks it, every five minutes
                except connect.Refused:
                    keep(why=f"{why} The monitor does not watch it: host.toml could not be written.".strip())
            return service.answer(came, why)
    except state.Busy:
        return service.answer(run.REFUSED, "it is being put live now")
    finally:
        st.db.close()


def done(home, application, command, address, commit, again, ask):
    """Test the commit in a copy, run the command there and ask the address: (what came of it, why, the end of what the command wrote)."""
    app, folder = application.config["name"], home.data / "work" / application.config["name"] / "deploy"
    run.cleared(application.path, folder)
    try:
        folder.parent.mkdir(parents=True, exist_ok=True)
        run.git(application.path, "worktree", "add", "--quiet", "--force", "--detach", str(folder), commit)
        if not again and application.config["tests"].get("on_commit"):   # one that was live before is what the owner goes back to, whatever its tests say today
            ran = run.tested(home, application, {"id": "deploy", "tests": "on_commit"}, folder, gives_up=run.PRESSED)   # a press is for now: nothing goes live long after it, behind other builds or because Nyx was let run again
            if ran["failed"] or not ran["whole"]:
                return REFUSED, f"Nothing was put live. The tests of this commit {'fail' if ran['failed'] else 'did not all run'}: {ran['totals']}{' Not run: ' + ran['not_run'] + '.' if ran['not_run'] else ''}", ran["text"][-TAIL:]
            run.git(folder, "reset", "--quiet", "--hard")
        if run.stopped(home, app) is not None:   # put on while the tests ran
            return REFUSED, "Nyx was stopped before anything was put live.", ""
        code, output = run.shell(command, folder, LONGEST, run.kept(home, application))
    except (OSError, run.subprocess.SubprocessError) as error:
        return REFUSED, f"Nothing was put live: a copy of the commit could not be made ({type(error).__name__}).", ""
    finally:
        run.cleared(application.path, folder)
    words = output[-TAIL:]
    if code is None:
        return UNKNOWN, f"The command did not end within {LONGEST // 60} minutes, and what it did is not known.", words
    if code != 0:
        return FAILED, f"The command ended with {code}: {run.last_words(output)}", words
    if not address:
        return LIVE, "The command says so. No address is named, so nobody looked.", words
    wrong = ""
    for wait in (0, 5, 15, 30):   # a host takes a moment
        time.sleep(wait if wrong else 0)
        wrong = ask([address])[address][0]
        if not wrong:
            return LIVE, f"{urllib.parse.urlsplit(address).hostname} answers.", words
    return SILENT, f"The command ended well, and {urllib.parse.urlsplit(address).hostname} does not answer as it should: {wrong}", words
