# SPDX-License-Identifier: AGPL-3.0-only
"""The terminal session: `nyx session`. See docs/DESIGN.md, section 6.

Words typed here are a task for the chosen agent; a line that begins with / is a command, and / alone lists them all.
A line that begins with the word nyx is a command of the terminal, and never a task: see `plain`. Everything goes through the service, one item per command, and a yes is asked for only with the item's exact content
on the screen. Opened as nyx session <application>, everything it shows and asks is of that application alone.
"""
import json
import re

import ready
import service
import state
import suggest

# Every command: (group, name, other names, what follows it, what it does). The list is the menu, the search and the help.
COMMANDS = (
    ("Work", "new", ("ask",), "<words>", "New task for the chosen agent"),
    ("Work", "plan", ("p",), "<words>", "Ask for a plan: tasks spelled out, no file changed"),
    ("Work", "agent", ("to",), "[app/job]", "Choose the agent your words go to"),
    ("Work", "asks", ("tasks", "sessions"), "", "What you asked, and what became of each"),
    ("Work", "view", (), "<number>", "One asking: what was made of it and what its engine said"),
    ("Work", "diff", (), "<number>", "The change made for one asking"),
    ("Agents", "dashboard", ("agents",), "", "Every agent: its engine, what it is doing, its record"),
    ("Agents", "run", (), "<app> <job>", "Run one job now"),
    ("Agents", "engines", ("model", "models"), "", "The engines this computer names, and which is strong"),
    ("Agents", "lessons", ("memory",), "", "What each agent was told, and what waits for your word"),
    ("Decide", "inbox", ("home",), "", "What needs you, and what goes on by itself"),
    ("Decide", "show", (), "<number>", "One waiting item in full"),
    ("Decide", "approve", ("a",), "<number> [<date> <hour>]", "Say yes to one item's exact content, at once or for a time"),
    ("Decide", "merge", (), "<number>", "Merge one change into the project's main branch, as one commit under your name"),
    ("Decide", "reject", ("r",), "<number>", "Say no; nothing happens"),
    ("Decide", "instead", (), "<number> <words>", "Have a plan made another way, in your words"),
    ("Decide", "posted", (), "<number> [address] | --not <why> | --again", "It was posted, or not"),
    ("Decide", "again", (), "<number>", "Have a plan nothing came of built again"),
    ("Decide", "judge", (), "<n|id> right|wrong [why]", "Was what an agent made right?"),
    ("Decide", "undo", ("u",), "<id>", "Take back an effect that was carried out"),
    ("Control", "stop", (), "", "Halt everything on this computer"),
    ("Control", "resume", (), "", "Let it run again"),
    ("Control", "status", ("info",), "", "The applications and their jobs"),
    ("Control", "ready", (), "", "Ready to build, market and operate? What is missing"),
    ("Control", "log", (), "", "The ledger's latest lines"),
    ("Control", "report", (), "", "What was done, held back and skipped"),
    ("Other", "help", ("commands", "?"), "", "This list"),
    ("Other", "docs", (), "", "Where the design and the guide are"),
    ("Other", "quit", ("exit", "q"), "", "Leave"),
)
NAMES = {name: one[1] for one in COMMANDS for name in (one[1], *one[2])}
SHORT = {"a": "approve", "r": "reject", "u": "undo", "q": "quit", "stop": "stop", "resume": "resume", "status": "status", "log": "log", "report": "report", "help": "help"}   # typed without the /
OF_ONE = ("inbox", "lessons", "stop", "resume", "status", "ready", "log", "report")   # commands of `nyx` that take an application's name
PLAIN = (*OF_ONE, "run", "show", "approve", "merge", "reject", "instead", "posted", "again", "judge", "undo", "help")   # the commands of `nyx` that the session has too, under the same name
HINT = "  Type what you want done, or / for the commands. A number shows that item; a <number> approves it; q leaves."
SPOT = {"working": "●", "waiting": "○", "done": "◆", "set aside": "◌", "idle": "◇"}
WIDE = 78


def menu(say, found=COMMANDS, title="Commands"):
    """The commands, grouped, each with what it does and how it is typed."""
    say(f"  {title} " + "─" * (WIDE - len(title) - 3))
    group = None
    for one in found:
        if one[0] != group:
            group = one[0]
            say(f"  {group}")
        typed = f"/{one[1]}" + (f" {one[3]}" if one[3] else "")
        say(f"  ◆ {one[4]:<{WIDE - len(typed) - 6}} {typed}")
    say("  " + "─" * (WIDE - 2))
    say("  /<a few letters> finds a command; one that is found alone is run.")


def like(text):
    """The commands a few typed letters could mean, the nearest kind of match only: a name that begins with them, else
    one that holds them, else one that holds the letters in that order, else what a command does."""
    def spread(name):
        at = 0
        for letter in text:
            at = name.find(letter, at) + 1
            if not at:
                return False
        return True
    names = lambda fits: [one for one in COMMANDS if any(fits(name) for name in (one[1], *one[2]))]
    return names(lambda name: name.startswith(text)) or names(lambda name: text in name) or names(spread) or [one for one in COMMANDS if text in one[4].lower()]


def here(text, number=None):
    """What the service says, with its `nyx posted` as it is typed in the session: for the item of this number in the list, else by its id."""
    return re.sub(rf"({service.COMMAND}: )?\bnyx posted (\S+)", lambda found: f"{'Type here: ' if found[1] else ''}/posted {number or found[2]}", text).replace('--not "<why>"', "--not <why>")


def unquoted(words):
    """Words as one text, without the quotes a terminal would have taken off around it."""
    text = " ".join(words)
    return text[1:-1] if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'" else text


def card(home, item, say):
    say(f"{item['id'][:8]}  {item['app']} · {item['job']} · {item['kind']} · {item['status']}")
    if item["reason"]:
        say(f"  {here(item['reason'])}")
    for line in service.rounds_told(item):   # a reviewer's words stay as they are
        say(f"  {line}")
    for line in service.instead_told(item):   # and a person's
        say(f"  {line}")
    for line in item.get("shares_told", ()):
        say(f"  {line}")
    rests = service.rest_lines(item)   # an engine's words among them stay as they are
    for line in [*rests, *([f"the whole record: nyx show {item['id'][:8]}"] if rests else [])]:
        say(f"  {line}")
    for line in json.dumps(item["content"], indent=2, ensure_ascii=False, sort_keys=True).splitlines():
        say(f"  │ {line}")
    for line in service.as_sent(home, item):
        say(f"  {line if line.startswith('│') else here(line)}")   # its own words stay as they are
    say(f"  fingerprint {item['fingerprint'][:16]}")


def overview(home, say, app=None):
    now, waiting = service.status(home, app), service.needs(home, app)   # what is the owner's first, so the numbers begin with it
    yours, short = sum(item["need"]["yours"] for item in waiting), service.goals_short(home, app)
    count = f"{yours + len(short)} waiting for you" + (f"  ·  {service.on_their_own(len(waiting) - yours)}" if len(waiting) > yours else "")
    broken = f"  ·  LEDGER BROKEN: {now['ledger'][0]}" if now["ledger"] else ""
    say(f"Nyx{'  ·  ' + app if app else ''}  ·  {'STOPPED: ' + now['stop'] if now['stop'] else 'halted alone: ' + ', '.join(now['alone']) if now['alone'] else 'running'}  ·  {count}{broken}")
    if now["not_running"]:
        say(f"  {service.not_running_words(now['not_running'])}")
    for one in short:
        say(f"  ·  goal not reached yet: {one['app']} · {service.plain_line(one['text'])[:60]}")
        say(f"       in a terminal: nyx goal {one['id'][:8]} \"<what is still to be done>\", or nyx goal {one['id'][:8]} --leave")
    if not yours and not short:
        say("  Nothing waits for you.")
    for number, item in enumerate(waiting, 1):
        if number == yours + 1:
            say("  Goes on by itself; nothing to answer:")
        text = service.title(item)
        say(f"  {number}  {item['status']:<8} {item['app']} · {item['job']} · {item['kind']:<10} {text[:60]}")
        say(f"       {here(item['need']['ask'], number)}")
        for line in suggest.lines(item["suggestion"]):   # an engine's words stay as they are
            say(f"         {line}")
        for line in service.answer_lines(item["need"]):
            say(f"         {here(line, number)}")
        for line in service.doubt_lines(item["unsure"]) if "unsure" in item else ():   # what may have been sent, or may still be there
            say(f"         {line if line.startswith('│') else here(line, number)}")   # its own words stay as they are
    return waiting


def cycled(home):
    """One job run now, as `nyx run <app> <job>` does: (app, job) -> the lines of what happened."""
    def work(app, job):
        import engines, run   # here, not at the top: a session that only looks starts no engine
        return [f"{name:<16} {one:<14} {what}" for name, one, what in run.cycle(home, engines.available(home.host(), home), only=(app, job))]
    return work


def begun(home):
    """What was just asked of a job done now, as `nyx ask` has it done: (app, job) -> the lines of what happened."""
    def begin(app, job):
        import engines, run   # here, not at the top: a session that only looks starts no engine
        return [f"{name:<16} {one:<14} {what}" for name, one, what in run.asked_now(home, app, job, engines.available(home.host(), home))]
    return begin


def completing(ask):
    """Tab fills in a command's name, where the terminal's own line editing is there."""
    if ask is not input:
        return
    try:
        import readline
    except ImportError:
        return
    def complete(text, number):
        found = sorted(f"/{name} " for name in NAMES if text.startswith("/") and name.startswith(text[1:]))
        return found[number] if number < len(found) else None
    readline.set_completer_delims(" ")
    readline.set_completer(complete)
    readline.parse_and_bind("tab: complete")


class Session:
    """What one sitting keeps between lines: the list last shown, the askings last listed and the agent chosen and, in a session of one application, its name."""
    def __init__(self, home, ask, say, work, app=None):
        if app is not None:
            service.chosen(home, app)   # a name nothing is known by is refused here, before anything is shown
        self.home, self.ask, self.say, self.work, self.app = home, ask, say, work or cycled(home), app
        self.begin = work or begun(home)
        self.who, self.waiting, self.asked = service.owner(home), [], []
        takes = service.askable(home, app=app)
        self.agent = next((one for one in takes if "pull-request" in one["makes"]), takes[0] if takes else None)

    def prompt(self):
        return f"{self.agent['app']}/{self.agent['job']} ❯ " if self.agent else "nyx ❯ "

    def answer(self, result):
        self.say(f"  {result['result']}: {here(result['reason'])}")

    def ours(self, id):
        """Whether an item named by its id may be decided here: in a session of one application, never an item of another."""
        found = service.item(self.home, id) if self.app else None
        if found is not None and found["app"] != self.app:
            self.say(f"  This session is of {self.app} alone: that item is of {found['app']}.")
            return False
        return True

    def numbered(self, word, ids=False):
        """The waiting item with this number, in full; None, and a word about it, when there is none. With `ids`, the one
        whose id begins like this too; a few digits are always a number, never the beginning of an id."""
        if ids and not (word.isdigit() and len(word) < 8):
            chosen = service.item(self.home, word, shares=True)
            if chosen is None:
                self.say(f"  refused: no single item begins with {word!r}")
            return chosen if chosen and self.ours(chosen["id"]) else None
        chosen = service.item(self.home, self.waiting[int(word) - 1]["id"], shares=True) if word.isdigit() and 0 < int(word) <= len(self.waiting) else None
        if chosen is None:
            self.say("  No item has that number; press Enter to look again.")
        return chosen

    def asking(self, word):
        """The asking with this number in the list as last shown; None, and a word about it, when there is none."""
        self.asked = self.asked or service.asks(self.home, app=self.app)
        if word.isdigit() and 0 < int(word) <= len(self.asked):
            return next((one for one in service.asks(self.home, app=self.app) if one["id"] == self.asked[int(word) - 1]["id"]), None)
        self.say("  No asking has that number; /asks lists them.")

    def task(self, agent, text):
        """Keep what was asked and have its job done now; what it made waits like any proposal."""
        if agent is None:
            self.say("  No agent here takes what you ask: a job does once it lists owner in what it reads.")
            return
        result = service.ask(self.home, agent["app"], agent["job"], text, self.who)
        if result["result"] != "asked":
            return self.answer(result)
        self.say(f"  ● {agent['app']} · {agent['job']} takes it up. Its work shows at /asks, and what it makes waits for a decision.")
        try:
            for line in self.begin(agent["app"], agent["job"]):
                self.say(f"  {line}")
        except state.Busy:
            self.say("  kept: a cycle is running on this computer, and your asking is taken up next")
            return
        self.asked = service.asks(self.home, app=self.app)
        self.view(next((one for one in self.asked if one["id"] == result["reason"]), None))

    def other_way(self, chosen, words):
        """Keep how a plan is wanted instead and have its job asked now; the plan that comes back waits like any other."""
        result = service.instead(self.home, chosen["id"], words, self.who, chosen["fingerprint"])
        self.answer(result)
        if result["result"] not in ("asked", "asked already"):   # the same words again have it asked too: it may have failed on them, or never have begun
            return
        try:
            for line in self.begin(chosen["app"], chosen["job"]):
                self.say(f"  {line}")
        except state.Busy:
            self.say("  kept: a cycle is running on this computer, and your words are taken up next")
            return
        for line in service.instead_told(service.item(self.home, chosen["id"]))[1:]:
            self.say(f"  {line}")

    def view(self, one, change=False):
        if one is None:
            return
        self.say(f"  {SPOT.get(one['state'], '·')} {one['app']} · {one['job']} · {one['state']}")
        for line in one["text"].splitlines()[:12]:
            self.say(f"  ❯ {line}")
        for item in one["items"]:
            self.say(f"  {item['id'][:8]}  {item['kind']} · {item['status']} · {service.title(item)[:70]}")
            if item.get("reason"):
                self.say(f"            {here(item['reason'])[:200]}")
            if change and item["kind"] == "pull-request":
                for line in (service.change(self.home, item) or "the change can't be read").splitlines():
                    self.say(f"  │ {line}")
            elif not change and item["kind"] != "pull-request":
                for name, value in item["content"].items():
                    if name != "title":
                        self.say(f"    {name}: " + str(value).replace("\n", "\n      "))
        if not one["items"]:
            self.say("  Nothing was made of it yet." if one["state"] not in ("done", "set aside") else "  Nothing was made of it.")
        said = service.output(self.home, one["app"], one["log"]) if one.get("log") and not change else None
        if said:
            self.say("  what its engine said, the end of it:")
            for line in said["text"].splitlines()[-12:]:
                self.say(f"  │ {line[:WIDE * 2]}")

    def command(self, name, rest, ids=False):
        """One command by its own name; with `ids`, an item may be named by its id wherever a number is taken. Returns "leave" to end the sitting."""
        home, say = self.home, self.say
        if name == "quit":
            return "leave"
        elif name == "help":
            menu(say)
        elif name == "docs":
            say("  docs/DESIGN.md is the design, README.md the guide, docs/ROADMAP.md what comes next; `nyx help` lists the plain commands.")
        elif name == "inbox":
            self.waiting = overview(home, say, self.app)
        elif name == "new" and rest:
            self.task(self.agent, " ".join(rest))
        elif name == "plan" and rest:
            self.task(service.planner(home, self.app, self.agent and self.agent["app"]), " ".join(rest))
        elif name == "agent" and len(rest) <= 1:
            takes = service.askable(home, app=self.app)
            chosen = next((one for one in takes if rest and rest[0] in (f"{one['app']}/{one['job']}", one["job"])), None)
            if chosen:
                self.agent = chosen
            elif rest:
                say(f"  No agent {rest[0]!r} takes what you ask.")
            for one in takes:
                say(f"  {'▌' if one == self.agent else ' '} {one['app'] + '/' + one['job']:<26} {'changes files' if 'pull-request' in one['makes'] else 'changes nothing':<16} {one['purpose'][:60]}")
            if not takes:
                say("  No agent here takes what you ask: a job does once it lists owner in what it reads.")
        elif name == "asks" and not rest:
            self.asked = service.asks(home, app=self.app)
            for number, one in enumerate(self.asked, 1):
                made = ", ".join(f"{item['kind']} {item['status']}" for item in one["items"]) or "nothing made"
                say(f"  {number:>2}  {SPOT.get(one['state'], '·')} {one['state']:<9} {one['app']} · {one['job']:<10} {one['text'].splitlines()[0][:40]:<40}  {made}")
            if not self.asked:
                say("  Nothing was asked yet. Type what you want done.")
        elif name in ("view", "diff") and len(rest) == 1:
            self.view(self.asking(rest[0]), change=name == "diff")
        elif name == "dashboard" and not rest:
            for one in service.agents(home, app=self.app):
                record = one["record"]
                judged = f"{record.get('right', 0)} right, {record.get('wrong', 0)} wrong" if record.get("right", 0) + record.get("wrong", 0) else "not judged yet"
                say(f"  {SPOT.get(one['state'], '◇')} {one['app'] + ' · ' + one['job']:<24} {one['engine'] or 'no engine':<12} {judged:<22} {(one['problem'] or one['state'])[:90]}")
                if service.review_words(one["review"]):
                    say(f"      {service.review_words(one['review'])}")
                if service.ends_shown(one["ends"]):
                    say(f"      ended {service.ends_words(one['ends'])} in the last {service.WEEK_OF_ENDS} days")
        elif name == "run" and len(rest) == 2:
            if self.app and rest[0] != self.app:   # a session of one application runs no job of another
                say(f"  This session is of {self.app} alone: /run {self.app} <job>")
            else:
                for line in self.work(rest[0], rest[1]):
                    say(f"  {line}")
        elif name == "engines" and not rest:
            for one in service.engines_set(home):
                say(f"  {'◆' if one['ready'] else '◇'} {one['name']:<16} {one['kind']:<7} {one['runs']:<8} {'strong: plans, designs and decides' if one['strong'] else 'the spelled-out work':<36} {'' if one['ready'] else 'not ready'}")
            say("  They are listed in ~/.config/nyx/host.toml. To connect one more, with its key and a trial: nyx connect engine <name>")
        elif name == "lessons" and not rest:
            found = service.lessons(home, self.app)
            for one in found:
                say(f"  {one['source'][:8]}  {one['state']:<9} {one['app']} · {one['job']:<10} {one['text'].splitlines()[0][:70]}")
                for words in filter(None, (one["about"], one["watched"])):
                    say(f"            {words}")
                say(f"            {one['reach']}")
                say(f"            {one['needed']}")
            say("  A lesson is told or taken away with: nyx lesson <id> tell|retire" if found else "  No lesson yet: one is the reason given with a verdict.")
        elif name == "show" and len(rest) == 1:
            chosen = self.numbered(rest[0], ids)
            if chosen:
                card(self.home, chosen, say)
                for line in service.timeline(home, chosen["id"]):
                    say(f"  {line['stage']:<7} {line.get('result', '')} {here(line.get('reason', ''))}")
        elif name == "approve" and rest and (ids or rest[0].isdigit()):
            later = service.at(" ".join(rest[1:])) if rest[1:] else None   # a yes that names a time: the effect is carried out by the first cycle after it
            chosen = None if rest[1:] and later is None else self.numbered(rest[0], ids)
            if rest[1:] and later is None:
                say(f"  {' '.join(rest[1:])!r} is not a time; write it as 2031-05-17 09:30, by this computer's clock.")
            if chosen:
                card(self.home, chosen, say)
                if self.ask(f"  Approve this exact content{f', to be carried out at {chr(32).join(rest[1:])}' if rest[1:] else ''}? [y/N] ").strip().lower() == "y":
                    self.answer(service.approve(home, chosen["id"], chosen["fingerprint"], self.who, later))
                else:
                    say("  Not approved.")
        elif name == "merge" and len(rest) == 1 and (ids or rest[0].isdigit()):
            chosen = self.numbered(rest[0], ids)
            if chosen:
                card(self.home, chosen, say)
                if self.ask("  Merge this exact change? [y/N] ").strip().lower() == "y":
                    self.answer(service.merge(home, chosen["id"], chosen["fingerprint"], self.who))
                else:
                    say("  Not merged.")
        elif name == "reject" and len(rest) == 1 and (ids or rest[0].isdigit()):
            chosen = self.numbered(rest[0], ids)
            if chosen:
                self.answer(service.reject(home, chosen["id"], self.who))
        elif name == "instead" and len(rest) >= 2 and (ids or rest[0].isdigit()):
            chosen = self.numbered(rest[0], ids)
            if chosen:
                self.other_way(chosen, " ".join(rest[1:]))
        elif name == "posted" and len(rest) >= 3 and rest[1] == "--not":   # as `nyx posted` takes it
            chosen = self.numbered(rest[0], ids=True)
            if chosen:
                self.answer(service.not_posted(home, chosen["id"], unquoted(rest[2:]), self.who))
        elif name == "posted" and len(rest) == 2 and rest[1] == "--again":
            chosen = self.numbered(rest[0], ids=True)
            if chosen:
                self.answer(service.ask_anew(home, chosen["id"], self.who))
        elif name == "posted" and len(rest) in (1, 2) and "--not" not in rest:
            chosen = self.numbered(rest[0], ids=True)
            if chosen:
                self.answer(service.posted(home, chosen["id"], unquoted(rest[1:]), self.who))
        elif name == "again" and len(rest) == 1 and (ids or rest[0].isdigit()):
            chosen = self.numbered(rest[0], ids)
            if chosen:
                self.answer(service.again(home, chosen["id"], self.who))
        elif name == "judge" and len(rest) >= 2 and rest[1] in ("right", "wrong"):
            chosen = self.numbered(rest[0], ids) if rest[0].isdigit() else {"id": rest[0]}
            if chosen and self.ours(chosen["id"]):
                self.answer(service.judge(home, chosen["id"], rest[1], " ".join(rest[2:]), self.who))
        elif name == "undo" and len(rest) == 1:
            if self.ours(rest[0]):
                self.answer(service.undo(home, rest[0], self.who))
        elif name in ("stop", "resume") and not rest:
            self.answer(getattr(service, name)(home, self.who, self.app))   # in a session of one application, that application alone
        elif name == "status" and not rest:
            now = service.status(home, self.app)
            for gone in filter(None, (now["not_running"], now["slept"])):
                say(f"  {service.not_running_words(gone)}")
            for app, about in now["applications"].items():
                say(f"  {app:<16} " + ((f"STOPPED: {now['alone'][app]}. in a terminal: nyx resume {app}" if app in now["alone"] and not now["stop"] else " · ".join(f"{job} {mode}" for job, mode in about["jobs"].items())) if about["usable"] else f"NOT USABLE: {about['problems'][0]}"))
                for line in [*service.waits_lines(about), *service.ended_lines(about)]:
                    say(f"    {line}")
        elif name == "ready" and not rest:
            certain = self.app is None or service.unlisted(service.run.applications(home), self.app)   # as `nyx ready` says it, also of one no longer listed
            for line in ready.lines(ready.found(home, self.app), self.app, certain):
                say(f"  {line}")
        elif name == "log" and not rest:
            for line in service.log(home, limit=15, app=self.app):
                say("  " + "  ".join(str(line.get(key, ""))[:60] for key in ("app", "job", "stage", "kind", "result", "reason")))
        elif name == "report" and not rest:
            for line in service.report_lines(home, app=self.app):
                say("  " + here(line))
        else:
            one = next(one for one in COMMANDS if one[1] == name)
            say(f"  /{name} {one[3]}".rstrip() + f"    {one[4]}")

    def plain(self, words, text):
        """A line that begins with the word nyx, its other words given: carried out where the session has the command of
        that name and takes what follows it; else said to be typed in a terminal, or its usage shown where a terminal would refuse it too. No agent is asked anything for it."""
        name, rest = (words[0], words[1:]) if words else ("", [])
        whole = name in ("stop", "resume") and not rest   # of everything, as in a terminal, also in a session of one application, where /stop is that one's
        if whole or name in OF_ONE and len(rest) == 1 and self.app in (None, rest[0]) and not rest[0].startswith("-") and not (name == "report" and rest[0].isdigit()):   # a number after report is its days
            kept, self.app = self.app, None if whole else rest[0]
            try:
                return self.command(name, [])
            except service.Unlisted as error:
                return self.say(f"  refused: {error}")
            finally:
                self.app = kept
        if name == "approve" and len(rest) > 2 and rest[1] == "--at":
            rest = [rest[0], *(unquoted(rest[2:]).split() or [""])]   # no time in the quotes is no time that can be read, never a yes for at once
        elif name == "judge" and len(rest) > 2:
            rest = [*rest[:2], unquoted(rest[2:])]
        elif name == "instead" and len(rest) > 1:   # its words are free: one that begins with -- is a word like any other
            rest = [rest[0], unquoted(rest[1:])]
        elif name not in PLAIN or name in OF_ONE and rest or name == "run" and len(rest) != 2 or name != "posted" and any(word.startswith("--") for word in rest):
            return self.say(f"  A line that begins with nyx is a command, and this one is typed in a terminal, outside the session: {text}")
        return self.command(name, rest, ids=True)

    def line(self, text):
        """One line as it was typed."""
        words = text.split()
        if not words:
            self.waiting = overview(self.home, self.say, self.app)
        elif words[0].startswith("/"):
            typed = words[0][1:].lower()
            found = [one for one in COMMANDS if NAMES.get(typed) == one[1]] or (like(typed) if typed else list(COMMANDS))
            if len(found) == 1:
                return self.command(found[0][1], words[1:])
            if not found:
                self.say(f"  No command is like /{typed}. / lists them all.")
            else:
                menu(self.say, found, "Commands" if not typed else f"Commands like /{typed}")
        elif words[0] == "nyx":
            return self.plain(words[1:], text.strip())
        elif words[0].isdigit() and len(words) == 1:
            return self.command("show", words)
        elif words[0] in SHORT and (len(words) == 1 or words[0] in ("a", "r", "u")):
            return self.command(SHORT[words[0]], words[1:])
        elif len(words) == 1:
            self.say("  One word is not a task. Say what you want done in a few words, or type / for the commands.")
        else:
            self.task(self.agent, text.strip())


def run(home, ask=input, say=print, work=None, app=None):
    sitting = Session(home, ask, say, work, app)
    completing(ask)
    sitting.waiting = overview(home, say, app)
    say(HINT)
    while True:
        try:
            text = ask(sitting.prompt())
        except (EOFError, KeyboardInterrupt):
            return 0
        try:
            if sitting.line(text) == "leave":
                return 0
        except service.ledger.Broken as error:
            say(f"  refused: {error}")
        except state.Busy:
            say("  held: the record is in use on this computer; try again in a moment")
