# SPDX-License-Identifier: AGPL-3.0-only
"""A new application, begun from its owner's words: `nyx new`. See docs/DESIGN.md, section 5.

    lines = newapp.made(home, "~/code/dates", "a page that shows today's date", input)

It makes a git repository with one commit: the words, with what was answered to four short questions, in .nyx/notes.md, and
a .nyx in which every job is switched off. That commit is the only one Nyx ever makes on a main branch, and only in a folder
that held nothing. No engine is started, no network is asked and nothing is opened at a code host.
"""
import contextlib
import os
import pathlib
import shlex
import shutil
import stat
import subprocess
import tempfile

import ledger
import nyx
import ops
import run
import service
from limits import APP_NOTES

LONGEST = 2000   # characters of the owner's words; fewer where a letter takes several bytes: the notes are held to APP_NOTES
ANSWER = 200     # characters of one answer
QUESTIONS = (   # each: the question, its name in the notes, the suggested answer
    ("Who uses it?", "Who uses it", "its owner alone"),
    ("What does it run on?", "What it runs on", "a web page, in a browser on a computer or a phone"),
    ("Where does it run?", "Where it runs", "on its owner's computer, and nowhere else"),
    ("What may it cost a month, besides the engines?", "What it may cost a month", "nothing"),
)
FIRST = "nyx: what it is to be, and its .nyx at rest"   # the one commit's message
JOBS = """
# The two jobs that build it, written by nyx new: fixed text, and nothing a model chose. Both are switched off until
# that is changed here and committed to the main branch.
[jobs.planner]
enabled = false
purpose = "turn what the owner asks into spelled-out tasks, without changing anything"
reads = ["owner", "files"]
makes = ["item"]
same = ["title"]
strong = true
mode = "draft"
schedule = "on_new"

[jobs.builder]
enabled = false
purpose = "make the change a task spells out, and propose it"
reads = ["owner", "planner"]
makes = ["pull-request"]
mode = "draft"
schedule = "on_new"
"""
PLANNER = """# planner

The owner asks for a piece of work on this application, in their own words. Turn it into tasks for the builder, and change nothing. What the application is to be is in its notes.

The builder does well what is spelled out and badly what is left open, so every decision is yours. Read the files the work touches before you decide, and leave the builder nothing to choose.

Make one item for each task, at most four, each a change that stands by itself and can be reviewed and merged alone. Each item has these fields:

- `title`: the change in a few words.
- `spec`: what to change, as steps in order: the file each step touches, what it does afterwards, the names to use, and what must stay as it is.
- `test`: the test that comes with it: its file, what it sets up and what it checks, so that it fails without the change.
- `files`: every path the change touches, as a list of plain relative paths; a folder that gets several new files as `folder/*`. Its own test is among them, and so is each other test that expects what this change makes different, such as a sentence of the page, a call or an answer: also one that an earlier task of your plan brings. Say in `spec` what those tests expect from then on.
- `after`: only for a task that needs the change of another item of this same answer in the main branch first: that item's `title`, letter for letter.
- `risks`: what could go wrong or needs the owner's decision, in a sentence or two; "none seen" when there is none.

While the main branch holds no program yet, the first item is a walking skeleton and no feature: the smallest program that starts, does one thing from one end to the other and stops, on the platform the notes name, with test.sh, which starts it and checks that one thing. sh test.sh runs every test. Every other item comes after it.

Where the notes list something as not decided and a task depends on it, take the suggested answer and say so in that item's `risks`, as a question of one line.

Never change anything under .nyx/, and make no task that does.
"""
BUILDER = """# builder

You are given one task: a change to this application. It is either what the owner asks for in their own words, or an item the planner made, whose `spec` says what to change and whose `test` says how it is tested. Make that one change and nothing else.

- Read only what you need, change as little as the task needs, and keep the style of the code around it.
- The change comes with its test, which `sh test.sh` runs.
- Never change anything under .nyx/.
- When you are done, say in two sentences what you changed. If the task can't be done as given, change nothing and say why.
"""
PLANNER_CASE = """# An invented asking that tests the planning: the first task is a skeleton with its test.

[[case]]
input = "The first tasks of a small web page that shows today's date."
contains = ["test.sh"]
"""
BUILDER_CASE = """# An invented task that tests the building.

[[case]]
input = "Add a file hello.txt that holds the one line: hello"
makes = 1
"""


def plain(words):
    """What a person typed, as one line of printable characters."""
    return "".join(letter for letter in " ".join(words.split()) if letter.isprintable()).strip()


def notes(words, answers):
    """The text of .nyx/notes.md, which every job of the application is told. `answers`: a question's name in the notes -> the answer."""
    decided = [f"- {name}: {answers[name]}" for _, name, _ in QUESTIONS if name in answers]
    left = [f"- {name}. Suggested: {suggested}" for _, name, suggested in QUESTIONS if name not in answers]
    return "\n".join(["# What it is to be", "", "In its owner's words:", "", words, "", "## Decided", "", *(decided or ["- nothing yet"]),
                      "", "## Not decided", "", *(left or ["- nothing that was asked"])]) + "\n"


def beyond(words, answers, pending=QUESTIONS):
    """By how many bytes the notes are too long, 0 or less when they fit, whether each pending question is left open or takes its suggestion."""
    taken = {**answers, **{name: suggested for _, name, suggested in pending}}
    return max(len(notes(words, one).encode("utf-8")) for one in (answers, taken)) - APP_NOTES


def fitting(text, over):
    """How many of a text's first characters are left when it gives up this many bytes."""
    data = text.encode("utf-8")
    return len(data[:max(0, len(data) - over)].decode("utf-8", "ignore"))


def files_of(name, owner, words, answers):
    """The files of a new application's .nyx, every job switched off: ({path inside .nyx: bytes}, "") or (None, why not)."""
    files, wrong = service.draft_files(name, "", "", "", new=(owner, words))
    if files is None:
        return None, wrong[0]
    added = {"notes.md": notes(words, answers), "jobs/planner.md": PLANNER, "jobs/builder.md": BUILDER, "cases/planner.toml": PLANNER_CASE, "cases/builder.toml": BUILDER_CASE}
    files = {**files, "app.toml": files["app.toml"] + JOBS.encode("utf-8"), **{path: text.encode("utf-8") for path, text in added.items()}}
    config, wrong = nyx.load(files)
    if config is None:
        return None, wrong[0]
    if any(job["enabled"] for job in config["jobs"].values()):   # read from the parsed settings, never from the text
        return None, "its .nyx is not at rest: a job is enabled"
    return files, ""


def git(folder, *args, check=True):
    """git in one folder, whatever repository this terminal's variables name. Its words are in English: `held_by` reads them."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}   # they name a folder, an author or a setting of something else
    return subprocess.run(["git", "-C", str(folder), "-c", f"core.hooksPath={os.devnull}", "-c", "user.name=Nyx", "-c", "user.email=nyx@localhost", *args],
                          check=check, capture_output=True, encoding="utf-8", errors="replace", timeout=120, env={**env, "LC_ALL": "C"})


def held_by(parent):
    """Why no repository is made below a folder: it lies in one, or git can't say. "" when it lies in none."""
    done = git(parent, "rev-parse", "--show-toplevel", check=False)
    if done.returncode == 0:
        return f"{parent} lies in a git repository, {done.stdout.strip()}: a new application has one of its own"
    return "" if "not a git repository (or any" in done.stderr else f"git can't say whether {parent} lies in a repository"


def unfit(home, folder):
    """Why no new application can be made at this folder; "" when it can."""
    wrong = service.unnamed(folder.name)
    if wrong:
        return wrong
    if os.path.islink(folder) or folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        return f"{folder} is there already and is not an empty folder: for a project that is there, nyx add {shlex.quote(str(folder))}"
    if not folder.parent.is_dir():
        return f"{folder.parent} is not a folder on this computer"
    wrong = held_by(folder.parent)
    if wrong:
        return wrong
    return f"an application named {folder.name} is listed already; each needs its own name" if folder.name in run.applications(home) else ""


def answered(ask, words):
    """What the person answers to each question: its name in the notes -> the answer. One left open is not in it. An answer the
    notes have no room for is asked for again, so those before it are kept; Enter and ? always fit."""
    answers = {}
    for at, (question, name, suggested) in enumerate(QUESTIONS):
        asked = f"{question} [Enter: {suggested}; ?: not decided] "
        said = plain(ask(asked))
        while said and said != "?" and (fit := min(ANSWER, fitting(said, max(0, beyond(words, {**answers, name: said}, QUESTIONS[at + 1:]))))) < len(said):   # never cut: half a sentence can say the opposite
            said = plain(ask(f"Too long for the notes: only its first {fit} characters fit. {asked}"))
        if said != "?":
            answers[name] = said or suggested
    return answers


def like(folder, was):
    """Give a folder the group and the rights of another, so that the same people reach it."""
    if folder.stat().st_gid != was.st_gid:
        os.chown(folder, -1, was.st_gid)
    folder.chmod(stat.S_IMODE(was.st_mode))


def placed(home, folder, files, owner, under=".nyx", first=FIRST):
    """Make the repository beside its place, move it there whole and record it. Raises when it can't, and then nothing of it is left."""
    temporary, commit = None, ""
    was = folder.stat() if folder.is_dir() else None   # the empty folder whose place it takes
    try:
        temporary = pathlib.Path(tempfile.mkdtemp(prefix=".nyx-new.", dir=folder.parent))
        for name, data in files.items():
            path = temporary / under / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        git(temporary, "init", "--quiet", "--initial-branch=main", "--template=")
        git(temporary, "add", "--force", "--all")
        git(temporary, "commit", "--quiet", "--no-gpg-sign", "--no-verify", "-m", first)
        commit = git(temporary, "rev-parse", "HEAD").stdout.strip()
        like(temporary, was or (temporary / (under or ".git")).stat())   # mkdtemp's own is closed to others: as its owner had made it, or as any new folder of this account
        os.rename(temporary, folder)   # the system refuses it where something came to lie there meanwhile
        run.record(home, app=folder.name, stage="new", result="done", ref=commit, by=owner)
    except BaseException:   # Ctrl-C too
        if temporary and not temporary.exists():   # it is in its place
            told = []
            with contextlib.suppress(OSError, ValueError):   # a ledger that can't be read either has no line of it to show
                told = [line for line in service.log(home, limit=5) if line.get("stage") == "new" and line.get("ref") == commit]
            if told:
                return   # and has its line, which is never taken back: it is made
            os.rename(folder, temporary)   # nothing Nyx made stays without its line
            if was:
                folder.mkdir()
                like(folder, was)
        raise
    finally:
        if temporary:
            shutil.rmtree(temporary, ignore_errors=True)


def steps(folder, unlisted, within=False):
    """What was made and what the owner does next, in order. `unlisted` says why this computer does not list it, or "";
    `within`, that the terminal stands in the empty folder it took the place of."""
    name, where = folder.name, shlex.quote(str(folder))
    return [f"made: {folder}, a git repository with one commit on its main branch; every job in it is switched off, and nothing was opened at a code host",
            f"  what it is to be: {folder / '.nyx' / 'notes.md'}",
            *([f"  NOT LISTED on this computer yet: {unlisted}. First: nyx add {where}"] if unlisted else []),
            *([f"  this terminal still stands in the empty folder that was there: cd {where}"] if within else []),
            "Next:",
            f"  1. in {folder / '.nyx' / 'app.toml'}: enabled = true under [jobs.planner] and [jobs.builder]; for an engine outside this computer also code_may_leave = true under [data]. Then:",
            f'     git -C {where} commit -am "planner and builder switched on"',
            "  2. nyx connect   (the engines: a strong one for the planner, and one that builds)",
            f'  3. nyx ask {name} planner "the first tasks"',
            "  4. nyx desktop   (Nyx itself: the builder works while it runs; left out where it is open already)",
            f"  5. each change waits on a branch nyx/...: read it, then git -C {where} merge <branch>",
            '  6. once the skeleton is merged: on_commit = ["sh test.sh"] under [tests] in app.toml, committed the same way',
            "For a code host, when you want one; Nyx never runs this itself:",
            f"  (cd {where} && gh repo create {name} --private --source . --push)",
            "  after which its repository goes into app.toml as repo, with a [code_host] table, committed and pushed",
            f"What is still missing, at any time: nyx ready {name}"]


def made(home, target, words, ask=None):
    """Begin an application at a folder that is not there or is empty, from its owner's words. `ask` puts a question to the
    person and returns what they typed; without it every question stays open. Returns what happened, in lines; the first
    begins `made:` or `refused:`."""
    ledger.ready(home.ledger)
    words = plain(words)
    stop = run.stopped(home)
    if stop is not None:
        return [f"refused: stopped: {stop}"]
    owner = service.owner(home)
    if not owner:
        return [f"refused: {home.config / 'host.toml'} names no owner, or can't be used: nyx init <account> writes one, and nyx check says what is wrong with one that is there"]
    if not words or len(words) > LONGEST:
        return [f"refused: say what it is to be in some words, {LONGEST} characters at most"]
    over = beyond(words, {})
    if over > 0:   # said before anything is asked
        fit = fitting(words, over)
        return [f"refused: what it is to be is {len(words) - fit} characters too long: the first {fit} of its {len(words)} fit into the notes every job is told, which hold {APP_NOTES} bytes, and a letter can take several"]
    try:
        folder = pathlib.Path(os.path.abspath(pathlib.Path(target).expanduser()))   # . has no name of its own
        folder = folder.parent.resolve() / folder.name
        within = folder.is_dir() and os.path.exists(os.curdir) and os.path.samefile(folder, os.curdir)
        wrong = unfit(home, folder) or files_of(folder.name, owner, words, {})[1]   # said before anything is asked
        if wrong:
            return [f"refused: {wrong}"]
        files, wrong = files_of(folder.name, owner, words, answered(ask, words) if ask else {})
        if wrong:
            return [f"refused: {wrong}"]
        stop = run.stopped(home)
        if stop is not None:   # put on while the questions were answered
            return [f"refused: stopped: {stop}"]
        placed(home, folder, files, owner)
        if within:   # the folder this program stood in is gone
            os.chdir(folder)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:   # RuntimeError: ~ of an account that is not here
        return [f"refused: nothing was made: {type(error).__name__}"]
    try:
        config, wrong = ops.add(home, folder)
        unlisted = "" if config else wrong[0]
    except (KeyboardInterrupt, OSError, ValueError, subprocess.SubprocessError) as error:   # it is made and recorded all the same, and said to be
        unlisted = type(error).__name__
    return steps(folder, unlisted, within)
