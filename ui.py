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
:root { color-scheme: light dark; --tint: #007aff; --band: #f5f5f7; --card: #fff; --pill: #e9e9ee; --wire: #b9b9c0; --line: color-mix(in srgb, currentColor 15%, transparent); --soft: color-mix(in srgb, currentColor 60%, transparent); }
@media (prefers-color-scheme: dark) { :root { --tint: #0a84ff; --band: #101012; --card: #1c1c1e; --pill: #2c2c2e; --wire: #5a5a60; } }
* { box-sizing: border-box; }
body { margin: 0; font: 15px/1.5 -apple-system, BlinkMacSystemFont, system-ui, sans-serif; -webkit-font-smoothing: antialiased; }
header { display: flex; gap: 1rem; align-items: center; padding: .75rem 1.25rem; border-bottom: 1px solid var(--line); }
header b { font-size: 1.05rem; } header span { color: var(--soft); } header form { margin-left: auto; }
.stopped { color: #b3261e; font-weight: 600; }
main { display: grid; grid-template-columns: minmax(18rem, 26rem) 1fr; min-height: calc(100vh - 3.4rem); }
nav { border-right: 1px solid var(--line); padding: .5rem; }
nav a { display: block; padding: .55rem .75rem; border-radius: .5rem; color: inherit; text-decoration: none; }
nav a:hover, nav a.on { background: var(--line); }
.job { margin: 0; padding: .4rem .75rem; } .job form { float: right; } nav small, .meta, dt { color: var(--soft); } nav h3, article h3 { margin: 1rem .75rem .25rem; font-size: .75rem; text-transform: uppercase; letter-spacing: .05em; color: var(--soft); }
article { padding: 1.25rem 1.75rem; max-width: 52rem; }
h2 { margin: 0 0 .25rem; font-size: 1.15rem; }
pre { padding: .9rem 1rem; border: 1px solid var(--line); border-radius: .5rem; white-space: pre-wrap; overflow-wrap: anywhere; font: 13px/1.5 ui-monospace, monospace; }
article h3 { margin: 1.5rem 0 .4rem; } dl { margin: 1rem 0; } dt { font-size: .8rem; margin-top: .7rem; } dd { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.change { overflow-x: auto; white-space: pre; } .add { color: #1a6b3c; } .cut { color: #b3261e; } td { white-space: nowrap; } td:last-child { white-space: normal; }
table { border-collapse: collapse; width: 100%; font-size: .9rem; } td { padding: .25rem .75rem .25rem 0; vertical-align: top; border-top: 1px solid var(--line); }
form { display: inline; } button { font: inherit; padding: .45rem 1rem; border-radius: .5rem; border: 1px solid var(--line); background: none; color: inherit; cursor: pointer; }
button.small { padding: .1rem .6rem; font-size: .8rem; margin-top: .2rem; } button.yes { background: #1a6b3c; border-color: #1a6b3c; color: #fff; } button.halt { border-color: #b3261e; color: #b3261e; }
.said { padding: .6rem 1rem; border-radius: .5rem; background: var(--line); margin-bottom: 1rem; }
.flows { display: flex; gap: 2.5rem; padding: 1rem 1.25rem 1.25rem; border-bottom: 1px solid var(--line); overflow-x: auto; align-items: flex-start; background: var(--band); }
.flow { flex: none; } .flow.off { max-width: 15rem; } .flow h3 { margin: 0 0 .25rem; font-size: .8rem; font-weight: 600; color: var(--soft); } .flow p { margin: .2rem 0; font-size: .85rem; } .flow svg { display: block; }
.card { fill: var(--card); stroke: var(--line); stroke-width: 1; filter: drop-shadow(0 1px 2px rgb(0 0 0 / .08)) drop-shadow(0 4px 12px rgb(0 0 0 / .06)); }
.card.reading, .card.target { fill: var(--pill); filter: none; stroke: none; }
.edge { fill: none; stroke: var(--wire); stroke-width: 1.5; stroke-linecap: round; } .edge.live { stroke: var(--tint); stroke-width: 2; } .tip { fill: var(--wire); } .tip-live { fill: var(--tint); }
.in { padding: .55rem .8rem; font-size: .8rem; line-height: 1.3; height: 100%; overflow: hidden; color: CanvasText; } .in b { font-size: .92rem; font-weight: 600; margin-right: .4rem; } .in small, .when { color: var(--soft); }
a.box { cursor: pointer; } a.box:hover .card, a.box.on .card { stroke: var(--tint); stroke-width: 1.5; } a.box .in { pointer-events: none; } a.box .in form { pointer-events: auto; }
pre.words { white-space: pre-wrap; font: inherit; font-size: .9rem; padding: .8rem 1rem; border-radius: .6rem; background: var(--pill); max-width: 50rem; }
.in p { margin: .3rem 0 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .in form { float: right; }
.in.reading, .in.target { display: flex; flex-direction: column; justify-content: center; padding: 0 1rem; } .in.reading b, .in.target b { font-size: .82rem; } .in.reading small, .in.target small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: .72rem; }
.dot { display: inline-block; width: .55rem; height: .55rem; border-radius: 50%; margin-right: .4rem; background: #8e8e93; } .dot.fine { background: #34c759; } .dot.wrong { background: #ff3b30; }
.tags { display: flex; gap: .3rem; align-items: center; } .tag { padding: .05rem .5rem; border-radius: 1rem; background: var(--pill); font-size: .72rem; } .tag.open { background: #ff9f0a; color: #fff; } .tag.right { background: color-mix(in srgb, #30a46c 18%, transparent); color: #1a6b3c; } .tag.wrong { background: color-mix(in srgb, #e5484d 16%, transparent); color: #b3261e; }
.judge { display: flex; gap: .4rem; align-items: center; margin-top: .6rem; } .judge input[type=text] { font: inherit; flex: 1; max-width: 26rem; padding: .4rem .6rem; border: 1px solid var(--line); border-radius: .5rem; background: none; color: inherit; } .when { margin-left: auto; font-size: .72rem; }
button.run { padding: .1rem .7rem; font-size: .75rem; font-weight: 600; border: 0; border-radius: 1rem; background: color-mix(in srgb, var(--tint) 14%, transparent); color: var(--tint); }
@media (max-width: 720px) { main { grid-template-columns: 1fr; } nav { border-right: 0; border-bottom: 1px solid var(--line); } }
"""

e = html.escape


def button(action, token, label, css="", **fields):
    hidden = "".join(f'<input type="hidden" name="{e(name)}" value="{e(str(value))}">' for name, value in {"token": token, **fields}.items())
    return f'<form method="post" action="/{action}">{hidden}<button class="{css}">{e(label)}</button></form>'


def moment(at, short=False):
    """A time as the page shows it; in short, only the hour when it was today."""
    today = short and at and time.localtime(at)[:3] == time.localtime()[:3]
    return time.strftime("%H:%M" if today else "%b %d" if short else "%b %d %H:%M", time.localtime(at)) if at else ""


def fields(content):
    """An item's content, one field under another, each value as plain text."""
    def text(value):
        return value if isinstance(value, str) else "\n".join(map(str, value)) if isinstance(value, list) and all(isinstance(one, (str, int)) for one in value) else json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True)
    return "<dl>" + "".join(f"<dt>{e(str(name))}</dt><dd>{e(text(value))}</dd>" for name, value in sorted(content.items())) + "</dl>"


def changed(text):
    """A change as git shows it, its added and removed lines marked."""
    kind = lambda line: "add" if line.startswith("+") and not line.startswith("+++") else "cut" if line.startswith("-") and not line.startswith("---") else ""
    return '<pre class="change">' + "".join(f'<span class="{kind(line)}">{e(line)}</span>\n' for line in text.splitlines()) + "</pre>"


WIDE, HIGH, PILL, LOW, ACROSS, DOWN, LANE, EDGE = 240, 92, 208, 44, 76, 18, 14, 14   # a job's card, a smaller pill, the room between, a passing line's lane


def drawn(one, token, chosen=""):
    """One application's jobs as a picture: what they read on the left, what they make on the right, each job a card
    with its state. Laid out in columns; a line that passes a column gets a lane of its own there, so no line runs
    under a card. Drawn as SVG with no script; a card holds plain text and one button."""
    if "problem" in one:
        return f'<section class="flow off"><h3>{e(one["app"])}</h3><p><span class="dot wrong"></span>skipped</p><p class="meta">{e(one["problem"])}</p></section>'
    if not one["nodes"]:
        return f'<section class="flow off"><h3>{e(one["app"])}</h3><p class="meta">No job is enabled.</p></section>'
    nodes = {node["id"]: node for node in one["nodes"]}
    columns, chains = {}, []
    for node in one["nodes"]:
        columns.setdefault(node["column"], []).append(node["id"])
    for number, (a, b) in enumerate(one["edges"]):   # a line across several columns passes each one in between through a lane
        between = [f"lane/{number}/{column}" for column in range(nodes[a]["column"] + 1, nodes[b]["column"])]
        for lane in between:
            columns.setdefault(int(lane.rsplit("/", 1)[1]), []).append(lane)
        chains.append([a, *between, b])
    before, after = {}, {}
    for chain in chains:
        for a, b in zip(chain, chain[1:]):
            after.setdefault(a, []).append(b); before.setdefault(b, []).append(a)
    def settle(order, others, toward):   # each slot moves toward the middle of what it is joined to, so fewer lines cross
        rank = {slot: place for place, slot in enumerate(others)}
        middle = lambda slot: (lambda joined: sum(joined) / len(joined) if joined else len(others) / 2)([rank[other] for other in toward.get(slot, []) if other in rank])
        return sorted(order, key=lambda slot: (middle(slot), order.index(slot)))
    across = sorted(columns)
    for sweep in range(3):
        for here, there in zip(across[1:], across):
            columns[here] = settle(columns[here], columns[there], before)
        for here, there in zip(reversed(across[:-1]), reversed(across[1:])):
            columns[here] = settle(columns[here], columns[there], after)
    tall = lambda slot: LANE if slot.startswith("lane/") else HIGH if nodes[slot]["kind"] == "job" else LOW
    height = max(sum(tall(slot) + DOWN for slot in column) for column in columns.values()) + DOWN + 2 * EDGE
    place = {}
    for column, slots in columns.items():
        y = (height - sum(tall(slot) + DOWN for slot in slots) + DOWN) / 2
        for slot in slots:
            left = EDGE + column * (WIDE + ACROSS)
            wide = WIDE if slot.startswith("lane/") or nodes[slot]["kind"] == "job" else PILL
            place[slot] = (left + (WIDE - PILL if slot in nodes and nodes[slot]["kind"] == "reading" else 0), y, wide, tall(slot))
            y += tall(slot) + DOWN
    first = across[0]   # a picture with nothing to read starts at its jobs
    place = {slot: (x - first * (WIDE + ACROSS), y, w, h) for slot, (x, y, w, h) in place.items()}
    width = (across[-1] - first + 1) * (WIDE + ACROSS) - ACROSS + 2 * EDGE
    def line(chain):
        x, y, w, h = place[chain[0]]
        at = (x + w, y + h / 2)
        path = f"M{at[0]:.0f},{at[1]:.0f}"
        for slot in chain[1:]:
            x, y, w, h = place[slot]
            to = (x - (0 if slot.startswith("lane/") else 4), y + h / 2)
            bend = (to[0] - at[0]) / 2
            path += f" C{at[0] + bend:.0f},{at[1]:.0f} {to[0] - bend:.0f},{to[1]:.0f} {to[0]:.0f},{to[1]:.0f}"
            if slot.startswith("lane/"):
                path += f" L{x + w:.0f},{to[1]:.0f}"
            at = (x + w, y + h / 2)
        live = nodes[chain[0]]["kind"] == "job" and nodes[chain[-1]]["kind"] == "job"
        return f'<path class="edge{" live" if live else ""}" marker-end="url(#tip{"-live" if live else ""})" d="{path}"/>'
    def card(node):
        x, y, w, h = place[node["id"]]
        if node["kind"] != "job":
            inside = f'<b>{e(node["name"])}</b><small>{e(node["note"])}</small>'
        else:
            state, word = (("wrong", node["problem"] or "failed") if node["problem"] or not node["ok"] else ("idle", "not yet run") if not node["ran"] else ("fine", node["last"] or "ran"))
            waiting = f'<span class="tag open">{node["open"]} open</span>' if node["open"] else ""
            waiting += "".join(f'<span class="tag {name}">{node[name]} {name}</span>' for name in ("right", "wrong") if node[name])   # its record, by people's word
            inside = (f'{button("run", token, "Run", "run", app=one["app"], job=node["name"])}<b>{e(node["name"])}</b><small>{e(node["mode"])} · {e(node["schedule"]).replace("_", " ")}</small>'
                      f'<p><span class="dot {state}"></span>{e(word[:60])}</p>'
                      f'<p class="tags"><span class="tag">{e(node["engine"] or "no engine")}</span>{waiting}'
                      f'<span class="when">{e(moment(node["ran"], short=True))}</span></p>')
        where = "/?" + urllib.parse.urlencode({"app": one["app"], "box": node["id"]})   # a click on a box shows it in full, below
        mark = " on" if chosen == one["app"] + "/" + node["id"] else ""
        return (f'<a class="box{mark}" href="{e(where)}"><title>{e(node["name"])}: details</title>'
                f'<rect class="card {node["kind"]}" x="{x:.0f}" y="{y:.0f}" width="{w}" height="{h}" rx="{14 if node["kind"] == "job" else h / 2:.0f}"/>'
                f'<foreignObject x="{x:.0f}" y="{y:.0f}" width="{w}" height="{h}"><div class="in {node["kind"]}">{inside}</div></foreignObject></a>')
    tip = lambda name: f'<marker id="{name}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path class="{name}" d="M1,1 L9,5 L1,9 z"/></marker>'
    return (f'<section class="flow"><h3>{e(one["app"])}</h3><svg viewBox="0 0 {width} {height:.0f}" width="{width}" height="{height:.0f}" role="img" aria-label="the jobs of {e(one["app"])}">'
            f'<defs>{tip("tip")}{tip("tip-live")}</defs>{"".join(line(chain) for chain in chains)}{"".join(card(node) for node in one["nodes"])}</svg></section>')


def boxed(box):
    """One box of the picture in full, as the page's main part."""
    def word(one):
        verdict = one.get("verdict")
        return f'<span class="tag {e(verdict["verdict"])}">{e(verdict["verdict"])}</span> {e(verdict["why"])}<br>' if verdict else ""
    listed = "".join(f'<a href="/?item={e(one["id"])}">{e(service.title(one)[:90]) or e(one["kind"])}<br><small>{word(one)}{e(one["status"])} · {e(one["kind"])} · {e(moment(one["changed"]))}</small></a>' for one in box["items"])
    items = f'<h3>What it made, the judged first</h3><nav class="list">{listed}</nav>' if listed else '<h3>Lately</h3><p class="meta">Nothing yet.</p>'
    if box["kind"] != "job":
        ends = "read by" if box["kind"] == "reading" else "made by"
        return (f'<h2>{e(box["name"])}</h2><p class="meta">{e(box["app"])} · {e(box["note"])}</p>'
                + (f'<dl><dt>{ends}</dt><dd>{e(", ".join(box["jobs"]))}</dd></dl>' if box["jobs"] else "") + (items if box["kind"] != "reading" else ""))
    state = box["problem"] or ("failed" if not box["ok"] else box["last"] or "ran" if box["ran"] else "not yet run")
    lines = "".join(f"<tr><td>{e(moment(line.get('ts')))}</td><td>{e(str(line.get('stage', '')))}</td><td>{e(str(line.get('kind', '')))}</td><td>{e(str(line.get('result', '') or line.get('by', '')))}</td>"
                    f"<td>{e(str(line.get('reason', '')) if line.get('reason') != line.get('result') else '')}</td></tr>" for line in reversed(box["lines"]))
    return (f'<h2>{e(box["name"])}</h2><p class="meta">job · {e(box["app"])} · <b>{e(box["mode"])}</b> · {e(box["schedule"]).replace("_", " ")} · last ran {e(moment(box["ran"]) or "never")}</p><p>{e(box["purpose"])}</p>'
            f'<dl><dt>now</dt><dd>{e(state)}</dd><dt>engine</dt><dd>{e(box["engine"] or "none: " + box["problem"])}</dd><dt>reads</dt><dd>{e(", ".join(box["reads"]))}</dd>'
            f'<dt>makes</dt><dd>{e(", ".join(box["makes"]))}</dd><dt>record</dt><dd>{e(service.said(box["record"]))}{", " + str(box["record"]["open"]) + " open" if box["record"].get("open") else ""}</dd></dl>'
            f'{items}<h3>What it last did</h3>{"<table>" + lines + "</table>" if lines else "<p class=meta>Nothing recorded yet.</p>"}'
            f'<h3>Its instructions, from the main branch</h3><pre class="words">{e(box["instructions"]) or "none"}</pre>')


def page(home, token, chosen="", said="", box=("", "")):
    now, inbox, drafts = service.status(home), service.inbox(home), service.drafts(home)
    waiting, held = [one for one in inbox if one["status"] != "held"], [one for one in inbox if one["status"] == "held"]
    opened = service.detail(home, *box) if all(box) else None
    lit = f"{box[0]}/{box[1]}" if opened else ""   # the box that is shown in full
    item = service.item(home, chosen) if chosen else (inbox[0] if inbox and not opened else None)
    def link(one):
        text = service.title(one)
        return (f'<a class="{"on" if item and one["id"] == item["id"] else ""}" href="/?item={e(one["id"])}">{e(text[:70]) or e(one["kind"])}'
                f'<br><small>{e(one["status"])} · {e(one["app"])} · {e(one["job"])} · {e(one["kind"])}</small></a>')
    def group(name, items, empty=""):
        return f"<h3>{e(name)}</h3>" + "".join(link(one) for one in items) if items else f"<h3>{e(empty)}</h3>" if empty else ""
    engines_shown = "".join(f'<div class="job"><b>{e(one["name"])}</b> <small>{e(one["kind"])} · {e(one["runs"])} · {"ready" if one["ready"] else "<span class=stopped>can not be started</span>"}</small></div>'
                            for one in service.engines_set(home))
    standing = f'<span class="stopped">Stopped: {e(now["stop"])}. Resume from the terminal: nyx resume</span>' if now["stop"] else "<span>running</span>"
    ledger = "" if not now["ledger"] else f'<span class="stopped">Ledger broken: {e(now["ledger"][0])}</span>'
    body = boxed(opened) if opened else '<p class="meta">Nothing waits for you.</p>'
    if item:
        lines = "".join(f"<tr><td>{e(moment(line.get('ts')))}</td><td>{e(str(line.get('stage', '')))}</td><td>{e(str(line.get('result', '') or line.get('by', '')))}</td>"
                        f"<td>{e(str(line.get('reason', '')) if line.get('reason') != line.get('result') else '')}</td></tr>" for line in service.timeline(home, item["id"]))
        acts = button("reject", token, "Reject", id=item["id"]) if item["status"] in service.OPEN else ""
        if item["status"] == "held":
            acts = "<small>Held: a yes changes nothing now.</small> " + acts
        elif acts:
            acts = button("approve", token, "Approve this exact content", "yes", id=item["id"], fingerprint=item["fingerprint"]) + " " + acts
        if item["status"] in (*service.OPEN, "draft"):
            acts += " " + button("demote", token, f"Put {item['job']} in shadow", app=item["app"], job=item["job"])
        judged = item.get("verdict")
        verdict = (f'<form class="judge" method="post" action="/judge"><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="id" value="{e(item["id"])}">'
                   f'<small>{e("Judged " + judged["verdict"] + " by " + judged["who"] + (": " + judged["why"] if judged["why"] else "") + ". Say again:") if judged else "Was this right?"}</small>'
                   '<input type="text" name="why" maxlength="300" placeholder="why, in a line" aria-label="why">'
                   '<label><input type="radio" name="verdict" value="right" required> right</label> <label><input type="radio" name="verdict" value="wrong" required> wrong</label>'
                   '<button class="small">Judge</button></form>') if item["kind"] != "report" else ""
        change = service.change(home, item)
        where = f'<p><a href="{e(item["ref"])}" rel="noreferrer noopener">{e(item["ref"])}</a></p>' if str(item["ref"] or "").startswith("https://") else ""
        seen = f" · found {item['times']} time(s){', and no longer' if item['over'] else ''}" if "times" in item else ""
        body = (f'<h2>{e(service.title(item)[:120] or item["kind"])}</h2><p class="meta">{e(item["kind"])} · {e(item["app"])} · {e(item["job"])} · <b>{e(item["status"])}</b> · {e(moment(item["made"]))}'
                f'{seen}</p><p>{e(item["reason"])}</p>{where}'
                f'{fields(item["content"])}{"<h3>The change</h3>" + changed(change) if change else ""}<p>{acts}</p>{verdict}'
                f'<p class="meta">fingerprint {e(item["fingerprint"][:16])} · a yes is for this content only</p><h3>How Nyx got here</h3><table>{lines}</table>')
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Nyx</title>'
            '<link rel="stylesheet" href="/style.css">'
            f'<header><b>Nyx</b>{standing}{ledger}<span>{len(waiting)} for your yes · {len(held)} held</span>{"" if now["stop"] else button("stop", token, "Stop everything", "halt")}</header>'
            f'<div class="flows">{"".join(drawn(one, token, lit) for one in sorted(service.graph(home), key=lambda one: "problem" in one)) or "<p class=meta>No application is set up yet.</p>"}</div>'
            f'<main><nav>{group("Waits for your yes", waiting, "Nothing waits for your yes")}{group("Held", held)}{group("Drafts: nothing happens with these", drafts)}'
            f'{group("Lately", service.recent(home))}<h3>Engines</h3>{engines_shown or "<p class=meta>None is set up in host.toml.</p>"}</nav>'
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
            self.send(200, page(home, token, query.get("item", [""])[0], query.get("said", [""])[0][:300], (query.get("app", [""])[0][:200], query.get("box", [""])[0][:200])))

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
            elif self.path == "/judge":
                result = service.judge(home, id, form.get("verdict", ""), " ".join(form.get("why", "").split())[:300], who)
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
