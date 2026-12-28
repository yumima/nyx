# SPDX-License-Identifier: AGPL-3.0-only
"""What one page of the admin page shows, read once for that page. See docs/DESIGN.md, section 6.

    with drawing.of(home) as drawn:      # a run.Home that keeps what it read for as long as one page is drawn
        service.needs(drawn)             # the same queries as everywhere, asked with it in the home's place

The applications, host.toml, the record and what git says of the open pull requests are read at the first asking and
kept with the page. The main branch is resolved anew for each page, so a merge shows on the next one. Only what a .nyx
folder held at one commit, which never changes, is kept from one page to the next, and each page is handed a copy.

It is for showing alone. A command, the guard and a cycle are given the home itself, which reads everything anew (the
applications by `plain`, which takes nothing that is kept here), and refuse this one: `run.anew`. The record is opened here so that nothing can be written to it.
"""
import collections
import contextlib
import copy
import dataclasses
import re
import subprocess
import threading

import guard
import nyx
import run

COMMIT = re.compile(r"[0-9a-f]{40,64}")
LONGEST = 120   # seconds git may take
LATEST = 3      # commits of each application whose .nyx is kept, the newest read
SETTINGS = {}   # the path of a checkout -> {commit: (its settings, what is wrong with them, its files)}: never handed out, only copies are
KEEPING = threading.Lock()   # the page's server draws several pages at once


class Lent:
    """The record's connection, shared by all that one page asks. Whoever is done with it closes it; it stays open until the page is drawn."""
    def __init__(self, db): self.db = db
    def __getattr__(self, name): return getattr(self.db, name)
    def close(self): pass


@dataclasses.dataclass(frozen=True)
class Drawing(run.Home):
    """A home as one page sees it: `kept` holds what was read for that page, by `nyx.once`."""
    kept: dict = dataclasses.field(default_factory=dict, compare=False, repr=False)

    def state(self):
        def opened():
            st = run.Home.state(self)
            st.db.execute("pragma query_only = on")   # what draws a page changes nothing
            st.db = Lent(st.db)
            one, some = st.item, st.items   # the same items are asked for again and again: each is read once, and handed out as a copy
            def item(id):
                found = nyx.once(self, ("item", id), lambda: one(id))
                return dict(found) if found else found
            st.item = item
            st.items = lambda *statuses, app=None: [dict(found) for found in nyx.once(self, ("items", statuses, app), lambda: some(*statuses, app=app))]
            return st
        return nyx.once(self, "state", opened)

    def applications(self): return dict(nyx.once(self, "applications", lambda: run.by_name(self, lambda path, kept: read(self, path, kept))))

    def merged(self, application, commit):
        """What run.merged says of the commit of an open pull request; None where that is to be asked by itself."""
        return changes(self, application)["merged"].get(commit)

    def paths(self, application, branch):
        """What guard.changed_paths says of the branch of an open pull request, in a tuple, (None,) where it can't be read; () where that is to be asked by itself."""
        found = changes(self, application)["paths"]
        return (found[branch],) if branch in found else ()

    def touched(self, application, commit):
        """The paths the commit of an open pull request changes, in a tuple, (None,) where that can't be told; () where that is to be asked by itself."""
        found = changes(self, application)["touched"]
        return (found[commit],) if commit in found else ()

    def main_name(self, application): return changes(self, application)["name"]


@contextlib.contextmanager
def of(home):
    drawn = Drawing(home.config, home.data)
    try:
        yield drawn
    finally:
        if "state" in drawn.kept:
            drawn.kept["state"].db.db.close()


@contextlib.contextmanager
def objects(path):
    """Everything git holds in one checkout, asked of one program: a function from a name to (its id, its kind, its bytes), or None for what is not there."""
    program = subprocess.Popen(["git", "-C", str(path), "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    late = threading.Timer(LONGEST, program.kill)
    late.daemon = True
    late.start()
    def get(name):
        try:
            program.stdin.write(name.encode() + b"\n")
            program.stdin.flush()
        except OSError:
            raise OSError("git gave no answer") from None
        head = program.stdout.readline()
        words = head.split()
        if not head.endswith(b"\n"):
            raise OSError("git gave no answer")
        if len(words) != 3 or not words[2].isdigit():   # "<name> missing"
            return None
        data = program.stdout.read(int(words[2]) + 1)
        if len(data) != int(words[2]) + 1:
            raise OSError("git gave half an answer")
        return words[0].decode(), words[1].decode(), data[:-1]
    try:
        yield get
    finally:
        with contextlib.suppress(OSError):   # it ended before it read all of it
            program.stdin.close()
        program.stdout.close()
        program.wait()
        late.cancel()


def folder(get, tree):
    """The files of one folder as nyx.read_main gives them, path inside it -> bytes, from what `get` gave for the folder. Not by calling itself: how deep it is is an application's to choose."""
    found, left = {}, [("", tree)]
    while left:
        (under, (id, _, data)), at = left.pop(), 0
        while at < len(data):   # each entry: its mode, a space, its name, a zero byte and its id in bytes
            space, end = data.index(b" ", at), data.index(b"\0", at)
            mode, name, one = data[at:space], data[space + 1:end].decode(), data[end + 1:end + 1 + len(id) // 2].hex()
            at, held = end + 1 + len(id) // 2, get(one)
            if held is None or held[1] != ("tree" if mode == b"40000" else "blob"):
                raise OSError(f"git holds no file {under}{name}")
            if mode == b"40000":
                left.append((f"{under}{name}/", held))
            else:
                found[under + name] = held[2]
    return dict(sorted(found.items(), key=lambda one: one[0].encode()))


def main_of(get):
    """The main branch as run.main_ref finds it, without asking the remote: (its name, its commit)."""
    for name in run.MAINS:
        if found := get(f"{name}^{{commit}}"):
            return name, found[0]
    raise OSError("no main branch found")


def files_at(get, path, commit):
    """The files of the .nyx at this commit, read now."""
    bare = (path / "objects").is_dir() and (path / "HEAD").is_file()   # a repository without files of its own has no folder to start from
    there = get(commit + (":.nyx" if bare else ":./.nyx"))   # of the listed folder, as nyx.read_main reads it, and not of a repository around it
    return folder(get, there) if there and there[1] == "tree" else {}


def plain(path, kept=None):
    """One application for `run.by_name`, for whoever decides or acts: all of it read now by one program, and nothing taken from what is kept for a page, nor kept for one. `kept` is the folder that holds its .nyx."""
    with objects(path) as get:
        ref, main = main_of(get)
        files = files_at(get, path, main) if kept in (None, path) else None
    if files is None:
        with objects(kept) as get:
            files = files_at(get, kept, main_of(get)[1])
    return ref, files, *nyx.load(files)


def settings_at(get, path, commit):
    """The settings, what is wrong with them and the files of the .nyx at this commit: a copy of what is kept, or read now."""
    with KEEPING:
        kept = SETTINGS.get(str(path), {}).get(commit)
    if kept is None:
        files = files_at(get, path, commit)
        kept = (*nyx.load(files), files)
        with KEEPING:
            mine = SETTINGS.setdefault(str(path), {})
            mine[commit] = kept
            for old in list(mine)[:-LATEST]:
                del mine[old]
    return copy.deepcopy(kept)


def proposed(home):
    """What the open pull requests of every application name: (their branches, their commits), each once."""
    st, branches, commits = home.state(), {}, {}
    for item in st.items(run.WAITING, run.HELD, run.UNKNOWN, run.YOURS):
        if item["kind"] == "pull-request":
            branch, commit = item["content"].get("branch"), item["content"].get("commit")
            if isinstance(branch, str) and guard.BRANCH.fullmatch(branch):
                branches[branch] = None
            if isinstance(commit, str) and COMMIT.fullmatch(commit):
                commits[commit] = None
    return list(branches), list(commits)


def read(home, path, kept=None):
    """One application for `run.by_name`: (its main branch, its files, its settings, what is wrong with them). What the open
    pull requests name is looked up by the same program."""
    branches, commits = nyx.once(home, "proposed", lambda: proposed(home))
    with objects(path) as get:
        ref, main = main_of(get)
        settings = settings_at(get, path, main) if kept in (None, path) else None
        home.kept["commits", str(path)] = {ref: main} | {name: found[0] if (found := get(f"{name}^{{commit}}")) else None for name in (*branches, *commits)}
    if settings is None:
        with objects(kept) as get:
            settings = settings_at(get, kept, main_of(get)[1])
    config, wrong, files = settings
    return ref, files, config, wrong


def changes(home, application):
    """What git says of the open pull requests of one application, asked for all of them at once: {"merged": {commit: is it
    in the main branch}, "paths": {branch: the paths it changes, or None where they can't be read}, "touched": the same for each commit, "name": the main
    branch's own name at the remote, or ""}. What git doesn't say this way is left out, and is asked for by itself."""
    def asked():
        found, there = {"merged": {}, "paths": {}, "touched": {}, "name": ""}, home.kept.get(("commits", str(application.path)))
        if there and application.ref in there:
            with contextlib.suppress(OSError, ValueError, IndexError, subprocess.SubprocessError):
                compared(application, *nyx.once(home, "proposed", lambda: proposed(home)), there, found)
        return found
    return nyx.once(home, ("changes", str(application.path)), asked)


def compared(application, branches, commits, there, found):
    """Fills `found` for `changes`, with three programs at most. `there` holds the commit of each name, None for one that is gone."""
    def git(*args, input=b""):
        return subprocess.run(["git", "-C", str(application.path), *args], input=input, check=True, capture_output=True, timeout=LONGEST).stdout
    main = there[application.ref]
    found["merged"] |= {commit: False for commit in commits if there[commit] is None}
    found["paths"] |= {branch: None for branch in branches if there[branch] is None}
    found["touched"] |= {commit: None for commit in commits if there[commit] is None}
    heads = list(dict.fromkeys(there[name] for name in (*branches, *commits) if there[name]))
    if not heads:
        return
    far = application.ref == "origin/HEAD"
    tree, *lines = git("rev-parse", f"{main}^{{tree}}", *(f"{main}...{head}" for head in heads), *(["--symbolic-full-name", application.ref] if far else [])).decode().split("\n")[:-1]
    if far and lines[-1].startswith("refs/remotes/origin/"):
        found["name"] = lines.pop().removeprefix("refs/remotes/origin/")
    bases, at = {}, 0
    for head in heads:   # for each: itself, the main branch, and each commit where the two parted, after a ^
        if lines[at:at + 2] != [head, main]:
            raise ValueError("not what was asked for")
        at, bases[head] = at + 2, []
        while at < len(lines) and lines[at].startswith("^"):
            bases[head].append(lines[at][1:])
            at += 1
    one_base = [head for head in heads if len(bases[head]) == 1]
    if one_base:   # with several, git picks one: it is asked by itself
        paths, head = {one: [] for one in one_base}, None
        fields = collections.deque(git("diff-tree", "--stdin", "-r", "--raw", "-z", "--no-renames", "--ignore-submodules=none", input="".join(f"{one} {bases[one][0]}\n" for one in one_base).encode()).split(b"\0")[:-1])
        while fields:
            field = fields.popleft()
            if field.startswith(b":"):
                paths[head].append(fields.popleft().decode("utf-8", "surrogateescape"))
            else:   # the commit whose paths follow
                head = field.decode()
                if head not in paths:
                    raise ValueError("not what was asked for")
        found["paths"] |= {branch: paths[there[branch]] for branch in branches if there[branch] in paths}
        found["touched"] |= {commit: paths[there[commit]] for commit in commits if there[commit] in paths}
    found["paths"] |= {branch: None for branch in branches if there[branch] and not bases[there[branch]]}   # nothing in common with the main branch
    found["touched"] |= {commit: None for commit in commits if there[commit] and not bases[there[commit]]}
    found["merged"] |= {commit: there[commit] in bases[there[commit]] for commit in commits if there[commit] and (there[commit] in bases[there[commit]] or not bases[there[commit]])}
    left = [commit for commit in commits if commit not in found["merged"]]
    if left:   # squashed or moved: merging it again would change nothing
        fields = collections.deque(git("merge-tree", "--write-tree", "--stdin", "--no-messages", "--name-only", input="".join(f"{main} {there[commit]}\n" for commit in left).encode()).decode("utf-8", "replace").split("\0"))
        told = {}
        for commit in left:   # for each: whether it went without a conflict, the tree, the files in conflict, and an empty field
            clean, merged = fields.popleft(), fields.popleft()
            if clean not in ("0", "1") or not COMMIT.fullmatch(merged):
                raise ValueError("not what was asked for")
            while fields.popleft():
                pass
            told[commit] = clean == "1" and merged == tree
        found["merged"] |= told
