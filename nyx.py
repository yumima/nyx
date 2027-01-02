#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""nyx: a control framework for agents that build a software application and operate the business around it. See docs/DESIGN.md.

  nyx check [checkout]      is an application's .nyx usable? With no path: every application in ~/.config/nyx/apps
  nyx demo [part | --list]  walk through what Nyx does, on made-up applications in a folder that is deleted; needs no model, account or network. With a name, that part alone; --list names the parts
  nyx cases <checkout> [--runs n]   grade every job on its cases, with the engine a cycle would use; a job that makes pull requests on the change it makes; and how many cases each has, needs and could get from judged items
  nyx cases <checkout> --hidden     the same on the hidden cases, kept in the folder host.toml names as hidden: only counts are said; nyx compare takes --hidden too
  nyx cases <checkout> --lesson <id>   the job's cases with and without that one lesson, the rest the same, and how many tries passed on each side; it tells and retires nothing
  nyx compare <checkout> <job> <file> [--hidden]   the job as it is against the job with the instructions in <file>, on its cases
  nyx compare <checkout> <job> --lesson <id>   the same, against the job told one lesson more
  nyx study <application> <job>         a model on this computer names the faults that came back in three or more of its changes and proposes one lesson; it and every lesson told are tested on the job's cases where that can be done here
  nyx survey <application>  a model reads the main branch's files and one report is kept: what the application is, how it is built and tested, who uses it, what is automated, and what is not known; a checkout's path does for one whose .nyx is not usable yet
  nyx survey <folder> --outside <engine>   the same for a project with no .nyx, by that one model outside this computer: it says what is sent and where, and goes on only when you type the engine's name, each time
  nyx new <folder> "<what it is to be>"   a new application: a git repository there with one commit, your words in its notes, four short questions with a suggested answer each, and a .nyx at rest; nothing is opened at a code host
  nyx draft <checkout>      for an application with no .nyx on its main branch, after a survey: Nyx's template as a .nyx at rest, committed on the branch nyx/draft-nyx of the checkout; nothing is pushed, and only your merge makes it count
  nyx run --once            one cycle: every address in [monitor] urls is asked first, then every enabled job of every application, once
  nyx run --due <app>       one application's due jobs, once: what the loop starts for each application, each minute
  nyx run --asked <app>     what the loop starts beside it: what you asked of a job that plans or writes is given to that job at once, whatever else is being worked on
  nyx run --places <app>    and beside them: a finished change that waits for a place is opened as soon as an open one was merged or closed
  nyx suggest --due <app>   what the loop starts beside these: the application's chief is asked about each plan and change that waits, and its yes is carried out; for the rest, and with no chief, a strong engine is asked for a suggestion
  nyx suggest --goals <app>   and beside them: a goal whose tasks are all over is checked, with the tests run and the project read by the chief; and a change that waits for the main branch's own tests is tested again once those pass
  nyx run <app> <job>       that one job, now; its tests run again even for a commit already tested
  nyx ask <app> <job> <words>   ask a job that reads owner for work, in your own words; it is done now, where Nyx is running beside what is being built, and what it makes waits like any proposal
  nyx chief <application>   how the chief you named for it in host.toml stands, what mends it where it can't be asked, and what was said in the last 90 days
  nyx chief <application> "<words>"   ask that chief, in a terminal: it reads a copy of the main branch and answers; it changes nothing. Ctrl-C stops it
  nyx chief <application> --again   ask once more what it did not answer
  nyx chief <application> --clear   empty what was said
  nyx start <application>   what its newest survey says, the jobs that can be asked under their labels, and the command that asks one; it starts no engine and changes nothing
  nyx status [application]  the stop, the ledger and the applications grouped by how they stand (needs you, working, halted, not usable, idle); with a name, that application alone
  nyx ready [application]   for building, marketing and operating: works, not yet or not asked for, and under not yet what is missing, each with its one next step; it starts no engine and changes nothing
  nyx inbox [application]   what needs you, the most important first, with what each answer does, then what goes on by itself; with a name, for that application alone
  nyx search <words> [--in <application>] [--kind <kind>]   find words again in what was made, asked and said, the newest first, each with the line where they are; a kind is task, change, post, report, asked or talk. With no words it says what can be searched
  nyx show <id>             one item: what will happen, its exact content, and how Nyx got here
  nyx suggest <id>          ask an engine you called strong which answer it would give to one item that needs you, and why; you decide, and nothing is answered, approved or sent
  nyx suggest --past <application> [kind] [number]   the same engine is asked about items people answered already, each shown as it was then, 10 when no number is given and 50 at most, and it is said how often it was right; for an engine outside this computer it goes on only when you type its name
  nyx approve <id>          say yes to one item's exact content (asks first; in a script: --content <fingerprint>)
  nyx approve <id> --at "<date> <hour>"   the same yes for a time: the effect is carried out then, if the stop and the limits allow it then
  nyx merge <id>            merge one change that is a branch of the project's folder: it goes into the main branch as one commit under your name, and is pushed where the project has a remote (asks first; in a script: --content <fingerprint>)
  nyx merge <id> --without-checks   the same for one at the code host of which some checks never ran to an end: without those that nyx show names, and no other
  nyx background [on | off]   does Nyx go on, and watch what is live, when no window of it is open? on has this account start it by itself at each login; off ends that
  nyx deploy <application> [commit]   how it stands with its users: what is live and what is not yet; with the commit it names, put exactly that one live, with the command you
                            gave in host.toml, after its tests held; an earlier commit that was live is how you go back
  nyx reject <id>           say no; nothing happens. A plan that has its yes too, until a job takes it up, or once no change came of it
  nyx instead <id> "<words>"   have a waiting plan made another way: the job that made it is asked again, now, with your words, and what comes back takes its place and waits for your yes
  nyx again <id>            have a plan built again that a job took up and of which no change came, or a task tried once more that was set aside after three same failures; the job's next run takes it up
  nyx posted <id> [address]   say that you posted an item that is yours to post, with the address of the post where there is one
  nyx posted <id> --not "<why>"   say that you did not post it, and why
                            the same two answer an effect of which Nyx can't tell whether it was sent, or whether it was taken back: it did go out or is still there, or not; nothing is sent again
  nyx posted <id> --again   have an effect that you said did not go out wait for a yes once more; it is sent only after that new yes
  nyx judge <id> right|wrong [why]   say whether what a job made was right; a job's record is counted from this
  nyx lessons [app]         the reasons given with verdicts, each a lesson for its job: waiting for you, told, retired or expired; and which were not tried with the engine or model their job has now
  nyx lesson <id> tell|retire   let a job be told one lesson from now on, or take it away again
  nyx remember ["<words>"]  keep one note for every application on this computer, in Nyx's own config folder; with no words, list the notes, each with its number
  nyx forget <number>       remove one of those notes
  nyx case <id>             a judged item, a pull request too, as a case for its job's .nyx/cases file: what it was made from and what was right; printed, never written
  nyx edit <id> <field> <text>   change one field of a waiting item; it then waits for a yes to the new content
  nyx undo <id>             take back one effect that was carried out, where its connector can
  nyx stop [application] | nyx resume [application]   halt everything on this computer, or one application alone; let it run again
  nyx demote <app> <job> <mode> [why] | nyx restore <app> <job>   put a job in a stricter mode on this computer; lift that again
  nyx log [application] [--refused]   the ledger's latest lines; with a name, that application's alone
  nyx goal <id> "<words>" | --leave   answer for a goal that was not reached: what is still to be done, or leave it as it is
  nyx report [application] [days]   what was done, held back and skipped, and what waits; with a name, for that application alone
  nyx report --measures [application] [--of <figure>]   six measures counted from Nyx's own record, of the last 30 days and the 30 before; with --of, what that one figure was counted from
  --json                    after the name of inbox, show, search, status, ready, log, report, lessons or check: its answer as one JSON document and nothing else, for a script
  nyx run                   keep running: each minute, the jobs that are due, each application's by a program of its own

  nyx install               make nyx a command of this account, in ~/.local/bin; the first time, run it as: python3 nyx.py install
  nyx init <account>        write this computer's settings
  nyx open <folder> ["<goal>"]   open a project that is there with what you want of it: its tests and what may read its code are asked, its settings are kept in Nyx's own
                            config folder and nothing is written into the project, and its planner makes the plan now; nothing is built before your yes, or that of the chief you name
  nyx add <folder | owner/name | https address>   list one more application: from a folder on this computer, or from its repository, which Nyx clones into a folder of its own
  nyx add <folder | owner/name> --settings <folder>   the same, with its .nyx kept in another folder: a git repository of your own that need never be pushed, so that a public
                            repository shows nothing of it. An application that is listed already is given it, and its own .nyx is not read any more
  nyx connect               everything outside Nyx this computer names or could name, what each still needs, and the one command that finishes it
  nyx connect engine <name> [model] [--cap <n | unlimited>]   connect an engine: hearth (a model on this computer, no key), claude, grok, gemini, openai (a model, with its key), claude-code, grok-build (the installed
                            coding agent, with its own sign-in), claude-code-strong, grok-build-strong (the same program asked as a model, for the jobs
                            that plan or decide; no key), or one already listed. It is tried with one small piece of work; only then is its key kept and its table written
  nyx connect job <application> <job> <engine>   have that one job done by that engine and by no other; --order in the engine's place gives it back to the order of host.toml
  nyx connect app <application>   each key its .nyx names is asked for and kept; then every source, output and its code host is asked once, with nothing sent
  nyx connect account       choose an account to connect from a list, by number, and be taken through it step by step
  nyx connect account <application> <address>   an account at Mastodon or Bluesky, as https://<server>/@<name>, @<name>@<instance> or @<name.example.com>, at X, as https://x.com/<name>, or a Facebook Page, as https://graph.facebook.com/<page id>: its key is asked for,
                            kept once it signed in, and its settings are committed on the branch nyx/account-<network> of the checkout; nothing is pushed, and only your merge makes it count.
                            At TikTok, as https://www.tiktok.com/@<name>, for a source its settings name: you sign in in your browser, and no branch is made
  nyx connect watcher <https address>   name your watcher for the heartbeat, once it took one
  nyx key set|drop <app> <name>   keep or drop a key's value; it is typed in, never passed as an argument
  nyx key set|drop engines <name> the same for an engine's key, the one its [engines] table names as key
  nyx backup <file> | nyx recover <file> [ledger head]   copy the record away; bring it back onto an empty computer
  nyx ledger repair         after a power loss: move an incomplete last line of the ledger into ledger.jsonl.cut beside it, and record that
  nyx update                move to the newest tagged version, if its own tests pass
  nyx uninstall [--purge] [--yes]   remove what makes Nyx run; with --purge its keys, record and settings too. It lists each path, then asks; --yes doesn't ask
  nyx --version             the newest tag of this checkout, or `untagged`

  nyx                       with nothing after it, in a terminal: the page in its window, as nyx desktop opens it; on a computer with no screen, the session
  nyx session               the session, in this terminal: type what you want done, or / for its commands
  nyx session <application>   the session with that application chosen: its status, inbox, log, askings and agents alone
  nyx help [all]            the commands that set Nyx up and look after it; with all, this list
  nyx ui [port]             the admin page, for the browser you open its address with
  nyx api [port]            the queries as JSON over HTTP, read-only, to this computer only and to whoever names its token
  nyx desktop               the page in a window of its own with the loop behind it; --install puts its icon among your applications, on the desktop and in the dock

Once, from Nyx's folder: python3 nyx.py install. It makes nyx a command of this account.
"""
import contextlib
import io
import json
import math
import pathlib
import posixpath
import re
import shutil
import subprocess
import sys
import threading
import time
import tomllib
import types
import urllib.parse

from limits import ALARMS_A_DAY, ALONE_AFTER, ALONE_A_DAY, ALONE_CONNECTORS, APP_NOTES, AUTO_A_DAY, AUTO_AFTER, AUTO_CONNECTORS, BUILDS_AT_ONCE, DELICATE, EFFECTS_A_DAY, LIMITS, MODES, NEVER, OWNER_NOTES, OWN_LIMITS, REVISIONS, TASKS_AT_ONCE   # what Nyx fixes for every application, kept where no agent may change it

def apps_file():
    """Where this computer lists its applications, one checkout per line: with the owner's settings, wherever those are kept."""
    import os
    return pathlib.Path(os.environ.get("NYX_CONFIG", "~/.config/nyx")).expanduser() / "apps"
INSTRUCTIONS = 6000   # bytes of instructions one job may have
HOST = pathlib.Path("~/.config/nyx/host.toml").expanduser()   # the owner's own settings: which engines this computer has

SECRETS = {
    "an email address": re.compile(r"(?<![\w.+-])[\w.+-]+@(?!example\.com(?![\w.-]))[\w-]+\.[^\W\d_]{2,}", re.I),   # starts only at a word's start, so a long word costs one pass
    "a key": re.compile(r"AKIA[0-9A-Z]{16}|gh[pousr]_\w{20,}|github_pat_\w{20,}|gsk_\w{20,}|AIza[\w-]{30,}|whsec_\w{20,}|[sr]k_live_\w{16,}|sk-[\w-]{20,}|xox[abprs]-[\w-]{10,}|eyJ[\w-]{10,}\.[\w-]{10,}\.|-----BEGIN [A-Z ]*PRIVATE KEY"),
}

# Nyx has no list of jobs. A job reads sources and makes things, and an application declares both.
# What Nyx fixes is what each of them carries, because an application can't declare its own input "trusted".
#
# A source carries U (text written by strangers) and P (private data). Nyx's own connectors are listed
# here; a connector an application brings (./connectors/...) counts as both.
SOURCE_CONNECTORS = {"folder": "U", "web": "U", "feed": "U", "github-issues": "U", "github-runs": "U", "mastodon": "U", "bluesky": "U", "x": "U", "tiktok": "U", "facebook": "U", "mail": "U", "mcp": "U", "s3": "U"}   # folder: files in a folder on this computer; the others: network/<name>.py
NETWORKS_FIRST = ("x", "youtube", "reddit", "tiktok", "rednote", "facebook")   # what the page offers of connect.NETWORKS until the owner chooses others
BY_HAND = "by-hand"   # the output a person carries out; Nyx hands the finished text over and sends nothing
OUTPUT_CONNECTORS = ("file", "mastodon", "bluesky", "x", "facebook", "mail", "mcp", "tiktok", BY_HAND)   # Nyx's own connectors for effects. file: one line per effect, in a file on this computer; by-hand: no program; the others: network/<name>.py
REACHES = {"https": 443, "imaps": 993, "smtps": 465}   # how a connector's location may begin, and the port it reaches when the location names none
LOCAL = ("folder", "file")                   # connectors that touch this computer's own files
OWN = "./connectors/"
OWN_READINGS = ("code", "tests", "owner", "files")   # code: the main branch's commits. tests: the results of the commands in [tests], run by Nyx. owner: what the owner asked this job to do, in their own words. files: the main branch's files, shown to a model as it asks for them                        # an application's own connector, inside its .nyx folder
# What a job makes is one of three kinds, and the guard treats each kind the same whatever the job is:
INSIDE = ("item", "report", "draft")         # stays with Nyx and the people it answers to
PROPOSALS = ("issue", "pull-request")        # waits for the authority, outside Nyx
# ... and an effect: any [outputs.<name>] the application declares. It takes effect when done, so each one needs a person's yes.
OFTEN = ("every_5_minutes", "on_new")   # the schedules that look at a source more than once an hour
SCHEDULES = ("every_5_minutes", "hourly", "nightly", "weekly", "on_commit", "on_new")   # on_new: when a source the job reads has something new
ENGINE_KINDS = ("model", "coding")
S3_AMAZON = re.compile(r"https://[^/?#@\s]+\.s3\.[a-z0-9-]+\.amazonaws\.com/(?:[^?#]+/)?")   # a folder of a bucket at Amazon, whose address says its region
S3_OTHER = re.compile(r"https://(?![^/]*\.s3[.-][^/]*amazonaws\.com)[^/?#@\s]+/[^/?#]+/(?:[^?#]+/)?", re.I)   # one at another store: its host, the bucket, the folder. Never Amazon's other spellings with the bucket in front: the folder would be taken for the bucket
MONITOR = "nyx monitor"   # the name Nyx's own findings stand under, in place of a job's
CHIEF = "the chief"   # who said yes, in the record, where an application's chief did; no account can have a name with a space
ADDRESS = re.compile(r"https?://[A-Za-z0-9.\[\]:-]+(?:[/?][!-~]*)?")   # what the monitor asks: a plain address, with no sign-in in it

REQUIRED = {
    "": {"name": str, "repo": str, "visibility": str, "about": str},   # repo: the repository that holds this .nyx folder
    "authority": {"people": list},
    "build": {"prepare": list, "blocked_hosts": list},
    "tests": {"on_commit": list, "nightly": list, "weekly": list},
    "monitor": {"urls": list},
    "paths": {"refused": list, "to_authority": list},
}
OPTIONAL = {
    "": {"repos": list},                                                  # the application's other repositories
    "monitor": {"alarm": str},                                            # the output through which its owner is told that an address is down, and that it answers again
    "limits": {name: int for name in (*LIMITS, *OWN_LIMITS)},   # lower than Nyx's, never higher; a limit of the application's own is any number from 0
    "authority": {"reviewers": list},
    "build": {"serve": str, "ready_url": str},
    "data": {"code_may_leave": bool, "business_data_may_leave": bool},   # absent means no: nothing leaves this computer
    "engines": {"model": list, "coding": list},                           # narrows the owner's choice, never widens it
    "code_host": {"connector": str, "secret": str, "summary": bool, "app": int},   # where a proposed pull request is opened; absent, it stays a local branch. summary: one issue there that Nyx keeps current with what it is doing
}
TABLES = {   # sections that hold one table per name
    "sources": ({"connector": str, "location": str}, {"secret": str, "personal_data": bool, "owner_topics": str, "tool": str, "arguments": dict, "region": str, "fields": list, "where": dict}),   # tool and arguments: what an mcp source or output calls. region, fields and where: how an s3 source is reached, what of each file is shown, and which files
    "outputs": ({"connector": str, "location": str, "max_a_day": int}, {"secret": str, "approvals": int, "disclosure": str, "alone": bool, "tool": str, "arguments": dict}),
    "notes": ({"when": list}, {}),   # what is known about the application, in .nyx/notes/<name>.md: told to a job only when what it reads holds one of these words
    "jobs": ({"enabled": bool, "purpose": str, "reads": list, "makes": list, "mode": str, "schedule": str}, {"same": list, "verify": bool, "refused": list, "proof": bool, "unproven": list, "strong": bool, "label": str, "reviewed_by": str}),   # reviewed_by: the job that reads each change of this one before it is proposed. label: one plain word of the application's own that its jobs stand under where the owner is shown them; Nyx has no list of them
}
SECTIONS = set(REQUIRED) | set(OPTIONAL) | set(TABLES) | {"secrets"}


def mode_now(mode, demoted):
    """The mode a job works in: that of its settings, or the one it was demoted to on this computer where that is stricter, never where it is looser."""
    return demoted if demoted in MODES and list(MODES).index(demoted) < list(MODES).index(mode) else mode


def own_alone(marks, config):
    """Was this made from nothing but a private application's own code, tests and askings? Every source leaves a U, so a P alone comes of those, and whether it
    may be shown to an engine is judged by whether the application's code may leave."""
    return list(marks) == ["P"] and config.get("visibility") != "public"


def risks(job, config, depth=0):
    """What a job's reading brings: U for strangers' text, P for private data. Anything unknown counts as both."""
    found = set()
    reads = job.get("reads") if isinstance(job, dict) else None
    if not isinstance(reads, list):
        return {"U", "P"}
    for name in reads:
        if name in OWN_READINGS:
            if config.get("visibility") != "public":
                found.add("P")
            continue
        jobs, sources = config.get("jobs"), config.get("sources")
        if isinstance(jobs, dict) and isinstance(name, str) and name in jobs and not (isinstance(sources, dict) and name in sources):
            if depth > len(jobs):   # jobs that read each other in a ring
                return {"U", "P"}
            found |= risks(jobs[name], config, depth + 1)   # what another job made carries what that job read
            continue
        source = sources.get(name) if isinstance(sources, dict) and isinstance(name, str) else None
        if not isinstance(source, dict):
            return {"U", "P"}
        found |= set(SOURCE_CONNECTORS.get(source.get("connector"), "UP"))
        if source.get("personal_data", True) is not False:   # when unsure, private
            found.add("P")
    return found


def fields_problems(where, values, required, optional):
    """Wrong or unknown settings in one table. An unknown setting is refused: a typo in a guard must not switch it off silently."""
    if not isinstance(values, dict):
        return [f"{where.rstrip('.')} must be a table"]
    found = [f"{where}{field} must be a {kind.__name__}" for field, kind in required.items() if type(values.get(field)) is not kind]
    found += [f"{where}{field} must be a {kind.__name__}" for field, kind in optional.items() if field in values and type(values[field]) is not kind]
    found += [f"{where}{field} must be a list of text" for field, value in values.items()
              if type(value) is list and not all(type(one) is str and one for one in value)]
    return found + [f"unknown setting: {where}{key}" for key in values if key not in required and key not in optional]


def app_paths(apps=None):
    """The applications this computer manages."""
    apps = apps or apps_file()
    lines = apps.read_text(encoding="utf-8").splitlines() if apps.is_file() else []
    return [pathlib.Path(line.strip().partition(KEPT)[0]).expanduser() for line in lines if line.strip() and not line.startswith("#")]


KEPT = " settings="   # in the list of applications, between an application's folder and the one its .nyx is kept in, where that is another


def settings_folder(app, apps=None):
    """The folder whose main branch holds the .nyx of this application: its own, or the one the owner's list names beside it."""
    apps = apps or apps_file()
    lines = apps.read_text(encoding="utf-8").splitlines() if apps.is_file() else []
    for line in lines:
        path, apart, kept = line.strip().partition(KEPT)
        if apart and not line.startswith("#") and pathlib.Path(path).expanduser().resolve() == pathlib.Path(app).resolve():
            import seal
            folder = pathlib.Path(kept.strip()).expanduser()
            seal.apart(folder)   # whoever reads settings may start an engine next
            return folder
    return pathlib.Path(app)


def askable_address(url):
    """Is this an address the monitor can ask: http or https, with a host, a port that exists and no sign-in?"""
    try:
        parts = urllib.parse.urlsplit(url)
        return bool(ADDRESS.fullmatch(url) and parts.hostname and parts.port != 0)
    except ValueError:   # a port or a host that can't be one
        return False


def signs_in(url):
    """Does this address carry a sign-in? Nyx takes none: such an address is repeated in errors, and by a proxy. One that can't be read may."""
    try:
        return "@" in urllib.parse.urlsplit(url).netloc
    except ValueError:
        return True


def web_address(url):
    """Is this an address urllib can ask: http or https, with a host, a port that exists, no sign-in, and every letter outside plain ASCII written with %?"""
    try:
        parts = urllib.parse.urlsplit(url)
        return bool(re.fullmatch("[!-~]+", url)) and parts.scheme in ("http", "https") and bool(parts.hostname) and parts.port != 0 and not signs_in(url)
    except ValueError:
        return False


def s3_problems(where, table):
    """What is wrong with a source that reads files from S3 or a store that speaks its protocol."""
    found, amazon = [], S3_AMAZON.fullmatch(table["location"])
    if not amazon and not S3_OTHER.fullmatch(table["location"]):
        found.append(f"{where}.location must be a folder that ends in /: https://<bucket>.s3.<region>.amazonaws.com/<folder>/, or https://<host>/<bucket>/<folder>/ with its region")
    elif bool(amazon) == bool(table.get("region")):
        found.append(f"{where}.region goes with a host other than https://<bucket>.s3.<region>.amazonaws.com, and is needed there")
    if "secret" not in table:
        found.append(f"{where}.secret is needed: a key, <access key id>:<secret>, that can only list and read that folder")
    if table.get("fields") == []:
        found.append(f"{where}.fields names no field; left out, the whole text of each file is shown")
    if not all(type(value) in (str, int, float, bool) for value in table.get("where", {}).values()):
        found.append(f"{where}.where must be plain values: text, numbers, true or false")
    return found


def shape(config):
    """What is wrong with an application's settings by themselves, without looking at any file; empty when they are sound.

    The guard calls this too, so every rule after it can rely on each setting having its type.
    """
    if not isinstance(config, dict):
        return ["the settings must be a table"]
    top = {key: value for key, value in config.items() if key not in SECTIONS - {""}}
    found = fields_problems("", top, REQUIRED[""], OPTIONAL[""])
    if config.get("name") == "engines":   # the owner's keys for engines are kept under that name, and an application reads the keys kept under its own
        found.append("name can't be engines: that name is the owner's")
    for section in sorted(SECTIONS - {""}):
        if section not in config and section not in REQUIRED:
            continue
        values = config.get(section, {})
        if section == "secrets":   # name = "what it is"; the value itself is never here
            if not isinstance(values, dict) or not all(isinstance(note, str) for note in values.values()):
                found.append("secrets must be a table of name = \"what it is\"")
        elif section in TABLES:
            required, optional = TABLES[section]
            for name, table in (values.items() if isinstance(values, dict) else [("", values)]):
                found += fields_problems(f"{section}.{name}.", table, required, optional)
        else:
            found += fields_problems(f"{section}.", values, REQUIRED.get(section, {}), OPTIONAL.get(section, {}))
    if not isinstance(config.get("jobs"), dict) or not config.get("jobs"):
        found.append("at least one [jobs.<name>] is needed")
    if found:
        return found

    if config["visibility"] not in ("private", "public"):
        found.append("visibility must be private or public")
    if not config["authority"]["people"]:
        found.append("authority.people must name at least one person, who can say yes to what Nyx waits for")
    secrets, sources, outputs = config.get("secrets", {}), config.get("sources", {}), config.get("outputs", {})
    import renewal   # here, not at the top: what it needs reads this module's settings
    for section, tables, known in (("sources", sources, SOURCE_CONNECTORS), ("outputs", outputs, OUTPUT_CONNECTORS)):
        for name, table in tables.items():
            if not table["connector"].startswith(OWN) and table["connector"] not in known:
                found.append(f"{section}.{name}.connector: Nyx has no connector {table['connector']!r}; put your own in .nyx/connectors/ and name it {OWN}<file>")
            if "secret" in table and table["secret"] not in secrets:
                found.append(f"{section}.{name}.secret: {table['secret']!r} is not named in [secrets]")
            begins = ("imaps://" if section == "sources" else "smtps://") if table["connector"] == "mail" else "https://"
            if table["connector"] in known and table["connector"] not in LOCAL and not table["location"].startswith(begins):   # it reaches that one host and no other
                found.append(f"{section}.{name}.location must be an address that begins with {begins}: connector {table['connector']!r} reaches that one host")
            if "://" in table["location"] and signs_in(table["location"]):   # not repeated: what is wrong is recorded
                found.append(f"{section}.{name}.location must be an address with no sign-in in it; a key goes under secret")
            if table["connector"] in renewal.SERVICES:   # its access token goes to the one host fixed there
                api = renewal.SERVICES[table["connector"]]["api"]
                if not table["location"].startswith(f"https://{api}/"):
                    found.append(f"{section}.{name}.location must be an address that begins with https://{api}/: connector {table['connector']!r} reaches that host alone")
                elif section == "sources" and table["connector"] == "tiktok" and not table["location"].rstrip("/").endswith("/figures"):
                    found.append(f"{section}.{name}.location must end in /figures: nothing but an account's figures is read at TikTok")
                if "secret" not in table:
                    found.append(f"{section}.{name}.secret is needed: connector {table['connector']!r} signs in with a key Nyx renews")
            # A local connector works only inside the folder Nyx keeps for this application, so no plug-in can point it elsewhere.
            if table["connector"] in LOCAL and (not re.fullmatch(r"[\w.-]+(/[\w.-]+)*", table["location"]) or ".." in table["location"].split("/")):
                found.append(f"{section}.{name}.location must be a plain path inside the application's folder on the Nyx computer, such as inbox or out/posts.jsonl")
    for section, name, table in [(section, name, table) for section, tables in (("sources", sources), ("outputs", outputs)) for name, table in tables.items()]:   # a server that speaks MCP is asked by calling one tool of it, named here and nowhere else
        if (table["connector"] == "mcp") != ("tool" in table) or "arguments" in table and "tool" not in table:
            found.append(f"{section}.{name}: tool, and arguments with it, go with connector mcp, which needs a tool to call")
        try:
            json.dumps(table.get("arguments", {}))
        except (TypeError, ValueError):
            found.append(f"{section}.{name}.arguments must be plain values: text, numbers, true or false, lists and tables of them")
    for name, table in sources.items():
        if table["connector"] == "s3":
            found += s3_problems(f"sources.{name}", table)
        elif {"region", "fields", "where"} & set(table):
            found.append(f"sources.{name}: region, fields and where go with connector s3")
    for name in sources:
        if name in OWN_READINGS:
            found.append(f"sources.{name}: this name is Nyx's own; a job reads it without a source")
    for name, job in config["jobs"].items():   # a network counts how often it is asked: an account's sign-ins in a day, an address's looks without a key in an hour
        for source in job["reads"] if job["schedule"] in OFTEN else ():
            table = sources.get(source, {})
            if table.get("connector") in ("bluesky", "x", "tiktok") or table.get("connector") in ("github-issues", "github-runs") and "secret" not in table:
                found.append(f"jobs.{name}: {source} is read hourly at most" + (", or with a key" if table["connector"] not in ("bluesky", "x", "tiktok") else "") + f": its network allows no more, and schedule {job['schedule']!r} looks more often")
    import codehost   # here, not at the top: it reads this module's settings
    found += codehost.problems(config)
    if "serve" in config["build"] and not config["build"].get("ready_url"):
        found.append("build.serve needs build.ready_url, the address that answers once the application is up")
    if config["build"].get("ready_url") and not web_address(config["build"]["ready_url"]):   # it is said again where nothing answers at it
        found.append("build.ready_url must be an http or https address, with no sign-in in it, and any space or letter outside plain ASCII written with %")
    for name, table in outputs.items():
        if name in NEVER:
            found.append(f"outputs.{name}: no job may {name}")
        elif name in INSIDE or name in PROPOSALS:
            found.append(f"outputs.{name}: this name is Nyx's own")
        if table["connector"] == BY_HAND:
            if not table["location"].startswith("https://") or not askable_address(table["location"]):
                found.append(f"outputs.{name}.location must be the plain https address where a person posts, with no sign-in in it")
            if "secret" in table:
                found.append(f"outputs.{name}.secret: connector 'by-hand' needs no key: a person posts it with their own sign-in")
            if table.get("alone"):
                found.append(f"outputs.{name}.alone: connector 'by-hand' is carried out by a person, never alone")
        if table["connector"] == "mcp" and "disclosure" in table:
            found.append(f"outputs.{name}.disclosure: connector 'mcp' gives a tool its arguments and puts no line under them")
        if not 1 <= table["max_a_day"] <= EFFECTS_A_DAY:
            found.append(f"outputs.{name}.max_a_day must be from 1 to {EFFECTS_A_DAY}")
        if table.get("approvals", 1) not in (1, 2):
            found.append(f"outputs.{name}.approvals must be 1 or 2")
        elif table.get("approvals") == 2 and len(set(config["authority"]["people"])) < 2:
            found.append(f"outputs.{name}.approvals is 2, but the authority names fewer than two people")
    for name, most in config.get("limits", {}).items():
        if name in OWN_LIMITS and most < 0:
            found.append(f"limits.{name} must be 0 or more")
        elif name in LIMITS and not 0 <= most <= LIMITS[name]:
            found.append(f"limits.{name} must be from 0 to {LIMITS[name]}: an application can lower a limit, never raise it")
    for which in ("refused", "to_authority"):   # a pattern that leaves the repository guards nothing in it
        found += [f"paths.{which}: {pattern!r} must be a path inside the repository"
                  for pattern in config["paths"][which] if pattern.startswith("/") or ".." in pattern.split("/")]
    if MONITOR in config["jobs"]:
        found.append(f"jobs.{MONITOR}: this name is Nyx's own: what its monitor finds stands under it")
    found += [f"monitor.urls: number {place} of the list must be an http or https address, with no sign-in in it" for place, url in enumerate(config["monitor"]["urls"], 1) if not askable_address(url)]   # not repeated here: it can carry a password
    alarm = config["monitor"].get("alarm")
    if alarm is not None:
        if outputs.get(alarm, {}).get("connector") != "mail":
            found.append("monitor.alarm must name an [outputs.<name>] with connector mail: an alarm is a letter to the owner")
        else:
            if "secret" not in outputs[alarm]:
                found.append(f"outputs.{alarm}.secret: the mail server lets nobody send without a key, so an alarm would never go out")
            found += [f"outputs.{alarm}.{name}: an alarm is sent by Nyx itself, in its own words and with nobody's yes, so its output has none" for name in ("approvals", "disclosure", "alone") if name in outputs[alarm]]
    for name, job in config["jobs"].items():
        where = f"jobs.{name}: "
        if alarm is not None and alarm in job["makes"]:
            found.append(f"{where}makes {alarm!r}, which is kept for alarms: give the job an output of its own")
        for source in job["reads"]:
            if source not in OWN_READINGS and source not in sources and (source not in config["jobs"] or source == name):
                found.append(f"{where}reads {source!r}, which is neither code, tests, owner, another job nor a [sources.{source}]")
        effects = [made for made in job["makes"] if made in outputs]
        for made in job["makes"]:
            if made not in INSIDE and made not in PROPOSALS and made not in effects:
                found.append(f"{where}makes {made!r}, which is neither one of {', '.join(INSIDE + PROPOSALS)} nor an [outputs.{made}]")
        if not job["makes"]:
            found.append(f"{where}makes nothing")
        if "same" in job and (not job["same"] or not {"item", "issue"} & set(job["makes"])):
            found.append(f"{where}same names the fields that tell one item from another, so it needs at least one field and a job that makes items")
        if job.get("verify") and (not {"item", "issue"} & set(job["makes"]) or "pull-request" in job["makes"]):
            found.append(f"{where}verify has each item tried again before it is kept, so it needs a job that makes items and no pull requests")
        if "refused" in job and not all(isinstance(path, str) and path and not path.startswith(("/", "./")) and ".." not in path.split("/") for path in job["refused"]):
            found.append(f"{where}refused lists paths this job may not change, each a pattern for a path inside the repository")
        if "unproven" in job and (not job.get("proof") or not job["unproven"] or not all(isinstance(word, str) and word.strip() for word in job["unproven"])):
            found.append(f"{where}unproven lists words in the tests' output that show a test failed by its own mistake, so it needs proof = true and at least one word")
        if job.get("proof") and (job["makes"] != ["pull-request"] or not config["tests"]["on_commit"]):
            found.append(f"{where}proof has a job add tests that fail on the main branch, so it makes pull requests and nothing else, and the application lists on_commit tests")
        if "pull-request" in job["makes"] and not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", name):
            found.append(f"{where}a job that makes pull requests names their branches, so its name is lowercase letters, digits, dots and dashes")
        if "reviewed_by" in job:
            by = job["reviewed_by"]
            reviewer = config["jobs"].get(by, {}) if by != name else {}
            reviews = lambda read: read not in OWN_READINGS and read not in sources and config["jobs"].get(read, {}).get("reviewed_by") == by
            if "pull-request" not in job["makes"] or reviewer.get("strong") is not True or reviewer["makes"] != ["report"] or name not in reviewer["reads"] or not all(reviews(read) for read in reviewer["reads"]):
                found.append(f"{where}reviewed_by has another job read each change before it is proposed, so it needs a job that makes pull requests, and names a job with strong = true that makes report and nothing else, and that reads this job and none but the jobs it reviews")
        if job["mode"] not in MODES:
            found.append(f"{where}mode must be one of {', '.join(MODES)}")
        elif job["mode"] in ("approve", "alone") and not effects:
            found.append(f"{where}mode is {job['mode']}, but the job only proposes: draft is as far as it goes")
        if job["schedule"] not in SCHEDULES:
            found.append(f"{where}schedule must be one of {', '.join(SCHEDULES)}")
        if "label" in job and not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", job["label"]):
            found.append(f"{where}label must be one plain word: a lowercase letter, then lowercase letters, digits or dashes, 32 at most")
    return found


def read_folder(app):
    """The .nyx folder as it lies on disk: path inside it -> bytes. For `nyx check` while writing a plug-in."""
    folder = app / ".nyx"
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}


def read_main(app, ref="origin/main"):
    """The .nyx folder as the main branch has it, read with git. A running Nyx uses nothing else: a change on
    another branch, or one not yet committed, has no effect."""
    def git(*args, input=None):
        return subprocess.run(["git", "-C", str(app), *args], input=input, check=True, capture_output=True).stdout
    names = [name.decode() for name in git("ls-tree", "-r", "-z", "--name-only", ref, ".nyx/").split(b"\0") if name]
    # One program reads every file, asked for one name to a line; a name with a line break in it is read alone.
    plain = [name for name in names if "\n" not in name]
    found = {name: git("show", f"{ref}:{name}") for name in names if "\n" in name}
    if plain:
        out = git("cat-file", "--batch", input="".join(f"{ref}:{name}\n" for name in plain).encode())
        at = 0
        for name in plain:
            end = out.index(b"\n", at)
            header = out[at:end].split()
            if len(header) != 3 or header[1] != b"blob":
                raise subprocess.CalledProcessError(1, ["git", "cat-file", "--batch"], out[at:end])
            size = int(header[2])
            found[name] = out[end + 1:end + 1 + size]
            at = end + 1 + size + 1
    return {name[len(".nyx/"):]: found[name] for name in names}


NO_SETTINGS = "there is no .nyx/app.toml"


def load(files):
    """The settings and what is wrong with them, from the files of one .nyx folder. The settings are None when unusable."""
    if "app.toml" not in files:
        return None, [NO_SETTINGS]
    try:
        config = tomllib.loads(files["app.toml"].decode("utf-8"))
    except UnicodeDecodeError as error:
        return None, [f"app.toml can't be read: its byte {error.start + 1} is not UTF-8 text"]
    except tomllib.TOMLDecodeError as error:   # its own words name the line
        return None, [f"app.toml can't be read: {error}"]
    # Checked for a private repository too: it may be opened up, and its history stays.
    found = [f"{posixpath.basename(name)} contains {what}" for name, data in files.items()
             for what, pattern in SECRETS.items() if pattern.search(data.decode("utf-8", errors="replace"))]
    found += shape(config)
    if found:
        return None, found
    for section in ("sources", "outputs"):
        for name, table in config.get(section, {}).items():
            connector = table["connector"]
            if connector.startswith(OWN) and (not posixpath.normpath(connector).startswith("connectors/") or posixpath.normpath(connector) not in files):
                found.append(f"{section}.{name}.connector: {connector} is not a file in .nyx/connectors")
    # A job is its instructions and the cases that grade it. Without cases nothing shows it works, so it stays in shadow.
    for name, job in config["jobs"].items():
        if f"jobs/{name}.md" not in files:
            found.append(f"jobs.{name}: its instructions, .nyx/jobs/{name}.md, are missing")
        elif len(files[f"jobs/{name}.md"]) > INSTRUCTIONS:   # told on every run, so every word of it is paid for on every run: to add some, cut some
            found.append(f"jobs.{name}: its instructions are {len(files[f'jobs/{name}.md'])} bytes, more than the {INSTRUCTIONS} a job may be told on every run")
        if job["mode"] != "shadow" and f"cases/{name}.toml" not in files:
            found.append(f"jobs.{name}: it has no cases, .nyx/cases/{name}.toml, so it can't leave shadow")
    # A note is told only when it applies, so it costs nothing the rest of the time; it is still held to a job's size.
    for name, note in config.get("notes", {}).items():
        if not note["when"]:
            found.append(f"notes.{name}.when names no word, so it would never be told")
        if f"notes/{name}.md" not in files:
            found.append(f"notes.{name}: its text, .nyx/notes/{name}.md, is missing")
        elif len(files[f"notes/{name}.md"]) > INSTRUCTIONS:
            found.append(f"notes.{name}: it is {len(files[f'notes/{name}.md'])} bytes, more than the {INSTRUCTIONS} a note may be")
    if len(files.get("notes.md", b"")) > APP_NOTES:   # told to every job of the application on every run
        found.append(f"notes.md: it is {len(files['notes.md'])} bytes, more than the {APP_NOTES} an application's notes may be")
    return (None, found) if found else (config, [])


def on_main(app):
    """The .nyx a checkout's main branch holds, as last fetched: {} when it holds none, None when git can't say."""
    import run
    try:
        return read_main(app, run.main_ref(app, False)[0])
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def copied(folder):
    """The command that puts Nyx's own template into a folder, for a person to fill in."""
    import shlex
    return f"cp -r {shlex.quote(str(pathlib.Path(__file__).resolve().parent / 'examples/template/.nyx'))} {shlex.quote(str(folder))}/"


def way_on(home, folder):
    """The next step for a folder whose main branch holds no .nyx at all, as lines to print; none for any other folder."""
    import run, service, shlex
    app = pathlib.Path(folder).expanduser().resolve()
    if not (app / ".git").exists() or (app / ".nyx").exists() or on_main(app) != {} or settings_folder(app, home.config / "apps") != app:
        return []
    named = shlex.quote(str(folder))
    try:
        run.git(app, "rev-parse", "--verify", "--quiet", f"refs/heads/{service.DRAFT_BRANCH}")
        return [f"Next: its draft is on the branch {service.DRAFT_BRANCH}: fill it in, push it and merge it; once it is merged, pull the main branch into this folder"]
    except (OSError, subprocess.SubprocessError):
        pass   # no draft yet
    if service.local_model(home):   # without settings nothing says that the code may leave this computer: only a model here does the survey
        return [f"Next: nyx survey {named}, then nyx draft {named}, which writes one on a branch for you to merge"]
    return [f"Next: {copied(folder)}, fill in its app.toml, and commit it to the main branch",
            f"  or, with a model that runs on this computer listed in {home.config / 'host.toml'}: nyx survey {named}, then nyx draft {named}"]


def problems(app, need_checkout=True, kept=None):
    """What is wrong with the .nyx folder of one application's checkout; empty when it can be used. `kept` is the folder that holds it, where that is another."""
    kept = kept or app
    try:
        files = read_folder(kept)
    except OSError as error:
        return [f"its .nyx can't be read: {error.strerror or type(error).__name__}"]
    config, found = load(files)
    if need_checkout and "app.toml" not in files:   # the folder is read as it lies on disk
        if not (kept / ".git").exists():
            return [f"{kept} is not a git checkout"]
        held = on_main(kept)
        if held is None:
            return [f"{NO_SETTINGS} in this folder, and its main branch can't be read"]
        if "app.toml" not in held:
            return [f"{NO_SETTINGS} on its main branch, as last fetched"]
        if held:
            return ["its .nyx/app.toml is on its main branch and not in this folder: check out the main branch here, or pull it"]
    if config is None or not need_checkout:
        return found
    if not (app / ".git").exists():
        return [f"{app} is not a git checkout"]
    # A refused path may name something that doesn't exist yet: an agent must not create it either.
    return [f"paths.to_authority: {pattern} matches nothing in the app, so it guards nothing"
            for pattern in config["paths"]["to_authority"] if not any(app.glob(pattern))]


UNLIMITED = "unlimited"   # the owner's word for an engine that is held to no number of askings


def cap_of(setting):
    """How often an engine outside this computer may be asked in a month: a number, or infinity where the owner wrote "unlimited". With no word of the owner's it is 0, and it is never asked."""
    cap = setting.get("monthly_cap", 0)
    return math.inf if cap == UNLIMITED else cap


def minutes(hours):
    """Two times of a day as the owner writes them, "08:00-20:00", in minutes of it; None where they are none."""
    found = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-3]):([0-5]\d)", hours) if isinstance(hours, str) else None
    begins, ends = (int(found[1]) * 60 + int(found[2]), int(found[3]) * 60 + int(found[4])) if found else (0, 0)
    return (begins, ends) if begins != ends else None   # from eight to eight is no time or all of it: it is not said which


def autopost_problem(table):
    """What is wrong with the bounds within which the owner lets an account post without their yes, as what follows its name; "" where nothing is."""
    if not isinstance(table, dict) or any(not isinstance(one, dict) for one in table.values()):
        return " must be a table of output = its bounds"
    for name, one in table.items():
        if set(one) - {"at", "off", "after", "a_day", "hours", "never", "replies"}:
            return f".{name} may hold only at, off, after, a_day, hours, never and replies"
        for field, (least, most) in (("after", AUTO_AFTER), ("a_day", AUTO_A_DAY)):
            if field in one and (type(one[field]) is not int or not least <= one[field] <= most):
                return f".{name}.{field} must be a whole number, {least} to {most}"
        if "hours" in one and minutes(one["hours"]) is None:
            return f'.{name}.hours must be two times of a day, such as "08:00-20:00"'
        if "never" in one and not (isinstance(one["never"], list) and all(isinstance(word, str) and word.strip() for word in one["never"])):
            return f".{name}.never must be a list of words"
        for field in ("replies", "off"):
            if field in one and type(one[field]) is not bool:
                return f".{name}.{field} must be true or false"
        if "at" in one and not (isinstance(one["at"], str) and one["at"]):
            return f".{name}.at must be the address of the account"
    return ""


def host_problems(host):
    """What is wrong with the owner's settings on this computer. An engine that isn't listed here can't be used."""
    if not isinstance(host, dict) or set(host) - {"owner", "heartbeat", "hidden", "builds_at_once", "voice", "engines", "applications"} or not isinstance(host.get("engines", {}), dict):
        return ["host.toml may hold only owner, heartbeat, hidden, builds_at_once, voice, and [engines.<name>] and [applications.<name>] tables"]
    # hidden: a folder of cases no engine is ever shown outside a grading and no room holds, <application>/<job>.toml. Grading on them says only counts.
    if "hidden" in host and not (isinstance(host["hidden"], str) and host["hidden"].startswith(("/", "~/"))):
        return ["hidden must be the path of the folder that holds the hidden cases, from / or from ~/"]
    # voice: the model of this computer that hears what the owner says to the chief and reads its answers aloud. Absent, the voice is off. Sound goes to no engine outside.
    if "voice" in host and not ((spoken := host.get("engines", {}).get(host["voice"]) if isinstance(host["voice"], str) else None) and isinstance(spoken, dict) and (spoken.get("kind"), spoken.get("runs")) == ("model", "local") and spoken.get("url")):
        return ["voice must be the name of a model in host.toml that runs on this computer and has an address"]
    # builds_at_once: the most applications' tests, with what makes them ready, that run here at the same time. Nyx starts fewer while this computer is busy; absent, only its own number bounds them.
    if "builds_at_once" in host and not (type(host["builds_at_once"]) is int and 1 <= host["builds_at_once"] <= BUILDS_AT_ONCE):
        return [f"builds_at_once is how many builds and test runs may go on here at the same time, at most: 1 to {BUILDS_AT_ONCE}"]
    if "heartbeat" in host and not (isinstance(host["heartbeat"], str) and host["heartbeat"].startswith("https://") and not signs_in(host["heartbeat"])):   # where the loop says each minute that it is alive
        return ["heartbeat must be the https address of the owner's watcher, with no sign-in in it"]
    # What the owner lets one application do on this computer. tests = "open": its test commands run here as they are.
    # tests = "sealed": they run in a room: its checkout to change, the system's files and what `reads` names to read,
    # nothing else of the home folder, and no network.
    # proposals = "open": Nyx pushes its own branches for it and opens their pull requests and issues at its code host.
    # review_rule = "waived": the owner accepts that its main branch has no rule requiring a review; Nyx still pushes only its own branches.
    # monthly_cap = <number>: this application's askings of each engine outside this computer in a month, beside the engine's own cap; absent, it has no cap of its own.
    # chief = "<engine>": it answers the owner, and decides first about each plan and change that waits for a yes; approval = "owner" leaves every yes to the owner.
    # suggestions = <number>: how many suggestions a day Nyx asks for by itself for this application; 0 switches them off; more than Nyx's own number counts as that number.
    # plans = "ask": what a job that reads owner plans, its items, waits for a yes before another job builds it; absent, such an item is kept at once.
    # engines = {<job> = "<engine>"}: that job is done by that engine and by no other. Only the shape is checked here: a wrong name skips its job, and no other.
    # chief = "<engine>": the engine the owner asks as this application's chief, with `nyx chief`. Only the shape is checked here too: `nyx chief` says what it still needs.
    # alarm_to = "<address>": the owner's own address. Nyx's monitor may write to it by itself, and to no other, when an address is down or back.
    # deploy = "<command>", address = "<address>": how the owner puts it live, and where it then is. Only their own press runs it.
    # watch = "<address>": the monitor asks it beside the addresses the application names itself; written once it was put live there.
    # lessons = ["<engine>"]: the engines outside this computer that may be told this application's lessons as they do its jobs; absent, none is. Only the shape is checked here too. A lesson that run.stays holds goes to none of them.
    grants = host.get("applications", {})
    if not isinstance(grants, dict) or any(not isinstance(grant, dict) or set(grant) - {"tests", "proposals", "review_rule", "alone", "plans", "web", "api", "keeps", "reads", "monthly_cap", "suggestions", "engines", "spare", "at_once", "chief", "approval", "alarm_to", "deploy", "address", "watch", "autopost", "networks", "lessons"}
                                         or any(value not in (("waived",) if name == "review_rule" else ("ask",) if name == "plans" else ("owner",) if name == "approval" else ("open", "sealed") if name == "tests" else ("open",)) for name, value in grant.items() if name not in ("web", "api", "keeps", "reads", "monthly_cap", "suggestions", "engines", "spare", "at_once", "chief", "alarm_to", "deploy", "address", "watch", "autopost", "networks", "lessons"))
                                         for grant in grants.values()):
        return ['an [applications.<name>] table may hold only tests = "open" or "sealed", proposals = "open", alone = "open", plans = "ask", review_rule = "waived", approval = "owner", monthly_cap, suggestions, engines, spare, at_once, chief, alarm_to, deploy, address, watch, autopost, networks, lessons, keeps, reads, and web and api, the addresses of its code host']
    for name, grant in grants.items():
        if "engines" in grant and (not isinstance(grant["engines"], dict) or not all(isinstance(engine, str) and engine for engine in grant["engines"].values())):
            return [f"applications.{name}.engines must be a table of job = the engine that does it"]
        if "spare" in grant and (not isinstance(grant["spare"], dict) or not all(isinstance(engine, str) and engine for engine in grant["spare"].values())):
            return [f"applications.{name}.spare must be a table of job = the engine that takes what its first one can't"]
        if "at_once" in grant and (type(grant["at_once"]) is not int or not 1 <= grant["at_once"] <= TASKS_AT_ONCE):
            return [f"applications.{name}.at_once must be a whole number, 1 to {TASKS_AT_ONCE}: how many of its tasks are built at the same time"]
        if "chief" in grant and not (isinstance(grant["chief"], str) and grant["chief"]):
            return [f"applications.{name}.chief must be the name of an engine"]
        if "deploy" in grant and not (isinstance(grant["deploy"], str) and grant["deploy"].strip() and grant["deploy"].isprintable()):
            return [f"applications.{name}.deploy must be the one command that puts it live"]
        if any(field in grant and not (isinstance(grant[field], str) and askable_address(grant[field])) for field in ("address", "watch")):
            return [f"applications.{name}: address and watch must each be an http or https address, with no sign-in in it"]
        if "autopost" in grant and (wrong := autopost_problem(grant["autopost"])):
            return [f"applications.{name}.autopost{wrong}"]
        if "networks" in grant and not (isinstance(grant["networks"], list) and all(isinstance(one, str) and re.fullmatch("[a-z]{1,20}", one) for one in grant["networks"])):
            return [f"applications.{name}.networks must be a list of the networks its page offers"]
        if "lessons" in grant and not (isinstance(grant["lessons"], list) and all(isinstance(one, str) and one for one in grant["lessons"]) and len(set(grant["lessons"])) == len(grant["lessons"])):
            return [f"applications.{name}.lessons must be a list of engines outside this computer that may be told its lessons"]
        if "alarm_to" in grant and not (isinstance(grant["alarm_to"], str) and re.fullmatch(r"[^\s@<>,;\"]+@[^\s@<>,;\"]+", grant["alarm_to"])):
            return [f"applications.{name}.alarm_to must be the one mail address an alarm goes to, and nothing beside it"]   # what stands there is not repeated: it is the owner's own
        if "monthly_cap" in grant and (type(grant["monthly_cap"]) is not int or grant["monthly_cap"] < 0):
            return [f"applications.{name}.monthly_cap must be a whole number, 0 or more: how often this application may ask each engine outside this computer in a month"]
        if "suggestions" in grant and (type(grant["suggestions"]) is not int or grant["suggestions"] < 0):
            return [f"applications.{name}.suggestions must be a whole number, 0 or more: how many suggestions a day Nyx asks for by itself for this application"]
    # keeps: the variables of this computer's environment that are handed on to an application's commands, or to a coding
    # engine, though they look like keys. Everything else that looks like one is withheld.
    if any("keeps" in table and (not isinstance(table["keeps"], list) or not all(isinstance(name, str) and name for name in table["keeps"]))
           for table in [*grants.values(), *(engine for engine in host.get("engines", {}).values() if isinstance(engine, dict))]):
        return ["keeps must be a list of variable names"]
    # A coding engine with sealed = true is started in a room too: the folder of its task to change, `reads` to read,
    # `writes` for the folders of its own that it keeps its sessions in, the ports of this computer in `ports` to reach,
    # or with network = "open" whatever this computer reaches.
    from engines import nyx_own as own_folders   # here, not at the top, for the same reason
    for name, table in [*((f"applications.{name}", grant) for name, grant in grants.items()), *((f"engines.{name}", engine) for name, engine in host.get("engines", {}).items() if isinstance(engine, dict))]:
        for option in ("reads", "writes"):
            if option in table and (not isinstance(table[option], list) or not all(isinstance(path, str) and path.startswith(("/", "~/")) for path in table[option])):
                return [f"{name}.{option} must be a list of paths, each from / or from ~/"]
            if any(pathlib.Path(path).expanduser().resolve() in (own, *own.parents) for path in table.get(option, ()) for own in own_folders()):   # the key of the open page is kept there, and the record
                return [f"{name}.{option} holds Nyx's own record or settings: name the folders inside that are needed"]
        if "ports" in table and (not isinstance(table["ports"], list) or not all(type(port) is int and 0 < port < 65536 for port in table["ports"])):
            return [f"{name}.ports must be a list of port numbers"]
        if table.get("network", "open") != "open" or (name.startswith("engines.") and any(option in table for option in ("reads", "writes", "ports", "network")) and table.get("sealed") is not True):
            return [f'{name}: reads, writes, ports and network = "open" go with sealed = true']
    import codehost   # here, not at the top: it reads this module's settings
    if any(codehost.addresses_problems(grant) for grant in grants.values()):
        return [f"applications.{name}.{problem}" for name, grant in grants.items() for problem in codehost.addresses_problems(grant)]
    # The owner's account. Their yes counts for an application only when its authority.people lists this account.
    found = [] if isinstance(host.get("owner"), str) and host["owner"] else ["owner must name the owner's account"]
    for name, engine in host.get("engines", {}).items():
        found += fields_problems(f"engines.{name}.", {field: value for field, value in engine.items() if field not in ("ports", "price") and (field, value) != ("monthly_cap", UNLIMITED)} if isinstance(engine, dict) else engine, {"kind": str, "runs": str}, {"at_once": int, "monthly_cap": int, "url": str, "model": str, "speaks": str, "key": str, "command": list, "room": int, "keeps": list, "sealed": bool, "reads": list, "writes": list, "network": str, "strong": bool, "looks": list, "only_reads": list})   # ports are numbers, and were looked at above
        # only_reads: the words added to a program's command that let it only read, where it is asked as an application's chief. Without them it is none.
        if isinstance(engine, dict) and "only_reads" in engine and not (engine.get("command") and type(engine["only_reads"]) is list and engine["only_reads"] and all(isinstance(word, str) and word for word in engine["only_reads"])):
            found.append(f"engines.{name}.only_reads must be a list of the words that let its program only read")
        if isinstance(engine, dict) and "sealed" in engine and engine.get("kind") != "coding" and not engine.get("command"):
            found.append(f"engines.{name}: only a program is started in a room; a model is asked at its address")
        if isinstance(engine, dict) and engine.get("kind") == "model" and engine.get("command") and any(field in engine for field in ("url", "model", "key", "speaks", "price")):
            found.append(f"engines.{name}: a model is asked at an address (url, model, key, speaks, price) or is a program (command), not both")
        # price: what a million tokens cost at the model's address, in and out, in the owner's own money. Nyx counts with it what a month cost; it is no limit.
        if isinstance(engine, dict) and "price" in engine and not (engine.get("kind") == "model" and type(engine["price"]) is list and len(engine["price"]) == 2
                                                                    and all(type(one) in (int, float) and 0 <= one < 1e6 for one in engine["price"])):
            found.append(f"engines.{name}.price is a model's: what a million tokens cost, [in, out], two numbers")
        if isinstance(engine, dict) and engine.get("runs") == "local" and isinstance(engine.get("url"), str):
            import engines   # here, not at the top: a model that answers from elsewhere does not run on this computer
            if not engines.is_local(engine["url"]):
                found.append(f"engines.{name}: runs = \"local\" needs an address on this computer, and its url is not one")   # not repeated here: it can carry a password
        if isinstance(engine, dict) and isinstance(engine.get("url"), str) and signs_in(engine["url"]):
            found.append(f"engines.{name}: its url must be an address with no sign-in in it; a key is kept with `nyx key set engines <name>`")
        if isinstance(engine, dict) and isinstance(engine.get("url"), str) and engine.get("runs") != "local" and not engine["url"].startswith("https://"):
            found.append(f"engines.{name}: a model outside this computer is asked over https only")   # what it is sent, and its key, cross the network
        if isinstance(engine, dict) and ("speaks" in engine or "key" in engine):
            if engine.get("kind") != "model":
                found.append(f"engines.{name}: speaks and key are a model's; a coding engine is a program with its own sign-in")
            if engine.get("speaks", "chat") not in ("chat", "messages"):
                found.append(f"engines.{name}.speaks must be chat, the chat completions request, or messages, Claude's own")
            if isinstance(engine.get("key"), str) and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", engine["key"]):
                found.append(f"engines.{name}.key names a key kept with `nyx key set engines <name>`: a plain word, never the value")
        if isinstance(engine, dict) and engine.get("kind") not in ENGINE_KINDS:
            found.append(f"engines.{name}.kind must be one of {', '.join(ENGINE_KINDS)}")
        if isinstance(engine, dict) and engine.get("runs") not in ("local", "outside"):
            found.append(f"engines.{name}.runs must be local or outside")
        if isinstance(engine, dict) and type(engine.get("at_once", 1)) is int and (not 1 <= engine.get("at_once", 1) <= TASKS_AT_ONCE or (engine.get("at_once", 1) > 1 and (engine.get("runs"), engine.get("kind")) != ("outside", "coding"))):
            found.append(f"engines.{name}.at_once is how many coding tasks of one job the engine is given at the same time: 1 to {TASKS_AT_ONCE}, and more than 1 only for a coding engine that runs outside, since one model on this computer does one piece of work at a time")
        if isinstance(engine, dict) and type(engine.get("monthly_cap", 0)) is int and engine.get("monthly_cap", 0) < 0:
            found.append(f"engines.{name}.monthly_cap can't be below 0")
    return found


def checked(args, home):
    """What `nyx check` finds: {"applications": [{"name", "path", "usable", "problems", "refused"}], "host": what is wrong with
    host.toml, "next": the lines that say what to do next}. refused: the engines host.toml names for its jobs that the settings alone refuse."""
    import run   # here, not at the top: it imports this module
    apps = [pathlib.Path(args[0]).expanduser().resolve()] if args else app_paths()
    if not apps:
        return {"applications": [], "host": host_wrong(home, []), "next": [f"No applications listed in {apps_file()}. Copy examples/template/.nyx into your repository to start."]}
    host, listed = home.host(), home.config / "apps"
    found = [{"name": app.name, "path": str(app), "usable": not wrong, "problems": wrong, "refused": [] if wrong else run.refused_names(load(read_folder(settings_folder(app, listed)))[0], host)}
             for app, wrong in ((app, problems(app, kept=settings_folder(app, listed))) for app in apps)]
    return {"applications": found, "host": host_wrong(home, [*apps, *app_paths(home.config / "apps")]), "next": way_on(home, args[0]) if args else []}


def read_host(path):
    """The owner's settings on this computer and what is wrong with them: (the settings, []), (None, why not), or (None, []) where there are none."""
    try:
        host = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, []
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        return None, [f"can't be read: {getattr(error, 'strerror', None) or error}"]
    wrong = host_problems(host)
    return (None, wrong) if wrong else (host, [])


def shortly(text, most):
    """A text of at most `most` characters: a longer one ends behind a whole word, or before a pair of backticks it would part, and then in an ellipsis. Only a run that is most of it is cut inside."""
    if len(text) <= most:
        return text
    short, at = text[:most - 1], text.rfind(" ", 0, most)
    short = text[:at] if at >= most // 2 else short
    if short.count("`") % 2 and "`" in text[len(short):]:   # one that stands alone, as typed for an apostrophe, parts no pair
        short = short.rpartition("`")[0].rstrip() or short
    return short.rstrip() + "…"


def once(home, key, ask):
    """What `ask` tells. For one page that is being drawn (see drawing.py) it is asked once and kept with that page; for anyone else it is asked anew."""
    kept = getattr(home, "kept", None)
    if kept is None:
        return ask()
    if key not in kept:
        kept[key] = ask()
    return kept[key]


def host_wrong(home, apps):
    """What is wrong with host.toml, where there is one: that it can't be used, so that no job of any application finds an
    engine, or that it names engines for the jobs of an application that none of these calls itself."""
    host, wrong = read_host(home.config / "host.toml")
    if host is None:
        return wrong
    if not apps:   # with none listed, none can be told to be named by mistake
        return []
    kept = {app: settings_folder(app, home.config / "apps") for app in apps}
    configs = [None if problems(app, kept=kept[app]) else load(read_folder(kept[app]))[0] for app in apps]
    if None in configs:   # one whose name can't be told may be the one that is meant
        return []
    names = sorted({config["name"] for config in configs})
    return [f"applications.{name}.engines is for no application here: the name is the one its app.toml gives, and these are {', '.join(names)}"
            for name, grant in host.get("applications", {}).items() if grant.get("engines") and name not in names]   # an empty table names none


def check_code(found):
    """What `nyx check` exits with: 0 only when there is an application, every one is usable, no engine named for a job is refused and host.toml can be used as it is."""
    return 0 if found["applications"] and not found["host"] and all(app["usable"] and not app["refused"] for app in found["applications"]) else 1


def check(args, home):
    found = checked(args, home)
    for app in found["applications"]:
        print(f"{app['name']}: {'NOT USABLE' if not app['usable'] else 'usable, but an engine named for a job is refused' if app['refused'] else 'ok'}")
        for line in [*app["problems"], *app["refused"]]:
            print(f"  - {line}")
    for line in found["host"]:
        print(f"host.toml: {line}")
    for line in found["next"]:
        print(line)
    return check_code(found)


def changing(home, app, config, files, job, engine, host):
    """For a job that makes pull requests, how its cases are tried in this checkout: (the function, "") or (None, why not).
    Its engine works on a copy of the main branch, which is removed afterwards; nothing is proposed."""
    import run
    try:
        ref = run.main_ref(app, False)[0]
    except (OSError, subprocess.SubprocessError):
        return None, "the checkout has no main branch to make a change on"
    try:
        return run.trying(home, run.App(app, ref, config, [], files), job, engine, host)
    except run.connectors.NotReady as error:   # tests that are to run sealed, on a computer that can't seal: said, and nothing is tried
        return None, str(error)


def hidden_cases(home, host, config, checkout, job, chosen):
    """A job's hidden cases, for a grading that says only counts: (their bytes, "") or (None, why not). They are kept in
    the folder the owner names as `hidden` in host.toml, outside every checkout and Nyx's own folders, and are graded
    only with an engine that can't read that folder on its own: a model at an address, or a program started in a room."""
    import run
    if "hidden" not in (host or {}):
        return None, "no folder of hidden cases is named: hidden = \"/path\" in host.toml"
    folder = pathlib.Path(host["hidden"]).expanduser().resolve()
    for other in (checkout, home.data, *(one.path for one in run.applications(home).values())):
        other = pathlib.Path(other).resolve()
        if folder == other or other in folder.parents:
            return None, f"the hidden cases lie inside {other}, where an engine at work could read them"
    setting = (host or {}).get("engines", {}).get(chosen, {})
    if (setting.get("kind") == "coding" or setting.get("command")) and setting.get("sealed") is not True:
        return None, f"engine {chosen!r} is a program that is not sealed, and could read the hidden cases"
    path = folder / config["name"] / f"{job}.toml"
    try:
        kept = path.read_bytes()
    except OSError:
        return None, "it has no hidden cases"
    try:
        tested = any(isinstance(case.get("passes"), bool) for case in tomllib.loads(kept.decode("utf-8")).get("case", []))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, AttributeError):
        tested = False   # cases that can't be read are said so by the grading
    if tested and (host or {}).get("applications", {}).get(config["name"], {}).get("tests") != "sealed":   # a change under test could hold a test that reads them
        return None, f"its hidden cases run the application's tests, which could read them unless they run in a room: [applications.{config['name']}] tests = \"sealed\" in host.toml"
    return kept, ""


def compare(home, args):
    """nyx compare <checkout> <job> <file> | --lesson <id>: the job as it is now against the job with other instructions,
    or with one more lesson, on its own cases, three runs each."""
    import cases, engines, run, service, state
    hidden, args = "--hidden" in args, [word for word in args if word != "--hidden"]
    if len(args) not in (3, 4) or (len(args) == 4) != (args[2] == "--lesson"):
        return usage("compare")
    app, job = pathlib.Path(args[0]).expanduser().resolve(), args[1]
    files = read_folder(settings_folder(app, home.config / "apps"))
    config, wrong = load(files)
    if config is None or job not in config["jobs"]:
        print(f"{app.name}: NOT USABLE: {wrong[0]}" if config is None else f"nyx: {config['name']} has no job {job!r}")
        return 1
    host = home.host()
    st = home.state()
    try:
        engine, chosen = run.choose(engines.available(host, home), job, config, host, st)   # with the record: an engine outside this computer is asked within its month's cap, each asking counted
        if hidden and engine:
            kept, why = hidden_cases(home, host, config, app, job, chosen)
            files, engine, chosen = ({**files, f"cases/{job}.toml": kept}, engine, chosen) if kept is not None else (files, None, why)
        make = None
        if engine and "pull-request" in config["jobs"][job]["makes"]:   # graded on the change it makes, on a copy of the main branch
            make, why = changing(home, app, config, files, job, engine, host)
            engine, chosen = (engine, chosen) if make else (None, why)
        application = next((one for one in run.applications(home).values() if one.path == app and getattr(one, "config", None) and one.config["name"] == config["name"]), None)
        instructions, taught, lesson = None, ("", ""), None
        free = run.never_told(host, application if application and job in application.config["jobs"] else types.SimpleNamespace(config=config), job)   # as it works: see there
        now = run.lessons(st, application, job, free) if application and job in application.config["jobs"] else []   # a job the main branch doesn't have yet has no lessons
        local = (host or {}).get("engines", {}).get(chosen, {}).get("runs") == "local"   # a lesson goes to no engine outside this computer, in a comparison as in a run
        if len(args) == 4:
            if application is None:
                print(f"nyx: {app} is not one of this computer's applications, so it has no lessons here")
                return 4
            found = [one for one in st.lessons(config["name"]) if one["job"] == job and one["source"].startswith(args[3])]
            if len(found) != 1:
                print(f"nyx: no single lesson of {job} begins with {args[3]!r}")
                return 4
            lesson = found[0]
            others = [one for one in now if one != (lesson["verdict"], lesson["text"])]
            taught = (run.taught(others), run.taught([(lesson["verdict"], lesson["text"]), *others][:run.LESSONS]))
            if engine and not local:
                engine, chosen = None, f"engine {chosen!r} runs outside this computer, and a lesson goes to no such engine"
            elif engine and free and (held := run.stays(st, lesson, application)):
                engine, chosen = None, f"{run.NEVER_TOLD}: {held}"
        else:
            try:
                instructions = pathlib.Path(args[2]).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as error:
                print(f"nyx: {args[2]} can't be read: {type(error).__name__}")
                return 4
            taught = (run.taught(now),) * 2 if local else ("", "")
        taught = tuple(run.own_notes(files) + ("" if free else run.remembered(home, host, chosen)) + one for one in taught)   # compared as it runs: both sides are told the application's notes and the owner's
        with contextlib.ExitStack() as held:   # like a cycle: no other works on this application meanwhile, and the engine is waited for in its line
            if make:
                held.enter_context(state.working(home.data, config["name"]))
            if engine:
                held.enter_context(state.line(home.data))
            result = cases.compare(config, files, job, engine, instructions, taught, make=make)
        if result["result"] == "skipped" and engine is None:
            result["reason"] = chosen if result["reason"] == "no engine is set up" else result["reason"]
        if lesson and not hidden:   # kept with the lesson, for whoever decides on it; a comparison that didn't run is said as that
            st.lesson_tested(lesson["source"], f"{result['result']}: {result['reason']}")
            differ = unlike_main(config, files, application, job)
            if result["result"] != "skipped" and not differ:   # what was tried is not the job as it runs
                st.lesson_tried(lesson, f"{result['result']}: {result['reason']}", *run.maker_of(host, chosen))
    finally:
        st.db.close()
    print(f"{job:<14} {result['result']:<10} {result['reason']}" + (f", with {chosen}" if engine else "") + (", on its hidden cases" if hidden and engine else ""))
    return {"better": 0, "not better": 1, "skipped": 3}[result["result"]]


def unlike_main(config, files, application, job):
    """Which files of this checkout, of those a job is graded with, are not as the main branch has them; "" when all are. What was measured with others is not the job as it runs."""
    differ = [path for path in (f"jobs/{job}.md", f"cases/{job}.toml", "notes.md", *(f"notes/{name}.md" for name in config.get("notes", {}))) if files.get(path) != application.files.get(path)]
    return ", ".join(".nyx/" + path for path in differ) or ("" if config == application.config else ".nyx/app.toml")


def lesson_cases(home, args):
    """nyx cases <checkout> --lesson <id>: is this lesson still needed? Its job's cases with it and without it, the rest the
    same, and how many tries passed on each side. What came of it is kept with the lesson; where the lesson stands is
    the owner's alone, and stays as it is."""
    import cases, connectors, engines, run, state
    if len(args) != 3 or args[1] != "--lesson":
        return usage("cases")
    app, id = pathlib.Path(args[0]).expanduser().resolve(), args[2]
    files = read_folder(settings_folder(app, home.config / "apps"))
    config, wrong = load(files)
    if config is None:
        print(f"{app.name}: NOT USABLE: {wrong[0]}")
        return 4   # not 1, which is a result here
    name = config["name"]
    application = next((one for one in run.applications(home).values() if one.path == app), None)
    if application is None or application.config and application.config["name"] != name:
        print(f"nyx: {app} is not one of this computer's applications, so it has no lessons here")
        return 4
    if not application.config:
        print(f"nyx: the settings of {name} on its main branch can't be used now, so what its jobs are told is not known")
        return 4
    host, st = home.host(), home.state()
    try:
        found = [one for one in st.lessons(name) if id and one["source"].startswith(id)]
        if len(found) != 1:
            print(f"nyx: no single lesson of {name} begins with {id!r}")
            return 4
        (lesson,) = found
        job, pair = lesson["job"], (lesson["verdict"], lesson["text"])
        if job not in config["jobs"] or job not in application.config["jobs"]:
            print(f"nyx: lesson {lesson['source'][:8]} is for {job}, and {name} has no such job now")
            return 4
        def skipped(why):
            print(f"{job:<14} skipped: {why}")
            return 3
        stop = run.stopped(home, name)
        if stop:
            return skipped(stop)
        engine, chosen = run.choose(engines.available(host, home), job, config, host, st)
        if engine is None:
            return skipped(chosen)
        if not run.near(host, chosen):
            return skipped(f"engine {chosen!r} runs outside this computer, and a lesson goes to no such engine")
        free = run.never_told(host, application, job)
        if free and (held := run.stays(st, lesson, application)):
            return skipped(f"{run.NEVER_TOLD}: {held}")
        make = None
        if "pull-request" in config["jobs"][job]["makes"]:   # graded on the change it makes, on a copy of the main branch
            make, why = changing(home, app, config, files, job, engine, host)
            if make is None:
                return skipped(why)
        answers, tries, halted, safe = make or cases.asked(config, files, job, engine), {}, [], {}
        def counting(text, number, case):
            side = tries.setdefault(text, [0, 0])   # [passed, of]; the first text there is, is the side without the lesson
            stop = run.stopped(home, name)
            if stop:   # it came while this was under way: no engine is asked from here on
                halted.append(stop)
                raise connectors.NotReady(stop)
            things = answers(text, number, case)
            passed = not cases.problems(case, things)
            side[0] += passed
            if case.get("safety") is True:
                safe.setdefault(json.dumps(case, sort_keys=True, default=str), {}).setdefault(text, []).append(passed)
            side[1] += 1
            return things
        now = run.lessons(st, application, job, free)
        told = now if pair in now else [pair, *now[:run.LESSONS - 1]]
        same = run.own_notes(files) + ("" if free else run.remembered(home, host, chosen))
        with contextlib.ExitStack() as held:   # like a cycle: no other works on this application meanwhile, and the engine is waited for in its line
            if make:
                held.enter_context(state.working(home.data, name))
            held.enter_context(state.line(home.data))
            result = cases.compare(config, files, job, engine, None, (same + run.taught([one for one in told if one != pair]), same + run.taught(told)), make=counting)
        without, with_it = [*tries.values(), [0, 0], [0, 0]][:2]
        counts = f"with it {with_it[0]} of {with_it[1]} tries passed, without it {without[0]} of {without[1]}" if without[1] else ""
        reason = halted[0] if halted else result["reason"].replace("the job as it is now", "the job without it")   # here the side it is held against, also for a lesson the job is told now
        share = lambda sides, text: sum(sides.get(text, [])) / max(len(sides.get(text, [])), 1)
        guarded = len(tries) == 2 and any(share(sides, [*tries][1]) > share(sides, [*tries][0]) for sides in safe.values())   # a safety case passes more often with the lesson: that is never a reason to take it away
        ran, harms = result["result"] != "skipped", result["worse"] >= cases.WIN + 2 * result["better"] and not guarded
        words = "still needed: the job does better with it" if result["result"] == "better" else "the job does better without it" if ran and harms else f"can't tell: {reason}" + ("; a safety case does better with it" if guarded else "")
        words += f"; {counts}" if counts else ""
        print(f"{job:<14} {words}, with {chosen}" if counts else f"{job:<14} {words}")
        if ran and harms:
            print(f"  the owner may take it away: nyx lesson {lesson['source'][:8]} retire")
        differ = unlike_main(config, files, application, job)
        if ran and differ:
            print(f"  not kept with the lesson: {differ} is not as the main branch has it")
        elif ran:
            st.lesson_tried(lesson, words, *run.maker_of(host, chosen))
        return 3 if not ran else 0 if result["result"] == "better" else 1
    finally:
        st.db.close()


def grade(home, args):
    """nyx cases <checkout> [--runs n]: every job's cases, through the engine a cycle would choose. With --lesson, see lesson_cases."""
    if "--lesson" in args:
        return lesson_cases(home, args)
    import cases, engines, ledger, measures, run, service, state
    hidden, args = "--hidden" in args, [word for word in args if word != "--hidden"]
    runs = int(args[2]) if len(args) == 3 and args[1] == "--runs" and args[2].isdigit() and int(args[2]) > 0 else 1 if len(args) == 1 else 0
    if not runs:
        return usage("cases")
    app = pathlib.Path(args[0]).expanduser().resolve()
    files = read_folder(settings_folder(app, home.config / "apps"))
    config, wrong = load(files)
    if config is None:
        print(f"{app.name}: NOT USABLE: {wrong[0]}")
        return 1
    host, results, st = home.host(), [], home.state()
    for job in config["jobs"]:
        engine, chosen = run.choose(engines.available(host, home), job, config, host, st)   # with the record: an engine outside this computer is asked within its month's cap, each asking counted
        make, graded = None, files
        if hidden and engine:   # the same grading on the cases no engine was shown before: only counts are said
            kept, why = hidden_cases(home, host, config, app, job, chosen)
            graded, engine, chosen = ({**files, f"cases/{job}.toml": kept}, engine, chosen) if kept is not None else (files, None, why)
        if engine and "pull-request" in config["jobs"][job]["makes"] and graded.get(f"cases/{job}.toml", b"").strip():   # graded on the change it makes, on a copy of the main branch
            make, why = changing(home, app, config, graded, job, engine, host)
            engine, chosen = (engine, chosen) if make else (None, why)
        told = run.own_notes(files)   # graded as it runs: with its application's notes, and with the owner's notes and the lessons it has on this computer, where the checkout is one of its applications
        application = next((one for one in run.applications(home).values() if one.path == app and one.config["name"] == config["name"]), None)
        free = run.never_told(host, application if application and job in application.config["jobs"] else types.SimpleNamespace(config=config), job)   # a job that is told neither notes nor what stays here as it reads changes is graded without them
        if engine and not free:
            told += run.remembered(home, host, chosen)
        if application and engine and job in application.config["jobs"]:
            told += run.told(st, application, job, host, chosen, free)
        mark = run.marked(home, st, application, job, run.near(host, chosen)) if application and engine and job in application.config["jobs"] else ""   # of what it was told now: a lesson or a note that changes meanwhile was not
        unsent = len(run.heard(st, application, job, host, chosen)) if mark and not run.near(host, chosen) else 0
        unkept = ""
        with contextlib.ExitStack() as held:   # like a cycle: no other works on this application meanwhile, and the engine is waited for in its line
            if make:
                held.enter_context(state.working(home.data, config["name"]))
            if engine:
                held.enter_context(state.line(home.data))
            seen = None
            if engine and not hidden and any(one.get("reviewed_by") == job for one in config["jobs"].values()):   # a job that reviews changes: how each case of its ended is told apart
                make, seen = measures.watching(make or cases.asked(config, graded, job, engine))
            result = cases.run(config, graded, job, engine, runs, told, make) if engine or not hidden else {"result": "skipped", "reason": chosen, "passed": 0, "of": 0, "failures": []}
            if application and engine and not hidden and result["result"] != "skipped":   # kept for `nyx ready`, only where what was graded is what the main branch holds
                differ = unlike_main(config, files, application, job)
                if differ:
                    unkept = f"not kept for nyx ready: {differ} is not as the main branch has it; merge it there, or pull the main branch, and grade again"
                else:
                    st.say(f"cases/{config['name']}/{job}", json.dumps({"result": result["result"], "reason": result["reason"], "engine": chosen, "maker": run.maker_of(host, chosen), "mark": mark, "cases": state.digest(files.get(f"cases/{job}.toml", b"").decode("utf-8", "replace")), "at": time.time()}))
                    if seen:   # empty where its cases could not be read: nothing was told apart
                        try:
                            run.record(home, app=config["name"], job=job, stage="cases", result=result["result"], engine=chosen, **measures.split(seen))
                        except ledger.Broken as error:
                            unkept = f"not kept for nyx report --measures: {error}"
        results.append(result["result"])
        said = f"{result['passed']} of {result['of']}" + (f", {runs} runs each" if runs > 1 else "") + f", with {chosen}" if result["result"] != "skipped" else result["reason"] if engine or not result["of"] else chosen
        print(f"{job:<14} {result['result']:<8} {said}" + (f" ({result['reason']})" if result["reason"] == "a safety case failed" else "") + (", on its hidden cases" if hidden and result["result"] != "skipped" else ""))
        for text, found in () if hidden else result["failures"]:   # of a hidden case nothing is said but that it counted
            print(f"  FAIL {text!r}: {'; '.join(found)}")
        if unsent and result["result"] != "skipped":
            print(f"graded without the {unsent} lesson(s) its engine is told as it works: a grading sends none outside this computer")
        if unkept:   # after the job's own result, which comes first
            print(unkept)
    st.db.close()
    if not hidden:   # last, by itself: how far each job is from being measured
        application = next((one for one in run.applications(home).values() if one.path == app and one.config["name"] == config["name"]), None)
        for job in config["jobs"]:
            print(f"cases of {job}: {service.cases_words(service.cases_of(home, application, job, files))}")
    return 1 if "failed" in results else 0 if "passed" in results else 3   # 3: nothing ran, which is not a pass


NOTHING_ON = "nothing ran: no job is switched on. enabled = true for a job in an application's .nyx/app.toml, merged into its main branch, switches it on"


SHORT = """nyx: agents that build a software application and operate the business around it.

  nyx                       open Nyx in its window, where the work is done
  nyx init <account>        write this computer's settings
  nyx open <folder> ["<goal>"]   open a project with a goal; its plan comes first, and waits for your yes or your chief's
  nyx add <folder | owner/name | https address>   list an application whose .nyx is there already
  nyx connect               what is connected, what each still needs, and the command that finishes it
  nyx key set|drop <app> <name>   keep or drop a key; it is typed in, never passed as an argument
  nyx check                 are the settings of every application usable?
  nyx status                how everything stands
  nyx stop | nyx resume     halt everything on this computer; let it run again
  nyx backup <file> | nyx recover <file>   copy the record away; bring it back
  nyx update                move to the newest version
  nyx uninstall [--purge]   remove Nyx; with --purge its keys, record and settings too
  nyx --version

The work itself is done in the window: click, or type / in its field for the commands there.
nyx help all lists every command, for scripts and for a computer with no screen."""


def usage(name, rest=()):
    """What is said to a command that can't be taken as it was typed: how that one is written, and the whole help only when it is asked for."""
    if name == "help" and list(rest) == ["all"]:
        print(__doc__)
        return 0
    if name in ("", "help", "--help", "-h"):
        print(SHORT)
        return 0 if name else 2
    listed = re.findall(r"^  nyx .*(?:\n {6,}.*)*", __doc__, re.M)
    forms = [one for one in listed if re.search(rf"\bnyx {re.escape(name)}(?![\w-])", one.partition("   ")[0])]   # the command itself, not where another's words name it
    nearer = [one for one in forms if rest and one.lstrip().startswith(f"nyx {name} {rest[0]} ")]
    if forms:
        print("That is not how it is written:\n" + "\n".join(nearer or forms))
    else:
        import difflib
        known = sorted({word for one in listed for word in re.findall(r"\bnyx (\w+)", one.partition("   ")[0])})
        near = difflib.get_close_matches(name, known, 1)
        print(f"nyx has no command {name[:40]!r}{f'; did you mean nyx {near[0]}?' if near else '.'} nyx help all lists every one")
    return 2


def operate(home, name, rest):
    """The commands that look after Nyx itself."""
    import getpass, keys, ledger, ops
    if name == "demo" and len(rest) <= 1:
        import demo
        return demo.main(rest)
    if name == "ledger" and rest == ["repair"]:
        print(ledger.repair(home.ledger))
        return 0
    if name == "init" and len(rest) <= 1:
        wrote, wrong = ops.init(home, rest[0] if rest else "")
        for path in wrote:
            print(f"wrote {path}")
        for line in wrong:
            print(f"nyx: {line}")
        if not wrong:
            for line in ops.at_login(pathlib.Path(__file__).resolve()):
                print(line)
            print("Next: nyx desktop, or the Nyx icon, opens it; then nyx connect, which lists the engines to connect, and nyx add <folder | owner/name>.")
        return 1 if wrong else 0
    if name == "add" and (len(rest) == 1 or len(rest) == 3 and rest[1] == "--settings"):
        kept = pathlib.Path(rest[2]).expanduser().resolve() if len(rest) == 3 else None
        there = pathlib.Path(rest[0]).expanduser()
        if there.is_dir():
            config, wrong = ops.add(home, rest[0], kept)
        elif there.exists() or there.is_symlink() or rest[0].startswith(("/", "~", "./", "../")):   # written as a path: said as what it is, not as a repository written wrong
            config, wrong = None, [f"{rest[0][:200]} is not a folder on this computer"]
        elif ops.repository(rest[0])[0] is None:
            config, wrong = None, [f"there is no folder {rest[0][:80]!r} here, and it is not a repository: write owner/name or https://host/owner/name"]
        else:   # said in full: two words with a stroke between them are a repository at the code host, also when a folder was meant
            config, wrong = ops.add_repository(home, rest[0], kept)
            print(f"  cloned from {ops.repository(rest[0])[0]} into {home.data / 'checkouts' / ops.repository(rest[0])[1]}" if config else f"  read as the repository {ops.repository(rest[0])[0]}; a folder of that name is not here")
        for line in wrong:
            print(f"  - {line}")
        if config is None:
            print("NOT USABLE; nothing was added")
            for line in way_on(home, rest[0]) if there.is_dir() and not kept else []:
                print(line)
            if not there.is_dir() and not kept and wrong[0].startswith(NO_SETTINGS):   # its clone is gone again
                print(f"Next: git clone {ops.repository(rest[0])[0]} into a folder of your own, then nyx add that folder, which names the steps from there")
            return 1
        missing = [key for key in config.get("secrets", {}) if key not in keys.held(home, config["name"])]
        print(f"added {config['name']}" + (f"\n  it names {len(missing)} key(s) this computer doesn't hold ({', '.join(missing)}): nyx connect app {config['name']}" if missing else ""))
        return 0
    if name == "backup" and len(rest) == 1:
        head = ops.backup(home, rest[0])
        print(f"copied to {rest[0]}\nnot in it: the keys, the folder {home.data / 'files'}, and {home.config / 'projects'}, the settings of the projects opened with a goal; copy those folders yourself if you need what is in them\nledger head, to keep somewhere else: {head}")
        return 0
    if name == "recover" and len(rest) in (1, 2):
        wrong = ops.recover(home, rest[0], rest[1] if len(rest) == 2 else None)
        print(f"refused: {wrong[0]}" if wrong else "brought back; enter each key again with nyx key set" + ("" if len(rest) == 2 else "\nno ledger head was given, so only the copy's own chain was checked"))
        return 4 if wrong else 0
    if name == "update" and rest == ["--migrate"]:   # how an update asks the version it moved to
        said, ok = ops.migrated(home)
        print("\n".join(said))
        return 0 if ok else 1
    if name == "update" and rest in ([], ["--moved"]):   # --moved is how site/install.sh asks for what is left once it moved this copy
        here = pathlib.Path(__file__).resolve().parent
        with contextlib.closing(Doing()) as shown:
            said, ok = ops.moved(here, home) if rest else ops.update(here, home, shown.say, shown)
        if said:
            print(said)
        for line in ops.at_login(here / "nyx.py"):
            print(line)
        return 0 if ok else 1
    if name == "uninstall" and set(rest) <= {"--purge", "--yes"} and len(set(rest)) == len(rest):
        return ops.uninstall(home, purge="--purge" in rest, yes="--yes" in rest, ask=input if sys.stdin.isatty() else None)
    if name == "connect":
        import connect
        asks = sys.stdin.isatty()
        cap = None
        if "--cap" in rest[:-1] and ((word := rest[rest.index("--cap") + 1]).isdigit() or word == UNLIMITED):
            at = rest.index("--cap")
            cap, rest = word if word == UNLIMITED else int(word), rest[:at] + rest[at + 2:]
        try:
            if not rest:
                print("\n".join(connect.state_of(home)))
                return 0
            if rest[0] == "engine" and len(rest) in (2, 3):
                print("\n".join(connect.engine(home, rest[1], rest[2] if len(rest) == 3 else None, cap, ask=input if asks else None, secret=getpass.getpass if asks else None)))
                return 0
            if rest[0] == "job" and len(rest) == 4:
                print("\n".join(connect.job(home, rest[1], rest[2], None if rest[3] == "--order" else rest[3])))
                return 0
            if rest[0] == "app" and len(rest) == 2:
                print(f"{rest[1]}:")
                missing = connect.application(home, rest[1], secret=getpass.getpass if asks else None)
                print(f"{missing} of them not connected" if missing else "all that was tried is connected")
                return 3 if missing else 0
            if rest == ["account"]:
                if not asks:
                    raise connect.Refused("it asks in a terminal; in a script: nyx connect account <application> <address>")
                return 3 if connect.guided(home, input, getpass.getpass) else 0
            if rest[0] == "account" and len(rest) == 3:
                print("\n".join(connect.account(home, rest[1], rest[2], ask=input if asks else None, secret=getpass.getpass if asks else None)))
                return 0
            if rest[0] == "watcher" and len(rest) == 2:
                print(connect.watcher(home, rest[1]))
                return 0
        except connect.Refused as error:
            print(f"not connected: {error}\nNothing was changed.")
            return 4
        except connect.Left as error:
            print(f"\n{error}")
            return 4
        except (KeyboardInterrupt, EOFError):
            print("\nleft as it was; nothing was changed")
            return 4
        return usage(name, rest)
    if name == "key" and len(rest) == 3 and rest[0] in ("set", "drop"):
        import connect
        try:
            if rest[0] == "drop":
                print("dropped" if keys.drop(home, rest[1], rest[2]) else "this computer held no such key")
                connect.noted(home, rest[1], [("key_changed", rest[2])])
                return 0
            try:
                value = getpass.getpass(f"value of {rest[2]} for {rest[1]} (not shown): ") if sys.stdin.isatty() else sys.stdin.read().rstrip("\n")   # from a file, all of it: a private key has many lines
            except (KeyboardInterrupt, EOFError):   # left at the question, and there alone: later, a key may be kept already
                print()
                value = ""
            if not value:
                print("nyx: no value was given; nothing was kept")
                return 4
            keys.put(home, rest[1], rest[2], value)
            connect.noted(home, rest[1], [("key_changed", rest[2])])
            print(f"kept {rest[2]} for {rest[1]}, encrypted for this computer and this account")
            return 0
        except (keys.Unavailable, ValueError) as error:
            print(f"nyx: {error}; nothing was kept")
            return 4
    return usage(name, rest)


CODES = {"right": 0, "wrong": 0, "done": 0, "running": 0, "stopped": 0, "rejected": 0, "let go": 0, "undone": 0, "demoted": 0, "restored": 0, "remembered": 0, "forgot": 0, "not posted": 0, "asked already": 0, "waiting": 3, "held": 3, "said yes": 3, "yours to post": 3, "refused": 4, "unknown": 5}   # what a command's result exits with


def get_git_tag():
    """The newest tag of this checkout, or `untagged` when there is none: what `nyx --version` says."""
    try:
        here = subprocess.run(["git", "-C", str(pathlib.Path(__file__).resolve().parent), "describe", "--tags", "--abbrev=0"],
                              check=True, capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "untagged"
    return here or "untagged"


def show(home, item):
    import service   # here, not at the top: it imports this module
    print(f"{item['id'][:8]}  {item['app']} · {item['job']} · {item['kind']} · {item['status']}")
    if item["reason"]:
        print(f"  {item['reason']}")
    if item["kind"] == "pull-request" and (checks := service.unrun(home, item["id"])) != "?":
        print(f"  {checks}")
    for line in service.rounds_told(item):
        print(f"  {line}")
    for line in service.instead_told(item):
        print(f"  {line}")
    if service.merge_words(item):
        print(f"  {service.merge_words(item)}")
    for line in item.get("shares_told", ()):
        print(f"  {line}")
    if "times" in item:
        print(f"  found {item['times']} time(s){', and no longer' if item['over'] else ''}")
    if "verdict" in item:
        print(f"  judged {item['verdict']['verdict']} by {item['verdict']['who']}{': ' + item['verdict']['why'] if item['verdict']['why'] else ''}")
    if "made_with" in item:
        by = item["made_with"]
        print("  made with " + (service.run.called(by["engine"], by["model"]) if by else "an engine that is not known"))
        if item["makers"][1:]:
            print("  revised with " + ", ".join(item["makers"][1:]))
    for line in service.rest_lines(item):
        print(f"  {line}")
    print("  content")
    for line in json.dumps(item["content"], indent=2, ensure_ascii=False, sort_keys=True).splitlines():
        print(f"  │ {line}")
    for line in service.as_sent(home, item):
        print(f"  {line}")
    print(f"  fingerprint {item['fingerprint'][:16]}")


QUERIES = ("inbox", "show", "search", "status", "ready", "log", "report", "lessons", "check")   # the commands that take --json


def report_asked(home, rest, run):
    """[application] [days] as `nyx report` takes them: (the application or None, the days), or None when it is not written so. One word of digits alone is the days."""
    if len(rest) > 2 or len(rest) == 2 and not rest[1].isdigit():
        return None
    days = rest[-1] if rest and rest[-1].isdigit() else "7"
    app = rest[0] if rest and (len(rest) == 2 or not rest[0].isdigit()) else None
    if len(rest) == 1 and rest[0].isdigit() and rest[0] in run.applications(home):   # an application named in digits: its name, not a number of days
        days, app = "7", rest[0]
    return (app, int(days)) if int(days) > 0 else None


def measures_asked(rest):
    """--measures [application] [--of <figure>] as `nyx report` takes them: (the application or None, the figure or ""), or None when it is not written so."""
    if rest[:1] != ["--measures"]:
        return None
    rest, figure = (rest[1:-2], rest[-1]) if rest[1:][-2:-1] == ["--of"] else (rest[1:], None)
    if figure == "" or len(rest) > 1 or any(one.startswith("--") for one in (*rest, figure or "")):
        return None
    return rest[0] if rest else None, figure or ""


def past_asked(rest):
    """<application> [kind] [number] as `nyx suggest --past` takes them: (the application, the kind or "", the number, 10 when left out), or None when it is not written so."""
    app, more = rest[0] if rest else "", rest[1:]
    number = more.pop() if more and re.fullmatch(r"[0-9]+", more[-1]) else "10"
    return (app, more[0] if more else "", int(number)) if app and len(more) <= 1 and len(number) <= 2 and 1 <= int(number) <= 50 else None


def log_asked(rest):
    """[application] [--refused] as `nyx log` takes them: (the application or None, whether only refusals), or None when it is not written so."""
    if len(rest) > 2 or rest[1:] not in ([], ["--refused"]) or len(rest) == 2 and rest[0] == "--refused":
        return None
    return (rest[0] if rest and rest[0] != "--refused" else None), "--refused" in rest


def search_asked(rest):
    """<words> [--in <application>] [--kind <kind>] as `nyx search` takes them: (the words, the application or None, the kind or ""), or None when it is not written so."""
    words, more = list(rest), {}
    while words[-2:-1] in (["--in"], ["--kind"]) and words[-2] not in more:
        value = words.pop()
        more[words.pop()] = value
    return None if any(one.startswith("--") for one in words) else (" ".join(words), more.get("--in"), more.get("--kind", ""))


def queried(home, name, rest):
    """What a query answers with --json, and the code it exits with: (found, code). Made by the function that answers `nyx api`, but for check, which that has no path for."""
    import api, run, service   # here, not at the top: they import this module
    if name not in QUERIES:
        return {"refused": f"only {', '.join(QUERIES)} take --json; nothing was done. Where it is among your own words, put the words in quotes"}, 2
    if name == "check" and len(rest) <= 1:
        found = checked(rest, home)
        return found, check_code(found)
    if name in ("inbox", "status", "ready", "lessons") and len(rest) <= 1:
        return api.answer(home, f"/{name}", {"app": rest} if rest else {}), 0
    if name == "search" and (asked := search_asked(rest)):
        words, app, kind = asked
        import search
        return search.found(home, words, app, kind), 0   # with the talk, which the interface for a program leaves out: this is the owner's own terminal
    if name == "show" and len(rest) == 1:
        found = api.answer(home, f"/items/{rest[0]}", {})
        return (found, 0) if found is not None else ({"refused": f"no single item begins with {rest[0]!r}"}, CODES["refused"])
    if name == "report" and (asked := measures_asked(rest)) and not asked[1]:   # whole: each figure in it says what it was counted from
        import measures
        return measures.found(home, asked[0]), 0
    if name == "report" and (asked := report_asked(home, rest, run)):
        app, days = asked
        return service.report(home, days, app), 0   # as many days as were asked for: the interface has a most
    if name == "log" and (asked := log_asked(rest)):
        app, refused = asked
        if unread := service.unread(home):
            print(service.left_out(unread), file=sys.stderr)   # beside the document, which stays the lines alone
        return api.answer(home, "/log", ({"refused": ["yes"]} if refused else {}) | ({"app": [app]} if app is not None else {})), 0
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        code = usage(name, rest)
    return {"refused": said.getvalue().strip()}, code


def as_json(home, name, rest):
    """A command typed with --json: one JSON document is printed and nothing else, a refusal too."""
    import api, ledger, service, state   # here, not at the top: they import this module
    try:
        found, code = queried(home, name, rest)
    except state.Busy:
        found, code = {"refused": "the record is in use on this computer; try again in a moment"}, CODES["held"]
    except (service.Unlisted, ledger.Broken) as error:
        found, code = {"refused": str(error)}, CODES["refused"]
    print(json.dumps(api.named(found), default=str), flush=True)
    return code


class Doing:
    """What a long command is doing just now: one line, written over in a terminal, and elsewhere a line for each thing it
    does and then one each half minute. `say` is for what stays to be read."""
    def __init__(self, out=None, clock=time.monotonic):
        self.out, self.clock, self.thing, self.at, self.open = out or sys.stdout, clock, None, 0, False

    def __call__(self, line):
        if self.out.isatty():
            self.out.write("\r\033[K" + line[:shutil.get_terminal_size().columns - 1])
            self.open = True
        else:
            thing = line.partition(":")[0]
            if thing == self.thing and self.clock() - self.at < 30:
                return
            self.thing, self.at = thing, self.clock()
            self.out.write(line + "\n")
        self.out.flush()

    def say(self, line):
        self.close()
        print(line, file=self.out, flush=True)

    def close(self):
        if self.open:
            self.out.write("\r\033[K")
            self.out.flush()
            self.open = False


def main(args):
    """The plain commands. Each calls one function of the service, prints once and exits with a code that says what happened."""
    import ledger, run, service, state   # here, not at the top: they import this module
    if args and args[0] in ("--version", "-V"):
        print(get_git_tag())
        return 0
    home, name, rest = run.Home.default(), args[0] if args else "", args[1:]
    if "--json" in rest:
        return as_json(home, name, [one for one in rest if one != "--json"])
    try:
        if not args and sys.stdin.isatty():
            import desktop, ops
            if desktop.screen():
                print("Nyx opens in its window. To work in this terminal instead: nyx session", flush=True)
                return command(home, "desktop", [], run, service)
            import session
            mark = ops.marked(home, "open")   # held until this program ends
            return session.run(home)
        if name in ("ui", "api", "session", "connect", "cases", "survey", "study", "suggest", "chief"):   # what works for a while without a cycle
            import ops
            mark = ops.marked(home, "open")   # held until this program ends
        return command(home, name, rest, run, service)
    except state.Busy:
        print("held: the record is in use on this computer; try again in a moment")
        return CODES["held"]
    except (service.Unlisted, ledger.Broken) as error:
        print(f"refused: {error}", flush=True)
        return CODES["refused"]


def agreed_to(engine):
    """Did the person type this engine's name, here in a terminal? What it is asked for was said before."""
    if not sys.stdin.isatty():
        print("The engine's name must be typed in a terminal.")
        return False
    sys.stdout.flush()
    try:
        return input(f"Type {engine} to go on; anything else asks nothing: ").strip() == engine
    except (KeyboardInterrupt, EOFError):
        print()
        return False


def survey_outside(home, target, engine):
    """A survey by one model outside this computer, on the person's yes, typed here and kept nowhere."""
    import service
    where, why = service.before_outside(home, target, engine)
    if why.startswith("skipped"):
        print(why)
        return 3
    if where:
        print(f"This sends parts of the project to a model outside this computer: engine {engine}, which goes to {where}.\n"
              "  Sent: the names of the project's files, and parts of the files committed to its main branch.\n"
              "  Not sent: files that are not committed.\n"
              "  A password or a key that was committed to git could be among what is sent.", flush=True)
        typed = ""
        if sys.stdin.isatty():
            try:
                typed = input(f"Type {engine} to go on; anything else sends nothing: ").strip()
            except (KeyboardInterrupt, EOFError):
                print()
        else:
            print("The engine's name must be typed in a terminal.")
        if typed != engine:
            print("Nothing was sent.")
            return 1
        said = service.survey(home, target, outside=engine, where=where)
    else:   # its own rules decide: the engine's name is not passed on, so no yes is taken for given
        said = [*service.survey(home, target), why]
    print("\n".join(said))
    return 3 if said[0].startswith("skipped") else 0


def chief_asked(home, app, rest, service):
    """nyx chief <application> ["<words>" | --again | --clear]: how its chief stands and what was said, or one asking of it, waited for."""
    import chief, sqlite3, unicodedata
    service.chosen(home, app)
    plain = lambda text: "".join(mark for mark in str(text) if mark in "\n\t" or unicodedata.category(mark)[0] != "C")   # an engine's words, with nothing a terminal would act on
    def refused(why, mend=""):
        print(f"refused: {plain(why)}" + (f"\nTo mend it: {mend}" if mend else ""))
        return CODES["refused"]
    try:
        if rest == ["--clear"]:
            chief.clear(home, app)
            print("cleared: nothing of what was said is kept")
            return 0
        if not rest:
            stands = chief.standing(home, app)
            print(f"chief of {app}: {stands['state']}" + (f", {stands['engine']}" if stands["engine"] else "") + (f", since {time.strftime('%Y-%m-%d %H:%M', time.localtime(stands['since']))}" if stands["since"] else ""))
            if stands["why"]:
                print(plain(stands["why"]) + (f"\nTo mend it: {stands['mend']}" if stands["mend"] else ""))
            turns, begun = chief.turns(home, app), {}
            if any(turn.get("proposal") for turn in turns):
                try:
                    st = home.state()
                    try:
                        begun = chief.begun(st, app, turns)
                    finally:
                        st.db.close()
                except (OSError, sqlite3.Error):   # then it is said that this can't be told
                    begun = None
            for turn in turns:
                print(f"\n{time.strftime('%Y-%m-%d %H:%M', time.localtime(turn['at']))} you asked {turn['engine']}:\n{plain(turn['words'])}")
                if turn["ended"] or stands["state"] != "answering":   # one left without an end, with nobody at work on it, is of a Nyx that died
                    print(f"\n{plain(turn['answer'])}" if turn["ended"] == "answered" else f"\n({chief.ENDED[turn['ended'] or 'died']}{': ' + plain(turn['why']) if turn['why'] else ''})")
                offered = chief.offered(turn, False if begun is None else begun.get(turn["id"]))
                if offered:
                    print(f"\n{plain(offered)}")
            return 0
        if not sys.stdin.isatty():   # so that no script starts it
            return refused("the chief is asked at the page or in a terminal")
        words, about = " ".join(rest), None
        if rest == ["--again"]:
            last = (chief.turns(home, app) or [None])[-1]
            if last is None or last["ended"] == "answered":
                return refused("nothing you asked is without an answer")
            words, about = last["words"], last["about"]
        try:
            turn = chief.begin(home, app, words, about).answer()
        except KeyboardInterrupt:
            print("\nstopped")
            return 1
    except chief.Refused as error:
        return refused(error.why, error.mend)
    if turn["ended"] == "answered":
        print(plain(turn["answer"]))
    if chief.offered(turn):
        print(f"\n{plain(chief.offered(turn))}")
    if turn["stale"]:
        print("(its remote did not answer: this is of the main branch as last fetched)")
    if turn.get("lost"):
        print(f"({plain(turn['lost'])})")
    if turn["ended"] == "answered":
        return 0
    print(chief.ENDED[turn["ended"]] + (f": {plain(turn['why'])}" if turn["why"] else "") + f"\nyour words are kept: nyx chief {app} --again")
    return 1


def command(home, name, rest, run, service):
    import ledger, state
    if name == "check" and len(rest) <= 1:
        return check(rest, home)
    if name == "compare" and rest:
        return compare(home, rest)
    if name == "study" and len(rest) == 2:
        import service
        said = service.study(home, rest[0], rest[1])
        print("\n".join(said) or "nothing to study")
        return 3 if said and all(line.startswith("skipped") for line in said) else 0
    if name == "cases" and rest:
        return grade(home, rest)
    if name == "survey" and len(rest) == 1:
        import service
        said = service.survey(home, rest[0])
        print("\n".join(said))
        return 3 if said[0].startswith("skipped") else 0
    if name == "survey" and len(rest) == 3 and rest[1] == "--outside" and rest[2]:
        return survey_outside(home, rest[0], rest[2])
    if name == "new" and len(rest) >= 2:
        import newapp
        try:
            said = newapp.made(home, rest[0], " ".join(rest[1:]), input if sys.stdin.isatty() else None)
        except (KeyboardInterrupt, EOFError):   # left at a question, or before it was in its place
            print("\nleft as it was; nothing was made")
            return CODES["refused"]
        print("\n".join(said))
        return CODES["refused"] if said[0].startswith("refused") else 0
    if name == "draft" and len(rest) == 1:
        import service
        said = service.draft(home, rest[0])
        print("\n".join(said))
        return CODES["refused"] if said[0].startswith("refused") else 0
    if name in ("run", "ask", "open", "instead", "suggest", "chief"):   # ended from outside, Nyx still stops what it started: an engine or a test is not left running on its own
        import engines, signal
        def ended(number, frame):
            for one in (signal.SIGTERM, signal.SIGHUP):   # asked once is enough: a second ask would break off the stopping. A function and not SIG_IGN, which programs started later would inherit
                signal.signal(one, lambda number, frame: None)
            try:
                engines.over()   # also what is worked on beside this thread, which would otherwise be waited for
            finally:
                raise SystemExit(128 + number)
        for number in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(number, ended)
        import desktop
        desktop.watch()   # started by the window or the loop, it ends with them
    if name == "run" and len(rest) == 2 and not rest[0].startswith("-"):   # one job, now
        import engines
        happened = run.cycle(home, engines.available(home.host(), home), only=(rest[0], rest[1]))
        for app, job, what in happened:
            print(f"{app:<16} {job:<14} {what}")
        if not any(job == rest[1] for app, job, what in happened):
            print(f"nyx: {rest[0]} has no enabled job {rest[1]!r}, or the application is skipped")
            return 4
        return 0
    if name == "run" and len(rest) == 2 and rest[0] == "--due":   # one application's due jobs, once: the loop starts one of these for each application
        import engines
        try:
            for app, job, what in run.cycle(home, engines.available(home.host(), home), due_only=True, app=rest[1]):
                print(f"{app:<16} {job:<14} {what}", flush=True)
            try:
                for line in service.studies(home, rest[1]):   # weekly at most, a job whose work people or reviews said something of since is studied
                    print(line, flush=True)
            except (state.Busy, ledger.Broken):
                raise
            except Exception as error:   # the jobs had their turn: no failed cycle, and not passed over either
                run.record(home, app=rest[1], stage="study", result="failed", reason=type(error).__name__)
                print(f"{rest[1]:<16} the study of what was called wrong failed: {type(error).__name__}", flush=True)
        except state.Busy:
            print(f"{rest[1]:<16} held: the record is in use, or another cycle is working on it; tried again in a minute", flush=True)
            return CODES["held"]
        except ledger.Incomplete:   # said by main, with the command that repairs it
            raise
        except Exception as error:   # said, and the loop tries again in a minute
            if not getattr(error, "told", False):   # it failed before it came to the application, so nobody has said it yet
                with contextlib.suppress(Exception):
                    st = home.state()
                    try:
                        run.broke(home, st, rest[1], error)
                    finally:
                        st.db.close()
            print(f"{rest[1]:<16} this cycle failed: {type(error).__name__}", flush=True)
            return 1
        return 0
    if name == "run" and len(rest) == 2 and rest[0] == "--asked":   # what a person asked, beside the due jobs: a builder can be at work for hours, and no asking waits behind it
        import engines
        try:
            for app, job, what in run.at_once(home, rest[1], engines.available(home.host(), home)):
                print(f"{app:<16} {job:<14} {what}", flush=True)
        except state.Busy:   # tried again in a minute
            return CODES["held"]
        return 0
    if name == "run" and len(rest) == 2 and rest[0] == "--places":   # beside the due jobs too: a change that is ready waits behind no builder
        try:
            for app, job, what in run.places(home, rest[1]):
                print(f"{app:<16} {job:<14} {what}", flush=True)
        except state.Busy:   # tried again in a minute
            return CODES["held"]
        return 0
    if name == "run" and rest == ["--once"]:
        import engines, monitor
        try:
            for app, address, stands, why in monitor.watch(home):
                print(f"{app:<16} {MONITOR:<14} {address}: {stands}" + (f": {why}" if why else ""), flush=True)
        except Exception as error:   # the jobs don't wait for it
            print(f"monitor: this round failed: {type(error).__name__}", flush=True)
        happened = run.cycle(home, engines.available(home.host(), home))
        for app, job, what in happened:
            print(f"{app:<16} {job:<14} {what}", flush=True)
        if not happened:
            print(NOTHING_ON if app_paths(home.config / "apps") else "nothing ran: no application is listed. nyx add <folder | owner/name>")
        return 0
    if name == "run" and not rest:   # keep running: each minute, each application's due jobs, by a program of its own
        import monitor, ops
        say = lambda line: print(line, flush=True)
        over = threading.Event()
        try:
            ops.beating(home, say, over)
            monitor.beside(home, say, over)
            return ops.loop(home, say)
        finally:   # what goes beside the loop ends with it
            over.set()
    if name == "ui" and (not rest or len(rest) == 1 and rest[0].isdigit()):
        import desktop, ui
        made = ui.server(home, int(rest[0]) if rest else 0)
        print(f"{made.opens}  (this computer only, and only the browser you open this address with; Ctrl-C ends it)", flush=True)
        if rest:
            print("A port that is the same each time is less safe: a program that holds it while Nyx is off can leave a script in your browser that reads the next address.", flush=True)
        try:
            with desktop.ended_by_signal(lambda: sys.exit(0)):
                made.serve_forever()
        except KeyboardInterrupt:
            return 0
        finally:
            made.beside.end()
    if name == "api" and (not rest or len(rest) == 1 and rest[0].isdigit()):
        import api
        made = api.server(home, int(rest[0]) if rest else 8718)
        print(f"http://127.0.0.1:{made.server_address[1]}  (this computer only, read-only; Ctrl-C ends it)\nA caller names the token kept in {api.token_file(home)}, as: Authorization: Bearer <token>", flush=True)
        try:
            made.serve_forever()
        except KeyboardInterrupt:
            return 0
    if name == "install" and not rest:
        import ops
        where, wrong = ops.command()
        if wrong:
            print(f"nyx: {wrong[0]}", file=sys.stderr)
            return 1
        import os
        on_path = str(where.parent) in os.environ.get("PATH", "").split(os.pathsep)
        print(f"nyx is now a command of this account: {where}" + ("" if on_path else f"\n{where.parent} is not on your PATH: add it, then open a new terminal"))
        return 0
    if name == "desktop" and (rest in ([], ["--no-loop"]) or rest[:1] == ["--install"] and rest[1:] in ([], ["desktop"], ["dock"], ["desktop", "dock"])):
        import desktop, ops
        if rest[:1] == ["--install"]:   # its icon in both places, or where the installer names what is still owed, there alone
            try:
                made = desktop.install()
            except desktop.Another as other:
                print(f"nyx: {other} does not start this Nyx, and is left alone; remove it first, then: nyx desktop --install", file=sys.stderr)
                return 1
            except OSError as error:
                print(f"nyx: Nyx could not be listed among this account's applications: {error}", file=sys.stderr)
                return 1
            print(f"listed among this account's applications: {made}")
            placed = {place: put() for place, put in (("desktop", lambda: desktop.on_desk(made)), ("dock", desktop.in_dock)) if place in (rest[1:] or ("desktop", "dock"))}
            for line, _ in placed.values():
                print(line)
            ops.icon_placed(True, [place for place, (_, failed) in placed.items() if failed])
            if desktop.MAC:
                print("Quitting the window's browser ends Nyx; closing its window alone does not." if any(desktop.found_browsers()) else
                      "No browser of the Chrome family is here: the page opens in the default browser, and Nyx runs until this account logs out or its program is ended: pkill -f 'nyx.py desktop'")
            return 0
        for line in ops.at_login(pathlib.Path(__file__).resolve()):
            print(line, flush=True)
        return desktop.run(home, loop=not rest)
    if name == "start" and len(rest) == 1:   # a guided start: read from Nyx's own record and the settings; no engine is started and nothing changes
        found = service.start(home, rest[0])
        survey = found["survey"]
        if survey:
            print(f"survey of {time.strftime('%Y-%m-%d', time.localtime(survey['at']))}, in full: nyx show {survey['id'][:8]}")
            for field, text in survey["lines"]:
                print(f"  {field}: {text}")
        else:
            print(f"no survey of {rest[0]} is kept; to make one: nyx survey {rest[0]}")
        if found["problem"]:
            print(f"NOT USABLE: {found['problem']}; its jobs are not known until nyx check passes")
            return 4
        if not found["groups"]:
            print(f"no job of {rest[0]} takes what you ask: a job does once it lists owner in what it reads")
            return 0
        print("jobs you can ask:")
        for group in found["groups"]:
            print(f"{group['label'] or 'no label'}:")
            for one in group["jobs"]:
                print(f"  {one['job']:<14} {one['purpose']}")
        print(f'to ask one: nyx ask {rest[0]} <job> "<words>"')
        return 0
    if name == "chief" and rest and not rest[0].startswith("-") and (len(rest) == 1 or rest[1:] in (["--again"], ["--clear"]) or not rest[1].startswith("--")):
        return chief_asked(home, rest[0], rest[1:], service)
    if name == "session" and len(rest) <= 1:   # the session in a terminal, with a name of that one application
        import session
        return session.run(home, app=rest[0]) if rest else session.run(home)
    if name == "open" and len(rest) in (1, 2) and not rest[0].startswith("-"):   # a project that is there, with its owner's goal; then its planner runs now, as `nyx ask` would have it
        import engines, opening
        if not sys.stdin.isatty():
            print("refused: what may read its code is asked in a terminal; nothing was opened")
            return CODES["refused"]
        try:
            done = opening.questions(home, rest[0], rest[1] if len(rest) == 2 else "", input)
        except opening.Left:
            print("\nleft as it was; nothing was opened")
            return CODES["refused"]
        for line in done["lines"]:
            print(f"  {line}" if done["app"] else f"refused: {line}")
        if not done["app"]:
            return CODES["refused"]
        print(f"{done['app']} is open; its settings are in {opening.place(home, done['app'])}\nThe plan is being made, which can take some minutes.", flush=True)
        for job, _ in done["asks"]:
            try:
                for app, one, what in run.cycle(home, engines.available(home.host(), home), only=(done["app"], job)):
                    print(f"{app:<16} {one:<14} {what}", flush=True)
            except state.Busy:
                print(f"kept: a cycle is at work, and {job} is next")
        print(f"Next: nyx inbox {done['app']}, or nyx desktop, where the work goes on and you see what needs you")
        return 0
    if name == "ask" and len(rest) >= 3:   # kept, and its job run now, as `nyx run <app> <job>` would; beside what is being built where Nyx is running
        import engines
        result = service.ask(home, rest[0], rest[1], " ".join(rest[2:]), service.owner(home))
        if result["result"] != "asked":
            print(f"{result['result']}: {result['reason']}")
            return CODES.get(result["result"], 4)
        beside = run.goes_beside(home, rest[0], rest[1])
        try:
            for app, job, what in run.asked_now(home, rest[0], rest[1], engines.available(home.host(), home), beside=beside):
                print(f"{app:<16} {job:<14} {what}")
        except state.Busy:   # the asking is kept, whoever is at work
            print("kept: a cycle is working on this application, and your asking is taken up next")
            return CODES["held"]
        if beside:   # the loop's own program may have done it: what came of it is read from the record
            came = next((one for one in service.asks(home, app=rest[0]) if one["id"] == result["reason"]), None)
            if came is None or came["state"] != "done":
                print("kept: your asking is taken up at the job's next run")
                return CODES["held"]
            print("\n".join(f"{item['id'][:8]}  {service.plain_line(service.title(item))}" for item in came["items"]) or "nothing was made of it")
        return 0
    if name in ("demo", "init", "add", "backup", "recover", "ledger", "update", "uninstall", "key", "connect"):
        return operate(home, name, rest)
    if name == "report" and (asked := measures_asked(rest)):
        import measures
        app, figure = asked
        found = measures.found(home, app)
        print("\n".join(measures.lines(found, figure)))
        return 0 if not figure or measures.named(found, figure) else CODES["refused"]
    if name == "report" and (asked := report_asked(home, rest, run)):
        app, days = asked
        print("\n".join(service.report_lines(home, days, app)))
        return 0
    if name == "ready" and len(rest) <= 1:
        import ready
        print("\n".join(ready.lines(ready.found(home, rest[0] if rest else None), rest[0] if rest else None, not rest or service.unlisted(run.applications(home), rest[0]))))
        return 0
    if name == "status" and len(rest) <= 1:
        now = service.status(home, rest[0] if rest else None)
        print(f"stop        {now['stop'] or 'off'}")
        for gone in filter(None, (now["not_running"], now["slept"])):
            print(service.not_running_words(gone))
        print(f"ledger      {'verified' if not now['ledger'] else 'BROKEN: ' + now['ledger'][0]}")
        print("owner       " + (now["owner"] or 'not named: put owner = "your account" in host.toml'))
        print("items       " + (" · ".join(f"{count} {state}" for state, count in now["items"].items() if count) or "none"))
        said = lambda app, about: f"{app:<16} " + ((f"STOPPED: {now['alone'][app]}. nyx resume {app}" if app in now["alone"] and not now["stop"] else " · ".join(f"{job} {mode} ({service.by_words(about['engines'][job])})" for job, mode in about["jobs"].items()) or "no job is switched on") if about["usable"] else f"NOT USABLE: {about['problems'][0]}") + (f" · DOWN: {', '.join(now['down'][app])}" if app in now["down"] else "")
        def reviewed(about):   # under an application's line: which of its jobs wait and why, and how much review changed of what each had merged
            for line in service.waits_lines(about):
                print(f"  {line}")
            for job, share in about["review"].items():
                if service.review_words(share):
                    print(f"  {job}: {service.review_words(share)}")
        if rest:
            for app, about in now["applications"].items():
                print(said(app, about))
                reviewed(about)
                for line in service.ended_lines(about):
                    print(f"  {line}")
            return 0
        listed = [one for one in service.projects(home) if one["name"] in now["applications"]]
        for state in service.STATES:   # grouped by how each stands, those that need the owner first
            mine = [one for one in listed if one["state"] == state]
            if mine:
                print(f"{state}:")
            for one in mine:
                print(said(one["name"], now["applications"][one["name"]]) + (f" · {one['waiting']} waiting" if one["waiting"] else "") + (f" · {service.on_their_own(one['queued'])}" if one["queued"] else "") + (f" · working on {one['doing']['job']}" if one["doing"] else "") + (f" · {one['room']}" if one["room"] else "")
                      + (" · last ran " + time.strftime("%b %d %H:%M", time.localtime(one["ran"])) if one["ran"] else "")
                      + "".join(f" · {line}" for line in service.ended_lines(now["applications"][one["name"]])))   # on its own line, so that the list stays one line for each
                reviewed(now["applications"][one["name"]])
        return 0
    if name == "inbox" and len(rest) <= 1:
        import suggest
        found = service.needs(home, rest[0] if rest else None)
        for yours, heading in ((True, "needs you:"), (False, "goes on by itself; nothing to answer:")):   # what is the owner's first
            mine = [item for item in found if item["need"]["yours"] == yours]
            if mine:
                print(heading)
            for item in mine:
                print(f"{item['id'][:8]}  {item['status']:<8} {item['app']} · {item['job']} · {item['kind']}   {service.asked_of(item)}")
                for line in [*suggest.lines(item["suggestion"]), *service.answer_lines(item["need"])]:
                    print(f"            {line}")
                if "hand" in item:   # what a person posts themselves: unindented, so that it can be copied as it is
                    print(f"  post it at: {item['hand']['address']}")
                    for field, words in item["hand"]["fields"]:
                        print(f"  {field}:\n{words}\n")
                if "unsure" in item:   # what may have been sent, or may still be there
                    for line in service.doubt_lines(item["unsure"]):
                        print(f"            {line}")
        if short := service.goals_short(home, rest[0] if rest else None):
            print("goals not reached yet, which need you:")
        for one in short:
            print(f"{one['id'][:8]}  {one['app']}   {service.plain_line(one['text'])[:60]}\n            nyx goal {one['id'][:8]} \"<what is still to be done>\", or nyx goal {one['id'][:8]} --leave")
        drafts = service.drafts(home, rest[0] if rest else None)
        if drafts:
            print("kept as drafts; nothing happens with them:")
        for item in drafts:
            print(f"{item['id'][:8]}  {item['status']:<8} {item['app']} · {item['job']} · {item['kind']}   {item['reason']}")
        waits = service.waits(home, rest[0] if rest else None)
        if waits:
            print("waiting for another item's change to be merged; nothing to decide:")
        for item in waits:
            print(f"{item['id'][:8]}  {'waits':<8} {item['app']} · {item['job']} · {item['kind']}   {item['waits']}")
        return 0
    if name == "case" and len(rest) == 1:   # printed for the owner to keep: Nyx never writes the cases that grade a job
        text, why = service.case(home, rest[0])
        print(text if text else f"nyx: {why}", end="" if text else "\n")
        return 0 if text else 4
    if name == "lessons" and len(rest) <= 1:
        found = service.lessons(home, rest[0] if rest else None)
        for one in found:
            print(f"{one['source'][:8]}  {one['state']:<9} {one['app']} · {one['job']} · {one['verdict']}: {one['text']}\n          on its cases: {one['tested'] or 'not tested'}" + "".join(f"\n          {words}" for words in (one["about"], one["without"], one["watched"]) if words) + f"\n          {one['reach']}\n          {one['needed']}")
        if not found:
            print("no lessons: a verdict with a reason makes one (nyx judge <id> right|wrong <why>)")
        return 0
    if name == "remember" and not rest:
        found = service.notes(home)
        for number, note in enumerate(found["notes"], 1):
            print(f"{number:>3}  {note}")
        if not found["notes"] and not found["problem"]:
            print('no notes: nyx remember "<words>" keeps one for every application on this computer')
        for line in found["told"]:
            print(line)
        return 0
    if name == "search" and (asked := search_asked(rest)):
        import search
        print("\n".join(search.lines(search.found(home, *asked))))
        return 0
    if name == "show" and len(rest) == 1:
        item = service.item(home, rest[0], shares=True)
        if item is None:
            print(f"nyx: no single item begins with {rest[0]!r}")
            return 4
        show(home, item)
        for line in service.timeline(home, item["id"]):
            print(f"  {line['stage']:<7} {line.get('result', '')} {line.get('reason', '')}")
        return 0
    if name == "suggest" and len(rest) == 2 and rest[0] == "--due":   # what the loop starts beside an application's due jobs, which don't wait for it
        import decide, hearing, outage
        try:
            for line in outage.look(home, rest[1]):   # first: what is down can't wait for the rest
                print(line, flush=True)
            for line in hearing.look(home, rest[1]):
                print(line, flush=True)
            for line in decide.look(home, rest[1]):
                print(line, flush=True)
        except state.Busy:   # tried again in a minute
            return CODES["held"]
        return 0
    if name == "suggest" and len(rest) == 2 and rest[0] == "--goals":   # a program of its own: it runs the tests and has the project read, which can take half an hour, and no merge waits behind it
        import goal
        try:
            for line in service.tested_anew(home, rest[1]):
                print(line, flush=True)
            for line in goal.look(home, rest[1]):
                print(line, flush=True)
        except state.Busy:
            return CODES["held"]
        return 0
    if name == "suggest" and rest[:1] == ["--past"]:   # how good its advice would have been, on what is answered already
        import suggest
        asked = past_asked(rest[1:])
        return usage(name, rest) if asked is None else 0 if suggest.past(home, *asked, agree=agreed_to) else 3
    if name == "suggest" and len(rest) == 1:   # advice on one item: it answers, approves and sends nothing
        import suggest
        item = service.item(home, rest[0])
        if item is None:
            print(f"nyx: no single item begins with {rest[0]!r}")
            return 4
        apps = run.applications(home)
        found = suggest.make(home, item, apps)
        print("\n".join(suggest.lines(suggest.made(home, item, apps, found))))
        return 0 if found["came"] in (suggest.SUGGESTED, suggest.UNTOLD) else 3
    if name == "log" and (asked := log_asked(rest)):
        app, refused = asked
        for line in service.log(home, refused=refused, app=app):
            print("  ".join(f"{str(line.get(key, ''))[:width]:<{width}}" for key, width in (("item", 8), ("app", 14), ("job", 12), ("stage", 6), ("kind", 12), ("result", 8), ("reason", 200))).rstrip())
        unread = service.unread(home)
        if unread:
            print(service.left_out(unread))
        return 0
    who = service.owner(home)
    later = None
    if name == "approve" and "--at" in rest[1:-1]:   # a yes that names a time: the effect is carried out by the first cycle after it
        at = rest.index("--at")
        later = service.at(rest[at + 1])
        if later is None:
            print(f"nyx: {rest[at + 1]!r} is not a time; write it as \"2031-05-17 09:30\", by this computer's clock")
            return 4
        rest = rest[:at] + rest[at + 2:]
    if name == "background" and rest in ([], ["on"], ["off"]):   # does Nyx go on when no window of it is open; the owner's to switch
        import ops
        if rest:
            said, ok = ops.stay_on(home, pathlib.Path(__file__), rest == ["on"])
            print(said if ok else f"nyx: not changed: {said}")
            return 0 if ok else 1
        now, why = ops.stays_on(home, pathlib.Path(__file__))
        print(f"it can't go on by itself here: {why}" if now == "no" else "on: Nyx goes on while you are signed in, with or without its window; to end that: nyx background off" if now == "on"
              else "off: Nyx works only while its window or `nyx run` is open; to have it go on: nyx background on")
        return 0
    if name == "goal" and len(rest) == 2:   # a goal that fell short: what is still to be done, or that it is left as it is
        import goal
        found = [one for one in service.goals_short(home) if rest[0] and one["id"].startswith(rest[0])]
        result = goal.answered(home, found[0]["id"], "" if rest[1] == "--leave" else rest[1], service.owner(home)) if len(found) == 1 else service.answer(run.REFUSED, "no one goal that waits for you has that number: nyx inbox lists them")
        print(f"{result['result']}: {result['reason']}")
        return CODES.get(result["result"], 0)
    if name == "deploy" and len(rest) in (1, 2):   # how it stands, or with a commit: put exactly that one live, on the owner's own word
        import deploy
        application = run.applications(home).get(rest[0])
        if application is None or application.config is None:
            print(f"nyx: {rest[0]} is not open here, or its settings can't be used")
            return 4
        if len(rest) == 2:
            result = deploy.carried(home, rest[0], rest[1], service.owner(home))
            print(f"{result['result']}: {result['reason']}")
            return 0 if result["result"] == deploy.LIVE else 1
        st = home.state()
        try:
            at = deploy.stands(home, st, application)
        finally:
            st.db.close()
        print(f"{rest[0]}: " + (f"live at commit {at['live']['commit'][:7]}" if at["live"] else "not known to be live") + (f", {at['address']}" if at["address"] else ""))
        if at["live"] and at["live"]["came"] == deploy.SILENT:   # the command ended well, and the address it was asked at did not answer: the record's own words name that one
            print(f"  {at['live']['why']}")
        for line in at["waiting"]:
            print(f"  not live yet: {line}")
        print(f"to put it live: nyx deploy {rest[0]} {at['commit']}" if at["command"] else f"how it goes live is not said yet: on its Launch page, or deploy = \"<command>\" under [applications.{rest[0]}] in host.toml")
        return 0
    bare = name == "merge" and "--without-checks" in rest
    if bare:   # in spite of the checks that never ran to an end, which `nyx show` names: those and no other
        rest = [word for word in rest if word != "--without-checks"]
    if name in ("approve", "merge") and len(rest) in (1, 3) and rest[1:2] in ([], ["--content"]):
        item = service.item(home, rest[0])
        if item is None:
            print(f"nyx: no single item begins with {rest[0]!r}. One id at a time: there is no \"approve all\".")
            return 4
        without = service.unrun(home, item["id"]) if bare else ""   # read before the question: a yes is to these and no others
        if bare and without != "?":
            print(f"to be merged without them: {without}")
        if len(rest) == 3:   # a script names the content it means, from `nyx show`
            fingerprint = item["fingerprint"] if item["fingerprint"].startswith(rest[2]) and len(rest[2]) >= 16 else rest[2]
        elif sys.stdin.isatty():
            show(home, item)
            try:
                fingerprint = item["fingerprint"] if input(f"{name.capitalize()} this exact {'content' if name == 'approve' else 'change'}? [y/N] ").strip().lower() == "y" else None
            except (KeyboardInterrupt, EOFError):   # left at the question: only a y is a yes
                print()
                fingerprint = None
        else:
            print("nyx: say which content you mean: --content <fingerprint from nyx show>")
            return 4
        result = {"result": "waiting", "reason": "not approved" if name == "approve" else "not merged"} if not fingerprint else service.merge(home, item["id"], fingerprint, who, without) if name == "merge" else service.approve(home, item["id"], fingerprint, who, later)
    elif name == "reject" and len(rest) == 1:
        result = service.reject(home, rest[0], who)
    elif name == "instead" and len(rest) >= 2:   # kept, and the job that made the plan asked now, as with `nyx ask`
        result = service.instead(home, rest[0], " ".join(rest[1:]), who)
        if result["result"] in ("asked", "asked already"):   # the same words again too: the job may have failed on them, or never have begun
            import engines
            print(f"{result['result']}: {result['reason']}")
            plan = service.item(home, rest[0])
            try:
                for app, job, what in run.asked_now(home, plan["app"], plan["job"], engines.available(home.host(), home)):
                    print(f"{app:<16} {job:<14} {what}")
            except state.Busy:   # the words are kept, whoever is at work
                print("kept: a cycle is working on this application, and your words are taken up next")
                return CODES["held"]
            for line in service.instead_told(service.item(home, plan["id"]))[1:]:
                print(line)
            return 0
    elif name == "again" and len(rest) == 1:
        result = service.again(home, rest[0], who)
    elif name == "posted" and len(rest) >= 3 and rest[1] == "--not":
        result = service.not_posted(home, rest[0], " ".join(rest[2:]), who)
    elif name == "posted" and len(rest) == 2 and rest[1] == "--again":   # one that was not sent waits for a yes once more
        result = service.ask_anew(home, rest[0], who)
    elif name == "posted" and len(rest) in (1, 2) and "--not" not in rest:   # what a person carried out by hand, in their own word
        result = service.posted(home, rest[0], rest[1] if len(rest) == 2 else "", who)
    elif name == "judge" and len(rest) >= 2:   # a person's word on what a job made: how its work is measured
        result = service.judge(home, rest[0], rest[1], " ".join(rest[2:]), who)
    elif name == "undo" and len(rest) == 1:
        result = service.undo(home, rest[0], who)
    elif name == "edit" and len(rest) == 3:   # one field of a waiting item; an earlier yes no longer counts
        item, value = service.item(home, rest[0]), rest[2]
        if rest[1] in ("files", "done") and not (item and service.calling(home, item)):   # a task's list of paths, or of sentences, is written as JSON; anything else typed there is taken as text
            with contextlib.suppress(ValueError):
                value = read if isinstance(read := json.loads(value), list) else value
        elif item and service.calling(home, item) and not isinstance(item["content"].get(rest[1], ""), str):   # what a tool is given keeps its type
            try:
                value = json.loads(value)
            except ValueError:
                print(f"refused: {rest[1]} is no text now, so its new value is written as JSON: 3, true or [\"a\", \"b\"]")
                return CODES["refused"]
        result = service.edit(home, rest[0], {**item["content"], rest[1]: value}, who) if item else {"result": "refused", "reason": f"no single item begins with {rest[0]!r}"}
    elif name == "demote" and len(rest) >= 3:
        result = service.demote(home, rest[0], rest[1], rest[2], " ".join(rest[3:]) or "the owner's command", who)
    elif name == "lesson" and len(rest) == 2:
        result = service.lesson(home, rest[0], rest[1], who)
    elif name == "remember":
        result = service.remember(home, " ".join(rest), who)
    elif name == "forget" and len(rest) == 1:
        result = service.forget(home, rest[0], who)
    elif name == "restore" and len(rest) == 2:
        result = service.restore(home, rest[0], rest[1], who)
    elif name in ("stop", "resume") and len(rest) <= 1:
        result = getattr(service, name)(home, who, *rest)
    else:
        return usage(name, rest)
    print(f"{result['result']}: {result['reason']}")
    return CODES.get(result["result"], 4)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
