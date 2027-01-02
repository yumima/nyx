# SPDX-License-Identifier: AGPL-3.0-only
"""Operating Nyx itself: set it up, add an application, copy its record away and bring it back, update it. See docs/DESIGN.md, section 15."""
import contextlib
import fcntl
import functools
import gzip
import io
import json
import os
import pathlib
import re
import shlex
import shutil
import signal
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import zlib

import engines
import ledger
import nyx
import state

MAC = sys.platform == "darwin"
AGENT = "io.github.yumima.nyx"   # the name macOS knows the loop by


def init(home, owner):
    """Write this computer's settings. Never changes ones that are already there."""
    home.config.mkdir(parents=True, exist_ok=True)
    home.data.mkdir(parents=True, exist_ok=True)
    home.config.chmod(0o700)
    home.data.chmod(0o700)
    host, wrote = home.config / "host.toml", []
    if not host.exists():
        if nyx.host_problems({"owner": owner}):
            return [], ["name the owner's account: nyx init <account>"]
        text = (f"owner = {json.dumps(owner)}\n# heartbeat = \"https://…\"   # your watcher: each minute the loop tells it the time, the ledger's newest hash and when the last cycle ended\n# builds_at_once = 2   # the most builds and test runs at the same time here; Nyx starts fewer while this computer is busy\n\n# An engine a job may use. A model is anything that answers chat completions on this computer.\n"
                        '# [engines.local]\n# kind = "model"\n# runs = "local"\n# url = "http://127.0.0.1:11435"\n# model = "the model\'s name"\n'
                        '\n# A model outside this computer: an https address, the name of its key and a monthly cap, counted in askings.\n'
                        '# nyx connect engine <name> does all of it for these three: asks for the key, tries the model, then writes its table here.\n'
                        '# price = [in, out], what a million tokens cost there, lets nyx report say what a month cost.\n'
                        '# By hand: keep the key with nyx key set engines <name>. It works only where the application lets its data leave.\n'
                        '# strong = true marks your strongest: the jobs that plan, design or decide are done only by such an engine,\n'
                        '# and the spelled-out work goes to the others first.\n'
                        '# [engines.grok]\n# kind = "model"\n# runs = "outside"\n# monthly_cap = 200\n# url = "https://api.x.ai"\n# model = "the model\'s name"\n# key = "grok"\n'
                        '# [engines.gemini]\n# kind = "model"\n# runs = "outside"\n# monthly_cap = 200\n'
                        '# url = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"\n# model = "the model\'s name"\n# key = "gemini"\n'
                        '# [engines.claude]\n# kind = "model"\n# runs = "outside"\n# monthly_cap = 200\n# speaks = "messages"\n# url = "https://api.anthropic.com"\n# model = "claude-opus-5-6"\n# key = "claude"\n# strong = true\n'
                        '\n# A job that changes files is given a coding agent when one is listed, and otherwise the first model, by Nyx\'s own hand.\n'
                        '# [engines.agent]\n# kind = "coding"\n# runs = "local"\n# command = ["the-agent", "{folder}", "-p", "{task}"]\n# sealed = true\n')
        whole = host.with_name(".host.toml.new")   # written beside it and then given its name: settings cut short would be neither usable nor written again
        try:
            whole.write_text(text, encoding="utf-8")
            whole.replace(host)
        except OSError:
            whole.unlink(missing_ok=True)
            raise
        wrote.append(host)
    apps = home.config / "apps"
    if not apps.exists():
        apps.write_text("", encoding="utf-8")
        wrote.append(apps)
    return wrote, []


SILENT = 26 * 3600   # seconds without a cycle that came to its end, after which the watcher is told nothing
CATCHING_UP = 6 * 3600   # seconds a loop that just started is given for its first cycle, which does all that fell due while the computer was off


def beat(home, send=None, cycle=None):
    """Tell the owner's watcher that Nyx is running: the time, the ledger's newest hash and `cycle`, the time the last
    cycle came to its end or None when none is known, and nothing of any application. Returns "" when it was told or the
    owner named no watcher, else why it wasn't. A watcher that hears nothing for a few minutes knows Nyx is silent; one
    that keeps the hashes can show a ledger that was rewritten."""
    host = home.host() or {}   # settings that are not usable name no watcher
    if "heartbeat" not in host:
        return ""
    def post(url, body):
        import urllib.request
        with engines.DIRECT.open(urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=15):
            pass
    try:
        (send or post)(host["heartbeat"], {"at": int(time.time()), "head": ledger.head(home.ledger), "cycle": cycle})
        return ""
    except Exception as error:
        return f"the watcher was not told: {str(error)[:120] if isinstance(error, OSError) else type(error).__name__}"   # any other can repeat the address, which can carry a password


def pulse(home, send=None, started=0):
    """Tell the watcher, as beat does, only while cycles come to their end: a loop whose every cycle fails is not a
    running Nyx, and the watcher hears silence. Where no cycle ever ended, the 26 hours count from the first time this
    was asked. A loop that `started` a short while ago is still catching up, and with no application there is no cycle to
    wait for: then it is told. What can't be read is not said to be well."""
    if "heartbeat" not in (home.host() or {}):
        return ""
    try:
        st, now = home.state(), int(time.time())
        try:
            cycle = st.said_of("cycle")
            if cycle is None and st.said_of("cycle/awaited") is None:
                st.say("cycle/awaited", str(now))
            since = int(cycle or st.said_of("cycle/awaited"))
        finally:
            st.db.close()
    except Exception as error:
        return f"the watcher was not told: when the last cycle ended can't be read ({type(error).__name__})"
    try:
        silent = abs(now - since) > SILENT and now - started > CATCHING_UP and nyx.app_paths(home.config / "apps")   # far ahead is no better than far behind: it was written by a clock that was wrong
    except Exception as error:
        return f"the watcher was not told: the list of applications can't be read ({type(error).__name__})"
    if silent:
        return "the watcher is not told: no cycle came to its end in the last 26 hours"
    return beat(home, send, None if cycle is None else since)


def beating(home, say, over, every=60, beat=None):
    """Tell the watcher each minute until `over` is set, beside the loop and not within it: a job that
    takes half an hour is not a silent Nyx. What stands in the way is said when it changes, not each minute."""
    beat = beat or functools.partial(pulse, started=int(time.time()))
    def keep():
        was, ended = "", False
        while not ended:
            missed = beat(home)
            if missed != was:
                say(f"heartbeat: {missed or 'the watcher is told again'}")
            was, ended = missed, over.wait(every)
    made = threading.Thread(target=keep, daemon=True)
    made.start()
    return made


GAP = 180   # seconds without a round of the loop that are no more than a start anew


def loop_said(home, do):
    """Something noted of the loop itself, with the record. None is made where there is none, and no trouble with it ends the loop or keeps it from ending."""
    if not (home.data / "state.db").exists():
        return
    with contextlib.suppress(sqlite3.Error, OSError, ValueError, TypeError):
        st = home.state()
        try:
            with st.whole():
                do(st)
        finally:
            st.db.close()


def noted_time(st, about):
    """What the loop noted of itself, or None where it is not there or can't be read."""
    try:
        return json.loads(st.said_of(about) or "null")
    except ValueError:
        return None


SLEPT = "this computer slept, stood still or had its clock set"


def alive(home):
    """The loop runs at this moment. Where longer than GAP went by since it last said so, though it is the same loop, the computer slept. That is kept apart, as `slept`: it is no news, and takes no place from words about an end."""
    def told(st):
        last, now = noted_time(st, "alive"), time.time()
        if isinstance(last, float) and now - last > GAP:
            st.say("slept", json.dumps([last, now, SLEPT]))
        st.say("alive", json.dumps(now))
    loop_said(home, told)


def ended(home, by, whose=None):
    """The loop ended: `by` is "owner", or why as far as that is known, or "". Said by whoever knows more, it takes the place of what the loop itself said; "" takes the place of no word on this same loop said since it last ran, and that of a word on another: that one's end says nothing of this one's. `whose` are the programs the word is of, this one by itself: the loop, and the window it ended with."""
    whose = [os.getpid()] if whose is None else whose
    def told(st):
        end, last = noted_time(st, "loop ended"), noted_time(st, "alive")
        if by or not (isinstance(end, list) and len(end) == 3 and end[1] and set(whose) & set(end[2]) and isinstance(last, float) and end[0] >= last):
            st.say("loop ended", json.dumps([time.time(), by, whose]))
    loop_said(home, told)


def came_back(home):
    """The loop starts: where it had not been running for longer than GAP and its owner had not ended it, that is kept as `away`, [since, until, why or ""], for `service.not_running`.
    Where the last time noted lies ahead by more than that, the clock was set back meanwhile: since when is not known then, None, and never taken for no time at all."""
    def told(st):
        since, end, now, by = noted_time(st, "alive"), noted_time(st, "loop ended"), time.time(), ""
        st.unsay("loop ended")
        st.say("alive", json.dumps(now))
        if not isinstance(since, float):   # it never ran, or that can't be read
            return
        if isinstance(end, list) and len(end) == 3 and isinstance(end[0], float) and end[0] >= since:   # an older one is of an earlier run
            since, by, _ = end
        if by == "owner":
            st.unsay("away")
        elif abs(now - since) > GAP:   # a clock is set back by a second at any time
            st.say("away", json.dumps([None if since > now else since, now, by]))
    loop_said(home, told)


def loop(home, say, every=60, start=None, sleep=None):
    """Keep Nyx running. Each minute, every application that is not being worked on is given a program of its own,
    `nyx run --due <application>`, which does that application's due jobs and ends: so a long task of one application
    holds up no other. Beside it goes `nyx suggest --due <application>`, which asks for advice: an engine may take its
    time over that, and no work waits for it. And `nyx suggest --goals <application>`, which checks a goal whose tasks are over: the
    tests are run and the project is read for that, and nothing that waits for a yes or a merge stands behind it. And
    `nyx run --asked <application>`, which gives what a person asked to its job at once, whatever else is being worked on. And
    `nyx run --places <application>`, which opens a change that waits for a place among the open pull requests once there is one. However the loop ends, it ends the programs it started, and each of them stops what it started."""
    import run
    def program(name, *words):
        import desktop   # as the window starts its loop: the program ends when this one is gone, however that went
        return desktop.tied([sys.executable, str(pathlib.Path(__file__).with_name("nyx.py")), *(words or ("run", "--due")), name], home=home, stdin=subprocess.DEVNULL)
    start, sleep, started = start or program, sleep or time.sleep, {}
    running, by = marked(home, "loop"), ""
    try:
        came_back(home)
        while True:
            alive(home)
            try:
                names = list(run.applications(home))
            except Exception as error:   # the loop outlives a list it can't read
                say(f"the applications can't be listed: {type(error).__name__}; trying again in a minute")
                names = []
            for name in names:
                for words in ((), ("run", "--asked"), ("run", "--places"), ("suggest", "--due"), ("suggest", "--goals")):
                    if (name, words) not in started or started[name, words].poll() is not None:   # one at work is left to it
                        started[name, words] = start(name, *words)
            sleep(every)
    except KeyboardInterrupt:
        by = "owner"
        raise
    finally:
        ended(home, by)   # first: what it waits for below can take longer than it is given
        for one in started.values():
            if one.poll() is None:
                one.terminate()
        for one in started.values():
            try:
                one.wait(timeout=60)
            except subprocess.TimeoutExpired:
                one.kill()
        running.close()


def program():
    return pathlib.Path(nyx.__file__).resolve().parent


def marked(home, what):
    for line in settled(home):
        print(line, file=sys.stderr)
    return state.marked(home.data, what, program())


BEFORE = "before-update.tar.gz"   # in Nyx's data folder: the settings and the record as they were before the newest update, one copy, which the next one replaces
REPLACED = "before-recover."   # a folder of that name and the time: what was there when that copy was brought back


LEFT = {   # what an earlier version kept in Nyx's two folders, and this one has no use for
    "config": ("nyx.service", "nyx.service.old", f"{AGENT}.plist"), "data": ("now.json",),
}
BROWSERS_OWN = {   # what the window's browser wrote under Nyx's name in the account's folders, the first of which is where the installer puts the program
    ".local/share": ("databases", "deviceidhashsalts", "hsts-storage.sqlite", "itp", "localstorage", "mediakeys", "serviceworkers", "storage"),
    ".cache": ("CacheStorage", "WebKitCache", "applications", "mediacache"),
}


def at_work(home):
    """Does another program of Nyx work on this home, a window among them?"""
    import desktop
    return runs(home, "loop") or runs(home, "open") or desktop.opened(home)


def settled(home):
    """Leave in Nyx's folders only what this version uses, before it begins to work there. What an earlier version left is
    known by its name: anything else stays, the record and the settings above all. Nothing is touched while another
    program of Nyx, which may be of that earlier version, works on this home: the next start does it. Returns lines to say; what can't be done is left, and never keeps Nyx from starting."""
    if at_work(home):
        return []
    gone = []
    def drop(path):
        if not path.is_symlink() and path.exists():
            with contextlib.suppress(OSError):
                shutil.rmtree(path) if path.is_dir() else path.unlink()
                gone.append(path)
    if not os.path.lexists(loop_file()):   # a service that is there may be a link to the file in Nyx's folder
        for name in LEFT["config"]:
            drop(home.config / name)
    for name in LEFT["data"]:
        drop(home.data / name)
    state.unmarked(home.data)
    if home.data.resolve() == pathlib.Path.home().resolve() / ".local/state/nyx" and not MAC:   # the account's own home, and no other that lies elsewhere
        for top, names in BROWSERS_OWN.items():
            for name in names:
                drop(pathlib.Path.home() / top / "nyx" / name)
    lines = [f"removed, as this version has no use for it: {path}" for path in gone]
    for step in (unlisted, let_go):   # each by itself: the second is tried again at the next start where it could not be done
        try:
            lines += step(home, pathlib.Path(__file__).resolve().parent)
        except (OSError, ValueError, RuntimeError, sqlite3.Error, state.Busy):   # a list or a record that can't be read or written now: whoever needs it says so
            continue
    return lines


def migrated(home):
    """Bring what the owner has here to this version: the record gains what this version keeps, with every row it had, and
    Nyx's folders lose what only an earlier one used. Returns (lines to say, ok); what can't be read is said, and left as it is."""
    path, lines = home.data / "state.db", []
    if path.exists():
        try:
            backup(home, home.data / BEFORE, patient=True)   # before anything is changed
        except (OSError, sqlite3.Error, ledger.Broken, state.Busy) as error:
            return [f"no copy of your record could be made, so it was left as it is: {error}"], False
        lines.append(f"a copy of your settings and record as they were: {home.data / BEFORE}; to go back to it, with Nyx closed: nyx recover {shlex.quote(str(home.data / BEFORE))}")
    lines += ["Nyx is at work, so what only an earlier version used is removed when it is next started"] if at_work(home) else settled(home)
    if not path.exists():
        return lines, True
    def held():
        with contextlib.closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as db:
            return {name: db.execute(f'select count(*) from "{name}"').fetchone()[0] for (name,) in db.execute("select name from sqlite_master where type = 'table'").fetchall()}
    try:
        with state.lock(home.data, patient=True):   # nothing is written while it is counted
            before = held()
            state.State(path).db.close()   # it gives an older record the tables and columns it lacks
            after = held()
            with contextlib.closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as db:
                sound = db.execute("pragma quick_check").fetchone()[0] == "ok"
    except (OSError, sqlite3.Error, state.Busy) as error:
        return [*lines, f"your record was not moved to this version, and stays as it is: {error}. It is moved when Nyx is next started"], False
    fewer = [name for name, count in before.items() if after.get(name, -1) < count]
    wrong = ledger.verify(home.ledger) if home.ledger.exists() else []
    if fewer or not sound or wrong:
        return [*lines, "your record is not whole: " + (f"rows are missing in {', '.join(fewer)}" if fewer else "its file is damaged" if not sound else wrong[0])], False
    return [*lines, f"your record is this version's now, with all it held: {after.get('items', 0)} items, {after.get('lessons', 0)} lessons" + ("; the ledger verifies" if home.ledger.exists() else "")], True


def brought(home, script):
    """`migrated`, by the version that is now in place: this program is still the earlier one."""
    try:
        done = subprocess.run([sys.executable, str(script), "update", "--migrate"], capture_output=True, text=True, errors="replace", timeout=300, stdin=subprocess.DEVNULL,
                              cwd=pathlib.Path.home(), env={**os.environ, "NYX_CONFIG": str(home.config.resolve()), "NYX_DATA": str(home.data.resolve())})
    except (OSError, subprocess.SubprocessError) as error:
        return [f"your record was not moved to this version: {type(error).__name__}. It is moved when Nyx is next started"], False
    return done.stdout.splitlines() or (["your record was not moved to this version; it is moved when Nyx is next started"] if done.returncode else []), done.returncode == 0


def is_no_application(here):
    """Does the program's own folder hold a Nyx without settings of an application? Someone's own Nyx, whose main branch may hold settings of theirs, does not."""
    code, held, _ = asked("git", "--no-optional-locks", "-C", here, "ls-tree", "--name-only", "HEAD", ".nyx")
    return code == 0 and not held.strip() and (bool(OWN_REPOSITORY.fullmatch(asked("git", "-C", here, "config", "--get", "remote.origin.url")[1].strip())) or nyx.on_main(here) == {})


def unlisted(home, here):
    """Take the program's own folder off the list of applications where it holds no settings: whoever has Nyx has a
    program, and not an application of its maintainer's. One whose settings are kept apart stays."""
    apps = home.config / "apps"
    if here not in [one.resolve() for one in nyx.app_paths(apps)] or nyx.settings_folder(here, apps) != here or not is_no_application(here):
        return []
    lines = apps.read_text(encoding="utf-8").splitlines()
    whole = apps.with_name("apps.new")   # beside it, then given its name: a list cut short would lose applications
    whole.write_text("".join(f"{line}\n" for line in lines if line.startswith("#") or not line.strip() or pathlib.Path(line.strip()).expanduser().resolve() != here), encoding="utf-8")
    whole.replace(apps)
    return [f"{here} is Nyx itself and has no settings of an application, so it is not listed as one any more"]


ITSELF = "nyx"   # what Nyx is called where it was an application of its own


def let_go(home, here):
    """Close what Nyx left open as an application, so that it is not shown as one that is gone. Its record stays, and nothing outside is touched."""
    import run, service
    if not (home.data / "state.db").exists():
        return []
    with state.lock(home.data):
        st = home.state()
        try:
            left = [item for item in st.items(*service.OPEN, run.UNKNOWN, app=ITSELF) if item["status"] != run.UNKNOWN or service.doubtful(item)]
            if not left or not service.unlisted(run.applications(home), ITSELF) or not is_no_application(here):
                return []
            for item in left:
                service.left_behind(home, st, item, "nyx")
        finally:
            st.db.close()
    return [f"{len(left)} item(s) that waited for Nyx as an application are let go; they stay in the record"]


def runs(home, what, own=False):
    """Is a program with this mark at work on this home, however it was started? With `own`, only one of this copy of Nyx."""
    return state.marks(home.data, what, program() if own else None)


COMMAND = "# Nyx's own command: written by `nyx install`, and written over by it."


def command(folder=None):
    """Make `nyx` a command of this account: a small file in ~/.local/bin that starts this Nyx. Returns (its path, problems).
    A file of that name that Nyx didn't write is left as it is."""
    import shlex
    where = (pathlib.Path(folder) if folder else pathlib.Path.home() / ".local/bin") / "nyx"
    if (where.exists() or where.is_symlink()) and not (where.is_file() and not where.is_symlink() and COMMAND in where.read_text(errors="replace")):
        return where, [f"{where} is there and is not Nyx's own; move it away first"]
    where.parent.mkdir(parents=True, exist_ok=True)
    script = pathlib.Path(__file__).resolve().with_name("nyx.py")
    where.write_text(f"#!/bin/sh\n{COMMAND}\nexec {shlex.quote(sys.executable)} {shlex.quote(str(script))} \"$@\"\n")
    where.chmod(0o755)
    return where, []


def add(home, checkout, kept=None):
    """List one more application, if its .nyx is usable. `kept` is another folder that holds its .nyx, a git repository of the owner's
    own, for an application whose repository is public; one that is listed already is given it. Returns (its settings or None, problems)."""
    checkout, apps = pathlib.Path(checkout).expanduser().resolve(), home.config / "apps"
    def touch(one, other): return one == other or one in other.parents or other in one.parents
    others = {one.resolve(): nyx.settings_folder(one.resolve(), apps).resolve() for one in nyx.app_paths(apps) if one.resolve() != checkout}
    for place in (checkout, home.data.resolve(), *others) if kept else ():   # what an agent works on would hold rules, its own or another's
        if touch(kept, place):
            return None, [f"{kept} must lie outside {place}, and not around it"]
    for one, its in others.items():
        if its != one and touch(its, checkout):
            return None, [f"{checkout} holds the settings of {one}, or lies in them: {its}"]
    if kept and nyx.KEPT in f"{checkout}{kept}":
        return None, [f"the name of a folder that holds {nyx.KEPT!r} can't be listed"]
    settings = kept or nyx.settings_folder(checkout, apps)
    found = nyx.problems(checkout, kept=settings)
    if found:
        return None, found
    if kept and nyx.on_main(kept) is None:
        return None, [f"{kept} is not a git repository with a main branch"]
    if nyx.on_main(settings) == {}:   # on disk alone, on the branch of a draft perhaps: no job would ever read it there
        return None, ["its .nyx is in this folder and not on its main branch, as last fetched: commit or merge it there first"]
    config = nyx.load(nyx.read_folder(settings))[0]
    listed = apps.read_text(encoding="utf-8").splitlines() if apps.is_file() else []
    here = [line for line in listed if line.strip() and not line.startswith("#") and pathlib.Path(line.strip().partition(nyx.KEPT)[0]).expanduser().resolve() == checkout]   # however its line spells it
    if not here or kept:
        for other in (one for one in nyx.app_paths(apps) if one.resolve() != checkout):   # two of one name would each be judged by the other's settings, so neither would work any more
            held = nyx.load(nyx.on_main(nyx.settings_folder(other, apps)) or {})[0]
            if held and held["name"] == config["name"]:
                return None, [f"an application named {config['name']} is listed already, at {other}; each needs its own name, so nothing was changed"]
        home.config.mkdir(parents=True, exist_ok=True)
        apps.write_text("".join(line + "\n" for line in [*(line for line in listed if line not in here), f"{checkout}{nyx.KEPT}{kept}" if kept else str(checkout)]), encoding="utf-8")
    return config, []


REPOSITORY = re.compile(r"(?:https://([A-Za-z0-9][A-Za-z0-9.-]*)/)?([A-Za-z0-9][A-Za-z0-9_.-]*)/([A-Za-z0-9_][A-Za-z0-9_.-]*?)(?:\.git)?/?")


def repository(text):
    """A repository at a code host, written owner/name or as an https address: (its https address, the name of its folder, \"\"),
    or (None, None, why). Nothing else is taken: no option, no file path, no other kind of address, no sign-in in the address."""
    found = REPOSITORY.fullmatch(text) if isinstance(text, str) else None
    if not found:
        return None, None, f"{str(text)[:80]!r} is not a repository: write owner/name, or https://host/owner/name"
    host, owner, name = found.groups()
    return f"https://{host or 'github.com'}/{owner}/{name}", f"{owner}-{name}", ""


def clone(home, text):
    """A repository's checkout in Nyx's own folder, <data>/checkouts/<owner>-<name>: cloned with this computer's own git sign-in
    and no key of Nyx's, or fetched when it is already there. Returns (the folder or None, problems). A clone that fails leaves nothing."""
    address, folder, wrong = repository(text)
    if wrong:
        return None, [wrong]
    where = home.data / "checkouts" / folder
    def git(*args):
        # Beside the page it is started so that it ends with Nyx. In a terminal it stays of that terminal, which may ask for an ssh key's words and ends it.
        start = subprocess.Popen if threading.current_thread() is threading.main_thread() else engines.started
        try:
            done = start(["git", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", stdin=subprocess.DEVNULL, env={**os.environ, **engines.near(), "GIT_TERMINAL_PROMPT": "0"})
        except (OSError, engines.Failed) as error:
            return "", str(error) if isinstance(error, engines.Failed) else type(error).__name__
        try:
            with done:
                try:
                    out, err = done.communicate(timeout=600)
                except BaseException:   # its time is up, or the person ended it
                    engines.ended(done) if start is engines.started else done.terminate()
                    raise
        except subprocess.TimeoutExpired as error:
            return "", type(error).__name__
        return out.strip(), "" if done.returncode == 0 else next((line for line in err.splitlines() if line.startswith("fatal:")), "git failed")[:200]
    if os.path.lexists(where):
        if git("-C", str(where), "config", "--get", "remote.origin.url") != (address, ""):
            return None, [f"{where} is there and is not a clone of {address}; nothing was changed"]
        wrong = git("-C", str(where), "fetch", "--quiet", "origin")[1] or git("-C", str(where), "checkout", "--quiet", "--force", "--detach", "origin/HEAD")[1]
        return (None, [f"{address} was not fetched: {wrong}"]) if wrong else (where, [])
    where.parent.mkdir(parents=True, exist_ok=True)
    wrong = git("clone", "--quiet", "--", address, str(where))[1]
    if wrong:
        shutil.rmtree(where, ignore_errors=True)
        return None, [f"{address} was not cloned: {wrong}"]
    return where, []


def add_repository(home, text, kept=None):
    """List one more application straight from its repository: cloned into Nyx's own folder, then added as a folder is, with `kept` as there.
    Returns (its settings or None, problems). Nothing is listed, and a clone made for this is removed, when its .nyx is not usable."""
    before = [one.name for one in (home.data / "checkouts").glob("*")]
    where, wrong = clone(home, text)
    if where is None:
        return None, wrong
    config, wrong = add(home, where, kept)
    if config is None and where.name not in before:   # one that was there may be an application that is listed
        shutil.rmtree(where, ignore_errors=True)
    return config, wrong


NEAR, NEAR_DEEP, NEAR_SECONDS = 50, 3, 2   # repositories offered at most, levels of folders looked through, and seconds that may take


def checkouts_near(top=None, listed=(), most=NEAR, deep=NEAR_DEEP, seconds=NEAR_SECONDS):
    """The repositories in the folders below the home folder, or `top`, but for those `listed`: the nearest level first, by
    name within a folder. Only names are looked at: no git is started and no file is read. A disk that doesn't answer
    holds up nobody: what was found when the time is over is returned."""
    found, until = [], time.monotonic() + seconds
    def over():
        return len(found) >= most or time.monotonic() > until
    def look():
        level = [pathlib.Path(top or pathlib.Path.home()).resolve()]   # as the list of applications names them
        for _ in range(deep):
            below = []
            for folder in level:
                if over():
                    return
                try:
                    with os.scandir(folder) as held:
                        names = sorted(one.name for one in held if not one.name.startswith(".") and one.name.isprintable()
                                       and not (MAC and one.name == "Library") and one.is_dir(follow_symlinks=False))
                except OSError:   # not this account's to read
                    continue
                for name in names:
                    if over():
                        return
                    path = folder / name
                    if not os.path.lexists(path / ".git"):
                        below.append(path)
                    elif path not in listed:
                        found.append(path)
            level = below
    looking = threading.Thread(target=look, daemon=True)
    looking.start()
    looking.join(seconds)
    return found[:most]


def add_named(home, words):
    """List one more application by what its owner typed: a folder, from / or from ~, or else a repository.
    Returns (its settings or None, the folder or None, problems)."""
    if words.startswith(("/", "~")):
        try:
            folder = pathlib.Path(words).expanduser().resolve()
            there = folder.is_dir()
        except (OSError, RuntimeError, ValueError):   # RuntimeError: ~ of an account that is not here, or links in a ring
            there = False
        if not there:
            return None, None, [f"{words[:200]} is not a folder on this computer"]
        config, wrong = add(home, folder)
        return config, folder, wrong
    config, wrong = add_repository(home, words)
    if config is None and wrong and wrong[0].startswith(nyx.NO_SETTINGS):   # its clone is gone again
        wrong = [*wrong, f"Clone it into a folder of your own, then add that folder here: git clone {repository(words)[0]}"]
    return config, None, wrong


def backup(home, copy, patient=False):
    """Copy the record (state, ledger, this computer's settings and its stops) into one file. Keys are not copied: they are bound to this computer.
    A copy already there is replaced only by a whole new one.
    Returns the ledger's head, to keep somewhere else: bringing the copy back checks against it."""
    copy = pathlib.Path(copy).expanduser()
    made, beside = tempfile.mkstemp(prefix=f".{copy.name}.", dir=copy.parent)   # never readable by another account, even while it is written
    try:
        with os.fdopen(made, "wb") as opened:
            head = packed(home, opened, patient)
            opened.flush()
            os.fsync(opened.fileno())
        os.replace(beside, copy)
    except BaseException:
        os.unlink(beside)
        raise
    return head


def packed(home, opened, patient=False):
    """Write the record into an open file, as a copy holds it, and return the head of the ledger in it. One whose ledger
    doesn't hold could never be brought back, so none is made."""
    with state.lock(home.data, patient=patient), tempfile.TemporaryDirectory() as folder, tarfile.open(fileobj=opened, mode="w:gz") as tar:
        chain = pathlib.Path(folder) / "ledger.jsonl"   # read once: a stop adds its line whoever holds the record
        chain.write_bytes(ledger.whole(home.ledger))
        wrong = ledger.verify(chain)
        if wrong:
            raise ledger.Broken(f"{wrong[0]}. No copy was made, and an earlier one is as it was; to keep what is here all the same, copy the folder {home.data} yourself")
        if (home.data / "state.db").exists():   # sqlite's own copy, so a half-written page is never copied
            source, target = sqlite3.connect(home.data / "state.db"), sqlite3.connect(pathlib.Path(folder) / "state.db")
            source.backup(target)
            source.close(); target.close()
            tar.add(pathlib.Path(folder) / "state.db", "data/state.db")
        for path, name in (*([(chain, "data/ledger.jsonl")] if home.ledger.exists() else []), (home.config / "host.toml", "config/host.toml"), (home.config / "apps", "config/apps"), (home.notes_file, "config/notes.md")):
            if path.exists():
                tar.add(path, name)
        alone = home.config / "stopped"
        for path, name in ((home.stop_file, "config/STOP"), *((one, f"config/stopped/{one.name}") for one in (sorted(alone.iterdir()) if alone.is_dir() else ()))):
            if os.path.lexists(path) and STOPS.fullmatch(name):   # that it is there is the stop, so an empty file is kept
                tar.addfile(tarfile.TarInfo(name))
        return ledger.head(chain)


NAMES = {"data/state.db", "data/ledger.jsonl", "config/host.toml", "config/apps", "config/notes.md"}
STOPS = re.compile(r"config/(?:STOP|stopped/[A-Za-z0-9_~%-]+)")   # the stop of everything, and one for each application halted alone


def recover(home, copy, head=None):
    """Bring a copy back onto a computer that has no record yet. The one an update kept is brought back over the record that
    is there, which is set aside first, once nothing of Nyx works on it. Returns the problems; nothing is written when there are any."""
    there = home.ledger.exists() or (home.data / "state.db").exists()
    over = there and pathlib.Path(copy).expanduser().resolve() == (home.data / BEFORE).resolve()
    if over and at_work(home):
        return ["Nyx is at work on the record that is there: close it first"]
    if there and not over:
        return [f"{home.data} already holds a record; a copy is brought back only onto an empty one"]
    try:
        whole = gzip.decompress(pathlib.Path(copy).expanduser().read_bytes())   # read, and checked, to its end
        with tarfile.open(fileobj=io.BytesIO(whole), mode="r:") as tar:
            members = tar.getmembers()
            if any(not (member.name in NAMES or STOPS.fullmatch(member.name)) or not member.isfile() for member in members):
                return ["the copy holds something a Nyx copy never does"]
            held = {member.name: tar.extractfile(member).read() for member in members}
    except EOFError:
        return ["the copy can't be read: it is cut off before its end"]
    except (gzip.BadGzipFile, zlib.error, tarfile.TarError):
        return ["the copy can't be read: it is damaged, or not a copy Nyx made"]
    except OSError as error:
        return [f"the copy can't be read: {type(error).__name__}"]
    with tempfile.TemporaryDirectory() as folder:
        chain = pathlib.Path(folder) / "ledger.jsonl"
        chain.write_bytes(held.get("data/ledger.jsonl", b""))
        wrong = ledger.verify(chain, [head] if head else ())
    if wrong:
        return [f"the copy's ledger doesn't hold: {wrong[0]}"]
    aside, ready = home.data / f"{REPLACED}{time.time_ns()}", []
    try:
        if over:
            aside.mkdir(mode=0o700)
        for name, data in sorted(held.items(), key=lambda one: not STOPS.fullmatch(one[0])):   # the stops first: what was halted is never there without its stop
            path = (home.data if name.startswith("data/") else home.config) / name.split("/", 1)[1]
            path.parent.mkdir(parents=True, exist_ok=True)
            whole = aside / f"new.{len(ready)}" if over else path
            whole.write_bytes(data)
            whole.chmod(0o600)
            ready.append((whole, path))
        if over:   # all of it is written: what is there is set aside as it lies, damaged or not, and only then the other takes its place
            with state.lock(home.data, patient=True):
                for path in (*home.data.glob("state.db*"), home.ledger):
                    if path.exists():
                        path.rename(aside / path.name)
                for whole, path in ready:
                    if path.exists():
                        shutil.copy2(path, aside / path.name)
                    whole.replace(path)
    except (OSError, state.Busy) as error:
        return [f"it was not brought back whole: {error}" + (f". What was there lies in {aside}, and the copy is as it was: the same command tries again" if over else "")]
    return []


def asked(*words, wait=60):
    """Ask one of this system's programs: (its exit code, what it said, the last line of what it complained of). The code
    is None when it is not here or did not answer. Asked from the account's own folder: the one this was started in may be removed."""
    try:
        done = subprocess.run([str(word) for word in words], capture_output=True, text=True, errors="replace", timeout=wait, stdin=subprocess.DEVNULL,
                              cwd=pathlib.Path.home(), env={**os.environ, **engines.near(), "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, "", f"{words[0]}: {type(error).__name__}"
    said = [line.strip() for line in done.stderr.splitlines() if line.strip()] or [f"{words[0]} failed"]
    return done.returncode, done.stdout, next((line for line in said if line.startswith(("fatal:", "error:"))), said[-1])[:200]   # git ends with advice, after what went wrong


def icon_placed(there, owed=()):
    """Keep in the installer's own folder whether Nyx's icon was put in place, so that the installer does it once and one
    that was taken off stays off. `owed` names the places, desktop or dock, where it failed and a later install could still do it: the
    installer tries those again, and no other. A copy that is not the installer's is not written to, nor one an update tests, which shares its settings."""
    here = pathlib.Path(__file__).resolve().parent
    if (here / ".git").is_dir() and asked("git", "-C", here, "config", "--get", "nyx.installer")[1].strip() == "yes":
        asked("git", "-C", here, "config", *(("nyx.icon", " ".join(owed) or "yes") if there else ("--unset-all", "nyx.icon")))


def loop_file():
    """Where this account's systemd or launchd finds what keeps the loop running, whether or not it is there."""
    if MAC:
        return pathlib.Path.home() / f"Library/LaunchAgents/{AGENT}.plist"
    return pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "systemd/user/nyx.service"


def starts(path, script):
    """Does this unit or agent keep the loop of `script` running? None when one is there and it can't be told."""
    import xml.parsers.expat
    if not path.exists():
        return False
    try:
        if path.suffix == ".plist":
            import plistlib
            words = plistlib.loads(path.read_bytes())["ProgramArguments"]
        else:
            words = shlex.split([line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("ExecStart=")][-1].partition("=")[2])
            words = [word.replace("%%", "%").replace("$$", "$") for word in words]   # systemd's own way to write % and $
        named = pathlib.Path(words[-2])
        if words[-1] == "run" and named.is_absolute():
            return True if named.resolve() == pathlib.Path(script).resolve() else False if named.name == "nyx.py" else None
    except (OSError, ValueError, LookupError, TypeError, xml.parsers.expat.ExpatError):   # written by hand in a way that is not known here
        pass
    return None


def loop_state():
    """The service of this account: "on", "starting" (or waiting to be started again), "off", or "unknown" when this system doesn't say,
    or when the files here are of another home than the session that would answer."""
    import desktop
    if desktop.elsewhere():
        return "unknown"
    if MAC:
        code, said, wrong = asked("launchctl", "print", f"gui/{os.getuid()}/{AGENT}")
        return ("on" if "state = running" in said else "starting") if code == 0 else "off" if "could not find" in wrong.lower() else "unknown"
    said = asked("systemctl", "--user", "is-active", "nyx.service")[1].strip()
    return "on" if said == "active" else "starting" if said in ("activating", "reloading", "deactivating") else "off" if said in ("inactive", "failed", "unknown") else "unknown"


def quoted(word):
    """One word of a command as systemd reads it."""
    return '"' + str(word).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'


def stays_on(home, script):
    """Does the loop go on when no window of Nyx is open? ("on" or "off", ""), or ("no", why) where it can't be switched here."""
    import desktop
    loop, mine = loop_file(), starts(loop_file(), script)
    if why := desktop.elsewhere():
        return "no", why
    if not is_the_services(home):
        return "no", "this Nyx has a home of its own, and a service works on the usual one"
    if mine is not True and os.path.lexists(loop):
        return "no", f"a service of another making is there: {loop}"
    if shutil.which("launchctl" if MAC else "systemctl") is None:
        return "no", "this system has no services an account can start"
    return ("on" if mine and loop_state() in ("on", "starting") else "off"), ""


def stay_on(home, script, on):
    """Switch it: a service of this account that runs `nyx run`, from now on and at each login, or none. Returns (what is so now, ok). It is the owner's to
    switch: `nyx background` and the page's button alone lead here. Only a service that starts this very program is ever written over or removed."""
    now, why = stays_on(home, script)
    if now == "no":
        return why, False
    loop, script = loop_file(), pathlib.Path(script).resolve()
    if not on:
        if loop.exists():
            ran = loop_state() in ("on", "starting")   # where it did not, the last end was of another loop, and this is no word on it
            if MAC:
                asked("launchctl", "bootout", f"gui/{os.getuid()}/{AGENT}", wait=180)
            else:
                asked("systemctl", "--user", "disable", "--now", loop.name, wait=180)
            if (stands := loop_state()) in ("on", "starting"):
                return "the service was not seen to stop", False
            if stands == "off" and ran:
                ended(home, "owner", [])
            loop.unlink(missing_ok=True)
            if not MAC:
                asked("systemctl", "--user", "daemon-reload")
        return "Nyx works only while its window is open.", True
    loop.parent.mkdir(parents=True, exist_ok=True)
    if MAC:
        import plistlib
        loop.write_bytes(plistlib.dumps({"Label": AGENT, "ProgramArguments": [sys.executable, str(script), "run"], "RunAtLoad": True, "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 60}))
        code, _, wrong = asked("launchctl", "bootstrap", f"gui/{os.getuid()}", loop, wait=60)
    else:
        loop.write_text(f"[Unit]\nDescription=Nyx\n\n[Service]\nExecStart={quoted(sys.executable)} {quoted(script)} run\nRestart=on-failure\nRestartSec=60\n\n[Install]\nWantedBy=default.target\n", encoding="utf-8")
        asked("systemctl", "--user", "daemon-reload")
        code, _, wrong = asked("systemctl", "--user", "enable", "--now", loop.name, wait=60)
    if code == 0:
        time.sleep(SETTLE)
    if code != 0 or loop_state() != "on":   # nothing half made stays
        stay_on(home, script, False)
        return f"it could not be switched on: {wrong if code else 'the service did not stay up'}", False
    return "Nyx goes on while you are signed in to this computer, with or without its window.", True


def at_login(script):
    """One line where a service of the account starts the loop of `script` at each login, with the command that ends it; nothing
    where there is none, or it can't be told to be this Nyx's. Only files are read, and nothing is changed."""
    loop = loop_file()
    if not MAC and loop.is_symlink() and not loop.exists():
        return [f"a service of Nyx is listed for each login and its file is gone; to clear it: systemctl --user disable {loop.name}"]
    if starts(loop, script) is not True or not MAC and not os.path.lexists(loop.parent / "default.target.wants/nyx.service"):
        return []
    ends = f"rm {shlex.quote(str(loop))} && launchctl bootout gui/{os.getuid()}/{AGENT}" if MAC else "systemctl --user disable --now nyx.service"
    return [f"a service starts Nyx at each login; to end that: {ends}"]


def outlived(home, script):
    """Does the service run a version from before the loop left its mark? Then nothing noted that a restart is owed."""
    return starts(loop_file(), script) is True and is_the_services(home) and not runs(home, "loop") and loop_state() == "on"


SETTLE = 3   # seconds a loop that was started again has to show that it stays up


def busy(home):
    """Who is at work on this home, in words; "" when nobody is: a job, or a cycle that carries out what was said yes to."""
    import service
    jobs = service.doing(home)
    if jobs:
        return f"a job is at work ({jobs[0]['app']} · {jobs[0]['job']})"
    return "a cycle is at work" if held(home) else ""


def held(home):
    """The names of the locks by which cycles hold the applications they work on, whichever program they run in."""
    names = set()
    for path in (home.data / "working").glob("*"):
        try:
            with open(path) as handle:
                fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            names.add(path.name)
        except OSError:
            continue
    return names


USUAL = "~/.config/nyx", "~/.local/state/nyx"   # the home the unit and the agent work on: they name no folder of their own


def is_the_services(home):
    return (home.config.resolve(), home.data.resolve()) == tuple(pathlib.Path(one).expanduser().resolve() for one in USUAL)


def restarted(home, script, windows=True):
    """After an update: let the loop run the new code. Returns (lines to say, ok). A restart that is still to be made is
    noted, and the next update makes it."""
    lines, ok, owed, mine = [], True, home.data / "restart", starts(loop_file(), script)
    if mine is not False:
        words = ["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/{AGENT}"] if MAC else ["systemctl", "--user", "restart", "nyx.service"]
        now = loop_state()
        if now == "unknown":
            if mine and is_the_services(home):   # asked again by the next update, which may be able to tell
                home.data.mkdir(parents=True, exist_ok=True)
                owed.write_text("whether the service runs an earlier version is not known\n")
            lines.append(f"whether the service runs is not known; if it does, it runs the earlier version until: {' '.join(words)}")
        elif now != "off" and mine is None:
            lines.append(f"whether the service in {loop_file()} runs this copy can't be told; if it does, it runs the earlier version until: {' '.join(words)}")
        elif now != "off" and not is_the_services(home):
            lines.append(f"the service works on another home than this one, and may be at work there, so it still runs the earlier version; when it is not: {' '.join(words)}")
        elif now != "off":
            home.data.mkdir(parents=True, exist_ok=True)
            owed.write_text("the service runs an earlier version\n")
            try:
                with state.lock(home.data):   # nothing is carried out while this is held
                    why = busy(home)
                    code, _, wrong = (None, "", "") if why else asked(*words, wait=180)
            except state.Busy:
                why = "the record is in use"
            if why:
                return lines + [f"{why}, so the service still runs the earlier version; when it is done: nyx update again, or {' '.join(words)}"] + (window(home) if windows else []), True
            if code == 0:
                time.sleep(SETTLE)
            ok = code == 0 and loop_state() == "on"
            lines.append("the service was restarted and runs it" if ok else f"the service was restarted and is not running: nyx status, or its own log, says why" if code == 0
                         else f"the service was not restarted: {wrong}; it runs the earlier version until: {' '.join(words)}")
            if ok:
                owed.unlink(missing_ok=True)
        else:
            owed.unlink(missing_ok=True)   # it does not run: started again, it is the new version
    return lines + (window(home) if windows else []), ok


def window(home):
    import desktop
    return ["a window of Nyx is open and runs the earlier version: close it and open it again"] if desktop.opened(home) else []


VERSION = re.compile(r"v(\d+(?:\.\d+){2,3})")   # three numbers, or four where one version adds a little to another


def once():
    """What a signal that asks this program to end calls while a version is tested, Ctrl-C's too: the first ends it as
    Ctrl-C does, and a later one changes nothing, so that what the first began to take away is taken away."""
    told = []
    def end():
        if not told:
            told.append(True)
            raise KeyboardInterrupt
    return end


def taken_away(git, tree):
    """Remove the working copy a version was tested in, also one git was ended in the middle of making: it is locked until it is whole."""
    if git("worktree", "remove", "--force", "--force", tree)[0] != 0:   # twice: a locked one too
        shutil.rmtree(tree, ignore_errors=True)
        git("worktree", "unlock", tree)
        git("worktree", "remove", "--force", "--force", tree)   # never `prune`: another copy of the owner's may only be on a disk that is not here now


def tested(tree, longest=1800, shown=None):
    """Run a version's own tests in its folder: (the exit code, what they said of what failed). `shown` is told each second how
    long they run and, once they say it, how many of their files are done. When they are ended, for their time or by the person, every program they started ends too."""
    done, began = ["", ""], time.monotonic()
    def follow(pipe):
        with pipe:
            for line in pipe:
                if found := re.fullmatch(rb"(\d+) of (\d+) files\s*", line):
                    done[:] = [one.decode() for one in found.groups()]
    with subprocess.Popen([sys.executable, "tests"], cwd=tree, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, env={**os.environ, "NYX_TESTS_SHOWN": "1"}) as running:
        pipe, running.stdout = running.stdout, None   # read beside: what follows waits for the rest
        threading.Thread(target=follow, args=(pipe,), daemon=True).start()
        try:
            while True:
                spent = time.monotonic() - began
                if shown:
                    shown(*done, int(spent))
                try:
                    told = running.communicate(timeout=min(1, max(longest - spent, 0)))[1]
                    break
                except subprocess.TimeoutExpired:
                    if time.monotonic() - began >= longest:
                        raise
        except BaseException:
            with contextlib.suppress(OSError):
                os.killpg(running.pid, signal.SIGKILL)
            raise
    return running.returncode, told.decode("utf-8", "replace")


def refused_settings(home, script):
    """What the version that is now in place refuses in the owner's settings, in lines: its own check is run, since this
    program may still be the earlier one. [] when it refuses nothing; a check that gives no answer is said too."""
    try:
        done = subprocess.run([sys.executable, str(script), "check", "--json"], capture_output=True, text=True, errors="replace", timeout=300, stdin=subprocess.DEVNULL,
                              cwd=pathlib.Path.home(), env={**os.environ, "NYX_CONFIG": str(home.config.resolve()), "NYX_DATA": str(home.data.resolve())})   # whole paths: it is asked from another folder
        found = json.loads(done.stdout)
        wrong = [f"host.toml: {one}" for one in found["host"]] + [f"{app['name'] or app['path']}: {one}" for app in found["applications"] for one in (*app["problems"], *app["refused"])]
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return ["whether your settings fit this version could not be checked: nyx check says it"]
    return ["this version refuses something in your settings, and what depends on it stays off until it is changed; nyx check says when it is right:", *(f"  {one}" for one in wrong)] if wrong else []


def lasted(seconds):
    return f"{seconds // 60} min {seconds % 60:02} s" if seconds >= 60 else f"{seconds} s"


def update(repo, home, say=print, shown=lambda line: None):
    """Move this copy of Nyx to its newest tagged version, only if that version's own tests pass, and let the loop run it.
    `say` is told what stays to be read, and `shown` what it is doing just now, each line in the place of the last. Returns (what happened, ok)."""
    import desktop, fcntl, service, version   # now: after the switch their files are the new version's
    def git(*args): return asked("git", "-C", repo, *args, wait=300)
    for line in settled(home):   # first: the window's browser may have written into this copy
        say(line)
    code, said, wrong = git("status", "--porcelain")
    if code != 0:
        return f"whether this copy has changes of its own can't be asked for: {wrong}; nothing was updated", False
    changed = [line[3:] for line in said.splitlines()]
    if changed:
        return f"this copy has changes of its own ({', '.join(changed[:3])}{f' and {len(changed) - 3} more' if len(changed) > 3 else ''}); nothing was updated", False
    shown("Looking for a newer version")
    failed, _ = version.look(home, repo)   # kept for the page too, which says when that was
    if failed:
        return f"{failed}; nothing was updated", False
    newest, runs = version.newest(repo), version.newest(repo, "--merged", "HEAD")
    if not newest:
        return "no tagged version exists; nothing was updated", False
    if runs == newest:   # the newest version is what runs, or a part of it
        same = git("rev-parse", "HEAD")[1] == git("rev-parse", f"{newest}^{{commit}}")[1]
        script = pathlib.Path(repo).resolve() / "nyx.py"
        lines, ok = restarted(home, script, windows=False) if (home.data / "restart").exists() or outlived(home, script) else ([], True)   # one an earlier update could not make, or did not know of
        return "\n".join([f"already at {newest}" if same else f"this copy is newer than {newest}, the newest version; nothing was updated", *lines]), ok
    say(f"{newest} is newer than {runs or 'this copy, which holds no version'}: running its own tests, a few minutes. Ctrl-C stops them, and nothing is changed")
    def testing(done, of, seconds):
        shown(f"Testing {newest}: " + (f"{done} of {of} files, " if of else "") + lasted(seconds))
    with desktop.ended_by_signal(once(), signal.SIGINT), tempfile.TemporaryDirectory() as folder:   # until the folder is gone: a closed terminal may say so twice
        tree = pathlib.Path(folder) / "tree"
        try:
            if git("worktree", "add", "--detach", tree, newest)[0] != 0:
                return f"{newest} can't be checked out; nothing was updated", False
            code, told = tested(tree, shown=testing)
            passed, failed = code == 0, re.findall(r"^(?:FAIL|ERROR): (\S+)", told, re.M)
            why = f": {failed[0]}{f' and {len(failed) - 1} more' if len(failed) > 1 else ''}" if failed else ""
        except subprocess.TimeoutExpired:
            passed, why = False, ": they took longer than 30 minutes"
        finally:
            taken_away(git, tree)
    if not passed:
        return f"{newest} fails its own tests{why}; nothing was updated", False
    shown(f"Its tests passed: moving to {newest}")
    if git("checkout", "--quiet", "--detach", newest)[0] != 0:
        return f"{newest} passed, and switching to it failed", False
    script = pathlib.Path(repo).resolve() / "nyx.py"
    shown("Moving your settings, record and folders to this version")
    data, whole = brought(home, script)   # before a restart: the new version begins with them as they are to be
    lines, ok = restarted(home, script)
    return "\n".join([f"now at {newest}", *data, *lines, *refused_settings(home, script)]), ok and whole


def moved(repo, home):
    """What is left to do once the install command has moved this copy to another version: (lines to say, ok)."""
    script = pathlib.Path(repo).resolve() / "nyx.py"
    data, whole = migrated(home)   # before a restart, as above
    lines, ok = restarted(home, script)
    return "\n".join([*data, *lines, *refused_settings(home, script)]), ok and whole


class Left(Exception):
    """A step of the removal that could not be done; what it was to remove is still there."""


ENDS = 60   # seconds the service is given to end after it was told to
OWN_REPOSITORY = re.compile(r"(?:https://github\.com/|ssh://git@github\.com/|git@github\.com:)(?:hanlexon|yumima)/nyx(?:\.git)?/?")


MADE = {   # every name Nyx writes in its two folders: where there is another, the folder is not Nyx's alone
    "config": re.compile(r"apps(?:\.new)?|host\.toml|\.host\..+|notes\.md(?:\.new)?|STOP|stopped|keys|projects|nyx\.service(?:\.old)?|" + re.escape(AGENT) + r"\.plist|\.DS_Store"),
    "data": re.compile(r"state\.db(?:-journal|-wal|-shm)?|ledger\.jsonl(?:\.cut)?|lock|line|(?:loop|open)\.[0-9a-f]+|restart|api\.token|now|working|jobs|chief|goals|together|building|deploys|pictures|suggestions|windows|desktop|work|logs|files|checkouts|now\.json|\.?looked\.json(?:\.new)?|\.?before-update\.tar\.gz.*|before-recover\..+|(?:trial|answer)\..+|[a-z]+\.log|\.DS_Store"),
}


def emptied(folder, last=()):
    """Remove a folder and all in it; what is named in `last` goes last, so a removal cut short is still known for what it is."""
    if not os.path.lexists(folder):
        return
    for top, folders, _ in os.walk(folder):   # a folder left without the right to change it can't be emptied; a link's rights are not Nyx's
        for name in (top, *(os.path.join(top, one) for one in folders)):
            if not os.path.islink(name):
                os.chmod(name, 0o700)
    for one in sorted(folder.iterdir(), key=lambda one: one.name in last):
        shutil.rmtree(one) if one.is_dir() and not one.is_symlink() else one.unlink()
    folder.rmdir()


def unfit(folder, made, apps, program=False):
    """Why this folder must not be deleted, or ""."""
    if folder.is_symlink():
        return f"{folder} is a link to another folder"
    real, home, here = folder.resolve(), pathlib.Path.home().resolve(), pathlib.Path(__file__).resolve().parent
    if real == home or real in home.parents:
        return f"{folder} is your home folder or one above it"
    if not program and (real == here or real in here.parents):
        return f"{folder} holds the program that is running"
    for app in apps:
        if real == app or real in app.parents or app in real.parents:
            return f"{folder} and the application's checkout {app} lie one in the other"
    if made is None:
        return ""
    if not folder.is_dir():
        return f"{folder} is no folder"
    others = sorted(one.name for one in folder.iterdir() if not made.fullmatch(one.name))
    return f"{folder} holds what Nyx did not make ({', '.join(others[:3])}{f' and {len(others) - 3} more' if len(others) > 3 else ''}); move that elsewhere first" if others else ""


def own_checkout(here, home, apps):
    """Why the program's folder is not the installer's to remove, or "" when it is."""
    place = pathlib.Path(os.environ.get("NYX_HOME") or pathlib.Path.home() / ".local/share/nyx").expanduser()
    def git(*args): return asked("git", "--no-optional-locks", "-C", here, *args)
    if git("config", "--get", "nyx.installer")[1].strip() != "yes" and (place.is_symlink() or place.resolve() != here):   # the installer's own mark, for a folder of the owner's choice
        return f"it is not the installer's folder, {place}"
    if not (here / ".git").is_dir() or not OWN_REPOSITORY.fullmatch(git("config", "--get", "remote.origin.url")[1].strip()):
        return "it is not a clone of Nyx's repository"
    if any(one == here or here in one.parents or one in here.parents for one in (*apps, home.config.resolve(), home.data.resolve())):
        return "it is an application here, or holds one, or your settings or record"
    code, said, _ = git("status", "--porcelain", "--ignored", "--untracked-files=all")
    if code != 0 or any(not line.endswith(("__pycache__/", ".pyc")) for line in said.splitlines()):
        return "it has changes or files of its own"
    told, tags, _ = git("for-each-ref", "--format=%(refname)", "refs/tags")
    versions = [ref for ref in tags.splitlines() if VERSION.fullmatch(ref.removeprefix("refs/tags/"))]   # an update fetches the version's tag alone; any other tag is the owner's
    code, said, _ = git("rev-list", "--max-count=1", "--all", "HEAD", "--not", "--remotes", *versions)
    if told != 0 or code != 0 or said.strip():
        return "it has commits that are on no remote"
    code, said, _ = git("worktree", "list", "--porcelain")
    others = [one for one in said.split("\n\n")[1:] if one.strip() and "\nprunable" not in one]   # one whose folder is gone holds nothing
    return "other working copies are made from it" if code != 0 or others else ""


def beside(clone, data):
    """The working copies that were made from a clone of Nyx's and lie outside its record: without the clone they are nothing."""
    code, said, _ = asked("git", "-C", clone, "worktree", "list", "--porcelain")
    return [line[9:] for one in said.split("\n\n") if "\nprunable" not in one for line in one.splitlines() if line.startswith("worktree ") and data not in pathlib.Path(line[9:]).resolve().parents]


def unpushed(clone):
    """What a clone Nyx made holds that is nowhere else and that Nyx didn't make, in words; "" when nothing."""
    def git(*args): return asked("git", "--no-optional-locks", "-C", clone, *args)
    code, changes, _ = git("status", "--porcelain", "--untracked-files=all")
    again, commits, _ = git("rev-list", "--count", "--exclude=refs/heads/nyx/*", "--all", "--not", "--remotes")
    if code != 0 or again != 0:
        return "what it holds can't be told"
    return " and ".join([*(["changes that are not committed"] if changes.strip() else []), *([f"{commits.strip()} commit(s) that are on no remote"] if commits.strip() != "0" else [])])


def leaving(home, purge):
    """The plan of a removal, made without changing anything: what refuses it, each step as (its name, the paths it removes,
    what does it), what stays, and what is lost."""
    import desktop, keys
    from run import Home
    here = pathlib.Path(__file__).resolve().parent
    script, unit, loop, command = here / "nyx.py", home.config / (f"{AGENT}.plist" if MAC else "nyx.service"), loop_file(), pathlib.Path.home() / ".local/bin/nyx"
    data, clones = home.data.resolve(), home.data.resolve() / "checkouts"
    listed = list(dict.fromkeys(path.resolve() for path in nyx.app_paths(home.config / "apps")))
    apps = [path for path in listed if clones not in path.parents]   # the owner's own; the others are Nyx's clones
    refused, steps, stays, lost, homes, own_work = [], [], [], [], [home], []
    if desktop.opened(home):
        refused.append("a window of Nyx is open; close it first")
    if runs(home, "open"):
        refused.append("a page, a session or another command of Nyx runs in a terminal; end it first")

    links = [loop] if MAC else [loop, loop.parent / "default.target.wants/nyx.service"]
    mine = [path for path in links if starts(path, script) or path.is_symlink() and not path.exists() and pathlib.Path(os.readlink(path)) == unit]
    another = os.path.lexists(loop) and loop not in mine
    if another:
        told = "runs another Nyx" if starts(loop, script) is False else "is written in a way that doesn't say which Nyx it runs"
        mine = []   # nor is what else is linked under that name stopped
        stays.append(f"{loop}: it {told}")
        if purge or starts(loop, script) is not False:
            refused.append(f"the service of this account, {loop}, {told}; remove that one first")
    if mine and not is_the_services(home):   # what is ended works on the usual home, whatever this one is
        usual = Home(*(pathlib.Path(one).expanduser() for one in USUAL))
        homes.append(usual)
        stays += [f"{one}: the service that is ended works on it" for one in (usual.config, usual.data) if os.path.lexists(one)]
    def end_service():
        if mine and (why := desktop.elsewhere()):   # the files are this home's, and the service that would be stopped is the live session's
            raise Left(f"the service is left alone: {why}")
        if not another and (MAC or shutil.which("systemctl")):   # without systemctl no service of it can run
            told = (asked("launchctl", "bootout", f"gui/{os.getuid()}/{AGENT}", wait=180) if MAC and mine
                    else asked("systemctl", "--user", "stop", "nyx.service", wait=180) if mine else (0, "", "it runs"))
            until = time.monotonic() + ENDS
            while (now := loop_state()) != "off" and time.monotonic() < until and mine:
                time.sleep(0.5)
            if now != "off" and (mine or now != "unknown"):   # one that was never started can't be asked for where no service can run
                raise Left(f"the service was not seen to stop: {told[2]}")
            if mine and not MAC:   # only now: it takes the links away by which a second run knows the service
                asked("systemctl", "--user", "disable", "nyx.service")
        for path in (*mine, *([unit] if starts(unit, script) else [])):
            path.unlink(missing_ok=True)
        if mine and not MAC and shutil.which("systemctl"):
            asked("systemctl", "--user", "daemon-reload")
    found = [*mine, *([unit] if starts(unit, script) else [])]
    if found:
        steps.append(("service", found, end_service))

    entry = desktop.listed()
    icons, unread = desktop.dock() if desktop.place() in entry or not os.path.lexists(desktop.place()) else (None, "")   # the dock names what is listed: where that is another Nyx's, so is its icon
    docked = any(map(desktop.nyx_in, icons or []))
    if unread:
        stays.append(f"the dock: {unread}; if Nyx is in it, take it out by hand")
    def drop_entry():
        wrong = desktop.undock() if docked else ""   # first: a second run knows the dock's icon by the entry
        if wrong:
            raise Left(f"Nyx is still in the dock: {wrong}")
        for path in entry:
            emptied(path) if path.is_dir() and not path.is_symlink() else path.unlink(missing_ok=True)
        icon_placed(False)   # where the program's folder stays, a later install puts it there again
    if entry or docked:
        steps.append(("window's entry", [*entry, *(["Nyx's icon in the dock"] if docked else [])], drop_entry))
    if os.path.lexists(command):
        text = command.read_text(errors="replace") if command.is_file() and not command.is_symlink() else ""
        if COMMAND in text and any(line.startswith("exec ") and line.endswith(f" {shlex.quote(str(script))} \"$@\"") for line in text.splitlines()):
            steps.append(("command", [command], lambda: command.unlink(missing_ok=True)))
        else:
            stays.append(f"{command}: it does not start this Nyx")

    held, records = keys.every(home), [path for path in (home.config, home.data) if os.path.lexists(path)]
    trees = {}   # the owner's checkouts: the working copies of them that lie in Nyx's record
    for path in dict.fromkeys([*listed, *(one.resolve() for one in clones.glob("*"))]):
        count = len(asked("git", "-C", path, "for-each-ref", "--format=%(refname)", "refs/heads/nyx/")[1].split())
        if path in apps:
            under = [pathlib.Path(line[9:]) for line in asked("git", "-C", path, "worktree", "list", "--porcelain")[1].splitlines() if line.startswith("worktree ")]
            trees[path] = [one for one in under if data in one.resolve().parents]
            if count:
                stays.append(f"{count} nyx/* branch(es) in {path}: an application's repository is not touched")
        else:
            if count and purge:
                lost.append(f"{count} nyx/* branch(es) in Nyx's own clone {path}: proposals not pushed live only there")
            if unpushed(path):
                own_work.append(f"work of your own in Nyx's own clone {path}: {unpushed(path)}")
    def drop_keys():
        wrong = []
        for app, name in held:
            try:
                keys.drop(home, app, name, sure=True)
            except (keys.Unavailable, OSError) as error:
                wrong.append(f"{app} {name}: {error}")
        if wrong:
            raise Left("; ".join(wrong))
    def drop_data():
        emptied(home.data, ("state.db", "ledger.jsonl"))
        wrong = [f"git -C {path} worktree remove --force --force {one}" for path, under in trees.items() for one in under
                 if asked("git", "-C", path, "worktree", "remove", "--force", "--force", one)[0] != 0]
        if wrong:
            raise Left("a working copy is still listed in an application's checkout; to end that: " + "; ".join(wrong))
    unready = [why for folder, made in ((home.data, MADE["data"]), (home.config, MADE["config"])) if folder in records and (why := unfit(folder, made, apps))]
    for one in clones.glob("*"):
        unready += [f"{path} is a working copy made from Nyx's own clone {one}, and would be lost with it; move it to a clone of your own first" for path in beside(one, data)]
    if purge:
        refused += unready
        lost += own_work
        if held:
            steps.append(("keys", [keys.place(home, app, name) for app, name in held], drop_keys))
        if home.data in records or any(trees.values()):
            steps.append(("data", [home.data, *(one for under in trees.values() for one in under)], drop_data))
        if home.data in records:
            try:
                with contextlib.closing(sqlite3.connect(f"{(home.data / 'state.db').resolve().as_uri()}?mode=ro", uri=True)) as db:
                    items = str(db.execute("select count(*) from items").fetchone()[0])
            except sqlite3.Error:
                items = "not known how many" if (home.data / "state.db").exists() else "no"
            wrong = ledger.verify(home.ledger)
            lost.insert(0, f"the record: {items} items; the ledger {'is not there' if not home.ledger.exists() else 'verifies' if not wrong else 'does NOT verify: ' + wrong[0]}")
        if home.config in records:
            steps.append(("config", [home.config], lambda: emptied(home.config, ("host.toml", "apps"))))
    elif records:
        stays.append(f"your settings, keys and record: {', '.join(map(str, records))}. To remove them too, now: nyx uninstall --purge")

    why = own_checkout(here, home, apps)
    if why:
        stays.append(f"the program's folder {here}: {why}")
    else:
        why = unfit(here, None, apps, program=True)
        if why:
            refused.append(why)
        def drop_program():
            aside = here.with_name(f"{here.name}.removed-{os.getpid()}")
            here.rename(aside)   # whole or not at all: half of it could not finish the removal
            try:
                emptied(aside)
            except OSError as error:
                raise Left(f"{error}; the rest of it lies in {aside}: rm -r {shlex.quote(str(aside))}")
        steps.append(("program", [here], drop_program))
    return {"refused": refused, "steps": steps, "stays": stays, "lost": lost, "homes": homes, "unready": unready + own_work, "another": another, "records": records, "keys": held}


def uninstall(home, purge=False, yes=False, ask=None, say=print):
    """Remove Nyx from this account: what makes it run, and with `purge` its keys, record and settings too. The plan is made
    and said first; nothing is removed before the word is typed (`ask`), or `yes` was given. Returns the exit code."""
    import desktop, keys, service   # now: the program's own files are removed at the end
    plan, word = leaving(home, purge), "purge" if purge else "uninstall"
    steps, at_work = plan["steps"], lambda: next(filter(None, map(busy, plan["homes"])), "")
    now = at_work()
    if purge and yes and now:
        plan["refused"].append(f"{now}; --yes alone does not purge under it")
    if plan["refused"]:
        for why in plan["refused"]:
            say(f"refused: {why}")
        say("nothing was removed")
        return 4
    if steps:
        say("This removes:")
        for name, paths, _ in steps:
            for path in paths:
                say(f"  {name:<15} {path}")
    for title, lines in (("This stays:", plan["stays"]), ("This is lost:", plan["lost"])):
        if lines:
            say(title)
        for line in lines:
            say(f"  {line}")
    if not steps:
        say("nothing of Nyx is here to remove")
        return 0
    if now:
        say(f"Now {now}. One the service started is ended with it; under one started another way neither the record nor the program is removed.")
    if purge:
        say("to keep a copy first: nyx backup <file>")
    if not yes:
        if ask is None:
            say("nothing was removed: there is no terminal to ask on; --yes goes on without asking")
            return 4
        try:
            answer = ask(f'Type "{word}" to go on: ').strip()
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer != word:
            say("nothing was removed")
            return 4
    failed = set()
    def under_way(name):
        """Why this step must not be made now: someone is at work who would lose what it removes, or write it again."""
        other = name == "program" and plan["another"]   # what is at work here may be the other Nyx, which has a program of its own
        return "" if other and not runs(home, "loop", own=True) else (not other and at_work()) or (
            "a loop or a cycle of Nyx still runs, started another way than by the service; end it first" if other or any(runs(one, "loop") for one in plan["homes"]) else "")
    def done(name, act, why=""):
        if not why:
            try:
                if name in ("keys", "data", "config", "program"):
                    with state.lock(home.data) if home.data.is_dir() else contextlib.nullcontext():   # nothing is begun while this is held
                        why = under_way(name)
                        if not why:
                            act()
                else:
                    act()
            except state.Busy:
                why = "the record is in use"
            except (Left, OSError) as error:
                why = str(error)
        if why:
            failed.add(name)
        say(f"not removed: {name}: {why}" if why else f"removed: {name}")
    for name, _, act in steps:
        if name == "service":
            done(name, act)
    # Made again, now that the service has ended: what it did while the word was typed is seen too.
    now = leaving(home, purge)
    for name, _, act in now["steps"]:
        if name == "service":
            continue
        done(name, act, "the service may still run, and would write it again" if name in ("keys", "data", "config") and "service" in failed
             else now["refused"][0] if now["refused"] and name in ("keys", "data", "config", "program") and "service" not in failed
             else "it is kept to finish the rest" if name == "program" and failed or name == "config" and failed & {"keys", "data"} else "")   # config names the keys, and the applications whose checkouts list a working copy
    again = f"{shlex.quote(sys.executable)} {shlex.quote(str(pathlib.Path(__file__).resolve().with_name('nyx.py')))} uninstall"
    if failed and pathlib.Path(__file__).exists():
        say(f"Not all of it is removed. To finish: {again}{' --purge' if purge else ''}")
    if failed:
        return 1
    if not purge and plan["records"]:
        say("Your settings, keys and record are still here. To remove them: "
            + ("sh the installer again, then nyx uninstall --purge, which empties the keychain too" if MAC and plan["keys"] and steps[-1][0] == "program"
               else "look at them first: " + "; ".join(plan["unready"]) if plan["unready"]
               else f"rm -r {' '.join(shlex.quote(str(path)) for path in plan['records'])}" if steps[-1][0] == "program" else f"{again} --purge"))
    say("Nyx is removed.")
    return 0

