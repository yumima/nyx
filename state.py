# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx's working memory: runs, their saved steps, actions that happen once, and demotions. See docs/DESIGN.md, sections 3, 7 and 8.

    with state.lock(folder):                       # one at a time changes the record
        s = state.State(folder / "state.db")
        s.step(run, "sorted", sort)                # after a crash, a saved step is not run again
        s.once(action, app, job, "reply", send, find)   # the same action sent twice happens once

An action's id is made from its inputs, so a second attempt carries the same id. Before an action,
its intent is saved. If Nyx then crashes, the next attempt can't know from its own memory whether the
action happened, so it looks outside with `find` (for instance, for the hidden nyx:<id> marker on
GitHub). When it can't look, the answer is unknown, and unknown is never repeated.
"""
import contextlib
import fcntl
import hashlib
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import threading
import time

import nyx
from limits import BUILDS_AT_ONCE

RANK = list(nyx.MODES)   # from least to most freedom
SCHEMA = """
create table if not exists steps (run text, name text, result text not null, at real not null, primary key (run, name));
create index if not exists steps_by_name on steps (name);   -- which run made an item is looked up for each one a page counts
create table if not exists actions (id text primary key, app text not null, job text not null, kind text not null,
    status text not null check (status in ('intended', 'done')), result text, at real not null);
create table if not exists approvals (id text, content text, who text, at real not null, later real not null default 0, primary key (id, content, who));   -- later: the time a yes says the effect is carried out at, not before; 0 for at once
create table if not exists items (id text primary key, app text not null, job text not null, kind text not null, content text not null,
    marks text not null, status text not null, reason text not null, ref text, made real not null, changed real not null);
create table if not exists seen (app text, job text, input text, at real not null, primary key (app, job, input));
create table if not exists ran (app text, job text, at real not null, ok integer not null, primary key (app, job));
create table if not exists said (about text primary key, what text not null);
create table if not exists same (app text, job text, key text, item text not null, times integer not null, last real not null, over real, run text,
    primary key (app, job, key, item));
create table if not exists started (app text not null, what text not null, at real not null);
create table if not exists verdicts (id text primary key, verdict text not null check (verdict in ('right', 'wrong')), who text not null, why text not null, at real not null);
create table if not exists runs (app text not null, job text not null, at real not null, ok integer not null, took real, mark text, idle integer, came text);
create table if not exists turns (app text not null, job text not null, at real not null, engine text not null, model text not null, came text not null);   -- what each asking of an engine came to: made, nothing or failed
create table if not exists makers (id text primary key, engine text not null, model text not null);   -- which engine and model made an item, as Nyx chose it
create table if not exists merges (id text primary key, proposed integer, went integer, added integer, why text not null, at real not null);   -- how much review changed of a merged pull request, in lines: proposed, how many of them went in, and added at review; null where it can't be told, and why
create table if not exists idle (app text not null, job text not null, input text not null, cause text not null, said text not null, at real not null);   -- a coding task nothing came of: the cause as Nyx measured it, and the end of what the engine said
create table if not exists stuck (app text, job text, input text, engine text not null, told text not null, task text not null, cause text not null, times integer not null,
    aside real not null default 0, item text not null default '', primary key (app, job, input));   -- a task its engine got nowhere with: how often in a row with the same cause, when it was set aside (0 while it is counted), and the item that stands for it
create table if not exists versions (app text, job text, mark text, main text not null, at real not null, primary key (app, job, mark));
create table if not exists told (id text primary key, brief text not null);
create table if not exists lessons (source text primary key, app text not null, job text not null, verdict text not null, text text not null,
    who text not null, at real not null, written text not null, status text not null check (status in ('proposed', 'told', 'retired')), decided text not null, tested text not null, without text not null,
    engine text not null, model text not null, tried text not null, tried_engine text not null, tried_model text not null, tried_at real not null, told_at real not null);   -- engine and model: whose work it was learned from, "" where not known; tried: what came of its last comparison, the engine and model it was made with, and when; told_at: when it was first told, 0 where not known
create table if not exists watched (source text not null, item text not null, since integer not null, had integer, at real not null, primary key (source, item));   -- a reviewed change counted once for a lesson: was its maker told the lesson, and had it the lesson's fault, null where that can't be known
create table if not exists asks (id text primary key, app text not null, job text not null, text text not null, who text not null, at real not null);
create table if not exists brought (id text primary key, counts text not null, at real not null);   -- what an effect brought, in numbers, as its connector last told
create table if not exists used (engine text not null, at real not null, tokens_in integer not null, tokens_out integer not null);   -- what an outside model's address counted for one answer
create table if not exists askings (id integer primary key, app text not null, job text not null, engine text not null, model text not null, input text not null,
    item text not null default '', at real not null, took real, built integer not null default 0);   -- each time a coding engine was given a task, and the pull request it went into; took is null where the time is not known; built is 1 where that pull request was first made of it, and 0 for a revision's
create table if not exists edited (id text primary key);   -- the items a person changed before saying yes
create table if not exists rounds (item text, base text, who text not null, asked text not null, stands text not null, at real not null,
    why text not null default '', was text not null default '', revised integer not null default 0, primary key (item, base));   -- what was asked for of a pull request, one row for each commit it was asked of; stands is asked, made (committed here, not yet at the code host), pushed or handed (back to the authority, and why); was is the item's content before the revision, and revised says that one was made, also once was is forgotten
create table if not exists tries (app text not null, address text not null, at real not null, ok integer);   -- the monitor's askings: 1 it answered, 0 it did not, null when no address answered at all
create table if not exists readings (app text, job text, source text, thing text, input text, times integer not null, last integer not null, at real not null,
    primary key (app, job, source, thing, input));   -- what a job read of each thing of a source; last is 1 for what it was handed of it the last time, at when
create table if not exists failing (app text, source text, times integer not null, since real not null, at real not null, why text not null, primary key (app, source));   -- a source that can't be read now
create table if not exists signed (app text, connector text, location text, key text, who text not null, why text not null, at real not null, primary key (app, connector, location, key));   -- how the last sign-in tried with a key ended: as whom, or why not
create table if not exists reads (app text, source text, location text not null, at real not null, primary key (app, source));   -- when a source was last read, and where it was then
create table if not exists demotions (app text, job text, mode text not null, reason text not null, at real not null, primary key (app, job));
create table if not exists suggested (item text, mark text, app text not null, job text not null, kind text not null, engine text not null, model text not null, content text not null, status text not null,
    came text not null, label text not null, does text not null, why text not null, wrong_if text not null, missing text not null, cut text not null, short text not null, at real not null, answered text not null, answered_at real not null, primary key (item, mark));   -- what a strong engine suggested for an item as it stood then, which is its mark; content is a fingerprint, never the words; answered is what the owner then said, yes, no, words or again, and '' while they said nothing
create table if not exists instead (item text primary key, app text not null, job text not null, words text not null, who text not null, at real not null,
    input text not null, stands text not null, why text not null, new text not null);   -- what a person wants done in place of a waiting plan, in their words: the last asking for each plan; input names that asking to the job, stands is asked, nothing (why says why no other plan came) or replaced (by the item new); why beside asked says why the job can't be asked now
"""
SUGGESTION = ("item", "mark", "app", "job", "kind", "engine", "model", "content", "status", "came", "label", "does", "why", "wrong_if", "missing", "cut", "short", "at")   # the columns of `suggested` that hold the suggestion; the answer to it stands beside them


class Busy(Exception):
    """Another holds the lock."""


WAIT = 10    # seconds a command waits for the one lock before it says that it is held; a cycle waits six times as long
HELD = {}    # the one lock as this program holds it now: (folder, thread) -> its open file
IN_LINE = {} # the engines' line, as this program stands in it now: (folder, thread) -> its open file
AWAY = set() # and whoever of them has let it go for some long work
TURN = threading.Lock()   # the tasks of one program take their turns among themselves, and only then ask for the one lock


ABSENT = object()   # what `find` returns when it looked and the action certainly did not happen


class Unknown(Exception):
    """An action was started and it can't be told whether it happened. Never repeat it; a person decides."""


def digest(content):
    """A fingerprint of what an action would do, whatever the order of its fields."""
    return hashlib.sha256(json.dumps(content, sort_keys=True, default=str).encode()).hexdigest()


def account_of(table):
    """The place a key signs in at: a location without the ending that asks for an account's figures."""
    return table["location"].rstrip("/").removesuffix("/figures")


def action_id(app, job, kind, *inputs):
    """The same inputs give the same id, whatever their order inside a dict."""
    text = json.dumps([app, job, kind, *inputs], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()[:20]


@contextlib.contextmanager
def lock(folder, patient=False):
    """The one lock, on Nyx's record: whoever reads the record and changes it holds this, one at a time. It is held for
    the length of some record-keeping, and let go while an engine works or tests run: see `away`. A second holder waits
    a few seconds, then is refused; it never shares."""
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "lock", "w") as handle:
        until = time.monotonic() + WAIT * (6 if patient else 1)
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= until:
                    raise Busy(f"another holds {folder / 'lock'}") from None
                time.sleep(0.05)
        mine = (str(folder), threading.get_ident())
        before = HELD.get(mine)   # the same thread, away from the lock it holds, may take it for a moment
        HELD[mine] = handle
        try:
            yield
        finally:
            HELD.pop(mine, None)
            if before is not None:
                HELD[mine] = before
            fcntl.flock(handle, fcntl.LOCK_UN)


@contextlib.contextmanager
def away(folder):
    """Let the one lock go for the length of some long work, and take it again afterwards, however long that takes.
    Whoever doesn't hold it does the work as they are."""
    handle = HELD.get((str(folder), threading.get_ident()))
    if handle is None:
        yield
        return
    mine = (str(folder), threading.get_ident())
    fcntl.flock(handle, fcntl.LOCK_UN)
    AWAY.add(mine)
    try:
        yield
    finally:
        fcntl.flock(handle, fcntl.LOCK_EX)
        AWAY.discard(mine)


@contextlib.contextmanager
def keeping(st):
    """The record, to write to from wherever the caller is: in the middle of long work, away from the one lock, or in a
    task beside others. Whoever holds the lock now writes as they are; anyone else takes it for that moment, and a
    task that is not the cycle itself writes through a connection of its own."""
    if not isinstance(st, State):   # a record that is no file of this computer has no lock to take
        yield st
        return
    folder, mine = st.path.parent, (str(st.path.parent), threading.get_ident())
    with contextlib.ExitStack() as held:
        if mine not in HELD or mine in AWAY:
            held.enter_context(TURN)
            held.enter_context(lock(folder, patient=True))
        if st.thread == threading.get_ident():
            yield st
        else:
            own = State(st.path)
            held.callback(own.db.close)
            yield own


def worked_on(folder, name):
    """Does anyone hold the right to work on this application now? Asked of the lock itself, which ends with its holder."""
    with contextlib.suppress(FileNotFoundError), open(folder / "working" / lock_of(name)) as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(handle, fcntl.LOCK_UN)
    return False


def lock_of(name):
    """What the lock of an application's work is called: any name makes a file's."""
    return hashlib.sha256(name.encode()).hexdigest()[:16]


@contextlib.contextmanager
def working(folder, name):
    """The right to work on one application. One holder at a time for each, so no job is done twice at once while the
    one lock is let go; a second is refused at once. Applications don't wait for each other: each has its own."""
    (folder / "working").mkdir(parents=True, exist_ok=True)
    with open(folder / "working" / lock_of(name), "w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Busy(f"another cycle is working on {name}") from None
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def mark_of(folder, what, program):
    return folder / f"{what}.{hashlib.sha256(str(program).encode()).hexdigest()[:8]}"


def marked(folder, what, program):
    """Say that this program, of the copy of Nyx in the folder `program`, works on this record until it ends or closes
    what this returns: "loop" for the loop and for each cycle, "open" for what an owner has open in a terminal. The mark
    is a lock that any number share, so one that died leaves none."""
    folder.mkdir(parents=True, exist_ok=True)
    path = mark_of(folder, what, program)
    while True:
        mark = open(path, "a+")   # to read and to write: a folder on another computer wants both
        fcntl.flock(mark, fcntl.LOCK_SH)
        with contextlib.suppress(FileNotFoundError):
            if path.stat().st_ino == os.fstat(mark.fileno()).st_ino:
                return mark
        mark.close()   # `unmarked` took it away in between


def unmarked(folder):
    """Take away the marks that nobody holds: each copy of Nyx that ever worked on this record left the file of its own."""
    for path in (*folder.glob("loop.*"), *folder.glob("open.*")):
        with contextlib.suppress(OSError), open(path, "r+") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            path.unlink()


def marks(folder, what, program=None):
    """Does anyone hold this mark, of any copy of Nyx or of the one in `program`? What can't be told counts as held."""
    for path in [mark_of(folder, what, program)] if program else folder.glob(f"{what}.*"):
        try:
            with open(path, "r+") as handle:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except FileNotFoundError:
            continue
        except OSError:
            return True
    return False


@contextlib.contextmanager
def line(folder, given_up=None):
    """The one line the engines of this computer wait in: one model, one piece of work at a time. It is waited for as
    long as it takes, by someone who holds neither the one lock nor anything another in the line needs. With `given_up`,
    a function, the wait ends as soon as that says so; what is told is whether the turn came."""
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "line", "w") as handle:
        while given_up is not None and not given_up():
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.2)
        else:
            if given_up is not None:
                yield False
                return
            fcntl.flock(handle, fcntl.LOCK_EX)
        mine = (str(folder), threading.get_ident())
        IN_LINE[mine] = handle
        try:
            yield True
        finally:
            IN_LINE.pop(mine, None)
            fcntl.flock(handle, fcntl.LOCK_UN)


@contextlib.contextmanager
def out_of_line(folder):
    """Let the engines' line go for the length of some work that needs none of them, and wait in it again afterwards.
    Whoever isn't in it does the work as they are."""
    handle = IN_LINE.get((str(folder), threading.get_ident()))
    if handle is None:
        yield
        return
    fcntl.flock(handle, fcntl.LOCK_UN)
    try:
        yield
    finally:
        fcntl.flock(handle, fcntl.LOCK_EX)


MAC = sys.platform == "darwin"
SETTLES = 60   # seconds after one build began before another is let in beside it: what a build takes shows only after a while
SPARE = 0.5    # the share of the processors and of the memory that must be free for a build to begin beside another


def free_memory():
    """The share of this computer's memory that a new program could have now, or None where that can't be told."""
    try:
        if MAC:
            said = lambda *words: subprocess.run(words, capture_output=True, text=True, timeout=5, check=True).stdout
            return mac_free(said("/usr/bin/vm_stat"), said("/usr/sbin/sysctl", "-n", "hw.memsize"))
        told = dict(line.split(":", 1) for line in pathlib.Path("/proc/meminfo").read_text().splitlines())
        return int(told["MemAvailable"].split()[0]) / int(told["MemTotal"].split()[0])
    except (OSError, ValueError, KeyError, IndexError, ZeroDivisionError, subprocess.SubprocessError):
        return None


def mac_free(pages, whole):
    """The same from what a Mac's own programs say: the pages that are free or can be had without writing them out first."""
    size = int(re.search(r"page size of (\d+) bytes", pages.splitlines()[0] if pages else "")[1]) if "page size of" in pages else 0
    counted = {name.strip(): int(number.strip().rstrip(".")) for name, _, number in (line.partition(":") for line in pages.splitlines()[1:]) if number.strip().rstrip(".").isdigit()}
    free = sum(counted[name] for name in ("Pages free", "Pages inactive", "Pages speculative"))
    return free * size / int(whole) if size else None


def roomy():
    """Has this computer room for one more build beside those that run? What can't be told counts as no."""
    try:
        idle = 1 - os.getloadavg()[0] / (os.cpu_count() or 1)
    except OSError:
        return False
    memory = free_memory()
    return memory is not None and idle >= SPARE and memory >= SPARE


def build_begins(folder, most):
    """Take a place for one build, or None where it has to wait. The first always has one. Another is let in beside it
    only while fewer than `most` run, the last one began a while ago, and this computer has room. A place is a lock, so
    one whose program died is free."""
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "door", "a") as door:   # one looks at a time, so that two never take the same room
        fcntl.flock(door, fcntl.LOCK_EX)
        for note in folder.glob("waits.*"):   # only here, where none is just being written: one that nobody holds is of a program that died
            with contextlib.suppress(OSError), open(note) as handle:
                fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
                note.unlink(missing_ok=True)
        free, taken = None, 0
        for path in (folder / str(number) for number in range(BUILDS_AT_ONCE)):   # all of them: the owner may have lowered the number since
            handle = open(path, "w")
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                taken += 1
                handle.close()
                continue
            if free is None:
                free = handle
            else:
                handle.close()
        since = time.time() - os.fstat(door.fileno()).st_mtime
        if free is None or taken and (taken >= most or 0 <= since < SETTLES or not roomy()):
            if free is not None:
                free.close()
            return None
        os.utime(door.fileno())
        return free


@contextlib.contextmanager
def building(folder, app, most=lambda: BUILDS_AT_ONCE, held=lambda: False, look=1.0):
    """A place among the builds of this computer: an application's tests and what makes them ready. It is waited for as
    long as it takes, by someone who holds no lock another build needs, and a note says so meanwhile. While `held` says
    that the application is stopped, one that waits stays where it is and others go ahead; what it raises ends the wait.
    `most` is asked at each look, since the owner may change the number meanwhile. What is told is whether it waited."""
    place, note = build_begins(folder, most()), None
    try:
        if place is None:
            note = folder / f"waits.{os.getpid()}.{threading.get_ident()}"
            with open(folder / "door", "a") as door:
                fcntl.flock(door, fcntl.LOCK_EX)
                waiting = open(note, "w")   # a lock on it lasts as long as the one who waits
                fcntl.flock(waiting, fcntl.LOCK_EX)
                waiting.write(json.dumps(app))
                waiting.flush()
            try:
                while place is None:
                    time.sleep(look)
                    place = None if held() else build_begins(folder, most())
            finally:
                note.unlink(missing_ok=True)
                waiting.close()
        yield note is not None
    finally:
        if place is not None:
            place.close()


def builds_waiting(folder):
    """The applications of which a build waits now for a place."""
    found = set()
    for path in folder.glob("waits.*"):
        with contextlib.suppress(OSError, ValueError), open(path) as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)   # nobody holds it: the one who waited died
            except BlockingIOError:
                found.add(str(json.load(handle)))
    return found


class State:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.thread = pathlib.Path(path), threading.get_ident()   # a connection is its thread's alone
        self.db = sqlite3.connect(path, isolation_level=None)   # every write below is its own transaction
        self.db.executescript(SCHEMA)
        self.grown()

    def grown(self):
        """A record written before a table gained a column gets that column, empty: nothing kept is lost or changed.
        One that has a column more, from another Nyx, keeps it: every write here names the columns it fills. Where that one can't be left empty the write fails, and is never passed over as if the row were there.
        What a column means is never converted, and none is taken away; a change of that kind needs a person."""
        wanted = sqlite3.connect(":memory:")
        wanted.executescript(SCHEMA)
        for (table,) in wanted.execute("select name from sqlite_master where type = 'table'").fetchall():
            have = {row[1] for row in self.db.execute(f"pragma table_info({table})")}
            for _, name, kind, needed, _, key in wanted.execute(f"pragma table_info({table})").fetchall():
                if name not in have and not key:
                    empty = "''" if kind.lower() == "text" else "0"
                    with contextlib.suppress(sqlite3.OperationalError):   # another Nyx on this computer gave it the column a moment ago
                        self.db.execute(f"alter table {table} add column {name} {kind}" + (f" not null default {empty}" if needed else ""))
        wanted.close()

    def step(self, run, name, work):
        """The saved result of this step, or the result of doing it now. The result must be JSON.

        A result may hold a customer's words, so steps are kept only as long as a run may still resume: see forget.
        """
        row = self.db.execute("select result from steps where run = ? and name = ?", (run, name)).fetchone()
        if row:
            return json.loads(row[0])
        result = work()
        self.db.execute("insert into steps (run, name, result, at) values (?, ?, ?, ?)", (run, name, json.dumps(result), time.time()))
        return result

    def note(self, run, name, result):
        """Keep a result with a run's steps; the last one written counts."""
        self.db.execute("insert into steps (run, name, result, at) values (?, ?, ?, ?) on conflict (run, name) do update set result = excluded.result, at = excluded.at", (run, name, json.dumps(result), time.time()))

    def noted(self, run, name):
        """What `note` last kept under this name, or None."""
        row = self.db.execute("select result from steps where run = ? and name = ?", (run, name)).fetchone()
        return json.loads(row[0]) if row else None

    def made_by(self, run):
        """The ids of the items one run made, from Nyx's own record."""
        return [name[5:] for (name,) in self.db.execute("select name from steps where run = ? and name like 'made/%'", (run,))]

    def given_since(self, app, since):
        """What each run of an application's jobs was given since a time, as far as it is kept: [(the run, the ids, the texts, when)]."""
        rows = self.db.execute("select one.run, one.result, two.result, one.at from steps one join steps two on two.run = one.run and two.name = 'input' where one.name = 'given' and one.at >= ?", (since,)).fetchall()
        ours = {row[0] for row in self.db.execute("select input from seen where app = ?", (app,))}
        return [(run, ids, texts, at) for run, given, shown, at in rows if (ids := json.loads(given)) and (texts := json.loads(shown)) and ids[0] in ours]

    def given_all(self):
        """What every run kept was given, the oldest first: [(the run, the ids of its inputs, when, the ids of the items it made)]."""
        found = {}
        for run, given, at, made in self.db.execute("select one.run, one.result, one.at, two.name from steps one left join steps two on two.run = one.run and two.name >= 'made/' and two.name < 'made0' where one.name = 'given' order by one.at, one.rowid, two.at, two.rowid"):   # '0' comes right after '/'
            found.setdefault(run, (run, json.loads(given), at, []))[3].extend([made[5:]] if made else [])
        return list(found.values())

    def made_from(self, id, by=None):
        """What Nyx kept of the run that made an item: (the texts the engine was shown, the ids of everything made from them);
        None when nothing is kept, which is so once steps are forgotten. With `by`, a time, None too when that run was
        shown its texts later: it only found the same again."""
        row = self.db.execute("select run from steps where name = ? order by at limit 1", (f"made/{id}",)).fetchone()   # the first run that made it: the one a person judged it from
        shown = row and self.db.execute("select result from steps where run = ? and name = 'input' and (? is null or at <= ?)", (row[0], by, by)).fetchone()
        if not shown:
            return None
        return json.loads(shown[0]), [name[5:] for (name,) in self.db.execute("select name from steps where run = ? and name like 'made/%'", (row[0],))]

    def runs_of(self, id):
        """Every run that made an item or found it again, and when, the first one first: [(run, the time)]."""
        return [tuple(row) for row in self.db.execute("select run, at from steps where name = ? order by at", (f"made/{id}",))]

    def run_of(self, id):
        """The first run that made an item, which is the one `made_from` tells of; None when it is not kept."""
        row = self.db.execute("select run from steps where name = ? order by at limit 1", (f"made/{id}",)).fetchone()
        return row[0] if row else None

    def not_made(self, run, id):
        """Take an item out of what a run made: nothing that run made is tied to it."""
        self.db.execute("delete from steps where run = ? and name = ?", (run, f"made/{id}"))

    def once(self, id, app, job, kind, do, find=None):
        """Do an action at most once.

        After a crash, `find(id)` looks outside. It returns the earlier result, or ABSENT when it is certain
        there is none. Anything else, None included, means it can't tell (a search index that lags, a
        timeout), and the action stays unknown.
        """
        row = self.db.execute("select status, result from actions where id = ?", (id,)).fetchone()
        if row and row[0] == "done":
            return json.loads(row[1])
        began = None
        if row:   # intended, and then a crash: did it happen?
            if find is None:
                raise Unknown(f"action {id} was started, and there is no way to look whether it happened")
            result = find(id)
            if result is None:
                raise Unknown(f"action {id} was started, and looking outside couldn't tell whether it happened")
            if result is ABSENT:
                result = do()
            else:
                began = self.started(id)   # it happened then, and not now: a day's limit counts by it
        else:
            self.db.execute("insert into actions (id, app, job, kind, status, result, at) values (?, ?, ?, ?, 'intended', null, ?)", (id, app, job, kind, time.time()))
            result = do()
        self.db.execute("update actions set status = 'done', result = ?, at = ? where id = ?", (json.dumps(result), began or time.time(), id))
        return result

    def unknown(self):
        """Actions that were started and never finished. Each needs a look outside, or a person."""
        return [row[0] for row in self.db.execute("select id from actions where status = 'intended' order by at")]

    def started_since(self, kind, since, app=None):
        """How many actions of one kind were started since a time, for the guard's limits. One that may have happened counts as one that did."""
        query, values = "select count(*) from actions where kind = ? and at >= ?", [kind, since]
        if app is not None:
            query, values = query + " and app = ?", values + [app]
        return self.db.execute(query, values).fetchone()[0]

    def alarms_since(self, since, app):
        """How many letters Nyx's own monitor sent an owner since a time, whatever output they went through."""
        return self.db.execute(f"select count(*) from actions where job = ? and app = ? and at >= ? and kind not in ({', '.join('?' * len(nyx.INSIDE))})", (nyx.MONITOR, app, since, *nyx.INSIDE)).fetchone()[0]

    def add_item(self, id, app, job, kind, content, marks):
        """Keep something a job made. The same thing made twice is kept once; says whether it was new."""
        now = time.time()
        return self.db.execute("insert into items (id, app, job, kind, content, marks, status, reason, ref, made, changed) values (?, ?, ?, ?, ?, ?, 'new', '', null, ?, ?) on conflict do nothing",
                               (id, app, job, kind, json.dumps(content, sort_keys=True), "".join(sorted(marks)), now, now)).rowcount == 1

    def item(self, id):
        row = self.db.execute("select id, app, job, kind, content, marks, status, reason, ref, made, changed from items where id = ?", (id,)).fetchone()
        return None if row is None else {**dict(zip(("id", "app", "job", "kind", "content", "marks", "status", "reason", "ref", "made", "changed"), row)),
                                         "content": json.loads(row[4])}

    def items(self, *statuses, app=None):
        """Items in the given states, oldest first; all of them when none is named."""
        query, values = "select id from items where 1", []
        if statuses:
            query, values = query + f" and status in ({','.join('?' * len(statuses))})", [*statuses]
        if app is not None:
            query, values = query + " and app = ?", values + [app]
        return [self.item(row[0]) for row in self.db.execute(query + " order by made, id", values)]

    def contents(self, app=None):
        """Every item, asked for once however many there are: to look through what they hold. None of them has its reason or its reference."""
        names = ("id", "app", "job", "kind", "content", "marks", "status", "changed")
        rows = self.db.execute(f"select {', '.join(names)} from items where ? is null or app = ?", (app, app))
        return [{**(one := dict(zip(names, row))), "content": json.loads(one["content"])} for row in rows]

    def find_item(self, start):
        """The one item whose id begins like this; None when there is none, or more than one."""
        rows = self.db.execute("select id from items where id like ? escape '!'", (start.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%",)).fetchall()
        return self.item(rows[0][0]) if len(rows) == 1 and start else None

    @contextlib.contextmanager
    def whole(self):
        """Every change made within this is kept, or none is."""
        self.db.execute("begin immediate")
        try:
            yield
        except BaseException:
            self.db.execute("rollback")
            raise
        self.db.execute("commit")

    def set_item(self, id, status, reason, ref=None):
        self.db.execute("update items set status = ?, reason = ?, ref = coalesce(?, ref), changed = ? where id = ?", (status, reason, ref, time.time(), id))

    def result(self, id):
        """What a finished action returned, or None."""
        row = self.db.execute("select result from actions where id = ? and status = 'done'", (id,)).fetchone()
        return json.loads(row[0]) if row else None

    def edit_item(self, id, content):
        """Change what a waiting item says. An earlier yes was for other content, so it no longer counts."""
        self.db.execute("update items set content = ?, changed = ? where id = ?", (json.dumps(content, sort_keys=True), time.time(), id))
        self.db.execute("insert into edited (id) values (?) on conflict do nothing", (id,))

    def renewed(self, id, kind, content):
        """Bring up to date what a letter of Nyx's own says and the output it goes through; no person's yes hangs on it, and no person changed it."""
        self.db.execute("update items set kind = ?, content = ? where id = ?", (kind, json.dumps(content, sort_keys=True), id))

    def edited(self):
        """The ids of the items a person changed."""
        return {row[0] for row in self.db.execute("select id from edited")}

    def rounds(self, id):
        """What was asked for of a pull request, the oldest first: [{"base", "who", "asked", "stands", "at", "why", "was"}], base being the commit it was asked of."""
        return [dict(zip(("base", "who", "asked", "stands", "at", "why", "was"), row)) for row in self.db.execute("select base, who, asked, stands, at, why, was from rounds where item = ? order by at, rowid", (id,))]

    def revised(self):
        """The ids of the pull requests that were revised after changes were asked for: what stands in the item now is a later change than the one first proposed."""
        return {id for (id,) in self.db.execute("select distinct item from rounds where revised = 1 or was != ''")}

    def round_asked(self, id, base, who, asked):
        """Keep what is asked for of one commit of a pull request. Said anew, the later words stand, while nothing came of the earlier ones yet."""
        self.db.execute("insert into rounds (item, base, who, asked, stands, at) values (?, ?, ?, ?, 'asked', ?) "
                        "on conflict (item, base) do update set who = excluded.who, asked = excluded.asked where rounds.stands = 'asked'", (id, base, who, asked, time.time()))

    def round_dropped(self, id, base):
        """What was asked for of this commit was taken back before anything came of it."""
        self.db.execute("delete from rounds where item = ? and base = ? and stands = 'asked'", (id, base))

    def round_made(self, id, base, content):
        """What was asked for of this commit is made: the item has this new content, and the round keeps the one it had. No person changed it, so it is not among the edited."""
        with self.whole():
            if self.db.execute("update rounds set was = (select content from items where id = ?), stands = 'made', revised = 1 where item = ? and base = ? and stands = 'asked'", (id, id, base)).rowcount:
                self.db.execute("update items set content = ?, changed = ? where id = ?", (json.dumps(content, sort_keys=True), time.time(), id))

    def round_undone(self, id, base):
        """A revision that never reached the code host is taken back: the item has its earlier content again, and what was asked for stands as asked."""
        with self.whole():
            if self.db.execute("update items set content = (select was from rounds where item = ? and base = ?), changed = ? where id = ? and exists (select 1 from rounds where item = ? and base = ? and stands = 'made')",
                               (id, base, time.time(), id, id, base)).rowcount:
                self.db.execute("update rounds set stands = 'asked', was = '', revised = 0 where item = ? and base = ?", (id, base))

    def round_pushed(self, id, base):
        """The revision made for this commit is at the code host, from now on."""
        self.db.execute("update rounds set stands = 'pushed', at = ? where item = ? and base = ?", (time.time(), id, base))

    def round_handed(self, id, base, why):
        """The pull request is handed back to the authority at this commit, and why. It is the last round from now on, whichever commit it is of."""
        self.db.execute("insert into rounds (item, base, who, asked, stands, at, why) values (?, ?, '', '', 'handed', ?, ?) "
                        "on conflict (item, base) do update set stands = excluded.stands, at = excluded.at, why = excluded.why", (id, base, time.time(), why))

    def ask_instead(self, item, app, job, words, who, input):
        """Keep what a person wants done in place of a waiting plan. Said anew, the later words stand, and `input` names them to the job."""
        self.db.execute("insert into instead (item, app, job, words, who, at, input, stands, why, new) values (?, ?, ?, ?, ?, ?, ?, 'asked', '', '') on conflict (item) do update set "
                        "words = excluded.words, who = excluded.who, at = excluded.at, input = excluded.input, stands = 'asked', why = '', new = ''", (item, app, job, words, who, time.time(), input))

    def instead(self, item):
        """What a person last wanted done in place of this plan and how that stands, or None."""
        names = ("item", "app", "job", "words", "who", "at", "input", "stands", "why", "new")
        row = self.db.execute(f"select {', '.join(names)} from instead where item = ?", (item,)).fetchone()
        return dict(zip(names, row)) if row else None

    def instead_of(self, new):
        """What was asked for in place of the plan that this one took the place of, or None where it took none."""
        row = self.db.execute("select item from instead where new = ? and new != ''", (new,)).fetchone()
        return self.instead(row[0]) if row else None

    def insteads(self, app, job):
        """What this job is still to be asked in place of its plans that wait, the oldest first."""
        rows = self.db.execute("select item from instead where app = ? and job = ? and stands = 'asked' and item in (select id from items where status = 'waiting') order by at, rowid", (app, job)).fetchall()
        return [self.instead(item) for (item,) in rows]

    def instead_stands(self, item, stands, why="", new=""):
        """How the asking in place of a plan stands from now on, and why."""
        self.db.execute("update instead set stands = ?, why = ?, new = ? where item = ?", (stands, why, new, item))

    def approved(self):
        """The ids of the items a person said yes to."""
        return {row[0] for row in self.db.execute("select distinct id from approvals")}

    def yeses(self):
        """id -> when a person first said yes to it, for every item with a yes that counts."""
        return dict(self.db.execute("select id, min(at) from approvals group by id"))

    def keep_suggestion(self, row):
        """Keep what an engine suggested for an item as it stood: one for each mark, the latest."""
        self.db.execute(f"insert into suggested ({', '.join(SUGGESTION)}, answered, answered_at) values ({', '.join('?' * len(SUGGESTION))}, '', 0)"
                        f" on conflict (item, mark) do update set {', '.join(f'{name} = excluded.{name}' for name in (*SUGGESTION, 'answered', 'answered_at') if name not in ('item', 'mark'))}", [row[name] for name in SUGGESTION])

    def was_suggested(self, id):
        """Was anything ever suggested for this item?"""
        return self.db.execute("select 1 from suggested where item = ? and came = 'suggested'", (id,)).fetchone() is not None

    def suggestion_answered(self, item, mark, word):
        """Keep what the owner answered beside the suggestion for this item as it stood, which is its mark. An asking that
        suggested nothing takes no answer, and one suggestion is answered once."""
        self.db.execute("update suggested set answered = ?, answered_at = ? where item = ? and mark = ? and came = 'suggested' and answered = ''", (word, time.time(), item, mark))

    def suggestions_answered(self):
        """Every suggestion the owner answered, with that answer, the newest answer first."""
        names = (*SUGGESTION, "answered", "answered_at")
        return [dict(zip(names, row)) for row in self.db.execute(f"select {', '.join(names)} from suggested where answered != '' order by answered_at desc, rowid desc")]

    def suggestion(self, item, mark):
        """What was suggested for an item as this mark says it stood, or None."""
        row = self.db.execute(f"select {', '.join(SUGGESTION)} from suggested where item = ? and mark = ?", (item, mark)).fetchone()
        return dict(zip(SUGGESTION, row)) if row else None

    def forget_items(self, before, open_states, asked=()):
        """Empty the content of closed items made from strangers' text or private data and last changed before a time.
        Which item one was made for is kept: it is a number, and tells of a plan that something came of it. Those in
        `asked`, by their ids, still wait for a person's answer though they are closed, and are left. Returns how many."""
        marks = ",".join("?" * len(open_states))
        old = self.db.execute(f"select id, content from items where marks != '' and changed < ? and status not in ({marks}) and content not like '{{\"forgotten\": true%'", (before, *open_states)).fetchall()
        old = [(id, content) for id, content in old if id not in asked]
        for id, content in old:
            made_for = json.loads(content).get("for")
            self.db.execute("update rounds set revised = (revised = 1 or was != ''), asked = '', was = '' where item = ?", (id,))   # first: one that is emptied is not looked at again
            self.db.execute("update suggested set why = '', wrong_if = '', missing = '', short = '' where item = ?", (id,))
            self.db.execute("update instead set words = '' where item = ?", (id,))
            self.db.execute("update items set content = ? where id = ?", (json.dumps({"forgotten": True, **({"for": made_for} if isinstance(made_for, str) else {})}), id))
        return len(old)

    def last_ran(self, app, job):
        """When a job was last tried and whether that went through: (time or None, ok)."""
        row = self.db.execute("select at, ok from ran where app = ? and job = ?", (app, job)).fetchone()
        return (row[0], bool(row[1])) if row else (None, True)

    def ran(self, app, job, at, ok=True):
        self.db.execute("insert into ran (app, job, at, ok) values (?, ?, ?, ?) on conflict (app, job) do update set at = excluded.at, ok = excluded.ok", (app, job, at, int(ok)))

    def news(self, about, what, unsaid=None):
        """Is this different from what was last said about the same thing? A running Nyx records a standing condition once, not each minute."""
        row = self.db.execute("select what from said where about = ?", (about,)).fetchone()
        self.db.execute("insert into said (about, what) values (?, ?) on conflict (about) do update set what = excluded.what", (about, what))
        return (row[0] if row else unsaid) != what   # `unsaid` is what goes without saying before anything was said

    def said_of(self, about):
        """What was last said about a thing; None when nothing was."""
        row = self.db.execute("select what from said where about = ?", (about,)).fetchone()
        return row[0] if row else None

    def say(self, about, what):
        self.db.execute("insert into said (about, what) values (?, ?) on conflict (about) do update set what = excluded.what", (about, what))

    def unsay(self, about):
        """Forget what was last said about a thing."""
        self.db.execute("delete from said where about = ?", (about,))

    def against(self):
        """The ids of the effects a person said no to, or wanted taken back, though it couldn't be told whether they are outside."""
        return {row[0] for row in self.db.execute("select substr(about, 9) from said where about like 'against/%'")}

    def own_words(self):
        """The ids of the effects whose words are Nyx's own, that something somebody wrote of is mended: no job made them, so they count for none."""
        return {row[0] for row in self.db.execute("select substr(about, 8) from said where about like 'mended/%'")}

    def doubted(self):
        """{an effect's id: when it became one of which it couldn't be told}, for each a person answered or let go of since."""
        return {id: float(at) for id, at in self.db.execute("select substr(about, 9), what from said where about like 'doubted/%'")}

    def undoubted(self, id):
        self.unsay(f"doubted/{id}")

    def last_seen(self, app, job, start):
        """The newest input a job was given whose id begins like this, or None."""
        row = self.db.execute("select input from seen where app = ? and job = ? and input like ? escape '!' order by at desc, rowid desc limit 1",
                              (app, job, start.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%")).fetchone()
        return row[0] if row else None

    def started(self, id):
        """When an action that is not finished was started; None for any other."""
        row = self.db.execute("select at from actions where id = ? and status = 'intended'", (id,)).fetchone()
        return row[0] if row else None

    def begun(self, id):
        """Was an action of this name started, whether it was finished or not?"""
        return self.db.execute("select 1 from actions where id = ?", (id,)).fetchone() is not None

    def taken(self, id, took):
        """Keep of an action that its network took it and has not finished it: {"taken": the network's name for it, …}. When it was started stays as it is: the daily limit counts by it."""
        self.db.execute("update actions set result = ? where id = ? and status = 'intended'", (json.dumps(took), id))

    def taken_as(self, id):
        """What `taken` kept of an action that is not finished; None when its network took none."""
        row = self.db.execute("select result from actions where id = ? and status = 'intended'", (id,)).fetchone()
        return json.loads(row[0]) if row and row[0] else None

    def not_started(self, id):
        """Take back the note that an action was started, when it is certain that nothing happened."""
        self.db.execute("delete from actions where id = ? and status = 'intended'", (id,))

    def happened(self, id, result):
        """Keep, on a person's word, that an action of which it couldn't be told did happen. When it was started stays as it is: the daily limit counts by it."""
        self.db.execute("update actions set status = 'done', result = ? where id = ? and status = 'intended'", (json.dumps(result), id))

    def bring(self, id, counts, at):
        """Keep what an effect brought, as its connector told it now: {name: count}."""
        self.db.execute("insert into brought (id, counts, at) values (?, ?, ?) on conflict (id) do update set counts = excluded.counts, at = excluded.at", (id, json.dumps(counts, sort_keys=True), at))

    def brought(self):
        """id -> (what the effect brought, when that was told), for every effect whose figures are known."""
        return {id: (json.loads(counts), at) for id, counts, at in self.db.execute("select id, counts, at from brought")}

    def never_done(self, id):
        """Forget an action whose result is gone from where it was, so that it is done anew."""
        self.db.execute("delete from actions where id = ?", (id,))

    def standing(self, app, job, key):
        """The item that stands for this thing now, if it was found before and is not over: (item id, times seen)."""
        return self.db.execute("select item, times from same where app = ? and job = ? and key = ? and over is null", (app, job, key)).fetchone()

    def stands_for(self, item):
        """The things this item stands for now, each by its key."""
        return [key for (key,) in self.db.execute("select key from same where item = ? and over is null", (item,))]

    def let_go(self, item):
        """The thing this item stands for is over: found again, it is a new item."""
        self.db.execute("update same set over = ? where item = ? and over is null", (time.time(), item))

    def ended(self, app, job, key):
        """The item that last stood for this thing and is over; None when there was none."""
        row = self.db.execute("select item from same where app = ? and job = ? and key = ? and over is not null order by over desc", (app, job, key)).fetchone()
        return row[0] if row else None

    def back(self, app, job, key, item):
        """The thing an item stood for is there again, and the item stands for it once more."""
        self.db.execute("update same set over = null where app = ? and job = ? and key = ? and item = ?", (app, job, key, item))

    def found(self, app, job, key, item, run):
        """Note that a thing was found: once more for the item that stands for it, or for the first time. One run counts
        once, however often it is gone through again."""
        now, where = time.time(), (app, job, key, item)
        row = self.db.execute("select run from same where app = ? and job = ? and key = ? and item = ?", where).fetchone()
        if row is None:
            self.db.execute("insert into same (app, job, key, item, times, last, over, run) values (?, ?, ?, ?, 1, ?, null, ?)", (*where, now, run))
        elif row[0] != run:
            self.db.execute("update same set times = times + 1, last = ?, run = ? where app = ? and job = ? and key = ? and item = ?", (now, run, *where))

    def occurrences(self, app, job, key):
        return self.db.execute("select count(*) from same where app = ? and job = ? and key = ?", (app, job, key)).fetchone()[0]

    def close_unseen(self, app, job, since):
        """What a job's last whole look no longer shows is over. Returns the items it stood for. One that stands for more than one thing is over with the last of them."""
        rows = self.db.execute("select item from same where app = ? and job = ? and over is null group by item having max(last) < ?", (app, job, since)).fetchall()
        for (item,) in rows:
            self.let_go(item)
        return [row[0] for row in rows]

    def seen_times(self, item):
        """How often the thing an item stands for was found, when it was last found and whether it is over; None for an item with no such record."""
        return self.db.execute("select times, last, over from same where item = ? order by over is not null, last desc", (item,)).fetchone()

    def ask(self, id, app, job, text, who):
        """Keep what the owner asked a job to do. The same words asked again are a new asking."""
        self.db.execute("insert into asks (id, app, job, text, who, at) values (?, ?, ?, ?, ?, ?)", (id, app, job, text, who, time.time()))

    def asks(self, app=None, job=None):
        """What the owner asked, the newest first: [{"id", "app", "job", "text", "who", "at"}]."""
        rows = self.db.execute("select id, app, job, text, who, at from asks where (? is null or app = ?) and (? is null or job = ?) order by at desc, rowid desc", (app, app, job, job))
        return [dict(zip(("id", "app", "job", "text", "who", "at"), row)) for row in rows]

    def start(self, app, what):
        """Note that something costly was started, whatever becomes of it."""
        self.db.execute("insert into started (app, what, at) values (?, ?, ?)", (app, what, time.time()))

    def asking_began(self, app, job, engine, model, input):
        """Note that a coding engine is given a task; the id of that asking. How long it took is not known until `asking_ended` says so."""
        return self.db.execute("insert into askings (app, job, engine, model, input, at) values (?, ?, ?, ?, ?, ?)", (app, job, engine, model, input, time.time())).lastrowid

    def asking_ended(self, id, took):
        """The seconds the engine worked, whatever came of it."""
        self.db.execute("update askings set took = ? where id = ?", (took, id))

    def asking_dropped(self, id):
        """The engine never had its turn, so this was no asking."""
        self.db.execute("delete from askings where id = ?", (id,))

    def askings_for(self, app, job, input, item, built=False):
        """The askings of this task that went into no pull request yet went into this one; with `built`, it was first made of them."""
        self.db.execute("update askings set item = ?, built = ? where app = ? and job = ? and input = ? and item = ''", (item, int(built), app, job, input))

    def askings(self, app=None):
        """Every asking of a coding engine, the oldest first; with an application's name, its own alone."""
        names = ("id", "app", "job", "engine", "model", "input", "item", "at", "took", "built")
        return [dict(zip(names, row)) for row in self.db.execute(f"select {', '.join(names)} from askings where ? is null or app = ? order by id", (app, app))]

    def unstart(self, app, what):
        """Take the latest start of this back: it was not made after all."""
        self.db.execute("delete from started where rowid = (select max(rowid) from started where app = ? and what = ?)", (app, what))

    def asked_since(self, engine, since, app=None):
        """How many times an engine that runs outside this computer was asked since a time; with an application's name, by that application alone."""
        return self.db.execute("select count(*) from started where what = ? and at >= ? and (? is null or app = ?)", (f"asked {engine}", since, app, app)).fetchone()[0]

    def last_asked(self, engine):
        """When an engine that runs outside this computer was last asked, its trial too; None when it never was."""
        return self.db.execute("select max(at) from started where what = ?", (f"asked {engine}",)).fetchone()[0]

    def used(self, engine, tokens_in, tokens_out):
        """Keep what a model's address counted for one answer."""
        self.db.execute("insert into used (engine, at, tokens_in, tokens_out) values (?, ?, ?, ?)", (engine, time.time(), tokens_in, tokens_out))

    def used_since(self, engine, since):
        """Of an engine's askings since a time: for how many its address said what it counted, and the tokens of those, in and out."""
        return tuple(self.db.execute("select count(*), coalesce(sum(tokens_in), 0), coalesce(sum(tokens_out), 0) from used where engine = ? and at >= ?", (engine, since)).fetchone())

    def spent(self, since, until):
        """What each engine outside this computer was asked after one time and up to another, and what of that was counted: {engine:
        (times asked, for how many of those its address said what it counted, tokens in, tokens out)}."""
        found = {what.removeprefix("asked "): (asked, 0, 0, 0) for what, asked in self.db.execute("select what, count(*) from started where substr(what, 1, 6) = 'asked ' and at > ? and at <= ? group by what", (since, until))}
        for engine, metered, tokens_in, tokens_out in self.db.execute("select engine, count(*), sum(tokens_in), sum(tokens_out) from used where at > ? and at <= ? group by engine", (since, until)):
            found[engine] = (max(found.get(engine, (0,))[0], metered), metered, tokens_in, tokens_out)   # one asked just before the time began can be counted within it
        return found

    def tried(self, app, address, at, ok):
        """Keep how one asking of a monitored address went: it answered, it did not, or None when that can't be told."""
        self.db.execute("insert into tries (app, address, at, ok) values (?, ?, ?, ?)", (app, address, at, None if ok is None else int(ok)))

    def tries(self, app, address, since):
        """How the askings of an address since a time went: (answered, failed, unknown)."""
        return tuple(self.db.execute("select coalesce(sum(ok = 1), 0), coalesce(sum(ok = 0), 0), coalesce(sum(ok is null), 0) from tries where app = ? and address = ? and at >= ?",
                                     (app, address, since)).fetchone())

    def last_try(self, app, address, since):
        """Whether the newest asking of an address was answered: None where there is none since then, or where it can't be told."""
        row = self.db.execute("select ok from tries where app = ? and address = ? and at >= ? order by at desc, rowid desc limit 1", (app, address, since)).fetchone()
        return None if row is None or row[0] is None else bool(row[0])

    def waits_for_all(self, app):
        """The outputs of an application of which its owner said that every post waits for them."""
        return [row[0].removeprefix(f"waits/{app}/") for row in self.db.execute("select about from said where substr(about, 1, ?) = ?", (len(f"waits/{app}/"), f"waits/{app}/"))]

    def forget_tries(self, before):
        """Delete the askings of monitored addresses older than a time."""
        self.db.execute("delete from tries where at < ?", (before,))

    def starts_since(self, app, what, since):
        return self.db.execute("select count(*) from started where app = ? and what = ? and at >= ?", (app, what, since)).fetchone()[0]

    def run_ended(self, app, job, ok, took=None, mark=None, nothing=None, came=None):
        """Note how one run of a job ended and how long it took, when it had something to do; with the mark of what the
        job was told, and whether it made nothing, where those are known. `came` says of one that did not do its work which it was: skipped or failed. The last fifty of each job are kept."""
        self.db.execute("insert into runs (app, job, at, ok, took, mark, idle, came) values (?, ?, ?, ?, ?, ?, ?, ?)", (app, job, time.time(), int(ok), took, mark, None if nothing is None else int(nothing), "worked" if ok else came))
        self.db.execute("delete from runs where app = ? and job = ? and rowid not in (select rowid from runs where app = ? and job = ? order by rowid desc limit 50)", (app, job, app, job))

    def turn(self, app, job, engine, model, came):
        """Keep what one asking of an engine came to: `made` something, `nothing`, or it `failed`. The last fifty of each
        engine and model for each job are kept, so that one which is asked often pushes out no other."""
        self.db.execute("insert into turns (app, job, at, engine, model, came) values (?, ?, ?, ?, ?, ?)", (app, job, time.time(), engine, model, came))
        which = (app, job, engine, model)
        self.db.execute("delete from turns where app = ? and job = ? and engine = ? and model = ? and rowid not in "
                        "(select rowid from turns where app = ? and job = ? and engine = ? and model = ? order by rowid desc limit 50)", which * 2)

    def turns(self):
        """{(app, job, engine, model): (times it was asked, came to nothing, failed)}, of the askings kept."""
        return {tuple(row[:4]): tuple(row[4:]) for row in self.db.execute(
            "select app, job, engine, model, count(*), sum(came = 'nothing'), sum(came = 'failed') from turns group by app, job, engine, model")}

    def made_with(self, id, engine, model):
        """Note which engine and model made an item. The first maker of an item stays."""
        self.db.execute("insert into makers (id, engine, model) values (?, ?, ?) on conflict do nothing", (id, engine, model))

    def makers(self):
        """id -> (engine, model), for every item whose maker is known."""
        return {id: (engine, model) for id, engine, model in self.db.execute("select id, engine, model from makers")}

    def makers_of(self, id):
        """Every engine whose work is in an item, as (engine, model), the first maker first and then those that revised it."""
        first = self.db.execute("select engine, model from makers where id = ?", (id,)).fetchall()
        return list(dict.fromkeys([*first, *self.db.execute("select engine, model from askings where item = ? and not built and took is not null and engine != '' order by id", (id,))]))

    def merge_kept(self, id, proposed, went, added, why=""):
        """Keep how much review changed of a merged pull request, in lines; None for each where it can't be told, and why. The first word on it stays."""
        self.db.execute("insert into merges (id, proposed, went, added, why, at) values (?, ?, ?, ?, ?, ?) on conflict (id) do nothing", (id, proposed, went, added, why, time.time()))

    def merges(self):
        """id -> {"proposed", "went", "added", "why"}, for every merged pull request that was compared."""
        return {id: {"proposed": proposed, "went": went, "added": added, "why": why} for id, proposed, went, added, why in self.db.execute("select id, proposed, went, added, why from merges")}

    def made_nothing(self, app, job, input, cause, said):
        """Note that nothing came of a coding task: the cause as Nyx measured it, and the end of what the engine said."""
        self.db.execute("insert into idle (app, job, input, cause, said, at) values (?, ?, ?, ?, ?, ?)", (app, job, input, cause, said, time.time()))

    def nothings(self, app, job, most=5):
        """The last coding tasks of a job that nothing came of, newest first."""
        return [dict(zip(("input", "cause", "said", "at"), row)) for row in self.db.execute("select input, cause, said, at from idle where app = ? and job = ? order by rowid desc limit ?", (app, job, most))]

    def got_nowhere(self, app, job, input, engine, told, task, cause):
        """Count that an engine failed on a task: how often in a row now, by the same engine, told the same, of the same task and with the same cause. Anything else begins at 1."""
        row = self.stuck(app, job, input)
        times = row["times"] + 1 if row and (row["engine"], row["told"], row["task"], row["cause"]) == (engine, told, task, cause) else 1
        self.db.execute("insert into stuck (app, job, input, engine, told, task, cause, times, aside, item) values (?, ?, ?, ?, ?, ?, ?, ?, 0, '') on conflict (app, job, input) do update set "
                        "engine = excluded.engine, told = excluded.told, task = excluded.task, cause = excluded.cause, times = excluded.times, aside = 0, item = ''", (app, job, input, engine, told, task, cause, times))
        return times

    def stuck_of(self, app=None, job=None):
        """Every task an engine got nowhere with, counted or set aside, the oldest first."""
        names = ("app", "job", "input", "engine", "told", "task", "cause", "times", "aside", "item")
        return [dict(zip(names, row)) for row in self.db.execute(f"select {', '.join(names)} from stuck where (? is null or app = ?) and (? is null or job = ?) order by rowid", (app, app, job, job))]

    def stuck(self, app, job, input):
        """The same of one task; None when no engine failed on it since it was last built."""
        return next((row for row in self.stuck_of(app, job) if row["input"] == input), None)

    def set_aside(self, app, job, input, item):
        """A task is set aside from now on, and this item stands for it."""
        self.db.execute("update stuck set aside = ?, item = ? where app = ? and job = ? and input = ?", (time.time(), item, app, job, input))

    def set_aside_as(self, item, job=None):
        """The task that was set aside and that this item stands for, with `job` the one of that job; None when there is none."""
        return next((row for row in self.stuck_of(job=job) if row["item"] == item and row["aside"]), None)

    def once_more(self, app, job, input, times):
        """A task that was set aside is tried again, with so many failures counted already."""
        self.db.execute("update stuck set aside = 0, item = '', times = ? where app = ? and job = ? and input = ?", (times, app, job, input))

    def unstuck(self, app, job, input):
        """Nothing is counted of this task any more."""
        self.db.execute("delete from stuck where app = ? and job = ? and input = ?", (app, job, input))

    def last_runs(self, app, job, most=12):
        """A job's last runs, oldest first: when each ended, whether it did its work, how it came out (worked, skipped or failed, "" for one that did not work where which isn't known), and the seconds it took (None when that isn't known)."""
        return [{"at": at, "ok": bool(ok), "came": "worked" if ok else came or "", "took": took} for at, ok, took, came in self.db.execute("select at, ok, took, came from runs where app = ? and job = ? order by rowid desc limit ?", (app, job, most))][::-1]

    def version_seen(self, app, job, mark, main):
        """Note the first time a job was told this: the commit the main branch was at, and when."""
        self.db.execute("insert into versions (app, job, mark, main, at) values (?, ?, ?, ?, ?) on conflict do nothing", (app, job, mark, main, time.time()))

    def versions(self, app, job):
        """Everything a job was ever told, newest first: its mark, the main branch's commit then, when, and how the runs
        kept of it ended: how many, how many failed or were skipped, how many made nothing."""
        runs = {mark: counts for mark, *counts in self.db.execute("select mark, count(*), sum(1 - ok), sum(coalesce(idle, 0)) from runs where app = ? and job = ? group by mark", (app, job))}
        return [{"mark": mark, "main": main, "at": at, "runs": runs.get(mark, (0, 0, 0))[0], "failed": runs.get(mark, (0, 0, 0))[1] or 0, "nothing": runs.get(mark, (0, 0, 0))[2] or 0}
                for mark, main, at in self.db.execute("select mark, main, at from versions where app = ? and job = ? order by at desc, rowid desc", (app, job))]

    def unseen(self, app, job, inputs):
        """Of these input ids, the ones this job was not yet given."""
        seen = {row[0] for row in self.db.execute("select input from seen where app = ? and job = ?", (app, job))}
        return [one for one in inputs if one not in seen]

    def saw(self, app, job, inputs):
        """Remember that a job has worked through these inputs, so it is never handed them again."""
        self.db.executemany("insert into seen (app, job, input, at) values (?, ?, ?, ?) on conflict do nothing", [(app, job, one, time.time()) for one in inputs])

    def unsaw(self, app, job, input):
        """Forget that a job worked through this input, also where it came back to the job under a mark, so it is handed it once more."""
        self.db.execute("delete from seen where app = ? and job = ? and (input = ? or substr(input, 1, ?) = ?)", (app, job, input, len(input) + 1, input + "#"))

    def read_as(self, app, job, source, thing, input, apart=0):
        """The id under which a job is handed what it read of one thing of a source: the input's own the first time, and
        one with a count when the thing came back to it after it was something else, so that it is new once more, but not within `apart` seconds of the last time."""
        now = time.time()
        where = (app, job, source, thing)
        row = self.db.execute("select times, last, at from readings where app = ? and job = ? and source = ? and thing = ? and input = ?", (*where, input)).fetchone()
        soon = row is not None and not row[1] and 0 <= now - row[2] < apart
        times = 1 if row is None else row[0] if row[1] or soon else row[0] + 1
        if row is None or not row[1] and not soon:
            self.db.execute("begin immediate")
            try:
                self.db.execute("update readings set last = 0 where app = ? and job = ? and source = ? and thing = ?", where)
                self.db.execute("insert into readings (app, job, source, thing, input, times, last, at) values (?, ?, ?, ?, ?, ?, 1, ?) on conflict (app, job, source, thing, input) do update set times = excluded.times, last = excluded.last, at = excluded.at", (*where, input, times, now))
                self.db.execute("commit")
            except BaseException:
                self.db.execute("rollback")
                raise
        return input if times == 1 else f"{input}#{times}"

    def source_failed(self, app, source, why, at, apart=0):
        """Note that a source could not be read, once more or for the first time: (times in a row, since when). Within
        `apart` seconds of the last one that counted it is the same failure: several jobs may read one source."""
        before = self.failing(app, source)
        if before and 0 <= at - before[2] < apart:
            return before[:2]
        self.db.execute("insert into failing (app, source, times, since, at, why) values (?, ?, 1, ?, ?, ?) on conflict (app, source) do update set times = times + 1, at = excluded.at, why = excluded.why", (app, source, at, at, why))
        return self.failing(app, source)[:2]

    def failing(self, app, source):
        """A source that can't be read now: (times in a row, since when, when it was last tried, why); None for any other."""
        return self.db.execute("select times, since, at, why from failing where app = ? and source = ?", (app, source)).fetchone()

    def failing_of(self, app):
        return [row[0] for row in self.db.execute("select source from failing where app = ?", (app,))]

    def failing_apps(self):
        return [row[0] for row in self.db.execute("select distinct app from failing")]

    def source_read(self, app, source):
        """A source was read, or nobody reads it any more: it is not failing."""
        self.db.execute("delete from failing where app = ? and source = ?", (app, source))

    def signed_in(self, app, table, who, why="", output=""):
        """Keep how the last sign-in tried with a source's key ended: as whom, or with an empty `who` why it failed, in
        Nyx's own words. What an output's own trial found is kept under the `output`'s name, apart: a key may read and not post."""
        self.db.execute("insert into signed (app, connector, location, key, who, why, at) values (?, ?, ?, ?, ?, ?, ?) on conflict (app, connector, location, key) do update set who = excluded.who, why = excluded.why, at = excluded.at", (app, f"{output}>{table['connector']}" if output else table["connector"], account_of(table), table.get("secret", ""), who, why, time.time()))

    def forget_sign_in(self, app, table):
        """What was kept of a sign-in is over."""
        self.db.execute("delete from signed where app = ? and connector = ? and location = ? and key = ?", (app, table["connector"], account_of(table), table.get("secret", "")))

    def key_changed(self, app, key):
        """A key was set or dropped: how the earlier one signed in says nothing of it."""
        self.db.execute("delete from signed where app = ? and key = ?", (app, key))

    def sign_in(self, app, table, output=""):
        """How the last sign-in tried with this table's key ended, or the last trial of one output: (as whom, why not, when); None when none was tried."""
        return self.db.execute("select who, why, at from signed where app = ? and connector = ? and location = ? and key = ?",
                               (app, f"{output}>{table['connector']}" if output else table["connector"], account_of(table), table.get("secret", ""))).fetchone()

    def not_read(self, app, source, location, why):
        """Keep that the last try to read a source failed now, where it was and why: each one, also where `source_failed` counts it as the one before."""
        self.say(f"tried/{app}/{source}", json.dumps([time.time(), location, why]))

    def last_failed(self, app, source, location):
        """When a source could last not be read at this location, and why; None when that was never seen."""
        at, where, why = json.loads(self.said_of(f"tried/{app}/{source}") or "[0, null, null]")
        return (at, why) if where == location else None

    def was_read(self, app, source, location):
        """Keep that a source was read now, and where it was."""
        self.db.execute("insert into reads (app, source, location, at) values (?, ?, ?, ?) on conflict (app, source) do update set location = excluded.location, at = excluded.at", (app, source, location, time.time()))

    def last_read(self, app, source, location):
        """When a source was last read at this location; None when it never was, as for one whose location was changed since."""
        row = self.db.execute("select at from reads where app = ? and source = ? and location = ?", (app, source, location)).fetchone()
        return row[0] if row else None

    def approve(self, id, content, who, later=0):
        """Record a yes. It belongs to one action and to the exact content the person saw, and may name a time the effect is carried out at."""
        self.db.execute("insert into approvals (id, content, who, at, later) values (?, ?, ?, ?, ?) on conflict (id, content, who) do update set at = excluded.at, later = excluded.later", (id, digest(content), who, time.time(), later))

    def not_before(self, id, content):
        """The time before which this content is not carried out: the latest any yes to it names; 0 when none names one."""
        return self.db.execute("select coalesce(max(later), 0) from approvals where id = ? and content = ?", (id, digest(content))).fetchone()[0]

    def approved_by(self, id, content):
        """Everyone who said yes to this action with this content; nobody when the content changed since."""
        return [row[0] for row in self.db.execute("select who from approvals where id = ? and content = ? order by who", (id, digest(content)))]

    def said_under(self, head):
        """What was last said about each thing whose name begins so: [(the thing, what was said)]."""
        return [tuple(row) for row in self.db.execute("select about, what from said where substr(about, 1, ?) = ?", (len(head), head))]

    def unapprove(self, id, why=""):
        """Every yes to this item counts no longer: what it was given to has changed around it, so a person is asked anew. With a `why`, which is told where they are asked, it never goes without them."""
        if why:
            self.say(f"anew/{id}", why)
        self.db.execute("delete from approvals where id = ?", (id,))

    def forget(self, before):
        """Delete saved steps older than a time, and with them any customer's words they hold. Returns how many. What
        engines said when nothing came of a task is deleted with them, and not counted, and so is what was counted for a
        lesson that is gone."""
        self.db.execute("delete from watched where source not in (select source from lessons)")
        self.db.execute("delete from idle where at < ?", (before,))
        return self.db.execute("delete from steps where at < ?", (before,)).rowcount

    def demote(self, app, job, mode, reason):
        """Take freedom away from a job on this computer. It only ever tightens: a looser mode changes nothing."""
        if mode not in RANK:
            raise ValueError(f"unknown mode {mode!r}")
        now = self.demoted(app).get(job)
        if now is None or RANK.index(mode) < RANK.index(now):
            self.db.execute("insert into demotions (app, job, mode, reason, at) values (?, ?, ?, ?, ?) on conflict (app, job) do update set mode = excluded.mode, reason = excluded.reason, at = excluded.at", (app, job, mode, reason, time.time()))

    def tell(self, id, brief):
        """Note which instructions an item was made on: the mark of what its job was told, the first time the item was made."""
        self.db.execute("insert into told (id, brief) values (?, ?) on conflict do nothing", (id, brief))

    def told(self):
        """id -> the mark of the instructions it was made on, for every item that has one."""
        return dict(self.db.execute("select id, brief from told"))

    def lesson_proposed(self, source, app, job, verdict, text, who, written, engine="", model=""):
        """Keep the reason of a verdict as a lesson that waits for the owner: one for each judged item, with the mark of
        the instructions the job had then, and the engine and model whose work it was learned from, "" where that is not known.
        The same words again change nothing; other words wait for a yes of their own, and nothing was tried with them or counted for them."""
        if not self.db.execute("select 1 from lessons where source = ? and verdict = ? and text = ?", (source, verdict, text)).fetchone():
            self.db.execute("delete from watched where source = ?", (source,))
            self.db.execute("insert into lessons (source, app, job, verdict, text, who, at, written, status, decided, tested, without, engine, model, tried, tried_engine, tried_model, tried_at, told_at) values (?, ?, ?, ?, ?, ?, ?, ?, 'proposed', '', '', '', ?, ?, '', '', '', 0, 0) on conflict (source) do update set app = excluded.app, job = excluded.job, verdict = excluded.verdict, text = excluded.text, who = excluded.who, at = excluded.at, written = excluded.written, status = excluded.status, decided = excluded.decided, tested = excluded.tested, without = excluded.without, engine = excluded.engine, model = excluded.model, tried = excluded.tried, tried_engine = excluded.tried_engine, tried_model = excluded.tried_model, tried_at = excluded.tried_at, told_at = excluded.told_at", (source, app, job, verdict, text, who, time.time(), written, engine, model))

    def lesson_dropped(self, source):
        """Forget a lesson that no longer stands, as when its verdict has no reason any more, so the same words can be proposed anew."""
        self.db.execute("delete from watched where source = ?", (source,))
        self.db.execute("delete from lessons where source = ?", (source,))

    def lesson_tested(self, source, result):
        """What came of holding the job with this lesson against the job without it, on its cases; in words."""
        self.db.execute("update lessons set tested = ? where source = ?", (result, source))

    def lesson_without(self, source, result):
        """What came of holding the job without this lesson, which it is told, against the job with it; in words."""
        self.db.execute("update lessons set without = ? where source = ?", (result, source))

    def lesson_tried(self, lesson, words, engine, model):
        """What came of the last comparison of a job with and without this lesson, as it was read before that began, in words, with the engine and model it was made with, and when. Where the lesson stands is left as it is. A verdict that gave it other words meanwhile keeps them untried."""
        self.db.execute("update lessons set tried = ?, tried_engine = ?, tried_model = ?, tried_at = ? where source = ? and verdict = ? and text = ?", (words, engine, model, time.time(), lesson["source"], lesson["verdict"], lesson["text"]))

    def lesson_decided(self, source, status, who):
        """What the owner said of a lesson. When it was first told is kept, however often it is taken away and told again."""
        self.db.execute("update lessons set status = ?, decided = ?, told_at = case when ? = 'told' and told_at = 0 then ? else told_at end where source = ?", (status, who, status, time.time(), source))

    def lesson_watched(self, lesson, item, since, had):
        """Count one reviewed change for a lesson, as it was read before the counting began, once: was its maker told the lesson, and did the change have its fault, None where that is not known? Returns whether it was counted: not for a lesson that got other words meanwhile, or is gone."""
        return self.db.execute("insert into watched (source, item, since, had, at) select source, ?, ?, ?, ? from lessons where source = ? and verdict = ? and text = ? and told_at = ? on conflict do nothing",
                               (item, int(since), None if had is None else int(had), time.time(), lesson["source"], lesson["verdict"], lesson["text"], lesson["told_at"])).rowcount == 1

    def lesson_stands(self, lesson):
        """Is a lesson still as it was read, in its words and in when it was first told?"""
        return self.db.execute("select 1 from lessons where source = ? and verdict = ? and text = ? and told_at = ?", (lesson["source"], lesson["verdict"], lesson["text"], lesson["told_at"])).fetchone() is not None

    def counted(self, source):
        """The ids of the changes that were counted for a lesson."""
        return {item for (item,) in self.db.execute("select item from watched where source = ?", (source,))}

    def watched(self, sources):
        """How many changes were counted for each of these lessons: {source: {(since, had): how many}}, had None where it is not known."""
        found = {}
        for source, since, had, many in self.db.execute(f"select source, since, had, count(*) from watched where source in ({','.join('?' * len(sources))}) group by source, since, had", tuple(sources)):
            found.setdefault(source, {})[bool(since), None if had is None else bool(had)] = many
        return found

    def lessons(self, app=None):
        """Every lesson, newest first, or one application's."""
        names = ("source", "app", "job", "verdict", "text", "who", "at", "written", "status", "decided", "tested", "without", "engine", "model", "tried", "tried_engine", "tried_model", "tried_at", "told_at")
        return [dict(zip(names, row)) for row in self.db.execute(f"select {', '.join(names)} from lessons where ? is null or app = ? order by at desc", (app, app))]

    def judge(self, id, verdict, who, why):
        """What a person of the authority said of one item a job made. Their latest word is the one that stands."""
        self.db.execute("insert into verdicts (id, verdict, who, why, at) values (?, ?, ?, ?, ?) on conflict (id) do update set verdict = excluded.verdict, who = excluded.who, why = excluded.why, at = excluded.at", (id, verdict, who, why, time.time()))

    def verdicts(self):
        """id -> (verdict, who, why, when) for every item a person judged."""
        return {row[0]: row[1:] for row in self.db.execute("select id, verdict, who, why, at from verdicts")}

    def demoted(self, app):
        """What the guard's situation needs: job -> the strictest mode this computer recorded."""
        return dict(self.db.execute("select job, mode from demotions where app = ?", (app,)))

    def restore(self, app, job):
        """Lift a demotion. Only the owner's command calls this; no job can."""
        self.db.execute("delete from demotions where app = ? and job = ?", (app, job))
        self.db.execute("insert into said (about, what) values (?, ?) on conflict (about) do update set what = excluded.what", (f"restored/{app}/{job}", repr(time.time())))   # its record counts from here

    def restored(self, app, job):
        """When a job's demotion was last lifted; 0 when it never was."""
        row = self.db.execute("select what from said where about = ?", (f"restored/{app}/{job}",)).fetchone()
        return float(row[0]) if row else 0.0
