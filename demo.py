# SPDX-License-Identifier: AGPL-3.0-only
"""nyx demo: a walk through Nyx on made-up applications, part by part. See docs/DESIGN.md, section 11.

    demo.main([])            # every part, in the order of PARTS
    demo.main(["cycle"])     # one part, by its name
    demo.main(["--list"])    # their names

Each part runs in a folder of its own that is deleted. Everything in it is Nyx as it runs, by the functions the commands
use. No model, account, network or key is used: a plain function stands in an engine's place, and a small program of
the demo's own in a service's place.
"""
import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import tempfile

import ledger
import nyx
import run
import service
import state

APP = '''name = "{name}"
repo = "you/{name}"
visibility = "private"
about = "a made-up application, for this walk through Nyx"
[authority]
people = ["you"]
[build]
prepare = []
blocked_hosts = []
[tests]
on_commit = {tests}
nightly = []
weekly = []
[monitor]
urls = {urls}
[paths]
refused = []
to_authority = []
'''
# The address is never asked: each cycle is handed the plain functions that stand in the engines' places.
HOST = '''owner = "you"
[engines.stand-in]
kind = "model"
runs = "local"
model = "a-plain-function"
url = "http://127.0.0.1:9/v1"
strong = true
[engines.hand]
kind = "coding"
runs = "local"
command = ["true"]
'''


def job(name, reads, makes, mode="draft", schedule="on_commit", more=""):
    """One job's table; `reads` and `makes` are words with spaces between them."""
    listed = lambda words: json.dumps(words.split())
    return f'[jobs.{name}]\nenabled = true\npurpose = "{name}, for this walk"\nreads = {listed(reads)}\nmakes = {listed(makes)}\nmode = "{mode}"\nschedule = "{schedule}"\n{more}'


def output(name, connector="file", location="", most=5, more=""):
    """One output's table; without a location, a file of its name in the folder Nyx keeps for the application."""
    return f'[outputs.{name}]\nconnector = "{connector}"\nlocation = "{location or name + ".jsonl"}"\nmax_a_day = {most}\n{more}'


def told(answer): return f"{answer['result']}: {answer['reason']}"


@contextlib.contextmanager
def apart():
    """While a part runs, nothing of the owner's own git is read, and no repository a caller of this program works in is
    touched. Whatever the part changes in the environment ends with it."""
    before = dict(os.environ)
    try:
        for name in [name for name in os.environ if name.startswith("GIT_")]:
            del os.environ[name]
        os.environ |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        yield
    finally:
        os.environ.clear()
        os.environ.update(before)


class Tour:
    """What is shown, step by step, and whether each step went as it should."""
    def __init__(self, say):
        self.say, self.count, self.wrong, self.skipped = say, 0, 0, 0

    def step(self, title, ok, *lines):
        self.count += 1
        self.wrong += not ok
        self.say(f"\n{self.count}. {title}" + ("" if ok else "   <- not as it should be"))
        for line in lines:
            self.say(f"   {line}")

    def skip(self, title, why):
        self.skipped += 1
        self.say(f"\n-  {title}\n   skipped: {why}")


class Place:
    """One part's folder: a computer as Nyx sees it, with its settings, its record and its made-up applications."""
    def __init__(self, folder):
        self.root = pathlib.Path(folder).resolve()
        self.home = run.Home(self.root / "config", self.root / "data")
        self.home.config.mkdir()
        (self.home.config / "host.toml").write_text(HOST)

    def grant(self, name, text):
        """What the owner lets one application do, in host.toml."""
        with (self.home.config / "host.toml").open("a") as settings:
            settings.write(f"[applications.{name}]\n{text}")

    def git(self, folder, *args):
        done = subprocess.run(["git", "-C", str(folder), "-c", "user.name=you", "-c", "user.email=you@localhost", *args], check=True, capture_output=True, text=True)
        return done.stdout.strip()

    def app(self, name, settings, files=None, tests=(), urls=()):
        """One more made-up application, on this computer's list. `settings` are its tables of sources, outputs and jobs. Returns its folder."""
        jobs = [line[len("[jobs."):-1] for line in settings.splitlines() if line.startswith("[jobs.")]
        (self.root / name).mkdir()
        self.git(self.root / name, "init", "-q", "-b", "main")
        self.commit(name, {**(files or {}), **{f".nyx/jobs/{one}.md": "Do your work in one line.\n" for one in jobs}, **{f".nyx/cases/{one}.toml": "" for one in jobs},
                           ".nyx/app.toml": APP.format(name=name, tests=json.dumps(list(tests)), urls=json.dumps(list(urls))) + settings})
        with (self.home.config / "apps").open("a") as listed:
            listed.write(f"{self.root / name}\n")
        return self.root / name

    def commit(self, name, files):
        """A commit on an application's main branch, as its remote would have it."""
        folder = self.root / name
        for path, text in files.items():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_text(text)
        self.git(folder, "add", "-A")
        self.git(folder, "commit", "--no-gpg-sign", "--no-verify", "-qm", "a change")
        self.git(folder, "update-ref", "refs/remotes/origin/main", "HEAD")

    def cycle(self, engine=None, hand=None):
        """One cycle, as `nyx run --once` does it, told a line for each job. `engine` stands in a model's place, `hand` in a coding agent's."""
        nothing = lambda *given: []
        return [f"{app} · {job}: {what}" if job else f"{app}: {what}" for app, job, what in run.cycle(self.home, {"stand-in": engine or nothing, "hand": hand or nothing})]

    def command(self, *words):
        """The lines a plain command prints here, by the function that is the command."""
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            nyx.command(self.home, words[0], list(words[1:]), run, service)
        return printed.getvalue().splitlines()

    def items(self, kind, app="demo"):
        """What an application's jobs made of one kind, the oldest first, as it stands now."""
        st = self.home.state()
        try:
            return [one for one in st.items(app=app) if one["kind"] == kind]
        finally:
            st.db.close()

    def now(self, item): return next(one for one in self.items(item["kind"], item["app"]) if one["id"] == item["id"])

    def yes(self, item, who="you", later=None):
        """One person's yes to an item's content as `item` holds it."""
        return service.approve(self.home, item["id"], state.digest(item["content"]), who, later)


def a_cycle(tour, place):
    place.app("demo", output("outbox", most=2, more='disclosure = "Drafted with AI, approved by a person."\n') + job("notes", "code", "item") + job("post", "code", "outbox", "approve"), {"notes.txt": "first\n"})
    heard = {}
    def engine(app, job, brief, inputs):   # the same answer for the same commit
        heard[job] = brief
        commit = next((one["commit"] for one in inputs if "commit" in one), "")[:7]
        return [{"kind": "item", "content": {"summary": f"commit {commit} changed the notes"}}] if job == "notes" else [{"kind": "outbox", "content": {"text": f"New in {commit}"}}]
    went = place.cycle(engine)
    tour.step("A cycle: each job reads the new commit, and the guard decides on what it proposes", went == ["demo · notes: done", "demo · post: waiting"], *went,
              "notes made an item, which stays inside Nyx. post proposed a message that would leave, so it waits for a yes.")
    waiting = service.inbox(place.home)
    tour.step("The inbox: what waits for you", len(waiting) == 1, *(f"{one['id'][:8]}  {one['kind']}  {one['content']}" for one in waiting))
    (item,), (note,) = place.items("outbox"), place.items("item")
    no = place.yes(item, "a-stranger")
    tour.step("A yes from someone the application doesn't name is refused", no["result"] == "refused", told(no))
    yes, outbox = place.yes(item), place.home.files("demo") / "outbox.jsonl"
    sent = outbox.read_text().strip() if outbox.exists() else ""
    tour.step("Your yes to that exact content, and the effect, carried out once", yes["result"] == "done" and sent.count("\n") == 0 and sent, told(yes), f"written by the connector: {sent or 'nothing'}")
    wrong, lines = ledger.verify(place.home.ledger), service.log(place.home, limit=None)
    tour.step("The ledger: every step, each line chained to the one before", not wrong and lines, f"{len(lines)} lines, {'chain verified' if not wrong else wrong}",
              *(f"{line.get('job', ''):<6} {line.get('stage', ''):<7} {line.get('kind', ''):<7} {line.get('result', '') or line.get('by', '')}" for line in lines[-6:]))
    judged = service.judge(place.home, note["id"], "wrong", "say what changed, not that something did", "you")
    lesson = service.lesson(place.home, note["id"][:8], "tell", "you")
    tour.step("A verdict with a reason, and the reason as a lesson once you say so", (judged["result"], lesson["result"]) == ("wrong", "told"), told(judged), told(lesson))
    place.commit("demo", {"notes.txt": "second\n"})
    place.cycle(engine)
    last = heard["notes"].strip().splitlines()[-1]
    tour.step("The next commit: the job is told the lesson after its instructions", "say what changed" in last, f"the end of what notes was told: {last}")


# Every part, in the order it is shown: name -> (its function, what it shows, the commands for it).
PARTS = {
    "cycle": (a_cycle, "a cycle, a yes, the ledger and a lesson", "nyx run --once, nyx inbox, nyx approve <id>, nyx log, nyx judge <id>, nyx lesson <id> tell"),
}


def main(words, say=print):
    """What `nyx demo` does with the words after it. Returns 0 when every step that was shown went as it should."""
    if list(words) == ["--list"]:
        for name, (part, shows, commands) in PARTS.items():
            say(f"{name:<9} {shows}")
        return 0
    if words and words[0] not in PARTS:
        say(f"refused: the demo has no part {words[0][:40]!r}; its parts are: {', '.join(PARTS)}")
        return 4
    tour, ended = Tour(say), []
    say("Nyx on made-up applications. No model is asked: a plain function stands in an engine's place.")
    for name in words or PARTS:
        part, shows, commands = PARTS[name]
        say(f"\n== {name}: {shows}")
        count, wrong = tour.count, tour.wrong
        if shutil.which("git") is None:
            tour.skip("This part", "git is not installed")
        else:
            try:
                with apart(), tempfile.TemporaryDirectory(prefix="nyx-demo-") as folder:
                    part(tour, Place(folder))
            except Exception as error:   # the other parts are still shown
                tour.step("This part ended in an error", False, f"{type(error).__name__}: {error}")
        ended.append((name, commands, "" if tour.count > count and tour.wrong == wrong else "   <- not as it should be" if tour.wrong > wrong else "   (skipped)"))
    say("\nWhat was shown, and the commands for it on your own applications:")
    for name, commands, mark in ended:
        say(f"   {name:<9} {commands}{mark}")
    say(f"   {'all of it':<9} nyx ui, a page in your browser")
    left = f" Skipped, and not shown: {tour.skipped}." if tour.skipped else ""
    say(f"\n{'Not every step went as it should: see above.' if tour.wrong else 'Every step that ran went as it should.' if tour.count else 'Nothing could be shown.'}{left} The folders it ran in are deleted.")
    return 0 if tour.count and not tour.wrong else 1
