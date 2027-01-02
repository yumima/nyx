# SPDX-License-Identifier: AGPL-3.0-only
"""The read-only interface: the service's queries as JSON over HTTP. See docs/DESIGN.md, section 6.

`nyx api` serves it, for a chief or a script that wants to know where things stand without a terminal on this
computer. It answers GET and nothing else: no command is in it, so nothing can be approved, rejected, stopped or
changed through it. It listens on this computer's own address only; a chief on another computer is brought here by
its owner, with an SSH tunnel or a private network. Every request names the token kept in Nyx's data folder, which
only this account can read: what it answers holds what the page shows, customers' words among it.

    GET /            the paths it answers
    GET /status      /inbox  /drafts  /jobs  /agents  /asks  /lessons  /commits  /records
    GET /items/<id>  one item, its ledger lines and, for a proposed pull request, its change
    GET /log?limit=50     GET /report?days=7
    GET /ready       of each application, whether it can be built, marketed and operated, and what is missing, each with its next step
    GET /measures    six measures counted from Nyx's own record, of the last 30 days ("now") and the 30 before ("before")
    GET /search?words=late+invoice     what of the record holds these words, the newest first, at most 50; kind= is one of task, change, post, report and asked. What the chief and its owner said is not searched here, as no path gives it: that is at the page and in the terminal alone
    /status, /ready, /measures, /search, /inbox, /log and /report take app=<name> and answer for that application alone; a name not listed is 404, with the names that are
    in /search, "found" is how many there are, and each of "shown" has its "kind", "id", "title", "at", how it "stands", the "line" where the words are, "by", who wrote that line where it was somebody outside, and "outside", whether the thing was made from such words;
    "gone" is how many items hold no words any more, since those are kept for "days" days alone, "unread" what could not be looked through, and "cut" what is said where only the first of the words typed are looked for; "said" is always empty here
    /status holds, for each job, its engine and whether it was named or follows from the order
    "not_running" in /status is null, or for a day after Nyx came back "since" and "until" when it had not been running though its owner had not ended it, "since" null when not known, and "why", "" when not known. "slept" is the same of a computer that slept while Nyx lived on
    /inbox holds everything that is open, what is the owner's to answer first. Each item has "need": whether it is theirs, the question, the answers offered with what each does, and where it is answered;
    and "suggestion": the answer a strong engine suggests, why, what would make it wrong, the line that gives it and Nyx's own sentences beside it, or why there is none; null for what goes on by itself
    in /inbox and /items/<id>, "rests" tells what the answer to an open pull request or a waiting plan rests on: a list of {"what": a heading, "short": the same in a few words or "", "look": whether it is a reason to look closer, "lines": plain lines}, told from Nyx's own record; [] for anything else
    in /inbox, an item whose content has "what" = "task" is a task that was set aside, since its engine got nowhere with it three times in a row: "job" is the job it was asked of, and "why" how it ended
    in /asks, "state" is waiting, working, done, "set aside" for such a task, or that its job is not there
    in /agents, /status and /report, "review" tells of a job's merged changes: how many there are ("merged"), how many could be compared ("compared"), how many of those went in as proposed ("as_proposed"),
    and the median share of the merged lines that was added at review ("added"), a number from 0 to 1; null is not known. Those that were made anew after changes were asked for ("revised") and those not compared yet ("pending") stand in none of these numbers. In /report each engine of a job has its own, in "by_engine"
    in /agents, /status and /report, "ends" tells how a job's runs and tasks ended, of the last 7 days or of the report's: "kinds", how many ended in each of seven ways (done, nothing to do, needs the owner, out of its limit, got nowhere, not ready, stopped),
    "unknown", of how many that is not known, and "last", the newest with its "end", null when not known, "at" and "reason", or null when there is none. In /status it is by job within each application, and "" is the application itself, held up by a stop or by its settings
    in /report, each engine in "by_engine" has "cost", what its merged changes cost: "askings", how many times it was given a coding task, also where nothing came of it; "timed", of how many of those the time is known, and "seconds", those together, null when it is known of none;
    "merged", how many merged pull requests there are of which the asking that first made them is kept, and "before", how many of which it is not, so that what they cost is not known, also where a revision's asking is kept. "helpers" counts the askings of other engines that went into its merged ones, such as a revision's, and "helped" the merged ones of other engines its own went into. "cost" is null for a job that is given no coding task and made no pull request
    in /measures, each figure has for both times a "state": counted, and "count" is the number, of "of" where it is a part of something, while of "unknown" more it is not known; unknown, and "why" says why it can't be told; or nothing, where there was nothing to count, and "why" says of what.
    "count" is null for the last two. "each" is the count for each of them, null where they are fewer than five, and "from" holds what it was counted from: items, askings, and ledger lines, where "line" is true and "at" is that line's own ts. "begins" is when the record begins, null where there is none
    in /report, waiting counts what of it is the owner's to answer and queued what goes on by itself
    in /inbox, an effect that may have been sent has "unsure": the question, where to look, why it is not known, its exact words, and the commands that answer it on the Nyx computer
    in /items/<id>, an open pull request has "shares" where others not yet closed change the same files: of each its "id", "ref", "status" and "paths", those both change, null where that can't be told; and "shares_told", the same in words
    /lessons takes app=<name> too, and is empty for a name no lesson is kept of; /log takes refused=yes and then holds the refusals alone
    in /lessons, each lesson has "engine", the one its job uses now, or empty; "local", whether that one runs on this computer, null when not known; "unknown", why none can be told or used now; "reviews", whether another one may do it when it reads a change; and "reach", the same in words;
    "readers", the engines that do its job where it reads a change, as things stand, never the one that made the change;
    "open", the jobs in whose changes what its job finds can leave this computer, so that an engine here is told no lesson that stays here as it reads those; "let", the engines outside this computer that the owner lets be told the application's lessons, by `lessons` in host.toml; "reaches", the engines that are told this lesson as things stand, of the one that does its job now, the one that stands behind it and the "readers"; "stays", why it goes to no engine outside this computer, whomever the owner named, or empty;
    "about", for which fault that came back a study proposed it, with the changes that had it, or empty for a person's own reason;
    "before" and "since", of how many reviewed changes its kind of fault was counted, each as [had it, of how many]: those made before it was first told, and those whose maker was told it; "unclear", how many are in neither, since they are not known to be reviewed in whole; "retire", whether that count asks the owner to take it away; and "watched", the same in words, empty for one that is not told;
    "told_at", when it was first told, 0 where that is not known;
    "learned_engine" and "learned_model", those whose work it was learned from, empty where not known; "tried", what came of its last comparison, with "tried_engine", "tried_model" and "tried_at", empty and 0 where there was none;
    "untried", whether it was neither learned from nor tried with the engine and model its job uses now, null when that can't be told; and "needed", the same in words
    in /agents, "lessons_untried" holds the first 8 letters of the ids of the lessons a job is told that are untried
"""
import http.server
import json
import os
import secrets
import urllib.parse

import measures
import ready
import search
import service

PATHS = ("/status", "/ready", "/measures", "/inbox", "/drafts", "/jobs", "/agents", "/asks", "/lessons", "/commits", "/records", "/items/<id>", "/search?words=", "/log?limit=50", "/report?days=7")
MOST = 1000   # ledger lines in one answer


def token_file(home):
    return home.data / "api.token"


def token(home):
    """The token a caller names, made the first time it is asked for and kept where only this account reads it."""
    path = token_file(home)
    try:
        return path.read_text().strip()
    except FileNotFoundError:
        home.data.mkdir(parents=True, exist_ok=True)
        made = secrets.token_urlsafe(32)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
            file.write(made + "\n")
        return made


def named(found):
    """A query's answer as JSON takes it: a record kept by application and job is named by both."""
    if isinstance(found, dict):
        return {" · ".join(key) if isinstance(key, tuple) else str(key): named(value) for key, value in found.items()}
    return [named(one) for one in found] if isinstance(found, (list, tuple)) else found


def number(query, name, default, most):
    """A count a caller asks for, held to what is allowed; anything else is the default."""
    value = query.get(name, [""])[0]
    return min(int(value), most) if value.isdigit() and int(value) > 0 else default


def answer(home, path, query):
    """What one path answers, or None when there is no such path. Queries only: nothing here starts an engine or changes the record."""
    plain = {"/status": service.status, "/inbox": service.needs, "/drafts": service.drafts, "/jobs": service.jobs, "/agents": service.agents, "/asks": service.asks,
             "/lessons": service.lessons, "/commits": service.commits, "/records": service.records}
    app = query.get("app", [None])[0]   # one application alone, where a path takes it; a name not listed raises service.Unlisted
    if path == "/":
        return {"nyx": "read-only", "paths": list(PATHS)}
    if path in ("/status", "/inbox", "/lessons"):
        return plain[path](home, app)
    if path == "/ready":
        return ready.found(home, app)
    if path == "/measures":
        return measures.found(home, app)
    if path == "/search":
        return search.found(home, query.get("words", [""])[0], app, query.get("kind", [""])[0], talk=False)
    if path in plain:
        return plain[path](home)
    if path == "/log":
        return service.log(home, refused=query.get("refused") == ["yes"], limit=number(query, "limit", 50, MOST), app=app)
    if path == "/report":
        return service.report(home, number(query, "days", 7, 366), app)
    if path.startswith("/items/") and path[len("/items/"):].isalnum():
        item = service.item(home, path[len("/items/"):], shares=True)
        return item and {"item": item, "timeline": service.timeline(home, item["id"]), "change": service.change(home, item)}
    return None


def handler(home, port):
    hosts, key = {f"127.0.0.1:{port}", f"localhost:{port}"}, token(home)

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args): pass

        def send(self, code, body):
            data = json.dumps(named(body), ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(code)
            for name, value in (("Content-Type", "application/json; charset=utf-8"), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.client_address[0] not in ("127.0.0.1", "::1") or self.headers.get("Host") not in hosts:   # this computer, asking by this address
                return self.send(403, {"refused": "this interface answers this computer only"})
            if not secrets.compare_digest(self.headers.get("Authorization", "").encode(), f"Bearer {key}".encode()):
                return self.send(401, {"refused": "name the token: Authorization: Bearer <token>"})
            url = urllib.parse.urlsplit(self.path)
            try:
                found = answer(home, url.path, urllib.parse.parse_qs(url.query))
            except service.Unlisted as error:   # said with the names that are listed, never answered as an application with nothing in it
                return self.send(404, {"refused": str(error)})
            except service.ledger.Broken as error:   # the record can't be read, and nothing is answered as if it held nothing
                return self.send(500, {"refused": str(error)})
            self.send(404, {"refused": "no such path", "paths": list(PATHS)}) if found is None else self.send(200, found)

        def refuse(self):
            self.send(405, {"refused": "this interface only reads: a yes, a no and every other command are given on the Nyx computer"})
        do_POST = do_PUT = do_PATCH = do_DELETE = refuse
    return Handler


def server(home, port=8718):
    """The interface's server, bound to this computer only. `port` 0 picks a free one."""
    made = http.server.ThreadingHTTPServer(("127.0.0.1", port), http.server.BaseHTTPRequestHandler)
    made.RequestHandlerClass = handler(home, made.server_address[1])
    return made
