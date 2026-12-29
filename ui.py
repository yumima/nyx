# SPDX-License-Identifier: AGPL-3.0-only
"""The admin page: `nyx ui`. See docs/DESIGN.md, section 6.

One page, served only to this computer, over the same service the commands use, opening on an application's home: on the
left the application, its chief and its work in three groups, in the middle what was chosen with the field that asks the chief
under it, and beside that a change where there is one. Everything else is in the details, in one row of tabs: the applications,
the pipeline, the agents, the changes, the system and the connections, which are as Nyx last recorded
them and take nothing. The same few ways on stand on every page: over a home's left column and at its foot, and on the others in one row. It can approve, reject, undo, judge, stop and demote, have a plan built again of which no change came, and change the words of an effect that waits,
which then waits for a yes to the new ones. Of an item that is a person's to post by hand it takes the two answers:
posted, with the address of the post where there is one, and not posted, with why; and of an effect that may have been
sent the same two, that it went out, and that it did not, with why; one that did not can then be asked for again, and waits for a new yes. It can't resume or restore: those
are the terminal's. No script runs in it but the one of an application's home, and everything a job or a stranger wrote is shown as text.

On a computer with no application it shows three steps, one open at a time, each done by what is really there: the
owner's name, an installed coding agent and a project are set here, with buttons. The form that adds a project is also
at the list of applications, behind a link. A project with no .nyx is surveyed and given a draft of one from there, by
a model on this computer only; the merge is the person's. No key is ever typed into it: a key is given in a terminal.

The conversation with an application's chief is what its home opens on, also at /chief?only=<application>: a form that stands still, and
above it, in a frame, what was said, which is asked for anew every 2 seconds while an answer is on its way, so nothing
reloads under what is being typed. What the frame shows alone may be framed, and only by this page; every other answer refuses it.
The chief is started by Send, or Send again, and by nothing else. Where its answer proposes a piece of work, a card under it shows
the whole task, and only its button Start asks the job for it, once. No key is typed there either. The home around
the frame holds the one script there is, SCRIPT, by which Enter sends; its policy names it by its hash, and without it the button sends.
"""
import base64
import collections
import contextlib
import hashlib
import html
import http.server
import json
import pathlib
import re
import secrets
import shlex
import sqlite3
import subprocess
import threading
import time
import typing
import unicodedata
import urllib.parse

import drawing
import engines
import keys
import ops
import ready
import run
import service
import state
import suggest
import typed as typed_in

# One small figure for each kind of actor, the same as in the README's pictures; a page uses one by its name.
FIGURES = '<svg class="figures" width="0" height="0" aria-hidden="true"><defs><symbol id="person" viewBox="0 0 32 32"><circle class="flat" cx="16" cy="10.5" r="6.5"/><path class="flat" d="M3.5,30 C3.5,22 9.5,19 16,19 C22.500,19 28.5,22 28.5,30 z"/></symbol><symbol id="robot" viewBox="0 0 32 32"><path class="line" d="M16,7 V3.5"/><circle class="flat" cx="16" cy="3" r="2.2"/><rect class="flat" x="1.5" y="13.5" width="4" height="7" rx="2"/><rect class="flat" x="26.5" y="13.5" width="4" height="7" rx="2"/><rect class="flat" x="5" y="7" width="22" height="20" rx="7"/><circle class="eye" cx="11.8" cy="15.5" r="2.8"/><circle class="eye" cx="20.2" cy="15.5" r="2.8"/><path class="mark thin" d="M12,21.5 q4,2.6 8,0"/></symbol><symbol id="chief" viewBox="0 0 32 32"><path class="flat" d="M8,7 L10.5,1.5 L16,5 L21.5,1.5 L24,7 z"/><rect class="flat" x="1.500" y="14.5" width="4" height="7" rx="2"/><rect class="flat" x="26.5" y="14.5" width="4" height="7" rx="2"/><rect class="flat" x="5" y="8" width="22" height="20" rx="7"/><circle class="eye" cx="11.8" cy="16.5" r="2.8"/><circle class="eye" cx="20.2" cy="16.5" r="2.8"/><path class="mark thin" d="M12,22.5 q4,2.6 8,0"/></symbol><symbol id="shield" viewBox="0 0 32 32"><path class="flat" d="M16,2.5 L27.5,7 V15 C27.5,22.5 22.5,27.5 16,30 C9.5,27.5 4.500,22.5 4.500,15 V7 z"/><path class="mark" d="M10.5,16 l4,4 l7.5,-8.5"/></symbol><symbol id="core" viewBox="0 0 32 32"><path class="line" d="M11,3 V8 M16,3 V8 M21,3 V8 M11,24 V29 M16,24 V29 M21,24 V29 M3,11 H8 M3,16 H8 M3,21 H8 M24,11 H29 M24,16 H29 M24,21 H29"/><rect class="flat" x="7" y="7" width="18" height="18" rx="4"/><rect class="eye" x="12" y="12" width="8" height="8" rx="2"/></symbol><symbol id="window" viewBox="0 0 32 32"><rect class="flat" x="2.5" y="5" width="27" height="22" rx="5"/><rect class="eye" x="5.500" y="12" width="21" height="12" rx="2.5"/><circle class="eye" cx="7.5" cy="8.6" r="1.3"/><circle class="eye" cx="11.5" cy="8.6" r="1.3"/></symbol><symbol id="prompt" viewBox="0 0 32 32"><rect class="flat" x="2.5" y="5" width="27" height="22" rx="5"/><path class="mark mid" d="M9,12.5 l5,3.5 l-5,3.5 M17,20 h6"/></symbol><symbol id="branch" viewBox="0 0 32 32"><path class="line" d="M9,10 V22 M23,13 C23,19 9,16 9,22"/><circle class="flat" cx="9" cy="7" r="3.8"/><circle class="flat" cx="9" cy="25" r="3.8"/><circle class="flat" cx="23" cy="10" r="3.8"/></symbol><symbol id="globe" viewBox="0 0 32 32"><circle class="line" cx="16" cy="16" r="12.5"/><ellipse class="line" cx="16" cy="16" rx="5.5" ry="12.5"/><path class="line thin" d="M4,16 H28 M6,9.5 H26 M6,22.5 H26"/></symbol></defs></svg>'


def figure(name, role, size=22):
    """One of those figures, in the colour of its role: people, nyx, app, engine or outside."""
    return f'<svg class="fig c-{role}" viewBox="0 0 32 32" width="{size}" height="{size}" aria-hidden="true"><use href="#{name}"/></svg>'


# Nyx's mark: the drawing of docs/nyx.svg without the word, coloured by the style; and the simple one of site/icon.svg, for a browser's tab.
SIGN = '<svg class="sign" viewBox="9 9 114 106" width="30" height="28" aria-hidden="true"><g transform="translate(64 64) scale(0.8) translate(-72 -62)"><path d="M95 38 C80 40 73 45 73 52 C73 54 75 56 77 59 L85 69 C86 71 84 72.5 80 73 C79 75 83 76 83 78 C83 79.5 80 80 80 81 C80 82 82.5 83 82 85 C81 87 78 87 78 90 C78 95 84 100 95 101 A43 43 0 1 1 95 38 z" class="m"/><path d="M54 57 L54 44 M62 57 L62 51 L69 46 M46 57 L46 52 L39 46 M42 64 L30 64 M42 73 L35 73 L30 80 M47 80 L47 88 L40 95 M60 80 L60 92" class="o" fill="none" stroke-width="2.8" stroke-linejoin="round"/><circle cx="54" cy="44" r="3.4" class="n"/><circle cx="69" cy="46" r="3.4" class="n"/><circle cx="39" cy="46" r="3.4" class="n"/><circle cx="30" cy="64" r="3.4" class="n"/><circle cx="30" cy="80" r="3.4" class="n"/><circle cx="40" cy="95" r="3.4" class="n"/><circle cx="60" cy="92" r="3.4" class="n"/><rect x="39" y="54" width="30" height="28" rx="5" class="n"/><rect x="47.5" y="61.5" width="13" height="13" rx="2.5" class="l"/><path transform="translate(44 25) rotate(-22) scale(0.95)" d="M-27 6 V-20 L-9 -5 V-20 L9 -5 V-20 L27 -5 V6 Q0 -7 -27 6 z" class="g"/><g transform="translate(114 72) scale(0.8)"><g transform="rotate(45)"><rect x="-5.5" y="-22" width="11" height="44" rx="1.5" class="g"/><rect x="-5.5" y="-17" width="5.5" height="2.2" class="n"/><rect x="-5.5" y="-11" width="3.6" height="2.2" class="n"/><rect x="-5.5" y="-5" width="5.5" height="2.2" class="n"/><rect x="-5.5" y="7" width="3.6" height="2.2" class="n"/><rect x="-5.5" y="13" width="5.5" height="2.2" class="n"/></g><g transform="rotate(-45)"><path d="M-3 -13 H3 V22 Q3 24.5 0 24.5 Q-3 24.5 -3 22 z M-14 -26 H-7 V-24 H7 L15 -21 V-17 L7 -13 H-7 V-11 H-14 z" class="n o" stroke-width="6" stroke-linejoin="round"/><path d="M-3 -13 H3 V22 Q3 24.5 0 24.5 Q-3 24.5 -3 22 z M-14 -26 H-7 V-24 H7 L15 -21 V-17 L7 -13 H-7 V-11 H-14 z" class="g"/></g></g></g></svg>'
ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><rect width="128" height="128" rx="28" fill="#1c1840"/><g transform="translate(64 64) scale(1.02) translate(-61 -60)"><path d="M95 38 C80 40 73 45 73 52 C73 54 75 56 77 59 L85 69 C86 71 84 72.5 80 73 C79 75 83 76 83 78 C83 79.5 80 80 80 81 C80 82 82.5 83 82 85 C81 87 78 87 78 90 C78 95 84 100 95 101 A43 43 0 1 1 95 38 z" fill="#f4f2ff"/><path transform="translate(44 25) rotate(-22) scale(0.95)" d="M-27 6 V-20 L-9 -5 V-20 L9 -5 V-20 L27 -5 V6 Q0 -7 -27 6 z" fill="#ffd479"/></g></svg>'


STYLE = """
:root { color-scheme: light dark; --paper: #fafafa; --band: #f2f2f2; --card: #fff; --pill: #e6e6e6; --line: #d9d9d9; --wire: #7d7d7d; --ink: #141414; --soft: #5a5a5a; --tint: #141414; --on: #fafafa; --gold: #f2c14e; --on-gold: #141414; --brass: #a86c00; --ok: #17693a; --bad: #b3261e;
  --people: #8e36c4; --app: #1a7f3c; --engine: #b06300; --outside: #5f5f5f; --t-s: .8125rem; --t-m: .9375rem; --t-l: 1.125rem; --t-xl: 1.375rem; --r-s: .375rem; --r-m: .625rem; }
@media (prefers-color-scheme: dark) { :root { --paper: #141414; --band: #101010; --card: #1f1f1f; --pill: #323232; --line: #333; --wire: #7a7a7a; --ink: #e6e6e6; --soft: #a7a7a7; --tint: #f5f5f5; --on: #141414; --gold: #ffd479; --on-gold: #141414; --brass: #ffd479; --ok: #5fcf8e; --bad: #ff8a80; --people: #c77dff; --app: #4cd97b; --engine: #ffb340; --outside: #a7a7a7; } }
* { box-sizing: border-box; } html { scrollbar-gutter: stable; }
body { margin: 0; background: var(--paper); color: var(--ink); accent-color: var(--tint); caret-color: var(--tint); font: 15px/1.5 -apple-system, BlinkMacSystemFont, system-ui, sans-serif; -webkit-font-smoothing: antialiased; overflow-wrap: break-word; }
small { font-size: var(--t-s); } code { font-family: ui-monospace, monospace; overflow-wrap: anywhere; } input, select, textarea { font: inherit; max-width: 100%; }
:root { scrollbar-color: var(--wire) transparent; } * { scrollbar-width: thin; }
::selection { background: var(--tint); color: var(--on); } ::placeholder { color: var(--soft); opacity: 1; } a { color: var(--tint); text-decoration-thickness: 1px; text-underline-offset: .2em; } td, .when, .timeline text, .entry small { font-variant-numeric: tabular-nums; }
a, summary { min-height: 1.75rem; padding: .2rem 0; } a { display: inline-block; max-width: 100%; overflow-wrap: anywhere; } summary { cursor: pointer; } button, select, input[type=text], input[type=datetime-local] { min-height: 1.75rem; }
header { display: flex; flex: none; flex-wrap: wrap; gap: .35rem; align-items: center; min-height: 4rem; padding: .75rem 1.25rem; border-bottom: 1px solid var(--line); }
header span { color: var(--soft); overflow-wrap: anywhere; } header form { margin-left: auto; } header button { padding: .3rem 1rem; } .foot button { padding: .25rem .75rem; font-size: var(--t-m); }
.stopped { color: var(--bad); font-weight: 600; }
main { display: grid; grid-template-columns: minmax(18rem, 26rem) minmax(0, 1fr); min-height: calc(100vh - 4rem); } main > * { min-width: 0; }
nav { border-right: 1px solid var(--line); padding: .5rem; }
nav a { display: block; padding: .55rem .75rem; border-radius: var(--r-s); color: inherit; text-decoration: none; }
nav a.on { background: var(--pill); }
.job { margin: 0; padding: .4rem .75rem; } .job form { float: right; } nav small, .meta, dt { color: var(--soft); } nav h3, article h3 { margin: 1rem .75rem .25rem; font-size: var(--t-s); font-weight: 600; color: var(--soft); }
article { padding: 1.25rem 1.75rem; max-width: 52rem; } article, .wide { overflow-x: auto; }
h2 { margin: 0 0 .25rem; font-size: var(--t-l); }
pre { padding: .9rem 1rem; border: 1px solid var(--line); border-radius: var(--r-s); white-space: pre-wrap; overflow-wrap: anywhere; font: 13px/1.5 ui-monospace, monospace; }
article h3 { margin: 1.5rem 0 .4rem; } dl { margin: 1rem 0; } dt { font-size: var(--t-s); margin-top: .7rem; } dd { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.change { overflow-x: auto; white-space: pre; } .add { color: var(--ok); } .cut { color: var(--bad); }
table { border-collapse: collapse; width: 100%; font-size: var(--t-m); } td { min-width: 3.5rem; overflow-wrap: break-word; } td a, td code { overflow-wrap: inherit; } .long { overflow-wrap: anywhere; } td.at { white-space: nowrap; } td { padding: .25rem .75rem .25rem 0; vertical-align: top; border-top: 1px solid var(--line); }
form { display: inline; } button { font: inherit; padding: .45rem 1rem; border-radius: var(--r-s); border: 1px solid var(--line); background: none; color: inherit; cursor: pointer; }
button.small { padding: .1rem .6rem; font-size: var(--t-s); margin-top: .2rem; } button.yes { background: var(--ok); border-color: var(--ok); color: var(--on); } button.halt { border-color: var(--bad); color: var(--bad); }
.said { padding: .6rem 1rem; border-radius: var(--r-s); background: var(--pill); margin: 0 0 .5rem; }
.flows { margin: 0; padding: .6rem 1.25rem 1rem; border-bottom: 1px solid var(--line); background: var(--band); overflow-x: auto; }
.flows > summary { cursor: pointer; list-style: none; display: flex; gap: .5rem; align-items: center; flex-wrap: wrap; font-size: var(--t-s); color: var(--soft); padding: .2rem 0; } .flows > summary::-webkit-details-marker { display: none; }
.flows > summary::before { content: "▸"; } .flows[open] > summary::before { content: "▾"; } .chip { display: inline-flex; align-items: center; padding: .1rem .6rem; border-radius: 1rem; background: var(--card); border: 1px solid var(--line); color: var(--ink); }
.flow { margin: .6rem 0 0; } .flow svg { margin: 0 auto; } .offs { display: flex; gap: .5rem; flex-wrap: wrap; margin-top: .8rem; font-size: var(--t-s); color: var(--soft); align-items: center; }
.in p.now { display: flex; align-items: center; } .now .word { flex: 1; overflow: hidden; text-overflow: ellipsis; } .now .dot { flex: none; } .now .when { margin-left: .5rem; }
.card.shadow { stroke-dasharray: 5 4; filter: none; } a.box.dim { opacity: .6; } .tag.mode { background: none; border: 1px solid var(--line); }
.flow.off { max-width: 15rem; } .flow h3 { margin: 0 0 .25rem; font-size: var(--t-s); font-weight: 600; color: var(--soft); } .flow p { margin: .2rem 0; font-size: var(--t-s); } .flow svg { display: block; }
.card { fill: var(--card); stroke: var(--line); stroke-width: 1; filter: drop-shadow(0 1px 2px rgb(0 0 0 / .08)) drop-shadow(0 4px 12px rgb(0 0 0 / .06)); }
.card.reading, .card.target { fill: var(--pill); filter: none; stroke: none; }
.edge { fill: none; stroke: var(--wire); stroke-width: 1.5; stroke-linecap: round; } .edge.live { stroke: var(--tint); stroke-width: 2; } .tip { fill: var(--wire); } .tip-live { fill: var(--tint); }
.in { padding: .55rem .7rem; font-size: var(--t-s); line-height: 1.4; height: 100%; overflow: hidden; color: var(--ink); } .in b { font-size: var(--t-m); font-weight: 600; margin-right: .4rem; } .in small { font-size: var(--t-s); } .in small, .when { color: var(--soft); } .in p.now { clear: both; }
a.box { cursor: pointer; } a.box:hover .card, a.box.on .card { stroke: var(--tint); stroke-width: 1.5; } a.box .in { pointer-events: none; } a.box .in form { pointer-events: auto; }
pre.words { white-space: pre-wrap; font: inherit; font-size: var(--t-m); padding: .8rem 1rem; border-radius: var(--r-s); background: var(--pill); max-width: 50rem; }
.in p { margin: .3rem 0 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .in form { float: right; }
.in.reading, .in.target { display: flex; flex-direction: column; justify-content: center; padding: 0 .7rem; } .in.reading b, .in.target b { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .in .tags { gap: .2rem; } .in .tag { padding: .05rem .4rem; } .in.reading b, .in.target b { font-size: var(--t-s); } .in.reading small, .in.target small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.dot { display: inline-block; width: .55rem; height: .55rem; border-radius: 50%; margin-right: .4rem; background: var(--soft); } .timeline { display: block; box-sizing: content-box; background: var(--card); border-radius: var(--r-m); border: 1px solid var(--line); } .timeline .tick { stroke: var(--line); } .timeline .lane { stroke: var(--line); stroke-dasharray: 2 4; }
.timeline text { font-size: 12px; fill: var(--soft); } .timeline .who { font-size: 12px; fill: var(--ink); } .bar.fine { fill: var(--ok); } .bar.wrong { fill: var(--bad); } .bar.skip { fill: var(--wire); } .bar.busy { fill: var(--tint); }
pre.said { max-height: 32rem; overflow: auto; background: var(--card); } a.chip { text-decoration: none; } .tag.by-agent { background: var(--tint); color: var(--on); } .tag.by-merge { background: none; border: 1px solid var(--line); }
.dot.fine { background: var(--ok); } .dot.skip { background: none; border: 2px solid var(--soft); } .dot.needs { background: var(--gold); border: 1px solid var(--brass); } .dot.wrong { background: var(--bad); }
.tags { display: flex; flex-wrap: wrap; gap: .3rem; align-items: center; } .tag { padding: .05rem .5rem; border-radius: 1rem; background: var(--pill); font-size: var(--t-s); } .tag.open { background: var(--gold); color: var(--on-gold); } .tag.right { background: color-mix(in srgb, var(--ok) 18%, transparent); color: var(--ok); } .tag.wrong { background: color-mix(in srgb, var(--bad) 16%, transparent); color: var(--bad); }
header a.tab, .hood a.tab, .foot a.tab { color: var(--soft); text-decoration: none; padding: .25rem .7rem; border-radius: 1rem; font-size: var(--t-m); font-weight: 500; max-width: 14rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .hood a.tab.on { background: var(--pill); color: inherit; }
header .sign { order: -1; flex: none; z-index: 1; margin-right: -2.6rem; pointer-events: none; } .sign .m, .sign .l { fill: #2a2560; } .sign .g { fill: #c98500; } .sign .n { fill: Canvas; } .sign .o { stroke: Canvas; }
@media (prefers-color-scheme: dark) { .sign .m { fill: #f4f2ff; } .sign .g, .sign .l { fill: #ffd479; } }
header a.tab.name { color: inherit; font-size: var(--t-l); font-weight: 700; padding-left: 2.7rem; } header a.tab.due { background: var(--gold); color: var(--on-gold); font-weight: 600; } .hood { display: flex; flex: 1; flex-wrap: wrap; gap: .3rem; align-items: center; margin-left: .75rem; } .hood .apps { margin: 0 .5rem 0 auto; } .hood .apps > summary { padding: .3rem .75rem; }
.wide { padding: 1.25rem; background: var(--band); min-height: calc(100vh - 4rem); } .wide h3 { margin: 1.5rem 0 .5rem; font-size: var(--t-s); font-weight: 600; color: var(--soft); }
.topo { display: block; } .lab { font-size: 12px; fill: var(--soft); } .card.nyx { stroke: var(--tint); stroke-width: 1.5; } .card.chief { stroke: var(--wire); stroke-width: 1.5; }
.figures { position: absolute; } .fig { vertical-align: -5px; margin-right: .4rem; fill: currentColor; stroke: currentColor; } .in.sys .fig { float: right; margin: 0 0 0 .4rem; }
.flat { stroke: none; } .eye { fill: var(--card); stroke: none; } .line { fill: none; stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; } .mark { fill: none; stroke: var(--card); stroke-width: 2.6; stroke-linecap: round; stroke-linejoin: round; } .mark.thin, .line.thin { stroke-width: 1.8; } .mark.mid { stroke-width: 2.2; }
.c-people { color: var(--people); } .c-nyx { color: var(--tint); } .c-app { color: var(--app); } .c-engine { color: var(--engine); } .c-outside { color: var(--outside); }
.card.r-people, .card.r-app, .card.r-engine, .card.r-outside { fill: var(--card); stroke: var(--line); } .card.r-nyx { fill: var(--pill); stroke: var(--wire); }
.agents.listed { display: none; } .listed .in { height: auto; padding: 0; } .listed div.agent { padding: .8rem 1rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); } .listed div.agent > a { display: block; color: inherit; text-decoration: none; } .listed form { float: right; } .in.sys { white-space: normal; } .in.sys small { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .in.sys code { font: 12px ui-monospace, monospace; color: inherit; }
.agents { display: grid; grid-template-columns: repeat(auto-fill, minmax(19rem, 1fr)); gap: 1rem; } a.agent { display: block; padding: .9rem 1rem; border-radius: var(--r-m); background: var(--card); border: 1px solid var(--line); color: inherit; text-decoration: none; box-shadow: 0 1px 2px rgb(0 0 0 / .06), 0 4px 12px rgb(0 0 0 / .05); }
a.agent:hover { border-color: var(--tint); } .agent b { font-size: var(--t-m); } .agent p { margin: .35rem 0 0; font-size: var(--t-s); } .agent small { color: var(--soft); } .agent .state { float: right; font-size: var(--t-s); font-weight: 600; }
.agent .when .dot { margin: 0 0 0 .2rem; width: .45rem; height: .45rem; } .dot.busy { background: var(--tint); animation: beat 1.2s ease-in-out infinite; } @keyframes beat { 50% { opacity: .35; } } .wide table { background: var(--card); border-radius: var(--r-m); } .wide td { padding: .35rem .8rem; vertical-align: baseline; } .wide td a { color: inherit; text-decoration: none; } .wide td a:hover, .wide td a:focus-visible, .rows a:hover, .rows a:focus-visible { text-decoration: underline; } .rows a { color: inherit; text-decoration: none; font-weight: 500; } .rows small { color: var(--soft); }
.judge { display: flex; gap: .4rem; align-items: center; margin-top: .6rem; } .judge input[type=text] { font: inherit; flex: 1; max-width: 26rem; padding: .4rem .6rem; border: 1px solid var(--line); border-radius: var(--r-s); background: none; color: inherit; } .judge label { display: inline-flex; align-items: center; min-height: 1.75rem; } .when { margin-left: auto; font-size: var(--t-s); }
button.run { padding: .1rem .7rem; font-size: var(--t-s); font-weight: 600; border: 1px solid var(--wire); border-radius: 1rem; background: var(--card); color: var(--tint); }
:focus-visible { outline: 2px solid var(--tint); outline-offset: 2px; } a.box:focus-visible .card { stroke: var(--tint); stroke-width: 3; }
pre.copy { user-select: all; } .hand .judge { align-items: flex-end; max-width: 34rem; } .hand .judge .why { flex: 1 1 12rem; flex-direction: column; align-items: stretch; } .hand .judge input[type=text] { width: 100%; max-width: none; box-sizing: border-box; } .hand h4 { margin: .6rem 0 0; } pre.sent { font: inherit; padding: .9rem 1.1rem; border: 2px solid var(--tint); background: var(--card); margin: .4rem 0; } .answers { margin: 1rem 0; } .answers p { margin: 0 0 .5rem; } .later { display: flex; flex-wrap: wrap; gap: .5rem; align-items: center; margin-top: .6rem; } .later input { font: inherit; padding: .4rem .6rem; }
.ask label { display: flex; flex-direction: column; gap: .3rem; } .judge { flex-wrap: wrap; } .judge .why { display: flex; flex: 1; gap: .4rem; align-items: center; } details { margin: .8rem 0; }
body.home { display: flex; flex-direction: column; height: 100vh; } body.home > .said { margin: 0; border-radius: 0; }
.desk { flex: 1; min-height: 0; display: grid; grid-template-columns: 272px minmax(0, 1fr); } .desk.three { grid-template-columns: 272px minmax(0, 1fr) minmax(0, 1.1fr); } .desk > * { min-width: 0; min-height: 0; }
.side { display: flex; flex-direction: column; background: var(--band); border-right: 1px solid var(--line); } .side header { gap: .5rem; min-height: 3.5rem; padding: .5rem .75rem 0; border: 0; } .side nav { flex: 1; min-height: 0; overflow-y: auto; border: 0; } .foot { display: flex; flex: none; justify-content: space-between; align-items: center; gap: .5rem; padding: .5rem .5rem .5rem .75rem; border-top: 1px solid var(--line); } .side > input, .side > label { display: none; } .side p.app { margin: 0; padding: .55rem .75rem; font-weight: 600; overflow-wrap: anywhere; } .side p.stopped { margin: .25rem .75rem; font-size: var(--t-s); overflow-wrap: anywhere; }
.side .apps { margin: .25rem 0 .5rem; } .side .apps > summary { border: 1px solid var(--line); background: var(--card); } .apps > summary { display: flex; align-items: center; gap: .5rem; list-style: none; } .apps > summary::-webkit-details-marker { display: none; } .apps > summary::after { content: "▾"; margin-left: auto; color: var(--soft); }
.side a.new { margin: .25rem 0 .5rem; font-weight: 600; text-align: center; color: var(--tint); border: 1px solid var(--line); } .side a.new.on { background: var(--pill); } .side a.talk { padding-left: 2rem; font-weight: 600; position: relative; } .side a.talk::before { content: "★"; position: absolute; left: .7rem; }
.side h3 { margin-top: 1.25rem; } .finished { margin: 1.25rem 0 0; } .finished > summary { display: flex; align-items: center; gap: .5rem; padding: .5rem .75rem; border-radius: var(--r-s); cursor: pointer; list-style: none; color: var(--soft); } .finished > summary::-webkit-details-marker { display: none; } .finished > summary:hover { background: var(--pill); } .finished > summary h3 { margin: 0; padding: 0; } .finished > summary::after { content: "▾"; margin-left: auto; } .finished[open] > summary::after { content: "▴"; } .side a.entry { position: relative; padding: .5rem .75rem .5rem 2rem; } a.entry small { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } a.entry b { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; font-weight: 400; font-size: var(--t-m); line-height: 1.35; } a.entry:has(.needs) b { font-weight: 600; }
.entry .dot { position: absolute; left: .8rem; top: .95rem; margin: 0; } .entry .dot.working.skip { background: none; border: 1.5px solid var(--soft); } .entry .dot.done.fine, .entry .dot.done.wrong { background: none; animation: none; } .entry .dot.done::before { position: absolute; left: -.1rem; top: -.45rem; font-size: var(--t-m); font-weight: 700; line-height: 1.4; } .entry .dot.done.fine::before { content: "✓"; color: var(--ok); } .entry .dot.done.wrong::before { content: "✕"; color: var(--bad); }
.mid { display: flex; flex-direction: column; } .mid .work { flex: 1; min-height: 0; overflow: auto; } .mid iframe { flex: 1; min-height: 0; width: 100%; border: 0; } .mid iframe.short { flex: none; height: 9rem; } .mid iframe.bar { flex: none; height: 4.7rem; } .mid > .said { margin: 0; border-radius: 0; overflow-wrap: anywhere; }
.fresh { flex: 1; display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 1rem; } .fresh h2 { font-size: var(--t-xl); } .fresh p { max-width: 40rem; margin: .4rem 0; text-align: center; } .fresh p { display: flex; flex-wrap: wrap; gap: .5rem; justify-content: center; } .fresh a.chip { padding: .3rem .9rem; }
.mid > .ask { flex: none; flex-flow: row wrap; align-items: center; gap: .3rem .75rem; width: calc(100% - 2rem); max-width: 46.5rem; margin: .5rem auto 1rem; padding: .7rem .9rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); } .mid > .ask:has(textarea:focus-visible) { border-color: var(--soft); }
.mid > .ask:has(textarea:read-only) { border-color: var(--line); } .mid > .ask:has(textarea:read-only) textarea { color: var(--soft); } .mid > .ask:has(textarea:read-only) button:not(.leave) { opacity: .5; pointer-events: none; }
.mid > .ask p { margin: 0; font-size: var(--t-s); color: var(--soft); overflow-wrap: anywhere; } .mid > .ask p.about { flex: 1 1 100%; min-width: 0; display: flex; gap: .5rem; align-items: center; } .mid > .ask p.about > span { flex: 0 1 auto; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .mid > .ask .leave { flex: none; margin: 0; }
.mid > .ask textarea { flex: 1 0 100%; min-height: 3.2rem; max-height: 40vh; field-sizing: content; padding: .2rem 0; border: 0; border-radius: 0; background: none; resize: none; outline: none; } .mid > .ask button { align-self: center; margin-left: auto; }
.work article { max-width: 50rem; margin: 0 auto; } .work h2:first-child { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }
.desk aside { display: flex; flex-direction: column; overflow: hidden; padding: 1rem 1.25rem; background: var(--band); border-left: 1px solid var(--line); } .desk aside pre { flex: 0 1 auto; min-height: 0; margin: 0; overflow: auto; } .desk aside h3 { flex: none; display: flex; justify-content: space-between; align-items: center; margin: 0 0 .5rem; font-size: var(--t-m); } a.fold { display: flex; flex: none; padding: .4rem; margin: -.4rem -.65rem -.4rem auto; border-radius: var(--r-s); color: var(--soft); } a.fold svg { flex: none; fill: none; stroke: currentColor; stroke-width: 1.4; } a.fold[aria-expanded=true] path { stroke-width: 5; stroke-opacity: .45; }
.desk.three:has(> aside.shut) { grid-template-columns: 272px minmax(0, 1fr) 3.25rem; } .desk aside.shut { padding-left: .5rem; } aside.shut pre, aside.shut h3 span { display: none; } ul.steps { list-style: none; margin: 0 0 1.5rem; padding: 0; } ul.steps li { margin: .15rem 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } ul.steps small { color: var(--soft); }
.apps { position: relative; margin: .25rem 0; } .apps > summary { padding: .4rem .75rem; border-radius: var(--r-s); font-weight: 600; overflow-wrap: anywhere; } .apps > .strip { position: absolute; z-index: 2; right: 0; min-width: 100%; } .apps .count { padding: 0 .5rem; border-radius: 1rem; background: var(--gold); color: var(--on-gold); font-size: var(--t-s); font-weight: 600; }
.ask { display: flex; flex-direction: column; gap: .6rem; max-width: 46rem; }
.ask textarea { font: inherit; min-height: 9rem; padding: .7rem .9rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); color: inherit; resize: vertical; }
.ask button { align-self: flex-start; background: var(--tint); border-color: var(--tint); color: var(--on); font-weight: 600; }
.begin { padding: 1.25rem; border-bottom: 1px solid var(--line); } .begin > * { max-width: 46rem; } .begin li { margin: .4rem 0; } .begin li > form { margin: .6rem 0 1rem; } .begin .choices { display: flex; flex-wrap: wrap; gap: .5rem; } .begin li.later { display: list-item; color: var(--soft); } .begin .said { margin: .5rem 0; overflow-wrap: anywhere; } .begin .said p { margin: .2rem 0; } .said.failed { border: 1px solid var(--bad); }
.begin input[type=text] { font: inherit; width: 100%; max-width: 30rem; padding: .7rem .9rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); color: inherit; } button.go { background: var(--tint); border-color: var(--tint); color: var(--on); }
.picks { display: flex; flex-wrap: wrap; gap: .4rem; max-height: 14rem; overflow-y: auto; } .ask .picks button { background: var(--card); color: inherit; border-color: var(--line); font-weight: normal; text-align: left; max-width: 100%; overflow-wrap: anywhere; }
.need p { margin: .1rem 0; font-size: var(--t-s); } .need code, .begin code { overflow-wrap: anywhere; } .scroll { overflow-x: auto; }
.wanted, .came { max-width: 46rem; margin: 0 0 1rem; padding: 1rem 1.2rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); overflow-wrap: anywhere; } .wanted p, .came p { margin: .3rem 0; } .closely { padding: .5rem .75rem; border-radius: var(--r-s); background: color-mix(in srgb, var(--gold) 22%, var(--card)); overflow-wrap: anywhere; }
.suggested { max-width: 46rem; margin: .6rem 0; padding: .8rem 0 0; border-top: 1px solid var(--line); overflow-wrap: anywhere; } .suggested p { margin: .2rem 0; } .rests { margin: .5rem 0; } .rests summary b { background: color-mix(in srgb, var(--gold) 22%, var(--card)); border-radius: .3rem; padding: 0 .3rem; } .rests h4 { margin: .6rem 0 .1rem; font-size: var(--t-s); color: var(--soft); } .rests ul { margin: 0; padding-left: 1.1rem; }
.way:has(details.whole[open]) { flex: 1 0 100%; } .way details.whole textarea { min-height: 6rem; } .ways { display: flex; flex-wrap: wrap; gap: .9rem 1.4rem; align-items: flex-start; margin: .9rem 0; } .way { max-width: 100%; } .way > small { display: block; max-width: 15rem; margin-top: .3rem; color: var(--soft); } .way code { display: block; margin-top: .2rem; overflow-wrap: anywhere; } .way details { margin: 0; } .way summary { padding: .45rem 0; cursor: pointer; } .way .later { margin: 0; }
a.go { display: inline-block; padding: .45rem 1rem; border-radius: var(--r-s); background: var(--tint); color: var(--on); text-decoration: none; }
.came.good { border-color: var(--ok); background: color-mix(in srgb, var(--ok) 14%, var(--card)); } .came.soon { border-color: var(--brass); background: color-mix(in srgb, var(--gold) 16%, var(--card)); } .came.bad { border-color: var(--bad); background: color-mix(in srgb, var(--bad) 14%, var(--card)); }
.tile { position: relative; } a.yours { position: absolute; top: .8rem; right: .9rem; font-size: var(--t-s); padding: .2rem .8rem; border-radius: 1rem; background: var(--gold); color: var(--on-gold); font-weight: 600; text-decoration: none; } .queue li { margin: .5rem 0; }
.ties th { text-align: left; padding: .35rem .8rem; font-size: var(--t-s); color: var(--soft); } .ties td, .ties td:last-child { white-space: normal; overflow-wrap: anywhere; width: 33%; } .ties p { margin: .1rem 0; } .ties code { user-select: all; }
.closing { max-width: 34rem; margin: 12vh auto 0; padding: 1.5rem; } .closing .choices { display: flex; flex-wrap: wrap; gap: .75rem; margin-top: 1.25rem; }
.strip { padding: .3rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); box-shadow: 0 4px 12px rgb(0 0 0 / .15); max-height: 60vh; overflow-y: auto; }
.strip a { display: flex; align-items: center; gap: .45rem; max-width: 18rem; padding: .4rem .75rem; border-radius: var(--r-s); color: var(--soft); text-decoration: none; font-size: var(--t-m); }
.strip a.on { background: var(--pill); color: inherit; font-weight: 600; }
.strip .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .strip .dot { flex: none; margin: 0; }
header:has(.hood.many) + .flows h3 { display: none; }
header a.tab:focus, .foot a.tab:focus, .strip a:focus { background: color-mix(in srgb, var(--tint) 14%, transparent); color: inherit; } .strip a:focus-visible { outline-offset: -3px; }
.typed { order: -1; flex: 1 1 100%; max-height: 40vh; overflow: auto; } .mid > .ask .typed button { display: flex; gap: .5rem; width: 100%; margin: 0; padding: .35rem .5rem; border: 0; background: none; color: inherit; font-weight: normal; text-align: left; } .mid > .ask .typed button:hover, .mid > .ask .typed button:focus { background: var(--pill); } .typed span { margin-left: auto; color: var(--soft); } .typed[hidden], .mid > .ask .typed button[hidden] { display: none; }
.told { padding: 1rem 1.5rem; } .told pre { white-space: pre-wrap; overflow-wrap: anywhere; }
.ask button.leave { border: 0; background: none; padding: 0; color: var(--tint); font-weight: normal; text-decoration: underline; }
body.talk { background: var(--paper); } .talk .top { position: sticky; top: 0; padding: .8rem max(1rem, calc((100% - 46.5rem) / 2)); border-bottom: 1px solid var(--line); background: var(--paper); overflow-wrap: anywhere; } .talk .top p { margin: .3rem 0; } .talk .top details { float: right; margin: 0; color: var(--soft); } .turns { max-width: 48.5rem; margin: 0 auto; padding: 1rem; } .turns p { overflow-wrap: anywhere; }
.mine, .theirs { white-space: pre-wrap; overflow-wrap: anywhere; } .theirs { max-width: 40rem; } .mine { width: fit-content; max-width: 85%; margin: .8rem 0 .8rem auto; padding: .6rem .9rem; border-radius: 1rem; background: var(--pill); }
.proposal { margin: .8rem 0; padding: .8rem 1rem; border: 1px solid var(--line); border-radius: var(--r-m); overflow-wrap: anywhere; } .proposal p { margin: .3rem 0; } .proposal .task { white-space: pre-wrap; }
.proposal textarea { display: block; box-sizing: border-box; width: 100%; margin: .4rem 0; padding: .6rem .8rem; border: 1px solid var(--line); border-radius: var(--r-s); background: var(--card); color: var(--ink); resize: vertical; field-sizing: content; } .proposal .choices { display: flex; flex-wrap: wrap; gap: .5rem; }
@media (max-width: 1099px) { header form { margin-left: auto; } header .hood { order: 1; flex: 0 0 100%; margin: 0; } main { grid-template-columns: minmax(14rem, 30%) minmax(0, 1fr); }
  .desk.three { grid-template-columns: 272px minmax(0, 1fr); grid-template-rows: minmax(0, 3fr) minmax(0, 2fr); } .desk.three .side { grid-row: 1 / -1; } .desk aside { grid-column: 2; border-left: 0; border-top: 1px solid var(--line); }
  .desk.three:has(> aside.shut) { grid-template-columns: 272px minmax(0, 1fr); grid-template-rows: minmax(0, 1fr) auto; } .desk aside.shut { padding: .75rem 1.25rem; } .desk aside.shut h3 { margin: 0; } aside.shut h3 span { display: inline; } }
@media (max-width: 720px) { header { flex-wrap: wrap; gap: .25rem; padding: .5rem .75rem; } header button { padding: .3rem .6rem; } header form { margin-left: auto; } main { grid-template-columns: minmax(0, 1fr); height: auto; min-height: 0; } nav { border-right: 0; border-bottom: 1px solid var(--line); }
  .drawn { display: none; } .agents.listed { display: grid; } article { padding: 1rem; } .agents { grid-template-columns: minmax(0, 1fr); } p { overflow-wrap: anywhere; }
  table, tbody { display: block; } tr { display: flex; flex-wrap: wrap; border-top: 1px solid var(--line); } td { min-width: 0; max-width: 100%; border-top: 0; } .ties td, .ties td:last-child { width: 100%; } .ties th { padding-right: .75rem; }
  a, summary, button, select, input[type=text], input[type=datetime-local], .judge label { min-height: 2.5rem; } a, summary { padding: .55rem 0; } header a.tab, .hood a.tab, .foot a.tab { padding: .55rem .6rem; } a.yours { top: .4rem; padding: .55rem .8rem; } a.go { padding: .55rem 1rem; }
  .ask textarea, .judge input[type=text], input[type=datetime-local] { width: 100%; min-width: 0; max-width: 100%; } .ask, .judge { max-width: 100%; } .judge .why { flex: 1 1 100%; flex-direction: column; align-items: stretch; } .ties tr:has(th) { display: none; } }
@media (max-width: 699px) { body.home { height: auto; min-height: 100vh; } .desk, .desk.three { display: flex; flex-direction: column; } .mid { flex: 1; } .mid iframe { min-height: 16rem; } .mid > .ask { position: sticky; bottom: 0; width: 100%; max-width: none; margin: 0; border-width: 1px 0 0; border-radius: 0; } .mid > .ask textarea { min-height: 1.6rem; font-size: 1rem; } .desk aside { border-top: 1px solid var(--line); }
  .side { flex-flow: row wrap; align-items: center; border-right: 0; border-bottom: 1px solid var(--line); } .side header { flex: 1 0 auto; padding: .5rem .75rem; } .foot { flex: 0 0 auto; margin-left: auto; padding: .5rem .75rem .5rem 0; border: 0; } .side nav, .side > label { flex: 0 0 100%; box-sizing: border-box; order: 1; } .side nav { display: none; } .side > input { display: block; position: absolute; opacity: 0; } .side > label { display: flex; align-items: center; min-height: 2.5rem; padding: 0 1.25rem; font-weight: 600; cursor: pointer; } .side > label::after { content: "▾"; margin-left: auto; color: var(--soft); }
  .side > input:checked ~ nav { display: block; } .side > input:focus-visible + label { outline: 2px solid var(--tint); outline-offset: -2px; } }
button:active, summary:active { opacity: .5; } a:not(nav a):not(.strip a):not(.tab):not(.chip):not(:has(button:active)):active { opacity: .5; }
a, button, summary { transition: opacity 0s .4s, box-shadow 0s .4s, transform .16s cubic-bezier(.23, 1, .32, 1); } a:active, button:active, summary:active { transition-delay: 0s; } nav a:active, .strip a:active, a.tab:active, a.chip:active { box-shadow: inset 0 0 0 99rem rgb(128 128 128 / .3); }
@media (hover: hover) and (pointer: fine) { nav a:not(.on):hover, .strip a:not(.on):hover, a.tab:not(.on, .due):hover, a.chip:hover, a.fold:hover, button:not(.go, .yes, .ask button):hover { background: color-mix(in srgb, currentColor 7%, transparent); } }
 .side > label:active { opacity: .5; } a.agent:active { border-color: var(--tint); background: var(--pill); } a.box:not(:has(button:active)):active .card { stroke: var(--tint); stroke-width: 3; }
@media (prefers-reduced-motion: no-preference) { button:active { transform: scale(.97); } }
@media (prefers-reduced-motion: reduce) { .dot.busy { animation: none; } }
"""


def marked(path, text):
    """The address of a file this server gives by itself, with a mark of what it holds: another content has another address, so a browser may keep each for good."""
    return f"{path}?v={hashlib.sha256(text.encode()).hexdigest()[:16]}"


FILES = {"/style.css": (STYLE, "text/css; charset=utf-8"), "/icon.svg": (ICON, "image/svg+xml")}   # the same for every page: its address -> (what it holds, its kind)
SHEET = f'<meta name="color-scheme" content="light dark"><link rel="stylesheet" href="{marked("/style.css", STYLE)}">'   # the colours are told before the style is there, so that no dark page begins white

e = html.escape


def loose(text):
    """Words for a cell of a table. A column is never narrower than its longest word, so no word is broken in its middle; only a run of more than
    16 characters, an address or a path, may break anywhere. A hyphen ends a run, but for one before a digit, where a browser breaks no line."""
    return "".join(f'<span class="long">{e(part)}</span>' if at % 2 else e(part) for at, part in enumerate(re.split(r"((?:[^\s-]|-(?=\d)){17,})", text)))


def cut(text, most, words=e):
    """A title or an address in a line of its own: a longer one ends in an ellipsis and has the whole in its title attribute. In a cell of a
    table `words` is `loose`; anywhere else the style wraps a long run by itself, and the words stay in one piece."""
    return words(text) if len(text) <= most else f'<span title="{e(text)}">{words(text[:most - 1])}…</span>'


def button(action, token, label, css="", spoken="", **fields):
    """A form of one button. `spoken` is what a screen reader says for it, where its visible word alone doesn't tell."""
    hidden = "".join(f'<input type="hidden" name="{e(name)}" value="{e(str(value))}">' for name, value in {"token": token, **fields}.items())
    aria = f' aria-label="{e(spoken)}"' if spoken else ""
    return f'<form method="post" action="/{action}">{hidden}<button class="{css}"{aria}>{e(label)}</button></form>'


def called(item):
    """What a screen reader is told a button is about."""
    return service.title(item)[:80] or item["kind"]


STANDS = {"working": "busy", "idle": "fine", "not yet run": "", "skipped": "skip", "resting": "skip"}   # how a job stands, as a dot; any other word is of what broke
LATELY = ("idle", "skipped", "broke off")   # the states that are of the last run, so that what the ledger says of it tells more
CAME = {"worked": ("fine", "did its work"), "skipped": ("skip", "was skipped"), "failed": ("wrong", "broke off"), "": ("skip", "was skipped or broke off: which is not known")}   # how a run came out, as a dot and in words


def why_not(words):
    """Why a job makes nothing now: a limit of the month that is used up in the one sentence every view has for it, anything else as it was said."""
    return service.resting(words) or words


def coded(text):
    """An answer's words, with what stands between a pair of backticks on one line as code. Everything is escaped first."""
    return re.sub(r"`([^`\n]+)`", r"<code>\1</code>", e(text))


def there(place):
    """The words for going to the code host, which name it."""
    return f"Open on {service.host_of(place)}"


def careful(one):
    """Nyx's own warnings about an item, which are never folded away."""
    return "".join(f'<p class="closely">Nyx notes: {e(line)}</p>' for line in one["careful"]) if one else ""


def suggested(one):
    """What suggest.of says of an item: the suggestion with its reason in short and, folded, the rest of it; or why there is none. "" for None. Nyx's own sentences are of `careful`."""
    if one is None:
        return ""
    if one["came"] == suggest.SUGGESTED:
        why, label = suggest.says(one["why"]), one["label"] if one["label"] != service.THERE else "open it again" if one["then"] == service.REOPENED else "merge it"
        said = (f'<p><b>{e("Suggested: " + label)}</b> <small>by {e(one["engine"])}</small></p><p>Its reason: {cut(why, 160)}</p>'
                f'<details><summary>Why, and when this would be wrong</summary>{f"<p>{e(why)}</p>" if len(why) > 160 else ""}<p>Wrong if, it says: {e(suggest.says(one["wrong_if"]))}</p><p>{e("Then: " + one["then"])}</p><p class="meta">{e(one["measured"])}</p></details>')
    else:
        begins = f"{one['engine']} can't tell; it lacks: " if one["came"] == suggest.UNTOLD else "No suggestion: "
        said = f'<p>{e(begins + (suggest.says(one["missing"]) if one["came"] == suggest.UNTOLD else one["missing"]))}</p>'
    return (f'<div class="suggested">{said}' + (f'<p class="meta">{e("It was shown only a part of: " + one["cut"])}</p>' if one["cut"] else "") + "</div>")


def answers(token, item, need, one=None):
    """The answers to one open item side by side, each with what it does in small words under it, the main one filled.
    `need` is what service.need says of it: what it doesn't offer has no button. `one` is what suggest.of says of it: the answer it suggests comes first."""
    if (item["status"] == run.YOURS or service.doubtful(item)) and any(option["does"].startswith("nyx posted ") for option in need["options"]):   # where the terminal takes the person's answer, this page does too
        return by_hand(token, item, need)
    options = need["options"]
    if one and one["came"] == suggest.SUGGESTED:
        options = sorted(options, key=lambda option: suggest.told(option) != [one["label"], one["does"]])   # the others keep their order
    def way(option, first):
        label, does = option["label"], option["does"]
        spoken, css = f"{label}: {called(item)}", "small" if not need["yours"] else "go" if first else ""
        if label in (service.APPROVE, service.NOW):
            form = button("approve", token, label, css, spoken, id=item["id"], fingerprint=item["fingerprint"])
        elif label == service.LATER:
            hidden = "".join(f'<input type="hidden" name="{name}" value="{e(value)}">' for name, value in (("token", token), ("id", item["id"]), ("fingerprint", item["fingerprint"]), ("timed", "yes")))
            form = (f'<form class="later" method="post" action="/approve">{hidden}<input type="datetime-local" name="at" required aria-label="{e("The time to send it at: " + called(item))}">'
                    f'<button aria-label="{e(spoken)}">{e(label)}</button></form>')
        elif label == service.REWORD:
            form = rewording(token, item)
        elif label == service.INSTEAD:
            form = another_way(token, item)
        elif label == service.AGAIN:
            form = button("again", token, label, css, spoken, id=item["id"])
        elif label in (service.REJECT, service.LET_GO, service.WITHDRAW):
            form = button("reject", token, label, css, spoken, id=item["id"], **({"letting": "yes"} if label == service.LET_GO else {}))
        elif label == service.THERE:
            form = f'<a class="{css}" href="{e(need["place"])}" rel="noreferrer noopener" aria-label="{e(there(need["place"]) + ": " + called(item))}">{e(there(need["place"]))}</a>'
        else:   # a line the owner types or writes: no button does it
            return f'<div class="way"><b>{e(label)}</b><code>{e(does)}</code></div>'
        return f'<div class="way">{form}<small>{e(does)}</small></div>'
    return f'<div class="ways">{"".join(way(option, at == 0) for at, option in enumerate(options))}</div>' if options else ""


def by_hand(token, item, need):
    """The two answers to an item that is the person's to post: posted, or not and why; and to an effect that may have been
    sent or may still be there: that it is so, or not and why. Under them, the same in a terminal."""
    hidden = f'<input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="id" value="{e(item["id"])}">'
    commands = " · ".join(f'<code>{e(option["does"])}</code>' for option in need["options"])
    address, yes, kept, why, no, over = "Its address, if the post has one", "Posted", "It is closed, and the address is kept with it.", "Why it was not posted", "Not posted", "It is closed with your reason, and nothing is posted."
    if service.doubtful(item):
        yes, no = (option["label"] for option in need["options"])
        address, kept, why, over = "" if yes == service.STAYS else "Its address, if it has one", "It is closed, and nothing is sent again.", "How you know", "It is closed with your reason, and nothing is sent again."
        if no == service.UNSENT:
            over += f" The button “{service.ASK_ANEW}”, which it then has, lets it wait for a new yes."
    asks = f'<label class="why">{e(address)} <input type="text" name="address" maxlength="2000"></label>' if address else ""
    return (f'<div class="answers hand"><form class="judge" method="post" action="/posted">{hidden}{asks}'
            f'<button class="yes" aria-label="{e(yes + ": " + called(item))}">{e(yes)}</button></form><p class="meta">{e(kept)}</p>'
            f'<form class="judge" method="post" action="/not-posted">{hidden}'
            f'<label class="why">{e(why)} <input type="text" name="why" maxlength="300" required></label>'
            f'<button aria-label="{e(no + ": " + called(item))}">{e(no)}</button></form><p class="meta">{e(over)}</p>'
            f'<p class="meta">In a terminal: {commands}</p></div>')


def undoing(token, item):
    return button("undo", token, "Undo", "", f"Undo: {called(item)}", id=item["id"])


def asking_anew(token, item):
    return button("posted-again", token, service.ASK_ANEW, "", f"{service.ASK_ANEW}: {called(item)}", id=item["id"])


def judging(token, item, asks="Was this right?"):
    """The form that says whether what a job made was right."""
    return (f'<form class="judge" method="post" action="/judge"><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="id" value="{e(item["id"])}">'
            f'<small>{e(asks)}</small>'
            '<label><input type="radio" name="verdict" value="right" required> right</label> <label><input type="radio" name="verdict" value="wrong" required> wrong</label>'
            '<label class="why">why, in a line <input type="text" name="why" maxlength="300"></label>'
            f'<button class="small" aria-label="{e("Keep this verdict: " + called(item))}">Keep this verdict</button></form>')


def judged(item, effect):
    """Is a verdict asked for now? Not of what Nyx itself found or said, nor of what was let go, nor of an effect whose yes or no, whose posting by hand, or of which whether it was sent, is what is asked for."""
    return item["kind"] != "report" and not service.doubtful(item) and item["job"] != service.nyx.MONITOR and not (effect and item["status"] in (run.WAITING, run.YOURS)) and item["status"] != run.LET_GO


def two_lines(item, over=""):
    """What an item that sends nothing is about: its title, unless it is `over` this already, and the first of what is said of it."""
    title, more = service.title(item), next((value for name in ("summary", "spec", "text") if isinstance(value := item["content"].get(name), str)), "")
    more = " ".join(more.split())
    return ("" if over else f"<p><b>{cut(title, 120) or e(item['kind'])}</b></p>") + (f"<p>{e(more[:160])}{'…' if len(more) > 160 else ''}</p>" if more and more != " ".join(title.split()) else "")


def noted(need): return f'<p class="closely">{e(need["note"])}</p>' if need["note"] else ""


def based(item):
    """What an answer to it rests on, as service.rests_on tells it: in one line, where what asks for a closer look stands out, and whole where it is opened."""
    found = item.get("rests") or ()
    if not found:
        return ""
    lines = "".join(f'<h4>{e(one["what"])}</h4><ul>{"".join(f"<li>{e(line)}</li>" for line in one["lines"])}</ul>' for one in found)
    short = " · ".join(f'<b>{e(one["short"])}</b>' if one["look"] else e(one["short"]) for one in found if one["short"])
    return f'<details class="rests"><summary>{short}</summary>{lines}</details>'


def calls(call):
    """The tool an effect calls, and what the settings give it beside the item's own fields: a yes is to these too."""
    return (f'<p class="meta">{e("The tool " + call["tool"] + " at " + call["at"] + " is given each of these fields" + (", and what the settings fix:" if call["fixed"] else "."))}</p>'
            + (fields(call["fixed"]) if call["fixed"] else "")) if call else ""


def card(home, token, item, apps):
    """One item that is the owner's to answer: its application, the question, what is suggested, what it is about, and the answers. A yes is
    to the exact content, so all of that is there: an effect's words in full, anything else folded."""
    named, about, rest = "", "", ""
    need, one, sent, call = item["need"], item.get("suggestion"), service.sending(home, item, apps), service.calling(home, item, apps)
    if item.get("hand"):
        about = posting(item["hand"])
    elif item.get("unsure"):
        about = doubted(item["unsure"])
    elif sent:
        about = (f'<p class="meta">{e(bound(sent))}</p><pre class="sent">{e(sent["words"])}</pre>' + (f'<p class="meta">{e(sent["more"])}</p>' if sent["more"] else "")
                 + (f'<p class="meta">These fields are sent too:</p>{fields(sent["rest"])}' if sent["whole"] and sent["rest"] else ""))
    elif call:
        about = fields(item["content"]) + calls(call)
    else:
        yes = any(option["label"] in (service.APPROVE, service.NOW, service.AGAIN) for option in need["options"])
        named = service.title(item)
        rest = two_lines(item, named) + (f"<details><summary>All of it</summary>{fields(item['content'])}</details>" if yes or len(named) > 120 else "")
    head = f'<h2 title="{e(named)}">{cut(named, 120)}</h2><p>{e(need["ask"])}</p>' if named else f'<h2>{e(need["ask"])}</h2>'
    change = f' · <a href="{e(service.linked(item["ref"]) or "/?item=" + item["id"])}" rel="noreferrer noopener">The change</a>' if item["kind"] == "pull-request" else ""
    return (f'<section class="wanted"><p class="meta">{figure("window", "app", 18)}{e(item["app"])}</p>{head}{careful(one)}{noted(need)}{about}{based(item)}{suggested(one)}{answers(token, item, need, one)}{rest}'
            f'<p><a href="/?item={e(item["id"])}" aria-label="{e("Details: " + called(item))}">Details</a>{change}</p></section>')


def queue(token, items):
    """What goes on by itself, folded: each with the one line that says why, and a small no where one is taken."""
    def row(item):
        there = "".join(f' <a href="{e(address)}" rel="noreferrer noopener">{e(address)}</a>' for address in item["need"]["there"])
        return f'<li><a href="/?item={e(item["id"])}">{cut(service.title(item), 80) or e(item["kind"])}</a> <small>{e(item["app"])}</small><br>{e(item["need"]["ask"])}{there}{answers(token, item, item["need"])}</li>'
    return f'<details class="queue"><summary>Goes on by itself ({len(items)})</summary><ul>{"".join(row(item) for item in items)}</ul></details>' if items else ""


def needing(home, token, items, app=""):
    """What needs the owner, as cards, the most important first, and under them how often the suggestions agreed with them and what goes on by itself. With nothing to answer, what is at work now."""
    apps = run.applications(home)
    cards = "".join(card(home, token, item, apps) for item in items if item["need"]["yours"])
    if not cards:
        work = ", ".join(f'{one["job"]} of {one["app"]} since {moment(one["since"], short=True)}' for one in service.doing(home) if not app or one["app"] == app)
        cards = f'<h2>Nothing needs you</h2><p class="meta">{e("At work now: " + work if work else "Nothing is at work now")}.</p>'
    told = "<br>".join(e(line) for line in service.suggestion_lines(service.suggestions(home, app or None)))
    return cards + (f'<p class="meta"><small>{told}</small></p>' if told else "") + queue(token, [item for item in items if not item["need"]["yours"]])


def outcome(token, told, did):
    """What came of the last answer, in a box coloured by how it went: what was done and to which item, what happens
    next, where it can be seen, a way back where there is one, and in one line whether it was right."""
    item, link = told["item"], f' <a href="{e(told["place"])}" rel="noreferrer noopener">See it</a>' if told["place"] else ""
    asked = item is not None and did in ("approve", "reject") and told["tone"] != "bad" and "verdict" not in item and item["status"] not in service.OPEN and judged(item, False)
    title = f' <a href="/?item={e(item["id"])}">{cut(service.title(item), 80) or e(item["kind"])}</a>' if item else ""
    return (f'<div class="came {told["tone"]}" role="status"><p><b>{e(told["done"])}</b>{title}</p><p>{e(told["next"])}{link}</p>'
            f'{undoing(token, item) if told["undo"] else ""}{asking_anew(token, item) if told.get("anew") else ""}{judging(token, item) if asked else ""}</div>')


TECHNICAL = ("branch", "commit", "tested", "base", "paths", "for", "failure", "alone")   # what of a proposal's content is for whoever looks closer


LONG = 600   # characters of an asking's or an engine's words that are shown without being opened


def folded(name, words, body):
    """A text under its name, closed until it is opened where its words are long."""
    return f"<details><summary>{e(name)}</summary>{body}</details>" if len(words) > LONG else f"<h3>{e(name)}</h3>{body}"


def measured(apps, item):
    """What of a change's content Nyx itself measured: the paths it changes, how its tests ended and its proof. Only a job that makes
    pull requests goes through Nyx's own coding flow, which writes these; {} for anything else, whose fields are all its engine's."""
    config = service.settings(apps, item["app"])
    made = item["kind"] == "pull-request" and config is not None and "pull-request" in config["jobs"].get(item["job"], {}).get("makes", ())
    return {name: item["content"][name] for name in ("paths", "tests", "proof") if name in item["content"]} if made else {}


def whole(home, token, item, under=None, told_already=()):
    """One item in full: its question and its answers first, then what it is, then folded its technical details, the
    change and how Nyx got here. `under` is the title of the piece of work it is shown in: that title is not said again,
    nor what the steps `told_already` say, and the change stands in a column of its own."""
    apps, is_open = run.applications(home), item["status"] in service.OPEN
    plain = lambda words: " ".join(words.split())
    again = under is not None and plain(service.title(item)) == plain(under)
    hand, unsure = service.handing(home, item), service.doubting(home, item, apps)
    sent, change, verdict = None if hand else service.sending(home, item, apps), service.change(home, item) if under is None else None, item.get("verdict")
    need = service.need(home, item, apps) if service.asks_something(home, item, apps) else None
    if need:
        there = "".join(f' <a href="{e(address)}" rel="noreferrer noopener">{e(address)}</a>' for address in need["there"])
        one = suggest.of(home, item, apps, need)
        head = f'<h2>{e(need["ask"])}{there}</h2>{careful(one)}{noted(need)}{based(item)}{suggested(one)}{answers(token, item, need, one)}' + (f'<p><small>{e(service.OWN)}.</small></p>' if item["job"] == service.nyx.MONITOR and not service.set_aside(item) else "")
    else:
        withdraw = button("reject", token, service.WITHDRAW, "", f"Withdraw: {called(item)}", id=item["id"]) if service.can_withdraw(home, item, apps) else ""
        size = "h2" if under is None else "h3"
        heading = "" if again else f'<{size}>{cut(service.title(item), 120) or e(item["kind"])}</{size}>'
        said = "" if under is not None and any(item["reason"] in f"{what} {more}" for _, what, more in told_already) else f'<p>{e(item["reason"])}</p>'
        head = f'{heading}{said}{undoing(token, item) if service.undoable(home, item, apps) else ""}{asking_anew(token, item) if service.can_ask_anew(home, item, apps) else ""}{withdraw}'
    told = "Judged " + verdict["verdict"] + " by " + verdict["who"] + (": " + verdict["why"] if verdict["why"] else "") + "." if verdict else ""
    asks = judging(token, item, told + " Say again:" if told else "Was this right?") if judged(item, sent is not None or service.effect(home, item)) else f"<p><small>{e(told)}</small></p>" if told else ""
    where = f'<p><a href="{e(item["ref"])}" rel="noreferrer noopener">{e(item["ref"])}</a></p>' if service.linked(item["ref"]) else ""
    seen = f" · found {item['times']} time(s){', and no longer' if item['over'] else ''}" if "times" in item else ""
    named = f"<p><b>{cut(service.title(item), 120)}</b></p>" if need and not sent and service.title(item) and not again else ""
    call = service.calling(home, item, apps) if is_open or item["status"] == run.DRAFT else None
    def content():
        """What it holds that is no detail: what Nyx measured under a name of its own, and an engine's words said to be its."""
        nyxs = {name: value for name, value in measured(apps, item).items() if name != "paths"}
        left = {name: value for name, value in item["content"].items() if name not in TECHNICAL and name not in nyxs and not (name == "title" and isinstance(value, str) and len(value) <= 120)}
        why, theirs = str(left.get("why", "")), ""
        if service.set_aside(item) and why:   # what its engine wrote last, and behind it how often it ended so, which Nyx counted
            theirs, _, counted = why.rpartition("; so it ended ")
            theirs, left = theirs or why, {name: value for name, value in left.items() if name != "why"} | ({"why": f"it ended {counted}"} if theirs else {})
        if again and set(left) == {"text"} and plain(str(left["text"])) == plain(service.title(item)) and len(service.title(item)) <= 120:   # the title over it says all of it, uncut
            return ""
        return (folded("What its engine wrote last", theirs, f"<p>{e(theirs)}</p>") if theirs else "") + (f"<h3>What Nyx measured</h3>{fields(nyxs)}" if nyxs else "") + (folded("What Nyx found" if item["job"] == service.nyx.MONITOR else "What its engine wrote", str(left), fields(left)) if left else "")
    what = posting(hand) if hand else doubted(unsure) if unsure else letter(item, sent) if sent else fields(item["content"]) + calls(call) if call else named + content()
    technical = fields({"kind": item["kind"], "job": item["job"], "state": item["status"], "why": item["reason"], "fingerprint": f'{item["fingerprint"][:16]}: a yes is for this content only',
                        **({"reference": item["ref"]} if item["ref"] else {}), **{name: item["content"][name] for name in TECHNICAL if name in item["content"]}})
    lines = "".join(f"<tr><td class=at>{e(moment(line.get('ts')))}</td><td>{loose(str(line.get('stage', '')))}</td><td>{loose(str(line.get('result', '') or line.get('by', '')))}</td>"
                    f"<td>{loose(str(line.get('reason', '')) if line.get('reason') != line.get('result') else '')}</td></tr>" for line in service.timeline(home, item["id"]))
    as_case, no_case = service.case(home, item["id"]) if verdict else (None, "")
    rounds = "".join(f"<p>{e(line)}</p>" for line in service.rounds_told(item))
    asked = f"<h3>Changes asked for</h3>{rounds}" if rounds else ""
    asked += "".join(f"<p>{e(line)}</p>" for line in service.instead_told(item))
    merge = f"<p>{e(service.merge_words(item))}</p>" if service.merge_words(item) else ""
    shares = "".join(f"<p>{e(line)}</p>" for line in item.get("shares_told", ()))
    by = f'<p class="meta">{e(item["app"])} · {e(item["job"])} · {e(moment(item["made"]))}{seen}</p>' if under is None or seen else ""
    fold = lambda name, body: f"<details><summary>{e(name)}</summary>{body}</details>" if body else ""
    return (f'{head}{asks}{by}{asked}{merge}{shares}{where}{what}'
            f'{fold("Technical details", technical)}{fold("The change", changed(change) if change else "")}{fold("How Nyx got here", f"<table>{lines}</table>" if lines else "")}'
            f'{fold("As a case for .nyx/cases/" + item["job"] + ".toml", "<pre>" + e(as_case) + "</pre>" if as_case else f"<p>No case can be made of it: {e(no_case)}.</p>" if no_case else "")}')


def bound(sent):
    """Where an effect goes, what it answers and its subject, in one line."""
    return " · ".join(part for part in (f'to {sent["to"]}', f'an answer to {sent["reply_to"]}' if sent["reply_to"] else "", f'subject: {sent["subject"]}' if sent["subject"] else "") if part)


def letter(item, sent):
    """An effect as it is sent: where it goes, its words with the disclosure line in a box, how long it is, then its other fields."""
    head = "What is sent" if item["status"] in (*service.OPEN, run.DRAFT) else "Its words, with the output's disclosure line as it is now"
    where = bound(sent)
    size = f'{sent["length"]} characters' if sent["most"] is None else f'{sent["length"]} of {sent["most"]} characters'
    given = "<p class=meta>This connector is given these fields too.</p>" if sent["whole"] else ""
    return (f'<h3>{e(head)}</h3><p class="meta">{e(where)}</p><pre class="sent">{e(sent["words"])}</pre><p class="meta">{size}</p>'
            + (f'<p class="meta">{e(sent["more"])}</p>' if sent["more"] else "")
            + (f'<h3>Why</h3>{given}{fields(sent["rest"])}' if sent["rest"] else ""))


def posting(hand):
    """What a person posts by hand: where, as a plain link, and each field in a box of its own to copy."""
    return (f'<p>Open <a href="{e(hand["address"])}" rel="noreferrer noopener">{e(hand["address"])}</a> and post it there. One click in a box selects all of it, to copy.</p>'
            + "".join(f'<h4>{e(name)}</h4><pre class="sent copy">{e(words)}</pre>' for name, words in hand["fields"]))


def doubted(unsure):
    """What may have been sent, or may still be there: its address where one is known, and each field in full."""
    place = f'<p>It would be at <a href="{e(unsure["place"])}" rel="noreferrer noopener">{e(unsure["place"])}</a></p>' if unsure["place"] else ""
    return place + "<h3>Its exact words</h3>" + "".join(f'<h4>{e(name)}</h4><pre class="sent">{e(words)}</pre>' for name, words in unsure["fields"])


def rewording(token, item):
    """The form that changes an effect's words. A browser drops the first line break of a textarea, so one stands before the words."""
    hidden = "".join(f'<input type="hidden" name="{name}" value="{e(value)}">' for name, value in (("token", token), ("id", item["id"]), ("fingerprint", item["fingerprint"])))
    return (f'<details><summary>Change the words</summary><form class="ask" method="post" action="/edit">{hidden}'
            f'<label>The words, without the disclosure line<textarea name="text" required>\n{e(item["content"]["text"])}</textarea></label><button aria-label="{e("Keep these words: " + called(item))}">Keep these words</button></form></details>')


def another_way(token, item):
    """The form that asks for a waiting plan another way, in the person's own words."""
    hidden = "".join(f'<input type="hidden" name="{name}" value="{e(value)}">' for name, value in (("token", token), ("id", item["id"]), ("fingerprint", item["fingerprint"])))
    return (f'<details class="whole"><summary>{e(service.INSTEAD)}</summary><form class="ask" method="post" action="/instead">{hidden}'
            f'<label>How it is to be done, in your words<textarea name="text" maxlength="{service.ASKED}" required></textarea></label><button aria-label="{e("Ask for it this way: " + called(item))}">Ask for it this way</button></form></details>')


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


def beside(change, shut, opens, shuts):
    """The change in its column, which folds to a strip and opens again by the one button that stands at its top in both: SCRIPT does so at once and keeps it for the next piece of work, and without it the button is a link to the page as it is then."""
    return (f'<aside aria-label="The change"{" class=shut" if shut else ""}><h3><span>The change</span><a class="fold" href="{e(opens if shut else shuts)}" aria-label="The change" aria-expanded="{"false" if shut else "true"}" title="{"Show" if shut else "Fold away"}">'
            f'<svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true"><rect x="2.5" y="3.5" width="15" height="13" rx="2.5"/><path d="M12.5 3.5v13"/></svg></a></h3>{changed(change)}</aside>')


WIDE, HIGH, PILL, LOW, ACROSS, DOWN, LANE, EDGE, WINDOW = 240, 108, 208, 44, 76, 18, 14, 14, 1215   # a job's card, a smaller pill, the room between, a passing line's lane, and what a window of 1280 has room for
TAGS = 25   # a row of tags on a card
CLOSE = (212, 160, 56)   # a card, a pill and the room between where the picture would else be wider than that


def drawn(one, token, chosen=""):
    """One application's jobs as a picture: what they read on the left, what they make on the right, each job a card
    with its state. Laid out in columns; a line that passes a column gets a lane of its own there, so no line runs
    under a card. Drawn as SVG with no script; a card holds plain text and one button."""
    if "problem" in one:
        return f'<span class="chip" title="{e(one["problem"])}"><span class="dot wrong"></span>{e(one["app"])}: {e(one["problem"][:60])}{"…" if len(one["problem"]) > 60 else ""}</span>'
    if not one["nodes"]:
        return f'<span class="chip"><span class="dot"></span>{e(one["app"])}: No job is enabled.</span>'
    nodes = {node["id"]: node for node in one["nodes"]}
    columns, chains = {}, []
    for node in one["nodes"]:
        columns.setdefault(node["column"], []).append(node["id"])
    back = [(a, b) for a, b in one["edges"] if nodes[b]["column"] <= nodes[a]["column"]]   # jobs that read each other: such a line goes round the cards
    for number, (a, b) in enumerate([edge for edge in one["edges"] if edge not in back]):   # a line across several columns passes each one in between through a lane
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
    def tall(slot):
        if slot.startswith("lane/") or nodes[slot]["kind"] != "job":
            return LANE if slot.startswith("lane/") else LOW
        one = nodes[slot]   # a row more where its engine and mode, or its three counts, don't fit beside each other: no count is ever hidden by the card's edge
        return HIGH + TAGS * ((len(one["engine"] or "") + len(one["mode"]) > 24) + all(one[name] for name in ("open", "right", "wrong")))
    height = max(sum(tall(slot) + DOWN for slot in column) for column in columns.values()) + DOWN + 2 * EDGE
    jobs_in = {column: any(slot.startswith("lane/") or nodes[slot]["kind"] == "job" for slot in slots) for column, slots in columns.items()}   # any other column holds pills alone
    for job, pill, apart in ((WIDE, PILL, ACROSS), (WIDE, PILL, CLOSE[2]), CLOSE):   # closer, then narrower, where that makes the picture fit
        width = sum(job if jobs_in[column] else pill for column in across) + apart * (len(across) - 1) + 2 * EDGE
        if width <= WINDOW:
            break
    place, left = {}, EDGE
    for column in across:
        slots, broad = columns[column], job if jobs_in[column] else pill
        y = (height - sum(tall(slot) + DOWN for slot in slots) + DOWN) / 2
        for slot in slots:
            wide = job if slot.startswith("lane/") or nodes[slot]["kind"] == "job" else pill
            place[slot] = (left + (broad - wide if slot in nodes and nodes[slot]["kind"] == "reading" else 0), y, wide, tall(slot))
            y += tall(slot) + DOWN
        left += broad + apart
    under = height
    height += LANE * len(back)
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
    def round_(number, a, b):   # out into the room right of one card, down below all of them, and up in the room left of the other
        (x, y, w, h), (left, top, _, deep) = place[a], place[b]
        out, low, into, end = min(x + w + 12 + 4 * number, width - 4), under + LANE * number, max(left - 16 - 4 * number, 4), top + deep / 2
        return f'<path class="edge live" marker-end="url(#tip-live)" d="M{x + w:.0f},{y + h / 2:.0f} H{out:.0f} V{low:.0f} H{into:.0f} V{end:.0f} H{left - 4:.0f}"/>'
    listed, around = [], {"reading": [], "": []}   # the jobs under each other, and what is read and made, for a window too narrow for the picture
    def card(node):
        x, y, w, h = place[node["id"]]
        if node["kind"] != "job":
            word = node["note"]
            inside = f'<b>{e(node["name"])}</b><small title="{e(word)}">{e(word)}</small>'
        else:
            state = STANDS.get(node["state"], "wrong")
            word = f"rests until {run.begins_again()}" if node["state"] == "resting" else node["problem"] or node["state"] in LATELY and service.lately(node) or node["state"]
            waiting = f'<span class="tag open">{node["open"]} open</span>' if node["open"] else ""
            waiting += "".join(f'<span class="tag {name}">{node[name]} {name}</span>' for name in ("right", "wrong") if node[name])   # its record, by people's word
            press = button("run", token, "Run", "run", "Run " + node["name"] + " now", app=one["app"], job=node["name"])
            inside = (f'<b>{e(node["name"])}</b><small>{e(node["schedule"]).replace("_", " ")}</small>'
                      f'<p class="now"><span class="dot {state}"></span><span class="word" title="{e(word)}">{e(word[:60])}</span><span class="when">{e(moment(node["ran"], short=True))}</span></p>'
                      f'<p class="tags"><span class="tag">{e(node["engine"] or (service.SPENT.search(node["problem"])[1] if node["state"] == "resting" else "no engine"))}</span><span class="tag mode">{e(node["mode"])}</span>{waiting}</p>')
        where = "/?" + urllib.parse.urlencode({"app": one["app"], "box": node["id"]})   # a click on a box shows it in full, below
        mark = " on" if chosen == one["app"] + "/" + node["id"] else ""
        if node["kind"] == "job":
            listed.append(f'<div class="agent">{press}<a href="{e(where)}"><div class="in job">{inside}</div></a></div>')
            inside = press + inside
        else:
            around["reading" if node["kind"] == "reading" else ""].append(f'<a class="chip" href="{e(where)}">{e(node["name"])}</a>')
        dim = " shadow" if node.get("mode") == "shadow" else ""   # a job that does nothing on its own looks it
        return (f'<a class="box{mark}{" dim" if dim else ""}" href="{e(where)}"><title>{e(node["name"])}: details{e(" · " + word) if word else ""}</title>'   # what a pointer over the card is told: the whole of what may end in an ellipsis on it
                f'<rect class="card {node["kind"]}{dim}" x="{x:.0f}" y="{y:.0f}" width="{w}" height="{h}" rx="{14 if node["kind"] == "job" else h / 2:.0f}"/>'
                f'<foreignObject x="{x:.0f}" y="{y:.0f}" width="{w}" height="{h}"><div class="in {node["kind"]}">{inside}</div></foreignObject></a>')
    tip = lambda name: f'<marker id="{name}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path class="{name}" d="M1,1 L9,5 L1,9 z"/></marker>'
    drawn = "".join(card(node) for node in one["nodes"])
    round_it = "".join(f'<p class="offs">{name} {"".join(links)}</p>' for name, links in (("Reads", around["reading"]), ("Makes", around[""])) if links)
    return (f'<section class="flow"><h3>{e(one["app"])}</h3><div class="agents listed">{"".join(listed)}{round_it}</div><div class="scroll drawn"><svg viewBox="0 0 {width} {height:.0f}" width="{width}" height="{height:.0f}" role="img" aria-label="the jobs of {e(one["app"])}">'
            f'<defs>{tip("tip")}{tip("tip-live")}</defs>{"".join(line(chain) for chain in chains)}{"".join(round_(number, a, b) for number, (a, b) in enumerate(back))}{drawn}</svg></div></section>')


def system(told):
    """Everything involved and where it is, as one picture: the owner and this computer's Nyx in the middle, the
    applications it looks after on the left, the code hosts and their chiefs on the right, the engines below."""
    nyx, apps, engines_shown = told["nyx"], told["applications"], told["engines"]
    hosts = [one for one in apps if one["host"]]
    W, GAP, LEFT, MID, RIGHT, TOP, ROW = 300, 14, 10, 455, 900, 150, 5   # as wide as a window of 1280 shows; at most ROW engines beside each other
    place, cards, lines, listed = {}, [], [], {}
    def card(key, x, y, h, kind, title, rows, state="fine", role="nyx", drawn="shield", W=W):
        place[key] = (x, y, W, h)
        inside = figure(drawn, role) + (f'<b><span class="dot {state}"></span>{e(title)}</b>' if state else f"<b>{e(title)}</b>") + "".join(f'<small title="{re.sub("<[^>]*>", "", row)}">{row}</small>' for row in rows if row)   # a row is escaped already; without its marks it is its own title
        listed[key] = f'<div class="agent"><div class="in sys">{inside}</div></div>'
        cards.append(f'<rect class="card {kind} r-{role}" x="{x}" y="{y}" width="{W}" height="{h}" rx="14"/><foreignObject x="{x}" y="{y}" width="{W}" height="{h}"><div class="in sys">{inside}</div></foreignObject>')
    def wire(a, b, text="", side="across"):
        ax, ay, aw, ah = place[a]; bx, by, bw, bh = place[b]
        if side == "down":
            x1, y1, x2, y2 = ax + aw / 2, ay + ah, bx + bw / 2, by
            path = f"M{x1:.0f},{y1:.0f} C{x1:.0f},{(y1 + y2) / 2:.0f} {x2:.0f},{(y1 + y2) / 2:.0f} {x2:.0f},{y2 - 4:.0f}"
        else:
            x1, y1, x2, y2 = ax + aw, ay + ah / 2, bx, by + bh / 2
            path = f"M{x1:.0f},{y1:.0f} C{(x1 + x2) / 2:.0f},{y1:.0f} {(x1 + x2) / 2:.0f},{y2:.0f} {x2 - 4:.0f},{y2:.0f}"
        lines.append(f'<path class="edge" marker-end="url(#tip)" d="{path}"/>')
        if text:
            lx, ly = ((x1 + x2) / 2 + 8, (y1 + y2) / 2 + 4) if side == "down" else ((x1 + x2) / 2, min(y1, y2) - 8)
            lines.append(f'<text class="lab" x="{lx:.0f}" y="{ly:.0f}" text-anchor="{"start" if side == "down" else "middle"}">{e(text)}</text>')
    doing = nyx["doing"]   # one job at most for each application
    card("owner", MID, 20, 64, "target", f'Owner: {nyx["owner"] or "not named"}', ["says yes or no · can stop everything"], "", "people", "person")
    card("nyx", MID, TOP, 176, "nyx", "Nyx", [f'page <code>{e(nyx["page"])}</code> · terminal <code>nyx</code>' if nyx["page"] else "",
         f'<b>working: {e(", ".join(one["app"] + " · " + one["job"] for one in doing))}</b>' if doing else f'idle · last ran {e(moment(nyx["last"]) or "never")}',
         "stopped: " + e(nyx["stop"]) if nyx["stop"] else "halted alone: " + e(", ".join(nyx["alone"])) if nyx["alone"] else "not stopped", "ledger verified" if nyx["ledger"] else "LEDGER BROKEN",
         f'record <code>{e(nyx["data"])}</code>', f'settings <code>{e(nyx["settings"])}</code>'], "wrong" if nyx["stop"] or not nyx["ledger"] else "busy" if doing else "fine")
    wire("owner", "nyx", "the page and the terminal", "down")
    y = TOP
    for one in apps:
        card(f'app/{one["name"]}', LEFT, y, 88, "job", one["name"], [e(one["repo"]) or "no repository named", f'<code>{e(one["where"])}</code>',
             e(one["problem"]) if not one["usable"] else f'{one["jobs"]} agent{"" if one["jobs"] == 1 else "s"} · tests {"run here" if one["tests"] else "not run here"}'], "fine" if one["usable"] else "wrong", "app", "window")
        wire(f'app/{one["name"]}', "nyx", "" if y > TOP else "reads .nyx · runs tests")
        y += 88 + GAP
    left = y
    y = TOP
    for one in hosts:
        card(f'host/{one["name"]}', RIGHT, y, 76, "target", f'{one["host"]}: {one["repo"]}', ["issues · pull requests on nyx/* branches", "Nyx opens there" if one["proposals"] else "not allowed yet in host.toml"],
             "fine" if one["proposals"] else "idle", "outside", "branch")
        wire("nyx", f'host/{one["name"]}', "" if y > TOP else "issues · pull requests")
        y += 76 + GAP
    if hosts:
        card("chief", RIGHT, 20, 64, "chief", "Chief", ["reviews · fixes · merges, at the code host"], "", "people", "chief")
        wire("chief", f'host/{hosts[0]["name"]}', "", "down")
    low = max(left, y, TOP + 176) + 64
    beside = max(min(len(engines_shown), ROW), 1)
    each = min(W, (RIGHT + W - LEFT + 20) // beside - 20)
    for at, one in enumerate(engines_shown):
        x = MID + W / 2 - (beside * (each + 20) - 20) / 2 + at % ROW * (each + 20)
        card(f'engine/{one["name"]}', round(x), low + at // ROW * (104 + 2 * GAP), 104, "job", one["name"], [f'{e(one["kind"])} · {e(one["runs"])} · <code>{e(one["where"])}</code>', e(one["model"]),
             "does: " + e(", ".join(one["jobs"])) if one["jobs"] else "no agent uses it", "" if one["ready"] else "can not be started"], "fine" if one["ready"] else "wrong", "engine", "core", each)
        wire("nyx", f'engine/{one["name"]}', "task down · answer up" if one is engines_shown[0] else "", "down")
    width = max([px + pw for px, py, pw, ph in place.values()]) + 10
    shift = -min(0, min(px for px, py, pw, ph in place.values()) - 10)
    height = max(py + ph for px, py, pw, ph in place.values()) + 20
    tip = '<marker id="tip" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path class="tip" d="M1,1 L9,5 L1,9 z"/></marker>'
    order = sorted(listed, key=lambda key: ("owner", "nyx", "app", "engine", "host", "chief").index(key.split("/")[0]))   # where a window is too narrow for the picture, its cards under each other
    return (f'<div class="agents listed">{"".join(listed[key] for key in order)}</div><div class="scroll drawn"><svg class="topo" viewBox="{-shift:.0f} 0 {width + shift:.0f} {height:.0f}" width="{width + shift:.0f}" height="{height:.0f}" role="img" aria-label="what is involved, and where">'
            f'<defs>{tip}</defs>{"".join(lines)}{"".join(cards)}</svg></div>')


def took(seconds):
    """How long something took, in words; nothing when it isn't known."""
    return "" if seconds is None else f"{seconds:.0f} s" if seconds < 90 else f"{seconds / 60:.0f} min" if seconds < 5400 else f"{seconds / 3600:.1f} h"


def timeline(found, now, span=86400):
    """The last day, one row for each agent: a bar for each run, where it was and as long as it took."""
    LEFT, WIDE, ROW, TOP = 150, 820, 26, 22
    start, height = now - span, TOP + ROW * len(found) + 6
    def x(at):
        return LEFT + max(0.0, min(1.0, (at - start) / span)) * WIDE
    hours = [at for at in range(int(start // 10800 + 1) * 10800, int(now) + 1, 10800)]
    ticks = "".join(f'<line class="tick" x1="{x(at):.0f}" y1="{TOP - 4}" x2="{x(at):.0f}" y2="{height}"/><text class="hour" x="{x(at):.0f}" y="12" text-anchor="middle">{time.strftime("%H:%M", time.localtime(at))}</text>' for at in hours)
    rows = []
    for at, agent in enumerate(found):
        y = TOP + ROW * at
        bars = []
        for ran in agent["runs"]:
            if ran["at"] < start:
                continue
            begun = ran["at"] - (ran["took"] or 0)
            words = f'{moment(ran["at"], short=True)} · {took(ran["took"]) or "how long is not known"} · {CAME[ran["came"]][1]}'
            bars.append(f'<rect class="bar {CAME[ran["came"]][0]}" x="{min(x(begun), LEFT + WIDE - 4):.1f}" y="{y + 5}" width="{max(4.0, x(ran["at"]) - x(begun)):.1f}" height="{ROW - 10}" rx="3"><title>{e(words)}</title></rect>')
        if agent["since"]:
            bars.append(f'<rect class="bar busy" x="{min(x(agent["since"]), LEFT + WIDE - 4):.1f}" y="{y + 5}" width="{max(4.0, x(now) - x(agent["since"])):.1f}" height="{ROW - 10}" rx="3"><title>working since {e(moment(agent["since"], short=True))}</title></rect>')
        rows.append(f'<text class="who" x="{LEFT - 12}" y="{y + ROW / 2 + 4:.0f}" text-anchor="end"><title>{e(agent["job"])}</title>{e(agent["job"] if len(agent["job"]) <= 18 else agent["job"][:17] + "…")}</text><line class="lane" x1="{LEFT}" y1="{y + ROW / 2:.0f}" x2="{LEFT + WIDE}" y2="{y + ROW / 2:.0f}"/>{"".join(bars)}')
    return (f'<div class="scroll"><svg class="timeline" viewBox="0 0 {LEFT + WIDE + 20} {height}" width="{LEFT + WIDE + 20}" height="{height}" role="img" aria-label="the runs of the last day">{ticks}{"".join(rows)}</svg></div>')


def commits(found, opened):
    """The newest commits of every application's main branch and who made each; one of them in full when it is opened."""
    def row(one):
        where = "/?" + urllib.parse.urlencode({"view": "changes", "app": one["app"], "commit": one["commit"]})
        who = f'<span class="tag by-{one["kind"]}">{loose("agent · " + one["who"] if one["kind"] == "agent" else "merge · " + one["who"] if one["kind"] == "merge" else one["who"])}</span>'
        return (f'<tr><td class=at>{e(moment(one["at"]))}</td><td>{loose(one["app"])}</td><td>{who}{" <small>with " + loose(one["with"]) + "</small>" if one["with"] else ""}</td>'
                f'<td><a href="{e(where)}">{cut(one["subject"], 110, loose) or "no subject"}</a></td><td><code>{e(one["commit"][:7])}</code></td></tr>')
    shown = "" if opened is None else (f'<h3>{e(opened["app"])} · {e(opened["commit"][:10])}</h3><pre class="said">{e(opened["text"])}</pre>'
                                       + ("<p class=meta>Cut here: the rest is in git.</p>" if opened["cut"] else ""))
    return (shown + f'<h3>What changed on the main branch, and who changed it</h3><p class="meta">An agent\'s commit is one Nyx made of what a coding engine changed. Every other commit is listed under the name it carries, with whoever it names as working with them.</p>'
            + ("<table>" + "".join(row(one) for one in found) + "</table>" if found else "<p class=meta>No application can be read.</p>"))


def crew(found, lines, said=None):
    """Every agent as a card: what it is for, who does its work, what it is doing, and what became of what it made."""
    def one(agent):
        dot = STANDS.get(agent["state"], "wrong")
        word = f'working since {moment(agent["since"], short=True)}' if agent["state"] == "working" else f"rests until {run.begins_again()}" if agent["state"] == "resting" else agent["state"]
        record = agent["record"]
        tags = "".join(f'<span class="tag {name}">{record[name]} {label}</span>' for name, label in (("right", "right"), ("wrong", "wrong"), ("open", "open"), ("unjudged", "not judged"), ("refused", "refused")) if record.get(name))
        where = "/?" + urllib.parse.urlencode({"app": agent["app"], "box": "job/" + agent["job"]})
        runs = "".join(f'<span class="dot {CAME[ran["came"]][0]}" title="{CAME[ran["came"]][1]}{" · " + took(ran["took"]) if took(ran["took"]) else ""}"></span>' for ran in agent["runs"][-12:])   # its last runs, oldest first
        last = took(agent["runs"][-1]["took"]) if agent["runs"] and agent["runs"][-1]["at"] >= (agent["ran"] or 0) else ""   # only of the run the line is about: one that found nothing new is not in the list
        review, ended = service.review_words(agent["review"]), service.ends_shown(agent["ends"])
        return (f'<a class="agent" href="{e(where)}"><span class="state"><span class="dot {dot}"></span>{e(word)}</span>{figure("robot", "nyx")}<b>{e(agent["job"])}</b> <small>{e(agent["app"])}</small>'
                f'<p>{e(agent["purpose"])}</p><p><small>engine</small> {e(agent["engine"] or service.SPENT.search(agent["problem"])[1] if agent["state"] == "resting" else service.by_words(agent))} · <small>{e(agent["mode"])} · {e(agent["schedule"]).replace("_", " ")}</small></p>'
                f'<p><small>reads</small> {e(", ".join(agent["reads"]))} <small>makes</small> {e(", ".join(agent["makes"]))}</p>'
                f'<p><small>last run</small> {e(moment(agent["ran"]) or "never")}{" · took " + last if last else ""}{"" if agent["state"] == "resting" and service.resting(agent["last"]) else e(" · " + service.lately(agent))}</p><p class="tags">{tags or "<small>no record yet</small>"}<span class="when">{runs}</span></p>'
                + (f"<p><small>ended</small> {e(ended)} in the last {service.WEEK_OF_ENDS} days</p>" if ended else "") + (f"<p><small>lessons</small> not tried with the engine or model it has now: lesson {e(', '.join(agent['lessons_untried']))}</p>" if agent["lessons_untried"] else "")
                + (f"<p><small>review</small> {e(review)}</p>" if review else "") + "</a>")
    rows = "".join(f"<tr><td class=at>{e(moment(line.get('ts')))}</td><td>{loose(str(line.get('app', '')))}</td><td>{loose(str(line.get('job', '')))}</td><td>{loose(str(line.get('stage', '')))}</td>"
                   f"<td>{loose(str(line.get('kind', '')))}</td><td>{loose(str(line.get('result', '') or line.get('by', '')))}</td><td>{loose(str(line.get('reason', '')) if line.get('reason') != line.get('result') else '')}</td></tr>" for line in lines)
    def told(agent, one):
        where = "/?" + urllib.parse.urlencode({"view": "agents", "app": agent["app"], "out": one["name"]})
        return f'<a class="chip" href="{e(where)}"><span class="dot {"busy" if one["live"] else ""}"></span>{e(agent["job"])} · {e(moment(one["at"]))}{" · being written" if one["live"] else ""}</a>'
    outputs = "".join(told(agent, one) for agent in found for one in agent["outputs"])
    opened = "" if said is None else (f'<h3>What the coding engine said: {e(said["name"])}{" · being written now" if said["live"] else " · " + e(moment(said["at"]))}</h3>'
                                      + ("<p class=meta>Only its end is shown; the file has all of it.</p>" if said["cut"] else "") + f'<pre class="said">{e(said["text"]) or "nothing yet"}</pre>')
    rests = {}
    for agent in found:
        if agent["state"] == "resting": rests.setdefault(service.resting(agent["problem"]), []).append(agent["job"])
    waits = "".join(f'<p class="said">{e(why)} Until then {e(jobs[0] + " waits" if len(jobs) == 1 else ", ".join(jobs[:-1]) + " and " + jobs[-1] + " wait")}.</p>' for why, jobs in rests.items())   # said once, over all it is about
    return (opened + waits + (f'<h3>The last day</h3>{timeline(found, time.time())}' if found else "")
            + f'<h3>Agents</h3><div class="agents">{"".join(one(agent) for agent in found) or "<p class=meta>No agent is enabled.</p>"}</div>'
            + (f'<h3>What the coding engines said</h3><p class="offs">{outputs}</p>' if outputs else "") +
            f'<h3>What they last did</h3>{"<table>" + rows + "</table>" if rows else "<p class=meta>Nothing recorded yet.</p>"}')


LESSON = {"proposed": "waits for the owner: nyx lesson <id> tell", "told": "the owner said: tell", "retired": "retired by the owner", "expired": "expired: its instructions changed, or it grew old"}


def boxed(box):
    """One box of the picture in full, as the page's main part."""
    def word(one):
        verdict = one.get("verdict")
        return f'<span class="tag {e(verdict["verdict"])}">{e(verdict["verdict"])}</span> {e(verdict["why"])}<br>' if verdict else ""
    listed = "".join(f'<a href="/?item={e(one["id"])}">{cut(service.title(one), 90) or e(one["kind"])}<br><small>{word(one)}{e(one["status"])} · {e(one["kind"])} · {e(moment(one["changed"]))}</small></a>' for one in box["items"])
    items = f'<h3>What it made, the judged first</h3><nav class="list">{listed}</nav>' if listed else '<h3>Lately</h3><p class="meta">Nothing yet.</p>'
    if box["kind"] != "job":
        ends = "read by" if box["kind"] == "reading" else "made by"
        return (f'<h2>{e(box["name"])}</h2><p class="meta">{e(box["app"])} · {e(box["note"])}</p>'
                + (f'<dl><dt>{ends}</dt><dd>{e(", ".join(box["jobs"]))}</dd></dl>' if box["jobs"] else "") + (items if box["kind"] != "reading" else ""))
    state = why_not(box["problem"]) or box["state"] in LATELY and service.lately(box) or box["state"]   # as its card says it, in full
    lines = "".join(f"<tr><td class=at>{e(moment(line.get('ts')))}</td><td>{loose(str(line.get('stage', '')))}</td><td>{loose(str(line.get('kind', '')))}</td><td>{loose(str(line.get('result', '') or line.get('by', '')))}</td>"
                    f"<td>{loose(str(line.get('reason', '')) if line.get('reason') != line.get('result') else '')}</td></tr>" for line in reversed(box["lines"]))
    ended = service.ends_shown(box["ends"])
    idle = "" if not box["causes"] else ("<h3>Why it made nothing</h3><table>" + "".join(f"<tr><td>{count}</td><td>{loose(cause)}</td></tr>" for cause, count in box["causes"]) + "</table>"
                                         + "".join(f'<p class="meta">{e(moment(one["at"]))} · {e(one["cause"])}</p><pre class="words">{e(one["said"]) or "the engine said nothing"}</pre>' for one in box["nothing"]))
    return (f'<h2>{e(box["name"])}</h2><p class="meta">job · {e(box["app"])} · <b>{e(box["mode"])}</b> · {e(box["schedule"]).replace("_", " ")} · last ran {e(moment(box["ran"]) or "never")}</p><p>{e(box["purpose"])}</p>'
            f'<dl><dt>now</dt><dd>{e(state)}</dd><dt>engine</dt><dd>{e(service.by_words(box))}</dd><dt>reads</dt><dd>{e(", ".join(box["reads"]))}</dd>'
            f'<dt>makes</dt><dd>{e(", ".join(box["makes"]))}</dd><dt>record</dt><dd>{e(service.said(box["record"]))}{", " + str(box["record"]["open"]) + " open" if box["record"].get("open") else ""}</dd>'
            f'<dt>on its present instructions</dt><dd>{e(service.said(box["present"]))}</dd><dt>cases</dt><dd>{e(service.cases_words(box["cases"]))}</dd>{f"<dt>ended</dt><dd>{e(ended)} in the last {service.WEEK_OF_ENDS} days</dd>" if ended else ""}</dl>'
            f'{items}<h3>What it last did</h3>{"<table>" + lines + "</table>" if lines else "<p class=meta>Nothing recorded yet.</p>"}'
            f'{idle}<h3>Its instructions, from the main branch</h3><pre class="words">{e(box["instructions"]) or "none"}</pre>'
            + (("<h3>Its record by what it was told</h3><table>" + "".join(f"<tr><td class=at>{e(moment(one['at']))}</td><td>main at <code>{e(one['main'])}</code>{' · now' if one['present'] else ''}</td><td>{e(service.said(one['record']))}</td>"
                f"<td>{one['runs']} runs{', ' + str(one['failed']) + ' skipped or broke off' if one['failed'] else ''}{', ' + str(one['nothing']) + ' made nothing' if one['nothing'] else ''}</td></tr>" for one in box["versions"]) + "</table>"
                + (f"<p class=\"meta\">What it was told when main was at <code>{e(box['better']['main'])}</code> did better by people's word: {e(service.said(box['better']['record']))}. Going back is a change to the main branch, and the chief's.</p>" if box["better"] else "")) if box["versions"] else "")
            + ("<h3>Lessons, from the reasons people gave with their verdicts</h3><ul>" + "".join(f'<li><span class="tag {e(one["verdict"])}">{e(one["verdict"])}</span> {e(one["text"])} <small>{e(LESSON[one["state"]])} · {e(one["reach"])} · {e(one["needed"])} · on its cases: {e(one["tested"] or "not tested")}{" · " + e(one["without"]) if one["without"] else ""}</small></li>' for one in box["lessons"]) + "</ul>" if box["lessons"] else ""))


LATEST = 6   # finished pieces of work that the left column lists once they are unfolded; the rest is behind a link
GROUPS = {"needs": "Needs you", "working": "Working", "done": "Done"}   # the groups of an application's work, in their order
BEGINNINGS = ("What needs me today?", "Fix something that is broken", "Plan a new feature")   # words that one press puts into the field


class Piece(typing.NamedTuple):
    """One piece of an application's work: an asking with all that was made of it, or what a job made unasked with what was made of
    that. `place` is where it stands in its group, the lowest first; `who` has it, and `how` it stands; `where` is what its address asks for."""
    title: str
    group: str
    place: object
    who: str
    how: str
    dot: str
    where: dict
    ask: dict | None = None
    items: tuple = ()

    @property
    def key(self):
        """What names this piece for good, whatever is made of it later: its asking, else the first of its items."""
        return f'ask/{self.ask["id"]}' if self.ask else f'item/{self.items[0]["id"]}' if self.items else ""

    def holds(self, chosen, ask):
        return any(one["id"] == chosen for one in self.items) if chosen else bool(ask) and self.ask is not None and self.ask["id"] == ask


def shown_first(items, inbox):
    """The one of these items a piece of work is about now: what needs the owner first, else its newest change, else the newest."""
    yours = [one["id"] for one in inbox if one["need"]["yours"]]
    return min(items, key=lambda one: (yours.index(one["id"]) if one["id"] in yours else len(yours), one["kind"] != "pull-request", -one["made"]), default=None)


def nothing_of(ask):
    """What is said of an asking that is over and for which the record names nothing. Which run made what is kept for a time only, so of an older one it can't be known."""
    return "what was made of it is not known any more" if ask["at"] < time.time() - run.KEEP_DAYS * 86400 else "nothing was made of it"


def pieces(home, app, inbox):
    """The work of one application, each piece once, in the order of GROUPS, all of it from Nyx's own record: every asking, however old,
    since what was made of it can still wait. `inbox` is what service.needs tells."""
    apps, asks, now, st = run.applications(home), service.asks(home, most=None, app=app), [one for one in service.doing(home) if one["app"] == app], home.state()
    config, known = service.settings(apps, app), {one["id"] for one in asks}
    waiting = {one["id"]: one for one in inbox if one["app"] == app}
    order = {id: at for at, id in enumerate(waiting)}
    asked = {item["id"]: one["id"] for one in asks for item in one["items"]}
    try:
        items = {item["id"]: item for one in asks for item in one["items"]} | {one["id"]: one for one in st.items(app=app)} | waiting
        def root(item, seen=()):
            """The asking or the item this one was made for, as far back as the record says: an asking that was set aside is named by the item that asks about it."""
            content, input = item["content"], item["content"].get("input")
            if item["id"] in asked:
                return "ask", asked[item["id"]]
            if item["job"] == service.nyx.MONITOR and content.get("what") == "task" and isinstance(input, str) and input.startswith("owner/") and input.removeprefix("owner/") in known:
                return "ask", input.removeprefix("owner/")
            before = content.get("for") if item["kind"] == "pull-request" else None
            return root(items[before], (*seen, item["id"])) if isinstance(before, str) and before in items and before not in (*seen, item["id"]) else ("item", item["id"])
        gathered = {("ask", one["id"]): (one, []) for one in asks}
        for item in items.values():
            gathered.setdefault(root(item), (None, []))[1].append(item)
        built = {one["content"]["for"] for one in items.values() if one["kind"] == "pull-request" and isinstance(one["content"].get("for"), str)}
        def coming(item):
            """Who builds a plan that is kept, and whether it is at work on it now; None where nobody is to build it any more."""
            if config is None or item["id"] in built or item["id"] in waiting or item["kind"] != "item" or item["status"] != run.DONE or item["content"].get("forgotten") is True:
                return None
            builders = [job for job, values in config["jobs"].items() if values["enabled"] and item["job"] in values["reads"] and "pull-request" in values["makes"]]
            if not builders or service.over(st, item):
                return None
            word, job, _ = service.taker(home, st, config, item)
            waits = service.waiting_for(st, item) if "after" in item["content"] else ""
            # "read" is of jobs that build nothing alone: each of these builders has yet to see it
            next_one = next((one for one in builders if not st.last_seen(app, one, f"{item['job']}/{item['id']}")), builders[0])
            return (job, True, "") if word == "at work" else None if word not in ("", "to come", "read") or waits.startswith("never") else (next_one, False, waits or "next in line")
        def untaken(asking):
            """Why nobody takes this asking up as the settings are now; "" where somebody does, did, or it can't be told."""
            if not asking or asking["state"] in ("done", "set aside", "working") or not config:
                return ""
            job = config["jobs"].get(asking["job"])
            return "not taken: its job is not there" if job is None else "not taken: its job is switched off" if not job["enabled"] else "" if "owner" in job["reads"] else "not taken: its job does not read what you ask"
        def since(job): return next((f'working since {moment(one["since"], short=True)}' for one in now if one["job"] == job), "working")
        def stands(asking, mine, last):
            """(its group, its place there, who has it, how it stands, its dot)"""
            yours = min((order[one["id"]] for one in mine if one["id"] in waiting and waiting[one["id"]]["need"]["yours"]), default=None)
            if yours is not None:
                return "needs", yours, "you", next(one["need"]["ask"] for id, one in waiting.items() if order[id] == yours), "skip"
            if asking and asking["state"] == "working":
                return "working", (0, asking["at"]), asking["job"], since(asking["job"]), "busy"
            to_come = [(one, *found) for one in mine if (found := coming(one))]
            never = untaken(asking)
            for one, job, _, _ in (each for each in to_come if each[2]):
                return "working", (0, one["changed"]), job, since(job), "busy"
            for one in (each for each in mine if each["status"] == run.UNKNOWN and each["kind"] in service.nyx.PROPOSALS):
                return "working", (1, one["changed"]), one["job"], "not known whether it was opened: Nyx looks again by itself", "skip"
            if asking and asking["state"] not in ("done", "set aside") and not never:
                return "working", (1, asking["at"]), asking["job"], "next in line" if config else "its settings can't be read now", "skip"
            for one in (each for each in mine if each["id"] in waiting):
                return "working", (1, one["changed"]), one["job"], one["need"]["ask"], "skip"
            for one, job, _, how in to_come:
                return "working", (1, one["changed"]), job, how, "skip"
            if never:
                return "done", -asking["at"], asking["job"], never, "wrong"
            if last is None:
                return "done", -asking["at"], asking["job"], nothing_of(asking), ""
            word = "only shown" if last["status"] == run.DRAFT else service.ENDED.get(last["status"], last["status"]) if last["kind"] == "pull-request" else last["status"]
            return "done", -last["changed"], last["job"], f'{word} · {moment(last["changed"], short=True)}', {run.DONE: "" if last["kind"] in ("report", "item", "issue") else "fine", run.REFUSED: "wrong", run.UNKNOWN: "wrong"}.get(last["status"], "")
        found = []
        for asking, mine in gathered.values():
            mine.sort(key=lambda one: (one["made"], one["id"]))
            title = asking["text"].strip().splitlines()[0] if asking else service.title(mine[0]) or mine[0]["kind"]
            found.append(Piece(title, *stands(asking, mine, max(mine, key=lambda one: one["changed"], default=None)), {"ask": asking["id"]} if asking else {"item": shown_first(mine, inbox)["id"]}, asking, tuple(mine)))
    finally:
        st.db.close()
    told = {one.who for one in found if one.group == "working" and one.place[0] == 0}
    for one in now:   # a job at work on what is no piece yet, such as the newest commit
        if one["job"] not in told:
            purpose = config["jobs"].get(one["job"], {}).get("purpose") if config else None
            found.append(Piece(purpose or one["job"], "working", (0, one["since"]), one["job"], since(one["job"]), "busy", {"view": "work", "job": one["job"]}))
    return sorted(found, key=lambda one: (list(GROUPS).index(one.group), one.place))


ANSWERED = {"yes": "approved", "no": "turned down", "instead": "asked for another way", "again": "asked for again", "edit": "reworded", "undo": "taken back", "verdict": "judged", "by-hand": "answered", "said": "answered"}   # what a person did, by the stage the ledger has it under


def steps(home, one):
    """What was done in a piece of work: [(when, what, the rest of the line)]. It is told from Nyx's record alone, what it ran, measured with
    git and wrote into its ledger, and never from what an engine said it did. What the record doesn't hold is said as not known."""
    apps, st, log = run.applications(home), home.state(), service.log(home, limit=None)
    found = [(one.ask["at"], "asked", f'by {one.ask["who"]}')] if one.ask else []
    try:
        makers, revised = st.makers(), st.revised()
        for item in one.items:
            lines, later, at = [each for each in log if each.get("item") == item["id"]], [], None   # `later` is what is told of a revision, `at` when it was made, where that is known
            app, job, made, nyxs, config = item["app"], item["job"], item["made"], measured(apps, item), service.settings(apps, item["app"])
            own = job == service.nyx.MONITOR
            ran = next((each for each in st.last_runs(app, job, 50) if each["at"] >= made), None)
            begun = ran["at"] - ran["took"] if ran and ran["took"] is not None and ran["at"] - ran["took"] <= made else None   # the run it was made in, where that is known
            who = "Nyx itself" if own else f"{makers[item['id']][0] if item['id'] in makers else 'an engine that is not known'}, in a survey" if job == service.SURVEY else job + (f", {makers[item['id']][0]}" if item["id"] in makers else "") + (f" · its run took {took(ran['took'])}" if begun is not None else " · how long is not known")
            if nyxs:
                paths = nyxs.get("paths")
                files = f'{len(paths)} file{"" if len(paths) == 1 else "s"}: {", ".join(map(str, paths[:3]))}{f" and {len(paths) - 3} more" if len(paths) > 3 else ""}' if isinstance(paths, list) else "which files can't be told"
                if item["id"] in revised:   # what stands in the item is the revised change, not the one first proposed
                    rounds = st.rounds(item["id"])
                    if not any(each["stands"] == "made" for each in rounds):   # one that is not at the code host yet has no time of its own
                        at = max([*(each["at"] for each in rounds if each["stands"] == "pushed"), *(each["ts"] for each in lines if each.get("stage") == "act" and each.get("result") == "revised")], default=None)
                    of = "the revised change" + ("" if at else ", when is not known")
                    found.append((made, "proposed", f"by {who}"))
                    later = [(at, "changed", f"{files} · {of} · by {job}")] + ([(at, "tested", f'{nyxs["tests"]} · {of} · by Nyx')] if "tests" in nyxs else [])
                else:
                    found.append((made, "changed", f"{files} · by {who}"))
                    if "tests" in nyxs:
                        found.append((made, "tested", f'{nyxs["tests"]} · by Nyx'))
                critic = (config["jobs"][job].get("reviewed_by") or "") if begun is not None else ""
                after = max([begun or 0, *(each["made"] for each in st.items(app=app) if each["job"] == job and each["made"] < made)]) if critic else 0   # a run can make several changes, each with a review of its own
                for line in log:
                    if critic and line.get("stage") == "review" and (line.get("app"), line.get("job")) == (app, critic) and after < line.get("ts", 0) <= made + 1:
                        count = line.get("count")
                        found.append((line["ts"], "not checked" if line.get("result") == "skipped" else "checked", f"by {critic}" + ("" if count is None else ", in part" if line.get("result") == "partly" else "") + ("" if count is None else f": {count or 'nothing'} found")))
            else:
                found.append((made, "set aside" if service.set_aside(item) else {"item": "planned" if one.ask else "found", "issue": "found", "report": "reported", "pull-request": "proposed"}.get(item["kind"], "written"), f"by {who}"))
            for line in lines:
                if at and line.get("ts", 0) >= at - 0.001:   # the ledger rounds its times
                    found, later = found + later, []
                stage, result, by = line.get("stage"), str(line.get("result", "")), str(line.get("by", ""))
                if stage == "guard":
                    found.append((line.get("ts"), "checked", f"by Nyx's guard: {result}"))
                elif stage in ANSWERED and by:
                    found.append((line.get("ts"), ANSWERED[stage], f"by {by}" + (f": {result}" if result else "")))
                elif stage == "act" and result and result not in (run.HELD, run.WAITING):
                    found.append((line.get("ts"), "merged" if result == run.DONE and item["kind"] == "pull-request" else result, f"by {by}" if by else ""))
            found += later
    finally:
        st.db.close()
    return [each for at, each in enumerate(found) if not at or each[1:] != found[at - 1][1:]]   # the same again and again is said once


SHORT = 5   # the most lines of what was done that stand open above a question


def worked(home, token, one, item):
    """One piece of work: how it stands, what was asked, what was done as Nyx recorded it, and `item`, the one of its items it is about now, in full, its question first."""
    ask = one.ask
    head = f'<h2>{cut(one.title, 120)}</h2><p class="meta"><span class="dot {one.dot}"></span>{e(one.who)} · {e(one.how)}</p>'
    if ask:
        head += folded("What you asked", ask["text"], f'<pre class="words">{e(ask["text"])}</pre>') + f'<p class="meta">asked of {e(ask["job"])} of {e(ask["app"])} by {e(ask["who"])} · {e(moment(ask["at"]))}</p>'
    told = steps(home, one)
    done = "".join(f'<li title="{e(f"{what} {more}")}"><small>{e(moment(at, short=True))}</small> <b>{e(what)}</b> {e(more)}</li>' for at, what, more in told)
    waits = {each["id"]: each["waits"] for each in (ask["items"] if ask else ()) if each.get("waits")}
    held = f'<p><b>{e(waits[item["id"]])}</b></p>' if item and item["id"] in waits else ""
    others = "".join(f'<p><a href="/?item={e(each["id"])}">{cut(service.title(each), 120) or e(each["kind"])}</a><br><small>{e(each["job"])} · {e(each["status"])}</small>{"<br><b>" + e(waits[each["id"]]) + "</b>" if each["id"] in waits else ""}</p>'
                     for each in one.items if item is None or each["id"] != item["id"])
    state = {"waiting": "It waits for its agent: within a minute, or when the work now running is done.", "working": "Its agent is working on it now."}.get(ask["state"], "") if ask else ""
    if ask and one.group != "needs" and one.how.startswith(("not taken: ", "its settings ")):
        state = one.how[0].upper() + one.how[1:] + "."
    if ask and not ask["items"] and ask["state"] in ("done", "set aside"):
        state = nothing_of(ask).capitalize() + "."
    said = service.output(home, ask["app"], ask["log"]) if ask and ask["log"] else None
    done = done and (f'<details><summary>What was done ({len(told)})</summary><ul class="steps">{done}</ul></details>' if one.group == "needs" and len(told) > SHORT else f'<h3>What was done</h3><ul class="steps">{done}</ul>')   # where it waits for the owner, a long history doesn't push the question out of sight
    return (head + done + (f'<p class="meta">{state}</p>' if state else "") + held
            + (whole(home, token, item, one.title, told) if item else "") + (f"<h3>What else belongs to it</h3>{others}" if others else "")
            + (f'<details><summary>What its engine said{", so far" if said["live"] else ""}</summary><pre class="said">{e(said["text"])}</pre></details>' if said else ""))


def not_at_work(job, work):
    """A job that was at work when its entry was pressed and is not any more: the newest thing it made, which may be of an earlier run."""
    mine = [(item, one) for one in work for item in one.items if item["job"] == job]
    item, one = max(mine, key=lambda pair: pair[0]["made"], default=(None, None))
    last = f'<p>The newest thing it made: <a href="/?item={e(item["id"])}">{cut(service.title(item), 120) or e(item["kind"])}</a><br><small>{e(one.how)}</small></p>' if item else "<p>It has made nothing yet.</p>"
    return f"<h2>{e(job)} is not at work now</h2>{last}"


def at_work_now(home, app, one):
    """A job at work on what is no piece of work yet: since when, and what its engine has said so far."""
    told = service.outputs(home, app, one.who, running=True, most=1)
    said = service.output(home, app, told[0]["name"]) if told and told[0]["live"] and told[0]["at"] >= one.place[1] else None   # one left by a run that died is not this run's
    return (f'<h2>{cut(one.title, 120)}</h2><p class="meta"><span class="dot {one.dot}"></span>{e(one.who)} · {e(one.how)}</p><p>It is at work now.</p>'
            + (f'<h3>What its engine said, so far</h3><pre class="said live">{e(said["text"])}</pre>' if said else "")   # the script keeps it at its end, and still while it is read further up
            + f'<p><a href="{e("/?" + urllib.parse.urlencode({"app": app, "box": "job/" + one.who}))}">Its record and instructions</a></p>')


def side(token, now, inbox, chosen, app, found, work, on=""):
    """The left column of an application's home: `brand`, which application, a new asking, its chief, its work in groups, and at its foot the way to the details and the button that stops everything. `chosen` is the application every link names, or "", `found` every
    application as service.projects tells of it, `work` what `pieces` tells, or None where it can't be read, and `on` the entry that is open: "new", "chief", "done" or a piece."""
    def to(**more): return e("/?" + urllib.parse.urlencode({"only": app, **more}))
    def entry(one):
        small = f"{one.who} · {one.how}"
        return (f'<a class="entry{" on" if one is on else ""}" href="{to(**one.where)}"><b title="{e(one.title)}">{e(one.title[:160])}</b>'
                f'<small title="{e(small)}"><span class="dot {one.group} {one.dot}"></span>{e(small)}</small></a>')
    def group(name):
        mine = [one for one in work or () if one.group == name]
        listed = mine[:LATEST] if name == "done" else mine
        more = f'<a class="{"on" if on == "done" else ""}" href="{to(view="done")}">The other {len(mine) - len(listed)}</a>' if len(mine) > len(listed) else ""
        rows = "".join(map(entry, listed)) + more
        if name == "done" and mine:   # folded away until it is asked for, but where what is open is among it
            return f'<details class="finished"{" open" if on == "done" or on in mine else ""}><summary><h3>{GROUPS[name]}</h3><small>{len(mine)}</small></summary>{rows}</details>'
        return f"<h3>{GROUPS[name]}</h3>{rows}" if mine else ""
    drawn = "".join(map(group, GROUPS)) if work is not None else '<p class="stopped">Its work can&#x27;t be read now.</p>'
    mine = next((one for one in found if one["name"] == app), None)
    wrong = [] if work is None else [UNLISTED] if mine is None else [f'Halted: {mine["stop"]}' if mine["stop"] else "", mine["problem"], ALL_OFF if mine["on"] == 0 else ""]   # said only while it is so: nothing here goes on before that is mended
    return (f'<div class="side"><header>{brand(now, inbox, chosen)}</header><input type="checkbox" id="work" aria-label="Show the work"><label for="work">Work of {e(app)}</label><nav aria-label="Work">{choice(found, "", app)}{"".join(f"<p class=stopped>{e(line)}</p>" for line in wrong if line)}'
            f'<a class="new{" on" if on == "new" else ""}" href="{to(view="new")}">+ New</a><a class="talk{" on" if on == "chief" else ""}" href="{e(chief_at(app))}">Chief</a>{drawn}</nav><div class="foot">{DETAILS}{halting(token, now)}</div></div>')


def cannot(home, app):
    """Why the chief of this application can't answer now, for the field that would ask it; "" where it can, or where that can't be told."""
    import chief   # here, not at the top: it reads modules this one does
    try:
        stands = chief.standing(home, app)
    except (chief.Refused, OSError, sqlite3.Error):   # the conversation says so
        return ""
    return "" if stands["state"] in ("ready", "answering") else f"The chief can't answer before {run.begins_again()}." if service.resting(stands["why"]) else f"The chief can't answer now: {stands['why']}."


def field(token, app, item=None, words="", moving=False, piece="", named=False, cannot=""):
    """The field that stands under whatever is chosen: it asks the application's chief. `item` is what chief.open_item told of what is open
    beside the words, `words` what stands in the field, and `moving` whether the page is of something that is under way. `piece` is the piece of work, as `Piece.key` names it, under which
    the browser keeps words not yet sent: what `item` is changes as the work goes on. With `named` the field says whose chief is asked, for a page of several applications. `cannot` is why its chief can't answer now: words that are sent all the same are given back."""
    import chief   # here, not at the top: it reads modules this one does
    about = (f'<input type="hidden" name="about" value="{e(item["id"])}"><p class="about"><span title="{e(item["title"])}">About: {e(item["title"])}</span> '
             '<button class="leave" name="leave" value="yes" formnovalidate>leave it out</button></p>') if item else f'<p class="about"><span>To the chief of {e(app)}</span></p>' if named else ""   # a button, since a link would lose what is typed
    kept = f' data-piece="{e(piece)}"' if piece else ""
    stands = f'<p class="about cannot">{e(cannot)} What you send before that is given back to you here; commands, which begin with /, work.</p>' if cannot else ""
    return (f'<form class="ask" method="post" action="/chief-ask"{" data-moving=yes" if moving else ""}{kept}><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="once" value="{secrets.token_hex(8)}">{about}{stands}'
            f'<textarea name="text" maxlength="{chief.WORDS}" required aria-label="{e("What you ask the chief of " + app)}" placeholder="{e("Ask the chief about this, or say what should be different" if item else f"Ask the chief of {app}, or describe the work")}">\n{e(words)}</textarea>{TYPED}<button>Send</button><input type="hidden" name="only" value="{e(app)}"></form>')


TYPED = '<div class="typed" hidden>' + "".join(f'<button type="button" value="/{name}{" " if follows else ""}"><b>/{name}</b> {e(follows)}<span>{e(does)}</span></button>' for name, follows, does in typed_in.COMMANDS) + "</div>"   # the list the script shows while a command is typed


def conversation(home, app, said="", anew=False):
    """What was said with the chief, in a frame, which alone is asked for anew; and when nothing was said yet, or `anew`, how to begin. `said` is why nothing was asked, or what a command that was carried out answered."""
    import chief   # here, not at the top: it reads modules this one does
    told = ('" role="status">' if said.startswith(("started: ", "stopped: ")) else ' failed" role="alert">') + e(said)
    try:
        new = not chief.turns(home, app)
        ready = not (new or anew) or chief.standing(home, app)["state"] in ("ready", "answering")
    except (chief.Refused, OSError, sqlite3.Error):   # the frame says so
        new, ready = False, False
    ways = "".join(f'<a class="chip" data-begin href="{e("/?" + urllib.parse.urlencode({"only": app, "view": "new", "begin": at}))}">{e(words)}</a>' for at, words in enumerate(BEGINNINGS, 1))
    try:
        config = service.settings(run.applications(home), app) if (new or anew) and not ready else None
    except Exception:   # the field is worth more than the command beside it
        config = None
    takes = next((job for job, values in config["jobs"].items() if values["enabled"] and "owner" in values["reads"]), None) if config else None
    to_do = f' Without a chief, in a terminal: <code>nyx ask {e(shlex.quote(app))} {e(takes)} "…"</code>' if takes else ""
    return (f'<iframe name="talk"{" class=short" if new or anew and not ready else " class=bar scrolling=no" if anew else ""} title="The conversation" src="{e(chief_at(app, part="head" if anew else "talk"))}"></iframe>'
            + (f'<div class="fresh"><h2>What should be done?</h2><p class="meta">Say it in your own words. The chief answers, or proposes who does it: you press once, and the work begins.{to_do}</p><p>{ways}</p></div>' if new or anew else "") + (f'<p class="said{told}</p>' if said else ""))


def desk(named, left, middle, asks, right=""):
    """An application's home as a whole page, with no row over it: the left column, what was chosen with the field under it, and the change where there is one."""
    return (f'{begins(named)}<body class="home">{FIGURES}<div class="desk{" three" if right else ""}">{left}<div class="mid" role="main">{middle}{asks}</div>{right}</div>'
            f"<script>{SCRIPT}</script></body></html>")


OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,38}")   # an account's name, as the page takes it


class Doing(typing.NamedTuple):
    """How the first steps' long work stands: at which step, what is done while it works, and afterwards how it ended, in
    lines, and the folder of the project that was named here and is not added yet: its next step is told from it anew each
    time the page is drawn."""
    step: str = ""
    what: str = ""
    working: bool = False
    ok: bool = True
    lines: tuple = ()
    folder: str = ""


class Press:
    """One form sent to a chief: `where` it led once it was taken, and the turn that whoever sends it again waits for."""
    def __init__(self):
        self.turn, self.where = threading.Lock(), ""


class Beside:
    """What the page's buttons started and left to work beside the page: jobs, and the one piece of long work of the first
    steps, whose standing is kept in memory only. All of it ends with the page's server."""
    def __init__(self):
        self.starting = threading.Lock()
        self.pressed = 0   # how many buttons are being answered right now: a yes is carried out within its answer
        self.turn, self.now, self.started = threading.Lock(), Doing(), []   # `now` is replaced whole, never changed in place: it is read without the lock
        self.tab = "pipeline"   # the tab of the details that was open last
        self.asked = {}   # for each application, the last asking of its chief: its turn holds the answer before anything of it is written down
        self.sent = collections.OrderedDict()   # the last forms sent to a chief, each with its Press

    def go(self, work):
        """Do this in a thread of its own."""
        thread = threading.Thread(target=work, daemon=True)
        with self.starting:   # two buttons may be answered at once
            thread.start()
            self.started = [one for one in self.started if one.is_alive()] + [thread]

    def ask(self, app, asking):
        """Have an application's chief answer. False where this computer can't start the work: then the asking is ended as stopped, and the right to ask is let go."""
        self.asked[app] = asking
        try:
            self.go(asking.answer)
        except RuntimeError:
            asking.halted = True
            with contextlib.suppress(RuntimeError):
                asking.answer()
            return False
        return True

    def ended(self, app):
        """The last turn asked for here, once it has ended: whole also where it could not be written down. To be read after the record."""
        turn = self.asked[app].kept[-1] if app in self.asked else {}
        return turn if turn.get("ended") else None

    @contextlib.contextmanager
    def once(self, *form):
        """One press of Send, by the number its form was given, its words and what they are about. The same form pressed
        again waits for the press before it and is given where that one led; "" when nothing was asked by it: a remote that
        is slow has a person press twice."""
        with self.turn:
            press = self.sent.setdefault(form, Press())
            while len(self.sent) > 50:
                self.sent.popitem(last=False)
        with press.turn:
            yield press

    @contextlib.contextmanager
    def answering(self):
        with self.turn:
            self.pressed += 1
        try:
            yield
        finally:
            with self.turn:
                self.pressed -= 1

    def busy(self):
        """Is anything that was asked for at the page still being done?"""
        return self.pressed > 0 or any(one.is_alive() for one in self.started)

    def end(self, wait=12):
        """The page's server is over: end the engines at work here, which would otherwise go on by themselves, and give the work a moment to clean up."""
        until, last = time.monotonic() + wait, None
        if self.busy():   # a button still being answered may be about to start one
            last = engines.over()
        while self.busy() and time.monotonic() < until:
            time.sleep(0.05)
        if last and not self.busy() and all(engines.awaited(one, 0) for one in list(engines.STARTED)):   # none is left to be made to end
            last.cancel()

    def tell(self, step, ok, *lines):
        """Say something at a step, unless work is under way."""
        with self.turn:
            if not self.now.working:
                self.now = Doing(step, "", False, ok, lines, self.now.folder)

    def start(self, step, what, do):
        """Do one piece of work in a thread of its own, unless one is under way. `do` returns (whether it went well, lines to say) and, where that changes, the project that is not added yet."""
        def work():
            named = [folder]   # work that ends on an error leaves the project where it was
            try:
                ok, lines, *changed = do()
                named = changed or named
            except state.Busy:
                ok, lines = False, ["held: the record is in use on this computer; try again in a moment"]
            except service.ledger.Broken as error:
                ok, lines = False, [f"refused: {error}"]
            except Exception as error:   # said where the owner looks, not lost with the thread
                ok, lines = False, [f"it ended on {type(error).__name__}"]
            with self.turn:
                self.now = Doing(step, "", False, ok, tuple(lines), *named)
        with self.turn:
            if self.now.working:
                return
            folder = self.now.folder
            self.now = Doing(step, what, True, folder=folder)
            self.go(work)


def note(doing, step, done=None):
    """What is to be said at one step of the work under way, or of how it ended; "" when nothing is, or when it no longer
    holds: a failure at a step that has since been done, or a success at one that has been undone, in a terminal perhaps.
    Without `done` the step is one that can be done again and again, and how it ended is said either way."""
    if doing.step != step or not (doing.working or doing.lines and done in (None, doing.ok)):
        return ""
    if doing.working:
        current = '<a href="/?view=add">Its page</a>' if step == "project" else '<a href="/">The first page</a>'
        return f'<p class="said"><span class="dot busy"></span>Working: {e(doing.what)}. {current} keeps itself current.</p>'
    return f'<div class="said{"" if doing.ok else " failed"}">{"".join(f"<p>{e(line)}</p>" for line in doing.lines)}</div>'


def connected(home):
    """The names of the engines that are connected: they can be started, and each key they name is kept."""
    import connect   # here, not at the top: it reads the modules this one does
    unkept = {line.split()[1] for line in connect.state_of(home, engines_alone=True) if line.startswith("engine") and "NOT " in line}   # one that names a key it was never given is set up, not connected
    return [one["name"] for one in service.engines_set(home) if one["ready"] and one["name"] not in unkept]


def name_step(home, token, doing):
    """The owner's name, which writes this computer's settings. Settings that are there and not usable are the owner's to mend: their problem is said, and nothing is asked."""
    if (home.config / "host.toml").exists():
        import connect   # here, not at the top: it reads the modules this one does
        return f'<p class="stopped">{e(connect.state_of(home)[0].removeprefix("settings").strip())}</p>'
    return (f'<form class="ask" method="post" action="/begin-name"><input type="hidden" name="token" value="{e(token)}"><label>The name of your account at your code host, such as GitHub'
            '<input type="text" name="owner" maxlength="39" required autocomplete="off" autocapitalize="none" spellcheck="false"></label><button>Keep this name</button></form>')


def engine_step(home, token, doing):
    """The coding agents installed here, each with a button that tries and connects it; one with a key is the terminal's."""
    import connect   # here, not at the top: it reads the modules this one does
    here = connect.agents_here()
    if here:
        agents = ('<p>An engine does the work. These coding agents are installed here. Connecting one asks it for one small try, with its own sign-in; it can take a few minutes.</p><div class="choices">'
                  + " ".join(button("begin-engine", token, "Connect " + name, "go", engine=name) for name in here) + "</div>")
    else:
        agents = ("<p>An engine does the work. No coding agent Nyx knows is found on this computer.</p>"
                  + "".join(f"<p>{e(name)}: " + re.sub("`(.+?)`", r"<code>\1</code>", e(connect.HOW[name])) + "</p>" for name in connect.AGENTS))
    keyed = ", ".join(name for name, setting in connect.KNOWN.items() if "key" in setting)
    return (f'{agents}<p class="meta">A model that needs a key ({e(keyed)}) is connected in a terminal, and its key is never typed here: '
            '<code>nyx connect engine &lt;name&gt;</code></p><p><a href="/">Look again</a></p>')


def way_step(home, token, folder):
    """The open step of a project that is not added yet: what it is, the commands that are the person's, and its button."""
    try:
        step, why = service.way_in(home, folder, fetch=False)   # drawn again and again: its remote is asked by the buttons alone
    except (OSError, subprocess.SubprocessError, state.Busy) as error:
        step, why = "", [f"How it stands can't be told right now ({type(error).__name__}): look again in a moment."]
    if not step:
        return "".join(f"<p>{e(line)}</p>" for line in why) + project_step(home, token, Doing())
    lines, press = [], button("add", token, "It is there: add it", "go", chosen=folder)
    if step == "look":
        words = "It has no .nyx yet, the folder that tells Nyx how to look after it. First a model on this computer reads its main branch and says what it is. Nothing is changed."
        press = button("survey", token, "Look at this project", "go", folder=folder)
    elif step == "draft":
        words = "Next, a first .nyx is written on a branch of its own. Every job in it is switched off, and nothing is pushed."
        press = button("draft", token, "Write a draft", "go", folder=folder)
    elif step == "merge":
        words = f"The branch {service.DRAFT_BRANCH} waits for your merge. Read it and fill it in, push it, merge it at your code host, then pull the main branch into this folder."
        lines = service.branch_steps(pathlib.Path(folder), service.DRAFT_BRANCH, service.origin_repo(folder))
        press = button("add", token, "It is merged and pulled: add it", "go", chosen=folder)
    elif step == "commit":
        words = "It has a .nyx in this folder and none on its main branch, the only place Nyx reads it from. Fill it in, commit it there, and push it."
    elif step == "add":
        words = "Its main branch holds a .nyx. Pull the main branch into this folder, then add it."
    else:   # copy
        words = f"It has no .nyx yet, the folder that tells Nyx how to look after it. {' '.join(why)} Copy Nyx's template in a terminal, fill in its app.toml and commit it to the main branch:"
        lines = [service.nyx.copied(folder)]
    commands = "\n".join(line.strip() for line in lines)
    return (f"<p><b>{e(folder)}</b></p><p>{e(words)}</p>" + (f"<pre>{e(commands)}</pre>" if commands else "") + (f"<div>{press}</div>" if press else "")
            + f"<details><summary>Another project</summary>{project_step(home, token, Doing())}</details>")


def project_step(home, token, doing):
    """The form that adds a project: one field, or one press on a repository found on this computer. Its first button is
    the one that Enter presses. For a project named here and not added yet, its next step, with the form folded under it."""
    if doing.folder:
        return way_step(home, token, doing.folder)
    top = pathlib.Path.home().resolve()
    listed = service.nyx.app_paths(home.config / "apps")
    near = ops.checkouts_near(listed=[*listed, *(service.nyx.settings_folder(one, home.config / "apps") for one in listed)])
    picks = "".join(f'<button class="pick" name="chosen" value="{e(str(path))}" formnovalidate>{e(f"~/{path.relative_to(top)}" if top in path.parents else str(path))}</button>' for path in near)
    return (f'<form class="ask" method="post" action="/add"><input type="hidden" name="token" value="{e(token)}"><label>A folder on this computer, owner/name, or an https address'
            '<input type="text" name="project" maxlength="300" required autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="~/code/my-app"></label><button>Add this project</button>'
            + (f'<p>Or one of the repositories found on this computer:</p><div class="picks">{picks}</div>' if picks else "") + "</form>")


def adding(home, token, doing):
    """The same form at the list of applications. While work is under way there is no form."""
    return f'<section class="begin"><h2>Add a project</h2>{note(doing, "project")}{"" if doing.working else project_step(home, token, doing)}</section>'


def begin(home, token, doing):
    """What the owner of a computer with no application does first: three steps, one open at a time, each done by what is
    really there. While work is under way no step holds a form."""
    host = home.host()
    done = {"name": host["owner"], "engine": ", ".join(connected(home))} if host else {}
    steps = (("name", "Your name", name_step), ("engine", "An engine", engine_step), ("project", "A project", project_step))
    first = next(key for key, _, _ in steps if not done.get(key))   # there is always one: a project that is added ends these steps
    def drawn_step(key, label, body):
        css = "done" if done.get(key) else "open" if key == first else "later"
        words = f"✓ {label}: {done[key]}" if css == "done" else label
        ended = None if key == "project" and doing.folder else bool(done.get(key))   # a survey or a draft that went well is said, though no project is added yet
        return f'<li class="{css}"><b>{e(words)}</b>{note(doing, key, ended)}{body(home, token, doing) if css == "open" and not doing.working else ""}</li>'
    return f'<section class="begin"><h2>How to begin</h2><ol>{"".join(drawn_step(*step) for step in steps)}</ol></section>'


def unmet(line):
    """One line of connect.state_of as the page shows it: a name, a sentence for each need, and the command that finishes it."""
    kind, _, rest = " ".join(line.split()).partition(" ")
    if kind == "settings" or " nyx " not in rest:   # no command of its own
        return f'<div class="job need"><b>{e(kind)}</b><p>{e(rest)}</p></div>'
    words, _, command = rest.rpartition(" nyx ")
    name = kind
    if kind != "watcher":
        name, _, words = words.partition(" ")
    words = words.removesuffix(" To try each:")
    if "NOT CONNECTED: " in words:   # what the application has is no need
        words = words.partition("NOT CONNECTED: ")[2]
        words = re.sub(r"\. (\d+ source\(s\) and output\(s\) at a network|code host ready|no code host named)[^.]*\.$", ".", words)
        needs = words.split("; ")
    else:
        needs = [words.partition("NOT USABLE: ")[2] or words]
    said = "".join(f'<p>{e(need[:1].upper() + need[1:].rstrip("."))}.</p>' for need in needs)
    return f'<div class="job need"><b>{e(name)}</b>{said}<code>nyx {e(command)}</code></div>'


def connections(found):
    """What can be connected and how each stands, as connect.connections tells it, in three tables. What is there comes first, and what else
    could be is folded under it. It takes nothing: each is finished by its command, in a terminal."""
    if found["problem"]:
        return f'<p class="stopped">{e(found["problem"])}</p>'
    words = lambda text: re.sub("`(.+?)`", r"<code>\1</code>", e(text))
    def stands(one, *facts):
        more = " · ".join(e(fact) for fact in facts if fact)
        return (f'<p><span class="dot {"fine" if one["ok"] else "skip" if one.get("rests") else "wrong" if one["ok"] is False else ""}"></span>{e(one["said"])}</p>' + (f'<p class="meta">{more}</p>' if more else "")
                + (f'<p>{"To try it: " if one["ok"] else "Next: "}<code>{e(one["command"])}</code></p>' if one["command"] and not one.get("rests") else ""))   # nothing to do about a month that is used up
    def row(name, does, needs, terms, state):
        return f'<tr><td><b>{e(name)}</b><p class="meta">{e(does)}</p></td><td>{words(needs)}' + (f'<p class="meta">{e(terms)}</p>' if terms else "") + f"</td><td>{state}</td></tr>"
    def table(rows): return f'<table class="ties"><tr><th>What it is</th><th>What it needs</th><th>How it stands</th></tr>{"".join(rows)}</table>'
    def folded(there, others, none):
        """What is there, then what else could be connected, closed until it is asked for."""
        return (table(there) if there else f'<p class="meta">{none}</p>') + (f"<details><summary>What else can be connected ({len(others)})</summary>{table(others)}</details>" if others else "")
    def read(one): return f'last read {moment(one["read"])}' if one["read"] else ""
    def asked(one): return f'last asked {moment(one["asked"])}' if one["asked"] else "never asked" if one["counted"] and one["listed"] else ""   # when one on this computer was last asked is not noted, so nothing is said of it
    engines_ = [(one["listed"], row(one["name"], one["does"], one["needs"], one["terms"], stands(one, asked(one)) + (f'<p class="stopped">{e(one["own"])}</p>' if one["own"] else ""))) for one in found["engines"]]
    accounts = [(one["accounts"], row(one["title"][:1].upper() + one["title"][1:], ", ".join(one["does"]), one["needs"], one["terms"],
                    "".join(stands(each, each["app"], each["place"], read(each)) for each in one["accounts"]) or '<p class="meta">no application names one</p>')) for one in found["accounts"]]
    split = lambda rows: ([shown for there, shown in rows if there], [shown for there, shown in rows if not there])
    reads = [f'<tr><td colspan="3"><b>{e(one["app"])}</b>{stands(one)}</td></tr>' if one["name"] is None
             else row(one["name"], one["does"], one["needs"], one["terms"], stands(one, one["app"], one["place"], read(one))) for one in found["reads"]]
    return ('<p class="meta">This is as Nyx last recorded it: nothing is asked of a network for this page. A key is typed in a terminal, and never here.</p>'
            f'<h3>Engines</h3>{folded(*split(engines_), "No engine is listed yet, so no job can work.")}<h3>Accounts</h3>{folded(*split(accounts), "No application names an account yet.")}<p class="ties">To connect an account, in a terminal: <code>nyx connect account</code></p>'
            f'<h3>What each application reads</h3>{table(reads) if reads else "<p class=meta>No application is listed.</p>"}')


SPOTS = {"needs you": "skip", "working": "busy", "halted": "wrong", "not usable": "wrong", "idle": "fine"}   # how an application stands, as a dot


ADD = '<a class="chip" href="/?view=add">Add a project</a>'
LEAVE = '<a class="chip" href="/?only=&amp;view=applications">All applications</a>'   # the empty only= is what `keep_chosen` never fills in
ALL_OFF = "no job is switched on: enabled = true for one in its .nyx/app.toml, merged into its main branch"
UNLISTED = "no application is listed by this name now"


def need_you(count): return f"{count} need{'s' if count == 1 else ''} you"


PER_APPLICATION = ("pipeline", "agents", "changes")   # the tabs of the details that show one application at a time, with no choice of all of them


def choice(tabs, view, current):
    """The application that is chosen, over a menu of the others with what needs the owner there; with one application, its name alone. The rest as in `strip`."""
    if not view and len(tabs) < 2:
        return f'<p class="app">{e(current)}</p>'
    elsewhere = sum(one["waiting"] or 0 for one in tabs if one["name"] != current) if current else 0
    more = f' <span class="count" title="{need_you(elsewhere)} in the others">{elsewhere}</span>' if elsewhere else ""
    return f'<details class="apps"><summary>{e(current or "All applications")}{more}</summary>{strip(tabs, view, current)}</details>'


def strip(tabs, view, current):
    """The applications to choose from, `tabs` as service.projects tells of each, in the order given. `current` is the one that is open, or None for all of them; `view` is what each opens in the details, "" for an application's home."""
    def tab(on, query, inner, label=""):
        return f'<a{" class=on aria-current=page" if on else ""} href="{e("/" + ("?" + urllib.parse.urlencode(query) if query else ""))}"{label}>{inner}</a>'
    def one_tab(one):
        stands = need_you(one["waiting"]) if one["waiting"] else one["state"]
        inner = f'<span class="dot {SPOTS[one["state"]]}"></span><span class="name">{e(one["name"])}</span>' + (f'<span class="count">{one["waiting"]}</span>' if one["waiting"] else "")
        return tab(one["name"] == current, {"only": one["name"], **({"view": view} if view else {})}, inner, f' title="{e(one["name"])}" aria-label="{e(one["name"])}: {e(stands)}"')
    every = "" if not view or view in PER_APPLICATION else tab(current is None, {"only": "", "view": view}, '<span class="name">All</span>')   # the empty only= is what `keep_chosen` never fills in
    return f'<div class="strip" role="navigation" aria-label="Applications">{every}{"".join(one_tab(one) for one in tabs)}</div>'


def listing(found):
    """Every application as a card, grouped by how it stands; a card leads to what stands under that application's hood, and what needs the owner there to that."""
    def card(one):
        where, due = ("/?" + urllib.parse.urlencode({"only": one["name"], "view": view}) for view in ("applications", "needs"))
        yours = f'<a class="yours" href="{e(due)}" aria-label="{e(one["name"])}: {need_you(one["waiting"])}">{need_you(one["waiting"])}</a>' if one["waiting"] else ""
        stands = "" if yours else f'<span class="state"><span class="dot {SPOTS[one["state"]]}"></span>{e(one["state"])}</span>'   # what needs the owner says it itself
        return (f'<div class="tile"><a class="agent" href="{e(where)}">{stands}{figure("window", "app")}<b>{e(one["name"])}</b>'
                + ("<p>what waits for you is not known</p>" if one["waiting"] is None else "") + (f'<p>{service.on_their_own(one["queued"])}</p>' if one["queued"] else "")
                + (f'<p>working on {e(one["doing"]["job"])} since {e(moment(one["doing"]["since"], short=True))}</p>' if one["doing"] else "")
                + (f'<p class="stopped">halted: {e(one["stop"])}</p>' if one["stop"] else "") + (f'<p>{e(one["problem"])}</p>' if one["problem"] else "") + (f"<p>{e(ALL_OFF)}</p>" if one["on"] == 0 else "")
                + f'<p><small>last ran</small> {e(moment(one["ran"]) or ("never" if one["usable"] else "not known"))}</p></a>{yours}</div>')
    groups = "".join(f'<h3>{e(state)}</h3><div class="agents">{"".join(card(one) for one in found if one["state"] == state)}</div>' for state in service.STATES if any(one["state"] == state for one in found))
    return groups


def readiness(kinds):
    """Whether one application can be built, marketed and operated, `kinds` as ready.found tells them: each with what shows that it
    works, or what is missing and the step that mends it. It holds no button: a step is taken in a terminal or at the code host."""
    def drawn(kind):
        proof = f': {e(kind["proof"])}' if kind["state"] == ready.WORKS else ""
        lacks = "".join(f'<li>{e(lack["what"])}<br><code>{e(lack["next"])}</code></li>' for lack in kind["missing"])
        return f'<p><b>{e(kind["kind"])}</b> {e(kind["state"])}{proof}</p>' + (f"<ul>{lacks}</ul>" if lacks else "")
    return f'<h2>Is it ready?</h2>{"".join(drawn(kind) for kind in kinds)}' if kinds else ""


def project(about, needs, drafts, made=(), start=None, kinds=()):
    """One application in the details: how it stands, what needs the owner there (`needs`, drawn already), what it only showed and what its agents made, by kind.
    With `start`, what service.start says of it, between the drafts and what was made: its newest survey in a few lines,
    the jobs that can be asked under their labels, and the command that asks one. With `kinds`, whether it is ready, as `readiness`
    draws it, directly after the drafts."""
    def asking():
        named = lambda group: e(group["label"] or "no label")
        survey = (f'<p class="meta">survey of {e(moment(start["survey"]["at"]))}{"".join(f"<br>{e(field)}: {e(text)}" for field, text in start["survey"]["lines"])}</p>' if start["survey"]
                  else f'<p class="meta">No survey of it is kept. In a terminal: nyx survey {e(about["name"])}</p>')
        if start["problem"]:
            return f'<h2>Ask its agents</h2>{survey}<p class="meta">NOT USABLE: {e(start["problem"])}. Its jobs are not known.</p>'
        if not start["groups"]:
            return f'<h2>Ask its agents</h2>{survey}<p class="meta">No job of it takes what you ask: a job does once it lists owner in what it reads.</p>'
        tables = "".join(f'<h3>{named(group)}</h3><table>' + "".join(f'<tr><td>{loose(one["job"])}</td><td>{loose(one["purpose"])}</td><td>makes {loose(", ".join(one["makes"]))}</td></tr>' for one in group["jobs"]) + "</table>" for group in start["groups"])
        return f'<h2>Ask its agents</h2>{survey}{tables}<p class="meta">In a terminal: <code>nyx ask {e(shlex.quote(start["app"]))} &lt;job&gt; "&lt;words&gt;"</code></p>'
    def listed(group):
        def row(one):
            link = f'<span class="long"><a href="{e(one["ref"])}" rel="noreferrer noopener">{e(one["ref"])}</a></span>' if one["ref"].startswith("https://") else loose(one["ref"])
            return f'<tr><td class=at>{e(moment(one["at"]))}</td><td>{loose(one["job"])}</td><td><a href="/?item={e(one["id"])}">{cut(one["title"], 110, loose) or e(group["kind"])}</a></td><td>{loose(one["end"])}</td><td>{link}</td></tr>'
        return f'<h3>{e(group["kind"])}</h3><table>{"".join(row(one) for one in group["shown"])}</table>' + (f'<p class="meta">and {group["more"]} more</p>' if group["more"] else "")
    def rows(items):
        return "<table>" + "".join(f'<tr><td>{loose(one["status"])}</td><td>{loose(one["job"])}</td><td>{loose(one["kind"])}</td><td><a href="/?item={e(one["id"])}">{cut(service.title(one), 110, loose) or e(one["kind"])}</a></td></tr>' for one in items) + "</table>"
    facts = " · ".join(part for part in (e(about["state"]), f'working on {e(about["doing"]["job"])} since {e(moment(about["doing"]["since"], short=True))}' if about["doing"] else "",
                                         "last ran " + e(moment(about["ran"]) or ("never" if about["usable"] else "not known"))) if part)
    return (f'<h2><span class="dot {SPOTS[about["state"]]}"></span>{e(about["name"])}</h2><p class="meta">{facts}</p>'
            + (f'<p class="stopped">Halted: {e(about["stop"])}</p>' if about["stop"] else "") + (f'<p>{e(about["problem"])}</p>' if about["problem"] else "") + (f"<p>{e(ALL_OFF)}</p>" if about["on"] == 0 else "")
            + f'<h3>Needs you</h3>{needs or "<p class=meta>Nothing needs you.</p>"}' + (f'<h3>Drafts: nothing happens with these</h3>{rows(drafts)}' if drafts else "")
            + readiness(kinds) + (asking() if start is not None else "")
            + (f'<h2>What its agents made</h2>{"".join(listed(group) for group in made)}' if made else ""))


def page(home, token, chosen="", said="", box=("", ""), view="", port=None, out="", commit="", ask="", only="", beside=None, did="", about="", change="", begin="", job=""):
    """The whole page: its details, or an application's home. `did` and `about` name the last answer given and the item it was given to, and `said` is what came of it. With `only`, an application's name, every view shows that application alone, and every link and
    form of the page carries the name on, so it stays chosen until the owner chooses another; the menu of the applications names its own. `beside` is the
    work the first steps started, `change` whether the column of the change was closed, and `begin` the number of the words the field begins with."""
    doing = beside.now if beside else Doing()   # read before anything else: what a step that is said to be over made is there when the page looks
    with drawing.of(home) as once:   # all this page shows is read once, for this page; a button is answered with the home itself
        now, inbox = service.status(once), service.needs(once)
        if only:
            service.chosen(once, only)   # a name nothing is known by is refused here, before anything is read for it
        view = view if view in (*HOOD, *AT_HOME, "add") else "pipeline" if any(box) or said and not (chosen or ask) else ""   # what a button of the pipeline answered is said there
        if view in HOOD or view == "add":
            drawn = under_hood(once, token, now, inbox, said, box, view, port, out, commit, only, doing)
            return keep_chosen(drawn, only) if only else drawn
        return at_home(once, token, now, inbox, chosen, said, view, ask, only, doing, did, about, change, begin, job)


def keep_chosen(drawn, only):
    """What was drawn, with the chosen application's name in each of its links and forms."""
    carried, kept = e(urllib.parse.urlencode({"only": only})), f'<input type="hidden" name="only" value="{e(only)}"></form>'
    drawn = re.sub(r'href="/\?(?!only=)', lambda found: f'href="/?{carried}&amp;', drawn)
    return kept.join(drawn.replace(kept, "</form>").split("</form>"))   # a form that names it already names it once


HOOD = {"applications": "Applications", "pipeline": "Pipeline", "agents": "Agents", "changes": "Changes", "system": "System", "connections": "Connections"}   # the tabs of the details, as the page's title calls them too
AT_HOME = ("needs", "work", "new", "done")   # what an application's home is asked for by name; "work" is the home itself


def begins(named, more=""):
    """How every page begins: `named` says which page it is, in its title, and `more` is what else its head holds."""
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{e(" ".join(" · ".join(filter(None, (*named, "Nyx"))).split()))}</title>{more}<link rel="icon" type="image/svg+xml" href="{marked("/icon.svg", ICON)}">{SHEET}')


def brand(now, inbox, app=""):
    """What every page begins with: Nyx, which leads home, the number of what needs the owner beside it, and what is wrong with Nyx itself. `now` and `inbox` are what
    service.status and service.needs tell, or None where that can't be read, which is said. `app` is the application that was chosen."""
    due = sum(one["need"]["yours"] for one in inbox) if now else None   # of every application, whichever is chosen, and so is the page it leads to
    unknown = ' aria-label="What needs you is not known"' if due is None else ""
    number = "" if due == 0 else f'<a class="tab due" href="/?only=&amp;view=needs"{unknown}>{"?" if due is None else need_you(due)}</a>'
    if not now:
        standing = '<span class="stopped">How Nyx stands can&#x27;t be read now</span>'
    else:
        standing = f'<span class="stopped">Stopped: {e(now["stop"])}. Resume from the terminal: nyx resume</span>' if now["stop"] else f'<span class="stopped">Halted alone: {e(", ".join(now["alone"]))}. From the terminal: nyx resume &lt;application&gt;</span>' if now["alone"] else ""
        standing += f'<span class="stopped">Ledger broken: {e(now["ledger"][0])}</span>' if now["ledger"] else ""
    return f'<a class="tab name" href="{e("/" + ("?" + urllib.parse.urlencode({"only": app}) if app else ""))}">Nyx</a>{number}{SIGN}{standing}'   # the style puts the mark before the name, over what is pressed there


def halting(token, now):
    """The button that stops everything, on every page while there is something to stop. Without a `token` there is none."""
    return "" if not token or now and now["stop"] else button("stop", token, "Stop everything", "halt")


DETAILS = '<a class="tab" href="/?view=details">Details</a>'   # it opens the tab that was open last


def header_bar(token, now, inbox, app="", tabs=""):
    """The one row at the top of every page but an application's home, where the left column holds the same: `brand`, then `tabs` or the way to them, and the button that stops everything."""
    return f'<header>{brand(now, inbox, app)}{tabs or DETAILS}{halting(token, now)}</header>'


def bar(home, token):
    """The header of a page that shows nothing of the record itself. Where the record or a folder can't be read it is there all the same, so that no words are lost for it."""
    try:
        with drawing.of(home) as once:
            now, inbox = service.status(once), service.needs(once)
    except Exception:   # whatever is wrong in what is kept of any application, the header is not worth the owner's words
        now, inbox = None, None
    return header_bar(token, now, inbox)


def lost(home, token, said):
    """The page that stands for one that can't be shown: why, under the header, so that the ways on are there."""
    return f'{begins(("Not shown",))}{bar(home, token)}<div class="wide"><p>{e(said)}</p></div></html>'


def in_order(home, now, inbox):
    """Every application as service.projects tells of it, as they are listed and never by state, so that none moves in a menu; those no longer listed last."""
    found, listed = {one["name"]: one for one in service.projects(home, inbox)}, list(now["applications"])
    return [found[name] for name in listed if name in found] + sorted((one for name, one in found.items() if name not in listed), key=lambda one: one["name"])


def first_steps(home, token, now, inbox, doing, named, shown, current=False):
    """The page of a computer with no application: how to begin, and under it `shown`. With `current` it keeps itself current while work is under way, when it holds no form."""
    return (begins(named, '<meta http-equiv="refresh" content="5">' if current and doing.working else "")
            + f'{FIGURES}{header_bar(token, now, inbox)}{begin(home, token, doing)}{shown}</html>')


def at_home(home, token, now, inbox, chosen, said, view, ask, only, doing, did, about, shut, begun, job=""):
    """An application's home: its work on the left, what was chosen in the middle with the field under it, and a third column for a change
    where there is one. `job` is one that was at work when its entry was pressed. With nothing chosen it is the conversation with the chief. What was chosen says which application it is; else the one named, and with none the first listed."""
    item, found = service.item(home, chosen, shares=True) if chosen else None, in_order(home, now, inbox)
    app = (item["app"] if item else service.whose(home, ask) if ask else "") or only or next(iter(now["applications"]), "")
    if not app:   # the first steps are the page, and only what still waits for an application no longer listed is under them
        came = outcome(token, service.came(home, did, about, said), did) if view == "needs" and said else ""
        gone = '<p class="meta">No single item is known by this.</p>' if chosen else came + (needing(home, token, inbox) if view == "needs" else listing(found))
        gone = f'<div class="wide">{gone}</div>' if gone else ""
        return first_steps(home, token, now, inbox, doing, ("First steps",), gone, current=not chosen and view != "needs")
    work, note, right, on, moving = pieces(home, app, inbox), f'<div class="said">{e(said)}</div>' if said else "", "", "", False
    one = next((one for one in work if one.holds(item["id"] if item else "", ask)), None) if item or ask else next((one for one in work if one.group == "working" and one.place[0] == 0 and one.who == job), None) if job and not chosen else None
    open_ = None
    if one:
        if item is None:
            id = (shown_first(one.items, inbox) or {}).get("id")
            item = service.item(home, id, shares=True) if id else None
        on, moving = one, one.group == "working" and (one.place[0] == 0 or bool(one.ask) and one.ask["state"] == "waiting")
        change, here = service.change(home, item) if item else None, {"only": app, **({"item": chosen} if chosen else {"ask": ask} if ask else {"view": "work", "job": job})}
        middle = note + (worked(home, token, one, item) if item or one.ask else at_work_now(home, app, one))
        if change:
            right = beside(change, shut == "no", "/?" + urllib.parse.urlencode(here), "/?" + urllib.parse.urlencode(here | {"change": "no"}))
        open_ = {"id": item["id"], "title": service.title(item)[:200] or item["kind"]} if item else {"id": f'owner/{one.ask["id"]}', "title": one.title[:200]} if one.ask else None   # an asking of which nothing was made, as chief.open_item knows it
        named = ((service.title(item) or item["kind"])[:120] if chosen else one.title[:120], app)
    elif chosen:
        middle, named = note + (whole(home, token, item) if item else '<p class="meta">No single item is known by this.</p>'), ("Not known", app)
    elif job:
        middle, named = note + not_at_work(job, work), (job, app)
    elif view == "needs":   # what came of the last answer stands on top, then what needs the owner next: of every application, where none is chosen
        middle, named = (outcome(token, service.came(home, did, about, said), did) if said else "") + needing(home, token, [one for one in inbox if not only or one["app"] == only], only), ("Needs you", only)
    elif view == "done":
        done = [one for one in work if one.group == "done"]
        middle, named, on = '<h2>Done</h2><div class="rows">' + ("".join(f'<p><a href="{e("/?" + urllib.parse.urlencode({"only": app, **one.where}))}">{cut(one.title, 120)}</a><br><small>{e(one.who)} · {e(one.how)}</small></p>' for one in done) or '<p class="meta">Nothing yet.</p>') + "</div>", ("Done", app), "done"
    else:
        middle, named, on = "", ("Chief", app), "new" if view == "new" else "chief"
    words = BEGINNINGS[int(begun) - 1] if begun in ("1", "2", "3") and not middle else ""
    drawn = desk(named, side(token, now, inbox, app if only else "", app, found, work, on), f'<div class="work"><article>{middle}</article></div>' if middle else conversation(home, app, said, anew=view == "new"),
                 field(token, app, open_, words, moving, one.key if one else "", view == "needs" and not only and len(found) > 1, cannot(home, app) if middle or view == "new" else ""), right)   # the conversation says it itself
    return keep_chosen(drawn, app) if only else drawn


def under_hood(home, token, now, inbox, said, box, view, port, out, commit, only, doing):
    """The details: one row of tabs, with the application they are about at its end, and what the open tab shows."""
    app = only or None   # the one application the tabs are about, or all of them
    add = view == "add" and not app   # the list of applications with the form that adds one: this computer is looked through only when that is asked for
    view = "applications" if view == "add" else view
    front, found, listed = view == "applications", in_order(home, now, inbox), list(now["applications"])
    tabs = [] if not listed or len(found) < 2 or front and not app else found   # with no application, with one, and at the list of them there is nothing to choose
    shown = app   # the one application this tab shows; `app` is the one that was chosen, which every link follows
    if tabs and not app and view in PER_APPLICATION:
        shown = box[0] if any(one["name"] == box[0] for one in tabs) else tabs[0]["name"]
    def strays(rows):
        """Of rows about every application, those of one no longer listed: no menu may hold it, so with none chosen they stand in every tab, and nothing is lost from sight."""
        return [one for one in rows() if one["app"] not in listed and one["app"] != shown] if tabs and not app else []
    here = [one for one in inbox if not app or one["app"] == app]   # with one application chosen, what is its own
    opened = service.detail(home, *box) if view == "pipeline" and all(box) else None
    named = ("Add a project",) if add else (HOOD[view], opened["name"] if opened else "", shown)
    row = "".join(f'<a class="tab{" on" if name == view else ""}" href="/?view={name}">{label}</a>' for name, label in HOOD.items())
    row = f'<section class="hood{" many" if tabs else ""}" aria-label="Details">{row}{choice(tabs, view, shown) if tabs else ""}</section>'
    top = (begins(named, '<meta http-equiv="refresh" content="60">' if view in ("system", "agents") and listed else '<meta http-equiv="refresh" content="5">' if doing.working and add else "") +   # the two pictures of now keep themselves current, seldom enough to be read, for a drawing that was moved sideways begins at its left again; nothing is typed on them, but for the first steps where there is no application, and the page that adds one is kept current while work is under way, when it holds no form
           f'{FIGURES}{header_bar(token, now, inbox, app, row)}{"" if listed else begin(home, token, doing)}')
    if front:
        if not app:
            return top + (adding(home, token, doing) if add else "") + f'<div class="wide">{"" if add else ADD}{listing(found)}</div></html>'
        about = next((one for one in found if one["name"] == app), None)
        if about is None:   # known by what the record holds of it, and nothing of it waits
            stop = service.guard.stop_reason(None, home.stop_file) or service.run.stopped_alone(home, app) or ""
            about = {"name": app, "usable": False, "on": None, "problem": UNLISTED, "state": "halted" if stop else "idle", "waiting": 0, "queued": 0, "doing": None, "ran": None, "stop": stop}
        kinds = next((one["kinds"] for one in ready.found(home, app)), ())
        needs = f'<p><a href="/?view=needs">{need_you(about["waiting"])}</a></p>' if about["waiting"] else ""
        ways = "" if tabs else LEAVE + ADD.replace("/?", "/?only=&amp;")   # both leave the choice, as the menu's All does where there is a menu
        return top + f'<div class="wide">{ways}{project(about, needs, service.drafts(home, app), service.made(home, app), service.start(home, app), kinds)}</div></html>'
    if view == "system":   # these two are asked for again and again, so of the pipeline only what is counted above is read for them
        return top + f'<div class="wide">{system(service.topology(home, port, app))}</div></html>'
    if view == "agents":
        lines = service.log(home, limit=None)
        ran = [(place, line) for place, line in enumerate(lines) if line.get("job")]
        apart = [one for one in ran if tabs and not app and one[1].get("app") not in listed and one[1].get("app") != shown][-10:]   # room of their own: newer lines of the open tab's don't push them out
        last = sorted([one for one in ran if shown in (None, one[1].get("app"))][-25:] + apart, key=lambda one: -one[0])
        return top + f'<div class="wide">{crew(service.agents(home, lines, shown), [line for _, line in last], service.output(home, box[0], out) if out else None)}</div></html>'
    if view == "changes":
        return top + f'<div class="wide">{commits(service.commits(home, app=shown), service.commit(home, box[0], commit) if commit else None)}</div></html>'
    if view == "connections":
        import connect   # here, not at the top: it reads the modules this one does
        return top + f'<div class="wide">{connections(connect.connections(home, app))}</div></html>'
    gone = [one for one in here if not one["listed"]]   # of every one no longer listed, in every tab, unless one application was chosen
    mine = [one for one in here if one["listed"] and shown in (None, one["app"])]   # what the open tab is about; the page never opens on what is of an application no longer listed
    yours, others = ([one for one in mine if one["need"]["yours"] is whose] for whose in (True, False))   # by what service.need says, as everywhere
    nothing = "" if any(one["need"]["yours"] for one in mine + gone) else "Nothing needs you"   # not said while one no longer listed left something that does
    drafts, pictures = service.drafts(home, shown), service.graph(home, app=shown)
    gone += strays(lambda: service.drafts(home)) + strays(lambda: service.recent(home, most=None))[:12]
    drawable, off = [one for one in pictures if one.get("nodes")], [one for one in pictures if not one.get("nodes")]
    chips = "".join(f'<span class="chip"><span class="dot {STANDS.get(node["state"], "wrong")}"></span>{e(node["name"])}</span>' for one in drawable for node in one["nodes"] if node["kind"] == "job")
    lit = f"{box[0]}/{box[1]}" if opened else ""   # the box that is shown in full
    item = service.item(home, mine[0]["id"], shares=True) if mine and not opened else None   # whole, with its verdict, as at its own address
    unlisted = "" if app else "".join(f'<a href="{e("/?" + urllib.parse.urlencode({"ask": one["id"]}))}">{cut(one["text"].splitlines()[0], 70)}<br><small>{e(one["state"])} · {e(one["app"])} · {e(one["job"])} · asked</small></a>' for one in service.asks(home, but=listed))
    def link(one):
        return (f'<a class="{"on" if item and one["id"] == item["id"] else ""}" href="/?item={e(one["id"])}">{cut(service.title(one), 70) or e(one["kind"])}'
                f'<br><small>{e(one["need"]["ask"] if "need" in one else one["status"])} · {e(one["app"])} · {e(one["job"])} · {e(one["kind"])}</small></a>')
    def group(name, items, empty=""):
        return f"<h3>{e(name)}</h3>" + "".join(link(one) for one in items) if items else f"<h3>{e(empty)}</h3>" if empty else ""
    engines_shown = "".join(f'<div class="job"><b>{e(one["name"])}</b> <small>{e(one["kind"])} · {e(one["runs"])} · {"ready" if one["ready"] else "<span class=stopped>can not be started</span>"}</small></div>'
                            for one in service.engines_set(home))
    import connect   # here, not at the top: it reads the modules this one does
    unconnected = "".join(unmet(line) for line in connect.state_of(home) if "NOT " in line or "none named" in line or "is not" in line)
    body = boxed(opened) if opened else f'<p class="meta">{nothing}.</p>' if nothing else "" if yours else '<p class="meta">What needs you is of an application no longer listed.</p>'
    if opened and opened["kind"] == "job" and opened["mode"] != "shadow":
        body += f'<h3>Its freedom</h3><p>{button("demote", token, "Put " + opened["name"] + " in shadow", app=opened["app"], job=opened["name"])}</p>'
    if item:
        body += whole(home, token, item)   # what goes on by itself is shown under the words that nothing needs the owner
    return (top +
            f'<details class="flows" open><summary>Pipeline{chips}</summary>{"".join(drawn(one, token, lit) for one in drawable)}'
            f'{"<div class=offs>Not running: " + "".join(drawn(one, token) for one in off) + "</div>" if off else ""}</details>'
            f'<main><nav>{group("Needs you", yours, nothing)}{group("Goes on by itself", others)}{group("Drafts: nothing happens with these", drafts)}{group("Of applications no longer listed", gone)}{"<h3>Asked of applications no longer listed</h3>" + unlisted if unlisted else ""}'
            f'{group("Lately", service.recent(home, app=shown))}<h3>Engines</h3>{engines_shown or "<p class=meta>None is set up: nyx connect, in a terminal, lists the ones to connect.</p>"}{"<h3>Not connected</h3>" + unconnected if unconnected else ""}</nav>'
            f'<article>{f"<div class=said>{e(said)}</div>" if said else ""}{body}</article></main></html>')


def closing(token, work):
    """What the window of `nyx desktop` shows when it was closed while something was at work: it comes back once, to ask.
    It is a question and not a view: no header, for its two answers are the ways on, and nothing read that could keep it waiting."""
    says = (f"<h2>Work is under way</h2><p>{e(work[:1].upper() + work[1:])}. Closing Nyx ends it, and what it has done so far may be lost.</p>" if work
            else "<h2>Close Nyx?</h2><p>Nothing is under way.</p>")
    return (begins(("Close Nyx?",), '<meta http-equiv="refresh" content="5">') + f'<section class="closing"><b>Nyx</b>{says}'
            f'<div class="choices">{button("keep", token, "Keep Nyx open")}{button("close", token, "End it and close" if work else "Close Nyx", "halt" if work else "")}</div></section></html>')


def chief_at(app, **more):
    """The address of the conversation with this application's chief."""
    return "/chief?" + urllib.parse.urlencode({"only": app, **more})


# The one script there is, on an application's home alone, for the field. Without it the button sends, and nothing is said of Enter.
# Words not yet sent are kept for this window alone, by the browser, for each thing they are about, so that a look at another costs none of them.
# A beginning that is pressed fills the field where it stands, behind words that are there. A page of work that is under way is loaded anew only while nothing is written on it, in this field or another, and nothing folded is open.
# While they are on their way the field is locked, and says so; Escape opens it again, and takes back nothing that has arrived: what was said is
# loaded again then, for what stops the sending stops that too, and once more for words that arrived late.
SCRIPT = """
const form = document.querySelector('form[action="/chief-ask"]'), box = form.elements.text, line = document.createElement("p"), about = form.elements.about;
const mine = "unsent " + form.elements.only.value + (about ? " " + (form.dataset.piece || about.value) : ""), says = "Enter sends, Shift+Enter begins a new line, / lists commands.";
const keep = words => { try { words ? sessionStorage.setItem(mine, words) : sessionStorage.removeItem(mine); } catch {} };
const kept = () => { try { return sessionStorage.getItem(mine) || ""; } catch { return ""; } };
const unlock = () => { box.readOnly = false; line.textContent = says; keep(box.value); };
const talk = document.querySelector("iframe"), again = () => { if (talk) talk.src = talk.src; };
const store = (name, words) => { try { if (words === undefined) return sessionStorage.getItem(name); sessionStorage.setItem(name, words); } catch { return null; } };
const opened = new Set();   // the cards the reader opened: the frame is drawn anew under them
if (talk) talk.addEventListener("load", () => {
  if (talk.contentWindow.location.hash === "#started" && !box.readOnly) location.assign("/chief?only=" + encodeURIComponent(form.elements.only.value));
  for (const card of talk.contentDocument.querySelectorAll(".proposal")) {
    const task = card.querySelector("textarea");
    if (!task) continue;
    const id = task.form.elements.turn.value, left = store("task " + id);
    if (left) task.value = left;
    task.addEventListener("input", () => store("task " + id, task.value));
    if (card.tagName !== "DETAILS") continue;
    if (opened.has(id)) card.open = true;
    card.addEventListener("toggle", () => card.open ? opened.add(id) : opened.delete(id));
  }
});
const side = document.querySelector(".side nav"), at = "side " + form.elements.only.value;
if (side) {
  const done = side.querySelector(".finished"), way = "done " + form.elements.only.value;
  if (done && store(way) === "open") done.open = true;   // as this window left it; where what is open is among it, it is open whatever was left
  if (done) done.querySelector("summary").addEventListener("click", () => store(way, done.open ? "shut" : "open"));   // before it turns
  side.scrollTop = +store(at) || 0;
  const on = side.querySelector(":scope > .on, .finished > .on"); if (on) on.scrollIntoView({block: "nearest"});
  addEventListener("pagehide", () => store(at, String(side.scrollTop)));
}
const change = document.querySelector("aside"), folds = change && change.querySelector(".fold");
if (folds) {
  const fold = shut => { change.classList.toggle("shut", shut); folds.setAttribute("aria-expanded", String(!shut)); folds.title = shut ? "Show" : "Fold away";
    const next = new URL(location.href); shut ? next.searchParams.delete("change") : next.searchParams.set("change", "no"); folds.href = next; };   // for another tab, which opens as the button says
  const here = new URL(location.href);
  if (here.searchParams.get("change") === "no") { store("change", "shut"); here.searchParams.delete("change"); history.replaceState(history.state, "", here); }   // the address says it once, and from then on the button does
  fold(store("change") === "shut");
  folds.addEventListener("click", event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault(); const shut = !change.classList.contains("shut"); fold(shut); store("change", shut ? "shut" : "open");
  });
}
line.className = "meta"; line.setAttribute("role", "status"); box.after(line);
const before = kept(), anew = (performance.getEntriesByType("navigation")[0] || {}).type === "navigate";
if (before) box.value = !anew || before.includes(box.value) ? before : before + "\\n" + box.value;
unlock(); box.focus({preventScroll: true}); box.setSelectionRange(box.value.length, box.value.length);
const list = form.querySelector(".typed"), typed = [...list.children];
const offer = () => { const begun = /^\\/[a-z]*$/i.test(box.value) && !box.readOnly;   // while its name is typed, and not after
  for (const one of typed) one.hidden = !one.value.startsWith(box.value.toLowerCase());
  list.hidden = !begun || typed.every(one => one.hidden); };
for (const one of typed) one.addEventListener("click", () => { box.value = one.value; keep(box.value); box.focus(); offer(); if (!one.value.endsWith(" ")) form.requestSubmit(); });
offer();
box.addEventListener("input", () => { keep(box.value); offer(); });
const ways = [...document.querySelectorAll("a[data-begin]")], begun = ways.map(way => way.textContent);
for (const way of ways) way.addEventListener("click", event => {
  event.preventDefault();
  if (box.readOnly) return;
  box.value = !box.value.trim() || begun.includes(box.value) ? way.textContent : box.value.trimEnd() + "\\n" + way.textContent;
  keep(box.value); box.focus();
});
const live = document.querySelector("pre.live"); if (live) live.scrollTop = live.scrollHeight;
const used = () => live && live.scrollTop + live.clientHeight < live.scrollHeight - 4 || box.value || box.readOnly || document.querySelector(".mid details[open]") || [...document.querySelectorAll("input, textarea")].some(one => one.value !== one.defaultValue || one.checked !== one.defaultChecked);
const look = () => { used() ? setTimeout(look, 5000) : location.reload(); };
if (form.dataset.moving) setTimeout(look, 10000);
box.addEventListener("keydown", event => {
  const first = list.hidden ? null : typed.find(one => !one.hidden);
  if (event.key === "Tab" && !event.shiftKey && first && box.value !== first.value) { event.preventDefault(); box.value = first.value; keep(box.value); offer(); return; }
  if (event.key === "Escape" && box.readOnly) { stop(); unlock(); again(); setTimeout(again, 5000); }
  if (event.key !== "Enter" || event.shiftKey || event.isComposing || event.keyCode === 229) return;
  event.preventDefault();
  if (!event.repeat && !box.readOnly && box.value.trim()) form.requestSubmit();
});
form.addEventListener("submit", () => { box.readOnly = true; list.hidden = true; line.textContent = "Sending. Escape opens the field again."; keep(""); });
addEventListener("pageshow", event => { if (event.persisted) unlock(); });
"""
SCRIPT_SOURCE = f"'sha256-{base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode()}'"   # what the policy of that page allows, and nothing else


def chief_page(home, token, app, item=None, words="", said="", told=None):
    """An application's home with the conversation with its chief open: what was said in a frame, which alone is asked for anew,
    and under it the form, which stands still, with the script by which Enter sends it. `item` is what chief.open_item told of what is open beside the words, `words`
    what stands in the field, and `said` why nothing was asked. With `told`, a command's name and the lines it answers with stand in the conversation's place. Where the record can't be read all of this is there all the same, so that no words are lost for it."""
    try:
        with drawing.of(home) as once:
            now, inbox = service.status(once), service.needs(once)
            found, work = in_order(once, now, inbox), pieces(once, app, inbox)
    except Exception:   # whatever is wrong in what is kept of any application, what stands beside the field is not worth the owner's words
        now, inbox, found, work = None, None, [], None
    id = item["id"] if item else ""
    piece = next((one.key for one in work or () if one.holds("" if id.startswith("owner/") else id, id.removeprefix("owner/"))), "") if id else ""
    return keep_chosen(desk(("Chief", app), side(token, now, inbox, app, app, found, work, "chief"), answered_to(app, *told) if told else conversation(home, app, said), field(token, app, item, words, piece=piece)), app)


def answered_to(app, name, lines):
    """What a command typed in the field answers with."""
    return f'<section class="work told"><h2>/{e(name)}</h2><pre>{e(chr(10).join(lines))}</pre><p><a href="{e(chief_at(app))}">Back to the chief</a></p></section>'


def unkept(error):
    """What is said of an error of the disk or of the record: the system's own words for it, without the path."""
    return "Nyx's data folder could not be read or written: " + ((error.strerror if isinstance(error, OSError) else str(error)) or type(error).__name__)


def unread(id):
    """What stands for the open item while the record can't be read: its number is kept, so that the words are not sent without it."""
    return {"id": id, "title": "what was open, which can't be read now"}


def given_back(home, why, form):
    """The answer to words for a chief that no form can hold any more: why nothing was asked, the words to copy, and the way to a new form, with what they are about."""
    about = {"about": form["about"][:200]} if form.get("about") else {}
    return (f'{begins(("Chief",))}{bar(home, "")}'
            f'<div class="wide"><p>Nothing was asked: {e(why)}. <a href="{e(chief_at(form.get("only", "")[:200], **about))}">Open it again</a> and send your words from there:</p><pre class="sent copy">{e(form.get("text", ""))}</pre></div></html>')


def to_mend(why, mend):
    return f"<p>{e(why)}</p>" + (f"<p>To mend it: <code>{e(mend)}</code></p>" if mend else "")


def tall(words):
    """The lines a field needs to show these words whole where it is as narrow as on a telephone: too many rather than too few, for a browser that doesn't fit a field to its words."""
    wide = lambda line: sum(8 if mark == "\t" else 2 if unicodedata.east_asian_width(mark) in "WF" else 1 for mark in line)
    return sum(1 + wide(line) // 32 for line in words.split("\n")) + 1


def proposal(token, app, turn, started, folded, under, words=None, left=None):
    """The card under an answer that proposes work: the whole task as it is sent, which can be changed first, and the owner's two
    answers. `started` is the asking that came of it, None where there is none, or False where that can't be told; `folded` whether they
    said "Not now"; `under` whether the frame is being asked for anew, which would lose what is typed; `words` what they just sent, which opens the card, and `left` the task as they left it with "Not now"."""
    if turn.get("unusable"):
        return f'<p class="meta">A proposal of the chief could not be used: {e(turn["unusable"])}. Nothing was asked.</p>'
    given = turn.get("proposal")
    if not given:
        return ""
    if started:
        return (f'<div class="proposal"><p><b>Started:</b> the {e(started["job"])} was asked to do this. <a href="{e("/?" + urllib.parse.urlencode({"only": app, "ask": started["id"]}))}" target="_top">Go to the piece of work</a></p>'
                f'<div class="task">{e(started["text"])}</div></div>')
    asks, task = f"Ask the {given['job']} to do this?", words if words is not None else left or given["words"]
    if started is False:
        return f'<div class="proposal"><p><b>{e(asks)}</b></p><div class="task">{e(task if task.strip() else given["words"])}</div><p class="meta">Whether it was started can&#x27;t be told now.</p></div>'
    later = "" if folded else '<button formaction="/chief-not-now" formnovalidate>Not now</button>'
    lines = task.count("\n") + 1
    says = f"The whole task as it is sent, {len(task)} characters in {lines} line{'' if lines == 1 else 's'}. " + ("It can be changed once the chief has answered." if under else "You can change it first.")
    form = (f'<form method="post" action="/chief-start"><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="only" value="{e(app)}"><input type="hidden" name="turn" value="{e(turn["id"])}">'
            f'<label class="meta">{says}<textarea name="text" rows="{tall(task)}" maxlength="{service.ASKED}" required autocomplete="off"{" readonly" if under else ""}>\n{e(task)}</textarea></label>'
            f'<div class="choices"><button class="go">Start</button>{later}</div></form>')
    if folded and words is None:
        return f'<details class="proposal"><summary>Not now: {e(asks)}</summary>{form}</details>'
    return f'<div class="proposal"><p><b>{e(asks)}</b></p>{form}</div>'


def chief_talk(home, token, app, said="", ended=lambda app: None, typed=None, first="", part="talk"):
    """What the frame of that page shows: how the chief stands and what was said, asked for anew only while an answer is on
    its way. `said` is what became of a button here that did nothing, and `ended` tells the last turn asked for at this page once it has ended.
    `typed` is the task the owner sent for a turn's proposal, of which no asking came: (the turn's id, the words); and `first` the asking that had come of one already.
    With `part` "head" it is how the chief stands alone, over a new asking.
    What they wrote is shown again: in the proposal's card, or where that has no place for it, to copy."""
    import chief   # here, not at the top: only the conversation needs it
    unknown = {"state": "not known", "engine": "", "since": None, "why": "", "mend": ""}
    stands, turns, unread, unsure = unknown, [], "", False
    try:
        seen = None
        while True:
            stands = chief.standing(home, app)   # before the turns: one that ends between the two is looked at once more, and never taken for one that died
            turns = chief.turns(home, app)
            unended = turns[-1]["id"] if turns and not turns[-1]["ended"] else None
            if stands["state"] == "answering" or unended in (None, seen):
                break
            seen = unended   # it may have begun between the two: it died only where a later look finds nobody at work, and it still has no end
    except chief.Refused as error:
        unread = to_mend(error.why, error.mend)
    except (OSError, sqlite3.Error) as error:   # whether anyone is at work can't be told, so no turn is said to have died
        stands, unread, unsure = unknown, to_mend(unkept(error), ""), True
        with contextlib.suppress(chief.Refused, OSError):
            turns = chief.turns(home, app)
    under = stands["state"] == "answering"
    whole = ended(app)   # after both looks: one that could not be written down is in memory before the right to ask is let go
    turns = [whole if whole and turn["id"] == whole["id"] else turn for turn in turns]
    way = f' <a href="{e("/?" + urllib.parse.urlencode({"only": app, "ask": first}))}" target="_top">Go to the piece of work</a>' if first else ""
    begun, off, sent = {}, {}, ""
    if first or any(turn.get("proposal") for turn in turns):
        try:
            st = home.state()
            try:
                begun, off = chief.begun(st, app, turns), chief.put_off(st, app)
                sent = next((one["text"] for one in st.asks(app=app) if one["id"] == first), "")   # its turn may not be kept any more
            finally:
                st.db.close()
        except (OSError, sqlite3.Error):   # then no card has a button
            begun = None
    id, words = typed or ("", "")
    card = next((turn for turn in turns if typed and turn.get("id") == id and turn["ended"] == "answered" and turn.get("proposal")), None)
    placed = card is not None and (begun is None or id not in begun)   # its card shows the words the owner sent
    own = words.strip() not in ("", sent, card["proposal"]["words"] if card else "")   # they stand nowhere else
    copied = (f'<p>These words of yours were not sent. Copy them if you need them, then <a href="{e(chief_at(app, part="talk"))}">go on with the conversation</a>:</p><pre class="sent copy">{e(words)}</pre>') if own and not placed else ""
    changed = placed and begun is not None and words.strip() != card["proposal"]["words"]   # the field they go on writing in
    moves = (under or unsure) and not own and not changed   # asked for anew by itself, but never from under words the owner wrote, or that field
    onward = f'<p>The chief is answering. <a href="{e(chief_at(app, part="talk"))}">Go on with the conversation</a>, once your words are sent or copied.</p>' if under and not moves and not copied else ""
    def one(turn):
        about = f'<p class="meta">About: {e(turn["about"]["title"])}</p>' if turn.get("about") else ""
        if turn["ended"] == "answered":
            came = (f'<div class="theirs">{coded(turn["answer"])}</div>' if turn["answer"] else "") + proposal(token, app, turn, False if begun is None else begun.get(turn.get("id")), turn.get("id") in off, moves, words if turn is card else None, off.get(turn.get("id")))
        elif under and not turn["ended"] and turn is turns[-1]:
            came = '<p class="meta"><span class="dot busy"></span>Answering</p>'
        elif unsure and not turn["ended"]:
            came = '<p class="meta">Whether it is being answered can&#x27;t be told now</p>'
        else:   # one left without an end, with nobody at work on it, is of a Nyx that died
            came = (f'<p class="meta">{e(chief.ENDED[turn["ended"] or "died"] + (": " + turn["why"] if turn["why"] else ""))}</p>'
                    + ("" if under else button("chief-again", token, "Send again", "small", only=app, turn=turn["id"])))
        notes = [*(["Its remote did not answer: this is of the main branch as last fetched."] if turn.get("stale") else []), *filter(None, [turn.get("lost")])]
        return f'{about}<div class="mine">{e(turn["words"])}</div>{came}' + "".join(f'<p class="meta">{e(note)}</p>' for note in notes)
    word = "resting" if service.resting(stands["why"]) else stands["state"]
    spot = {"ready": "fine", "answering": "busy", "resting": "skip", "stopped": "wrong", "not set up": "skip"}.get(word, "")
    act = button("chief-stop", token, "Stop", "halt small", only=app) if under else "" if part == "head" else f'<details><summary>Clear</summary>{button("chief-clear", token, "Clear all that was said", "small", only=app)}</details>' if turns else ""   # opened first: it stands where Stop stood a moment ago
    anew = "5;url=" + chief_at(app, part=part) if said or unsure else "2"   # a refusal stands at its button's address, which can't be asked for again, and long enough to be read
    said_so_far = "" if part == "head" else f'<div class="turns">{"".join(map(one, reversed(turns)))}</div>'
    # the newest stands on top and the document itself scrolls, so that a browser that asks for it anew stays where the reader is
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Chief</title>'
            + (f'<meta http-equiv="refresh" content="{e(anew)}">' if moves else "") + f'{SHEET}<body class="chief talk">{FIGURES}'
            + f'<div class="top">{figure("chief", "people")}<b>Chief</b> of <a href="{e("/?" + urllib.parse.urlencode({"only": app}))}" target="_top">{e(app)}</a> · '
            + (e(stands["engine"]) + " · " if stands["engine"] else "") + f'<span class="dot {spot}"></span>{e(word)}' + (f' since {e(moment(stands["since"], short=True))}' if stands["since"] else "") + f" {act}"
            + (to_mend(why_not(stands["why"]), stands["mend"]) if stands["why"] else "") + unread + (f'<p class="said failed" role="alert">{e(said)}{way}</p>' if said else "") + copied + onward
            + f'</div>{said_so_far}</body></html>')   # the newest on top, and the document itself scrolls: a browser that asks for it anew stays where the reader is


IN_FRAME = ("/chief-again", "/chief-stop", "/chief-clear", "/chief-start", "/chief-not-now")   # the buttons whose answer is shown in the frame of the conversation
NOT_STARTED = "this computer could not start the work. It was not asked, and is counted all the same"
LONGEST_FORM = 65536   # bytes of one form
NEWER = 'Nyx was updated since this window was opened, and still runs the earlier version. <a href="/?view=closing">Close it</a>, and open Nyx again.'


def handler(home, token, port, beside, window=None):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args): pass

        def send(self, code, body, kind="text/html; charset=utf-8", location=None, framed=False, lasting=False):
            """`framed` is for the conversation with the chief alone, which may stand in a frame of this page and no other. A page that holds that
            frame, and one that holds SCRIPT, are told by what `desk` and `conversation` write: what anyone else wrote is escaped, and makes neither.
            `lasting` is for a file asked for by the mark of its content: a browser keeps that, and nothing else."""
            data = body.encode("utf-8")
            self.send_response(code)
            for name, value in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "private, max-age=31536000, immutable" if lasting else "no-store"), ("X-Frame-Options", "SAMEORIGIN" if framed else "DENY"),
                                ("Content-Security-Policy", "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'" + ("; frame-ancestors 'self'" if framed else "") + ("; frame-src 'self'" if '<iframe name="talk"' in body else "")
                                 + (f"; script-src {SCRIPT_SOURCE}" if f"<script>{SCRIPT}</script>" in body else "")), ("Referrer-Policy", "no-referrer")):
                self.send_header(name, value)
            if location:   # after a button, back to the application that was chosen, where one was
                self.send_header("Location", location + ("&" + urllib.parse.urlencode({"only": self.only}) if getattr(self, "only", "") else ""))
            self.end_headers()
            self.wfile.write(data)

        def local(self):
            """Only this computer, asking for this page by its own address: another site's script can't reach it under another name."""
            return self.client_address[0] in ("127.0.0.1", "::1") and self.headers.get("Host") in hosts

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            if not self.local():
                return self.send(403, "refused")
            if url.path in FILES:   # asked for by another mark, as by a page of another version, it is given and not kept
                return self.send(200, *FILES[url.path], lasting=self.path == marked(url.path, FILES[url.path][0]))
            query = urllib.parse.parse_qs(url.query)
            if url.path == "/chief":
                return self.chief_shown(*(query.get(name, [""])[0][:200] for name in ("only", "part", "about", "show")))
            if url.path == "/favicon.ico":   # a browser asks for it by itself: nothing is read for that
                return self.send(404, "not found")
            if url.path != "/":
                return self.lost(404, "not found: this page has nothing at that address")
            if query.get("view") == ["details"]:   # the tab that was open last, kept while this server runs
                return self.send(303, "", location="/?" + urllib.parse.urlencode({**({"only": query["only"][0][:200]} if "only" in query else {}), "view": beside.tab}))
            if query.get("view", [""])[0] in HOOD:
                beside.tab = query["view"][0]
            if window:
                window.loaded = True
                if query.get("view") == ["closing"]:
                    return self.send(200, closing(token, window.work()))
            try:
                whole = page(home, token, query.get("item", [""])[0], query.get("said", [""])[0][:300], (query.get("app", [""])[0][:200], query.get("box", [""])[0][:200]), query.get("view", [""])[0], port, query.get("out", [""])[0][:200], query.get("commit", [""])[0][:40], query.get("ask", [""])[0][:40], query.get("only", [""])[0][:200], beside, query.get("did", [""])[0][:20], query.get("about", [""])[0][:80], query.get("change", [""])[0][:10], query.get("begin", [""])[0][:10], query.get("job", [""])[0][:200])
                self.send(200, whole.replace("</header>", f'</header><p class="said">{NEWER}</p>', 1) if window and window.changed() else whole)
            except service.Unlisted as error:
                self.unlisted(error)

        def lost(self, code, said, key=token):
            """What can't be shown or done is said on a page with the header, never on a bare one that leads nowhere."""
            self.send(code, lost(home, key, said))

        def unlisted(self, error, framed=False, words=""):
            if not framed:
                return self.lost(404, str(error))
            self.send(404, f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Nyx</title>{SHEET}<p>{e(str(error))}</p>' + (f'<pre class="sent copy">{e(words)}</pre>' if words else "") + "</html>", framed=True)

        def chief_shown(self, only, part, about, show=""):
            """The conversation with an application's chief: that application's home with it open, or the part of it that its frame shows. Opening it asks the chief nothing."""
            import chief   # here, not at the top: only the conversation needs it
            if not only:   # the home itself: of the first application listed, or how to begin
                return self.send(200, page(home, token, beside=beside))
            try:
                service.chosen(home, only)
            except service.Unlisted as error:
                return self.unlisted(error, part in ("talk", "head"))
            if part in ("talk", "head"):
                return self.send(200, chief_talk(home, token, only, ended=beside.ended, part=part), framed=True)
            item, said = None, ""
            if show in typed_in.SHOWN:   # what a command of the field answers with, in the conversation's place
                try:
                    told = typed_in.shown(home, only, show)
                except service.ledger.Broken as error:
                    told = [f"refused: {error}"]
                except state.Busy:
                    told = ["held: the record is in use on this computer; try again in a moment"]
                except (OSError, sqlite3.Error) as error:
                    told = [unkept(error)]
                return self.send(200, chief_page(home, token, only, told=(show, told)))
            try:
                item = chief.open_item(home, only, about) if about else None
            except (OSError, sqlite3.Error) as error:
                item, said = unread(about), unkept(error)
            self.send(200, chief_page(home, token, only, item, said=said))

        def do_POST(self):
            try:
                length = max(0, int(self.headers.get("Content-Length", 0)))
                given = self.rfile.read(min(length, 16 * LONGEST_FORM))   # read past the limit, so that the browser hears the answer
                if length > LONGEST_FORM:   # never cut and then kept
                    return self.lost(413, "too long: nothing was changed", "") if self.local() else self.send(403, "refused")
                form = {name: values[0] for name, values in urllib.parse.parse_qs(given.decode("utf-8")).items()}
            except ValueError:
                form = {}
            if window and self.local() and self.path == "/window" and self.headers.get("X-Nyx"):   # `nyx desktop` started once more; a page of another site can't send this header
                return self.send(200, window.again(self.headers["X-Nyx"] == "with its loop", self.headers.get("X-Token", "")[:200]), "text/plain; charset=utf-8")
            if not self.local():
                return self.send(403, "refused")
            if not secrets.compare_digest(form.get("token", ""), token):   # in the frame it is said too, as where Nyx was started anew under an open page
                if self.path == "/chief-ask":   # the words are given back to copy, never in a form with this start's key: another site could have sent them
                    return self.send(403, given_back(home, "this page is of an earlier start of Nyx", form))
                if self.path in IN_FRAME:   # the words of a task, which may have been changed, are given back to copy
                    return self.send(403, "refused: this page is of an earlier start of Nyx; open it again" + (f'<pre class="sent copy">{e(form.get("text", ""))}</pre>' if form.get("text") and self.path in ("/chief-start", "/chief-not-now") else ""), framed=True)
                return self.lost(403, "refused: the page you pressed it on is of an earlier start of Nyx. Nothing was done; open it again", "")   # with no key: another site could have sent this
            if window and self.path == "/keep":
                window.answer = "keep"
                return self.send(303, "", location="/?view=work")
            if window and self.path == "/close":   # closed first, so that whoever hears the answer finds it done; the program stays until the answer is out
                window.answer = "end"
                window.heard.clear()
                try:
                    if window.shut:
                        window.shut()
                    with contextlib.suppress(OSError):   # the window may be gone before it hears
                        self.send(200, f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Nyx</title>{SHEET}<section class="closing"><b>Nyx</b><p>Nyx is closing. If this window stays, close it.</p></section></html>')
                finally:
                    window.heard.set()
                return None
            if self.path.startswith("/chief-"):
                return self.to_chief(form)
            who, id, self.only = service.owner(home), form.get("id", ""), form.get("only", "")[:200]
            try:
                with beside.answering():
                    self.carry_out(who, id, form)
            except service.ledger.Broken as error:
                self.answered(id, f"refused: {error}")
            except state.Busy:
                self.answered(id, "held: the record is in use on this computer; try again in a moment", "busy")

        def to_chief(self, form):
            """After a button of the conversation with the chief: back to the conversation, never into the main page, which may not be framed."""
            import chief   # here, not at the top: only the conversation needs it
            self.only = ""
            only, words, item, said, asks = form.get("only", "")[:200], form.get("text", ""), None, "", self.path == "/chief-ask"
            typed, first = None, ""
            where, leave = chief_at(only) if asks else chief_at(only, part="talk"), asks and form.get("leave") == "yes"
            if self.path not in ("/chief-ask", *IN_FRAME):
                return self.lost(404, "not found: nothing was done")
            with beside.answering(), beside.once(*(form.get(name, "") for name in ("once", "only", "text", "about"))) if asks and not leave and form.get("once") else contextlib.nullcontext(Press()) as press:
                if press.where:   # the same form pressed twice: it was asked, once
                    return self.send(303, "", location=press.where)
                try:
                    service.chosen(home, only)
                    if leave:   # the words stay, and nothing is asked
                        pass
                    elif asks:
                        item = unread(form["about"][:200]) if form.get("about") else None   # kept as it came, should it not be readable now
                        if found := typed_in.read(words):   # a command, of which the chief hears nothing: before the record is read, since a stop holds whether it can be or not
                            press.where = self.by_command(only, *found)
                            return self.send(303, "", location=press.where)
                        item = chief.open_item(home, only, item["id"]) if item else None
                        asking = chief.begin(home, only, words, item)
                        if not beside.ask(only, asking):
                            raise chief.Refused(NOT_STARTED)
                        where = press.where = chief_at(only, about=item["id"]) if item else where
                    elif self.path == "/chief-again":
                        turn = next((one for one in chief.turns(home, only) if one.get("id") == form.get("turn", "")), None)
                        if turn is None:
                            raise chief.Refused("that asking is not kept any more")
                        if not beside.ask(only, chief.begin(home, only, turn["words"], turn["about"])):
                            raise chief.Refused(NOT_STARTED)
                    elif self.path == "/chief-start":   # the owner's press, and the one way from a proposal to an asking
                        typed = form.get("turn", ""), chief.cleaned(words)
                        said, first = self.start_proposed(only, *typed)
                    elif self.path == "/chief-not-now":
                        typed = form.get("turn", ""), chief.cleaned(words)
                        chief.not_now(home, only, typed[0], beside.ended(only), typed[1])   # one that could not be written down is in memory
                    elif self.path == "/chief-stop":
                        chief.stop(home, only)
                    else:
                        chief.clear(home, only)
                        beside.asked.pop(only, None)   # gone from memory too
                except service.Unlisted as error:
                    return self.send(404, given_back(home, str(error), form)) if asks else self.unlisted(error, True, words if self.path in ("/chief-start", "/chief-not-now") else "")
                except chief.Refused as error:
                    said = f"refused: {error.why}" + (f". To mend it: {error.mend}" if error.mend else "")
                except service.ledger.Broken as error:
                    said = f"refused: {error}"
                except state.Busy:
                    said = "refused: the record is in use on this computer; try again in a moment"
                except (OSError, sqlite3.Error) as error:   # a full disk: what can't be noted is not begun. Nothing is sent within the try, so this is never a browser that went away
                    said = f"refused: {unkept(error)}. Nothing was " + {"/chief-stop": "stopped", "/chief-clear": "cleared", "/chief-not-now": "changed"}.get(self.path, "asked")
                if not said and not leave:
                    return self.send(303, "", location=where + ("#started" if self.path == "/chief-start" else ""))   # by which the page around the frame knows to show the new piece of work
                self.send(200, chief_page(home, token, only, item, words, said) if asks else chief_talk(home, token, only, said, beside.ended, typed, first), framed=not asks)

        def by_command(self, app, name, rest):
            """Carry out a command typed in the field: where its answer is shown. One that can't be is refused, and its words stay in the field."""
            import chief   # here, not at the top: only the conversation needs it
            if why := typed_in.wrong(name, rest):
                raise chief.Refused(why)
            if name in typed_in.SHOWN:
                return chief_at(app, show=name)
            if name in ("new", "needs"):
                return "/?" + urllib.parse.urlencode({"only": app, "view": name})
            if name == "stop":
                result = service.stop(home, service.owner(home))
                if result["result"] != "stopped":
                    raise chief.Refused(result["reason"])
                return "/?" + urllib.parse.urlencode({"only": app, "view": "work", "said": f"{result['result']}: {result['reason']}"})
            if name == "run":
                if why := self.run_now(app, rest):
                    raise chief.Refused(why)
                return "/?" + urllib.parse.urlencode({"only": app, "view": "work", "said": f"started: {rest} of {app}; reload this page to see what it made"})
            job, words = rest.split(None, 1) if name == "ask" else (typed_in.planner(home, app), rest)
            if job is None:
                raise chief.Refused("no job here takes what you ask and makes a plan: one does once it lists owner in what it reads")
            result = service.ask(home, app, job, words.strip(), service.owner(home))
            if result["result"] != "asked":
                raise chief.Refused(result["reason"])
            with contextlib.suppress(RuntimeError):   # no thread can be started: the asking is kept, and the loop takes it up
                self.take_up(app, job)
            return "/?" + urllib.parse.urlencode({"only": app, "view": "work", "ask": result["reason"]})

        def run_now(self, app, job):
            """Start one job, the same as `nyx run <app> <job>`, and leave it to finish on its own: why it was not started, or ""."""
            if not any((one["app"], one["job"]) == (app, job) for one in service.jobs(home)):
                return "no such enabled job"
            with state.lock(home.data), state.working(home.data, app):   # Busy here means a cycle is working on this application, and the page says so
                pass
            service.ledger.ready(home.ledger)   # said now, where it is seen: nothing is started that could not be recorded
            def later():
                try:
                    run.cycle(home, engines.available(home.host(), home), only=(app, job))
                except Exception as error:   # said where the owner looks, not lost with the thread
                    run.record(home, app=app, job=job, stage="decide", result="skipped", reason=f"asked for from the page: {type(error).__name__}", end=run.end_of(error))
            beside.go(later)
            return ""

        def start_proposed(self, app, id, words):
            """Ask the job a chief proposed for the task as the owner sent it, as `nyx ask` does: (why nothing was asked, or "", the asking that had come of it already, or "")."""
            import chief   # here, not at the top: only the conversation needs it
            already = "It was started already, and nothing more was asked."
            if service.whose(home, service.once_id(app, id)) == app:   # first, for it is so whatever is kept of the talk
                return already, service.once_id(app, id)
            turn = next((one for one in (beside.ended(app), *chief.turns(home, app)) if one and one.get("id") == id and one.get("proposal")), None)   # one that could not be written down is in memory
            if turn is None:
                raise chief.Refused("that proposal is not kept any more. Nothing was asked")
            result = service.ask(home, app, turn["proposal"]["job"], words, service.owner(home), once=id)
            if result["result"] == "asked already":   # by another window, since the look above
                return already, result["reason"]
            if result["result"] != "asked":
                return f"{result['result']}: {result['reason']}. Nothing was asked", ""
            with contextlib.suppress(RuntimeError):   # no thread can be started: the asking is kept, and the loop takes it up
                self.take_up(app, turn["proposal"]["job"])
            return "", ""

        def take_up(self, app, job):
            """Have a job that was asked begin now, and finish on its own."""
            def later():
                with contextlib.suppress(Exception):   # a cycle is running, or the job failed: the asking is kept, and the loop takes it up
                    run.cycle(home, engines.available(home.host(), home), only=(app, job))
            beside.go(later)

        def answered(self, id, said, did=""):
            """After a button: an answer to an item leads back to what needs the owner, where what came of it stands on top; anything else to the pipeline."""
            did = (did or self.path[1:]) if self.path in ("/approve", "/edit", "/reject", "/instead", "/again", "/undo", "/judge", "/posted", "/not-posted", "/posted-again") else ""
            self.send(303, "", location="/?" + urllib.parse.urlencode({"view": "needs", "did": did, "about": id, "said": said} if did else {"item": id, "said": said}))

        def back(self, where):
            """After a button of the first steps: to a page of its own address, with no application chosen."""
            self.only = ""
            self.send(303, "", location=where)

        def carry_out(self, who, id, form):
            if self.path == "/approve":
                named = " ".join(form.get("at", "").split())   # a yes that names a time, by this computer's clock; empty for at once
                if "timed" in form and not named:   # the button for a time never says yes for at once
                    result = {"result": "refused", "reason": "no time was given; nothing was approved"}
                else:
                    result = (service.approve(home, id, form.get("fingerprint", ""), who, service.at(named) if named else None) if not named or service.at(named) is not None
                              else {"result": "refused", "reason": "that is not a time; nothing was approved"})
            elif self.path == "/edit":   # the words of an effect and nothing else; it then waits for a yes to the new content
                item, plain = service.item(home, id), lambda text: text.replace("\r\n", "\n").strip()   # a browser sends each line break as two characters
                words = plain(form.get("text", ""))
                if item is None or service.sending(home, item) is None:
                    result = {"result": "refused", "reason": "only the words of an effect are changed on this page"}
                elif form.get("fingerprint", "") != item["fingerprint"]:
                    result = {"result": "refused", "reason": "the content is not the one you were shown; look at the item again"}
                elif not words or words == plain(item["content"]["text"]):
                    result = {"result": "refused", "reason": "no new words were given; nothing was changed"}
                else:
                    result = service.edit(home, id, {**item["content"], "text": words}, who, item["fingerprint"])
            elif self.path == "/reject":
                result = service.reject(home, id, who, letting=form.get("letting") == "yes")
            elif self.path == "/instead":   # the same as `nyx instead <id> "<words>"`: kept, and the job that made the plan started here and left to finish on its own
                result = service.instead(home, id, form.get("text", ""), who, form.get("fingerprint", ""))
                item = service.item(home, id) if result["result"] in ("asked", "asked already") else None   # the same words again too: the job may have failed on them, or never have begun
                if item:
                    with contextlib.suppress(RuntimeError):   # no thread can be started: the words are kept, and the loop takes them up
                        self.take_up(item["app"], item["job"])
            elif self.path == "/again":   # the same as `nyx again <id>`
                result = service.again(home, id, who)
            elif self.path == "/undo":   # the same as `nyx undo <id>`
                result = service.undo(home, id, who)
            elif self.path == "/posted":   # the same as `nyx posted <id> [address]`
                result = service.posted(home, id, form.get("address", ""), who)
            elif self.path == "/not-posted":   # the same as `nyx posted <id> --not "<why>"`
                result = service.not_posted(home, id, form.get("why", ""), who)
            elif self.path == "/posted-again":   # the same as `nyx posted <id> --again`
                result = service.ask_anew(home, id, who)
            elif self.path == "/judge":
                result = service.judge(home, id, form.get("verdict", ""), " ".join(form.get("why", "").split())[:300], who)
            elif self.path == "/stop":
                result = service.stop(home, who)
            elif self.path == "/run":   # the same as `nyx run <app> <job>`, started here and left to finish on its own
                app, job = form.get("app", ""), form.get("job", "")
                self.only = self.only or app if any((one["app"], one["job"]) == (app, job) for one in service.jobs(home)) else self.only   # back to the tab of the application whose job was run
                why = self.run_now(app, job)
                result = {"result": "refused", "reason": why} if why else {"result": "started", "reason": f"{job} of {app}; reload this page to see what it made"}
            elif self.path == "/ask":   # the same as `nyx ask <app> <job> <words>`, for whoever sends it: no form of the page does. Kept, and its job started here and left to finish on its own
                app, _, job = form.get("to", "").partition("/")
                result = service.ask(home, app, job, form.get("text", ""), who)
                if result["result"] == "asked":
                    self.take_up(app, job)
                    return self.send(303, "", location="/?" + urllib.parse.urlencode({"view": "work", "ask": result["reason"]}))
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"view": "work", "said": f"{result['result']}: {result['reason']}"}))
            elif self.path == "/begin-name":   # the same as `nyx init <account>`
                named = form.get("owner", "").strip()
                if (home.config / "host.toml").exists():
                    beside.tell("name", True, "This computer's settings are there already; nothing was changed.")
                elif not OWNER.fullmatch(named):
                    beside.tell("name", False, "That is not an account's name: letters, digits, dots, dashes and underscores, 39 at most. Nothing was written.")
                else:
                    try:
                        _, problems = ops.init(home, named)
                    except OSError as error:
                        problems = [f"the settings can't be written: {error.strerror}"]
                    beside.tell("name", not problems, *problems)
                return self.back("/")
            elif self.path == "/begin-engine":   # the same as `nyx connect engine <name>`, for a coding agent with its own sign-in; no key is taken here
                import connect   # here, not at the top: it reads the modules this one does
                name, stop = form.get("engine", ""), run.stopped(home)
                def trial():
                    try:
                        return True, connect.engine(home, name, say=lambda line: None)
                    except connect.Refused as error:
                        return False, [f"{name} is not connected: {error}", "Nothing was changed."]
                if name not in connect.agents_here():
                    beside.tell("engine", False, "Only a coding agent installed on this computer is connected here; nothing was changed.")
                elif stop is not None:   # under a stop no engine is asked
                    beside.tell("engine", False, f"stopped: {stop}")
                else:
                    beside.start("engine", f"{name} is asked for one small try, which can take a few minutes", trial)
                return self.back("/")
            elif self.path == "/add":   # the same as `nyx add <folder | owner/name>`; the keys it names are asked for in a terminal
                words = (form.get("chosen") or form.get("project", "")).strip()
                def add():
                    config, folder, problems = ops.add_named(home, words)
                    if config is None:
                        return False, ["Nothing was added.", *problems], str(folder or "")
                    name = config["name"]
                    missing = [key for key in config.get("secrets", {}) if key not in keys.held(home, name)]
                    return True, [f"{name} is added.", *([f"It names {len(missing)} key(s) this computer doesn't hold. In a terminal: nyx connect app {name}"] if missing else [])], ""
                if home.host() is None:
                    beside.tell("project", False, "This computer's settings come first; nothing was added.")
                elif not words or len(words) > 300 or not words.isprintable():
                    beside.tell("project", False, "No project was named; nothing was added.")
                else:
                    beside.start("project", f"{words} is looked at; a repository is fetched first, which can take some minutes", add)
                return self.back("/?view=add")
            elif self.path in ("/survey", "/draft"):   # the same as `nyx survey <folder>` and `nyx draft <folder>`, only for the folder this page was asked to add and only as its next step
                folder, drafts = form.get("folder", ""), self.path == "/draft"
                def further():
                    lines = service.draft(home, folder) if drafts else service.survey(home, folder, here=True)
                    ok = not lines[0].startswith(("skipped", "refused"))
                    return ok, ["The draft is written."] if drafts and ok else lines   # the commands of a draft are shown with the next step
                try:
                    is_open = bool(folder) and beside.now.folder == folder and service.way_in(home, folder, fetch=False)[0] == ("draft" if drafts else "look")
                except (OSError, subprocess.SubprocessError, state.Busy):
                    is_open = False
                if not is_open:
                    beside.tell("project", False, "That step is not open: name the project again. Nothing was done.")
                else:
                    beside.start("project", f"a draft is written for {folder}" if drafts else f"{folder} is read by a model on this computer, which can take some minutes", further)
                return self.back("/?view=add")
            elif self.path == "/demote":
                result = service.demote(home, form.get("app", ""), form.get("job", ""), "shadow", "from the admin page", who)
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"app": form.get("app", ""), "box": "job/" + form.get("job", ""), "said": f"{result['result']}: {result['reason']}"}))   # back at the job's box
            else:
                return self.lost(404, "not found: nothing was done")   # resume and restore are not here: they are the terminal's
            self.answered(id, f"{result['result']}: {result['reason']}")
    return Handler


def server(home, port=8717, window=None):
    """The page's server, bound to this computer only. `port` 0 picks a free one; `window` is what the page may ask of the window of `nyx desktop` it is shown in."""
    made = http.server.ThreadingHTTPServer(("127.0.0.1", port), http.server.BaseHTTPRequestHandler)
    made.beside = Beside()   # whoever ends the server ends this too
    if window:
        window.beside = made.beside
    made.RequestHandlerClass = handler(home, secrets.token_urlsafe(32), made.server_address[1], made.beside, window)
    return made
