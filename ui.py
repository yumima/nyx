# SPDX-License-Identifier: AGPL-3.0-only
"""The admin page: `nyx ui`. See docs/DESIGN.md, section 6.

One page, served only to this computer, over the same service the commands use. It shows what waits, one item
in full with its exact content, and how Nyx got there. It can approve, reject, stop and demote. It can't resume
or restore: those are the terminal's. No script runs in it, and everything a job or a stranger wrote is shown
as text.
"""
import html
import http.server
import json
import secrets
import threading
import time
import urllib.parse

import engines
import run
import service
import state

STYLE = """
:root { color-scheme: light dark; --line: color-mix(in srgb, currentColor 15%, transparent); --soft: color-mix(in srgb, currentColor 60%, transparent); }
* { box-sizing: border-box; }
body { margin: 0; font: 15px/1.5 system-ui, sans-serif; }
header { display: flex; gap: 1rem; align-items: center; padding: .75rem 1.25rem; border-bottom: 1px solid var(--line); }
header b { font-size: 1.05rem; } header span { color: var(--soft); } header form { margin-left: auto; }
.stopped { color: #b3261e; font-weight: 600; }
main { display: grid; grid-template-columns: minmax(18rem, 26rem) 1fr; min-height: calc(100vh - 3.4rem); }
nav { border-right: 1px solid var(--line); padding: .5rem; }
nav a { display: block; padding: .55rem .75rem; border-radius: .5rem; color: inherit; text-decoration: none; }
nav a:hover, nav a.on { background: var(--line); }
.job { margin: 0; padding: .4rem .75rem; } nav small, .meta, h2 small { color: var(--soft); } nav h3 { margin: 1rem .75rem .25rem; font-size: .75rem; text-transform: uppercase; letter-spacing: .05em; color: var(--soft); }
article { padding: 1.25rem 1.75rem; max-width: 52rem; }
h2 { margin: 0 0 .25rem; font-size: 1.15rem; }
pre { padding: .9rem 1rem; border: 1px solid var(--line); border-radius: .5rem; white-space: pre-wrap; overflow-wrap: anywhere; font: 13px/1.5 ui-monospace, monospace; }
table { border-collapse: collapse; width: 100%; font-size: .9rem; } td { padding: .25rem .75rem .25rem 0; vertical-align: top; border-top: 1px solid var(--line); }
form { display: inline; } button { font: inherit; padding: .45rem 1rem; border-radius: .5rem; border: 1px solid var(--line); background: none; color: inherit; cursor: pointer; }
button.small { padding: .1rem .6rem; font-size: .8rem; margin-top: .2rem; } button.yes { background: #1a6b3c; border-color: #1a6b3c; color: #fff; } button.halt { border-color: #b3261e; color: #b3261e; }
.said { padding: .6rem 1rem; border-radius: .5rem; background: var(--line); margin-bottom: 1rem; }
@media (max-width: 720px) { main { grid-template-columns: 1fr; } nav { border-right: 0; border-bottom: 1px solid var(--line); } }
"""

e = html.escape


def button(action, token, label, css="", **fields):
    hidden = "".join(f'<input type="hidden" name="{e(name)}" value="{e(str(value))}">' for name, value in {"token": token, **fields}.items())
    return f'<form method="post" action="/{action}">{hidden}<button class="{css}">{e(label)}</button></form>'


def page(home, token, chosen="", said=""):
    now, waiting, drafts = service.status(home), service.inbox(home), service.drafts(home)
    item = service.item(home, chosen) if chosen else (waiting[0] if waiting else None)
    def link(one):
        text = service.title(one)
        return (f'<a class="{"on" if item and one["id"] == item["id"] else ""}" href="/?item={e(one["id"])}">{e(text[:70]) or e(one["kind"])}'
                f'<br><small>{e(one["status"])} · {e(one["app"])} · {e(one["job"])} · {e(one["kind"])}</small></a>')
    def job(one):
        when = time.strftime("%b %d %H:%M", time.localtime(one["ran"])) if one["ran"] else "not yet run"
        return (f'<p class="job"><b>{e(one["app"])} · {e(one["job"])}</b> <small>{e(one["mode"])} · {e(one["schedule"])}</small><br>'
                f'<small>{e(when)}{"" if one["ok"] else " · failed"} · {e(one["last"]) or "nothing recorded"}</small><br>'
                f'{button("run", token, "Run now", "small", app=one["app"], job=one["job"])}</p>')
    standing = f'<span class="stopped">Stopped: {e(now["stop"])}. Resume from the terminal: nyx resume</span>' if now["stop"] else "<span>running</span>"
    ledger = "" if not now["ledger"] else f'<span class="stopped">Ledger broken: {e(now["ledger"][0])}</span>'
    body = '<p class="meta">Nothing waits for you.</p>'
    if item:
        lines = "".join(f"<tr><td>{e(str(line.get('stage', '')))}</td><td>{e(str(line.get('result', '')))}</td><td>{e(str(line.get('reason', '')))}</td></tr>"
                        for line in service.timeline(home, item["id"]))
        acts = (button("approve", token, "Approve this exact content", "yes", id=item["id"], fingerprint=item["fingerprint"]) + " "
                + button("reject", token, "Reject", id=item["id"])) if item["status"] in service.OPEN else ""
        acts += " " + button("demote", token, f"Put {item['job']} in shadow", app=item["app"], job=item["job"])
        body = (f'<h2>{e(item["kind"])} <small>{e(item["app"])} · {e(item["job"])} · {e(item["status"])}</small></h2><p class="meta">{e(item["reason"])}</p>'
                f'<pre>{e(json.dumps(item["content"], indent=2, ensure_ascii=False, sort_keys=True))}</pre><p>{acts}</p>'
                f'<p class="meta">fingerprint {e(item["fingerprint"][:16])} · a yes is for this content only</p><table>{lines}</table>')
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Nyx</title>'
            '<link rel="stylesheet" href="/style.css">'
            f'<header><b>Nyx</b>{standing}{ledger}<span>{len(waiting)} waiting</span>{"" if now["stop"] else button("stop", token, "Stop everything", "halt")}</header>'
            f'<main><nav>{"".join(link(one) for one in waiting) or "<h3>Inbox is empty</h3>"}'
            f'{"<h3>Drafts: nothing happens with these</h3>" + "".join(link(one) for one in drafts) if drafts else ""}'
            f'<h3>Jobs</h3>{"".join(job(one) for one in service.jobs(home)) or "<p class=meta>No application is usable yet.</p>"}</nav>'
            f'<article>{f"<div class=said>{e(said)}</div>" if said else ""}{body}</article></main></html>')


def handler(home, token, port):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args): pass

        def send(self, code, body, kind="text/html; charset=utf-8", location=None):
            data = body.encode("utf-8")
            self.send_response(code)
            for name, value in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"), ("X-Frame-Options", "DENY"),
                                ("Content-Security-Policy", "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'"), ("Referrer-Policy", "no-referrer")):
                self.send_header(name, value)
            if location:
                self.send_header("Location", location)
            self.end_headers()
            self.wfile.write(data)

        def local(self):
            """Only this computer, asking for this page by its own address: another site's script can't reach it under another name."""
            return self.client_address[0] in ("127.0.0.1", "::1") and self.headers.get("Host") in hosts

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            if not self.local():
                return self.send(403, "refused")
            if url.path == "/style.css":
                return self.send(200, STYLE, "text/css; charset=utf-8")
            if url.path != "/":
                return self.send(404, "not found")
            query = urllib.parse.parse_qs(url.query)
            self.send(200, page(home, token, query.get("item", [""])[0], query.get("said", [""])[0][:300]))

        def do_POST(self):
            try:
                form = {name: values[0] for name, values in urllib.parse.parse_qs(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 65536)).decode("utf-8")).items()}
            except ValueError:
                form = {}
            if not self.local() or not secrets.compare_digest(form.get("token", ""), token):
                return self.send(403, "refused")
            who, id = service.owner(home), form.get("id", "")
            try:
                self.carry_out(who, id, form)
            except state.Busy:
                self.send(303, "", location="/?" + urllib.parse.urlencode({"item": id, "said": "held: a cycle is running on this computer; try again when it has finished"}))

        def carry_out(self, who, id, form):
            if self.path == "/approve":
                result = service.approve(home, id, form.get("fingerprint", ""), who)
            elif self.path == "/reject":
                result = service.reject(home, id, who)
            elif self.path == "/stop":
                result = service.stop(home, who)
            elif self.path == "/run":   # the same as `nyx run <app> <job>`, started here and left to finish on its own
                only = (form.get("app", ""), form.get("job", ""))
                if not any((one["app"], one["job"]) == only for one in service.jobs(home)):
                    result = {"result": "refused", "reason": "no such enabled job"}
                else:
                    with state.lock(home.data):   # Busy here means a cycle is running, and the page says so
                        pass
                    def later():
                        try:
                            run.cycle(home, engines.available(home.host()), only=only)
                        except Exception as error:   # said where the owner looks, not lost with the thread
                            run.record(home, app=only[0], job=only[1], stage="decide", result="skipped", reason=f"asked for from the page: {type(error).__name__}")
                    threading.Thread(target=later, daemon=True).start()
                    result = {"result": "started", "reason": f"{only[1]} of {only[0]}; reload this page to see what it made"}
            elif self.path == "/demote":
                result = service.demote(home, form.get("app", ""), form.get("job", ""), "shadow", "from the admin page", who)
            else:
                return self.send(404, "not found")   # resume and restore are not here: they are the terminal's
            self.send(303, "", location="/?" + urllib.parse.urlencode({"item": id, "said": f"{result['result']}: {result['reason']}"}))
    return Handler


def server(home, port=8717):
    """The page's server, bound to this computer only. `port` 0 picks a free one."""
    made = http.server.ThreadingHTTPServer(("127.0.0.1", port), http.server.BaseHTTPRequestHandler)
    made.RequestHandlerClass = handler(home, secrets.token_urlsafe(32), made.server_address[1])
    return made
