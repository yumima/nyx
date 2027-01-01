# SPDX-License-Identifier: AGPL-3.0-only
"""Connecting what is outside Nyx, one command each: an engine, an application's keys and code host, the owner's
watcher. See docs/DESIGN.md, section 15.

Each is tried for real before anything is written. What fails changes nothing: no key is kept and no line of
host.toml is written. Nothing here loosens a rule: an engine that is connected is still asked only for the jobs the
guard allows it, and an application's grants in host.toml stay the owner's to write.
"""
import contextlib
import copy
import http.client
import json
import os
import pathlib
import re
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import tomllib
import urllib.error
import urllib.parse
import urllib.request

import codehost
import connectors
import engines
import guard
import keys
import nyx
import renewal
import run
import secrets
import signin
import state

STRICT = "--strict-mcp-config"   # Claude Code's word for: only the connectors named in this command, which are none. Without it the owner's own come with their sign-in
# The engines the owner can connect by name. A model is asked at its maker's address with a key; a coding agent is the
# maker's own program on this computer, with its own sign-in, started in a room that reaches the network.
# A model is called strong: it is asked for the jobs that plan, design or decide, and for the others only where no
# other engine can take them. A coding agent takes the jobs that change files, wherever the code may leave.
KNOWN = {
    "hearth": {"kind": "model", "runs": "local", "url": "http://127.0.0.1:11435", "model": "coding", "room": 24000},   # its word for whichever model its owner has it code with
    "claude": {"kind": "model", "runs": "outside", "monthly_cap": 200, "speaks": "messages", "url": "https://api.anthropic.com", "model": "claude-opus-5-6", "key": "claude", "strong": True},
    "grok": {"kind": "model", "runs": "outside", "monthly_cap": 200, "url": "https://api.x.ai", "key": "grok", "strong": True},
    "gemini": {"kind": "model", "runs": "outside", "monthly_cap": 200, "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "key": "gemini", "strong": True},
    "openai": {"kind": "model", "runs": "outside", "monthly_cap": 200, "url": "https://api.openai.com", "key": "openai", "strong": True},
    "claude-code": {"kind": "coding", "runs": "outside", "monthly_cap": nyx.UNLIMITED, "command": ["claude", "-p", "{task}", "--permission-mode", "acceptEdits", STRICT],
                    "sealed": True, "network": "open", "reads": ["~/.local/share/claude"], "writes": ["~/.claude", "~/.claude.json"]},
    "grok-build": {"kind": "coding", "runs": "outside", "monthly_cap": nyx.UNLIMITED, "command": ["grok", "-p", "{task}", "--permission-mode", "acceptEdits"],
                   "sealed": True, "network": "open", "writes": ["~/.grok"]},
    # The same programs asked as a model, with their own sign-in and no key: each answers a question in an empty folder, or for a job that reads the files in a copy of the main branch
    # and changes nothing. Called strong, so the jobs that plan, design or decide have an engine without a key.
    "claude-code-strong": {"kind": "model", "runs": "outside", "monthly_cap": nyx.UNLIMITED, "strong": True, "command": ["claude", "-p", "{task}", STRICT], "looks": ["--allowedTools", "Bash,Read,Glob,Grep"],   # the words that let it run things, added only where it is started in a copy of the main branch
                           "only_reads": ["--tools", "Read,Glob,Grep", STRICT, "--restricted"],   # the words that let it only read, added only where it is asked as an application's chief
                           "sealed": True, "network": "open", "reads": ["~/.local/share/claude"], "writes": ["~/.claude", "~/.claude.json"]},
    "grok-build-strong": {"kind": "model", "runs": "outside", "monthly_cap": nyx.UNLIMITED, "strong": True, "command": ["grok", "-p", "{task}"],
                          "sealed": True, "network": "open", "writes": ["~/.grok"]},
}
# Where each one's key is made, or how its program signs in: said when it is asked for.
HOW = {"claude": "an API key from console.anthropic.com, Settings, API keys", "grok": "an API key from console.x.ai", "gemini": "an API key from aistudio.google.com/apikey",
       "openai": "an API key from platform.openai.com/api-keys", "claude-code": "install Claude Code and sign in once: run `claude`", "grok-build": "install Grok Build and sign in once: run `grok`",
       "hearth": "install Hearth, start it and choose a model on its page"}
HOW |= {"claude-code-strong": HOW["claude-code"], "grok-build-strong": HOW["grok-build"]}
AGENTS = tuple(name for name, setting in KNOWN.items() if setting["kind"] == "coding")   # the coding agents: each connected with its own sign-in, and no key
ORDER = ("kind", "runs", "monthly_cap", "at_once", "speaks", "url", "model", "key", "price", "strong", "command", "looks", "only_reads", "room", "sealed", "network", "ports", "reads", "writes", "keeps")
LOCAL = tuple(name for name, setting in KNOWN.items() if setting["runs"] == "local")   # the models on this computer: no key, no sign-in and no cap
TRIAL = 300      # seconds a coding agent has for the trial task
SHOWN = 30       # models listed to choose from, at most
TASK = "Create a file named ok.txt in this folder that holds the one word ok. Change nothing else."


def agents_here():
    """The coding agents Nyx knows whose program is installed on this computer, by name."""
    return [name for name in AGENTS if shutil.which(KNOWN[name]["command"][0])]


def models_here():
    """The models on this computer Nyx knows whose server is up, by name. A page asks this each time it is drawn, so only the port is tried, and no model is asked."""
    def up(name):
        with contextlib.suppress(OSError), socket.create_connection((urllib.parse.urlsplit(KNOWN[name]["url"]).hostname, urllib.parse.urlsplit(KNOWN[name]["url"]).port), timeout=0.5):
            return True
        return False
    return [name for name in LOCAL if up(name)]


class Left(Exception):
    """The person left in the middle, when something was changed already. Its words say what."""


class Refused(Exception):
    """Something could not be connected; nothing was changed. Its words say why, and what to do."""


def settings(home):
    """host.toml as it is written and as it reads. Refused when it is missing or not usable: nothing is added to such a file."""
    path = home.config / "host.toml"
    try:
        text = path.read_text(encoding="utf-8")
        host = tomllib.loads(text)
    except OSError:
        raise Refused(f"{path} is not there: nyx init <your account> writes it") from None
    except tomllib.TOMLDecodeError as error:
        raise Refused(f"{path} can't be read: {error}") from None
    wrong = nyx.host_problems(host)
    if wrong:
        raise Refused(f"{path} is not usable: {wrong[0]}")
    engines.seal.keep_out([host["hidden"]] if "hidden" in host else [])   # the hidden cases: in no room a trial is started in
    return path, text, host


def usable(home):
    """The owner's settings alone, to show how things stand. Refused as `settings` refuses."""
    host = home.host()
    return settings(home)[2] if host is None else host   # read once more only to say why it can't be used


def written(path, text):
    """Write host.toml anew, whole or not at all, and only when it is usable as it would then read."""
    try:
        wrong = nyx.host_problems(tomllib.loads(text))
    except tomllib.TOMLDecodeError as error:
        wrong = [str(error)]
    if wrong:
        raise Refused(f"host.toml would not be usable with it: {wrong[0]}")
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=".host.", delete=False) as made:
        made.write(text)
    os.chmod(made.name, 0o600)
    os.replace(made.name, path)


def renewed(home, change):
    """Write host.toml anew from what it holds now, which may not be what it held before an engine or a watcher was tried:
    `change` is given its text and what that reads as, and returns the new text, or None for none."""
    with state.lock(home.data, patient=True):
        path, text, host = settings(home)
        text = change(text, host)
        if text is not None:
            written(path, text)


def table(name, setting):
    """One [engines.<name>] table as it is written in host.toml."""
    lines = [f"{field} = {json.dumps(setting[field])}" for field in ORDER if field in setting]   # a string, a number, yes or no, or a list of them reads the same in both
    return f"\n[engines.{name}]\n" + "\n".join(lines) + "\n"


def models_at(setting, value, open=None):
    """The models a key may ask at a model's address, by the address's own list; Refused when the key is not taken, [] when the address keeps no list."""
    url = setting["url"].rstrip("/")
    for ending in ("/chat/completions", "/messages"):
        url = url[:-len(ending)] if url.endswith(ending) else url
    url = (url if url != setting["url"].rstrip("/") else url + "/v1") + "/models"
    headers = {"x-api-key": value, "anthropic-version": "2023-06-01"} if setting.get("speaks") == "messages" else {"Authorization": f"Bearer {value}"}
    try:
        with (open or engines.DIRECT.open)(urllib.request.Request(url, headers=headers), timeout=30) as answer:
            found = json.load(answer).get("data")
    except urllib.error.HTTPError as error:
        said = ""
        with error, contextlib.suppress(OSError, http.client.HTTPException):
            said = error.read(20000).decode("utf-8", "replace")
        if error.code in (401, 403) or error.code == 400 and engines.key_refused(said):
            raise Refused("the key was not taken at that address") from None
        return []
    except (OSError, ValueError, AttributeError):
        return []
    return sorted({one["id"] for one in found if isinstance(one, dict) and isinstance(one.get("id"), str) and one["id"]}) if isinstance(found, list) else []


def tried(home, setting, value=None):
    """Ask an engine for one small piece of work, as a job would be done with it; "" when it did it, else why not.
    It is one request: engines.Unfit when a model refused a parameter of it, and is to be tried again without."""
    try:
        if setting["kind"] == "model":
            asked = engines.spoken(setting, home.data) if setting.get("command") else engines.model(setting, (lambda: value) if "key" in setting else None)
            answer = asked.once('Answer with one JSON object and nothing else: {"ok": true}', [{"role": "user", "content": "{}"}])
            return "" if engines.parsed(answer) is not None else "it answered, but not with the JSON object it was asked for"
        home.data.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=home.data, prefix="trial.") as top:   # under Nyx's own folder: a room has no /tmp but its own
            folder = pathlib.Path(top) / "task"
            folder.mkdir()
            subprocess.run(["git", "init", "--quiet", str(folder)], check=True, capture_output=True, timeout=30)
            engines.coding(setting, TRIAL)("trial", "trial", TASK, [], folder)
            return "" if (folder / "ok.txt").is_file() else "it ran and ended well, but left no change in its folder: it may be waiting for a permission nobody is there to give"
    except engines.Unfit:
        raise
    except engines.Failed as error:
        return str(error)
    except (OSError, subprocess.SubprocessError) as error:
        return f"it could not be started: {type(error).__name__}"


def reads_of(setting):
    """A coding agent's table with where its program is, when that is under the home folder: a room shows nothing else of it."""
    home, found = pathlib.Path.home(), list(setting.get("reads", ()))
    program = shutil.which(setting["command"][0])
    for path in (pathlib.Path(program), pathlib.Path(program).resolve()) if program else ():
        named = "~/" + str(path.relative_to(home)) if home in path.parents else None
        if named and not any(named == one or named.startswith(one.rstrip("/") + "/") for one in [*found, *setting.get("writes", ())]):
            found.append(named)
    return {**setting, **({"reads": found} if found else {})}


def owners_key(home, name):
    """The value of an engine's key, None when this computer holds none it can open: it is then asked for, and kept in its place.
    Refused when it holds one that can't be read now: that one is not asked for again, nor written over."""
    value, lack = keys.get(home, engines.OWNERS, name), keys.withheld(home, engines.OWNERS, name)
    if value is None and lack in ("unread", "renewed"):
        raise Refused(keys.told(engines.OWNERS, name, lack))
    return value


def engine(home, name, model=None, cap=None, say=print, ask=None, secret=None, tried=tried, models_at=models_at):
    """Connect one engine: a known one that is not listed yet, or a listed one whose key is missing or that is to be
    tried again. `ask` and `secret` put a question to the owner and return the answer, the second without showing it;
    without them nothing is asked. Returns what was done, in words; raises Refused when nothing was."""
    path, text, host = settings(home)
    listed = host.get("engines", {}).get(name)
    if listed is None and name not in KNOWN:
        raise Refused(f"{name!r} is neither listed in host.toml nor one Nyx knows how to connect: {', '.join(KNOWN)}. Any other is listed by hand, as the examples in host.toml show")
    if not keys.NAME.fullmatch(name):
        raise Refused("an engine's name is a plain word")
    setting = dict(listed if listed is not None else KNOWN[name])
    if listed is None and cap is not None:
        setting["monthly_cap"] = cap
    elif cap is not None:
        raise Refused(f"{name} is listed already: its monthly_cap is changed in {path}")
    value, kept = None, True   # kept: no key is to be kept anew
    if setting["kind"] == "coding" or setting.get("command"):   # a program, with its own sign-in
        if not setting.get("command") or shutil.which(setting["command"][0]) is None:
            raise Refused(f"its program, {(setting.get('command') or ['none named'])[0]}, is not installed" + (f": {HOW[name]}" if name in HOW else ""))
        setting = reads_of(setting) if listed is None else setting
    else:
        if listed is not None and ("url" not in setting or "model" not in setting):   # a table the owner began: what it lacks is theirs to write
            raise Refused(f"its table in {path} names no {'address (url)' if 'url' not in setting else 'model'}: write it there, then try again")
        if "key" in setting:
            earlier = owners_key(home, setting["key"])   # one the owner may have kept by hand before; looked at before anything is asked, tried or counted
            value = earlier if listed is not None else None
            if value is None:
                if secret is None:
                    raise Refused(f"its key is asked for in a terminal: nyx connect engine {name}")
                value = secret(f"{name}'s key" + (f", {HOW[name]}" if name in HOW else "") + " (not shown): ")
                if not value:
                    raise Refused("no key was given")
                kept = False
        if listed is None and model:
            setting["model"] = model
        if "model" not in setting:
            found = models_at(setting, value)
            if not found or ask is None:
                raise Refused(f"name the model: nyx connect engine {name} <model>" + (f". This key may ask: {', '.join(found[:SHOWN])}" if found else ""))
            say("This key may ask:")
            for number, one in enumerate(found[:SHOWN], 1):
                say(f"  {number:>2}  {one}")
            chosen = ask("Which model, by number or name? ").strip()
            setting["model"] = found[int(chosen) - 1] if chosen.isdigit() and 0 < int(chosen) <= len(found[:SHOWN]) else chosen
            if not setting["model"]:
                raise Refused("no model was named")
    def count():   # each request of the trial is one asking of the month's: held to the cap and counted before it is made, whatever becomes of it
        if setting.get("runs") == "local":
            return
        with state.lock(home.data):
            st = home.state()
            try:
                cap = nyx.cap_of(setting)
                if st.asked_since(name, run.month()) >= cap:
                    raise Refused(f"{name} was asked {cap} of {cap} times this month" if cap else f"{name} has no monthly_cap in {path}, and without one it is never asked")
                st.start("engines", f"asked {name}")
            finally:
                st.db.close()
    count()
    say(f"Trying {name}: one small piece of work, as a job would ask for it ...")
    while True:
        try:
            wrong = tried(home, setting, value)
            break
        except engines.Unfit:   # asked once more without what it refused, which engines.py keeps: once for each parameter at most
            count()
    if wrong:
        raise Refused(f"{name} did not do it: {wrong}")
    done = []
    if not kept:
        earlier = owners_key(home, setting["key"])   # and again now: the owner may have kept another meanwhile, and it is put back should the list not be written
        try:
            keys.put(home, engines.OWNERS, setting["key"], value)
        except keys.Unavailable as error:
            raise Refused(f"the key can't be kept on this computer: {error}") from None
        done.append("its key is kept, encrypted for this computer and this account")
    if listed is None:
        try:
            renewed(home, lambda text, host: None if name in host.get("engines", {}) else text.rstrip("\n") + "\n" + table(name, setting))
        except (Refused, state.Busy):
            if done and earlier is None:
                keys.drop(home, engines.OWNERS, setting["key"])
            elif done:
                keys.put(home, engines.OWNERS, setting["key"], earlier)
            raise
        done.append(f"it is listed in {path}")
    return [f"{name} did it" + ("; " + "; ".join(done) if done else "; nothing needed changing"), *given(home, name)]


def given(home, name=None):
    """Which engine each enabled job of each application is given now, as lines; with a name, only that engine's jobs,
    and what stands in its way for the applications it gets none of."""
    host = home.host() or {}
    ready, lines = engines.available(host, home), []
    with contextlib.suppress(state.Busy), state.lock(home.data):
        st = home.state()
        try:
            for app, application in run.applications(home).items():
                if application.config is None:
                    continue
                took, missed = {}, {}
                for job, values in application.config["jobs"].items():
                    if values["enabled"]:
                        chosen = run.choose(ready, job, application.config, host, st, app)[1]
                        (took if chosen in ready else missed).setdefault(chosen, []).append(job)
                if name is None:
                    lines += [f"  {app}: {', '.join(jobs)} → {chosen}" for chosen, jobs in took.items()] + [f"  {app}: skipped: {', '.join(jobs)}, because {why}" for why, jobs in missed.items()]
                elif name in took:
                    lines.append(f"  {app}: it is given {', '.join(took[name])}")
                else:
                    why = next((decision.reason for job, values in application.config["jobs"].items() if values["enabled"]
                                for decision in [guard.engine(name, job, application.config, host, {"marks": [], "spent_this_month": {name: st.asked_since(name, run.month())}})] if not decision.allowed), None)
                    others = [f"{other!r} for {job}" for job, values in application.config["jobs"].items() if values["enabled"] and (other := run.named_engine(host, app, job)) not in (None, name)]
                    lines.append(f"  {app}: it is given no job: " + (why or (f"host.toml names {', '.join(others)}" if others else "another engine listed before it takes them")))
        finally:
            st.db.close()
    return lines


def job(home, app, job, name=None):
    """Name the engine that does one job of an application in host.toml, or with no name take that away again, so that
    the job follows the order of host.toml. What `nyx check` would refuse is refused here, and then nothing is written."""
    order = f"{job} of {app} takes the first engine allowed, in the order of host.toml"
    if name is None and run.named_engine(settings(home)[2], app, job) is not None:   # a name is taken back whatever became of the job or its application since
        renewed(home, lambda text, host: naming(text, host, app, job, None))
        return [order, *given(home)]
    application = run.applications(home).get(app)
    if application is None:
        raise Refused(f"no application named {app!r} is listed: nyx add <folder | owner/name>")
    if application.config is None:
        raise Refused(f"its .nyx is not usable: {application.problems[0]}")
    if job not in application.config["jobs"]:
        raise Refused(f"{app} has no job {job!r}; its jobs are: {', '.join(application.config['jobs'])}")
    if name is not None:
        why = run.refused_name(application.config, settings(home)[2], job, name)
        if why:
            raise Refused(why)
    renewed(home, lambda text, host: naming(text, host, app, job, name))
    return [f"{job} of {app} is done by {name}, and by no other engine" if name is not None
            else order, *given(home)]


def toml_key(word):
    """A name as a key of host.toml: bare where TOML lets it be, else in quotes."""
    return word if re.fullmatch(r"[A-Za-z0-9_-]+", word) else json.dumps(word, ensure_ascii=False)


def setting(text, host, app, key, value):
    """The text of host.toml with one field of an application's table given this value, every other line as it is. Refused where one line can't do it."""
    wanted = copy.deepcopy(host)
    wanted.setdefault("applications", {}).setdefault(app, {})[key] = value
    header, lines, line = f"[applications.{toml_key(app)}]", text.split("\n"), f"{key} = {json.dumps(value, ensure_ascii=False)}"
    top = next((number for number, one in enumerate(lines) if one.strip() == header), None)
    if top is None:
        raise Refused(f"host.toml has no {header} table of its own: write {line} there by hand")
    end = next((number for number in range(top + 1, len(lines)) if lines[number].lstrip().startswith("[")), len(lines))
    old = next((number for number in range(top + 1, end) if re.match(rf"\s*{re.escape(key)}\s*=", lines[number])), None)
    lines[old if old is not None else top + 1:old + 1 if old is not None else top + 1] = [line]
    text = "\n".join(lines)
    try:
        right = tomllib.loads(text) == wanted
    except tomllib.TOMLDecodeError:
        right = False
    if not right:
        raise Refused(f"{key} of {app} is written in host.toml in a way Nyx does not change: change it there by hand")
    return text


def tabled(text, host, app, name, key, values):
    """The text of host.toml with the table [applications.<app>.<name>.<key>] holding these values, or none of them where they are None; every other line as it is, and every comment that has a line of its own.
    Refused where it is written in another way."""
    wanted = copy.deepcopy(host)
    tables = wanted.setdefault("applications", {}).setdefault(app, {}).setdefault(name, {})
    tables.pop(key, None)
    if values is not None:
        tables[key] = values
    header, lines = f"[applications.{toml_key(app)}.{name}.{toml_key(key)}]", text.split("\n")
    top = next((number for number, one in enumerate(lines) if one.strip().startswith(header) and one.strip()[len(header):].lstrip()[:1] in ("", "#")), None)
    made = [f"{field} = {json.dumps(value, ensure_ascii=False)}" for field, value in (values or {}).items()]
    if top is not None:
        end = next((number for number in range(top + 1, len(lines)) if lines[number].lstrip().startswith("[")), len(lines))
        kept = [one for one in lines[top + 1:end] if not re.match(r"\s*[A-Za-z_]+\s*=", one)]
        lines[top:end] = [*([lines[top], *made] if values is not None else []), *kept]
        text = "\n".join(lines)
    elif values is not None:
        text = text.rstrip("\n") + "\n\n" + "\n".join([header, *made]) + "\n"
    def bare(read):
        """Without tables that hold nothing, which say nothing."""
        return {field: bare(value) if isinstance(value, dict) else value for field, value in read.items() if not isinstance(value, dict) or bare(value)}
    try:
        right = bare(tomllib.loads(text)) == bare(wanted)
    except tomllib.TOMLDecodeError:
        right = False
    if not right:
        raise Refused(f"{name} of {app} is written in host.toml in a way Nyx does not change: change it there by hand")
    return text


def naming(text, host, app, job, name, table="engines"):
    """The text of host.toml with this engine named for this job, or with none named for it; None when nothing changes. `table` is "spare" for the one that stands behind it.
    Every other line stays as it is. Refused where the table is written in a way that one line can't change."""
    if (run.named_engine if table == "engines" else run.spare_engine)(host, app, job) == name:
        return None
    wanted = copy.deepcopy(host)
    named = wanted.setdefault("applications", {}).setdefault(app, {}).setdefault(table, {})
    if name is None:
        named.pop(job)
    else:
        named[job] = name
    header, key = f"[applications.{toml_key(app)}.{table}]", toml_key(job)
    line, lines = f"{key} = {json.dumps(name, ensure_ascii=False)}", text.split("\n")
    after = lambda one, begins: one.strip()[len(begins):].lstrip() if one.strip().startswith(begins) else None   # what follows these words on their line; None on any other line
    top = next((number for number, one in enumerate(lines) if (rest := after(one, header)) is not None and rest[:1] in ("", "#")), None)
    if top is not None:
        end = next((number for number in range(top + 1, len(lines)) if lines[number].lstrip().startswith("[")), len(lines))
        old = next((number for number in range(top + 1, end) if (after(lines[number], key) or "").startswith("=")), None)
        if old is not None:
            lines[old:old + 1] = [line] if name is not None else []
        elif name is not None:
            lines.insert(top + 1, line)
        text = "\n".join(lines)
    elif name is not None:
        text += ("" if text.endswith("\n") else "\n") + f"\n{header}\n{line}\n"
    try:
        right = tomllib.loads(text) == wanted
    except tomllib.TOMLDecodeError:
        right = False
    if not right:   # a table written inline, or under another spelling of its name
        raise Refused(f"the engines of {app} are written in host.toml in a way Nyx does not change: change {job} there by hand")
    return text


def noted(home, name, found_out):
    """Keep in Nyx's record what trying an application's connections showed, each a method of the record and what it is given.
    What was tried is done and is told whatever becomes of this note: a record in use or a full disk stops nothing, nor does Ctrl-C while it waits."""
    with contextlib.suppress(state.Busy, sqlite3.Error, OSError, KeyboardInterrupt), state.lock(home.data):
        st = home.state()
        try:
            for method, *given_ in found_out:
                getattr(st, method)(name, *given_)
        finally:
            st.db.close()


KEY_FORMS = {"s3": "<access key id>:<secret>, of a user that can only list and read the source's folder"}   # a connector whose key has a form of its own: said before the key is asked for


def application(home, name, say=print, secret=None):
    """Connect one application: each key its .nyx names that this computer doesn't hold is asked for and kept, then
    every source, output and its code host is asked once, with nothing sent. Returns how many of them are not connected.
    Left in the middle, a key that was typed stays kept, and that is said."""
    found_out = []   # what each trial showed, for Nyx's record
    try:
        return asked_and_tried(home, name, say, secret, found_out)
    except (KeyboardInterrupt, EOFError):
        kept = [one[1] for one in found_out if one[0] == "key_changed"]
        if not found_out:
            raise
        raise Left(f"left before the end; " + (f"what was typed stays kept ({', '.join(kept)})" if kept else "what was tried so far is noted, and no key was changed") + f": nyx connect app {name} goes on") from None
    finally:   # once, however it ended
        if found_out:
            noted(home, name, found_out)


def asked_and_tried(home, name, say, secret, found_out):
    """What `application` does; what it finds out is added to `found_out` as it goes."""
    if name not in run.applications(home):
        raise Refused(f"no application named {name!r} is listed: nyx add <folder | owner/name>")
    stop = run.stopped(home, name)
    if stop is not None:   # under a stop nothing is asked of a network
        raise Refused(f"stopped: {stop}")
    found = run.applications(home, fetch=True, only=name).get(name)   # as its remote has it now, for what was merged a moment ago; where that doesn't answer, as last fetched
    if found is None:
        raise Refused("its .nyx is not usable: it has another name now")
    if found.config is None:
        raise Refused(f"its .nyx is not usable: {found.problems[0]}" + (f" (and {len(found.problems) - 1} more: nyx check {found.path})" if len(found.problems) > 1 else ""))
    config, where, open_ = found.config, found.where(home), 0
    app_key = config.get("code_host", {}).get("secret") if "app" in config.get("code_host", {}) else None
    signs = {}   # each key that is a sign-in Nyx renews, and the account it signs in to
    for table_ in (*config.get("outputs", {}).values(), *config.get("sources", {}).values()):
        if table_["connector"] in renewal.SERVICES:
            signs.setdefault(table_["secret"], state.account_of(table_))
    for key, what in config.get("secrets", {}).items():
        if key in keys.held(home, name):
            continue
        if key in signs:   # it is made by signing in, and never typed
            say(f"  key {key}: not kept. Sign in: nyx connect account {name} {signs[key]}")
            continue
        if key == app_key:   # a private key has many lines, and a prompt takes one
            say(f"  key {key}: not kept. It is the App's private key, kept from its file: nyx key set {name} {key} < the key's file")
            continue
        for form in sorted({KEY_FORMS[one["connector"]] for one in config.get("sources", {}).values() if one.get("secret") == key and one["connector"] in KEY_FORMS}):
            say(f"  key {key}: {form}")
        value = secret(f"{key}, {what} (not shown; nothing typed leaves it out): ") if secret else ""
        if not value:
            say(f"  key {key}: not kept. {what}: nyx connect app {name}")
            continue
        try:
            keys.put(home, name, key, value)
            found_out.append(("key_changed", key))
            say(f"  key {key}: kept, encrypted for this computer and this account")
        except keys.Unavailable as error:
            say(f"  key {key}: can't be kept on this computer: {error}")
    for kind, tables in (("source", config.get("sources", {})), ("output", config.get("outputs", {}))):
        for one, settings_ in tables.items():
            if settings_["connector"] in connectors.LOCAL:
                say(f"  {kind} {one}: on this computer")
                continue
            if settings_["connector"] == nyx.BY_HAND:
                say(f"  output {one}: by hand, at {settings_['location']}: you post it yourself, and it needs no key")
                continue
            try:
                looked_up = kind == "output" and settings_["connector"] == "mcp"
                who = connectors.tool(where, settings_) if looked_up else connectors.check(where, settings_)
                if looked_up:
                    said = f"its server has the tool {settings_['tool']}, and nothing was called"
                    found_out.append(("signed_in", settings_, "its account", "", one))
                elif who:
                    said = f"signs in as {who}"
                    found_out.append(("signed_in", settings_, "its account" if connectors.own(settings_) else who.partition(" (")[0], "", one if kind == "output" else ""))   # without the note, which grows old; what an application's own calls it may be anything
                elif kind == "source":
                    said = f"read: {len(connectors.read(where, settings_))} item(s)"
                    found_out += [("was_read", one, settings_["location"]), ("forget_sign_in", settings_)]   # read, so an earlier refusal is over
                else:
                    said = "not tried: its connector can't say who it signs in as without sending something, so the first effect will show"   # unknown, and said so
            except connectors.NotReady as error:
                said, open_ = f"not connected: {str(error).removeprefix('not connected: ')}", open_ + 1
                if ("secret" in settings_ or kind == "output") and not isinstance(error, connectors.Unsigned) and not connectors.not_ready(where, settings_):   # a key that is missing was not tried, nor one whose renewal waits for what may pass
                    found_out.append(("signed_in", settings_, "", connectors.why(settings_, error), one if kind == "output" else ""))
            except Exception as error:
                said, open_ = f"not connected: it could not be read ({type(error).__name__}); the address, or the key, is not taken", open_ + 1
                if "secret" in settings_ or kind == "output":
                    found_out.append(("signed_in", settings_, "", connectors.why(settings_, error), one if kind == "output" else ""))
            say(f"  {kind} {one}: {said}")
    if "code_host" in config:
        wrong = codehost.not_ready(home, found, home.host())
        github = config["code_host"]["connector"] == "github"
        token = codehost.token_of(home, config) if github and not wrong else None
        wrong = wrong or codehost.unsigned(home, config, token)   # with nothing to sign in with, the code host is not asked
        if not wrong and github:
            status, repo = codehost.ask(codehost.table_of(home, config), token, "GET", f"/repos/{config['repo']}")
            may = (repo or {}).get("permissions", {}) if isinstance(repo, dict) else {}
            wrong = "" if status == 200 and (may.get("push") or "app" in config["code_host"]) else f"the sign-in can't push to {config['repo']}" if status == 200 else f"{config['repo']} can't be read with the sign-in (the code host answered {status}): gh auth login, or its key"
        say(f"  code host: {'not connected: ' + wrong if wrong else 'the token its App made reads ' + config['repo'] + '; whether it may push shows at the first proposal' if 'app' in config['code_host'] else 'the sign-in reads and pushes to ' + config['repo'] if config['code_host']['connector'] == 'github' else 'ready'}")
        open_ += bool(wrong)
    else:
        say("  code host: none named, so a proposal stays a branch of the checkout")
    for line in given(home):
        if line.startswith(f"  {name}: "):
            say("  jobs: " + line[len(f"  {name}: "):])
    return open_


HOST = r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"   # a server's name, or a Bluesky handle: words with dots between them
NAME = r"[A-Za-z0-9_](?:[A-Za-z0-9_.-]*[A-Za-z0-9_])?"
FORMS = "https://<server>/@<name>, or in short @<name>@<instance> for Mastodon and @<name.example.com> for Bluesky at bsky.social; https://x.com/<name> for X; https://graph.facebook.com/<page id> for a Facebook Page, by its number"
# the accounts that can be connected, in the order they are listed: for nyx connect account, and for the page. A network is here once its connector is
NETWORKS = {
    "mastodon": {"title": "Mastodon", "connector": "mastodon", "does": ("read", "post", "figures"), "terms": "",
                 "needs": "https://{server}/settings/applications, New application, with read:accounts read:statuses read:notifications write:statuses, then Your access token"},
    "bluesky": {"title": "Bluesky", "connector": "bluesky", "does": ("read", "post", "figures"), "terms": "",
                "needs": "an app password: https://bsky.app/settings/app-passwords, never the account's own password"},
    "facebook": {"title": "a Facebook Page", "connector": "facebook", "does": ("read", "post", "figures"),
                 "needs": "a Page access token of your own app at https://developers.facebook.com/apps, for this Page, with pages_read_engagement, pages_read_user_content, pages_manage_posts and pages_manage_engagement; one made from a long-lived user token does not run out within hours",
                 "terms": "Meta lets an app work for people with a role on it without App Review; for anyone else Meta must approve it",
                 "asks": (("page", "The Page's number: ", r"[0-9]+"),), "address": "https://graph.facebook.com/{page}",   # one no table names yet is connected by `account`; the tables are for a part that is missing
                 "key": "a Page access token of the Page", "tables": """[sources.{name}-mentions]
connector = "facebook"
location = "https://graph.facebook.com/{page}"
secret = "{name}-key"
personal_data = true

[sources.{name}-figures]
connector = "facebook"
location = "https://graph.facebook.com/{page}/figures"
secret = "{name}-key"

[outputs.{name}]
connector = "facebook"
location = "https://graph.facebook.com/{page}"
max_a_day = 12
disclosure = "Drafted with AI, approved by a person."
secret = "{name}-key"
"""},
    "x": {"title": "X", "connector": "x", "does": ("read", "post", "figures"),
          "needs": "an app of your own at https://console.x.com, with OAuth 2.0 for reading and writing; you then sign in in your browser",
          "terms": "X charges your app for each use, more for a post with a link than for one without: see https://docs.x.com/x-api/getting-started/pricing; it allows an answer only to who wrote to you first, one for each",
          "asks": (("handle", "The account's name, without the @: ", r"[A-Za-z0-9_]{1,15}"),), "address": "https://api.x.com/@{handle}",
          "key": "the sign-in of the account at X, renewed by Nyx", "tables": """[sources.{name}-mentions]
connector = "x"
location = "https://api.x.com/@{handle}"
secret = "{name}-key"
personal_data = true

[sources.{name}-figures]
connector = "x"
location = "https://api.x.com/@{handle}/figures"
secret = "{name}-key"

[outputs.{name}]
connector = "x"
location = "https://api.x.com/@{handle}"
max_a_day = 12
disclosure = "Drafted with AI, approved by a person."
secret = "{name}-key"
"""},
    "tiktok": {"title": "TikTok", "connector": "tiktok", "does": ("figures", "photo drafts"),
               "needs": "an app of your own at https://developers.tiktok.com, with Login Kit for desktop and the rights user.info.basic, user.info.profile, user.info.stats, video.list; you then sign in in your browser. For photos, also the right video.upload and a domain of yours that is verified for the app, where they lie",
               "terms": "TikTok must approve your app and these rights; it takes no post of words alone: Nyx puts photos with their text in your inbox in the TikTok app, as a draft that only you post, five a day at most that you have not posted. For the figures alone, leave the output out",
               "asks": (("handle", "The account's name, without the @: ", r"[A-Za-z0-9_.]{1,24}"),), "address": "https://open.tiktokapis.com/@{handle}",
               "key": "the sign-in of the account at TikTok, renewed by Nyx", "tables": """[sources.{name}-figures]
connector = "tiktok"
location = "https://open.tiktokapis.com/@{handle}/figures"
secret = "{name}-key"

[outputs.{name}]
connector = "tiktok"
location = "https://open.tiktokapis.com/@{handle}"
max_a_day = 3
disclosure = "Drafted with AI, approved by a person."
secret = "{name}-key"
"""},
    "mail": {"title": "a mailbox", "connector": "mail", "does": ("read", "post"), "terms": "",
             "needs": "the mailbox's address and its password as one value, <address>:<password>; where the provider wants an app password, one from its own page, such as https://myaccount.google.com/apppasswords",
             "asks": (("reads", "The server letters are read from, such as imap.example.com: ", HOST), ("sends", "The server letters are sent through, such as smtp.example.com: ", HOST)),
             "key": "the mailbox's address and password, as <address>:<password>", "tables": """[sources.{name}-mentions]
connector = "mail"
location = "imaps://{reads}/INBOX"
secret = "{name}-key"
personal_data = true

[outputs.{name}]
connector = "mail"
location = "smtps://{sends}"
max_a_day = 3
disclosure = "Drafted with AI, approved by a person."
secret = "{name}-key"
"""},
    "rednote": {"title": "RedNote, by hand", "connector": nyx.BY_HAND, "does": ("post",),
                "needs": "your own account there, signed in at https://creator.xiaohongshu.com; Nyx takes no key for it",
                "terms": "it has no interface a program may use: you post each text yourself, after your yes",
                "asks": (), "tables": """[outputs.{name}]
connector = "by-hand"
location = "https://creator.xiaohongshu.com/publish/publish"
max_a_day = 3
disclosure = "Drafted with AI, approved by a person."
"""},
    "youtube": {"title": "YouTube, by hand", "connector": nyx.BY_HAND, "does": ("post",),
                "needs": "your own channel, signed in at https://studio.youtube.com; Nyx takes no key for it",
                "terms": "videos a program uploads stay private until Google has checked that program: you upload the video yourself, and Nyx writes its title and description",
                "asks": (), "tables": """[outputs.{name}]
connector = "by-hand"
location = "https://studio.youtube.com"
max_a_day = 1
disclosure = "Drafted with AI, approved by a person."
"""},
    "reddit": {"title": "Reddit, by hand", "connector": nyx.BY_HAND, "does": ("post",),
               "needs": "your own account there, signed in at https://www.reddit.com; Nyx takes no key for it",
               "terms": "it takes no new programs at its interface since 31 October 2026: you post each text yourself, after your yes; many subreddits have rules on promotion, so read them first",
               "asks": (), "tables": """[outputs.{name}]
connector = "by-hand"
location = "https://www.reddit.com/submit"
max_a_day = 1
disclosure = "Drafted with AI, approved by a person."
"""},
}
PROBES = (("mastodon", "/api/v2/instance"), ("mastodon", "/api/v1/instance"), ("bluesky", "/xrpc/com.atproto.server.describeServer"))   # what each network's server answers to anyone


def account_at(address):
    """An account's address as it is typed: (its network, or None when only its server can say, the server, the name)."""
    for network, service in renewal.SERVICES.items():
        if found := re.fullmatch(service["typed"], address, re.IGNORECASE):
            return network, service["api"], found[1]
        if (found := re.fullmatch(f"https://({HOST})/@([A-Za-z0-9_.-]+)/?", address, re.IGNORECASE)) and found[1].lower() == service["api"]:   # as `sign in again` names it; a name there may begin with a dot
            return network, service["api"], found[2]
    if found := re.fullmatch(f"@({NAME})@({HOST})", address):
        return None, found[2].lower(), found[1]   # often no more than the end of its accounts' names, and the server is elsewhere: it is asked
    if found := re.fullmatch(f"@({HOST})", address):
        return "bluesky", "bsky.social", found[1]
    if found := re.fullmatch(f"https://({HOST})/@({NAME})/?", address, re.IGNORECASE):
        return None, found[1].lower(), found[2]
    if found := re.fullmatch(r"https://graph\.facebook\.com/([0-9]+)/?", address, re.IGNORECASE):
        return "facebook", "graph.facebook.com", found[1]
    raise Refused(f"{address[:200]!r} is no account's address: {FORMS}")


def network_of(server, open=None):
    """Which network a server belongs to, by what it answers to anyone; no key is sent. Refused when it is neither."""
    for network, path in PROBES:
        try:
            with (open or engines.DIRECT.open)(urllib.request.Request(f"https://{server}{path}", headers={"Accept": "application/json", "User-Agent": "nyx"}), timeout=30) as answer:
                found = json.loads(answer.read(2_000_000))
        except urllib.error.HTTPError as error:   # nothing is followed: the key goes to the server that is named, and to no other
            there = urllib.parse.urlsplit(urllib.parse.urljoin(f"https://{server}{path}", error.headers.get("Location") or "")).hostname if error.code in (301, 302, 307, 308) else server
            error.close()
            if there != server:
                raise Refused(f"{server} leads on to {there}: if the account is there, name it as https://{there}/@<name>") from None
            continue
        except (OSError, ValueError, http.client.HTTPException):
            continue
        says = found.get("did" if network == "bluesky" else "version") if isinstance(found, dict) else None   # what each of the two always tells of itself
        if isinstance(says, str) and (network != "bluesky" or says.startswith("did:")):
            return network
    raise Refused(f"{server} answers neither as Mastodon nor as Bluesky; where the server has another name than its accounts, give the https form: {FORMS}")


def same_account(location, address):
    """Whether a location in an application's settings names this account."""
    plain = lambda one: one.strip().rstrip("/").lower().replace(":443/", "/")
    return plain(location) == plain(address)


def signed_in(where, table):
    """Who the key signs in as and what else the check notes of it, or "", by the connector's own check, sealed; Refused
    with the network's own words when it is not taken. The one request is made here and not by connectors.check, which
    may cut the name."""
    try:
        answer = connectors.call(where, table, {"do": "check"})
        who, note = answer.get("as"), answer.get("note")
    except connectors.Ended as error:   # its program's last words, already without the key
        said = re.sub(r"^[\w.]+: ", "", str(error))
        raise Refused(f"the sign-in failed: {said}") from None
    except connectors.NotReady as error:
        raise Refused(str(error)) from None
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise Refused(f"the sign-in failed: {type(error).__name__}") from None
    if not isinstance(who, str) or not who.strip():
        raise Refused("the sign-in failed: the network did not say which account it is")
    plain = lambda text: "".join(letter for letter in text.strip() if letter.isprintable())[:300]
    try:
        key = keys.fetch(where.home, where.app, table["secret"]) if "secret" in table else None
    except (keys.Unavailable, OSError, ValueError) as error:
        raise Refused(f"the sign-in went well, and the key can't be read now: {type(error).__name__}") from None
    if key and any(len(part) >= 8 and part in f"{who} {note}" for part in connectors.pieces(key)):   # a name is told and kept: a server's answer puts no key there
        raise Refused("the sign-in failed: the network answered with the key in the place of a name")
    return plain(who), plain(note) if isinstance(note, str) else ""


def browsed(network, ask, secret, say, halted, acts=True):
    """Sign in to a service whose key Nyx renews, in a browser: the value to keep as its key. Under a stop, also one put on
    while the owner is at the page, the service is asked for nothing. `acts` says that an output uses the key, which may need more rights."""
    service = renewal.SERVICES[network]
    service = {**service, "rights": service["rights"] + (service.get("to_post", ()) if acts else ())}
    say(service["app"].replace("{redirect}", signin.redirect()))
    client = secret("client id (not shown): ").strip()
    if not client:
        raise Refused("no client id was given")
    own = secret("client secret (not shown; nothing typed where the app has none): ").strip()
    if not own and service["needs_secret"]:
        raise Refused("no client secret was given, and an app there has one")
    try:
        return renewal.wrapped(signin.sign_in(network, service, client, own, ask, say, before=halted))
    except signin.Failed as error:
        raise Refused(str(error)) from None


def named_by(location):
    """The account a location names, as (its server, its name), or None when it is no account's address, such as a search or a place below an account's page."""
    try:
        return account_at(location)[1:]
    except Refused:
        return None


def place_of(location):
    """A location as account_at names its account, or as it stands when it names none."""
    named = named_by(location)
    return f"https://{named[0]}/@{named[1]}" if named else location


def to_sign_in(home, name, config, network, address):
    """The tables whose key signs in at this place, one for each key, those that need it first: an account that is posted
    to with one key and read with another needs both."""
    keyed = {}
    for table_ in (*config.get("outputs", {}).values(), *config.get("sources", {}).values()):   # an output first: its trial asks for the right to post too
        if table_["connector"] == network and "secret" in table_ and same_account(place_of(state.account_of(table_)), address):
            keyed.setdefault(table_["secret"], table_)
    return sorted(keyed.values(), key=lambda table_: not renewal.lacks(home, name, table_))


def signed_in_again(home, name, found, tables, who, halted, ask, secret, say):
    """Sign in anew to an account the settings name already, for the first of its tables. The earlier key stands until the
    new one is known to be of the same account: until then the new one is kept beside it, under a name nobody else uses."""
    table_ = tables[0]
    key = table_["secret"]
    every_ = (*found.config.get("outputs", {}).values(), *found.config.get("sources", {}).values())
    if who is None:   # a place that is no account, such as a search: another table of the same key may name the account
        who = next((named[1] for one in every_ if one.get("secret") == key and (named := named_by(state.account_of(one)))), None)
    value = browsed(table_["connector"], ask, secret, say, halted, acts="max_a_day" in table_)
    halted()   # one put on while the service finished the sign-in
    fresh = f"{key}-new-{secrets.token_hex(8)}"   # a name of this run alone, so what is tried is what is kept
    try:
        keys.put(home, name, fresh, value)
        signed, _ = signed_in(found.where(home), {**table_, "location": state.account_of(table_), "secret": fresh})
        if who is not None and signed.lstrip("@").lower() != who.lower():
            raise Refused(f"the key signs in as {signed}, not as {who}")
        if who is None and ask(f"It signs in as {signed}. Is that the account {key} is for? [y/N] ").strip().lower() not in ("y", "yes"):
            raise Refused("it was not confirmed as the right account")
        value = keys.fetch(home, name, fresh)   # as it is now: a token that ends soon was renewed when it was tried
        if value is None:
            raise Refused("the key was dropped while it was tried")
        with renewal.one(home, name, key):
            keys.put(home, name, key, value)
    except renewal.Later as error:
        raise Refused(str(error)) from None
    except (keys.Unavailable, OSError, ValueError) as error:
        raise Refused(f"the key can't be kept on this computer: {error}") from None
    finally:
        with contextlib.suppress(keys.Unavailable, OSError, ValueError):
            keys.drop(home, name, fresh)
    noted(home, name, [("key_changed", key), ("signed_in", table_, signed)])
    left = [one["secret"] for one in tables[1:] if renewal.lacks(home, name, one)]
    return [f"connected: it signs in as {signed}; its key {key} is kept, encrypted for this computer and this account",
            *(f"  its key {one} is not signed in: run the same command again for it" for one in left)]


def source_first(network, who, called):
    """What is said of an account Nyx writes no settings for, while none name it: the settings to add, under this name."""
    row = NETWORKS[network]
    return f"""no settings name this account at {row['title']} yet. To know: {row['terms']}. Add this to .nyx/app.toml, merge it into its main branch, and run the same command again:
under [secrets], which is written once in the file:
{called}-key = "{row['key']}"

{row['tables'].format(name=called, handle=who)}"""


def account(home, name, address, say=print, secret=None, open=None, ask=None):
    """Connect one account at Mastodon, Bluesky or X, or one Facebook Page: its key is kept once it signed in as that
    account, and its settings are committed on a branch of the application's checkout, which only the owner pushes and
    merges. At a service whose key Nyx renews the owner signs in in a browser, and signs in again with the same command.
    One Nyx writes no settings for, such as one at TikTok, is signed in to once they name it.
    Returns what was done and what comes next, in lines; raises Refused when nothing was."""
    import service   # here, not at the top: it reads this module's neighbours
    def halted():
        stop = run.stopped(home, name)
        if stop is not None:   # under a stop nothing is asked of a network
            raise Refused(f"stopped: {stop}")
    halted()
    service.ledger.ready(home.ledger)
    try:
        network, server, who = account_at(address)
    except Refused:   # `sign in again` names a place as the settings do, which may be no account: whether they do is looked up below
        network, server, who = next(((one, renewed_["api"], None) for one, renewed_ in renewal.SERVICES.items() if address.lower().startswith(f"https://{renewed_['api']}/")), (None, None, None))
        if network is None:
            raise
    network = network or next((one for one, renewed_ in renewal.SERVICES.items() if renewed_["api"] == server), None)   # the short form, at a service's one host
    if network in renewal.SERVICES and (ask is None or secret is None):
        raise Refused(f"it signs in in a terminal: nyx connect account {name} {address}")
    if name not in run.applications(home):
        raise Refused(f"no application named {name!r} is listed: nyx add <checkout>")
    found = run.applications(home, fetch=True, only=name).get(name)   # as its remote has it now; where that doesn't answer, as last fetched
    if found is None or found.config is None:
        raise Refused(f"its .nyx is not usable: {found.problems[0] if found else 'it has another name now'}")
    if who is not None:
        address = f"https://{server}/{'' if network == 'facebook' else '@'}{who}"
    if network in renewal.SERVICES:
        tables = to_sign_in(home, name, found.config, network, address)
        if tables:
            return signed_in_again(home, name, found, tables, who, halted, ask, secret, say)
        if who is None:
            raise Refused(f"{address[:200]!r} is no account's address, and the settings of {name} name no such place: {FORMS}")
        if network not in service.ACCOUNTS:   # no settings are written for it, so they come first
            raise Refused(source_first(network, who, service.account_name(found.config, found.files, network, keys.held(home, name))))
    there = next((one for one, table_ in found.config.get("outputs", {}).items() if same_account(table_["location"], address)), None)
    if there:
        raise Refused(f"the output {there} names {address} already: nyx connect app {name} asks for its key and tries it")
    read = next((one for one, table_ in found.config.get("sources", {}).items() if same_account(state.account_of(table_), address)), None)
    if read and "address" in NETWORKS.get(network, {}):   # the list adds the part that is missing
        raise Refused(f"the source {read} reads {address} already. To post there too: nyx connect account, with no address, and choose {NETWORKS[network]['title']} from the list; it shows what to add")
    network = network or network_of(server, open)
    waiting = service.account_waiting(*found.settled, found.config.get("outputs", {}))
    if waiting:   # two made from one main branch would change the same places of app.toml
        raise Refused(f"the branch {waiting} is there already and not merged: merge it first, or remove it with git branch -D {waiting}")
    for kept in ((), keys.held(home, name)):   # first the name it has by its settings alone, whose branch may wait for a merge; then one whose key is no other's
        called, files, wrong = service.account_files(found.files, network, address, kept)
        if files is None:
            raise Refused(wrong)
        branch, key = service.ACCOUNT_BRANCH + called, f"{called}-key"
        try:
            wrong = service.branch_there(found.settled[0], branch)
        except (OSError, subprocess.SubprocessError) as error:
            raise Refused(f"git did not answer: {type(error).__name__}") from None
        if wrong:
            raise Refused(wrong)
    if secret is None:
        raise Refused(f"its key is asked for in a terminal: nyx connect account {name} {address}")
    if network in renewal.SERVICES:
        value = browsed(network, ask, secret, say, halted)
    else:
        say(NETWORKS[network]["needs"].format(server=server))
        value = secret(f"{key}, for {address} (not shown): ")
    if not value:
        raise Refused("no key was given")
    halted()   # one put on while the key was typed
    if key in keys.held(home, name) or service.branch_there(found.settled[0], branch):
        raise Refused(f"another run connected {called} while the key was typed; run this again for one more account")
    fresh = f"{key}-new-{secrets.token_hex(8)}"   # until it is known to be this account's, it has a name that no settings hold
    try:   # the connector reads its key from where keys are kept
        try:
            keys.put(home, name, fresh, value)
        except (keys.Unavailable, OSError, ValueError) as error:
            raise Refused(f"the key can't be kept on this computer: {error}") from None
        signed, note = signed_in(found.where(home), {"connector": network, "location": address, "secret": fresh, "max_a_day": 1})   # tried as the output it will be: the key must have the rights to post too
        if signed.lstrip("@").lower() != who.lower():
            raise Refused(f"the key signs in as {signed}, not as {who}")
        try:
            value = keys.fetch(home, name, fresh)   # as it is now: a token that ends soon was renewed when it was tried
        except (keys.Unavailable, OSError, ValueError) as error:
            raise Refused(f"the key can't be read now: {type(error).__name__}") from None
        if value is None:
            raise Refused("the key was dropped while it was tried")
        latest = run.applications(home).get(name)   # a sign-in takes minutes, and the settings may have changed since
        if latest is None or latest.config is None:
            raise Refused("its settings can't be used any more")
        if latest.files != found.files:
            found, (again, files, wrong) = latest, next((one for one in (service.account_files(latest.files, network, address, held) for held in ((), keys.held(home, name))) if one[0] in (None, called)), (None, None, f"the name {called} was taken meanwhile"))
            if files is None:
                raise Refused(wrong)
        try:
            commit, wrong = service.recorded_branch(home, found, files, {"app": name, "job": "nyx-connect", "stage": "account", "kind": network}, branch,
                                                    message=f"nyx: an account at {service.ACCOUNTS[network][0]}, for its owner to merge", base=found.files)
        except (OSError, subprocess.SubprocessError) as error:
            raise Refused(f"nothing was committed: {type(error).__name__}") from None
        if commit is None:
            raise Refused(wrong)
        mine = key not in keys.held(home, name)
        try:
            if not mine:
                raise Refused(f"a key named {key} was kept meanwhile, and it is left as it is; run this again")
            keys.put(home, name, key, value)
        except BaseException as error:   # Ctrl-C too: the settings without their key would stand in the way of the next try
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                run.git(found.settled[0], "branch", "--quiet", "-D", branch)
            if mine:
                with contextlib.suppress(keys.Unavailable, OSError, ValueError):
                    keys.drop(home, name, key)
            if isinstance(error, (keys.Unavailable, OSError, ValueError)):
                raise Refused(f"the key can't be kept on this computer: {error}") from None
            raise
    finally:
        with contextlib.suppress(keys.Unavailable, OSError, ValueError):
            keys.drop(home, name, fresh)
    noted(home, name, [("key_changed", key), ("signed_in", {"connector": network, "location": address, "secret": key}, signed)])
    first = f"connected: it signs in as {signed}{f' ({note})' if note else ''}; its key is kept, encrypted for this computer and this account"
    import opening   # here, not at the top: it reads this module
    if pathlib.Path(found.settled[0]).resolve() == opening.place(home, name).resolve():   # settings that Nyx keeps: nothing to push, and a press of the owner's switches it on
        return [first, "  nothing is posted yet: in Nyx's window, under Launch, press \"Write the first post\". Each post and each reply then waits for your yes to its exact words"]
    return [first,
            f"  its settings are on the branch {branch} of {found.settled[0]}, one commit on its main branch; nothing was pushed and no pull request is opened",
            *service.branch_steps(found.settled[0], branch, service.origin_repo(found.settled[0])),
            f"  only your merge into the main branch makes it count: then the jobs {called}-posts and {called}-replies run in shadow, and keep what they write on this computer",
            '  mode = "approve" for a job in app.toml, merged like any change, then lets each post wait for your yes']


def picked(question, names, ask, say):
    """One of several names, chosen by its number: its place in the list. Refused when the answer is no number of the list."""
    for number, one in enumerate(names, 1):
        say(f"  {number:>2}  {one}")
    chosen = ask(question).strip()
    if not (chosen.isascii() and chosen.isdigit() and 0 < int(chosen) <= len(names)):
        raise Refused(f"{chosen[:40]!r} is no number of the list")
    return int(chosen) - 1


def place(location):
    """A location in one spelling, so that two ways of writing the same place are found to be one."""
    parts = urllib.parse.urlsplit(location)
    path = parts.path.rstrip("/")
    if parts.scheme == "imaps" and path.lower() in ("", "/inbox"):   # the one mailbox whose name counts in any case (RFC 3501, 5.1), and the one meant when none is named
        path = "/INBOX"
    return parts.scheme, parts.hostname, parts.port or nyx.REACHES.get(parts.scheme), path, parts.query


def guided(home, ask, secret, say=print):
    """Let the person choose what to connect, by number, and take them through it. An account at Mastodon or Bluesky, or a
    Facebook Page no table names yet, is connected as `account` does it; for any other the lines for .nyx/app.toml are shown, and no file is written. Returns
    how many connections are not connected; raises Refused when an answer doesn't fit."""
    import service   # here, not at the top: it reads this module's neighbours
    listed = run.applications(home)
    usable = {name: found for name, found in listed.items() if found.config is not None}
    for name in listed.keys() - usable.keys():
        say(f"{name} is left out, for its .nyx can't be used: nyx check {listed[name].path}")
    if not usable:
        raise Refused("no application that can be used is listed: nyx add <folder | owner/name>")
    question = "Which one, by number? "
    say("What can be connected:")
    network = list(NETWORKS)[picked(question, [f"{row['title']}: {', '.join(row['does'])}" for row in NETWORKS.values()], ask, say)]
    row, names = NETWORKS[network], list(usable)
    if len(names) > 1:
        say("For which application:")
    name = names[picked(question, names, ask, say)] if len(names) > 1 else names[0]
    say(f"It is connected to {name}.")
    stop = run.stopped(home, name)
    if stop is not None:
        raise Refused(f"stopped: {stop}")
    if row["terms"]:
        say(f"To know: {row['terms']}.")
    if "tables" not in row:   # the address decides which of the two networks it is
        for line in account(home, name, ask(f"The account's address, {FORMS}: ").strip(), say, secret, ask=ask):
            say(line)
        return 0
    answers = {}
    for field, asked, pattern in row["asks"]:
        answers[field] = ask(asked).strip()
        if not re.fullmatch(pattern, answers[field]):
            raise Refused(f"{answers[field][:80]!r} is not what was asked for")
    found = run.applications(home, fetch=True, only=name).get(name)   # with what was merged a moment ago
    if found is None or found.config is None:
        raise Refused(f"its .nyx is not usable: {found.problems[0] if found else 'it has another name now'}")
    config, held = found.config, keys.held(home, name)
    there = {(section, table_["connector"], place(table_["location"])): table_ for section in ("sources", "outputs") for table_ in config.get(section, {}).values()}
    called = service.account_name(config, found.files, network, held)
    wanted = [(block, tomllib.loads(block)) for block in row["tables"].format(name=called, **answers).split("\n\n")]
    known = lambda table: next((there.get((section, one["connector"], place(one["location"]))) for section, named in table.items() for one in named.values()), None)
    if row["connector"] == "mail" and any(known(table) for _, table in wanted):   # every mailbox of a provider has one address: only the person knows which this is
        if ask(f"{name} names a mailbox at that server already. Is it the same mailbox? [y/N] ").strip().lower() not in ("y", "yes"):
            there = {}
    missing = [block for block, table in wanted if known(table) is None]
    renews = row["connector"] in renewal.SERVICES   # its key is made by signing in, and never typed
    anew = lambda key: f"nyx connect account {name} {row['address'].format(**answers)}" if renews else f"nyx key set {name} {key}"
    if "address" in row and network in service.ACCOUNTS and len(missing) == len(wanted):   # where none are written for it, the settings are merged first
        for line in account(home, name, row["address"].format(**answers), say, secret, ask=ask):
            say(line)
        return 0
    if not missing:
        say(f"{name} names it already. What it needs: {row['needs']}.")
        for key in sorted({known(table).get("secret") for _, table in wanted} & set(held)):
            say(f"Its key is kept on this computer. To give a new one: {anew(key)}")
        say(f"Each connection of {name}, tried once with nothing sent:")
        return application(home, name, say, secret)
    kept = next((table["secret"] for table in (known(one) for _, one in wanted) if table and "secret" in table), None)   # the part that is there has its key, and the rest signs in with it
    missing = [block.replace(f'"{called}-key"', json.dumps(kept)) for block in missing] if kept else missing
    say(f"1. Get what it needs: {row['needs']}.")
    say(f"2. Add this to .nyx/app.toml of {name}, and merge it into its main branch:")
    if "key" in row and not kept:
        say("under [secrets], which is written once in the file:")
        say(f'{called}-key = "{row["key"]}"')
    say("\n\n".join(block.strip() for block in missing) + "\n")
    if kept in held:   # `nyx connect app` asks only for a key that is not here, and the one that is may lack a right the new part needs
        say(f"3. Its key {kept} is kept on this computer. If step 1 gave you another: {anew(kept)}")
    say(f"{4 if kept in held else 3}. Then: " + (f"{anew(kept)}, which signs you in in your browser" if renews and kept not in held else f"nyx connect app {name}") + (", which tries it" if kept in held else "" if renews else ", which asks for the key and tries it" if "key" in row else ", which says how it stands"))
    say("A job reads or writes there once its reads or makes names it. Nothing was changed.")
    return 0


def watcher(home, address, beat=None):
    """Name the owner's watcher: it is told once, and written to host.toml only when it took that."""
    import ops
    path, text, host = settings(home)
    if not address.startswith("https://"):
        raise Refused("a watcher's address begins with https://")
    wrong = (beat or ops.beat)(type("Tried", (), {"host": lambda self: {**host, "heartbeat": address}, "ledger": home.ledger})())
    if wrong:
        raise Refused(wrong)
    renewed(home, lambda text, host: watched(text, address))
    return f"the watcher took it, and is named in {path}: the loop tells it each minute from its next start"


def watched(text, address):
    """The text of host.toml with this watcher named in it."""
    line, lines = f"heartbeat = {json.dumps(address)}", text.split("\n")
    first = next((number for number, one in enumerate(lines) if one.lstrip().startswith("[")), len(lines))   # a setting of the file itself stands before its first table
    old = next((number for number in range(first) if lines[number].split("=")[0].strip() == "heartbeat"), None)
    if old is None:
        after = next((number + 1 for number in range(first) if lines[number].split("=")[0].strip() == "owner"), 0)
        lines.insert(after, line)
    else:
        lines[old] = line
    return "\n".join(lines)


def lacking(home, name, setting, ready):
    """What a listed engine still needs before it can be asked, or "". Its key is looked for by its name and not read."""
    if name in ready and ("key" not in setting or setting["key"] in keys.held(home, engines.OWNERS)):
        return ""
    return ("its program is not installed" if setting["kind"] != "model" or setting.get("command") else "its table names no address or no model: they are written in host.toml" if name not in ready else "its key is not kept")


def shown(location, path=False):
    """The host an address names, with its path where that is asked for, and never more: an address can carry a password or a token."""
    try:
        parts = urllib.parse.urlsplit(location)
        return (parts.hostname or "") + (parts.path if path else "")
    except ValueError:
        return ""


def found_of(st, app, section, name, table, since):
    """What Nyx's record says of one source or output since a time: (True, as whom or ""), (False, why not), or (None, "") when nothing tells."""
    who, why, at = nothing = ("", "", 0)
    shared, own = st.sign_in(app, table) or nothing, st.sign_in(app, table, name) if section == "outputs" else None
    if section == "sources" or shared[0]:   # that a source was refused says nothing of an output; that its account signed in does, until the output itself was tried
        who, why, at = shared
    if own and own[2] >= since:
        who, why, at = own
    good, wrong = (at if who else 0, who), (0 if who else at, why)
    if section == "sources":
        good = max(good, (st.last_read(app, name, table["location"]) or 0, ""))
        wrong = max(wrong, st.last_failed(app, name, table["location"]) or (0, ""))
        if good[0] >= since and who and at >= since:
            good = (good[0], who)   # read since, and it is known as whom
    last = max((*good, True), (*wrong, False), key=lambda one: one[0])
    return (last[2], last[1]) if last[0] and last[0] >= since else (None, "")


def standing(home, st, app, tables, held):
    """How the sources and outputs that sign in at one place with one key stand, from Nyx's record alone: {"ok": True,
    False, or None when nothing tells, "said": in words, "read": when one of them was last read, or None}. `tables` lists
    them, each as (sources or outputs, its name, its table). All stand well only when each does, and one that failed is
    said first. What was found before the key was last kept says nothing of the key that is there now; a renewal is no new key."""
    key = tables[0][2].get("secret")
    reads = [at for section, name, table in tables if section == "sources" and (at := st.last_read(app, name, table["location"]))]
    told = lambda ok, said: {"ok": ok, "said": said, "read": max(reads, default=None)}
    if key is not None and key not in held:
        return told(False, f"its key {key} is missing")
    since, found = keys.kept_at(home, app, key) if key is not None else 0, {}
    for section, name, table in tables:
        ok, said = found_of(st, app, section, name, table, since)
        found.setdefault(ok, []).append((section, name, said))
    if False in found:
        section, name, why = found[False][0]
        one = f"{'source' if section == 'sources' else 'output'} {name}: " if len(tables) > 1 else ""
        return told(False, one + (f"its key was refused: {why}" if key is not None and connectors.key_refused(why) else f"it can't be used now: {why}"))
    if None in found:
        return told(None, "not tried yet" + (f": {', '.join(name for _, name, _ in found[None])}" if True in found else ""))
    who = next((said for _, _, said in found[True] if said), "")
    return told(True, f"connected as {who}" if who else "connected")


def mends(app, table, stands):
    """The command that goes on with a connection that doesn't stand well: for a sign-in that Nyx renews and that is missing or was refused, signing in."""
    of_the_key = stands["ok"] is False and any(words in stands["said"] for words in ("is missing", "its key was refused", "sign in again"))   # a service that didn't answer, or credits that ran out, is not mended by signing in
    return f"nyx connect account {app} {state.account_of(table)}" if table["connector"] in renewal.SERVICES and of_the_key else f"nyx connect app {app}"


def engine_rows(home, st, host):
    """Each engine host.toml lists, then each one Nyx knows that is not listed there, and how it stands."""
    ready, listed, rows = engines.available(host, home), host.get("engines", {}), []
    for name, setting in [*listed.items(), *((name, setting) for name, setting in KNOWN.items() if name not in listed)]:
        program, rests = setting["kind"] == "coding" or bool(setting.get("command")), False   # with its own sign-in; and whether it has used its month
        if name in listed:
            lacks = lacking(home, name, setting, ready)
            cap, spent = nyx.cap_of(setting), st.asked_since(name, run.month())
            if not lacks and setting["runs"] != "local" and spent >= cap:   # as the guard refuses it
                rests = bool(cap)
                ok, said = False, f"it has used its {cap} run{'' if cap == 1 else 's'} for this month. It starts again on {run.begins_again()}" if cap else "it has no monthly_cap in host.toml, and without one it is never asked"
            else:
                ok, said = (False, f"not connected: {lacks}") if lacks else (True, "ready")
        else:
            ok, said = None, "not listed" + ("; its program is installed" if program and shutil.which(setting["command"][0]) else "")
        rows.append({"name": name, "listed": name in listed, "ok": ok, "said": said, "rests": rests, "command": f"nyx connect engine {name}",
                     "does": ("a model: it answers, plans and writes" if setting["kind"] == "model" else "a coding agent: it changes files") + (", on this computer" if setting["runs"] == "local" else ", outside this computer")
                             + ("; strong: for the jobs that plan, design or decide" if setting.get("strong") else ""),
                     "needs": HOW[name] if name in KNOWN and ("key" in KNOWN[name]) == ("key" in setting) else f"an API key, kept under the name {setting['key']}" if "key" in setting
                              else f"its program, {(setting.get('command') or ['none named'])[0]}" if program else "no key",
                     "terms": "its maker charges for what it is asked" if "key" in setting else "",
                     "counted": setting["runs"] != "local", "asked": st.last_asked(name), "own": own_connectors(setting) if name in listed else ""})   # an asking of an engine on this computer is not noted: when it was is not known
    return rows


ELSEWHERE = "elsewhere"   # an output through a connector that has no row in NETWORKS


def network_at(table):
    """The row of NETWORKS a source or an output belongs to, or None. Those posted by hand have one connector, so they are told apart by the site their address is at."""
    for network, row in NETWORKS.items():
        if row["connector"] == nyx.BY_HAND:
            site = ".".join(shown(tomllib.loads(row["tables"].format(name="one"))["outputs"]["one"]["location"]).split(".")[-2:])
            if table["connector"] == nyx.BY_HAND and f".{shown(table['location'])}".endswith(f".{site}"):
                return network
        elif row["connector"] == table["connector"]:
            return network
    return None


def connections(home, app=None):
    """What can be connected and how each stands, as Nyx last recorded it: {"problem", "engines", "accounts", "reads"}.
    With `app`, the accounts and what is read are that application's alone. No network is asked for it and no key's value is read."""
    try:
        host = usable(home)
    except Refused as error:
        return {"problem": str(error), "engines": [], "accounts": [], "reads": []}
    applications = {name: found for name, found in run.applications(home).items() if app in (None, name)}
    accounts, reads = {network: [] for network in (*NETWORKS, ELSEWHERE, None)}, []   # None: posted by hand at a place that has no row
    st = home.state()
    try:
        rows = engine_rows(home, st, host)
        for name, found in applications.items():
            line = {"app": name, "name": None, "does": "", "needs": "", "terms": "", "place": "", "read": None}   # of the application as a whole, not of one source
            if found.config is None:
                reads.append(line | {"ok": False, "said": f"its .nyx is not usable: {found.problems[0]}", "command": f"nyx check {found.path}"})
                continue
            config, held, together = found.config, keys.held(home, name), {}
            for section in ("sources", "outputs"):
                for one, table_ in config.get(section, {}).items():
                    network = network_at(table_)
                    if network is None and section == "outputs" and table_["connector"] not in (nyx.BY_HAND, *connectors.LOCAL):
                        network = ELSEWHERE
                    if (network or table_["connector"] == nyx.BY_HAND) and (section == "outputs" or "secret" in table_):   # a source without a key signs in nowhere
                        together.setdefault((network, state.account_of(table_), table_.get("secret")), []).append((section, one, table_))
            for (network, account_, _), tables in together.items():
                by_hand = tables[0][2]["connector"] == nyx.BY_HAND
                stands = {"ok": None, "said": "you post it yourself, and it needs no key", "read": None} if by_hand else standing(home, st, name, tables, held)
                accounts[network].append({"app": name, "place": shown(account_, path=True), "names": [one for _, one, _ in tables], **stands,
                                          "command": "" if stands["ok"] or by_hand else mends(name, tables[0][2], stands)})
            for one, table_ in config.get("sources", {}).items():
                stands, local, key = standing(home, st, name, [("sources", one, table_)], held), table_["connector"] in connectors.LOCAL, table_.get("secret")
                reads.append({"app": name, "name": one, "does": f"read through {table_['connector']}", "needs": f"its key {key}: {config['secrets'][key]}" if key is not None else "no key", "terms": "",
                              "place": table_["location"] if local else shown(table_["location"]), **stands, "command": "" if stands["ok"] or local else mends(name, table_, stands)})
            if not config.get("sources"):
                reads.append(line | {"ok": None, "said": "it names no source", "command": ""})
    finally:
        st.db.close()
    listed = [{"name": network, "title": row["title"], "does": row["does"], "needs": row["needs"].format(server="<server>"), "terms": row["terms"], "accounts": accounts[network]} for network, row in NETWORKS.items()]
    if accounts[ELSEWHERE]:
        listed.append({"name": ELSEWHERE, "title": "another service", "does": ("act",), "needs": "what its output's table names, a server that speaks MCP or a connector of the application's own", "terms": "", "accounts": accounts[ELSEWHERE]})
    if accounts[None]:
        listed.append({"name": nyx.BY_HAND, "title": "another place, by hand", "does": ("post",), "needs": "your own account there; Nyx takes no key for it", "terms": "", "accounts": accounts[None]})
    return {"problem": "", "engines": rows, "accounts": listed, "reads": reads}


def own_connectors(setting):
    """What is said of a listed engine whose command starts `claude`, through another program such as `env` too, without
    the word that keeps the owner's own connectors out, or "". Its `looks` don't count: they are added for some of its work alone."""
    words = setting.get("command") or []
    task = next((place for place, word in enumerate(words) if "{task}" in word), len(words))
    after = next((words[place + 1:] for place, word in enumerate(words[:task]) if pathlib.PurePath(word).name == "claude"), None)
    if after is None or STRICT in after[:after.index("--") if "--" in after else None]:   # its own words alone: a word before it is another program's, and one after -- is no option
        return ""
    return f"The connectors of your own Claude account come with it, past Nyx's guard: add \"{STRICT}\" right after \"claude\" in its command in host.toml to end that."


def state_of(home, engines_alone=False):
    """Everything outside Nyx that this computer's settings name or could name, and what each still needs: lines to
    read, each with the one command that finishes it. Nothing is asked of any network for it. With `engines_alone`, what needs no key read."""
    try:
        host = usable(home)
    except Refused as error:
        return [f"settings   {error}"]
    ready, lines = engines.available(host, home), []
    for name, setting in host.get("engines", {}).items():
        about = f"{setting['kind']} · {setting['runs']}" + (" · strong" if setting.get("strong") else "")
        why, own = lacking(home, name, setting, ready), own_connectors(setting)
        own = own and f" {own}"   # before the command, which ends the line
        if not why:
            lines.append(f"engine     {name:<18} {about} · listed.{own} To try it: nyx connect engine {name}")
        else:
            lines.append(f"engine     {name:<18} {about} · NOT CONNECTED: {why}.{own} nyx connect engine {name}")
    installed = [name for name, setting in KNOWN.items() if name not in host.get("engines", {}) and setting.get("command") and shutil.which(setting["command"][0])]
    for name in installed:
        lines.append(f"engine     {name:<18} not listed; its program is installed. nyx connect engine {name}")
    others = [name for name, setting in KNOWN.items() if name not in host.get("engines", {}) and name not in installed]
    if others:
        lines.append(f"engine     not listed: {', '.join(others)}. nyx connect engine <name>")
    if engines_alone:
        return lines
    for name, found in run.applications(home).items():
        if found.config is None:
            lines.append(f"app        {name:<14} NOT USABLE: {found.problems[0]}" + (f" (and {len(found.problems) - 1} more)" if len(found.problems) > 1 else "") + f". nyx check {found.path}")
            continue
        config, held = found.config, keys.held(home, name)
        missing = [key for key in config.get("secrets", {}) if key not in held]
        signs = {table_["secret"]: table_ for table_ in (*config.get("sources", {}).values(), *config.get("outputs", {}).values()) if table_["connector"] in renewal.SERVICES}
        lost = [why.removeprefix("not connected: ") for key, table_ in signs.items() if key not in missing and (why := renewal.lacks(home, name, table_))]   # held, and of no use: it names the command that signs in again
        reaches = [one for tables in (config.get("sources", {}), config.get("outputs", {})) for one, table_ in tables.items() if table_["connector"] not in (*connectors.LOCAL, nyx.BY_HAND)]
        wrong = codehost.not_ready(home, found, host) if "code_host" in config else ""
        needs = ([f"{len(missing)} key(s) not kept ({', '.join(missing)})"] if missing else []) + lost + ([f"code host: {wrong}"] if wrong else [])
        has = ([f"{len(reaches)} source(s) and output(s) at a network"] if reaches else []) + ([] if wrong else ["code host ready" if "code_host" in config else "no code host named"])
        lines.append(f"app        {name:<14} " + ("NOT CONNECTED: " + "; ".join(needs) + ". " if needs else "") + ("; ".join(has) + ". " if has else "") + f"To try each: nyx connect app {name}")
        lines += [f"by hand    {name:<14} {one}: you post it yourself at {table_['location']}; it needs no key" for one, table_ in config.get("outputs", {}).items() if table_["connector"] == nyx.BY_HAND]
        if not any(one["connector"] not in (*connectors.LOCAL, nyx.BY_HAND) for one in config.get("outputs", {}).values()):
            lines.append(f"account    {name:<14} To post from an account at Mastodon, Bluesky or X, or a Facebook Page: nyx connect account {name} <address>")
    import service   # here, not at the top: it reads this module's neighbours
    lines += [f"month      {line}" for line in service.cost_lines(home)]
    lines.append("watcher    " + (f"named: {urllib.parse.urlsplit(host['heartbeat']).hostname}" if "heartbeat" in host else "none named, so a silent Nyx is noticed by nobody. nyx connect watcher <https address>"))
    return lines
