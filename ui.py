# SPDX-License-Identifier: AGPL-3.0-only
"""The admin page: `nyx ui`. See docs/DESIGN.md, section 6.

One page, served only to this computer, over the same service the commands use, opening on an application's home, at the work that needs its owner: on the
left the application, a new task, the chat with its chief and its work in three groups, in the middle what was chosen with the field that asks the chief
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

The conversation with an application's chief is at /chief?only=<application>: a form that stands still, and
above it, in a frame, what was said, in which the page's script draws an answer as it is being said, so nothing
reloads under what is being typed. What the frame shows alone may be framed, and only by this page; every other answer refuses it.
The chief is started by Send, or Send again, and by nothing else. Where its answer proposes a piece of work, a card under it shows
the whole task, and only its button Start asks the job for it, once. No key is typed there either. The home around
the frame holds SCRIPT, by which Enter sends; its policy names it by its hash, and without it the button sends.
"""
import base64
import collections
import contextlib
import datetime
import hashlib
import hmac
import html
import http.server
import json
import os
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
import version

# One small figure for each kind of actor, the same as in the README's pictures; a page uses one by its name.
FIGURES = '<svg class="figures" width="0" height="0" aria-hidden="true"><defs><symbol id="person" viewBox="0 0 32 32"><circle class="flat" cx="16" cy="10.5" r="6.5"/><path class="flat" d="M3.5,30 C3.5,22 9.5,19 16,19 C22.500,19 28.5,22 28.5,30 z"/></symbol><symbol id="robot" viewBox="0 0 32 32"><path class="line" d="M16,7 V3.5"/><circle class="flat" cx="16" cy="3" r="2.2"/><rect class="flat" x="1.5" y="13.5" width="4" height="7" rx="2"/><rect class="flat" x="26.5" y="13.5" width="4" height="7" rx="2"/><rect class="flat" x="5" y="7" width="22" height="20" rx="7"/><circle class="eye" cx="11.8" cy="15.5" r="2.8"/><circle class="eye" cx="20.2" cy="15.5" r="2.8"/><path class="mark thin" d="M12,21.5 q4,2.6 8,0"/></symbol><symbol id="chief" viewBox="0 0 32 32"><path class="flat" d="M8,7 L10.5,1.5 L16,5 L21.5,1.5 L24,7 z"/><rect class="flat" x="1.500" y="14.5" width="4" height="7" rx="2"/><rect class="flat" x="26.5" y="14.5" width="4" height="7" rx="2"/><rect class="flat" x="5" y="8" width="22" height="20" rx="7"/><circle class="eye" cx="11.8" cy="16.5" r="2.8"/><circle class="eye" cx="20.2" cy="16.5" r="2.8"/><path class="mark thin" d="M12,22.5 q4,2.6 8,0"/></symbol><symbol id="shield" viewBox="0 0 32 32"><path class="flat" d="M16,2.5 L27.5,7 V15 C27.5,22.5 22.5,27.5 16,30 C9.5,27.5 4.500,22.5 4.500,15 V7 z"/><path class="mark" d="M10.5,16 l4,4 l7.5,-8.5"/></symbol><symbol id="core" viewBox="0 0 32 32"><path class="line" d="M11,3 V8 M16,3 V8 M21,3 V8 M11,24 V29 M16,24 V29 M21,24 V29 M3,11 H8 M3,16 H8 M3,21 H8 M24,11 H29 M24,16 H29 M24,21 H29"/><rect class="flat" x="7" y="7" width="18" height="18" rx="4"/><rect class="eye" x="12" y="12" width="8" height="8" rx="2"/></symbol><symbol id="window" viewBox="0 0 32 32"><rect class="flat" x="2.5" y="5" width="27" height="22" rx="5"/><rect class="eye" x="5.500" y="12" width="21" height="12" rx="2.5"/><circle class="eye" cx="7.5" cy="8.6" r="1.3"/><circle class="eye" cx="11.5" cy="8.6" r="1.3"/></symbol><symbol id="prompt" viewBox="0 0 32 32"><rect class="flat" x="2.5" y="5" width="27" height="22" rx="5"/><path class="mark mid" d="M9,12.5 l5,3.5 l-5,3.5 M17,20 h6"/></symbol><symbol id="branch" viewBox="0 0 32 32"><path class="line" d="M9,10 V22 M23,13 C23,19 9,16 9,22"/><circle class="flat" cx="9" cy="7" r="3.8"/><circle class="flat" cx="9" cy="25" r="3.8"/><circle class="flat" cx="23" cy="10" r="3.8"/></symbol><symbol id="globe" viewBox="0 0 32 32"><circle class="line" cx="16" cy="16" r="12.5"/><ellipse class="line" cx="16" cy="16" rx="5.5" ry="12.5"/><path class="line thin" d="M4,16 H28 M6,9.5 H26 M6,22.5 H26"/></symbol></defs></svg>'


def figure(name, role, size=22):
    """One of those figures, in the colour of its role: people, nyx, app, engine or outside."""
    return f'<svg class="fig c-{role}" viewBox="0 0 32 32" width="{size}" height="{size}" aria-hidden="true"><use href="#{name}"/></svg>'


# Nyx's mark: the drawing of docs/nyx.svg without the word, coloured by the style; and the simple one of site/icon.svg, for a browser's tab.
SIGN = '<svg class="sign" viewBox="9 9 114 106" width="30" height="28" aria-hidden="true"><g transform="translate(64 64) scale(0.8) translate(-72 -62)"><path d="M95 38 C80 40 73 45 73 52 C73 54 75 56 77 59 L85 69 C86 71 84 72.5 80 73 C79 75 83 76 83 78 C83 79.5 80 80 80 81 C80 82 82.5 83 82 85 C81 87 78 87 78 90 C78 95 84 100 95 101 A43 43 0 1 1 95 38 z" class="m"/><path d="M54 57 L54 44 M62 57 L62 51 L69 46 M46 57 L46 52 L39 46 M42 64 L30 64 M42 73 L35 73 L30 80 M47 80 L47 88 L40 95 M60 80 L60 92" class="o" fill="none" stroke-width="2.8" stroke-linejoin="round"/><circle cx="54" cy="44" r="3.4" class="n"/><circle cx="69" cy="46" r="3.4" class="n"/><circle cx="39" cy="46" r="3.4" class="n"/><circle cx="30" cy="64" r="3.4" class="n"/><circle cx="30" cy="80" r="3.4" class="n"/><circle cx="40" cy="95" r="3.4" class="n"/><circle cx="60" cy="92" r="3.4" class="n"/><rect x="39" y="54" width="30" height="28" rx="5" class="n"/><rect x="47.5" y="61.5" width="13" height="13" rx="2.5" class="l"/><path transform="translate(44 25) rotate(-22) scale(0.95)" d="M-27 6 V-20 L-9 -5 V-20 L9 -5 V-20 L27 -5 V6 Q0 -7 -27 6 z" class="g"/><g transform="translate(114 72) scale(0.8)"><g transform="rotate(45)"><rect x="-5.5" y="-22" width="11" height="44" rx="1.5" class="g"/><rect x="-5.5" y="-17" width="5.5" height="2.2" class="n"/><rect x="-5.5" y="-11" width="3.6" height="2.2" class="n"/><rect x="-5.5" y="-5" width="5.5" height="2.2" class="n"/><rect x="-5.5" y="7" width="3.6" height="2.2" class="n"/><rect x="-5.5" y="13" width="5.5" height="2.2" class="n"/></g><g transform="rotate(-45)"><path d="M-3 -13 H3 V22 Q3 24.5 0 24.5 Q-3 24.5 -3 22 z M-14 -26 H-7 V-24 H7 L15 -21 V-17 L7 -13 H-7 V-11 H-14 z" class="n o" stroke-width="6" stroke-linejoin="round"/><path d="M-3 -13 H3 V22 Q3 24.5 0 24.5 Q-3 24.5 -3 22 z M-14 -26 H-7 V-24 H7 L15 -21 V-17 L7 -13 H-7 V-11 H-14 z" class="g"/></g></g></g></svg>'
ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><rect width="128" height="128" rx="28" fill="#1c1840"/><g transform="translate(64 64) scale(1.02) translate(-61 -60)"><path d="M95 38 C80 40 73 45 73 52 C73 54 75 56 77 59 L85 69 C86 71 84 72.5 80 73 C79 75 83 76 83 78 C83 79.5 80 80 80 81 C80 82 82.5 83 82 85 C81 87 78 87 78 90 C78 95 84 100 95 101 A43 43 0 1 1 95 38 z" fill="#f4f2ff"/><path transform="translate(44 25) rotate(-22) scale(0.95)" d="M-27 6 V-20 L-9 -5 V-20 L9 -5 V-20 L27 -5 V6 Q0 -7 -27 6 z" fill="#ffd479"/></g></svg>'


STYLE = """
:root { color-scheme: light dark; --paper: #fff; --band: #f7f7f8; --card: #fff; --pill: #ececee; --line: #e4e4e7; --wire: #85858c; --ink: #18181b; --soft: #62626a; --tint: #18181b; --on: #fff; --gold: #ffc42e; --on-gold: #18181b; --brass: #a86c00; --ok: #17693a; --bad: #b3261e;
  --people: #8e36c4; --app: #1a7f3c; --engine: #b06300; --outside: #5f5f5f; --t-s: .8125rem; --t-m: .9375rem; --t-l: 1.125rem; --t-xl: 1.375rem; --r-s: .5rem; --r-m: .75rem; }
@media (prefers-color-scheme: dark) { :root { --paper: #111113; --band: #0b0b0c; --card: #18181b; --pill: #27272b; --line: #2b2b30; --wire: #7a7a82; --ink: #ececee; --soft: #a0a0a8; --tint: #f4f4f5; --on: #111113; --gold: #ffcf4d; --on-gold: #18181b; --brass: #ffd479; --ok: #5fcf8e; --bad: #ff8a80; --people: #c77dff; --app: #4cd97b; --engine: #ffb340; --outside: #a7a7a7; } }
* { box-sizing: border-box; } html { scrollbar-gutter: stable; }
body { margin: 0; background: var(--paper); color: var(--ink); accent-color: var(--tint); caret-color: var(--tint); font: 15px/1.5 -apple-system, BlinkMacSystemFont, system-ui, sans-serif; -webkit-font-smoothing: antialiased; overflow-wrap: break-word; }
small { font-size: var(--t-s); } code { font-family: ui-monospace, monospace; overflow-wrap: anywhere; } input, select, textarea { font: inherit; max-width: 100%; }
:root { scrollbar-color: var(--wire) transparent; } * { scrollbar-width: thin; }
::selection { background: var(--tint); color: var(--on); } ::placeholder { color: var(--soft); opacity: 1; } a { color: var(--tint); text-decoration-thickness: 1px; text-underline-offset: .2em; } td, .when, .timeline text, .entry small { font-variant-numeric: tabular-nums; }
a, summary { min-height: 1.75rem; padding: .2rem 0; } a { display: inline-block; max-width: 100%; overflow-wrap: anywhere; } summary { cursor: pointer; } button, select, input[type=text], input[type=datetime-local] { min-height: 1.75rem; }
header { display: flex; flex: none; flex-wrap: wrap; gap: .35rem; align-items: center; min-height: 3.5rem; padding: .5rem 1.25rem; border-bottom: 1px solid var(--line); }
header span { color: var(--soft); overflow-wrap: anywhere; } header form { margin-left: auto; } header button { padding: .3rem 1rem; } .foot a.tab { flex: none; } .foot form { min-width: 0; } .foot button { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding: .25rem .75rem; font-size: var(--t-m); }
.stopped { color: var(--bad); font-weight: 600; }
main { display: grid; grid-template-columns: minmax(18rem, 26rem) minmax(0, 1fr); min-height: calc(100vh - 4rem); } main > * { min-width: 0; }
nav { border-right: 1px solid var(--line); padding: .5rem; }
nav a { display: block; padding: .55rem .75rem; border-radius: var(--r-s); color: inherit; text-decoration: none; }
nav a.on { background: var(--pill); }
.job { margin: 0; padding: .4rem .75rem; } .job form { float: right; } nav small, .meta, dt { color: var(--soft); } nav h3, article h3 { margin: 1rem .75rem .25rem; font-size: var(--t-s); font-weight: 600; color: var(--soft); }
article { padding: 1.25rem 1.75rem; max-width: 52rem; } article, .wide { overflow-x: auto; }
h2 { margin: 0 0 .25rem; font-size: var(--t-l); font-weight: 600; letter-spacing: -.01em; }
pre { padding: .9rem 1rem; border: 1px solid var(--line); border-radius: var(--r-s); white-space: pre-wrap; overflow-wrap: anywhere; font: 13px/1.5 ui-monospace, monospace; }
article h3 { margin: 1.5rem 0 .4rem; } dl { margin: 1rem 0; } dt { font-size: var(--t-s); margin-top: .7rem; } dd { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.change { overflow-x: auto; white-space: pre; } .change span { display: block; width: max-content; } .add { color: var(--ok); } .cut { color: var(--bad); }
table { border-collapse: collapse; width: 100%; font-size: var(--t-m); } td { min-width: 3.5rem; overflow-wrap: break-word; } td a, td code { overflow-wrap: inherit; } .long { overflow-wrap: anywhere; } td.at { white-space: nowrap; } td { padding: .25rem .75rem .25rem 0; vertical-align: top; border-top: 1px solid var(--line); }
form { display: inline; } button { font: inherit; padding: .45rem 1rem; border-radius: var(--r-s); border: 1px solid var(--line); background: none; color: inherit; cursor: pointer; }
button.small { padding: .1rem .6rem; font-size: var(--t-s); margin-top: .2rem; } button.yes { background: var(--tint); border-color: var(--tint); color: var(--on); font-weight: 600; } button.halt { border-color: transparent; color: var(--soft); } button.halt:hover, button.halt:focus-visible, .closing button.halt { border-color: var(--bad); color: var(--bad); }
.said { padding: .6rem 1rem; border-radius: var(--r-s); background: var(--pill); margin: 0 0 .5rem; }
.flows { margin: 0; padding: .6rem 1.25rem 1rem; border-bottom: 1px solid var(--line); background: var(--paper); overflow-x: auto; }
.flows > summary { cursor: pointer; list-style: none; display: flex; gap: .5rem; align-items: center; flex-wrap: wrap; font-size: var(--t-s); color: var(--soft); padding: .2rem 0; } .flows > summary::-webkit-details-marker { display: none; }
.flows > summary::before { content: "▸"; } .flows[open] > summary::before { content: "▾"; } .chip { display: inline-flex; align-items: center; padding: .1rem .6rem; border-radius: 1rem; background: var(--card); border: 1px solid var(--line); color: var(--ink); }
.flow { margin: .6rem 0 0; } .flow svg { margin: 0 auto; } .offs { display: flex; gap: .5rem; flex-wrap: wrap; margin-top: .8rem; font-size: var(--t-s); color: var(--soft); align-items: center; }
.in p.now { display: flex; align-items: center; } .now .word { flex: 1; overflow: hidden; text-overflow: ellipsis; } .now .dot { flex: none; } .now .when { margin-left: .5rem; }
.card.shadow { stroke-dasharray: 5 4; filter: none; } a.box.dim { opacity: .6; } .tag.mode { background: none; border: 1px solid var(--line); }
.flow.off { max-width: 15rem; } .flow h3 { margin: 0 0 .25rem; font-size: var(--t-s); font-weight: 600; color: var(--soft); } .flow p { margin: .2rem 0; font-size: var(--t-s); } .flow svg { display: block; }
.card { fill: var(--card); stroke: var(--line); stroke-width: 1; }
.card.reading, .card.target { fill: var(--pill); filter: none; stroke: none; }
.edge { fill: none; stroke: var(--wire); stroke-width: 1.5; stroke-linecap: round; } .edge.live { stroke: var(--tint); stroke-width: 2; } .tip { fill: var(--wire); } .tip-live { fill: var(--tint); }
.in { padding: .55rem .7rem; font-size: var(--t-s); line-height: 1.4; height: 100%; overflow: hidden; color: var(--ink); } .in b { font-size: var(--t-m); font-weight: 600; margin-right: .4rem; } .in small { font-size: var(--t-s); } .in small, .when { color: var(--soft); } .in p.now { clear: both; }
a.box { cursor: pointer; } a.box:hover .card, a.box.on .card { stroke: var(--tint); stroke-width: 1.5; } a.box .in { pointer-events: none; } a.box .in form { pointer-events: auto; }
pre.words { white-space: pre-wrap; font: inherit; font-size: var(--t-m); padding: .8rem 1rem; border-radius: var(--r-s); background: var(--pill); max-width: 50rem; }
.in p { margin: .3rem 0 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .in form { float: right; }
.in.reading, .in.target { display: flex; flex-direction: column; justify-content: center; padding: 0 .7rem; } .in.reading b, .in.target b { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .in .tags { gap: .2rem; } .in .tag { box-sizing: border-box; max-width: 100%; padding: .05rem .4rem; white-space: normal; word-break: break-all; } .in.reading b, .in.target b { font-size: var(--t-s); } .in.reading small, .in.target small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.dot { display: inline-block; width: .7rem; height: .7rem; border-radius: 50%; margin-right: .4rem; background: var(--soft); } .timeline { display: block; box-sizing: content-box; background: var(--card); border-radius: var(--r-m); border: 1px solid var(--line); } .timeline .tick { stroke: var(--line); } .timeline .lane { stroke: var(--line); stroke-dasharray: 2 4; }
.timeline text { font-size: 12px; fill: var(--soft); } .timeline .who { font-size: 12px; fill: var(--ink); } .bar.fine { fill: var(--ok); } .bar.wrong { fill: var(--bad); } .bar.skip { fill: none; stroke: var(--wire); pointer-events: all; } .bar.busy { fill: var(--tint); }
pre.said { max-height: 32rem; overflow: auto; background: var(--card); } a.chip { text-decoration: none; } .tag.by-agent { background: var(--tint); color: var(--on); } .tag.by-merge { background: none; border: 1px solid var(--line); }
.dot.idle { clip-path: circle(32%); } .dot.skip { background: none; border: 2px solid var(--soft); } .dot.fine, .dot.wrong, .dot.needs, .dot.off { border-radius: 0; } .dot.fine { background: var(--ok); clip-path: polygon(0 55%, 16% 38%, 38% 60%, 84% 10%, 100% 26%, 38% 92%); } .dot.needs { background: var(--brass); clip-path: polygon(50% 0, 100% 50%, 50% 100%, 0 50%); }
.dot.wrong { background: var(--bad); clip-path: polygon(0 18%, 18% 0, 50% 32%, 82% 0, 100% 18%, 68% 50%, 100% 82%, 82% 100%, 50% 68%, 18% 100%, 0 82%, 32% 50%); } .dot.off { background: var(--soft); clip-path: polygon(0 35%, 100% 35%, 100% 65%, 0 65%); }
.tags { display: flex; flex-wrap: wrap; gap: .3rem; align-items: center; } .tag { padding: .05rem .5rem; border-radius: 1rem; background: var(--pill); font-size: var(--t-s); } .open-now { margin: 0; padding: 0; list-style: none; } .open-now > li { padding: .6rem 0; border-top: 1px solid var(--line); } .open-now p { margin: .2rem 0; } .open-now ul { margin: .3rem 0; padding-left: 1.2rem; } .tag.open { background: var(--gold); color: var(--on-gold); } .tag.right { background: color-mix(in srgb, var(--ok) 18%, transparent); color: var(--ok); } .tag.wrong { background: color-mix(in srgb, var(--bad) 16%, transparent); color: var(--bad); }
header a.tab, .hood a.tab, .foot a.tab { color: var(--soft); text-decoration: none; padding: .25rem .7rem; border-radius: 1rem; font-size: var(--t-m); font-weight: 500; max-width: 14rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .hood a.tab.on { background: var(--pill); color: inherit; }
header .sign { order: -1; flex: none; z-index: 1; margin-right: -2.6rem; pointer-events: none; } .sign .m, .sign .l { fill: #2a2560; } .sign .g { fill: #c98500; } .sign .n { fill: Canvas; } .sign .o { stroke: Canvas; }
@media (prefers-color-scheme: dark) { .sign .m { fill: #f4f2ff; } .sign .g, .sign .l { fill: #ffd479; } }
header a.tab.name { color: inherit; font-size: var(--t-l); font-weight: 700; padding-left: 2.7rem; } header a.tab.due { padding: .1rem .7rem; min-height: 1.75rem; display: inline-flex; align-items: center; background: var(--gold); color: var(--on-gold); font-size: var(--t-s); font-weight: 600; } .hood { display: flex; flex: 1; flex-wrap: wrap; gap: .3rem; align-items: center; margin-left: .75rem; } .hood .apps { margin: 0 .5rem 0 auto; } .hood .apps > summary { padding: .3rem .75rem; }
.wide { padding: 1.5rem; background: var(--paper); min-height: calc(100vh - 3.5rem); } .wide h3 { margin: 1.5rem 0 .5rem; font-size: var(--t-s); font-weight: 500; color: var(--soft); } .wide h3::first-letter { text-transform: uppercase; }
.topo { display: block; } .lab { font-size: 12px; fill: var(--soft); } .card.nyx { stroke: var(--tint); stroke-width: 1.5; } .card.chief { stroke: var(--wire); stroke-width: 1.5; }
.figures { position: absolute; } .fig { vertical-align: -5px; margin-right: .4rem; fill: currentColor; stroke: currentColor; } .in.sys .fig { float: right; margin: 0 0 0 .4rem; }
.flat { stroke: none; } .eye { fill: var(--card); stroke: none; } .line { fill: none; stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; } .mark { fill: none; stroke: var(--card); stroke-width: 2.6; stroke-linecap: round; stroke-linejoin: round; } .mark.thin, .line.thin { stroke-width: 1.8; } .mark.mid { stroke-width: 2.2; }
.c-people { color: var(--people); } .c-nyx { color: var(--tint); } .c-app { color: var(--app); } .c-engine { color: var(--engine); } .c-outside { color: var(--outside); }
.card.r-people, .card.r-app, .card.r-engine, .card.r-outside { fill: var(--card); stroke: var(--line); } .card.r-nyx { fill: var(--pill); stroke: var(--wire); }
.agents.listed { display: none; } .listed .in { height: auto; padding: 0; } .listed div.agent { padding: .8rem 1rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); } .listed div.agent > a { display: block; color: inherit; text-decoration: none; } .listed form { float: right; } .in.sys { white-space: normal; } .in.sys small { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .in.sys code { font: 12px ui-monospace, monospace; color: inherit; }
.agents { display: grid; grid-template-columns: repeat(auto-fill, minmax(19rem, 1fr)); gap: 1rem; } .agents > div.agent { padding: .9rem 1rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); } .agents > div.agent > a { color: inherit; text-decoration: none; } .agents > div.agent > a:hover { text-decoration: underline; } .agents > div.agent details { margin: .4rem 0 0; font-size: var(--t-s); }
a.agent { display: block; padding: .9rem 1rem; border-radius: var(--r-m); background: var(--card); border: 1px solid var(--line); color: inherit; text-decoration: none; }
a.agent:hover { border-color: var(--tint); } .agent b { font-size: var(--t-m); } .agent p { margin: .35rem 0 0; font-size: var(--t-s); } .agent small { color: var(--soft); } .agent .state { float: right; color: var(--soft); font-size: var(--t-s); font-weight: 600; }
.agent .when .dot { margin: 0 0 0 .2rem; } .dot.busy { background: none; border: .2rem solid var(--tint); border-right-color: transparent; animation: beat 1.2s ease-in-out infinite; } @keyframes beat { 50% { background-color: color-mix(in srgb, var(--tint) 35%, transparent); } } .wide table { background: var(--card); border-radius: var(--r-m); } .wide td { padding: .35rem .8rem; vertical-align: baseline; } .wide td a { color: inherit; text-decoration: none; } .wide td a:hover, .wide td a:focus-visible, .rows a:hover, .rows a:focus-visible { text-decoration: underline; } .rows a { color: inherit; text-decoration: none; font-weight: 500; } .rows small { color: var(--soft); }
.judge { display: flex; gap: .4rem; align-items: center; margin-top: .6rem; } .judge input[type=text] { font: inherit; flex: 1; max-width: 26rem; padding: .4rem .6rem; border: 1px solid var(--line); border-radius: var(--r-s); background: none; color: inherit; } .judge label { display: inline-flex; align-items: center; min-height: 1.75rem; } .when { margin-left: auto; font-size: var(--t-s); }
button.run { padding: .1rem .7rem; font-size: var(--t-s); font-weight: 600; border: 1px solid var(--wire); border-radius: 1rem; background: var(--card); color: var(--tint); }
:focus-visible { outline: 2px solid var(--tint); outline-offset: 2px; } a.box:focus-visible .card { stroke: var(--tint); stroke-width: 3; }
input.secret { -webkit-text-security: disc; } pre.copy { user-select: all; } .hand .judge { align-items: flex-end; max-width: 34rem; } .hand .judge .why { flex: 1 1 12rem; flex-direction: column; align-items: stretch; } .hand .judge input[type=text] { width: 100%; max-width: none; box-sizing: border-box; } .hand h4 { margin: .6rem 0 0; } pre.sent { max-height: 24rem; overflow-y: auto; font: inherit; padding: .9rem 1.1rem; border-radius: var(--r-m); background: var(--band); margin: .4rem 0; } .answers { margin: 1rem 0; } .answers p { margin: 0 0 .5rem; } .later { display: flex; flex-wrap: wrap; gap: .5rem; align-items: center; margin-top: .6rem; } .later input { font: inherit; padding: .4rem .6rem; }
.ask label { display: flex; flex-direction: column; gap: .3rem; } .judge { flex-wrap: wrap; } .judge .why { display: flex; flex: 1; gap: .4rem; align-items: center; } details { margin: .6rem 0; } summary::marker { color: var(--wire); }
body.home { display: flex; flex-direction: column; height: 100vh; } body.home > .said { margin: 0; border-radius: 0; }
.desk { flex: 1; min-height: 0; display: grid; grid-template-columns: 264px minmax(0, 1fr); } .desk.three { grid-template-columns: 264px minmax(0, 1fr) minmax(0, 1.1fr); } .desk > * { min-width: 0; min-height: 0; }
.side { display: flex; flex-direction: column; background: var(--band); border-right: 1px solid var(--line); } .side header { gap: .4rem; min-height: 3.25rem; padding: .5rem .75rem 0; border: 0; } .side nav { flex: 1; min-height: 0; overflow-y: auto; border: 0; } .foot { display: flex; flex: none; flex-wrap: wrap; align-items: center; gap: .5rem; padding: .4rem .5rem; } .foot form { margin-left: auto; } .side > input, .side > label { display: none; } .side p.stopped { margin: .25rem .75rem .75rem; font-size: var(--t-s); font-weight: 400; overflow-wrap: anywhere; }
.side .apps { margin: 0 0 .5rem; } .apps > summary { display: flex; align-items: center; gap: .5rem; list-style: none; } .apps > summary::-webkit-details-marker { display: none; } .apps > summary::after { content: ""; padding: .17rem; margin: -.2rem .15rem 0 auto; border: solid var(--soft); border-width: 0 1.5px 1.5px 0; transform: rotate(45deg); }
.side a.new, .side a.talk { display: flex; align-items: center; gap: .6rem; font-weight: 500; } .side a svg.i { flex: none; fill: none; stroke: var(--soft); stroke-width: 1.5; stroke-linecap: round; stroke-linejoin: round; }
.side h3 { margin: 1.25rem .75rem .35rem; font-weight: 500; } .finished { margin: 1rem 0 0; } .finished > summary { display: flex; align-items: center; gap: .4rem; padding: .35rem .75rem; border-radius: var(--r-s); list-style: none; color: var(--soft); } .finished > summary::-webkit-details-marker { display: none; } .finished > summary:hover { background: var(--pill); } .finished > summary h3 { margin: 0; padding: 0; } .finished > summary::after { content: ""; padding: .15rem; margin-left: auto; border: solid currentColor; border-width: 0 1.5px 1.5px 0; transform: rotate(-45deg); } .finished[open] > summary::after { transform: rotate(45deg); }
.side a.entry { position: relative; padding: .4rem .75rem .45rem 1.9rem; } a.entry small { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } a.entry b { display: block; overflow-wrap: anywhere; font-weight: 400; font-size: var(--t-m); line-height: 1.4; } a.entry:has(.needs) b { font-weight: 600; }
.entry .dot { position: absolute; left: .7rem; top: .75rem; margin: 0; }
.mid { display: flex; flex-direction: column; } .mid .work { flex: 1; min-height: 0; overflow: auto; } .mid iframe { flex: 1; min-height: 0; width: 100%; border: 0; } .mid iframe.short { flex: none; height: 9rem; } .mid iframe.bar { flex: none; height: 4.7rem; } .mid > .said { margin: 0; border-radius: 0; overflow-wrap: anywhere; }
.fresh[hidden] { display: none; } .fresh:not([hidden]) { display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 0 1rem .75rem; text-align: center; } .fresh h2 { font-size: var(--t-xl); } .fresh p { display: flex; flex-wrap: wrap; gap: .5rem; justify-content: center; max-width: 40rem; margin: .4rem 0; } .fresh a.chip { padding: .3rem .9rem; } .mid:has(> .fresh:not([hidden])) { justify-content: center; } .mid:has(> .fresh:not([hidden]))::after { content: ""; height: 12vh; } .mid:has(> .fresh:not([hidden])) > .ask textarea { min-height: 5rem; }
.mid > .ask { flex: none; flex-flow: row wrap; align-items: center; gap: .25rem .75rem; width: calc(100% - 2rem); max-width: 44rem; margin: .5rem auto 1rem; padding: .75rem .75rem .6rem 1rem; border: 1px solid var(--line); border-radius: 1rem; background: var(--card); box-shadow: 0 1px 2px rgb(0 0 0 / .04), 0 6px 20px rgb(0 0 0 / .05); } .mid > .ask:has(textarea:focus-visible) { border-color: var(--wire); }
.mid > .ask:has(textarea:read-only) { border-color: var(--line); } .mid > .ask:has(textarea:read-only) textarea { color: var(--soft); } .mid > .ask:has(textarea:read-only) button:not(.leave) { opacity: .5; pointer-events: none; }
.mid > .ask p { margin: 0; font-size: var(--t-s); color: var(--soft); overflow-wrap: anywhere; } .mid > .ask p.about { flex: 0 1 auto; min-width: 0; max-width: min(100%, 26rem); display: flex; gap: .5rem; align-items: center; } .mid > .ask p.about:has(.leave) { padding: 0 .3rem 0 .6rem; border-radius: 1rem; background: var(--pill); } .mid > .ask p.about.cannot { flex: 1 1 100%; } .mid > .ask p.about > span { flex: 0 1 auto; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .mid > .ask p.cannot > span { white-space: normal; } .mid > .ask .leave { flex: none; margin: 0; padding: 0 .5rem; min-height: 1.75rem; text-decoration: none; color: var(--soft); }
.mid > .ask textarea { flex: 1 0 100%; min-height: 1.75rem; max-height: 40vh; field-sizing: content; padding: .1rem 0; border: 0; border-radius: 0; background: none; resize: none; outline: none; } .mid > .ask button:not(.leave) { align-self: center; margin-left: auto; padding: .3rem .9rem; border-radius: 1rem; }
.work article { overflow: visible; max-width: 47.5rem; margin: 0 auto; padding: 2rem 1.75rem; } .work h2:first-child { font-size: var(--t-xl); line-height: 1.35; }
.desk aside { display: flex; flex-direction: column; overflow: hidden; padding: .9rem 1.25rem; background: var(--band); border-left: 1px solid var(--line); } .desk aside pre { flex: 0 1 auto; min-height: 0; margin: 0; padding: .25rem 0; border: 0; overflow: auto; } .change span { min-width: 100%; padding: 0 .5rem; } .change .add { background: color-mix(in srgb, var(--ok) 11%, transparent); } .change .cut { background: color-mix(in srgb, var(--bad) 10%, transparent); } .change .of { margin-top: .75rem; color: var(--ink); font-weight: 600; } .change .at { color: var(--soft); }
.changes { min-height: 0; overflow: auto; } .changes .file { margin: 0 0 .75rem; border: 1px solid var(--line); border-radius: var(--r-s); background: var(--card); overflow: clip; } .changes .file > summary { position: sticky; top: 0; display: flex; gap: .75rem; justify-content: space-between; padding: .4rem .7rem; background: var(--card); font-size: var(--t-s); } .changes .file > summary b { min-width: 0; overflow-wrap: anywhere; font-weight: 600; } .changes .file > summary small { flex: none; } .desk aside .changes pre { max-height: none; background: none; } .change span[data-n]::before { content: attr(data-n); display: inline-block; width: 2.6rem; margin-right: .6rem; text-align: right; color: var(--soft); opacity: .7; } aside.shut .changes { display: none; }
.at-it .step, .seen { margin-top: .5rem; } .seen { display: flex; flex-wrap: wrap; gap: .5rem .75rem; align-items: center; } .seen form { margin: 0; } .warns { margin: 0 0 1.25rem; padding: .8rem 1rem; border: 1px solid color-mix(in srgb, var(--bad) 40%, transparent); border-radius: var(--r-m); background: color-mix(in srgb, var(--bad) 7%, transparent); } .warns p { margin: 0 0 .5rem; } .part .switch { display: flex; gap: .75rem; align-items: center; margin-top: .75rem; } .part .switch p { margin: 0; } .settings { max-width: 46rem; } .settings .part { margin: 0 0 1rem; } .settings pre { white-space: pre-wrap; overflow-wrap: anywhere; }
.desk aside h3 { flex: none; display: flex; justify-content: space-between; align-items: center; margin: 0 0 .5rem; font-size: var(--t-m); } a.fold { display: flex; flex: none; padding: .4rem; margin: -.4rem -.65rem -.4rem auto; border-radius: var(--r-s); color: var(--soft); } a.fold svg { flex: none; fill: none; stroke: currentColor; stroke-width: 1.4; } a.fold[aria-expanded=true] path { stroke-width: 5; stroke-opacity: .45; }
.desk.three:has(> aside.shut) { grid-template-columns: 264px minmax(0, 1fr) 3.25rem; } .desk aside.shut { padding-left: .5rem; } aside.shut pre, aside.shut h3 span { display: none; } ul.steps { list-style: none; margin: .25rem 0 .75rem; padding: 0 0 0 .9rem; border-left: 1px solid var(--line); font-size: var(--t-s); } ul.steps li { margin: .2rem 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--soft); } ul.steps b { font-weight: 500; color: var(--ink); }
.apps { position: relative; margin: .25rem 0; } .apps > summary { padding: .4rem .75rem; border-radius: var(--r-s); font-weight: 600; overflow-wrap: anywhere; } .apps > .strip { position: absolute; z-index: 2; right: 0; min-width: 100%; } .apps .count { padding: 0 .5rem; border-radius: 1rem; background: var(--gold); color: var(--on-gold); font-size: var(--t-s); font-weight: 600; } .strip a.begins { margin-top: .3rem; border-top: 1px solid var(--line); border-radius: 0 0 var(--r-s) var(--r-s); }
.ask { display: flex; flex-direction: column; gap: .6rem; max-width: 46rem; }
.ask textarea { font: inherit; min-height: 9rem; padding: .7rem .9rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); color: inherit; resize: vertical; }
.ask button { align-self: flex-start; background: var(--tint); border-color: var(--tint); color: var(--on); font-weight: 600; } button.go { background: var(--tint); border-color: var(--tint); color: var(--on); font-weight: 600; }
.begin { padding: 9vh 1.25rem 3rem; } .begin > * { max-width: 40rem; margin-inline: auto; } .begin > h2 { margin-bottom: 1.25rem; font-size: var(--t-xl); text-align: center; } .begin .said { margin-block: 0 1rem; overflow-wrap: anywhere; } .begin .said p { margin: .2rem 0; } .said.failed { background: color-mix(in srgb, var(--bad) 9%, var(--card)); } .begin input[type=text] { font: inherit; flex: 1; min-width: 0; width: 100%; padding: .6rem .9rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); color: inherit; } .begin > .meta, .begin > p { text-align: center; } .begin .wide { background: none; }
.setup li { margin: 0; } .setup { display: flex; justify-content: center; gap: .5rem 1.5rem; flex-wrap: wrap; margin-block: 0 2.5rem; padding: 0; list-style: none; font-size: var(--t-s); color: var(--soft); } .setup b { font-weight: 400; } .setup .open b { font-weight: 600; color: var(--ink); } .setup .done { color: var(--ok); }
.bar-of { display: flex; gap: .5rem; } .bar-of button { align-self: stretch; } .begin form.open { display: block; } .begin form.name { display: flex; flex-direction: column; gap: .5rem; max-width: 24rem; } .begin form.name label { color: var(--soft); font-size: var(--t-s); }
.rows-of { list-style: none; margin: .9rem 0 0; padding: 0; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); max-height: 24rem; overflow-y: auto; } .rows-of li { display: flex; align-items: center; } .rows-of li + li { border-top: 1px solid var(--line); } .rows-of li > a, .rows-of li > span, .rows-of .pick, .rows-of form { flex: 1; } .rows-of li > a, .rows-of li > span, .rows-of .pick { display: flex; align-items: center; gap: .75rem; width: 100%; padding: .55rem 1rem; border: 0; border-radius: 0; background: none; color: inherit; font-weight: 400; text-align: left; text-decoration: none; } .rows-of b { font-weight: 500; } .rows-of small { margin-left: auto; color: var(--soft); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .rows-of .pick::after, .rows-of li > a::after { content: ""; flex: none; padding: .17rem; border: solid var(--wire); border-width: 1.5px 1.5px 0 0; transform: rotate(45deg); } .rows-of li > a::after { margin-left: auto; } .rows-of li > a:hover, .rows-of .pick:hover { background: var(--band); } .rows-of li.agent-row { padding: .5rem .5rem .5rem 1rem; } .rows-of li.agent-row b { flex: 1; } .rows-of li.agent-row form { flex: none; }
.crumbs { display: flex; flex-wrap: wrap; gap: .4rem; margin: 1.25rem 0 -.4rem; color: var(--soft); font-size: var(--t-s); } .crumbs a { color: inherit; }
.composer { border: 1px solid var(--line); border-radius: 1rem; background: var(--card); box-shadow: 0 1px 2px rgb(0 0 0 / .04), 0 6px 20px rgb(0 0 0 / .05); } .composer:focus-within { border-color: var(--wire); } .composer textarea { display: block; width: 100%; min-height: 7.5rem; field-sizing: content; max-height: 45vh; padding: 1rem 1.1rem .5rem; border: 0; background: none; outline: none; resize: none; } .composer div { display: flex; align-items: center; justify-content: space-between; gap: .75rem; padding: .5rem .6rem .6rem .8rem; } .composer .chip { max-width: 60%; text-decoration: none; font-size: var(--t-s); background: none; } .composer button { padding: .35rem 1rem; border-radius: 1rem; }
.goal { gap: .5rem; max-width: 40rem; } .goal .tick, .goal .options { margin: 0; padding: 0 1.1rem; font-size: var(--t-s); } .ask .tick { flex-direction: row; align-items: center; gap: .55rem; } .tick input { flex: none; } .tick small { color: var(--soft); } .options > summary { color: var(--soft); } .options > label { margin: .7rem 0; } .options label > small { color: var(--soft); } .goal textarea.lines { min-height: 3.2rem; font: 13px/1.5 ui-monospace, monospace; } .goal:not(:has([name=market]:checked)) .posts { display: none; } .unseen { position: absolute; width: 1px; height: 1px; padding: 0; overflow: hidden; clip-path: inset(50%); border: 0; min-height: 0; }
.in-short { display: flow-root; margin: .6rem 0 1rem; padding: .1rem 0 .1rem .9rem; border-left: 3px solid var(--ink); } .in-short b { display: block; font-size: .8rem; } .in-short small { color: var(--soft); }
select { appearance: none; padding: .45rem 2rem .45rem .75rem; border: 1px solid var(--line); border-radius: var(--r-s); background-color: var(--card); color: inherit; } .staff select, select { background-image: linear-gradient(45deg, transparent 50%, var(--soft) 50%), linear-gradient(135deg, var(--soft) 50%, transparent 50%); background-position: right 1.15rem center, right .85rem center; background-size: .3rem .3rem; background-repeat: no-repeat; }
.how textarea { display: block; width: 100%; padding: .6rem .75rem; border: 1px solid var(--line); border-radius: var(--r-s); background: var(--card); color: inherit; resize: vertical; }
input[type=datetime-local] { padding: .45rem .75rem; border: 1px solid var(--line); border-radius: var(--r-s); background: var(--card); color: inherit; } p.meta a { display: inline; padding: 0; }
.nets { margin-top: 1.25rem; } .tasks.nets > li > details > summary { grid-template-columns: 1.1rem minmax(0, 1fr) auto .6rem; } .tasks.nets > li > details > summary small { grid-column: 3; } .tasks.nets > li > details > summary::after { grid-column: 4; justify-self: end; width: 0; } .nets .task > :first-child { margin-top: .25rem; } .nets .task > :last-child { margin-bottom: 0; }
.staff label { display: block; margin: .9rem 0 0; } .staff label small { display: block; color: var(--soft); } .staff label > b { display: block; } .staff label > b::first-letter { text-transform: uppercase; } .staff select { display: block; width: 100%; margin: .35rem 0; padding: .55rem 2rem .55rem .75rem; border: 1px solid var(--line); border-radius: var(--r-m); background-color: var(--card); color: var(--ink); font: inherit; } .staff .only { margin: .35rem 0; }
.mid > .ask button.talks { border-color: var(--line); background: none; color: inherit; font-weight: normal; } .mid > .ask button.talks:not([hidden]) ~ button { margin-left: .5rem; } .in-short .hear { display: block; margin-top: .5rem; padding: .1rem .7rem; }
.setup .later { margin: 0; padding: 0; } .launch { margin-top: 1.25rem; } .part h3, .result h3 { color: var(--ink); } .how label.tick { flex-direction: row; display: flex; align-items: baseline; gap: .5rem; } .shot { margin: .75rem 0; } .shot img { display: block; max-width: min(100%, 26rem); max-height: 20rem; width: auto; height: auto; border: 1px solid var(--line); border-radius: 10px; } .shot figcaption { margin-top: .35rem; color: var(--soft); font-size: .85rem; } .let small { color: var(--soft); } .both { display: flex; flex-wrap: wrap; gap: .5rem; } .how input:not([type=checkbox]) { width: 100%; box-sizing: border-box; padding: .55rem .75rem; border: 1px solid var(--line); border-radius: var(--r-s); background: var(--paper); color: inherit; font: inherit; } .begin > ul.rows-of { padding: 0; margin-inline: auto; } .part { margin: 0 0 1rem; padding: 1rem 1.1rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); } .part h3 { display: flex; align-items: center; gap: .6rem; margin: 0 0 .5rem; font-size: 1rem; } .part h3 small { margin-left: auto; color: var(--soft); font-weight: 400; } .part > :last-child, .part > details:last-child > summary:only-child { margin-bottom: 0; } .part h4 { margin: .75rem 0 .35rem; font-size: 1rem; } .part details h4 { font-size: var(--t-s); color: var(--soft); } .part p, .part li { overflow-wrap: anywhere; } .part ul:not(.rows-of, .tasks) { margin: .25rem 0 .75rem; padding-left: 1.1rem; } .part ul:has(> li > div) { list-style: none; padding: 0; } .part li:has(> div) { display: flex; gap: .6rem; align-items: baseline; } .part li div small { display: block; color: var(--soft); } .how { display: flex; flex-direction: column; gap: .75rem; margin: .5rem 0; } .how label { display: flex; flex-direction: column; gap: .3rem; font-weight: 500; } .how label small { color: var(--soft); font-weight: 400; } .how button { align-self: flex-start; } h3.or { margin: 2.25rem auto .75rem; font-size: 1rem; } a.go { display: inline-block; padding: .5rem 1rem; border-radius: var(--r-s); background: var(--ink); color: var(--paper); text-decoration: none; } .result { margin: 0 0 1.5rem; padding: 1rem 1.1rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); } .result h3 { margin: 0 0 .5rem; font-size: 1.1rem; } .result ul { list-style: none; margin: 0 0 .75rem; padding: 0; } .result li { display: flex; gap: .6rem; align-items: baseline; padding: .5rem 0; border-top: 1px solid var(--line); } .result li > div { flex: 1; min-width: 0; overflow-wrap: anywhere; } .result li div small { display: block; color: var(--soft); } .result p { margin: .35rem 0; overflow-wrap: anywhere; } .result form { margin-top: .75rem; } .way-of { display: flex; list-style: none; margin: 1.1rem 0 1.75rem; padding: 0; font-size: var(--t-s); color: var(--soft); } .way-of li { flex: 1; position: relative; padding-top: 1.1rem; } .way-of li:last-child { flex: none; } .way-of li::before { content: ""; position: absolute; z-index: 1; left: 0; top: 0; box-sizing: border-box; width: .625rem; height: .625rem; border-radius: 50%; background: var(--paper); border: 1.5px solid var(--wire); } .way-of li:not(:last-child)::after { content: ""; position: absolute; left: .875rem; right: .25rem; top: .28rem; height: 1.5px; background: var(--line); } .way-of li.past::before { background: var(--ok); border-color: var(--ok); } .way-of li.past::after { background: var(--ok); } .way-of li.now::before { background: var(--tint); border-color: var(--tint); box-shadow: 0 0 0 3px color-mix(in srgb, var(--tint) 14%, transparent); } .way-of li.busy::before { animation: beat 1.2s ease-in-out infinite; } .way-of strong { font-weight: 500; } .at-it { margin: 0 0 1.25rem; padding: .8rem 1rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--band); } .at-it p { margin: 0; } .at-it p + p { margin: .2rem 0 0; } .at-it .step { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: .875rem; } .at-it p.files { margin-top: .5rem; font-size: .875rem; } .at-it details { margin-top: .5rem; } .at-it pre { margin: .4rem 0 0; max-height: 20rem; } .way-of li.now strong { color: var(--ink); font-weight: 600; } .way-of small { display: block; font-size: var(--t-s); }
.tasks { list-style: none; margin: 0 0 1rem; padding: 0; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); overflow: hidden; } .tasks > li + li { border-top: 1px solid var(--line); } .tasks > li > a, .tasks > li > details > summary { display: grid; grid-template-columns: 1.1rem minmax(0, 1fr) auto; align-items: baseline; gap: 0 .6rem; padding: .65rem 1rem; color: inherit; text-decoration: none; } .tasks > li > a:hover, .tasks > li > details > summary:hover { background: var(--band); } .tasks > li > details > summary { list-style: none; } .tasks > li > details > summary::-webkit-details-marker { display: none; } .tasks details { margin: 0; } .tasks .dot { align-self: center; margin: 0; } .tasks .no { color: var(--soft); font-variant-numeric: tabular-nums; } .tasks b { font-weight: 500; } .tasks small { color: var(--soft); } .tasks > li > details > summary small, .tasks small.held { grid-column: 2; } .tasks > li > details > summary::after { content: ""; grid-column: 3; grid-row: 1; align-self: center; padding: .17rem; border: solid var(--wire); border-width: 0 1.5px 1.5px 0; transform: rotate(45deg); } .tasks .task { padding: 0 1rem 1rem 2.7rem; } .tasks > li.on > a { background: var(--band); } .tasks > li.over { color: var(--soft); }
.task h4 { margin: .9rem 0 .15rem; font-size: var(--t-s); font-weight: 500; color: var(--soft); } .task p { margin: 0; white-space: pre-wrap; } .task ul { margin: 0; padding-left: 1.1rem; } .task code { padding: 0 .25rem; border-radius: .25rem; background: var(--band); font-size: var(--t-s); }
.choose { display: flex; flex-wrap: wrap; align-items: flex-start; gap: .5rem; margin: 0 0 1.25rem; } .choose details { margin: 0; } .choose details[open] { flex: 1 0 100%; } .choose summary, .way summary { padding: .45rem 1rem; min-height: 2.25rem; border-radius: var(--r-s); border: 1px solid var(--line); list-style: none; width: fit-content; } .choose button, .choose summary, .way button, .way summary { line-height: 1.5; font-size: var(--t-m); } .choose summary::-webkit-details-marker, .way summary::-webkit-details-marker { display: none; } .choose .ask textarea, .way .ask textarea { min-height: 5rem; } .choose details[open] > summary, .way details[open] > summary { margin-bottom: .6rem; background: var(--pill); }
.to-select { float: right; display: flex; align-items: center; gap: .5rem; margin: -.5rem -.5rem 0 .5rem; padding: .5rem; cursor: pointer; } .to-select input { width: 1.2rem; height: 1.2rem; margin: 0; accent-color: var(--ink); } .wanted:has(.to-select input:checked) { border-color: var(--ink); } .selection { position: sticky; bottom: 0; display: flex; flex-wrap: wrap; gap: .5rem; padding: .75rem 0; background: var(--paper); } .selection button:disabled { background: var(--pill); border-color: var(--line); color: var(--soft); cursor: default; } .came .outcomes { margin: .5rem 0 0; padding: 0; list-style: none; } .came .outcomes li { padding: .4rem 0; border-top: 1px solid var(--line); }
.search { display: flex; flex-wrap: wrap; gap: .5rem; margin: .75rem 0; } .search input[type=text] { flex: 1 1 14rem; min-width: 0; padding: .45rem .75rem; border: 1px solid var(--line); border-radius: var(--r-s); background: var(--card); color: inherit; } .found { list-style: none; margin: 1rem 0; padding: 0; } .found li { padding: .6rem 0; border-top: 1px solid var(--line); overflow-wrap: anywhere; } .found li > a { color: inherit; text-decoration: none; font-weight: 500; } .found li > a:hover, .found li > a:focus-visible { text-decoration: underline; } .found p { margin: 0 0 .2rem; } .found small { color: var(--soft); } .found li > small { display: block; } mark { background: var(--pill); color: inherit; font-weight: 600; border-radius: .2rem; }
.need p { margin: .1rem 0; font-size: var(--t-s); } .need code, .begin code { overflow-wrap: anywhere; } .scroll { overflow-x: auto; }
.wanted, .came { max-width: 46rem; margin: 0 0 1rem; padding: 1rem 1.2rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--card); overflow-wrap: anywhere; } .more > details { margin-left: 1rem; } .more > summary { color: var(--soft); } .wanted p, .came p { margin: .3rem 0; } .wanted h3 { margin: .7rem 0 .3rem; } .closely { padding: .5rem .75rem; border-radius: var(--r-s); background: color-mix(in srgb, var(--gold) 22%, var(--card)); overflow-wrap: anywhere; }
.suggested { max-width: 46rem; margin: .6rem 0; overflow-wrap: anywhere; } .suggested.none { font-size: var(--t-s); color: var(--soft); } .suggested p { margin: .2rem 0; } .rests { margin: .5rem 0; } .rests summary b { background: color-mix(in srgb, var(--gold) 22%, var(--card)); border-radius: .3rem; padding: 0 .3rem; } .rests h4 { margin: .6rem 0 .1rem; font-size: var(--t-s); color: var(--soft); } .rests ul { margin: 0; padding-left: 1.1rem; }
.way:has(details[open]) { flex: 1 0 100%; } .ways { display: flex; flex-wrap: wrap; gap: .5rem; align-items: flex-start; margin: 1rem 0 .4rem; } .way { max-width: 100%; } .way > a { display: block; padding: .45rem .2rem; } .way details { margin: 0; } .way .later { margin: 0; } .way.typed-in { flex: 1 0 100%; } .way.typed-in b { font-size: var(--t-s); font-weight: 500; color: var(--soft); } .way.typed-in code { display: block; font-size: var(--t-s); margin-top: .25rem; padding: .6rem .8rem; border-radius: var(--r-s); background: var(--band); user-select: all; } .then { margin: 0 0 1rem; font-size: var(--t-s); color: var(--soft); }
.press { display: flex; flex-direction: column; align-items: flex-start; gap: .1rem; margin-right: 1.5rem; } .press details { margin: 0; font-size: var(--t-s); }
.work .ways:not(.wanted .ways, .hand .ways) { position: sticky; bottom: 0; z-index: 1; padding: .6rem 0; background: var(--paper); box-shadow: 0 -.75rem .75rem var(--paper); }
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
.typed { order: -1; flex: 1 1 100%; max-height: 40vh; overflow: auto; } .mid > .ask .typed button { display: flex; gap: .5rem; width: 100%; margin: 0; padding: .35rem .5rem; border: 0; background: none; color: inherit; font-weight: normal; text-align: left; } .mid > .ask .typed button { border-radius: var(--r-s); } .mid > .ask .typed button:hover, .mid > .ask .typed button:focus { background: var(--band); } .mid > .ask .typed button.on { background: var(--pill); } .typed span { margin-left: auto; color: var(--soft); } .typed[hidden], .mid > .ask .typed button[hidden] { display: none; }
.told { width: 100%; max-width: 47rem; margin: 0 auto; padding: 1.5rem; } .starts::first-letter { text-transform: uppercase; } .copies { margin-top: .4rem; } .told pre { white-space: pre-wrap; overflow-wrap: anywhere; }
.ask button.leave { border: 0; background: none; padding: 0; color: var(--tint); font-weight: normal; text-decoration: underline; }
html:has(> body.talk) { height: 100%; } body.talk { display: flex; flex-direction: column; height: 100%; background: var(--paper); } .talk .top { flex: none; box-sizing: border-box; min-height: 3.6rem; max-height: 70%; overflow: hidden auto; padding: .8rem max(1rem, calc((100% - 46.5rem) / 2)); border-bottom: 1px solid var(--line); background: var(--paper); overflow-wrap: anywhere; } .talk .top p { margin: .3rem 0; } .talk .top details { float: right; margin: 0; color: var(--soft); } .turns { flex: 1; min-height: 0; display: flex; flex-direction: column-reverse; overflow: hidden auto; padding: 1rem max(1rem, calc((100% - 46.5rem) / 2)); } .turn { flex: none; } .turn:first-child { margin-bottom: auto; padding-bottom: 1.5rem; } .turn > .meta:has(> .dot.busy) { height: 1.25rem; margin: 0 0 .25rem; } .turn:first-child:has(> .meta:last-child > .dot.busy) { padding-bottom: 0; } .turns p { overflow-wrap: anywhere; }
.mine, .theirs { overflow-wrap: anywhere; } .mine { white-space: pre-wrap; } .theirs { max-width: 40rem; line-height: 1.55; } .theirs > :first-child { margin-top: 0; } .theirs p { margin: .7rem 0; } .theirs h3 { margin: 1.2rem 0 .4rem; font-size: var(--t-m); } .theirs ul, .theirs ol { margin: .6rem 0; padding-left: 1.4rem; } .theirs li { margin: .25rem 0; } .theirs li > ul, .theirs li > ol { margin: .25rem 0; }
.theirs pre { white-space: pre-wrap; padding: .7rem .9rem; border-radius: var(--r-s); background: var(--pill); } .theirs table { margin: .6rem 0; } .theirs th { text-align: left; font-weight: 500; color: var(--soft); } .theirs th, .theirs td { padding: .35rem .7rem .35rem 0; vertical-align: top; } .theirs code { line-height: 1; } .theirs hr { border: 0; border-top: 1px solid var(--line); } .mine { width: fit-content; max-width: 85%; margin: .8rem 0 .8rem auto; padding: .6rem .9rem; border-radius: 1rem; background: var(--pill); }
.proposal { margin: .8rem 0; padding: .8rem 1rem; border: 1px solid var(--line); border-radius: var(--r-m); overflow-wrap: anywhere; } .proposal p { margin: .3rem 0; } .proposal .task { white-space: pre-wrap; }
.proposal textarea { display: block; box-sizing: border-box; width: 100%; margin: .4rem 0; padding: .6rem .8rem; border: 1px solid var(--line); border-radius: var(--r-s); background: var(--card); color: var(--ink); resize: vertical; field-sizing: content; } .proposal .choices { display: flex; flex-wrap: wrap; gap: .5rem; }
.project { margin-top: 1rem; } .wide > a.chip + a.chip { margin-left: .5rem; } .project > section, .cards > * { min-width: 0; } .project > section { overflow-x: auto; }
@media (min-width: 1100px) { .project { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 2.5rem; align-items: start; } }
@media (min-width: 1100px) { .work article:has(> .cards) { max-width: 96rem; } .cards { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 1.25rem; align-items: start; } }
@media (max-width: 1099px) { header form { margin-left: auto; } header .hood { order: 1; flex: 0 0 100%; margin: 0; } main { grid-template-columns: minmax(14rem, 30%) minmax(0, 1fr); }
  .desk.three { grid-template-columns: 264px minmax(0, 1fr); grid-template-rows: minmax(0, 3fr) minmax(0, 2fr); } .desk.three .side { grid-row: 1 / -1; } .desk aside { grid-column: 2; border-left: 0; border-top: 1px solid var(--line); }
  .desk.three:has(> aside.shut) { grid-template-columns: 264px minmax(0, 1fr); grid-template-rows: minmax(0, 1fr) auto; } .desk aside.shut { padding: .75rem 1.25rem; } .desk aside.shut h3 { margin: 0; } aside.shut h3 span { display: inline; } }
@media (max-width: 720px) { header { flex-wrap: wrap; gap: .25rem; padding: .5rem .75rem; } header button { padding: .3rem .6rem; } header form { margin-left: auto; } main { grid-template-columns: minmax(0, 1fr); height: auto; min-height: 0; } nav { border-right: 0; border-bottom: 1px solid var(--line); }
  .drawn { display: none; } .agents.listed { display: grid; } article { padding: 1rem; } .agents { grid-template-columns: minmax(0, 1fr); } p { overflow-wrap: anywhere; }
  table, tbody { display: block; } tr { display: flex; flex-wrap: wrap; border-top: 1px solid var(--line); } td { min-width: 0; max-width: 100%; border-top: 0; } .ties td, .ties td:last-child { width: 100%; } .ties th { padding-right: .75rem; }
  a, summary, button, select, input[type=text], input[type=datetime-local], .judge label { min-height: 2.5rem; } a, summary { padding: .55rem 0; } header a.tab, .hood a.tab, .foot a.tab { padding: .55rem .6rem; } a.yours { top: .4rem; padding: .55rem .8rem; } a.go { padding: .55rem 1rem; }
  .ask textarea, .judge input[type=text], input[type=datetime-local] { width: 100%; min-width: 0; max-width: 100%; } .ask, .judge { max-width: 100%; } .judge .why { flex: 1 1 100%; flex-direction: column; align-items: stretch; } .ties tr:has(th) { display: none; } }
@media (max-width: 699px) { .work .ways:not(.wanted .ways, .hand .ways) { position: static; box-shadow: none; } .mid:has(> .fresh) > .ask { width: auto; margin: 0 1rem; border-width: 1px; border-radius: 1rem; } body.home { height: auto; min-height: 100vh; } .desk, .desk.three { display: flex; flex-direction: column; } .mid { flex: 1; } .mid iframe { min-height: 16rem; } .mid > .ask { position: sticky; bottom: 0; width: 100%; max-width: none; margin: 0; border-width: 1px 0 0; border-radius: 0; box-shadow: none; } .begin { padding-top: 2rem; } .way-of { gap: 0; } .work article { padding: 1.25rem 1rem; } .mid > .ask textarea { min-height: 1.6rem; font-size: 1rem; } .desk aside { border-top: 1px solid var(--line); }
  .side { flex-flow: row wrap; align-items: center; border-right: 0; border-bottom: 1px solid var(--line); } .side header { flex: 1 1 auto; min-width: 0; padding: .5rem .75rem; } .foot { flex: 0 0 auto; margin-left: auto; padding: .5rem .75rem .5rem 0; border: 0; } .foot { max-width: 100%; box-sizing: border-box; } .settings .switch { flex-wrap: wrap; } .side nav, .side > label { flex: 0 0 100%; box-sizing: border-box; order: 1; } .side nav { display: none; } .side > input { display: block; position: absolute; opacity: 0; } .side > label { display: flex; align-items: center; min-height: 2.5rem; padding: 0 1.25rem; font-weight: 600; cursor: pointer; } .side > label::after { content: ""; padding: .17rem; margin-left: auto; border: solid var(--soft); border-width: 0 1.5px 1.5px 0; transform: rotate(45deg); }
  .side > input:checked ~ nav { display: block; } .side > input:focus-visible + label { outline: 2px solid var(--tint); outline-offset: -2px; } }
button:active, summary:active { opacity: .5; } a:not(nav a):not(.strip a):not(.tab):not(.chip):not(:has(button:active)):active { opacity: .5; }
a, button, summary { transition: opacity 0s .4s, box-shadow 0s .4s, transform .16s cubic-bezier(.23, 1, .32, 1); } a:active, button:active, summary:active { transition-delay: 0s; } nav a:active, .strip a:active, a.tab:active, a.chip:active { box-shadow: inset 0 0 0 99rem rgb(128 128 128 / .3); }
@media (hover: hover) and (pointer: fine) { nav a:not(.on):hover, .strip a:not(.on):hover, a.tab:not(.on, .due):hover, a.chip:hover, a.fold:hover, button:not(.go, .yes, .ask button):hover { background: color-mix(in srgb, currentColor 7%, transparent); } }
 .side > label:active { opacity: .5; } a.agent:active { border-color: var(--tint); background: var(--pill); } a.box:not(:has(button:active)):active .card { stroke: var(--tint); stroke-width: 3; }
@media (prefers-reduced-motion: no-preference) { button:active { transform: scale(.97); } }
@media (prefers-reduced-motion: reduce) { .dot.busy, .way-of li.busy::before { animation: none; } }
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


shortly = service.nyx.shortly


def cut(text, most, words=e):
    """A title or an address in a line of its own: a longer one ends behind a word in an ellipsis and has the whole in its title attribute. In a cell
    of a table `words` is `loose` or `tabled`; anywhere else the style wraps a long run by itself, and the words stay in one piece."""
    return words(text) if len(text) <= most else f'<span title="{e(text)}">{words(shortly(text, most))}</span>'


def heading(text):
    """A title over what it is of: a long one ends after a whole word, and has the rest in its title attribute."""
    return coded(text) if len(text) <= HEADING else f'<span title="{e(text)}">{coded(shortly(text, HEADING)[:-1].rstrip(" ,;:.("))}…</span>'


def button(action, token, label, css="", spoken="", **fields):
    """A form of one button. `spoken` is what a screen reader says for it, where its visible word alone doesn't tell."""
    hidden = "".join(f'<input type="hidden" name="{e(name)}" value="{e(str(value))}">' for name, value in {"token": token, **fields}.items())
    aria = f' aria-label="{e(spoken)}"' if spoken else ""
    return f'<form method="post" action="/{action}">{hidden}<button class="{css}"{aria}>{e(label)}</button></form>'


def title_of(item):
    """An item's title as the page shows it: without the name of its job, which stands before a change's at the code host."""
    return service.title(item).removeprefix(f'{item.get("job")}: ')


def entitled(home, item, open_=None):
    """An item's title in a list: an answer to somebody is told by whom it answers, since many answers can have the same words."""
    import hearing   # here, not at the top: it reads the modules this one does
    who = hearing.whom(home, item, open_)
    return f"Reply to {who}" if who else title_of(item)


def called(item):
    """What a screen reader is told a button is about."""
    return shortly(title_of(item), 80) or item["kind"]


STANDS = {"working": "busy", "idle": "idle", "not yet run": "idle", "skipped": "skip", "resting": "skip"}   # how a job stands, as a dot; any other word is of what broke
LATELY = ("idle", "skipped", "broke off")   # the states that are of the last run, so that what the ledger says of it tells more
CAME = {"worked": ("fine", "did its work"), "skipped": ("skip", "was skipped"), "failed": ("wrong", "broke off"), "": ("skip", "was skipped or broke off: which is not known")}   # how a run came out, as a dot and in words


def why_not(words):
    """Why a job makes nothing now: a limit of the month that is used up in the one sentence every view has for it, anything else as it was said."""
    return service.resting(words) or words


def coded(text, words=e):
    """Words with what stands between a pair of backticks on one line as code. Every part goes through `words`, which escapes it."""
    return "".join(f"<code>{words(part)}</code>" if at % 2 else words(part) for at, part in enumerate(re.split(r"`([^`\n]+)`", text)))


def tabled(text):
    """The same for a cell of a table."""
    return coded(text, loose)


ITEM = re.compile(r"(\s*)([-*+]|\d{1,3}[.)])\s+(.*)")   # one entry of a list
FENCED = re.compile(r"\s*```[\w+.#-]*\s*")   # the line around code, with the name of its language at most
RULE = re.compile(r"\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*")   # the line under a table's heads


def written(text, link=lambda words: None):
    """An answer as it is meant to be read: the marks a model writes its headings, lists, tables, code and weight with, drawn as those. Every word is escaped first
    and none is left out; what looks like none of these stands as it was written, an address and a picture among it, since a stranger's words may be in it. `link`
    is handed what stands between backticks and answers with an address of this page for it, or None."""
    def inline(words):
        def code(found):
            where = link(html.unescape(found[1]))
            return f'<a href="{e(where)}" target="_top"><code>{found[1]}</code></a>' if where else f"<code>{found[1]}</code>"
        parts = re.split(r"(`[^`\n]+`)", e(words))
        plain = lambda one: re.sub(r"(?<![\w*])\*(?=[^\s*])([^*\n]*[^\s*])\*(?![\w*])", r"<em>\1</em>", re.sub(r"\*\*(?=\S)([^\n]*?\S)\*\*", r"<b>\1</b>", one))
        drawn = plain("\0".join(parts[::2])).split("\0")   # weight can stand around code, and never within it
        return "".join(one + (re.sub(r"`([^`\n]+)`", code, parts[2 * at + 1]) if 2 * at + 1 < len(parts) else "") for at, one in enumerate(drawn))
    cells = lambda line: [one.strip().replace("\\|", "|") for one in re.split(r"(?<!\\)\|", line.strip().removeprefix("|").removesuffix("|"))]
    lines, out, at = text.replace("\0", "").split("\n"), [], 0
    starts = lambda line, after: not line.strip() or FENCED.fullmatch(line) or re.match(r"#{1,6}\s", line) or ITEM.fullmatch(line) or "|" in line and RULE.fullmatch(after)
    while at < len(lines):
        line, after = lines[at], lines[at + 1] if at + 1 < len(lines) else ""
        at += 1
        if not line.strip():
            continue
        if FENCED.fullmatch(line):
            end = next((one for one in range(at, len(lines)) if lines[one].strip() == "```"), len(lines))   # one that is still being written has no end yet
            out.append(f"<pre>{e(chr(10).join(lines[at:end]))}</pre>")
            at = end + 1
        elif found := re.match(r"#{1,6}\s+(.*)", line):
            out.append(f"<h3>{inline(found[1])}</h3>")
        elif re.fullmatch(r"\s*([-*_])(\s*\1){2,}\s*", line):
            out.append("<hr>")
        elif "|" in line and "|" in after and RULE.fullmatch(after):
            rows, wide, at = [], len(cells(line)), at + 1
            while at < len(lines) and "|" in lines[at]:
                rows.append(cells(lines[at]))
                at += 1
            wide = max([wide, *map(len, rows)])   # no cell is left out
            row = lambda one, kind: "<tr>" + "".join(f"<{kind}>{inline(cell)}</{kind}>" for cell in one + [""] * (wide - len(one))) + "</tr>"
            out.append(f'<div class="scroll"><table><thead>{row(cells(line), "th")}</thead><tbody>{"".join(row(one, "td") for one in rows)}</tbody></table></div>')
        elif ITEM.fullmatch(line):
            entries, at = [], at - 1
            while at < len(lines) and lines[at].strip():
                if found := ITEM.fullmatch(lines[at]):
                    entries.append([len(found[1].expandtabs(4)), found[2], [found[3]]])
                elif lines[at][:1].isspace() and not FENCED.fullmatch(lines[at]):   # the entry goes on
                    entries[-1][2].append(lines[at].strip())
                else:
                    break
                at += 1
                if at + 1 < len(lines) and not lines[at].strip() and ITEM.fullmatch(lines[at + 1]) and ITEM.fullmatch(lines[at + 1])[2][-1] == entries[-1][1][-1]:   # entries can stand apart
                    at += 1
            def listed(entries):
                kind, first, made = ("ol", entries[0][1][:-1], "") if entries[0][1][0].isdigit() else ("ul", "", "")
                while entries:
                    under = next((n for n, one in enumerate(entries[1:], 1) if one[0] <= entries[0][0] + 1), len(entries))
                    made += f"<li>{'<br>'.join(map(inline, entries[0][2]))}{listed(entries[1:under]) if under > 1 else ''}</li>"
                    entries = entries[under:]
                return f"<{kind}{f' start={int(first)}' if first and int(first) != 1 else ''}>{made}</{kind}>"
            out.append(listed(entries))
        else:
            words = [line]
            while at < len(lines) and not starts(lines[at], lines[at + 1] if at + 1 < len(lines) else ""):
                words.append(lines[at])
                at += 1
            out.append(f"<p>{'<br>'.join(map(inline, words))}</p>")
    return "".join(out)


def marks_closed(text):
    """Words that are still being said, with the marks closed that were begun on their last line: so weight and code are drawn as such from their first letter."""
    line = text.rpartition("\n")[2]
    if line.count("`") % 2:
        return text + "`" if not line.endswith("`") else text[:-1]
    whole = line.rstrip("*")
    text, heavy = text[:len(text) - len(line) + len(whole)], whole.count("**") % 2
    light = len(re.findall(r"\*(?!\s)|(?<=\S)\*", whole.replace("**", ""))) % 2   # one with a space on both sides begins nothing
    if not whole.strip() or not (heavy or light):   # what stands at the end begins something, of which there is no word yet
        return text
    return text.rstrip() + ("*" if light else "") + ("**" if heavy else "")


def there(place):
    """The words for going to the code host, which name it."""
    return f"Open on {service.host_of(place)}"


OUT = ' target="_blank" rel="noreferrer noopener"'   # on every link that leads out of Nyx: it opens beside the page, never in its place. Nyx's own window hands it to the default browser


def out_key(token, address):
    """What shows that Nyx itself drew this link: without it no address is opened."""
    return hmac.new(token.encode(), address.encode(), hashlib.sha256).hexdigest()[:32]


def handed_out(body, token):
    """The page for a window that would open a link in a browser of its own, where the owner is signed in to nothing: each link that leads out asks Nyx, which has the default browser open it, and the page stays as it is."""
    def way(found):
        address = html.unescape(found[1])
        return f'href="{e("/out?" + urllib.parse.urlencode({"to": address, "key": out_key(token, address)}))}"'
    return re.sub('href="([^"]*)"' + re.escape(OUT), way, body)


def careful(one):
    """Nyx's own warnings about an item, which are never folded away."""
    return "".join(f'<p class="{"meta" if line == suggest.SPEAKS else "closely"}">Nyx notes: {coded(line)}</p>' for line in one["careful"]) if one else ""


BRIEF = 600   # characters of a post that is read as fast as what would be said of it


def in_short(one):
    """The whole matter in a few words, above all else that is said of an item: an engine's words, and marked as its."""
    return f'<p class="in-short" data-says="{e(one["short"])}"><b>In short</b> {coded(one["short"])} <small>{e(spoken_of([one["engine"]]))}</small></p>' if one and one.get("short") else ""


def suggested(one, quiet=False):
    """What suggest.of says of an item: the suggestion in one line and, folded, its reason and the rest of it; or why there is none. "" for None. Nyx's own sentences are of `careful`. `quiet`, for a post, says nothing where no engine was asked: whoever reads the words can judge them."""
    if one is None or one.get("missing") == suggest.NEXT or quiet and one["came"] == suggest.NOT_ASKED:   # it comes by itself: nothing to tell yet
        return ""
    if one["came"] == suggest.SUGGESTED:
        why, label = suggest.says(one["why"]), "merge it" if " merge --no-edit " in one["does"] else one["label"] if one["label"] != service.THERE else "open it again" if one["then"] == service.REOPENED else "merge it"
        said = (f'<p><b>{e("Suggested: " + label)}</b> <small>by {e(spoken_of([one["engine"]]))}</small></p>'
                f'<details><summary>Why, and when this would be wrong</summary><p>Its reason: {coded(why)}</p><p>Wrong if, it says: {coded(suggest.says(one["wrong_if"]))}</p><p>{e("Then: " + one["then"])}</p><p class="meta">{e(one["measured"])}</p></details>')
    else:
        begins = f"{spoken_of([one['engine']])} can't tell; it lacks: " if one["came"] == suggest.UNTOLD else "No suggestion: "
        said = f'<p>{coded(begins + (suggest.says(one["missing"]) if one["came"] == suggest.UNTOLD else one["missing"]))}</p>'
    return (f'<div class="suggested{"" if one["came"] == suggest.SUGGESTED else " none"}">{said}' + (f'<p class="meta">{e("It was shown only a part of: " + one["cut"])}</p>' if one["cut"] else "") + "</div>")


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
        if label in (service.APPROVE, service.NOW, service.HAND_ON):
            form = button("approve", token, label, css, spoken, id=item["id"], fingerprint=item["fingerprint"])
        elif label == service.MERGE:
            form = button("merge", token, label, css, spoken, id=item["id"], fingerprint=item["fingerprint"])
        elif label == service.MERGE_WITHOUT:
            form = button("merge", token, label, css, spoken, id=item["id"], fingerprint=item["fingerprint"], without=need["without"])
        elif label == service.LATER:
            hidden = "".join(f'<input type="hidden" name="{name}" value="{e(value)}">' for name, value in (("token", token), ("id", item["id"]), ("fingerprint", item["fingerprint"]), ("timed", "yes")))
            form = (f'<details><summary>{e(label)}</summary><form class="later" method="post" action="/approve">{hidden}<input type="datetime-local" name="at" required aria-label="{e("The time to send it at: " + called(item))}">'
                    f'<button aria-label="{e(spoken)}">{e(label)}</button></form></details>')
        elif label == service.REWORD:
            form = rewording(token, item)
        elif label == service.INSTEAD:
            form = another_way(token, item)
        elif label in (service.AGAIN, service.FIX):
            form = button("again", token, label, css, spoken, id=item["id"])
        elif label in (service.REJECT, service.LET_GO, service.WITHDRAW, service.MINE):
            form = button("reject", token, label, css, spoken, id=item["id"], **({"letting": "yes"} if label == service.LET_GO else {}))
        elif label == service.THERE:
            form = f'<a class="{css}" href="{e(need["place"])}"{OUT} aria-label="{e(there(need["place"]) + ": " + called(item))}">{e(there(need["place"]))}</a>'
        else:   # a line the owner types or writes: no button does it
            merges = " merge --no-edit " in does
            return f'<div class="way typed-in"><b>{e("To accept it, merge it: paste this into a terminal" if merges else label)}</b><code>{e(does)}</code></div>'
        return f'<div class="way" title="{e(does)}">{form}</div>'
    if not options:
        return ""
    return f'<div class="ways">{"".join(way(option, at == 0) for at, option in enumerate(options))}</div>' + (f'<p class="then">{e(options[0]["label"])}: {e(options[0]["does"])}</p>' if need["yours"] and options[0]["label"] in (service.APPROVE, service.NOW, service.AGAIN, service.MERGE) else "")


def by_hand(token, item, need):
    """The two answers to an item that is the person's to post: posted, or not and why; and to an effect that may have been
    sent or may still be there: that it is so, or not and why. Under them, the same in a terminal."""
    hidden = f'<input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="id" value="{e(item["id"])}">'
    commands = " · ".join(f'<code>{e(option["does"])}</code>' for option in need["options"])
    yes = "Posted"
    if service.doubtful(item):
        yes, no = (option["label"] for option in need["options"])
        address, kept, why, over = "" if yes == service.STAYS else "Its address, if it has one", "It is closed, and nothing is sent again.", "How you know", "It is closed with your reason, and nothing is sent again."
        if no == service.UNSENT:
            over += f" The button “{service.ASK_ANEW}”, which it then has, lets it wait for a new yes."
    if not service.doubtful(item):   # two presses: it is out, or it is not to be
        optional = lambda asks, name, most: f'<details class="more"><summary>{e(asks)}</summary><input type="text" name="{name}" maxlength="{most}" aria-label="{e(asks)}"></details>'
        return (f'<div class="answers hand"><div class="ways"><form class="press" method="post" action="/posted">{hidden}<button class="yes" aria-label="{e(yes + ": " + called(item))}">{e(yes)}</button>{optional("Add its address", "address", 2000)}</form>'
                f'<form class="press" method="post" action="/not-posted">{hidden}<button aria-label="{e("Skip it: " + called(item))}">Skip it</button>{optional("Say why", "why", 300)}</form></div>'
                f'<details class="more"><summary>In a terminal</summary><p class="meta">{commands}</p></details></div>')
    asks = f'<label class="why">{e(address)} <input type="text" name="address" maxlength="2000"></label>' if address else ""
    return (f'<div class="answers hand"><form class="judge" method="post" action="/posted">{hidden}{asks}'
            f'<button class="yes" aria-label="{e(yes + ": " + called(item))}">{e(yes)}</button></form><p class="meta">{e(kept)}</p>'
            f'<form class="judge" method="post" action="/not-posted">{hidden}'
            f'<label class="why">{e(why)} <input type="text" name="why" maxlength="300" required></label>'
            f'<button aria-label="{e(no + ": " + called(item))}">{e(no)}</button></form><p class="meta">{e(over)}</p>'
            f'<details class="more"><summary>In a terminal</summary><p class="meta">{commands}</p></details></div>')


def undoing(token, item):
    return button("undo", token, "Undo", "", f"Undo: {called(item)}", id=item["id"])


def asking_anew(token, item):
    return button("posted-again", token, service.ASK_ANEW, "", f"{service.ASK_ANEW}: {called(item)}", id=item["id"])


def judging(token, item, asks="Was this right?"):
    """The form that says whether what a job made was right, folded: it is asked of nobody, approves nothing and holds nothing up."""
    return (f'<details class="more rating"><summary>Rate this (optional)</summary><p class="meta">Your word is kept to test the agent on later. It approves nothing and holds nothing up.</p><form class="judge" method="post" action="/judge"><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="id" value="{e(item["id"])}">'
            f'<small>{e(asks)}</small>'
            '<label><input type="radio" name="verdict" value="right" required> right</label> <label><input type="radio" name="verdict" value="wrong" required> wrong</label>'
            '<label class="why">why, in a line <input type="text" name="why" maxlength="300"></label>'
            f'<button class="small" aria-label="{e("Keep this verdict: " + called(item))}">Keep this verdict</button></form></details>')


def judged(item, effect):
    """Is a verdict asked for now? Not of what Nyx itself found or said, nor of what was let go, nor of an effect whose yes or no, whose posting by hand, or of which whether it was sent, is what is asked for."""
    return item["kind"] != "report" and not service.doubtful(item) and item["job"] != service.nyx.MONITOR and not (effect and item["status"] in (run.WAITING, run.YOURS)) and item["status"] != run.LET_GO


def two_lines(item, over=""):
    """What an item that sends nothing is about: its title, unless it is `over` this already, and the first of what is said of it."""
    title, more = service.title(item), next((value for name in ("summary", "spec", "text") if isinstance(value := item["content"].get(name), str)), "")
    more = " ".join(more.split())
    return ("" if over else f"<p><b>{cut(title_of(item), 120, coded) or e(item['kind'])}</b></p>") + (f"<p>{cut(more, 160, coded)}</p>" if more and more != " ".join(title.split()) else "")


def noted(need): return f'<p class="{"meta" if need["note"] == service.SURE else "closely"}">{coded(need["note"])}</p>' if need["note"] else ""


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


def tick_key(token, seen):
    return hmac.new(token.encode(), b"tick " + json.dumps(seen, sort_keys=True).encode(), hashlib.sha256).hexdigest()


def selectable(home, token, item, apps, need=None):
    """What shows that a post or reply stood in full on a page of this start, as it would be sent: its content, where it goes, the line its output adds and the time it goes out at, as service.as_shown tells them. Only a page that draws all of that gives it
    out, in the tick beside it, and it is held against how things are when the tick comes back. (That key, what it covers); ("", None) for what is not answered with others: no post or reply, a letter, or one that a yes would not send."""
    sent = service.sending(home, item, apps) if item["status"] == run.WAITING else None
    if sent is None or sent["subject"]:
        return "", None
    need = need or (service.need(home, item, apps) if service.asks_something(home, item, apps) else {"yours": False, "options": []})
    way = next((option for option in need["options"] if option["label"] in (service.NOW, service.APPROVE)), None)
    if not need["yours"] or way is None:
        return "", None
    st = home.state()
    try:
        seen = service.as_shown(home, st, item, apps)   # what its approval does beside that follows the limits of the day, which the yes meets by itself
    finally:
        st.db.close()
    return tick_key(token, seen), seen


def tick(item, key):
    """The box that has an item answered with others, never ticked beforehand, not by what a browser kept either."""
    return f'<label class="to-select"><input type="checkbox" form="many" name="tick.{e(item["id"])}" value="{key}" autocomplete="off" aria-label="{e("Select: " + called(item))}">Select</label>' if key else ""


def ticked_bar(token):
    """The two answers to all that is ticked. The page's script names their number; there is no button that ticks all of them. Enter on a box presses a form's first
    button: that one is out of sight and, in no dialog, does nothing, so that only a press on an answer itself sends."""
    return (f'<form id="many" class="selection" method="post" action="/approve-ticked"><button formmethod="dialog" hidden></button><input type="hidden" name="token" value="{e(token)}"><button class="go" data-says="Approve selected">Approve selected</button>'
            '<button formaction="/reject-ticked" data-says="Reject selected">Reject selected</button></form>')


class Many:
    """One press that answered all that was ticked: `what` is approve or reject, `ticks` what came with it, [(id, key)], and `told` what came of each so far, in that order."""
    def __init__(self, what, ticks):
        self.what, self.ticks, self.told, self.over = what, ticks, [], threading.Event()

    def answer(self, home, token, who, ending=lambda: False):
        """Each by itself, one after the other, as a press on its own button answers it: whatever becomes of one, the others go on. Once Nyx is `ending`, no other is begun."""
        try:
            for id, key in self.ticks:
                if ending():
                    break
                self.told.append(self.one(home, token, who, id, key))
        finally:
            for id, _ in self.ticks[len(self.told):]:   # what was not come to is named like the others
                item = None
                with contextlib.suppress(Exception):
                    item = service.item(home, id)
                self.told.append({"ok": False, "tone": "bad", "done": "Not reached.", "next": "Nyx was ending. It was not answered here; open it to see how it stands.", "place": "", "id": id, "name": item and (title_of(item) or item["kind"]) or id[:8]})
            self.over.set()

    def done(self, home):
        """Was all of it done, and waits none of it again?"""
        return self.over.is_set() and bool(self.told) and all(one["ok"] for one in self.told) and all((service.item(home, id) or {}).get("status") != run.WAITING for id, _ in self.ticks)

    def one(self, home, token, who, id, key):
        name, ok, left = "", False, lambda why: {"tone": "bad", "done": "Left out.", "next": why, "place": ""}
        try:
            item = service.item(home, id)
            if item is None or item["id"] != id:
                return left("Nothing is known by this.") | {"ok": False, "id": "", "name": "An unknown item"}
            name = entitled(home, item) or item["kind"]
            if item["status"] != run.WAITING:
                told = left(f"It was answered already, or no longer waits: it is {item['status']}.")
            elif not hmac.compare_digest((now := selectable(home, token, item, run.applications(home)))[0].encode(), key.encode()) or not now[0]:
                told = left("It is not as it was shown: its words, its account, its time or its rules changed. Look at it below.")
            else:
                result = service.approve(home, id, item["fingerprint"], who, shown=now[1]) if self.what == "approve" else service.reject(home, id, who, shown=now[1])   # compared once more there, where nothing else can change it
                told = service.came(home, self.what, id, f"{result['result']}: {result['reason']}")
                ok = told["tone"] != "bad" and result["result"] in ((run.DONE, run.HELD, run.WAITING, run.YOURS) if self.what == "approve" else (run.REJECTED,))
        except state.Busy:
            told = left("The record is in use on this computer. Try again in a moment.")
        except service.ledger.Broken as error:
            told = left(f"Refused: {error}.")
        except Exception as error:   # said where the owner looks, and the others go on
            told = {"tone": "bad", "done": "It is not known what came of it.", "next": f"It ended on {type(error).__name__}. Open it to see how it stands.", "place": ""}
        return {name: told[name] for name in ("tone", "done", "next", "place")} | {"ok": ok, "id": id, "name": name or id[:8]}


def outcomes(many):
    """What came of each that was ticked, what was not done first. `many` is the press, or "gone" where it is not kept any more, as after a new start of Nyx."""
    if many == "gone":
        return '<div class="came soon" role="status"><p><b>What came of that press is no longer kept.</b></p><p>Each was answered, or still waits: what waits stands below.</p></div>'
    told, all_ = list(many.told), len(many.ticks)
    if not all_:
        return '<div class="came bad" role="status"><p><b>Nothing was selected.</b></p><p>Nothing was changed.</p></div>'
    under, missed, late = not many.over.is_set(), sum(not one["ok"] for one in told), sum(one["ok"] and one["tone"] == "soon" for one in told)
    done = "approved" if many.what == "approve" else "rejected"
    head = f"{len(told)} of {all_} are answered so far." if under else f"{len(told) - missed} of {all_} {done}" + (f", {late} of them not over yet" if late else "") + (f". {missed} not: named first." if missed else ".")
    def row(one):
        link = f' <a href="{e(one["place"])}"{OUT}>See it</a>' if one["place"] else ""
        name = f'<a href="/?item={e(one["id"])}">{cut(one["name"], 80, coded)}</a>' if one["id"] else e(one["name"])
        return f'<li>{name}<br><b>{e(one["done"])}</b> {e(one["next"])}{link}</li>'
    rows = "".join(map(row, sorted(told, key=lambda one: (one["ok"], one["tone"] == "good"))))
    return f'<div class="came {"bad" if missed == all_ else "soon" if under or late or missed else "good"}" role="status"><p>{"<span class=" + chr(34) + "dot busy" + chr(34) + "></span>" if under else ""}<b>{e(head)}</b></p>{f"<ul class=outcomes>{rows}</ul>" if rows else ""}</div>'


def card(home, token, item, apps, key=""):
    """One item that is the owner's to answer: its application, its name, the question, Nyx's warnings, what is suggested and the answers. A yes is
    to the exact content, so all of that is there: an effect's words in full, under its question, anything else folded. With `key`, it has a tick to be answered with others."""
    name, about, rest = "", "", ""
    need, one, sent, call = item["need"], item.get("suggestion"), service.sending(home, item, apps), service.calling(home, item, apps)
    if item.get("hand"):
        about = posting(item["hand"])
    elif item.get("unsure"):
        about = doubted(item["unsure"])
    elif sent:
        answers_ = theirs(home, item)
        about = answers_ + (f'<p class="meta">{e(bound(sent, bool(answers_)))}</p><pre class="sent">{e(sent["words"])}</pre>{pictured(item)}' + (f'<p class="meta">{e(sent["more"])}</p>' if sent["more"] else "")
                 + (f'<p class="meta">These fields are sent too:</p>{fields(sent["rest"])}' if sent["whole"] and sent["rest"] else ""))
    elif call:
        about = fields(item["content"]) + calls(call)
    elif any(option["label"] == service.MINE for option in need["options"]):
        name, about = title_of(item), theirs(home, item)
    else:
        yes = any(option["label"] in (service.APPROVE, service.NOW, service.AGAIN) for option in need["options"])
        name = title_of(item)
        rest = ("" if one and one.get("short") else two_lines(item, name)) + (f"<details><summary>All of it</summary>{task(item['content']) if item['kind'] == 'item' else fields(item['content'])}</details>" if yes or len(name) > 120 else "")
    head = f'<h2>{cut(name, 120, coded)}</h2><p>{e(need["ask"])}</p>' if name else f'<h2>{e(need["ask"])}</h2>'
    change = f' · <a href="{e(service.linked(item["ref"]) or "/?item=" + item["id"])}"{OUT if service.linked(item["ref"]) else ""}>The change</a>' if item["kind"] == "pull-request" else ""
    return (f'<section class="wanted">{tick(item, key)}<p class="meta">{figure("window", "app", 18)}{e(item["app"])}</p>{head}{"" if sent and len(sent["words"]) <= BRIEF else in_short(one)}{careful(one)}{noted(need)}{about}{based(item)}{suggested(one, bool(sent))}{answers(token, item, need, one)}{rest}'
            f'<p><a href="/?item={e(item["id"])}" aria-label="{e("Details: " + called(item))}">Details</a>{change}</p></section>')


def queue(token, items):
    """What goes on by itself, folded: each with the one line that says why, and a small no where one is taken."""
    def row(item):
        there = "".join(f' <a href="{e(address)}"{OUT}>{e(address)}</a>' for address in item["need"]["there"])
        return f'<li><a href="/?item={e(item["id"])}">{cut(title_of(item), 80, coded) or e(item["kind"])}</a> <small>{e(item["app"])}</small><br>{e(item["need"]["ask"])}{there}{answers(token, item, item["need"])}</li>'
    return f'<details class="queue"><summary>Goes on by itself ({len(items)})</summary><ul>{"".join(row(item) for item in items)}</ul></details>' if items else ""


def needing(home, token, items, app=""):
    """What needs the owner, as cards, the most important first, and under them how often the suggestions agreed with them and what goes on by itself. With nothing to answer, what is at work now."""
    apps = run.applications(home)
    short = [(one["app"], one["id"], one["text"]) for one in service.goals_short(home, app or None)]
    keys_ = {item["id"]: key for item in items if item["need"]["yours"] and (key := selectable(home, token, item, apps, item["need"])[0])}
    keys_ = keys_ if len(keys_) > 1 else {}   # one is answered with its own buttons
    cards = "".join(card(home, token, item, apps, keys_.get(item["id"], "")) for item in items if item["need"]["yours"])
    cards += "".join(f'<p><span class="dot wrong"></span><a href="{e("/?" + urllib.parse.urlencode({"only": name, "ask": id}))}">{cut(text, 120, coded)}</a><br><small>{e(name)} · Goal not reached yet</small></p>' for name, id, text in short)
    if not cards:
        work = ", ".join(f'{one["job"]} of {one["app"]} since {moment(one["since"], short=True)}' for one in service.doing(home) if not app or one["app"] == app)
        cards = "<h2>Nothing needs you</h2>" + (f'<p class="meta">At work now: {e(work)}.</p>' if work else "")   # no job is not said to be nothing: the chief may be reading, or a goal being checked
    told = "<br>".join(e(line) for line in service.suggestion_lines(service.suggestions(home, app or None)))
    if cards.count('<section class="wanted">') + len(short) > 1:   # beside each other where the window is wide
        cards = f'<div class="cards">{cards}</div>{ticked_bar(token) if keys_ else ""}'
    return cards + (f'<p class="meta"><small>{told}</small></p>' if told else "") + queue(token, [item for item in items if not item["need"]["yours"]])


def outcome(token, told, did):
    """What came of the last answer, in a box coloured by how it went: what was done and to which item, what happens
    next, where it can be seen, a way back where there is one, and in one line whether it was right."""
    item, link = told["item"], f' <a href="{e(told["place"])}"{OUT}>See it</a>' if told["place"] else ""
    asked = item is not None and did in ("approve", "reject") and told["tone"] != "bad" and "verdict" not in item and item["status"] not in service.OPEN and judged(item, False)
    title = f' <a href="/?item={e(item["id"])}">{cut(title_of(item), 80, coded) or e(item["kind"])}</a>' if item else ""
    return (f'<div class="came {told["tone"]}" role="status"><p><b>{e(told["done"])}</b>{title}</p><p>{e(told["next"])}{link}</p>'
            f'{undoing(token, item) if told["undo"] else ""}{asking_anew(token, item) if told.get("anew") else ""}{judging(token, item) if asked else ""}</div>')


TECHNICAL = service.TECHNICAL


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
    again = under is not None and plain(under) in (plain(service.title(item)), plain(title_of(item)))
    hand, unsure = service.handing(home, item), service.doubting(home, item, apps)
    sent, change, verdict = None if hand else service.sending(home, item, apps), service.change(home, item) if under is None else None, item.get("verdict")
    need = service.need(home, item, apps) if service.asks_something(home, item, apps) else None
    call = service.calling(home, item, apps) if is_open or item["status"] == run.DRAFT else None
    if need:
        there = "".join(f' <a href="{e(address)}"{OUT}>{e(address)}</a>' for address in need["there"])
        one = suggest.of(home, item, apps, need)
        asked, _, more = need["ask"].partition(": ") if len(need["ask"]) > 90 else (need["ask"], "", "")   # a long question is its first words, and the rest below them
        mine = any(option["label"] == service.MINE for option in need["options"])
        words_first = bool(sent) and not unsure or mine
        if under is None and not (hand or unsure or sent or call) and title_of(item):   # by itself it begins with its name; an effect with its question, and its exact words are under that
            begins_ = f'<h2>{cut(title_of(item), 120, coded)}</h2><p>{e(need["ask"])}{there}</p>'
        else:
            begins_ = f'<h2>{e(asked)}{"" if mine else there}</h2>{f"<p class=meta>{there}</p>" if mine and there else ""}{f"<p>{e(more[:1].upper() + more[1:])}</p>" if more else ""}'
        head = f'{begins_}{"" if sent and len(sent["words"]) <= BRIEF else in_short(one)}{careful(one)}{noted(need)}{based(item)}{suggested(one, bool(sent))}{"" if hand or words_first else answers(token, item, need, one)}' + (f'<p><small>{e(service.OWN)}.</small></p>' if item["job"] == service.nyx.MONITOR and not service.set_aside(item) else "")
    else:
        withdraw = button("reject", token, service.WITHDRAW, "", f"Withdraw: {called(item)}", id=item["id"]) if service.can_withdraw(home, item, apps) else ""
        size = "h2" if under is None else "h3"
        heading = "" if again else f'<{size}>{cut(title_of(item), 120, coded) or e(item["kind"])}</{size}>'
        said = "" if under is not None and any(item["reason"] in f"{what} {more}" for _, what, more in told_already) else f'<p>{e(item["reason"])}</p>'
        head = f'{heading}{said}{undoing(token, item) if service.undoable(home, item, apps) else ""}{asking_anew(token, item) if service.can_ask_anew(home, item, apps) else ""}{withdraw}'
    told = "Judged " + verdict["verdict"] + " by " + verdict["who"] + (": " + verdict["why"] if verdict["why"] else "") + "." if verdict else ""
    asks = judging(token, item, told + " Say again:" if told else "Was this right?") if judged(item, sent is not None or service.effect(home, item)) else f"<p><small>{e(told)}</small></p>" if told else ""
    where = f'<p><a href="{e(item["ref"])}"{OUT}>{e(item["ref"])}</a></p>' if service.linked(item["ref"]) else ""
    seen = (f" · found {item['times']} times" if item["times"] > 1 else "") + (" · no longer found" if item["over"] else "") if "times" in item else ""
    title = f"<p><b>{cut(title_of(item), 120, coded)}</b></p>" if need and under is not None and not sent and title_of(item) and not again else ""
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
        if item["kind"] == "item" and "spec" in left and not theirs:   # a planned task: it is what is opened here
            return f"<h3>The task</h3>{task(item['content'], ())}"
        return (folded("What its engine wrote last", theirs, f"<p>{e(theirs)}</p>") if theirs else "") + (f"<h3>What Nyx measured</h3>{fields(nyxs)}" if nyxs else "") + (folded("What Nyx found" if item["job"] == service.nyx.MONITOR else "What its engine wrote", str(left), fields(left)) if left else "")
    what = pictured(item) + posting(hand) if hand else doubted(unsure) if unsure else theirs(home, item) + letter(item, sent, bool(theirs(home, item))) if sent else theirs(home, item) if item["kind"] == "item" and item["content"].keys() == {"title", "report"} and theirs(home, item) else fields(item["content"]) + calls(call) if call else title + content()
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
    first, then = (what + answers(token, item, need, None if hand else one), "") if need and (hand or words_first) else ("", what)
    asks = "" if need and mine else asks   # what somebody wrote is not right or wrong   # what is to be posted stands before the question whether it was
    shown = seeing(home, token, item["app"], item["content"].get("commit"), f"/?item={item['id']}") if item["kind"] == "pull-request" and item["status"] in service.OPEN else ""
    return (f'{head}{shown}{first}{asks}{by}{asked}{merge}{shares}{where}{then}{fold("The change", makers(item) + changed(change) if change else "")}'
            f'<details class="more"><summary>Details</summary>{fold("Technical details", technical)}{fold("How Nyx got here", f"<table>{lines}</table>" if lines else "")}'
            f'{fold("As a case for .nyx/cases/" + item["job"] + ".toml", "<pre>" + e(as_case) + "</pre>" if as_case else f"<p>No case can be made of it: {e(no_case)}.</p>" if no_case else "")}</details>')


def bound(sent, told=False):
    """Where an effect goes, what it answers and its subject, in one line; what it answers is left out where it is `told` beside it."""
    return " · ".join(part for part in (f'to {sent["to"]}', f'an answer to {sent["reply_to"]}' if sent["reply_to"] and not told else "", f'subject: {sent["subject"]}' if sent["subject"] else "") if part)


def pictured(item):
    """The picture a post goes out with, the very one that is sent, and what it says of it to those who can't see it."""
    import pictures   # here, not at the top: it reads the modules this one does
    one = pictures.of(item)
    return "" if one is None else (f'<figure class="shot"><img src="/picture?{e(urllib.parse.urlencode({"app": item["app"], "sha": one["sha256"]}))}" alt="{e(one["shows"])}" width="{int(one["width"])}" height="{int(one["height"])}">'
                                   f'<figcaption>{e(one["shows"])} <small>{e(one["name"])}</small></figcaption></figure>')


def letter(item, sent, told=False):
    """An effect as it is sent: where it goes, its words with the disclosure line in a box, how long it is, then its other fields."""
    head = "What is sent" if item["status"] in (*service.OPEN, run.DRAFT) else "Its words, with the output's disclosure line as it is now"
    where = bound(sent, told)
    size = f'{sent["length"]} characters' if sent["most"] is None else f'{sent["length"]} of {sent["most"]} characters'
    given = "<p class=meta>This connector is given these fields too.</p>" if sent["whole"] else ""
    return (f'<h3>{e(head)}</h3><p class="meta">{e(where)}</p><pre class="sent">{e(sent["words"])}</pre><p class="meta">{size}</p>{pictured(item)}'
            + (f'<p class="meta">{e(sent["more"])}</p>' if sent["more"] else "")
            + (f'<h3>Why</h3>{given}{fields(sent["rest"])}' if sent["rest"] else ""))


def passed_over(home, config):
    """What people wrote that led to nothing, folded: for its owner to see that nobody was missed."""
    import hearing   # here, not at the top: it reads the modules this one does
    st = home.state()
    try:
        left = hearing.unheard(st, config)
    finally:
        st.db.close()
    if not left:
        return ""
    rows = ""
    for text in left[:20]:
        head, _, words = text.partition("\n\n")
        who = hearing.WRITER.match(head)
        at = re.search(r"https://[^\s,]+", head[who.end():] if who else head)   # behind the writer's name, which can hold an address too
        rows += f'<h4>{e(who[1]) if who else "Somebody"}</h4><pre class="sent">{e(words)}</pre>' + (f'<p class="meta"><a href="{e(at[0])}"{OUT}>Open it</a></p>' if at else "")
    return f'<details class="let"><summary>Led to nothing <small>{len(left)}</small></summary><p class="meta">Nyx made no answer and no report of these.</p>{rows}</details>'


def theirs(home, item):
    """What somebody wrote that this is about or answers, in a box of its own; "" where there is none."""
    import hearing   # here, not at the top: it reads the modules this one does
    words = hearing.wrote(home, item)
    head, _, rest = words.partition("\n\n")
    who = hearing.WRITER.match(head)
    return f'<h3>What {e(who[1]) if who else "they"} wrote</h3><pre class="sent">{e(rest if who and rest else words)}</pre>' if words else ""


def posting(hand):
    """What a person posts by hand: where, as a plain link, and each field in a box of its own to copy."""
    alone = len(hand["fields"]) == 1
    boxes = "".join(("" if alone else f"<h4>{e(name)}</h4>") + f'<pre class="sent copy">{e(words)}</pre>' for name, words in hand["fields"])
    if hand["begun"]:
        return f'{boxes}<p><a class="go" href="{e(hand["begun"])}"{OUT}>Open it at {e(service.host_of(hand["address"]))}</a></p><p class="meta">The words are filled in there, and you send it as {e(hand["address"])}.</p>'
    return f'<p>Open <a href="{e(hand["address"])}"{OUT}>{e(hand["address"])}</a> and post it there. One click in a box selects all of it, to copy.</p>{boxes}'


def doubted(unsure):
    """What may have been sent, or may still be there: its address where one is known, and each field in full."""
    place = f'<p>It would be at <a href="{e(unsure["place"])}"{OUT}>{e(unsure["place"])}</a></p>' if unsure["place"] else ""
    return place + "<h3>Its exact words</h3>" + "".join(f'<h4>{e(name)}</h4><pre class="sent">{e(words)}</pre>' for name, words in unsure["fields"])


def rewording(token, item):
    """The form that changes an effect's words. A browser drops the first line break of a textarea, so one stands before the words."""
    hidden = "".join(f'<input type="hidden" name="{name}" value="{e(value)}">' for name, value in (("token", token), ("id", item["id"]), ("fingerprint", item["fingerprint"])))
    return (f'<details><summary>{e(service.REWORD)}</summary><form class="ask" method="post" action="/edit">{hidden}'
            f'<label>The words, without the disclosure line<textarea name="text" required>\n{e(item["content"]["text"])}</textarea></label><button aria-label="{e("Keep these words: " + called(item))}">Keep these words</button></form></details>')


def another_way(token, item, called_=service.INSTEAD, plan=""):
    """The form that asks for a waiting plan another way, in the person's own words; with `plan`, for one task of an asking's plan, to which it leads back."""
    hidden = "".join(f'<input type="hidden" name="{name}" value="{e(value)}">' for name, value in (("token", token), ("id", item["id"]), ("fingerprint", item["fingerprint"]), *([("plan", plan)] if plan else [])))
    return (f'<details class="whole"><summary>{e(called_)}</summary><form class="ask" method="post" action="/instead">{hidden}'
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
    """A change as git shows it, file by file: each one folds, says how much of it is new or gone, and its lines have the numbers they have in the file."""
    files, lead, header, old, new = [], [], False, 0, 0
    for line in text.splitlines():
        header = line.startswith("diff --git ") or header and not line.startswith("@@")   # what git says of a file before its lines
        if line.startswith("diff --git "):
            same = re.fullmatch(r"diff --git a/(.+) b/\1", line)
            files.append({"name": same[1] if same else "", "line": line, "drawn": [], "add": 0, "cut": 0})
            continue
        one = files[-1] if files else None
        if header and one and one["name"] and (line.startswith("index ") or line in (f"--- a/{one['name']}", f"+++ b/{one['name']}", "--- /dev/null", "+++ /dev/null")):
            continue   # its name says it; a new or removed file, another mode and another name have lines of their own, which stay
        at = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
        if at:
            old, new = int(at[1]), int(at[2])
        kind = "at" if header or line.startswith("@@") else "add" if line.startswith("+") else "cut" if line.startswith("-") else ""
        number = "" if kind == "at" or not one or line.startswith(("\\", "(")) else old if kind == "cut" else new
        if number != "":
            old, new = old + (kind != "add"), new + (kind != "cut")
            if kind:
                one[kind] += 1
        numbered = f' data-n="{number}"' if number != "" else ""
        (one["drawn"] if one else lead).append(f'<span class="{kind}"{numbered}>{e(line)}</span>')   # the number is drawn by the sheet: copied, the lines are the file's own
    count = lambda one: "".join(f' <span class="{kind}">{sign}{one[kind]}</span>' for kind, sign in (("add", "+"), ("cut", "−")) if one[kind])
    whole = {"add": sum(one["add"] for one in files), "cut": sum(one["cut"] for one in files)}
    long = whole["add"] + whole["cut"] > 600   # then only its files are seen at first
    return ('<div class="changes">' + (f'<p class="meta">{len(files)} files{count(whole)}</p>' if len(files) > 1 else "") + (f'<pre class="change">{"".join(lead)}</pre>' if lead else "")
            + "".join(f'<details class="file"{"" if long and len(files) > 1 else " open"}><summary title="{e(one["line"])}"><b>{e(one["name"] or one["line"])}</b><small>{count(one)}</small></summary><pre class="change">{"".join(one["drawn"])}</pre></details>' for one in files) + "</div>")


def makers(item):
    """Who makes a change: the engines whose work is in it, from Nyx's own record, and for which of the application's jobs."""
    made = item.get("makers")
    later = f', revised by <b>{e(spoken_of(made[1:]))}</b>' if made and made[1:] else ""
    return f'<p class="meta makers">Made by <b>{e(spoken_of(made[:1]) if made else "an engine that is not known")}</b>{later} · {e(item["job"])}</p>'


def beside(change, shut, opens, shuts, by=""):
    """The change in its column, with who made it, which folds to a strip and opens again by the one button that stands at its top in both: SCRIPT does so at once and keeps it for the next piece of work, and without it the button is a link to the page as it is then."""
    return (f'<aside aria-label="The change"{" class=shut" if shut else ""}><h3><span>The change</span><a class="fold" href="{e(opens if shut else shuts)}" aria-label="The change" aria-expanded="{"false" if shut else "true"}" title="{"Show" if shut else "Fold away"}">'
            f'<svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true"><rect x="2.5" y="3.5" width="15" height="13" rx="2.5"/><path d="M12.5 3.5v13"/></svg></a></h3>{by}{changed(change)}</aside>')


WIDE, HIGH, PILL, LOW, ACROSS, DOWN, LANE, EDGE, WINDOW = 240, 108, 208, 44, 76, 18, 14, 14, 1215   # a job's card, a smaller pill, the room between, a passing line's lane, and what a window of 1280 has room for
TAGS = 25   # a row of tags on a card
CLOSE = (212, 160, 56)   # a card, a pill and the room between where the picture would else be wider than that


def tags_on(node):
    """The tags of a job's card, each (its class, its words): the engine that does it, its mode, and its record by people's word."""
    spent = service.SPENT.search(node["problem"]) if node["state"] in ("resting", "working") else None   # the run at work can be the one that used up its engine's month
    engine = node["engine"] or (spent[1] if spent else "no engine")
    waits = node["waits"] if "waits" in node else [("tag open", f'{node["open"]} open')] if node["open"] else []
    return [("tag", engine), ("tag mode", node["mode"]), *waits, *((f"tag {name}", f"{node[name]} {name}") for name in ("right", "wrong") if node[name])]


def decider(need):
    """Who has the next word on what waits: "you", "the chief", or "nobody" where it goes on by itself."""
    return "you" if need["yours"] else "the chief" if need.get("chief") else "nobody"


def waiting_of(app, job, inbox):
    """The tags that say of what a job has open whom it waits for, each (its class, its words); gold only where that is the owner."""
    counts = collections.Counter(decider(item["need"]) for item in inbox if (item["app"], item["job"]) == (app, job))
    return [(kind, f"{counts[who]} {words}") for who, kind, words in (("you", "tag open", "needs you" if counts["you"] == 1 else "need you"), ("the chief", "tag", "with the chief"), ("nobody", "tag", "waiting")) if counts[who]]


def stands_now(id, said, inbox):
    """How one thing a job made stands, in the words of its card: what is in the inbox by whom it waits for, anything else as `said`, the record's word. A pull request that is open and asks nobody for anything stays open."""
    item = next((item for item in inbox if item["id"] == id), None)
    if item is None:
        return said
    return {"you": "needs you", "the chief": "with the chief", "nobody": "open" if said == "open" else "waiting"}[decider(item["need"])]


def waits_for(pictures, inbox):
    """The same pictures, where each job's card says of what it has open whom it waits for; gold only where that is the owner."""
    for one in pictures:
        for node in (node for node in one.get("nodes", ()) if node["kind"] == "job"):
            node["waits"] = waiting_of(one["app"], node["name"], inbox)
    return pictures


def open_now(box, inbox):
    """What a job has open, each with who decides it and what there is to decide: the owner's first."""
    rows = ""
    for item in (item for item in inbox if (item["app"], item["job"]) == (box["app"], box["name"])):
        need, who = item["need"], decider(item["need"])
        asks = need.get("asks") if who == "the chief" else ""
        what = (f'{e(asks)} <small>{e(need["ask"])}</small>' if asks else e(need["ask"]))
        ways = "".join(f'<li><b>{e(one["label"])}</b>: {e(one["does"])}</li>' for one in need["options"]) if who == "you" else ""
        named = {"you": "You decide", "the chief": f"The chief decides ({e(need.get('chief') or '')})", "nobody": "Nobody has to decide"}[who]
        rows += (f'<li><p><a href="/?item={e(item["id"])}"><b>{cut(title_of(item), 120, coded) or e(item["kind"])}</b></a></p><p><span class="tag{" open" if who == "you" else ""}">{named}</span> {what}</p>'
                 + (f'<p class="meta">{coded(need["note"])}</p>' if need["note"] and who == "you" else "") + (f"<ul>{ways}</ul>" if ways else "") + "</li>")
    return f'<h3>Open now</h3><ul class="open-now">{rows}</ul>' if rows else '<h3>Open now</h3><p class="meta">Nothing.</p>'


def rows_of(tags, wide):
    """How many rows these tags take on a card this wide, laid as a browser lays them; a letter is taken for a wide one, so that a row is rather too many than hidden."""
    room, rows, left = wide - 30, 1, wide - 30
    for _, words in tags:
        letters = sum(13 if letter in "MW@%" or not letter.isascii() else 10 if letter.isupper() else 7.2 for letter in words)
        needs = 15 + letters
        if needs > left and left < room:
            rows, left = rows + 1, room
        if needs > room:   # one too long for a row of its own goes on in the next, and is whole
            rows += int(letters // (room - 15))
        left -= needs + 3.2
    return rows


def drawn(one, token, chosen=""):
    """One application's jobs as a picture: what they read on the left, what they make on the right, each job a card
    with its state. Laid out in columns; a line that passes a column gets a lane of its own there, so no line runs
    under a card. Drawn as SVG with no script; a card holds plain text and one button."""
    if "problem" in one:
        return f'<span class="chip" title="{e(one["problem"])}"><span class="dot wrong"></span>{e(one["app"])}: {e(shortly(one["problem"], 60))}</span>'
    if not one["nodes"]:
        return f'<span class="chip"><span class="dot off"></span>{e(one["app"])}: No job is enabled.</span>'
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
        return HIGH + TAGS * (rows_of(tags_on(nodes[slot]), job) - 1)   # no tag is ever hidden by the card's edge
    jobs_in = {column: any(slot.startswith("lane/") or nodes[slot]["kind"] == "job" for slot in slots) for column, slots in columns.items()}   # any other column holds pills alone
    for job, pill, apart in ((WIDE, PILL, ACROSS), (WIDE, PILL, CLOSE[2]), CLOSE):   # closer, then narrower, where that makes the picture fit
        width = sum(job if jobs_in[column] else pill for column in across) + apart * (len(across) - 1) + 2 * EDGE
        if width <= WINDOW:
            break
    height = max(sum(tall(slot) + DOWN for slot in column) for column in columns.values()) + DOWN + 2 * EDGE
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
            word = f"rests until {run.begins_again()}" if node["state"] == "resting" else node["state"] != "working" and node["problem"] or node["state"] in LATELY and service.lately(node) or node["state"]
            press = button("run", token, "Run", "run", "Run " + node["name"] + " now", app=one["app"], job=node["name"])
            inside = (f'<b>{e(node["name"])}</b><small>{e(node["schedule"]).replace("_", " ")}</small>'
                      f'<p class="now"><span class="dot {state}"></span><span class="word" title="{e(word)}">{e(word[:60])}</span><span class="when">{e(moment(node["ran"], short=True))}</span></p>'
                      f'<p class="tags">{"".join(f"""<span class="{kind}">{e(words)}</span>""" for kind, words in tags_on(node))}</p>')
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


def system(told, found=()):
    """Everything involved and where it is, as one picture: the owner and this computer's Nyx in the middle, the
    applications it looks after on the left, the code hosts and their chiefs on the right, the engines below.
    `found` is every application as service.projects tells of it: each has the mark here that it has in the menu."""
    nyx, apps, engines_shown, known = told["nyx"], told["applications"], told["engines"], {one["name"]: one for one in found}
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
         f'record <code>{e(nyx["data"])}</code>', f'settings <code>{e(nyx["settings"])}</code>'], "wrong" if not nyx["ledger"] else "off" if nyx["stop"] else "busy" if doing else "idle")
    wire("owner", "nyx", "the page and the terminal", "down")
    y = TOP
    for one in apps:
        about = known.get(one["name"]) or {"state": "idle" if one["usable"] else "not usable", "on": one["jobs"]}
        agents = f'{one["jobs"]} agent{"" if one["jobs"] == 1 else "s"}' if one["jobs"] else "no job is switched on"
        card(f'app/{one["name"]}', LEFT, y, 88, "job", one["name"], [e(one["repo"]) or "no repository named", f'<code>{e(one["where"])}</code>',
             e(one["problem"]) if not one["usable"] else f'{about["state"]} · {agents} · tests {"run here" if one["tests"] else "not run here"}'], spot(about), "app", "window")
        wire(f'app/{one["name"]}', "nyx", "" if y > TOP else "reads .nyx · runs tests")
        y += 88 + GAP
    left = y
    y = TOP
    for one in hosts:
        card(f'host/{one["name"]}', RIGHT, y, 76, "target", f'{one["host"]}: {one["repo"]}', ["issues · pull requests on nyx/* branches", "Nyx opens there" if one["proposals"] else "not allowed yet in host.toml"],
             "fine" if one["proposals"] else "off", "outside", "branch")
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
        card(f'engine/{one["name"]}', round(x), low + at // ROW * (104 + 2 * GAP), 104, "job", one["name"], [f'{e(one["kind"])} · {e(one["runs"])}' + (f' · <code>{e(one["where"])}</code>' if one["where"] else ""), e(one["model"]),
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
            begun, inset = ran["at"] - (ran["took"] or 0), 1 if ran["came"] == "failed" else 5   # the bar of a run that broke off is higher than the others
            words = f'{moment(ran["at"], short=True)} · {took(ran["took"]) or "how long is not known"} · {CAME[ran["came"]][1]}'
            bars.append(f'<rect class="bar {CAME[ran["came"]][0]}" x="{min(x(begun), LEFT + WIDE - 4):.1f}" y="{y + inset}" width="{max(4.0, x(ran["at"]) - x(begun)):.1f}" height="{ROW - 2 * inset}" rx="3"><title>{e(words)}</title></rect>')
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
                f'<td><a href="{e(where)}">{cut(one["subject"], 110, tabled) or "no subject"}</a></td><td><code>{e(one["commit"][:7])}</code></td></tr>')
    shown = "" if opened is None else (f'<h3>{e(opened["app"])} · {e(opened["commit"][:10])}</h3><pre class="said">{e(opened["text"])}</pre>'
                                       + ("<p class=meta>Cut here: the rest is in git.</p>" if opened["cut"] else ""))
    return (shown + f'<h3>What changed on the main branch, and who changed it</h3><p class="meta">An agent\'s commit is one Nyx made of what a coding engine changed. Every other commit is listed under the name it carries, with whoever it names as working with them.</p>'
            + ("<table>" + "".join(row(one) for one in found) + "</table>" if found else "<p class=meta>No application can be read.</p>"))


def crew(found, lines, said=None, inbox=()):
    """Every agent as a card: what it is for, who does its work, what it is doing, whom what it has open waits for, by the `inbox`, and what became of the rest."""
    def one(agent):
        dot = STANDS.get(agent["state"], "wrong")
        word = f'working since {moment(agent["since"], short=True)}' if agent["state"] == "working" else f"rests until {run.begins_again()}" if agent["state"] == "resting" else agent["state"]
        record = agent["record"]
        tags = "".join(f'<span class="{kind}">{words}</span>' for kind, words in waiting_of(agent["app"], agent["job"], inbox))
        tags += "".join(f'<span class="tag {name}">{record[name]} {label}</span>' for name, label in (("right", "right"), ("wrong", "wrong"), ("unjudged", "not judged"), ("refused", "refused")) if record.get(name))
        where = "/?" + urllib.parse.urlencode({"app": agent["app"], "box": "job/" + agent["job"]})
        runs = "".join(f'<span class="dot {CAME[ran["came"]][0]}" title="{CAME[ran["came"]][1]}{" · " + took(ran["took"]) if took(ran["took"]) else ""}"></span>' for ran in agent["runs"][-12:])   # its last runs, oldest first
        last = took(agent["runs"][-1]["took"]) if agent["runs"] and agent["runs"][-1]["at"] >= (agent["ran"] or 0) else ""   # only of the run the line is about: one that found nothing new is not in the list
        review, ended = service.review_words(agent["review"]), service.ends_shown(agent["ends"])
        more = (f'<p><small>{e(agent["mode"])} · {e(agent["schedule"]).replace("_", " ")}</small></p><p><small>reads</small> {e(", ".join(agent["reads"]))} <small>makes</small> {e(", ".join(agent["makes"]))}</p>'
                + (f"<p><small>ended</small> {e(ended)} in the last {service.WEEK_OF_ENDS} days</p>" if ended else "") + (f"<p><small>review</small> {e(review)}</p>" if review else ""))
        return (f'<div class="agent"><span class="state"><span class="dot {dot}"></span>{e(word)}</span>{figure("robot", "nyx")}<a href="{e(where)}"><b>{e(agent["job"])}</b></a> <small>{e(agent["app"])}</small>'
                f'<p>{e(agent["purpose"])}</p><p><small>engine</small> {e(agent["engine"] or service.SPENT.search(agent["problem"])[1] if agent["state"] == "resting" else service.by_words(agent))}</p>'
                f'<p><small>last run</small> {e(moment(agent["ran"]) or "never")}{" · took " + last if last else ""}{"" if agent["state"] == "resting" and service.resting(agent["last"]) or not service.lately(agent) else e(" · " + service.lately(agent))}</p><p class="tags">{tags or "<small>no record yet</small>"}<span class="when">{runs}</span></p>'
                + (f"<p><small>lessons</small> not tried with the engine or model it has now: lesson {e(', '.join(agent['lessons_untried']))}</p>" if agent["lessons_untried"] else "")
                + f'<details><summary>More</summary>{more}</details></div>')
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
            (f'<details><summary>What they last did <small>{len(lines)}</small></summary><table>{rows}</table></details>' if rows else "<h3>What they last did</h3><p class=meta>Nothing recorded yet.</p>"))


LESSON = {"proposed": "waits for the owner: nyx lesson <id> tell", "told": "the owner said: tell", "retired": "retired by the owner", "expired": "expired: its instructions changed, or it grew old"}


def returned(found):
    """Which faults came back in a job's work, as the last study found them; "" for a job that was not studied."""
    if found is None:
        return ""
    looked = f'<p class="meta">Looked at {e(moment(found["at"]))}, in {found["of"]} changes that people or reviews said something of.</p>'
    links = lambda ids: ", ".join(f'<a href="/?item={e(id)}"><code>{e(id[:8])}</code></a>' for id in ids)
    kinds = "".join(f'<li>{e(one["name"])} <small>in {len(one["changes"])} changes: {links(one["changes"])}</small></li>' for one in found["kinds"])
    return "<h3>Faults that came back</h3>" + (f"<ul>{kinds}</ul>" if kinds else f'<p>No fault came back in {service.RETURNS} or more of them.</p>') + looked


def boxed(box, inbox=()):
    """One box of the picture in full, as the page's main part."""
    def word(one):
        verdict = one.get("verdict")
        return f'<span class="tag {e(verdict["verdict"])}">{e(verdict["verdict"])}</span> {e(verdict["why"])}<br>' if verdict else ""
    listed = "".join(f'<a href="/?item={e(one["id"])}">{cut(title_of(one), 90, coded) or e(one["kind"])}<br><small>{word(one)}{e(stands_now(one["id"], one["status"], inbox))} · {e(one["kind"])} · {e(moment(one["changed"]))}</small></a>' for one in box["items"])
    items = f'<h3>What it made, the judged first</h3><nav class="list">{listed}</nav>' if listed else '<h3>Lately</h3><p class="meta">Nothing yet.</p>'
    if box["kind"] != "job":
        ends = "read by" if box["kind"] == "reading" else "made by"
        return (f'<h2>{e(box["name"])}</h2><p class="meta">{e(box["app"])} · {e(box["note"])}</p>'
                + (f'<dl><dt>{ends}</dt><dd>{e(", ".join(box["jobs"]))}</dd></dl>' if box["jobs"] else "") + (items if box["kind"] != "reading" else ""))
    state = box["state"] != "working" and why_not(box["problem"]) or box["state"] in LATELY and service.lately(box) or box["state"]   # as its card says it, in full
    lines = "".join(f"<tr><td class=at>{e(moment(line.get('ts')))}</td><td>{loose(str(line.get('stage', '')))}</td><td>{loose(str(line.get('kind', '')))}</td><td>{loose(str(line.get('result', '') or line.get('by', '')))}</td>"
                    f"<td>{loose(str(line.get('reason', '')) if line.get('reason') != line.get('result') else '')}</td></tr>" for line in reversed(box["lines"]))
    ended = service.ends_shown(box["ends"])
    idle = "" if not box["causes"] else ("<h3>Why it made nothing</h3><table>" + "".join(f"<tr><td>{count}</td><td>{loose(cause)}</td></tr>" for cause, count in box["causes"]) + "</table>"
                                         + "".join(f'<p class="meta">{e(moment(one["at"]))} · {e(one["cause"])}</p><pre class="words">{e(one["said"]) or "the engine said nothing"}</pre>' for one in box["nothing"]))
    return (f'<h2>{e(box["name"])}</h2><p class="meta">job · {e(box["app"])} · <b>{e(box["mode"])}</b> · {e(box["schedule"]).replace("_", " ")} · last ran {e(moment(box["ran"]) or "never")}</p><p>{e(box["purpose"])}</p>{open_now(box, inbox)}'
            f'<dl><dt>now</dt><dd>{e(state)}</dd><dt>engine</dt><dd>{e(service.by_words(box))}</dd><dt>reads</dt><dd>{e(", ".join(box["reads"]))}</dd>'
            f'<dt>makes</dt><dd>{e(", ".join(box["makes"]))}</dd><dt>record</dt><dd>{e(service.said(box["record"]))}{"".join(", " + words for _, words in waiting_of(box["app"], box["name"], inbox))}</dd>'
            f'<dt>on its present instructions</dt><dd>{e(service.said(box["present"]))}</dd><dt>cases</dt><dd>{e(service.cases_words(box["cases"]))}</dd>{f"<dt>ended</dt><dd>{e(ended)} in the last {service.WEEK_OF_ENDS} days</dd>" if ended else ""}</dl>'
            f'{items}<h3>What it last did</h3>{"<table>" + lines + "</table>" if lines else "<p class=meta>Nothing recorded yet.</p>"}'
            f'{idle}<h3>Its instructions, from the main branch</h3><pre class="words">{e(box["instructions"]) or "none"}</pre>'
            + (("<h3>Its record by what it was told</h3><table>" + "".join(f"<tr><td class=at>{e(moment(one['at']))}</td><td>main at <code>{e(one['main'])}</code>{' · now' if one['present'] else ''}</td><td>{e(service.said(one['record']))}</td>"
                f"<td>{one['runs']} runs{', ' + str(one['failed']) + ' skipped or broke off' if one['failed'] else ''}{', ' + str(one['nothing']) + ' made nothing' if one['nothing'] else ''}</td></tr>" for one in box["versions"]) + "</table>"
                + (f"<p class=\"meta\">What it was told when main was at <code>{e(box['better']['main'])}</code> did better by people's word: {e(service.said(box['better']['record']))}. Going back is a change to the main branch, and the chief's.</p>" if box["better"] else "")) if box["versions"] else "")
            + returned(box["returns"])
            + ("<h3>Lessons, from the reasons people gave with their verdicts</h3><ul>" + "".join(f'<li><span class="tag {e(one["verdict"])}">{e(one["verdict"])}</span> {e(one["text"])} <small>{e(LESSON[one["state"]])} · {e(one["reach"])} · {e(one["needed"])}{" · " + e(one["about"]) if one["about"] else ""} · on its cases: {e(one["tested"] or "not tested")}{" · " + e(one["without"]) if one["without"] else ""}{"" if one["retire"] or not one["watched"] else " · " + e(one["watched"])}</small>' + (f'<br><span class="tag open">{e(one["watched"])}</span>' if one["retire"] else "") + "</li>" for one in box["lessons"]) + "</ul>" if box["lessons"] else ""))


LATEST = 6   # finished pieces of work that the left column lists once they are unfolded; the rest is behind a link
GROUPS = {"needs": "Needs you", "working": "Working", "done": "Done"}   # the groups of an application's work, in their order
BEGINNINGS = ("What needs me today?", "Fix something that is broken", "Plan a new feature")   # words that one press puts into the field


def short(text):
    """What to call an asking by: its first line, and of a long one its first clause, without the words that lead on from it. The whole stands under "What you asked"."""
    line = text.strip().splitlines()[0]
    if len(line) <= 60:
        return line
    clause = re.split(r"\s*(?:[:;]|[.!?](?=\s)|\s\(?1[.)])", line, maxsplit=1)[0]
    if len(clause) < 15 and re.match(r"\s*:", line[len(clause):]):   # a name before a colon says too little alone: its sentence does
        sentence = re.split(r"[.!?](?=\s)", line, maxsplit=1)[0]
        return sentence if len(sentence) <= HEADING else line
    clause = re.sub(r"(?:[\s,]+(?:so|that|to|and|or|by|with|for|as|such|which|in|of|the|a|e\.g|i\.e))+$", "", clause)
    return clause[:1].upper() + clause[1:] if len(clause) >= 15 else line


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
    building: bool = False   # one of its approved tasks is being built now, also while another of its changes needs the owner

    @property
    def key(self):
        """What names this piece for good, whatever is made of it later: its asking, else the first of its items."""
        return f'ask/{self.ask["id"]}' if self.ask else f'item/{self.items[0]["id"]}' if self.items else ""

    def holds(self, chosen, ask):
        return any(one["id"] == chosen for one in self.items) if chosen else bool(ask) and self.ask is not None and ask in (self.ask["id"], *self.ask.get("rounds", ()))


def shown_first(items, inbox):
    """The one of these items a piece of work is about now: what needs the owner first, else its newest change, else the newest."""
    yours = [one["id"] for one in inbox if one["need"]["yours"]]
    return min(items, key=lambda one: (yours.index(one["id"]) if one["id"] in yours else len(yours), one["kind"] != "pull-request", -one["made"]), default=None)


def nothing_of(ask):
    """What is said of an asking that is over and for which the record names nothing. Which run made what is kept for a time only, so of an older one it can't be known."""
    return "what was made of it is not known any more" if ask["at"] < time.time() - run.KEEP_DAYS * 86400 else "nothing was made of it"


def as_goals(st, asks):
    """The askings, with each that goes on with an earlier goal told as part of that goal: one asking with the state of its newest round and what all of them made. `last` is that round itself, `rounds` the ids of all."""
    import goal   # here, not at the top: it reads the modules this one does
    whole, there = {}, {one["id"] for one in asks}
    for one in asks:   # the newest first
        first = goal.first_of(st, one["id"])[0]
        whole.setdefault(first if first in there else one["id"], []).append(one)
    return [rounds[-1] | {"state": rounds[0]["state"], "log": rounds[0]["log"], "items": [item for one in rounds[::-1] for item in one["items"]], "last": rounds[0], "rounds": [one["id"] for one in rounds]} for rounds in whole.values()]


def pieces(home, app, inbox):
    """The work of one application, each piece once, in the order of GROUPS, all of it from Nyx's own record: every asking, however old,
    since what was made of it can still wait. `inbox` is what service.needs tells."""
    apps, asks, now, st = run.applications(home), service.asks(home, most=None, app=app), [one for one in service.doing(home) if one["app"] == app], home.state()
    import goal   # here, not at the top: it reads the modules this one does
    asks, host = as_goals(st, asks), home.host()
    config, known = service.settings(apps, app), {id: one["id"] for one in asks for id in one["rounds"]}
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
                return "ask", known[input.removeprefix("owner/")]
            before = content.get("for") if item["kind"] == "pull-request" else None
            return root(items[before], (*seen, item["id"])) if isinstance(before, str) and before in items and before not in (*seen, item["id"]) else ("item", item["id"])
        gathered = {("ask", one["id"]): (one, []) for one in asks}
        for item in items.values():
            gathered.setdefault(root(item), (None, []))[1].append(item)
        built = {one["content"]["for"] for one in items.values() if one["kind"] == "pull-request" and one["status"] != run.REJECTED and isinstance(one["content"].get("for"), str)}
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
        def since(job): return next((f'working since {moment(one["since"], short=True)}' for one in now if one["job"] == job), "working")
        def stands(asking, mine, last):
            """(its group, its place there, who has it, how it stands, its dot)"""
            yours = min((order[one["id"]] for one in mine if one["id"] in waiting and waiting[one["id"]]["need"]["yours"]), default=None)
            if yours is not None:
                return "needs", yours, "you", next(one["need"]["ask"] for id, one in waiting.items() if order[id] == yours), "needs"
            if asking and asking["state"] == "working":
                return "working", (0, asking["at"]), asking["job"], since(asking["job"]), "busy"
            to_come = [(one, *found) for one in mine if (found := coming(one))]
            never = asking["state"] if asking and asking["state"].startswith("not taken") else ""
            for one, job, _, _ in (each for each in to_come if each[2]):
                return "working", (0, one["changed"]), job, since(job), "busy"
            for one in (each for each in mine if each["status"] == run.UNKNOWN and each["kind"] in service.nyx.PROPOSALS):
                return "working", (1, one["changed"]), one["job"], "not known whether it was opened: Nyx looks again by itself", "skip"
            if asking and asking["state"] not in ("done", "set aside") and not never:
                return "working", (1, asking["at"]), asking["job"], "next in line" if config else "its settings can't be read now", "skip"
            for one in (each for each in mine if waiting.get(each["id"], {}).get("need", {}).get("chief")):
                return "working", (0, one["changed"]), "chief", "reviews the change" if one["kind"] == "pull-request" else "reviews the plan", "busy"
            for one in (each for each in mine if each["id"] in waiting):
                return "working", (1, one["changed"]), one["job"], one["need"]["ask"], "skip"
            for one, job, _, how in to_come:
                return "working", (1, one["changed"]), job, how, "skip"
            if asking and any(one["kind"] == "pull-request" and one["status"] == run.DONE for one in mine):   # all of it is merged: what is left is whether its goal was reached
                id = asking["last"]["id"]
                if found := goal.kept(st, id):
                    if found["came"] == goal.SHORT and st.said_of(f"goal left/{id}") is None and not found["goes on"]:
                        return "needs", 10 ** 6, "you", "Goal not reached yet", "wrong"
                    return "done", -found["at"], "chief", f'{ {goal.REACHED: "goal reached", goal.SHORT: "left as it is", goal.UNTOLD: "merged, not all of it could be checked"}[found["came"]]} · {moment(found["at"], short=True)}', "fine" if found["came"] == goal.REACHED else ""
                if goal.due(home, st, apps.get(app), asking["last"], host):
                    waits = float(st.said_of(f"goal later/{id}") or 0) > time.time()
                    return ("working", (1, asking["at"]), "chief", f'could not check the goal yet: {st.said_of(f"goal why/{id}")}', "skip") if waits else ("working", (0, asking["at"]), "chief", "checks the goal", "busy")
            if never:
                return "done", -asking["at"], asking["job"], never, "wrong"
            if last is None:
                return "done", -asking["at"], asking["job"], nothing_of(asking), ""
            return "done", -last["changed"], last["job"], f'{service.ended_as(last)} · {moment(last["changed"], short=True)}', {run.DONE: "" if last["kind"] in ("report", "item", "issue") else "fine", run.REFUSED: "wrong", run.UNKNOWN: "wrong"}.get(last["status"], "")
        found, told = [], set()
        for asking, mine in gathered.values():
            mine.sort(key=lambda one: (one["made"], one["id"]))
            at_it = {held[0] for one in mine if (held := coming(one)) and held[1]}
            told |= at_it
            title = short(asking["text"]) if asking else entitled(home, mine[0], st) or mine[0]["kind"]
            found.append(Piece(title, *stands(asking, mine, max(mine, key=lambda one: one["changed"], default=None)), {"ask": asking["id"]} if asking else {"item": shown_first(mine, inbox)["id"]}, asking, tuple(mine), bool(at_it)))
    finally:
        st.db.close()
    told |= {one.who for one in found if one.group == "working" and one.place[0] == 0}
    for one in now:   # a job at work on what is no piece yet, such as the newest commit
        if one["job"] not in told:
            purpose = config["jobs"].get(one["job"], {}).get("purpose") if config else None
            found.append(Piece(purpose or one["job"], "working", (0, one["since"]), one["job"], since(one["job"]), "busy", {"view": "work", "job": one["job"]}))
    return sorted(found, key=lambda one: (list(GROUPS).index(one.group), one.place))


ANSWERED = {"yes": "approved", "merge": "said to merge it", "no": "turned down", "instead": "asked for another way", "again": "asked for again", "edit": "reworded", "undo": "taken back", "verdict": "judged", "by-hand": "answered", "said": "answered"}   # what a person did, by the stage the ledger has it under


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


HEADING = 100   # characters of a title that stand over a piece of work; all of it is in its title attribute, and what was asked under it


def worked(home, token, one, item, inbox=(), chosen=False):
    """One piece of work: how it stands, its tasks, `item`, the one of its items it is about now, with its question first, and folded what was done as Nyx recorded it. A plan of several tasks that waits is
    answered whole, and no task of it is asked about beside it unless it was `chosen` by itself."""
    ask, plan = one.ask, "" if chosen else all_of(token, one, inbox)
    words = ask["text"].strip() if ask else ""
    head = f'<h2>{heading(one.title)}</h2>'
    asked = f'<details><summary>What you asked</summary><pre class="words">{e(ask["text"])}</pre></details>' if words and words != one.title[:HEADING] else ""   # the title says a short asking whole
    import decide   # here, not at the top: it reads the modules this one does
    way = way_of(one, bool(ask) and bool(decide.chief_of(home.host(), ask["app"])))
    head += way or f'<p class="meta"><span class="dot {one.dot}"></span>{e(brief(one))}</p>'
    told = steps(home, one)
    done = "".join(f'<li title="{e(f"{what} {more}")}"><small>{e(moment(at, short=True))}</small> <b>{e(what)}</b> {e(more)}</li>' for at, what, more in told)
    waits = {each["id"]: each["waits"] for each in (ask["items"] if ask else ()) if each.get("waits")}
    held = f'<p class="meta starts">{e(waits[item["id"]])}</p>' if item and item["id"] in waits else ""
    listed, shown = ("", {each["id"] for each in awaited(one, inbox)}) if plan else tasks_of(one, inbox, item, waits)
    yours = {each["id"] for each in inbox if each["need"]["yours"]}
    others = "".join(f'<li class="{"" if each["id"] in yours else "over"}"><a href="/?item={e(each["id"])}"><span class="dot{" needs" if each["id"] in yours else ""}"></span><b>{cut(title_of(each), 120, coded) or e(each["kind"])}</b><small>{e(waits.get(each["id"]) or each["status"])}</small></a></li>'
                     for each in one.items if each["id"] not in shown and not (each["reason"] or "").startswith(service.SENT_BACK) and (plan or item is None or each["id"] != item["id"]))
    state = {"waiting": "It waits for its agent: within a minute, or when the work now running is done."}.get(ask["state"], "") if ask else ""
    if ask and one.group != "needs" and one.how.startswith(("not taken: ", "its settings ")):
        state = one.how[0].upper() + one.how[1:] + "."
    if ask and not ask["items"] and ask["state"] in ("done", "set aside"):
        state = nothing_of(ask).capitalize() + "."
    said = service.output(home, ask["app"], ask["log"]) if ask and ask["log"] else None
    live = f'<pre class="said live">{e(said["text"])}</pre>' if said and said["live"] and said["text"].strip() else ""   # while it works, what it says is what there is to see
    return (head + under_way(home, one) + ("" if chosen else result_of(home, token, one)) + (f'<p class="meta">{state}</p>' if state else "") + live + plan + listed + held
            + (whole(home, token, item, one.title, told) if item and not plan else "") + (f'<ul class="tasks">{others}</ul>' if others else "")
            + asked + (f'<details><summary>What was done <small>{len(told)}</small></summary><ul class="steps">{done}</ul></details>' if done else "")
            + (f'<details><summary>What its engine said</summary><pre class="said">{e(said["text"])}</pre></details>' if said and not live else ""))


def seeing(home, token, app, commit, back):
    """The button that starts one commit to be looked at, or what runs of it: "" where this project can't be started from here. `back` is where the page returns to."""
    import preview   # here, not at the top: it reads the modules this one does
    application = run.applications(home).get(app)
    if application is None or application.config is None or not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40,64}", commit) or run.stopped(home, app) is not None:
        return ""
    press = lambda label, css="", **more: button("preview", token, label, css, f"{label}: {app}, {commit[:7]}", app=app, commit=commit, back=back, **more)
    now = preview.now(home, app)
    if now and now["commit"] == commit:
        if now["stands"] == "running":
            return f'<div class="seen"><span class="dot fine"></span><a href="{e(now["url"])}"{OUT}>Open it</a><small>runs at {e(urllib.parse.urlsplit(now["url"]).netloc)} until {e(moment(now["since"] + preview.LASTS, short=True))}</small>{press("End it", ended="yes")}</div>'
        if now["stands"] == "starting":
            return f'<div class="seen"><span class="dot busy"></span>It is being started… {press("End it", ended="yes")}</div>'
        first, _, rest = now["why"].partition("\n")
        return f'<div class="seen"><span class="dot wrong"></span>It did not start: {e(first)}{press("Try again")}</div>' + (f'<details><summary>What it wrote</summary><pre class="said">{e(rest)}</pre></details>' if rest else "")
    return f'<div class="seen">{press("See it running")}</div>' if preview.way(home, application, commit)[0] else ""


def result_of(home, token, one):
    """Whether the goal of a piece of work was reached: what Nyx measured, what the chief said of each part, how to see it, and what is to be done about the rest. "" where nobody looked yet."""
    import goal   # here, not at the top: it reads the modules this one does
    st = home.state()
    try:
        rounds = one.ask.get("rounds", [one.ask["id"]]) if one.ask else []
        id = next((each for each in rounds if goal.kept(st, each)), None)
        found, left = (goal.kept(st, id), st.said_of(f"goal left/{id}")) if id else (None, None)
    finally:
        st.db.close()
    if not found:
        return ""
    current = id == rounds[0]   # an earlier round's stands until the newest is checked
    head = {goal.REACHED: "Goal reached", goal.SHORT: "Not reached yet", goal.UNTOLD: "Merged, but not all of it could be checked"}[found["came"]]
    words = {goal.HOLDS: "works", goal.FAILS: "missing", goal.UNKNOWN: "not checked"}
    parts = "".join(f'<li><span class="dot {({goal.HOLDS: "fine", goal.FAILS: "wrong"}).get(said, "skip")}"></span><div><b>{e(part)}</b><small>{e(why)}</small></div><small>{words[said]}</small></li>' for part, said, why in found["parts"])
    tests = {"passed": "Tests pass with everything merged.", "failed": "Tests fail with everything merged.", "none": "The project names no tests.", "unknown": "The tests did not run to their end."}[found["tests"]["came"]]
    ask = ""
    if current and found["came"] == goal.SHORT and not found["goes on"] and left is None:
        ask = (f'<form class="ask" method="post" action="/goal"><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="about" value="{e(id)}">'
               f'<textarea name="text" maxlength="{service.ASKED}" required aria-label="What is still to be done">\n{e(found["next"])}</textarea><button>Go on</button></form>{button("goal", token, "Leave it as it is", about=id)}')
    elif not current or found["goes on"]:
        ask = '<p class="meta">What is missing is being planned and built.</p>'
    onward = f'<p><a class="go" href="{e("/?" + urllib.parse.urlencode({"only": one.ask["app"], "view": "launch"}))}">Next: put it live</a></p>' if found["came"] == goal.REACHED else ""
    see = f'<p><b>See it yourself</b> {e(found["see"])}</p>' if found["see"] else ""
    return (f'<section class="result {found["came"]}"><h3>{head}</h3><ul>{parts}</ul><p title="{e(found["tests"]["words"])}">{tests}</p>{see}{ask}{onward}'
            f'<p class="meta">Tests measured by Nyx, the rest judged by the chief, on {e(found["commit"][:7])}, {e(moment(found["at"], short=True))}</p></section>')


def went_down(token, app, out, can):
    """What is live does not answer: since when, what is being done about it, and the way back to the version before."""
    host = e(urllib.parse.urlsplit(out["address"]).hostname or out["address"])
    looks = f'<a href="/?ask={e(out["ask"])}">The cause is being looked for</a>, and what mends it is built like any change.' if out["ask"] and not out["outside"] else f'<a href="/?ask={e(out["ask"])}">Nothing in the project explains it.</a> Look at its host and its address: the cause is most likely there.' if out["outside"] else "If it stays down, its chief has the cause looked for."
    old = out["before"]
    return (f'<div class="warns" role="alert"><p><b>{host} is down</b> since {e(moment(out["since"], short=True))}: {e(out["cause"])}</p><p class="meta">{looks}</p>'
            + (button("deploy", token, f"Go back to {old['commit'][:7]}", "go", f"Put commit {old['commit'][:7]} of {app} live again", app=app, commit=old["commit"]) if old and can else "") + "</div>")


def alarm(home, token, app):
    """The same above whatever is open at an application's home: what is down comes before all that is done. "" while it answers, or where it can't be told."""
    import deploy, outage   # here, not at the top: they read the modules this one does
    application = run.applications(home).get(app)
    if application is None or application.config is None:
        return ""
    st = home.state()
    try:
        out = outage.now(home, st, app)
        at = deploy.stands(home, st, application) if out else None
        return went_down(token, app, out, bool(at["command"]) and not at["runs"]) if out else ""
    finally:
        st.db.close()


def staying(home, token, app):
    """Whether Nyx goes on while its window is closed, and the button that switches it."""
    import ops   # here, not at the top: only this needs it
    now, why = ops.stays_on(home, pathlib.Path(__file__).with_name("nyx.py"))
    if now == "no":
        return f'<p class="meta">Watched while Nyx is open. It can&#x27;t go on by itself here: {e(why)}.</p>'
    words, press = (("Nyx goes on while its window is closed.", "Only while it is open") if now == "on" else ("Nyx watches and works only while its window is open.", "Keep going when it is closed"))
    return f'<div class="switch"><p>{words}</p>{button("background", token, press, "", press, app=app, on="no" if now == "on" else "yes")}</div>'


def launch(home, token, app, said=""):
    """From what is built to who uses it: whether it is live and how to put it there, what is written about it, and whether it answers. Each part says how it stands and holds the one thing to do next."""
    import deploy   # here, not at the top: it reads the modules this one does
    application = run.applications(home).get(app)
    if application is None or application.config is None:
        return '<h2>Launch</h2><p class="stopped">Its settings can&#x27;t be used now.</p>'
    import campaign, outage   # the same
    st = home.state()
    try:
        out = outage.now(home, st, app)
        config = application.config
        writes = {name for name, one in config["jobs"].items() if name == "marketing" or set(one["makes"]) & set(config.get("outputs", {}))}   # who speaks to the public for it
        at, every = deploy.stands(home, st, application), st.items(app=app)
        planned = {item["id"] for one in campaign.found(home, st, app) for item, _ in one["posts"]}   # told of under their occasion
        posts, reports = [one for one in every if one["job"] in writes and one["kind"] != "item" and one["id"] not in planned], [one for one in every if one["job"] == "feedback"]
    finally:
        st.db.close()
    told = f'<div class="said" role="status">{e(said)}</div>' if said else ""
    part = lambda dot, name, state, body: f'<section class="part"><h3><span class="dot {dot}"></span>{name}<small>{e(state)}</small></h3>{body}</section>'
    # live
    now, last = at["live"], at["history"][0] if at["history"] else None
    where = f'<p><a href="{e(at["address"])}"{OUT}>{e(at["address"])}</a></p>' if at["address"] and now else ""
    form = lambda words, open_: (f'<details{" open" if open_ else ""}><summary>{words}</summary><form class="how" method="post" action="/deploy-how"><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="app" value="{e(app)}">'
                                 f'<label>Command <small>run on this computer with your own sign-ins</small><input type="text" name="command" maxlength="300" required spellcheck="false" autocapitalize="none" placeholder="npm run deploy" value="{e(at["command"] or at["guess"])}"></label>'
                                 f'<label>Address <small>where it can be seen; Nyx then watches it</small><input type="text" name="address" maxlength="300" spellcheck="false" autocapitalize="none" placeholder="https://" value="{e(at["address"])}"></label><button>Save</button></form></details>')
    new = "".join(f"<li>{e(one)}</li>" for one in at["waiting"][:8]) + (f'<li>and {len(at["waiting"]) - 8} more</li>' if len(at["waiting"]) > 8 else "")
    if at["runs"]:
        state_, dot, body = "going live now", "busy", '<p class="meta">Its tests are run first, then your command, then its address is asked.</p>'
    else:
        dot = {deploy.LIVE: "fine", deploy.REFUSED: "wrong", deploy.FAILED: "wrong", deploy.SILENT: "wrong", deploy.UNKNOWN: "skip"}.get(last["came"], "skip") if last else "skip"
        state_ = "not live yet" if not last else f'live since {moment(now["at"], short=True)}' if now and now["came"] == deploy.LIVE and last is now else {deploy.REFUSED: "the last try was held back", deploy.FAILED: "the last try failed", deploy.SILENT: "live, and its address does not answer", deploy.UNKNOWN: "how the last try ended is not known"}.get(last["came"], last["came"])
        press = button("deploy", token, "Put it live", "" if out else "go", f"Put commit {at['commit'][:7]} of {app} live", app=app, commit=at["commit"]) if at["command"] and at["waiting"] else ""
        body = (where + (f'<p>{"Not live yet" if now or last else "What goes live"}:</p><ul class="new">{new}</ul>' if new and at["command"] else "" if at["waiting"] else '<p class="meta">Everything that is built is live.</p>')
                + (f'<p class="closely">Changed since it was last live, and part of how it goes live: {e(", ".join(at["touched"]))}</p>' if at["touched"] else "")
                + (f'<p class="{"meta" if last["came"] == deploy.LIVE else "stopped"}">{e(last["why"])}</p>' if last and last["why"] and not (out and last["came"] == deploy.LIVE) else "") + press + form("How it goes live", not at["command"]))
        if last and last["words"] and last["came"] != deploy.LIVE:
            body += f'<details><summary>What the command wrote</summary><pre class="said">{e(last["words"])}</pre></details>'
        older = list({one["commit"]: one for one in reversed(at["history"]) if one["came"] == deploy.LIVE and one["commit"] != (now or {}).get("commit")}.values())[::-1][:3]
        if older and at["command"]:
            body += '<details><summary>Go back</summary><ul class="rows-of">' + "".join(f'<li class="agent-row"><b>{e(one["commit"][:7])}, live {e(moment(one["at"], short=True))}</b>{button("deploy", token, "Go back to it", "", f"Put commit " + one["commit"][:7] + " live again", app=app, commit=one["commit"])}</li>' for one in older) + "</ul></details>"
    if out and not at["runs"]:
        dot, state_ = "wrong", "down"
        body = went_down(token, app, out, bool(at["command"]) and not at["runs"]) + body
    live = part(dot, "Live", state_, body)
    # marketing
    job = application.config["jobs"].get("marketing")
    import opening   # here, not at the top: it reads the modules this one does
    if job is None and service.nyx.settings_folder(application.path, home.config / "apps").resolve() != opening.place(home, app).resolve():   # Nyx writes in no settings but those it keeps
        market = part("off", "Marketing", "off", '<p class="meta">Its settings are in a repository of their own. A job that writes posts is added there, in .nyx/app.toml.</p>')
    elif (ready_ := opening.account_ready(application))[0]:
        market = part("skip", "Marketing", "connected", f'<p><a href="{e(ready_[1])}"{OUT}>{e(ready_[1])}</a></p><p class="meta">An agent writes posts from what the application can do, and answers what people write there. Each waits for your yes, and then Nyx sends it.</p>'
                      + button("market-on", token, "Write the first post", "go", f"Switch on {ready_[0]} for {app}", app=app))
    elif job is None:
        market = part("off", "Marketing", "off", f'<p class="meta">An agent writes posts from what the application can do. Each one waits for your yes.</p><form class="how" method="post" action="/market"><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="app" value="{e(app)}">'
                      '<label>Your account <small>may stay empty: then posts are drafts</small><input type="text" name="posts" maxlength="150" spellcheck="false" autocapitalize="none" placeholder="https://x.com/name"></label><button>Write the first post</button></form>'
                      f'<p class="meta">Here you post them yourself. To have Nyx send them after your yes, connect the account under <a href="/?{e(urllib.parse.urlencode({"only": app, "view": "links"}))}">Connections</a>.</p>')
    else:
        waits, out = sum(one["status"] in service.OPEN for one in posts), sum(one["status"] == run.DONE and one["kind"] != "draft" for one in posts)
        listed = "".join(f'<li><a href="/?item={e(one["id"])}"><span class="dot"></span><b>{cut(entitled(home, one), 120, coded) or e(one["kind"])}</b><small>{e(one["status"])}</small></a></li>' for one in [one for one in posts if one["status"] not in (run.REJECTED, run.REFUSED)][-3:][::-1])   # what was turned down stays under Done
        market = part("fine" if job["enabled"] else "off", "Marketing", (f"{waits} waiting for you" if waits else f"{out} posted" if out else "on") if job["enabled"] else "switched off", f'<ul class="tasks">{listed}</ul>' if listed else '<p class="meta">Nothing is written yet.</p>' + (button("market-ask", token, "Write the first post", "go", f"Write the first post of {app}", app=app) if job["enabled"] else ""))
    could, let_ = opening.may_post(application), bounds_of(home, app)
    gone = "".join(f'<p class="meta">{e(output)} can&#x27;t post by itself now.</p>' + button("by-itself", token, "Ask me every time", "", f"{output}: ask me every time", app=app, output=output, on="no") for output, one in let_.items() if output not in could and not one.get("off"))
    market = market.removesuffix("</section>") + "".join(let_post(home, token, app, application, output) for output in opening.may_post(application)) + gone + (of_it(home, token, app) if at["address"] and now else "") + "</section>"
    # operations
    watched = service.addresses(home, app=app)
    rows = "".join(f'<li><span class="dot {"wrong" if one["down"] else "fine" if one["answered"] else "skip"}"></span><div><b>{e(one["address"])}</b><small>{e(service.uptime(one))}, last 7 days</small></div></li>' for one in watched)
    ops_ = part("wrong" if any(one["down"] for one in watched) else "fine" if watched else "skip", "Operations", "down" if any(one["down"] for one in watched) else "watched" if watched else "nothing to watch yet",
                f"<ul>{rows}</ul>{staying(home, token, app)}" if watched else '<p class="meta">Once it is live at an address, Nyx asks that address every five minutes and tells you when it is down.</p>')
    # what its users write
    said_, where_, does = [one for one in reports if one["status"] != run.REJECTED], opening.listens(config), opening.hands(home)
    if "feedback" in config["jobs"]:
        listed = "".join(f'<li><a href="/?item={e(one["id"])}"><span class="dot"></span><b>{cut(title_of(one), 120, coded)}</b><small>{e(one["status"])}</small></a></li>' for one in said_[-3:][::-1])
        users = part("fine" if config["jobs"]["feedback"]["enabled"] else "off", "Your users", f'{len(said_)} report{"" if len(said_) == 1 else "s"}' if config["jobs"]["feedback"]["enabled"] else "switched off", f'<ul class="tasks">{listed}</ul>' if listed else '<p class="meta">Nothing was reported yet. Nyx looks once an hour.</p>')
    elif service.nyx.settings_folder(application.path, home.config / "apps").resolve() != opening.place(home, app).resolve() or "planner" not in config["jobs"]:
        users = ""
    else:
        choose = ('<label>Where they write <select name="where">' + "".join(f'<option value="{e(one)}">{e(config["sources"][one]["location"])}</option>' for one in where_) + "</select></label>") if where_ else \
            '<label>Where they write <small>the issues of a project at GitHub, or a feed</small><input type="text" name="where" maxlength="150" required spellcheck="false" autocapitalize="none" placeholder="https://github.com/you/shop/issues"></label>'
        with_ = " and the figures of your accounts" if opening.counts(config) else ""
        users = part("off", "Your users", "off", f'<p class="meta">What users write is sorted into reports, and what they need is planned as work. Nothing of it is built or merged without your own yes.</p><form class="how" method="post" action="/listen"><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="app" value="{e(app)}">{choose}'
                     + (f'<label class="tick"><input type="checkbox" name="leave" value="yes" required><span>{e(spoken_of(does["outside"]))} may read what they write <small>It plans and builds what they need, so their words{with_} leave this computer, through your own sign-in.</small></span></label>' if does["outside"] else "") + "<button>Turn it into work</button></form>")
    left = passed_over(home, config)
    users = users.removesuffix("</section>") + left + "</section>" if users else part("skip", "Your users", "", left) if left else ""
    return f'<h2>Launch</h2>{told}<div class="launch">{live}{market}{occasion(home, token, app, config)}{ops_}{users}</div>'


def occasion(home, token, app, config):
    """One occasion told at every account at once: the form that asks for its posts, and then each post as it is sent, with the time it is for and its own yes."""
    import campaign, connect, links   # here, not at the top: they read the modules this one does
    def called_(output):
        """An account by its network's own name, and by its output's too where that says more."""
        network = links.network_of(config["outputs"][output]) if output in config["outputs"] else ""
        title = links.TITLES.get(network, connect.NETWORKS.get(network, {}).get("title", output).removesuffix(", by hand"))
        return title if output == network or title == output else f"{title}, {output}"
    places, now = campaign.accounts(config), datetime.datetime.now()
    if not places or not config["jobs"]["marketing"]["enabled"]:
        return ""
    st = home.state()
    try:
        told = [one for one in campaign.found(home, st, app) if not one["posts"] or any(item["status"] != run.REJECTED for item, _ in one["posts"])]   # one of which every post was turned down is none
        times = {item["id"]: st.not_before(item["id"], run.agreed(config, item)) for one in told for item, _ in one["posts"]}
        demoted = st.demoted(app)
    finally:
        st.db.close()
    shown, asked = "", {one["id"]: one["state"] for one in service.asks(home, app=app)}
    for number, one in enumerate(told):
        rows = ""
        for item, at in one["posts"]:
            item, by_hand = service.shown(item), config["outputs"][item["kind"]]["connector"] == service.nyx.BY_HAND
            sent, due = service.sending(home, item), at if at > now.timestamp() else None
            when = datetime.datetime.fromtimestamp(times[item["id"]] or at)
            mode = service.nyx.mode_now(config["jobs"]["marketing"]["mode"], demoted.get("marketing"))
            stands = f"kept while its job is in {mode}" if item["status"] == run.HELD and times[item["id"]] and mode in ("shadow", "draft") else f"goes out {when:%b %-d, %H:%M}" if item["status"] == run.HELD and times[item["id"]] else "yours to post" if item["status"] == run.YOURS else "posted" if item["status"] == run.DONE else f"for {when:%b %-d, %H:%M}" if item["status"] == run.WAITING else item["status"]
            yes = ""
            if item["status"] == run.WAITING:
                hidden = "".join(f'<input type="hidden" name="{name}" value="{e(value)}">' for name, value in (("token", token), ("id", item["id"]), ("fingerprint", item["fingerprint"]), ("view", "launch"), ("of", app)))
                time_ = "" if by_hand else f'<input type="hidden" name="timed" value="yes"><input type="datetime-local" name="at" required value="{f"{when:%Y-%m-%dT%H:%M}" if due else ""}" aria-label="When it goes out at {e(called_(item["kind"]))}">'
                yes = "" if sent is None and not by_hand else f'<form class="later" method="post" action="/approve">{hidden}{time_}<button class="go" aria-label="Approve the post for {e(called_(item["kind"]))}">{"Approve" if by_hand else "Approve for this time"}</button></form>'
            why = f'<p class="meta">{e(item["reason"])}</p>' if item["status"] not in (run.DONE, run.YOURS) and ("anew" in item["reason"] or item["status"] in (run.REFUSED, run.UNKNOWN) or "is down" in item["reason"]) else ""
            worded = [(name[:1].upper() + name[1:], words) for name, words in service.worded(config["outputs"][item["kind"]], {name: value for name, value in item["content"].items() if name != "picture"})] if by_hand else []
            copied_ = "".join(f'<h4>{e(name)}</h4><pre class="sent copy">{e(words)}</pre>' for name, words in worded)
            rows += f'<details{" open" if item["status"] == run.WAITING else ""}><summary>{e(called_(item["kind"]))} <small>{e(stands)}</small></summary>{copied_ + pictured(item) if by_hand else letter(item, sent).partition("</h3>")[2] if sent else fields(item["content"])}{why}{yes}<p><a href="/?item={e(item["id"])}">Edit or reject</a></p></details>'
        if not one["posts"]:
            rows = f'<p class="meta">{"Its posts are being written." if asked.get(one["id"]) in ("waiting", "working") else "No post came of it."}</p>'
        rows += f'<p class="meta">Nothing was written for {e(", ".join(map(called_, one["missing"])))}.</p>' if one["missing"] else ""
        body = f'<h4>{cut(one["about"], 120)} <small>{datetime.datetime.fromtimestamp(one["starts"]):%b %-d, %H:%M}</small></h4>{rows}'
        shown += body if number == 0 else f'<details><summary>{e(shortly(one["about"], 80))}</summary>{rows}</details>'
    first = (now + datetime.timedelta(days=1)).replace(hour=9, minute=0)
    form = (f'<details{"" if told else " open"}><summary>{"Plan another" if told else "Plan it"}</summary><p class="meta">One post is written for each account: {e(", ".join(map(called_, places)))}. You approve each, and it goes out at its time. They hold back while it is down, and once you take one of them back.</p>'
            f'<form class="how" method="post" action="/occasion"><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="app" value="{e(app)}"><label>What it is about<textarea name="about" maxlength="{campaign.ABOUT}" required rows="3"></textarea></label>'
            f'<label>When <input type="datetime-local" name="at" required value="{first:%Y-%m-%dT%H:%M}"></label><button>Write the posts</button></form></details>')
    waits = sum(item["status"] == run.WAITING for one in told for item, _ in one["posts"])
    return f'<section class="part"><h3><span class="dot {"needs" if waits else "fine" if told else "off"}"></span>Launch day<small>{f"{waits} waiting for you" if waits else "posted" if told and all(one["posts"] and all(item["status"] == run.DONE for item, _ in one["posts"]) for one in told) else "planned" if told else "not planned"}</small></h3>{shown}{form}</section>'


def searching(home, app, words, kind):
    """The field that finds words again in what Nyx keeps, and what was found: each with what it is, its date, how it stands and the line where the words are. Of every application, where `app` is ""."""
    import search   # here, not at the top: it reads the modules this one does
    answer = search.found(home, words, app or None, kind if kind in search.KINDS else "")
    wanted, (head, left) = search.typed(answer["words"])[0], search.told(answer)
    def lit(text):
        """Words from the record with what was looked for marked in them, every part escaped."""
        out, at = "", 0
        for start, end in search.spots(text, wanted):
            out, at = out + e(text[at:start]) + f"<mark>{e(text[start:end])}</mark>", end
        return out + e(text[at:])
    def row(one):
        where = chief_at(one["app"], turn=one["id"]) if one["kind"] == "talk" else "/?" + urllib.parse.urlencode({"ask" if one["kind"] == "asked" else "item": one["id"]})
        title = shortly(one["title"], 120)
        by = f'<small>{e(one["by"])} wrote</small> ' if one["by"] else f'<small>{e(one["said"])}</small> ' if one["said"] else ""   # whose words they are, in front of them
        line = f'<p>{by}{lit(one["line"])}</p>' if search.says_more(one, title, wanted) else ""
        small = " · ".join(filter(None, (search.ONE[one["kind"]], moment(one["at"]), one["stands"], "" if app else one["app"], search.OUTSIDE if one["outside"] and not one["by"] else "")))
        return f'<li>{"" if line else by}<a href="{e(where)}">{lit(title)}</a>{line}<small>{e(small)}</small></li>'
    kinds = "".join(f'<option value="{name}"{" selected" if name == kind else ""}>{e(label)}</option>' for name, label in {"": "Everything", **search.KINDS}.items())
    others = f'<p class="meta"><a href="{e("/?" + urllib.parse.urlencode({"only": "", "view": "search", "words": words, "kind": kind}))}">Search all projects</a></p>' if app and len(run.applications(home)) > 1 else ""
    return (f'<h2>{e(f"Search in {app}" if app else "Search in all projects")}</h2><form class="search" action="/" role="search"><input type="hidden" name="view" value="search">'
            f'<input type="text" name="words" value="{e(answer["words"])}" aria-label="Words to find" placeholder="Words to find"><select name="kind" aria-label="What to look through">{kinds}</select><button class="go">Search</button></form>'
            f'<p class="meta" role="status">{e(head)}</p>' + (f'<ul class="found">{"".join(map(row, answer["shown"]))}</ul>' if answer["shown"] else "") + "".join(f'<p class="meta">{e(line)}</p>' for line in left) + others)


def of_it(home, token, app):
    """The newest picture Nyx took of the live page, for a post to use, and the press that takes another."""
    import pictures   # here, not at the top: it reads the modules this one does
    names, taking = pictures.taken(home, app), pictures.TAKING.get(app, "")
    last = f'<figure class="shot"><img src="/picture?{e(urllib.parse.urlencode({"app": app, "name": names[0]}))}" alt="The live page as it was when this was taken"><figcaption>{e(names[0])}</figcaption></figure>' if names else ""
    told = "One is being taken." if taking == "busy" else f"The last one could not be taken: {taking}." if taking else ""
    return (f'<details class="let"><summary>A picture of it <small>{"posts may use it" if names else "none yet"}</small></summary><p class="meta">A post can show the live page as it is now. Every post with a picture waits for your yes.</p>{last}'
            + (f'<p class="meta">{e(told)}</p>' if told else "") + ("" if taking == "busy" else f'<form class="how" method="post" action="/picture-take"><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="app" value="{e(app)}"><label>Which page <small>may stay empty: then the first one</small><input type="text" name="page" maxlength="500" spellcheck="false" autocapitalize="none" placeholder="/#sample"></label><button aria-label="{e(f"Take a picture of {app}")}">Take a picture of it</button></form>') + "</details>")


def bounds_of(home, app):
    """What each account of an application may post without a yes, as run.autopost tells it."""
    st = home.state()
    try:
        return run.autopost(home, st, app)
    finally:
        st.db.close()


def let_post(home, token, app, application, output):
    """What one account may post without a yes: the owner's own bounds, set with one press and taken back with another, and how far the jobs are from earning it."""
    import opening   # here, not at the top: it reads the modules this one does
    nyx, bounds = service.nyx, bounds_of(home, app).get(output)
    grant, off = (home.host() or {}).get("applications", {}).get(app, {}), bool(bounds and bounds.get("off"))
    bounds = None if off else bounds
    table, set_ = application.config["outputs"][output], bounds or {}
    least, most = nyx.AUTO_AFTER
    st = home.state()
    try:
        makers = st.makers()
        rows = []
        for job in [job for job in opening.may_post(application)[output] if application.config["jobs"][job]["mode"] in ("approve", "alone")]:
            latest = next((makers.get(one["id"]) for one in sorted(st.items(app=app), key=lambda one: -one["changed"]) if one["job"] == job and one["kind"] == output and makers.get(one["id"])), None)
            rows.append((job, run.earned(st, application.config, job, latest, output) or 0 if latest else 0, "U" in nyx.risks(application.config["jobs"][job], application.config)))
        unseen = bounds is not None and run.fallen(st, application.config, run.own_addresses(home.host(), app)) is None
    finally:
        st.db.close()
    after = set_.get("after", nyx.ALONE_AFTER)
    counted = "".join(f"<li>{e(job)}: {min(count, takes)} of {takes} approved in a row</li>" for job, count, answers in rows for takes in [max(after, nyx.ALONE_AFTER if answers else 0)])
    fields = (f'<label>Posts by itself after this many in a row that you approved unchanged<input type="number" name="after" min="{least}" max="{most}" value="{after}" required></label>'
              f'<label>At most this many a day<input type="number" name="a_day" min="{nyx.AUTO_A_DAY[0]}" max="{nyx.AUTO_A_DAY[1]}" value="{set_.get("a_day", nyx.ALONE_A_DAY)}" required></label>'
              f'<label>Only between <small>may stay empty</small><input type="text" name="hours" maxlength="11" placeholder="08:00-20:00" value="{e(set_.get("hours", ""))}"></label>'
              f'<label>Always ask me about <small>words, with commas between; money, law, health, children and threats always are</small><input type="text" name="never" maxlength="500" value="{e(", ".join(set_.get("never", [])))}"></label>'
              f'<label class="tick"><input type="checkbox" name="replies" value="yes"{" checked" if set_.get("replies") else ""}><span>Answer people too <small>who write to this account, after {nyx.ALONE_AFTER} approved in a row at least, and never about the words above</small></span></label>')
    older = not off and grant.get("alone") == "open" and table.get("alone") is True
    state_ = "waits: nothing has told lately that your address is up" if unseen else "on, within your bounds" if bounds is not None else "on, by the application's own settings" if older else "off: every post waits for your yes"
    return (f'<details class="let"><summary>{e(output[:1].upper() + output[1:])} posts by itself <small>{e(state_)}</small></summary><p class="meta">{e(table["location"])}. A post by itself links to your own addresses alone, names nobody, and waits for you while your application is down. One that you take back ends it until it is earned again.</p>{f"<ul class=meta>{counted}</ul>" if bounds is not None else ""}'
            f'<form class="how" method="post" action="/by-itself"><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="app" value="{e(app)}"><input type="hidden" name="output" value="{e(output)}">{fields}<button name="on" value="yes">{"Save" if bounds is not None else "Let it post within these"}</button></form>'
            + (button("by-itself", token, "Ask me every time", "", f"{output}: ask me every time", app=app, output=output, on="no") if bounds is not None or older else "") + "</details>")


def links_view(home, token, app, said=""):
    """Where an application is connected to, for its owner: each network with its account or the form that connects one, and the way to who builds it and who writes about it."""
    import connect   # here, not at the top: they read the modules this one does
    import links
    told = f'<div class="said" role="status">{e(said)}</div>' if said else ""
    application = run.applications(home).get(app)
    if application is None or application.config is None:
        return '<h2>Connections</h2><p class="stopped">Its settings can&#x27;t be used now.</p>'
    words = lambda text: re.sub(r"https://[^\s,;:()]*[^\s,;:().]|http://127[0-9.:]+/nyx", lambda one: f'<a href="{one[0]}"{OUT}>{one[0]}</a>' if one[0].startswith("https") else f"<code>{one[0]}</code>", e(text))
    found, hidden = links.rows(home, app), lambda **fields: "".join(f'<input type="hidden" name="{name}" value="{e(value)}">' for name, value in {"token": token, "app": app, **fields}.items())
    drawn = ""
    for one in found:
        going, accounts = one["going"], one["accounts"]
        state_ = "connecting" if going.get("state") == "busy" else ("you post by hand" if one["by_hand"] else "not connected") if not accounts else "by hand" if one["by_hand"] else "connected" if all(each["ok"] for each in accounts) else "needs you"
        dot = {"connecting": "busy", "connected": "fine", "by hand": "fine", "needs you": "needs"}.get(state_, "off")
        body = "".join(f'<p><a href="{e(each["place"])}"{OUT}>{e(each["place"])}</a><br><small class="meta">{"" if each["said"] == state_ else e(each["said"])}</small></p><div class="both">'
                       + (button("link-try", token, "Check it", "", f"Check {each['place']}", app=app, output=each["output"], kind=each["kind"]) if each["held"] else "")
                       + (button("link-off", token, "Stop writing for it" if one["by_hand"] else "Disconnect", "", f"Disconnect {each['place']}", app=app, output=each["output"], kind=each["kind"]) if each["held"] or one["by_hand"] else "") + "</div>" for each in accounts)
        if one["note"]:
            body += f'<p class="meta">{e(one["note"][:1].upper() + one["note"][1:])}.</p>'
        if going.get("state") == "busy":
            body += f'<p>{e(going["said"])}.</p>' + (f'<p><a class="chip" href="{e(going["page"])}"{OUT}>Sign in at {e(one["title"])}</a></p>' if going["page"] else "")
        elif going.get("state") == "failed":
            body += f'<p class="stopped">Not connected: {e(going["said"])}</p>'
        elif going.get("state") == "left":
            body += f'<p class="meta">{e(going["said"][:1].upper() + going["said"][1:])}.</p>'
        about = f'<p class="meta">{words(one["needs"])}.</p>' + (f'<p class="meta">{words(one["terms"][:1].upper() + one["terms"][1:])}.</p>' if one["terms"] else "")
        if going.get("state") != "busy" and (not accounts or not all(each["ok"] for each in accounts)):
            if one["by_hand"]:
                form_ = about + button("link", token, "Write posts for it", "", f"Write posts for {one['title']}", app=app, network=one["network"])
            else:
                fields = "".join(f'<label>{e(label)}<input type="text"{" class=secret" if secret else ""} name="{name}" maxlength="{links.LONGEST}" autocomplete="off" spellcheck="false" autocapitalize="none" value="{"" if secret else e(going.get("address", ""))}"{"" if name == "own" and one["network"] == "x" else " required"}></label>' for name, label, secret in one["fields"])
                form_ = about + f'<form class="how" method="post" action="/link" autocomplete="off">{hidden(network=one["network"])}{fields}<button>Connect</button></form>'
            body += ("<h4>Connect it again</h4>" if accounts else "") + form_
        drawn += f'<li><details{" open" if going else ""}><summary><span class="dot {dot}"></span><b>{e(one["title"][:1].upper() + one["title"][1:])}</b><small>{e(state_)}</small></summary><div class="task">{body}</div></details></li>'
    ticks = "".join(f'<label class="tick"><input type="checkbox" name="net.{name}" value="yes"{" checked" if name in links.offered(home, app) else ""}><span>{e(links.TITLES.get(name, connect.NETWORKS[name]["title"]))}</span></label>' for name in links.ORDER)
    to = lambda view: "/?" + urllib.parse.urlencode({"only": app, "view": view})
    return (f'<h2>Connections</h2>{told}<p class="meta">A key you type here is kept encrypted on this computer, once the network says it belongs to the account. Each post waits for your yes until you say otherwise under <a href="{e(to("launch"))}">Launch</a>.</p>'
            f'<ul class="tasks nets">{drawn}</ul><details><summary>Choose the networks</summary><form class="how" method="post" action="/links">{hidden()}{ticks}<button>Save</button></form></details>'
            f'<p class="meta">Which AI does which work is under <a href="{e(to("team"))}">Team</a>, where your users write and what is watched under <a href="{e(to("launch"))}">Launch</a>, and every AI of this computer under <a href="/?view=connections">Setup</a>.</p>')


LEAVES = ("It runs outside this computer. Ticked, this leaves with its work, from its next asking on: the reasons people gave with their verdicts on this application's jobs, and lessons drawn from them, each only once you had it told. "
          "Never one learned from strangers' words or private data, never one that holds a key or a mail address, never your notes. No engine outside this computer is told them without a tick of its own. "
          "The tick goes by the engine's name: whatever program, address or model host.toml has under that name when a piece of work begins is told them.")


def team_view(home, token, app, said=""):
    """Who does what for an application now: each job with the engine that does it and the one Nyx would take, and how many tasks are built side by side. One press writes all of it."""
    import decide   # here, not at the top: it reads the modules this one does
    import staff
    told = f'<div class="said" role="status">{e(said)}</div>' if said else ""
    application, host = run.applications(home).get(app), home.host() or {}
    if application is None or application.config is None:
        return '<h2>Team</h2><p class="stopped">Its settings can&#x27;t be used now.</p>'
    found, known, grant = staff.suggested(home, app), staff.records(home, app), host.get("applications", {}).get(app, {})
    rows, builders = "", False
    for job, one in found.items():
        now, offered = grant.get("engines", {}).get(job, ""), [(name, "") for name in one["could"]]
        gone = lambda kept, among: [(kept, f"{spoken_of([kept])}, not available now")] if kept and kept not in [name for name, _ in among] else []   # what is set stays what is chosen, whatever can be asked at this moment
        builds = staff.builds(application.config, job)
        builders = builders or builds
        by = by_engine(home, app, application.config, job) or "nobody can now"
        does_ = f"{one['why']}." if one["engine"] else "No engine that is connected may do this."
        kept = "; ".join(f"{spoken_of([name])} so far: {staff.said(known[name])}" for name in one["could"] if name in known) if builds else ""
        only = len(offered) < 2
        choice_ = f'<span class="only">{e(by)}</span>' if only and not now else picked("job." + job, [("", "Nyx chooses" if now else f"Nyx chooses: {by}"), *offered, *gone(now, offered)], now, one["engine"])
        first = "The only one that can." if only and one["engine"] else f"Suggested: {spoken_of([one['engine']])}, {does_}" if one["engine"] else does_
        rows += f'<label><b>{e(job.replace("-", " "))}</b><small>{e(application.config["jobs"][job]["purpose"])}</small>{choice_}<small>{e(first)}{e(" " + kept + "." if kept else "")}</small></label>'
        if builds and (len(offered) > 1 or grant.get("spare", {}).get(job)):
            rows += f'<label><b>{e(job.replace("-", " "))}, second</b><small>takes over the tasks the plan calls hard, and what the first can&#x27;t finish</small>{picked("spare." + job, [("", "Nobody"), *offered, *gone(grant.get("spare", {}).get(job, ""), offered)], grant.get("spare", {}).get(job, ""), one["spare"])}</label>'
    far = lambda name: host.get("engines", {}).get(name, {}).get("runs") == "outside"
    let = grant.get("lessons", [])
    for name in dict.fromkeys([*(name for one in found.values() for name in one["could"] if far(name)), *let]):
        leaves = (LEAVES + ("" if application.config["visibility"] == "public" else " This application is private, so its own code counts as private data, and nothing goes.") if far(name)
                  else "host.toml names it here and lists no such engine outside this computer, so the tick changes nothing.")
        rows += (f'<input type="hidden" name="offered.{e(name)}" value="{"on" if name in let else "off"}">'   # how the box stood: a browser sends nothing for an empty one
                 f'<label class="tick"><input type="checkbox" name="lessons.{e(name)}" value="yes"{" checked" if name in let else ""}><span><b>Lessons to {e(name)}</b><small>{e(leaves)}</small></span></label>')
    chief, chiefs = grant.get("chief", ""), [(name, "") for name, table in staff.ready(home).items() if staff.judges(table)]
    if chief and chief not in dict(chiefs):
        chiefs.append((chief, f"{spoken_of([chief])}, not available now"))
    if chief and len(chiefs) > 1:
        rows += f'<label><b>chief</b><small>approves plans, reviews and merges changes</small>{picked("chief", chiefs, chief, "")}</label>'
    if builders and any(table["runs"] == "outside" for table in staff.ready(home).values()):
        most = service.nyx.TASKS_AT_ONCE
        rows += f'<label><b>Tasks at the same time</b><small>as many as the plan has that need nothing of each other, and this computer has room for; about {staff.together()} here. Each is an agent of its own. A model on this computer takes one at a time.</small>{picked("at_once", [(str(number), f"up to {number}" if number > 1 else "one") for number in range(1, most + 1)], str(grant.get("at_once", 1)), str(staff.together()))}</label>'
    return f'<h2>Team</h2>{told}<p class="meta">Which engine does which work. A change holds from the next piece of work on.</p><form class="staff how" method="post" action="/team"><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="app" value="{e(app)}">{rows}<button>Save</button></form>'


def brief(one):
    """How a piece of work stands, in a few words: what the owner is asked for, or who has it."""
    if one.group == "done" and len(one.items) == 1 and one.items[0]["content"].keys() == {"title", "report"} and one.items[0]["status"] == run.REJECTED:
        return one.how.replace(run.REJECTED, "answered by you", 1)
    if one.group != "needs":
        return f"{one.who} · {one.how}"
    waiting = [item for item in one.items if item["status"] in service.OPEN]
    if waiting and all(item["kind"] == "item" and item["content"].keys() == {"title", "report"} for item in waiting):
        return "Yours to answer"
    plans, changes = (sum(item["kind"] == kind for item in waiting) for kind in ("item", "pull-request"))
    if plans and one.ask and len(waiting) == plans:
        return "Plan ready to approve"
    if changes and len(waiting) == changes:
        return "Change ready to review" if changes == 1 else f"{changes} changes ready to review"
    if waiting and all(item["status"] == run.YOURS for item in waiting):
        return "Ready for you to post"
    if waiting and all(item["kind"] not in service.nyx.PROPOSALS and item["kind"] != "item" and item["status"] == run.WAITING for item in waiting):
        return "Ready to approve"
    return one.how


def moves(work):
    """Whether something is under way among these pieces of work, so that a page that lists them is kept current, whatever is open on it."""
    return any(one.building or one.group == "working" and (one.place[0] == 0 or bool(one.ask) and one.ask["state"] == "waiting") for one in work or ())


def under_way(home, one):
    """What is being done for a piece of work that is at work: who does it, for how long, how long it took before where that is known, and what comes next, so that its owner knows whether to wait. "" for any other."""
    if one.group != "working" or one.place[0] != 0:
        return ""
    app = one.ask["app"] if one.ask else one.items[0]["app"] if one.items else ""
    at_it = service.at_work(service.doing(home), app, one.who) or {}
    since, reads = at_it.get("since"), at_it.get("review")   # `reads` is the job that reads the change before it is proposed
    st = home.state()
    try:
        before = [run_["took"] for run_ in st.last_runs(app, one.who, 5) if run_["came"] == "worked" and run_["took"] is not None]
    finally:
        st.db.close()
    config = service.settings(run.applications(home), app)
    makes = config["jobs"].get(one.who, {}).get("makes", ()) if config else ()
    engine = by_engine(home, app, config, reads or one.who, () if reads else sorted({*(at_it.get("with") or {}).values()}))
    import decide   # here, not at the top: it reads the modules this one does
    chief = decide.chief_of(home.host(), app)
    does, then = ((f"is reading the change that {one.who} made", "Nothing to do now. What it finds wrong is told with the change.") if reads
                  else ("is checking whether the goal was reached", "All tasks are merged. It runs the tests on the main branch and looks at the result as a whole.") if one.who == "chief" and one.how == "checks the goal"
                  else ("is reading what waits", "Nothing to do now. What it approves goes on by itself, and you are asked only what it can't decide.") if one.who == "chief" and one.how.startswith("reviews")
                  else ("is reading the project and writing the plan", "Nothing to do now. The chief approves the tasks, and asks you only what it can't decide." if chief else "Nothing to do now. The tasks appear here, and none is built before you approve them.") if "item" in makes and not one.items
                  else ("is building", "Nothing to do now. The chief reviews each change, and asks you only what it can't decide." if chief else "Nothing to do now. Each change appears here for you to review.") if "pull-request" in makes else ("is at work on it", "Nothing to do now. What it makes appears here."))
    makes_change = "pull-request" in makes
    told = service.outputs(home, app, one.who, running=True, most=1) if makes_change and since is not None else []
    name = told[0]["name"] if told and told[0]["live"] and told[0]["at"] >= since else ""   # one left by a run that died is not this run's
    said = service.output(home, app, name) if name else None
    begun = at_it.get("review since", since)
    for_ = "" if begun is None else " · just begun" if time.time() - begun < 60 else f" · {took(max(90, time.time() - begun))}"
    return (f'<div class="at-it" role="status"><p><span class="dot busy"></span><b>{e(reads or one.who)}</b>{f" ({e(engine)})" if engine else ""} {does}{for_}</p>'
            f'{f"<p>Now {e(held)}: it goes on by itself.</p>" if (held := service.no_room(home, app)) else ""}<p class="meta">{then}{f" Last time it took {took(before[-1])}." if before and not reads else ""}</p>{so_far(service.touched(home, app, name) if name else None, said)}</div>')


def by_engine(home, app, config, job, at_it=()):
    """Which engine does this job, as a person calls it, and whether it is on this computer; "" where that can't be told. `at_it` names those that are at work on its tasks now, where that is known."""
    host = home.host() or {}
    if not config or job not in config["jobs"]:
        return ""
    names = [name for name in at_it if name in host.get("engines", {})]
    if not names:
        st = home.state()
        try:
            names = [name for name in [service.engine_of(engines.available(host, home), job, config, host, st, app)["engine"]] if name]
        finally:
            st.db.close()
    return " and ".join(spoken_of([name]) + (", on this computer" if host["engines"][name]["runs"] == "local" else "") for name in names)


def so_far(files, said):
    """What an agent at work did up to now: the files it changed, as git tells, its last step, and all it said, folded."""
    lines = [line for line in (said["text"] if said else "").splitlines() if line.strip()]
    counts = f'<span class="add">+{files["added"]}</span> <span class="cut">−{files["removed"]}</span>' if files and files["added"] is not None else ""
    changed = (f'<p class="files"><b>{files["files"]} file{"" if files["files"] == 1 else "s"} changed so far</b> {counts}<br>'
               f'<small>{", ".join(map(e, files["paths"]))}{" and others" if files["files"] > len(files["paths"]) else ""}</small></p>') if files else ""
    return ((f'<p class="step">{cut(lines[-1].removeprefix("· "), 160)}</p>' if lines else "") + changed
            + (f'<details><summary>Every step so far <small>{len(lines)}</small></summary><pre class="said live">{e(said["text"])}</pre></details>' if len(lines) > 1 else ""))


def made_of(plan, items):
    """The changes made of a plan that still count: one that was sent back is to be made anew, so it is none."""
    return [item for item in items if item["kind"] == "pull-request" and item["content"].get("for") == plan["id"] and not (item["reason"] or "").startswith((service.SENT_BACK, service.HAD_AGAIN))]


def way_of(one, chief=False):
    """The way of what was asked, from its goal to its merge, with where it stands now: what is told is what Nyx's record holds of it."""
    plans, changes = ([item for item in one.items if item["kind"] == kind] for kind in ("item", "pull-request"))
    if not one.ask or not (plans or changes) and (one.group != "working" or one.items):
        return ""
    waiting = sum(item["status"] in service.OPEN for item in plans)
    kept = [item for item in plans if item["status"] == run.DONE]
    merged = sum(item["status"] == run.DONE for item in changes)
    left = sum(not made_of(item, changes) for item in kept)   # approved, and no change made of it yet
    review = sum(item["status"] in service.OPEN for item in changes)
    if one.group == "done" and not merged:   # it ended before anything of it was merged: its steps would promise what never comes
        return ""
    at = 2 if one.building and one.group == "working" else 1 if waiting or not plans and not changes else 3 if review else 2 if left and one.group != "done" else 4
    checked = one.who == "chief" and one.how.startswith(("goal reached", "checks the goal", "could not check")) or one.how == "Goal not reached yet" or chief and one.group != "done"   # only where somebody looks at the whole is that a step
    if at == 4 and one.how.startswith("goal reached"):
        at = 5
    needs = [item.get("need") or {} for item in plans if item["status"] in service.OPEN]
    has = "ready for you" if any(need.get("yours") for need in needs) else "with the chief" if any(need.get("chief") for need in needs) else "waiting"
    now = {1: has if plans else "being written", 2: f"{len(kept) - left} of {len(kept)} built", 3: "with the chief" if one.who == "chief" else f"{review} waiting for you", 4: {"checks the goal": "being checked", "Goal not reached yet": "not reached yet"}.get(one.how, "") if checked else "", 5: ""}[at]
    steps = "".join(f'<li class="{"past" if number < at else "now busy" if number == at and one.group == "working" and one.place[0] == 0 else "now" if number == at else "next"}"{" aria-current=step" if number == at else ""}><strong>{name}</strong>{f"<small>{e(now)}</small>" if number == at and now else ""}</li>'
                    for number, name in enumerate(("Goal", "Plan", "Build", "Review", *(["Result"] if checked else []))))
    return f'<ol class="way-of" aria-label="How far it is">{steps}</ol>'


def tasks_of(one, inbox, item, waits):
    """The tasks of an asking, each with how it stands: (what is drawn, the ids it tells of). `waits` says of a task what it waits for. A task whose change is there leads to that. ("", set()) where it has fewer than two."""
    plans, place, over = [], {}, set()
    for each in sorted((each for each in one.items if each["kind"] == "item"), key=lambda each: (each["made"], each["id"])):
        at = place.get(each["id"][:8], (each["made"], each["id"]))
        if each["status"] == run.REPLACED:   # the one that was made in its stead stands where it stood
            place[each["reason"].removeprefix("item ").partition(" ")[0]] = at
            over.add(each["id"])
        else:
            plans.append((at, each))
    plans = [each for _, each in sorted(plans, key=lambda one: one[0])]
    if not one.ask or len(plans) < 2:
        return "", set()
    yours, rows, shown = {each["id"] for each in inbox if each["need"]["yours"]}, [], over
    building = next((each["id"] for each in plans if each["status"] == run.DONE and not waits.get(each["id"]) and not made_of(each, one.items)), "") if one.building else ""   # they are taken in their order
    for plan in plans:
        change = max(made_of(plan, one.items), key=lambda each: each["made"], default=None)
        about = change or plan
        shown |= {plan["id"], about["id"]}
        dot, state = (("fine", "merged") if change and change["status"] == run.DONE else ("needs", "review" if change else "approve") if about["id"] in yours
                      else ("busy", "building") if plan["id"] == building else ("skip", "to do") if not change and plan["status"] == run.DONE else ("skip" if about["status"] in service.OPEN else "", about["status"]))
        here = item is not None and item["id"] in (plan["id"], about["id"])
        held = "" if here else waits.get(plan["id"], "")   # a sentence, which goes under the title, not beside it
        if held.endswith(("no pull request was made for it yet", "its pull request is not merged yet")) and any(f"waits for {title_of(other)[:80]!r}: " in held for other in plans):
            held = ""   # it waits for one above it in this very list, which is taken in its order
        rows.append(f'<li class="{"on" if here else ""}"><a href="/?item={e(about["id"])}"{" aria-current=true" if here else ""}><span class="dot {dot}"></span><b>{cut(title_of(plan), 120, coded)}</b><small{" class=held" if held else ""}>{e(held or state)}</small></a></li>')
    return f'<ol class="tasks">{"".join(rows)}</ol>', shown


ANEW = "\n\nMake this plan anew. What should be different: "   # between an asking and what its owner wants different of its plan


def task(content, told=()):
    """One planned task as a person reads it, without the fields `told` beside it already: what is done, when it is done, where, how it is tested and what could go wrong; then every other field it holds, since a yes is to all of it."""
    left = {name: value for name, value in content.items() if name not in told and not (name == "title" and isinstance(value, str) and len(value) <= 120)}   # a longer title is cut above it
    def part(name, label):
        value = left.pop(name, None)
        if value in (None, "", []):
            return ""
        many = isinstance(value, list) and all(isinstance(one, str) for one in value)
        if not many and not isinstance(value, str):
            left[name] = value
            return ""
        return f"<h4>{e(label)}</h4>" + ("<ul>" + "".join(f"<li>{coded(one)}</li>" for one in value) + "</ul>" if many else f"<p>{coded(value)}</p>")
    drawn = "".join(part(name, label) for name, label in (("why", "Why"), ("spec", "What changes"), ("done", "Done when"), ("test", "Its test"), ("files", "Files"), ("after", "After"), ("risks", "Risks")))
    return f'<div class="task">{drawn}{fields(left) if left else ""}</div>'


def awaited(one, inbox):
    """The plans of an asking that one yes can take together: [] where fewer than two wait."""
    ids = {item["id"] for item in one.items if item["kind"] == "item"}
    plans = [item for item in inbox if item["id"] in ids and item["need"]["yours"] and any(option["label"] == service.APPROVE for option in item["need"]["options"])]
    return plans if one.ask and len(plans) > 1 else []


def all_of(token, one, inbox):
    """One yes to every plan of an asking that waits for one, each to the content that stands here, or words for what should be different; "" where fewer than two wait. Each can still be answered by itself, at its own address."""
    plans = awaited(one, inbox)
    if not plans:
        return ""
    plans.sort(key=lambda item: (item["made"], item["id"]))
    last = one.ask.get("last", one.ask)   # the round whose plans wait
    why = lambda item: f'<small>{e(str(item["content"]["why"])[:300])}</small>' if item["content"].get("why") else ""
    careful_ = lambda item: "".join(f'<p class="closely">{coded(item["need"]["note"])}</p>' if item["need"]["note"] else "")
    rows = "".join(f'<li><details><summary><span class="no">{at}</span><b>{cut(title_of(item), 160, coded)}</b>{why(item)}</summary>{careful_(item)}{task(item["content"], ("why",) if isinstance(told := item["content"].get("why"), str) and len(told) <= 300 else ())}<div class="task">{another_way(token, item, "Change this task", last["id"]) if any(option["label"] == service.INSTEAD for option in item["need"]["options"]) else ""}<p><a href="/?item={e(item["id"])}">Answer this one by itself</a></p></div></details></li>' for at, item in enumerate(plans, 1))
    stand = " ".join(f'{item["id"]}:{item["fingerprint"]}' for item in plans)
    press = button("approve-all", token, "Approve and start", "go", f"Approve all {len(plans)} tasks and start", about=last["id"], plans=stand)
    hidden = "".join(f'<input type="hidden" name="{name}" value="{e(value)}">' for name, value in (("token", token), ("about", last["id"]), ("plans", stand)))
    room = min(1000, service.ASKED - len(last["text"].strip()) - len(ANEW))   # what the asking has room for beside the words it began with
    change = "" if room < 1 else (f'<details class="revise"><summary>Request changes</summary><form class="ask" method="post" action="/replan">{hidden}<textarea name="text" maxlength="{room}" required aria-label="What should be different" placeholder="What should be different?"></textarea>'
              '<button>Plan again</button></form></details>')
    return f'<ol class="tasks plan">{rows}</ol><div class="choose">{press}{change}</div>'


def not_at_work(job, work):
    """A job that was at work when its entry was pressed and is not any more: the newest thing it made, which may be of an earlier run."""
    mine = [(item, one) for one in work for item in one.items if item["job"] == job]
    item, one = max(mine, key=lambda pair: pair[0]["made"], default=(None, None))
    last = f'<p>The newest thing it made: <a href="/?item={e(item["id"])}">{cut(title_of(item), 120, coded) or e(item["kind"])}</a><br><small>{e(one.how)}</small></p>' if item else "<p>It has made nothing yet.</p>"
    return f"<h2>{e(job)} is not at work now</h2>{last}"


def at_work_now(home, app, one):
    """A job at work on what is no piece of work yet: since when, and what its engine has said so far."""
    told = service.outputs(home, app, one.who, running=True, most=1)
    said = service.output(home, app, told[0]["name"]) if told and told[0]["live"] and told[0]["at"] >= one.place[1] else None   # one left by a run that died is not this run's
    return (f'<h2>{cut(one.title, 120, coded)}</h2><p class="meta"><span class="dot {one.dot}"></span>{e(one.who)} · {e(one.how)}</p><p>It is at work now.</p>'
            + (f'<h3>What its engine said, so far</h3><pre class="said live">{e(said["text"])}</pre>' if said else "")   # the script keeps it at its end, and still while it is read further up
            + f'<p><a href="{e("/?" + urllib.parse.urlencode({"app": app, "box": "job/" + one.who}))}">Its record and instructions</a></p>')


PLUS = '<svg class="i" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3v10M3 8h10"/></svg>'
ROCKET = '<svg class="i" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 13V3.500M4 7.500l4-4 4 4M3 13.500h10"/></svg>'
TIES = '<svg class="i" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M6.700 9.300a2.800 2.800 0 0 0 4 0l2-2a2.830 2.830 0 0 0-4-4l-.800.800M9.300 6.700a2.800 2.800 0 0 0-4 0l-2 2a2.830 2.830 0 0 0 4 4l.800-.800"/></svg>'
PEOPLE = '<svg class="i" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M8.200 5.500a2.200 2.200 0 1 1-4.400 0a2.200 2.200 0 0 1 4.400 0M2 13c.300-2.500 1.800-3.700 4-3.700s3.700 1.200 4 3.700M10.500 3.400a2.200 2.200 0 0 1 0 4.200M11.700 9.500c1.400.500 2.200 1.700 2.400 3.500"/></svg>'
GLASS = '<svg class="i" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="4.500"/><path d="M10.500 10.500l3.500 3.500"/></svg>'
WORDS = '<svg class="i" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M2.5 3.5h11v7.500h-6l-3 2.500v-2.500h-2z"/></svg>'


def side(token, now, inbox, chosen, app, found, work, on=""):
    """The left column of an application's home: `brand`, which application, a new asking, its chief, its work in groups, and at its foot the ways to the details and to the settings and the button that stops everything. `chosen` is the application every link names, or "", `found` every
    application as service.projects tells of it, `work` what `pieces` tells, or None where it can't be read, and `on` the entry that is open: "new", "chief", "done" or a piece."""
    def to(**more): return e("/?" + urllib.parse.urlencode({"only": app, **more}))
    def entry(one):
        small, down = brief(one), one.group == "working" and bool(one.items) and one.items[0]["job"] == service.nyx.MONITOR
        return (f'<a class="entry{" on" if one is on else ""}" href="{to(**one.where)}"><b title="{e(one.title)}">{coded(shortly(one.title, 56))}</b>'
                f'<small title="{e(small)}"><span class="dot {one.group} {"wrong" if down else one.dot}"></span>{e(small)}</small></a>')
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
    wrong = [] if work is None else [UNLISTED] if mine is None else [f"Paused: nothing is built, sent or asked. To go on, in a terminal: nyx resume {app}" if mine["stop"] and mine["name"] in now["alone"] and not now["stop"] else f'Paused: {mine["stop"]}' if mine["stop"] else "", mine["problem"], ALL_OFF if mine["on"] == 0 else ""]   # said only while it is so: nothing here goes on before that is mended
    return (f'<div class="side"><header>{brand(now, inbox, chosen)}</header><input type="checkbox" id="work" aria-label="Show the work"><label for="work">Work of {e(app)}</label><nav aria-label="Work">{choice(found, "", app, True)}{"".join(f"<p class=stopped>{e(line)}</p>" for line in wrong if line)}'
            f'<a class="new{" on" if on == "new" else ""}" href="{to(view="new")}">{PLUS}New task</a><a class="talk{" on" if on == "chief" else ""}" href="{e(chief_at(app))}">{WORDS}Chat</a><a class="talk{" on" if on == "launch" else ""}" href="{to(view="launch")}">{ROCKET}Launch</a><a class="talk{" on" if on == "links" else ""}" href="{to(view="links")}">{TIES}Connections</a><a class="talk{" on" if on == "team" else ""}" href="{to(view="team")}">{PEOPLE}Team</a><a class="talk{" on" if on == "search" else ""}" href="{to(view="search")}">{GLASS}Search</a>{drawn}</nav><div class="foot">{DETAILS}{SETTINGS}{halting(token, now, app)}</div></div>')


def cannot(home, app):
    """Why the chief of this application can't answer now, for the field that would ask it; "" where it can, or where that can't be told."""
    import chief   # here, not at the top: it reads modules this one does
    try:
        stands = chief.standing(home, app)
    except (chief.Refused, OSError, sqlite3.Error):   # the conversation says so
        return ""
    return "" if stands["state"] in ("ready", "answering") else f"The chief can't answer before {run.begins_again()}." if service.resting(stands["why"]) else f"The chief can't answer now: {stands['why']}."


def field(token, app, item=None, words="", moving=False, piece="", named=False, cannot="", to=""):
    """The field that stands under whatever is chosen: it asks the application's chief. `item` is what chief.open_item told of what is open
    beside the words, `words` what stands in the field, and `moving` whether the page is of something that is under way, which it then looks at more often. `piece` is the piece of work, as `Piece.key` names it, under which
    the browser keeps words not yet sent: what `item` is changes as the work goes on. With `named` the field says whose chief is asked, for a page of several applications. `cannot` is why its chief can't answer now: words that are sent all the same are given back.
    With `to`, a job's name, the words are no question to the chief but a task for that job, which begins at once."""
    import chief   # here, not at the top: it reads modules this one does
    about = (f'<input type="hidden" name="about" value="{e(item["id"])}"><p class="about"><span title="{e(item["title"])}">About: {e(item["title"])}</span> '
             '<button class="leave" name="leave" value="yes" formnovalidate aria-label="Leave it out" title="Leave it out">×</button></p>') if item else f'<p class="about"><span>To the chief of {e(app)}</span></p>' if named else ""   # a button, since a link would lose what is typed
    kept = f' data-piece="{e(piece)}"' if piece else ""
    stands = f'<p class="about cannot"><span title="What you send before that is given back to you here; commands, which begin with /, work.">{e(cannot)}</span></p>' if cannot else ""
    job = f'<input type="hidden" name="to" value="{e(to)}">' if to else ""
    return (f'<form class="ask" method="post" action="/chief-ask"{" data-moving=yes" if moving else ""}{kept}><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="once" value="{secrets.token_hex(8)}">{about}{stands}'
            f'<textarea name="text" maxlength="{chief.WORDS}" required aria-label="{e(f"The task for {app}" if to else "What you ask the chief of " + app)}" placeholder="{e("Describe the result you want" if to else "Ask about this, or say what should be different" if item else f"Ask about {app}, or describe the work")}">\n{e(words)}</textarea>{TYPED}<button>{"Make a plan" if to else "Send"}</button>{job}<input type="hidden" name="only" value="{e(app)}"></form>')


TYPED = '<div class="typed" id="typed" role="listbox" aria-label="Commands" hidden>' + "".join(f'<button type="button" role="option" id="typed-{name}" value="/{name}{" " if follows else ""}"><b>/{name}</b> {e(follows)}<span>{e(does)}</span></button>' for name, follows, does in typed_in.COMMANDS) + "</div>"   # the list the script shows while a command is typed


def planner(home, app):
    """The job a new task goes to: one that is switched on, takes what the owner asks and makes tasks of it; "" where there is none, or it can't be told."""
    try:
        found = service.planner(home, app)
    except Exception:   # the page is worth more than the way a task would take
        return ""
    return found["job"] if found else ""


def conversation(home, app, said="", anew=False, turn=""):
    """`turn` is the id of one to open at, else the newest stands there. What was said with the chief, in a frame, which is asked for by itself; and when nothing was said yet, or `anew`, how to begin. `said` is why nothing was asked, or what a command that was carried out answered."""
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
    to_do = f'Without a chief, in a terminal: <code>nyx ask {e(shlex.quote(app))} {e(takes)} "…"</code>' if takes else ""
    return (f'<iframe name="talk"{" class=short" if new or anew and not ready else " class=bar scrolling=no" if anew else ""} title="The conversation" src="{e(chief_at(app, part="head" if anew else "talk") + (f"#turn-{turn}" if re.fullmatch("[0-9A-Za-z-]+", turn) else ""))}"></iframe>'
            + (f'<div class="fresh"><h2>What should be done?</h2>{f"<p class=meta>{to_do}</p>" if to_do else ""}<p>{ways}</p></div>' if new or anew else "") + (f'<p class="said{told}</p>' if said else ""))


FRESH = '<div class="fresh"><h2>What do you want to achieve?</h2></div>'


def desk(named, left, middle, asks, right=""):
    """An application's home as a whole page, with no row over it: the left column, what was chosen with the field under it, and the change where there is one."""
    return (f'{begins(named)}<body class="home">{FIGURES}<div class="desk{" three" if right else ""}">{left}<div class="mid" role="main">{middle}{asks}</div>{right}</div>'
            f"<script>{SCRIPT}</script></body></html>")


OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,38}")   # an account's name, as the page takes it


class Doing(typing.NamedTuple):
    """How the first steps' long work stands: at which step, what is done while it works, and afterwards how it ended, in
    lines, and the folder of the project that was named here and is not opened yet: its next step is told from it anew each
    time the page is drawn. `typed` is what its form held when it was refused."""
    step: str = ""
    what: str = ""
    working: bool = False
    ok: bool = True
    lines: tuple = ()
    folder: str = ""
    typed: dict | None = None


class Press:
    """One form sent to a chief: `where` it led once it was taken, and the turn that whoever sends it again waits for."""
    def __init__(self):
        self.turn, self.where = threading.Lock(), ""


class Beside:
    """What the page's buttons started and left to work beside the page: jobs, and the one piece of long work of the first
    steps, whose standing is kept in memory only. All of it ends with the page's server."""
    def __init__(self, home=None):
        self.home, self.starting = home, threading.Lock()
        self.pressed = 0   # how many buttons are being answered right now: a yes is carried out within its answer
        self.turn, self.now, self.started = threading.Lock(), Doing(), []   # `now` is replaced whole, never changed in place: it is read without the lock
        self.tab = "agents"   # the tab of the details that was open last
        self.asked = {}   # for each application, the last asking of its chief: its turn holds the answer before anything of it is written down
        self.sent = collections.OrderedDict()   # the last forms sent to a chief, each with its Press
        self.ending = threading.Event()   # set once the page's server is over: what was pressed for many begins no other
        self.many = collections.OrderedDict()   # the last presses that answered many at once, each a Many, by the number the page asks for it with
        self.runs = None   # the version this program runs, read when it was started: an update may put another in its place
        self.looks, self.unnoted = False, ("", 0.0)   # is a newer version being looked for, and why what the last look found was not kept, with the time of that: replaced whole, as it is read without the lock

    def go(self, work):
        """Do this in a thread of its own."""
        thread = threading.Thread(target=work, daemon=True)
        with self.starting:   # two buttons may be answered at once
            thread.start()
            self.started = [one for one in self.started if one.is_alive()] + [thread]

    def answer_many(self, token, who, what, ticks):
        """Answer all that was ticked, beside the page: the number what came of them is asked for with. The same ticks pressed again are that same press while it is under way, and where all of it was done."""
        with self.turn:
            for name, one in self.many.items():
                if (one.what, one.ticks) == (what, ticks) and (not one.over.is_set() or one.done(self.home)):
                    return name
            name, press = secrets.token_hex(8), Many(what, ticks)
            self.many[name] = press
            while len(self.many) > 20:
                self.many.popitem(last=False)
        try:
            self.go(lambda: press.answer(self.home, token, who, self.ending.is_set))
        except RuntimeError:   # this computer starts no more work now: it is answered here
            press.answer(self.home, token, who, self.ending.is_set)
        press.over.wait(3)   # a few are answered by then, and the next page says what came of them
        return name

    def look(self):
        """Look for a newer version, unless that is under way: an Event that is set once it is over, or None where nothing was begun."""
        with self.turn:
            if self.looks:
                return None
            self.looks = True
        over = threading.Event()
        def looking():
            try:
                failed, kept = version.look(self.home)
                self.unnoted = "" if kept else version.unnamed(failed) or "what was found could not be written down", time.time()
            except Exception as error:   # said where the owner looks, not lost with the thread
                self.unnoted = f"it ended on {type(error).__name__}", time.time()
            finally:
                self.looks = False
                over.set()
        try:
            self.go(looking)
        except RuntimeError:
            self.looks, self.unnoted = False, (NOT_BEGUN, time.time())
            return None
        return over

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

    def later(self, app, asking):
        """Have an asking that Nyx was too busy for wait for its turn, and then be answered."""
        def wait():
            begun = asking.begun()
            if begun is not None:
                self.asked[app] = begun
                begun.answer()
        try:
            self.go(wait)
        except RuntimeError:
            asking.over(NOT_BEGUN)

    def so_far(self, app):
        """What the chief has said so far of the answer asked for at this page, and what it does: (the turn's id, words, step); None where none is under way here."""
        asking = self.asked.get(app)
        return None if asking is None or asking.kept[-1].get("ended") else (asking.kept[-1]["id"], *asking.so_far())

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
        import preview   # here, not at the top: it reads the modules this one does
        self.ending.set()
        preview.over(self.home)
        until, last = time.monotonic() + wait, None
        if self.busy():   # a button still being answered may be about to start one
            last = engines.over()
        left = lambda: any(not engines.awaited(one, 0) or engines.strays(one) for one in list(engines.STARTED))   # also what one started outside its group
        while (self.busy() or last and left()) and time.monotonic() < until:
            time.sleep(0.05)
        if last and not self.busy() and not left():   # none is left to be made to end
            last.cancel()

    def tell(self, step, ok, *lines, typed=None):
        """Say something at a step, unless work is under way."""
        with self.turn:
            if not self.now.working:
                self.now = Doing(step, "", False, ok, lines, self.now.folder, typed)

    def forget(self):
        """The project named here is open, or another is to be chosen."""
        with self.turn:
            if not self.now.working:
                self.now = Doing()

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
        return f'<p class="said"><span class="dot busy"></span>Working: {e(doing.what)}.</p>'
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
    return (f'<form class="name" method="post" action="/begin-name"><input type="hidden" name="token" value="{e(token)}"><p class="meta">Tell Nyx what you want built. Its agents plan it, build it, test it and keep it running, and ask you only what they can&#x27;t decide.</p><label for="owner">Your account name, as at GitHub</label>'
            '<div class="bar-of"><input type="text" id="owner" name="owner" maxlength="39" required autofocus autocomplete="off" autocapitalize="none" spellcheck="false"><button class="go">Continue</button></div></form>')


def engine_step(home, token, doing):
    """The coding agents installed here, each with a button that tries and connects it; one with a key is the terminal's."""
    import connect   # here, not at the top: it reads the modules this one does
    here, near = connect.agents_here(), connect.models_here()
    if here or near:
        agents = ('<ul class="rows-of">' + "".join(f'<li class="agent-row"><b>{e(spoken_of([name]))}</b>{button("begin-engine", token, "Connect", "go", "Connect " + name, engine=name)}</li>' for name in here)
                  + "".join(f'<li class="agent-row"><b>{e(spoken_of([name]))}<small> a model on this computer</small></b>{button("begin-engine", token, "Connect", "" if here else "go", "Connect " + name, engine=name)}</li>' for name in near)
                  + '</ul><p class="meta">' + ("A coding agent uses the sign-in you already have. " if here else "") + "Connecting tries it, which can take a few minutes." + (" With both, the coding agent plans and reviews, and the model here builds." if here and near else "") + "</p>")
    else:
        agents = ("<p>No coding agent Nyx knows is found on this computer.</p>"
                  + "".join(f"<p>{e(name)}: " + re.sub("`(.+?)`", r"<code>\1</code>", e(connect.HOW[name])) + "</p>" for name in connect.AGENTS) + '<p><a href="/">Look again</a></p>')
    keyed = ", ".join(name for name, setting in connect.KNOWN.items() if "key" in setting)
    return (f'{agents}<details><summary>Use a model with a key</summary><p class="meta">In a terminal, since a key is never typed here: <code>nyx connect engine &lt;name&gt;</code>, with one of {e(keyed)}.</p></details>')


def way_step(home, token, folder):
    """The other way in, for a project that is to hold its .nyx in its own repository: what comes next, the commands that are the person's, and its button."""
    try:
        step, why = service.way_in(home, folder, fetch=False)   # drawn again and again: its remote is asked by the buttons alone
    except (OSError, subprocess.SubprocessError, state.Busy) as error:
        step, why = "", [f"How it stands can't be told right now ({type(error).__name__}): look again in a moment."]
    if not step:
        return "".join(f"<p>{e(line)}</p>" for line in why)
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
    return f"<p>{e(words)}</p>" + (f"<pre>{e(commands)}</pre>" if commands else "") + (f"<div>{press}</div>" if press else "")


def shortened(path):
    """A folder as its owner writes it, from ~ where it lies below the home folder."""
    top = pathlib.Path.home().resolve()
    return f"~/{path.relative_to(top)}" if top in path.parents else str(path)


def browsed(home, token, within, listed):
    """The folders in one folder below the home folder, each a step further in, and a repository with the button that opens it."""
    top = pathlib.Path.home().resolve()
    try:
        here = pathlib.Path(within or top).expanduser().resolve()
        here = here if here == top or top in here.parents else top   # nothing above the home folder is looked at
        with os.scandir(here) as held:
            names = sorted((one.name for one in held if not one.name.startswith(".") and one.name.isprintable() and one.is_dir(follow_symlinks=False)), key=str.casefold)
    except (OSError, RuntimeError, ValueError) as error:
        return f"<p>That folder can't be read: {e(type(error).__name__)}</p>"
    to = lambda path: e("/?" + urllib.parse.urlencode({"view": "add", "in": str(path)}))
    def row(name):
        path = here / name
        if not os.path.lexists(path / ".git"):
            return f'<li><a href="{to(path)}">{e(name)}</a></li>'
        return f'<li><span><b>{e(name)}</b><small>open already</small></span></li>' if path in listed else f"<li>{pick(path, 'git repository')}</li>"
    above = [here, *here.parents][:len(here.parts) - len(top.parts) + 1][::-1]
    crumbs = " / ".join(f'<a href="{to(path)}">{e("Home" if path == top else path.name)}</a>' if path != here else f'<span aria-current="page">{e("Home" if path == top else path.name)}</span>' for path in above)
    more = f'<p class="meta">and {len(names) - FOLDERS} more: type the folder\'s name above</p>' if len(names) > FOLDERS else ""
    return f'<p class="crumbs">{crumbs}</p><ul class="rows-of">{"".join(map(row, names[:FOLDERS])) or "<li><span>No folder in it.</span></li>"}</ul>{more}'


FOLDERS = 200   # of one folder that are listed


def pick(path, says):
    """A project as a row that opens it with one press."""
    return f'<button class="pick" name="chosen" value="{e(str(path))}" formnovalidate><b>{e(path.name)}</b><small>{e(says)}</small></button>'


def spoken_of(names):
    """Engines as a person calls them: "claude-code-strong" and "claude-code" are one program."""
    return " and ".join(dict.fromkeys(" ".join(word.capitalize() for word in name.removesuffix("-strong").split("-")) for name in names))


def team(home, token):
    """Who does the work of a project that is begun now, a line for each, and those of this computer that could be connected to it."""
    import connect   # here, not at the top: it reads the modules this one does
    import opening
    does, there = opening.hands(home), {name.removesuffix("-strong") for name in connected(home)}
    called = lambda name: e(spoken_of([name])) + ("<small> on this computer</small>" if name in connect.LOCAL else "")
    rows = [(does["plans"], "plans"), (does["chief"], "is the chief: reviews, merges and checks the result"), (does["builds"], "builds what is planned")]
    whose = {}
    for name, what in rows:
        if name:
            whose.setdefault(spoken_of([name]), (name, []))[1].append(what)
    lines = "".join(f'<li class="agent-row"><b>{called(name)}</b><span>{e(", ".join(what))}</span></li>' for name, what in whose.values())
    more = "".join(f'<li class="agent-row"><b>{called(name)}</b>{button("begin-engine", token, "Connect", "", "Connect " + name, engine=name)}</li>' for name in (*connect.agents_here(), *connect.models_here()) if name not in there)
    return f'<ul class="rows-of team" aria-label="Who does the work">{lines}{more}</ul>' if lines else ""


ROLES = ("plans", "chief", "builds", "spare", "at_once")   # what the form that begins a project asks of who does what


def picked(name, offered, now, suggested_, says=spoken_of):
    """A choice among engines, the suggested one marked."""
    return f'<select name="{e(name)}">' + "".join(f'<option value="{e(one)}"{" selected" if one == now else ""}>{e(words or says([one]))}{" (suggested)" if one == suggested_ else ""}</option>' for one, words in offered) + "</select>"


def who_does_what(does, typed):
    """Who does what in a project that is begun now: each role with the engine Nyx suggests and why, for the owner to change."""
    import opening   # here, not at the top: it reads the modules this one does
    import staff
    names = lambda listed: [(one, "") for one in dict.fromkeys(filter(None, listed))]
    def role(name, words, why, offered, suggested_):
        return f'<label>{words} {picked(name, offered, typed.get(name) or suggested_, suggested_)}<small>{e(why)}</small></label>' if len(offered) > 1 else ""
    could = [does["builds"], *does["others"]]
    rows = (role("plans", "Plans the work", "a strong one: everything after rests on the plan", names(does["models"]), does["plans"])
            + role("chief", "Reviews and merges", "a strong one that only reads, and another than the one that builds", names(does["chiefs"]), does["chief"])
            + role("builds", "Builds", does["why"], names(could), does["builds"])
            + (role("spare", "Takes over what is hard", "and what the first one can't finish", [*names([does["spare"], *could]), (opening.NOBODY, "Nobody")], does["spare"] or opening.NOBODY) if len(could) > 1 else ""))
    most = staff.together() if does["outside"] else 1
    if does["outside"]:
        rows += role("at_once", "Tasks at the same time", "where the plan has that many that need nothing of each other; this computer has room for " + str(most), [(str(number), f"up to {number}" if number > 1 else "one") for number in range(1, service.nyx.TASKS_AT_ONCE + 1)], str(most))
    who = [(spoken_of([does[one]]), what) for one, what in (("plans", "plans"), ("chief", "reviews"), ("builds", "builds"), ("spare", "takes over what is hard")) if does[one]]
    team = "; ".join(f"{name} {run.listed([what for other, what in who if other == name], str)}" for name in dict.fromkeys(name for name, _ in who))   # the suggestion in one line, to open and change
    return f'<details class="options staff"{" open" if any(typed.get(one) for one in ROLES) else ""}><summary>{e(team)}</summary>{rows}</details>' if rows else ""


def idea_step(home, token, typed=None):
    """A project from an idea alone: one field, and what else there is to say folded under it. "" while an engine is missing, which the list below says."""
    import opening   # here, not at the top: it reads the modules this one does
    does, typed = opening.hands(home), typed or {}
    if does["lacks"]:
        return ""
    def tick(name, words, more, needed=False):
        return f'<label class="tick"><input type="checkbox" name="{name}" value="yes"{" checked" if typed.get(name) == "yes" else ""}{" required" if needed else ""}><span>{e(words)} <small>{e(more)}</small></span></label>'
    return (f'<form class="ask goal" method="post" action="/new"><input type="hidden" name="token" value="{e(token)}">'
            f'<div class="composer"><textarea name="idea" maxlength="{opening.GOAL}" required autofocus aria-label="What do you want to build?" placeholder="Describe your idea: who it is for and what it does">\n{e(typed.get("idea", ""))}</textarea><div><span></span><button>Start building</button></div></div>'
            + (tick("leave", f"{spoken_of(does['outside'])} may read this project's code", "outside this computer, through your own sign-in", True) if does["outside"] else "")
            + who_does_what(does, typed) + f'<details class="options"{" open" if any(typed.get(name) for name in ("name", "where", "market", "mine")) else ""}><summary>Options</summary>'
            f'<label>Name <input type="text" name="name" maxlength="60" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="from your words" value="{e(typed.get("name", ""))}"></label>'
            f'<label>Folder <input type="text" name="where" maxlength="300" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="{e(shortened(opening.beside(home)))}" value="{e(typed.get("where", ""))}"></label>'
            + (tick("mine", "Ask me each time", "you approve every plan and every merge yourself") if does["chief"] else "") + tick("market", "Write posts about it", "each waits for your yes, and you post it")
            + f'<label class="posts">Your account <input type="text" name="posts" maxlength="150" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="https://x.com/name" value="{e(typed.get("posts", ""))}"></label></details></form>')


def project_step(home, token, doing, within=None):
    """The projects of this computer, each opened with one press; every other folder by going to it, or by its name. A project named here and not opened yet is asked its goal, unless another is looked for."""
    if doing.folder and within is None:
        return goal_step(home, token, doing.folder, doing.typed)
    listed = [one.resolve() for one in service.nyx.app_paths(home.config / "apps")]
    if within is None:
        near = ops.checkouts_near(listed=[*listed, *(service.nyx.settings_folder(one, home.config / "apps") for one in listed)])
        rows = f'<ul class="rows-of">{"".join(f"<li>{pick(path, shortened(path))}</li>" for path in near)}</ul>' if near else ""
        rows += '<p><a href="/?view=add&amp;in=~">Browse folders</a></p>'
    else:
        rows = browsed(home, token, within, listed)
    idea = idea_step(home, token, doing.typed) if within is None else ""
    return (idea + ('<h3 class="or">Or open a project you have</h3>' if idea else "") + f'<form class="open" method="post" action="/add"><input type="hidden" name="token" value="{e(token)}">'   # its own button is the first, the one that Enter presses
            f'<div class="bar-of"><input type="text" name="project" maxlength="300" required aria-label="A folder, owner/name, or an https address" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="Folder, owner/name or https address"><button class="go">Open</button></div>{rows}</form>')


def goal_step(home, token, folder, typed=None):
    """What the owner wants of a project, in one field whose button begins the work, and the few things only they can say. What Nyx found by itself is said in one line and changed under it. `typed` is what a refused form held: nothing typed is lost."""
    import opening   # here, not at the top: it reads the modules this one does
    seen, does, typed = opening.look(home, folder), opening.hands(home), typed or {}
    another = '<p><a href="/?view=add&amp;in=~">Choose another project</a></p>'
    if seen["why"]:
        return f'<p class="stopped">{e(seen["why"])}</p>{way_step(home, token, folder)}{another}'
    apart = f'<details><summary>Share its Nyx settings with others who work on it</summary>{way_step(home, token, folder)}</details>'
    if does["lacks"]:
        return f'<p class="stopped">{e(does["lacks"][0].upper() + does["lacks"][1:])}.</p>{engine_step(home, token, Doing())}{another}{apart}'
    def tick(name, words, more, needed=False):
        return f'<label class="tick"><input type="checkbox" name="{name}" value="yes"{" checked" if typed.get(name) == "yes" else ""}{" required" if needed else ""}><span>{e(words)} <small>{e(more)}</small></span></label>'
    away, tests = bool(does["outside"]), typed["tests"] if "tests" in typed else "\n".join(seen["tests"])
    first = next(iter(tests.strip().splitlines()), "")
    found = f"Tests: {first[:60]}{'…' if len(first) > 60 or len(tests.strip().splitlines()) > 1 else ''}" if first else "No tests found"
    return (f'<form class="ask goal" method="post" action="/open"><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="folder" value="{e(seen["folder"])}">'
            f'<div class="composer"><textarea name="goal" maxlength="{opening.GOAL}" required autofocus aria-label="What do you want to achieve?" placeholder="Describe the result you want">\n{e(typed.get("goal", ""))}</textarea>'
            f'<div><a class="chip" href="/?view=add&amp;in=~" title="{e(shortened(pathlib.Path(seen["folder"])))}, branch {e(seen["branch"])}. Choose another">{e(seen["name"])}</a><button>Make a plan</button></div></div>'
            + (tick("leave", f"{spoken_of(does['outside'])} may read this project's code", "outside this computer, through your own sign-in", True) if away else "")
            + (f'<p class="meta">A chief agent approves the plan and merges what passes into {e(seen["branch"])}. It asks you only what it can\'t decide.{"" if does["second"] else " It is the same model as the planner: connect a second agent for an independent check."}</p>' if does["chief"] else "")
            + who_does_what(does, typed) + f'<details class="options"{" open" if typed else ""}><summary>{e(found)} · Options</summary>'
            f'<label>Test commands <small>one a line, run here for each change</small><textarea class="lines" name="tests" rows="2" spellcheck="false">\n{e(tests)}</textarea></label>'
            + (tick("github", "Open pull requests", f"at {seen['repo']}, where you merge them; a main branch that requires no review is accepted") if seen["repo"] else "")
            + (tick("mine", "Ask me each time", "you approve every plan and every merge yourself") if does["chief"] else "")
            + tick("market", "Write posts about it", "each waits for your yes, and you post it")
            + f'<label class="posts">Your account <input type="text" name="posts" maxlength="150" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="https://x.com/name" value="{e(typed.get("posts", ""))}"></label>'
            f'</details></form>{apart}')


ASKS = {"name": "Welcome to Nyx", "engine": "Connect a coding agent", "project": "What do you want to build?"}   # what each first step says over itself
GOAL_ASKED = "What do you want to achieve?"


def adding(home, token, doing, within=None):
    """Opening one more project. While work is under way there is no form."""
    asks = GOAL_ASKED if doing.folder and within is None and not doing.working else ASKS["project"]
    return f'<section class="begin"><h2>{asks}</h2>{note(doing, "project")}{"" if doing.working else project_step(home, token, doing, within)}</section>'


def begin(home, token, doing, within=None):
    """What the owner of a computer with no application does first: three steps, of which only the open one is shown, each done by what is
    really there. While work is under way no step holds a form."""
    host = home.host()
    there = connected(home) if host else []
    done = {"name": host["owner"], "engine": ", ".join(there) if any(host["engines"][name]["kind"] == "model" for name in there) else ""} if host else {}   # one that only builds makes no plan
    steps = {"name": "Your name", "engine": "A coding agent", "project": "A project"}
    first = next(key for key in steps if not done.get(key))   # there is always one: a project that is added ends these steps
    row = "".join(f'<li class="done" title="{e(done[key])}"><b>✓ {label}</b></li>' if done.get(key) else f'<li class="{"open" if key == first else "later"}"{" aria-current=step" if key == first else ""}><b>{label}</b></li>' for key, label in steps.items())
    told = "".join(note(doing, key, None if key == "project" and doing.folder else bool(done.get(key))) for key in steps)   # a survey or a draft that went well is said, though no project is added yet
    body = "" if doing.working else project_step(home, token, doing, within) if first == "project" else {"name": name_step, "engine": engine_step}[first](home, token, doing)
    asks = GOAL_ASKED if first == "project" and doing.folder and within is None and not doing.working else "Connecting your agent" if doing.working and doing.step == "engine" else ASKS[first]
    return f'<section class="begin" aria-label="How to begin"><ol class="setup">{row}</ol><h2>{asks}</h2>{told}{body}{team(home, token) if first == "project" and not doing.working and within is None and not doing.folder else ""}</section>'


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


def speaking(home, token):
    """The switch for talking with the chief, where a model of this computer hears and speaks."""
    import voice   # here, not at the top: it reads the modules this one does
    now = voice.on(home)
    able = [now] if now else voice.listed(home)
    if not able:
        return '<h3>Voice</h3><p class="meta">No model of this computer is listed. Hearth does both: <code>nyx connect engine hearth</code></p>'
    words = (f"You can talk with your chief, and its answers are read aloud. {spoken_of([now])} does it on this computer." if now
             else "Talk with your chief instead of typing. A model of this computer hears you and reads the answers aloud. Nothing said is kept as sound, and a yes stays a press.")
    press = lambda name: "Switch it off" if now else "Switch it on" if len(able) == 1 else f"Switch on with {name}"
    return f'<h3>Voice</h3><div class="switch"><p>{e(words)}</p>{"".join(button("voice", token, press(name), "", press(name) + ": voice", name=name, on="no" if now else "yes") for name in able)}</div>'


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


SPOTS = {"needs you": "needs", "working": "busy", "halted": "off", "not usable": "wrong", "idle": "idle"}   # how an application stands, as a dot


def spot(one):
    """The dot of an application, `one` as service.projects tells of it: an idle one with no job switched on is switched off."""
    return "off" if one["state"] == "idle" and one["on"] == 0 else SPOTS[one["state"]]


ADD = '<a class="chip" href="/?view=add">Open a project</a>'
LEAVE = '<a class="chip" href="/?only=&amp;view=applications">All applications</a>'   # the empty only= is what `keep_chosen` never fills in
ALL_OFF = "no job is switched on: enabled = true for one in its .nyx/app.toml, merged into its main branch"
UNLISTED = "no application is listed by this name now"


def need_you(count): return f"{count} need{'s' if count == 1 else ''} you"


PER_APPLICATION = ("pipeline", "agents", "changes")   # the tabs of the details that show one application at a time, with no choice of all of them


OPENS = '<a class="begins" href="/?only=&amp;view=add">Open a project…</a>'   # the empty only= is what `keep_chosen` never fills in


def choice(tabs, view, current, more_of=False):
    """The application that is chosen, over a menu of the others with what needs the owner there. With `more_of` the menu ends with the way to open another project. The rest as in `strip`."""
    return f'<details class="apps"><summary>{e(current or "All applications")}</summary>{strip(tabs, view, current, more_of)}</details>'


def strip(tabs, view, current, more_of=False):
    """The applications to choose from, `tabs` as service.projects tells of each, in the order given. `current` is the one that is open, or None for all of them; `view` is what each opens in the details, "" for an application's home."""
    def tab(on, query, inner, label=""):
        return f'<a{" class=on aria-current=page" if on else ""} href="{e("/" + ("?" + urllib.parse.urlencode(query) if query else ""))}"{label}>{inner}</a>'
    def one_tab(one):
        stands = need_you(one["waiting"]) if one["waiting"] else one["state"]
        inner = f'<span class="dot {spot(one)}"></span><span class="name">{e(one["name"])}</span>' + (f'<span class="count">{one["waiting"]}</span>' if one["waiting"] else "")
        return tab(one["name"] == current, {"only": one["name"], **({"view": view} if view else {})}, inner, f' title="{e(one["name"])}" aria-label="{e(one["name"])}: {e(stands)}"')
    every = "" if not view or view in PER_APPLICATION else tab(current is None, {"only": "", "view": view}, '<span class="name">All</span>')   # the empty only= is what `keep_chosen` never fills in
    return f'<div class="strip" role="navigation" aria-label="Applications">{every}{"".join(one_tab(one) for one in tabs)}{OPENS if more_of else ""}</div>'


def listing(found):
    """Every application as a card, grouped by how it stands; a card leads to what stands under that application's hood, and what needs the owner there to that."""
    def card(one):
        where, due = ("/?" + urllib.parse.urlencode({"only": one["name"], "view": view}) for view in ("applications", "needs"))
        yours = f'<a class="yours" href="{e(due)}" aria-label="{e(one["name"])}: {need_you(one["waiting"])}">{need_you(one["waiting"])}</a>' if one["waiting"] else ""
        stands = "" if yours else f'<span class="state"><span class="dot {spot(one)}"></span>{e(one["state"])}</span>'   # what needs the owner says it itself
        mark = f'<span class="dot {spot(one)}"></span>' if yours else ""   # beside the name: that button lies where the others say how they stand
        return (f'<div class="tile"><a class="agent" href="{e(where)}">{stands}{figure("window", "app")}{mark}<b>{e(one["name"])}</b>'
                + ("<p>what waits for you is not known</p>" if one["waiting"] is None else "") + (f'<p>{service.on_their_own(one["queued"])}</p>' if one["queued"] else "")
                + (f'<p>working on {e(one["doing"]["job"])} since {e(moment(one["doing"]["since"], short=True))}</p>' if one["doing"] else "") + (f"<p>{e(one['room'])}</p>" if one["room"] else "")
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
    lacking = sum(len(kind["missing"]) for kind in kinds)
    return f'<details><summary>Is it ready?{f" {lacking} to set up" if lacking else ""}</summary>{"".join(drawn(kind) for kind in kinds)}</details>' if kinds else ""


def project(about, needs, drafts, made=(), start=None, kinds=(), inbox=()):
    """One application in the details: how it stands, what needs the owner there (`needs`, drawn already), what it only showed and what its agents made, by kind.
    With `start`, what service.start says of it, after what was made: its newest survey in a few lines,
    the jobs that can be asked under their labels, and the command that asks one. With `kinds`, whether it is ready, as `readiness`
    draws it. Both are for setting it up, so they are folded and come last. By the `inbox`, what was made and still waits is said to wait for whom."""
    def asking():
        named = lambda group: e(group["label"] or "no label")
        survey = (f'<p class="meta">survey of {e(moment(start["survey"]["at"]))}{"".join(f"<br>{e(field)}: {e(text)}" for field, text in start["survey"]["lines"])}</p>' if start["survey"]
                  else f'<p class="meta">No survey of it is kept. In a terminal: nyx survey {e(about["name"])}</p>')
        if start["problem"]:
            return f'<details><summary>Ask its agents</summary>{survey}<p class="meta">NOT USABLE: {e(start["problem"])}. Its jobs are not known.</p></details>'
        if not start["groups"]:
            return f'<details><summary>Ask its agents</summary>{survey}<p class="meta">No job of it takes what you ask: a job does once it lists owner in what it reads.</p></details>'
        tables = "".join((f'<h3>{named(group)}</h3>' if len(start["groups"]) > 1 or group["label"] else "") + '<table>' + "".join(f'<tr><td>{loose(one["job"])}</td><td>{loose(one["purpose"])}</td><td>makes {loose(", ".join(one["makes"]))}</td></tr>' for one in group["jobs"]) + "</table>" for group in start["groups"])
        return f'<details><summary>Ask its agents</summary>{survey}{tables}<p class="meta">In a terminal: <code>nyx ask {e(shlex.quote(start["app"]))} &lt;job&gt; "&lt;words&gt;"</code></p></details>'
    def listed(group):
        def row(one):
            link = f'<span class="long"><a href="{e(one["ref"])}"{OUT}>{e(one["ref"])}</a></span>' if one["ref"].startswith("https://") else loose(one["ref"])
            return f'<tr><td class=at>{e(moment(one["at"]))}</td><td>{loose(one["job"])}</td><td><a href="/?item={e(one["id"])}">{cut(one["title"].removeprefix(one["job"] + ": "), 110, tabled) or e(group["kind"])}</a></td><td>{loose(stands_now(one["id"], one["end"], inbox))}</td><td>{link}</td></tr>'
        return f'<h3>{e(group["kind"])}</h3><table>{"".join(row(one) for one in group["shown"])}</table>' + (f'<p class="meta">and {group["more"]} more</p>' if group["more"] else "")
    def rows(items):
        return "<table>" + "".join(f'<tr><td>{loose(one["status"])}</td><td>{loose(one["job"])}</td><td>{loose(one["kind"])}</td><td><a href="/?item={e(one["id"])}">{cut(title_of(one), 110, tabled) or e(one["kind"])}</a></td></tr>' for one in items) + "</table>"
    facts = " · ".join(part for part in (e(about["state"]), f'working on {e(about["doing"]["job"])} since {e(moment(about["doing"]["since"], short=True))}' if about["doing"] else "", e(about["room"]),
                                         "last ran " + e(moment(about["ran"]) or ("never" if about["usable"] else "not known"))) if part)
    return (f'<div class="project"><section><h2><span class="dot {spot(about)}"></span>{e(about["name"])}</h2><p class="meta">{facts}</p>'
            + (f'<p class="stopped">Halted: {e(about["stop"])}</p>' if about["stop"] else "") + (f'<p>{e(about["problem"])}</p>' if about["problem"] else "") + (f"<p>{e(ALL_OFF)}</p>" if about["on"] == 0 else "")
            + f'<h3>Needs you</h3>{needs or "<p class=meta>Nothing needs you.</p>"}' + (f'<h3>Drafts: nothing happens with these</h3>{rows(drafts)}' if drafts else "") + "</section><section>"
            + (f'<h2>What its agents made</h2>{"".join(listed(group) for group in made)}' if made else "")
            + readiness(kinds) + (asking() if start is not None else "") + "</section></div>")


def version_part(home, token, beside, looking):
    """Which version runs, when a newer one was last looked for and what came of it, and what is new in the newest one that is known. It asks no network: its button does."""
    now, (tag, words), note = version.running(), version.newer(), version.kept(home)
    runs, (unnoted, since) = beside and beside.runs or now, beside.unnoted if beside else ("", 0.0)
    def named(one):
        return f"Nyx {e(one.version[1:])}"
    day = time.strftime("%b %d %Y", time.localtime(runs.at)) if runs.at else ""
    if runs.wrong:   # what is read later may be another copy, so it is never told as what runs
        here = f"Which version this is can&#x27;t be told: git could not tell it {'when Nyx was started' if beside and beside.runs else 'now'}: {e(runs.wrong)}."
    elif not runs.version:
        here = "Which version this is can&#x27;t be told: this copy of Nyx holds none."
    elif runs.ahead:
        here = f"This is newer than {named(runs)}" + (f", which is of {day}." if day else ".")
    else:
        here = f"This is {named(runs)}" + (f", of {day}." if day else ".")
    if runs.commit and now.commit and now.commit != runs.commit:   # where git doesn't tell, nothing is said
        placed = "Another copy of Nyx" if not now.version else f"A copy newer than {named(now)}" if now.ahead else named(now)
        here += f" {placed} is in place now. It runs once Nyx is closed and opened again."
    if looking:
        looked = '<span class="dot busy"></span>Looking for a newer version.'
    elif unnoted and not (note and note.get("at", 0) > since):   # a later look that was kept, as one in a terminal, goes before it
        looked = f"Whether a newer version is out is not known: {e(unnoted)}."
    elif note is None:
        looked = "Nyx has not looked for a newer version yet."
    elif note.get("unread"):
        looked = "When Nyx last looked for a newer version can&#x27;t be read."
    elif note["failed"]:
        looked = f'Nyx could not ask whether a newer version is out, {moment(note["at"])}: {e(note["failed"])}.'
    elif tag is None or tag:   # where the versions can't be read, `news` says so
        looked = f'Nyx last looked {moment(note["at"])}.'
    else:
        looked = f'Nyx last looked {moment(note["at"])}. It knows of no newer version than the one that is here.'   # not that none was out then: an update may have put it here since
    told = "What is new in it can't be read now." if words is None else words[:version.LONGEST] or "Its maker wrote nothing about it."
    cut = f'<p class="meta">This is its beginning. The whole is in the version&#x27;s tag: <code>git show {e(tag)}</code>, typed in the folder Nyx is in.</p>' if tag and len(words or "") > version.LONGEST else ""
    news = (f'<p><b>Nyx {e(tag[1:])} is out.</b></p><details open><summary>What is new in {e(tag[1:])}</summary>'
            f'<pre class="said" tabindex="0">{e(told)}</pre>{cut}</details>') if tag else ""
    if tag is None:
        news = f"<p>Whether a newer version is out can&#x27;t be told now, since the versions this copy knows of can&#x27;t be read: {e(words)}.</p>"
    return f'<p>{here}</p><p role="status">{looked}</p>{news}{"" if looking else button("look-newer", token, "Check now")}'


def settings(home, token, now, inbox, only, said, beside):
    """What holds for all of Nyx, whichever application is open."""
    looking = beside.looks if beside else False   # before what it finds is read: of a look that ends meanwhile the page says that it is under way, and asks again
    told = f'<div class="said" role="status">{e(said)}</div>' if said else ""
    return (f'{begins(("Settings",), renews(5) if looking else "")}{FIGURES}{header_bar(token, now, inbox, only)}<div class="wide settings"><h2>Settings</h2>'
            f'<p class="meta">These hold for all of Nyx, whichever project is open.</p>{told}'
            f'<section class="part"><h3>Version and updates</h3>{version_part(home, token, beside, looking)}</section>'
            f'<section class="part"><h3>While the window is closed</h3>{staying(home, token, "")}</section></div></html>')


def page(home, token, chosen="", said="", box=("", ""), view="", port=None, out="", commit="", ask="", only="", beside=None, did="", about="", change="", begin="", job="", within=None, words="", kind="", many=None):
    """The whole page: its details, or an application's home. `words` and `kind` are what is looked for where the view is the search. `did` and `about` name the last answer given and the item it was given to, and `said` is what came of it. With `only`, an application's name, every view shows that application alone, and every link and
    form of the page carries the name on, so it stays chosen until the owner chooses another; the menu of the applications names its own. `beside` is the
    work the first steps started, `change` whether the column of the change was closed, and `begin` the number of the words the field begins with."""
    doing = beside.now if beside else Doing()   # read before anything else: what a step that is said to be over made is there when the page looks
    with drawing.of(home) as once:   # all this page shows is read once, for this page; a button is answered with the home itself
        now, inbox = service.status(once), service.needs(once)
        if only:
            service.chosen(once, only)   # a name nothing is known by is refused here, before anything is read for it
        view = view if view in (*HOOD, *AT_HOME, "add", "settings") else "pipeline" if any(box) or said and not (chosen or ask) else ""   # what a button of the pipeline answered is said there
        if view == "settings":
            drawn = settings(once, token, now, inbox, only, said, beside)
            return keep_chosen(drawn, only) if only else drawn
        if view in HOOD or view == "add":
            drawn = under_hood(once, token, now, inbox, said, box, view, port, out, commit, only, doing, within)
            return keep_chosen(drawn, only) if only else drawn
        return at_home(once, token, now, inbox, chosen, said, view, ask, only, doing, did, about, change, begin, job, (words, kind), many)


def keep_chosen(drawn, only):
    """What was drawn, with the chosen application's name in each of its links and forms."""
    carried, kept = e(urllib.parse.urlencode({"only": only})), f'<input type="hidden" name="only" value="{e(only)}"></form>'
    drawn = re.sub(r'href="/\?(?!only=)', lambda found: f'href="/?{carried}&amp;', drawn)
    return kept.join(drawn.replace(kept, "</form>").split("</form>"))   # a form that names it already names it once


HOOD = {"applications": "Projects", "pipeline": "Pipeline", "agents": "Agents", "changes": "Changes", "system": "System", "connections": "Setup"}   # what the details show, as the page's title calls it
TABS = {"agents": "agents", "pipeline": "agents", "changes": "changes", "connections": "connections", "applications": "connections", "system": "connections"}   # the tab each of them stands under: three are enough to choose from, and the others are reached from within
AT_HOME = ("needs", "work", "new", "done", "chief", "launch", "links", "team", "search")   # what an application's home is asked for by name; "work" is the home itself


def renews(seconds):
    """What the head of a page holds that keeps itself current: asked for again after so many seconds, it changes only where something is new. Without a script it is loaded anew."""
    return f'<meta name="renews" content="{seconds}"><noscript><meta http-equiv="refresh" content="{seconds}"></noscript><script>{RENEWS}</script>'


def begins(named, more=""):
    """How every page begins: `named` says which page it is, in its title, and `more` is what else its head holds."""
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{e(" ".join(" · ".join(filter(None, (*named, "Nyx"))).split()))}</title>{more}<link rel="icon" type="image/svg+xml" href="{marked("/icon.svg", ICON)}">{SHEET}')


def brand(now, inbox, app=""):
    """What every page begins with: Nyx, which leads home, the number of what needs the owner beside it, and what is wrong with Nyx itself. `now` and `inbox` are what
    service.status and service.needs tell, or None where that can't be read, which is said. `app` is the application that was chosen."""
    due = sum(one["need"]["yours"] for one in inbox) + len(now.get("goals", ())) if now else None   # of every application, whichever is chosen, and so is the page it leads to
    unknown = ' aria-label="What needs you is not known"' if due is None else ""
    number = "" if due == 0 else f'<a class="tab due" href="/?only=&amp;view=needs"{unknown}>{"?" if due is None else need_you(due)}</a>'
    if not now:
        standing = '<span class="stopped">How Nyx stands can&#x27;t be read now</span>'
    else:
        standing = f'<span class="stopped">All projects are paused: {e(now["stop"])}. Resume from the terminal: nyx resume</span>' if now["stop"] else f'<span class="stopped">Paused: {e(", ".join(now["alone"]))}</span>' if now["alone"] else ""
        standing += f'<span class="stopped">Ledger broken: {e(now["ledger"][0])}</span>' if now["ledger"] else ""
        standing += f'<span class="stopped">{e(service.not_running_words(now["not_running"]))}</span>' if now.get("not_running") else ""
    return f'<a class="tab name" href="{e("/" + ("?" + urllib.parse.urlencode({"only": app}) if app else ""))}">Nyx</a>{number}{SIGN}{standing}'   # the style puts the mark before the name, over what is pressed there


def halting(token, now, app=""):
    """The button that pauses one application, on its home; on every other page the one that pauses them all. Each says what it holds, and a terminal
    alone takes it back. Without a `token` there is none, nor where it is paused."""
    if not token or now and (now["stop"] or app and app in now["alone"]):
        return ""
    return button("stop", token, f"Pause {app}", "halt", app=app) if app else button("stop", token, "Pause all projects", "halt")


DETAILS = '<a class="tab" href="/?view=details">Details</a>'   # it opens the tab that was open last
SETTINGS = '<a class="tab" href="/?view=settings">Settings</a>'


def header_bar(token, now, inbox, app="", tabs=""):
    """The one row at the top of every page but an application's home, where the left column holds the same: `brand`, then `tabs` or the way to them, the way to the settings, and the button that stops everything."""
    return f'<header>{brand(now, inbox, app)}{tabs or DETAILS}{SETTINGS}{halting(token, now)}</header>'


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
    return (begins(named, renews(5) if current and doing.working else "")
            + f'{FIGURES}{header_bar(token, now, inbox)}{begin(home, token, doing)}{shown}</html>')


def at_home(home, token, now, inbox, chosen, said, view, ask, only, doing, did, about, shut, begun, job="", looks=("", ""), many=None):
    """An application's home: its work on the left, what was chosen in the middle with the field under it, and a third column for a change
    where there is one. `job` is one that was at work when its entry was pressed. With nothing chosen it is the conversation with the chief. What was chosen says which application it is; else the one named, and with none the first listed."""
    item, found = service.item(home, chosen, shares=True) if chosen else None, in_order(home, now, inbox)
    app = (item["app"] if item else service.whose(home, ask) if ask else "") or only or next(iter(now["applications"]), "")
    if not app:   # the first steps are the page, and only what still waits for an application no longer listed is under them
        came = outcome(token, service.came(home, did, about, said), did) if view == "needs" and said else ""
        gone = '<p class="meta">No single item is known by this.</p>' if chosen else came + (needing(home, token, inbox) if view == "needs" else listing(found))
        gone = f'<div class="wide">{gone}</div>' if gone else ""
        return first_steps(home, token, now, inbox, doing, ("First steps",), gone, current=not chosen and view != "needs")
    work, note, right, on, moving = pieces(home, app, inbox), f'<div class="said" role="status">{e(said)}</div>' if said else "", "", "", False
    moving = moves(work)
    to = planner(home, app)
    if not (chosen or ask or job or said or begun) and view in ("", "work") and (first := next((one for one in work if one.group == "needs" or one.group == "working" and one.ask), None) or next((one for one in work if one.group == "done" and one.who == "chief" and one.ask and -one.place > time.time() - 86400), None)):   # what needs the owner first, else what was asked and is at work, else the goal that was checked last
        ask, chosen = first.where.get("ask", ""), first.where.get("item", "")
        item = service.item(home, chosen, shares=True) if chosen else None
    one = next((one for one in work if one.holds(item["id"] if item else "", ask)), None) if item or ask else next((one for one in work if one.group == "working" and one.place[0] == 0 and one.who == job), None) if job and not chosen else None
    open_ = None
    if one:
        if item is None:
            id = (shown_first(one.items, inbox) or {}).get("id")
            item = service.item(home, id, shares=True) if id else None
            if item and (item["kind"] == "item" or item["status"] == run.DONE) and not any(each["id"] == item["id"] and each["need"]["yours"] for each in inbox) and tasks_of(one, inbox, None, {})[0]:   # its tasks are approved, or this one's change is merged: how they stand is what there is to see, and none of them is opened unasked
                item = None
            if one.ask and one.group != "working" and not any(each["id"] in {mine["id"] for mine in one.items} for each in inbox) and result_of(home, token, one):   # its goal was looked at: that is what there is to see, not the last of its tasks
                item = None
        on = one
        change, here = service.change(home, item) if item else None, {"only": app, **({"item": chosen} if chosen else {"ask": ask} if ask else {"view": "work", "job": job})}
        middle = note + (worked(home, token, one, item, inbox, bool(chosen)) if item or one.ask else at_work_now(home, app, one))
        if change:
            right = beside(change, shut == "no", "/?" + urllib.parse.urlencode(here), "/?" + urllib.parse.urlencode(here | {"change": "no"}), makers(item))
        open_ = {"id": item["id"], "title": entitled(home, item)[:200] or item["kind"]} if item else {"id": f'owner/{one.ask["id"]}', "title": one.title[:200]} if one.ask else None   # an asking of which nothing was made, as chief.open_item knows it
        if not chosen and all_of(token, one, inbox):   # the whole plan is open, not the first of its tasks
            open_ = None
        named = ((entitled(home, item) or item["kind"])[:120] if chosen else one.title[:120], app)
    elif chosen:
        middle, named = note + (whole(home, token, item) if item else '<p class="meta">No single item is known by this.</p>'), ("Not known", app)
    elif job:
        middle, named = note + not_at_work(job, work), (job, app)
    elif view == "needs":   # what came of the last answer stands on top, then what needs the owner next: of every application, where none is chosen
        moving = moving or isinstance(many, Many) and not many.over.is_set()
        middle, named = (outcomes(many) if many else outcome(token, service.came(home, did, about, said), did) if said else "") + needing(home, token, [one for one in inbox if not only or one["app"] == only], only), ("Needs you", only)
    elif view == "launch":
        middle, named, on = launch(home, token, app, said), ("Launch", app), "launch"
        moving = moving or 'class="dot busy"' in middle
    elif view == "links":
        middle, named, on = links_view(home, token, app, said), ("Connections", app), "links"
        moving = moving or 'class="dot busy"' in middle
    elif view == "team":
        middle, named, on = team_view(home, token, app, said), ("Team", app), "team"
    elif view == "search":   # of every application, where none is chosen
        middle, named, on = searching(home, only, *looks), ("Search", only), "search"
    elif view == "done":
        done = [one for one in work if one.group == "done"]
        middle, named, on = '<h2>Done</h2><div class="rows">' + ("".join(f'<p><a href="{e("/?" + urllib.parse.urlencode({"only": app, **one.where}))}">{cut(one.title, 120, coded)}</a><br><small>{e(brief(one))}</small></p>' for one in done) or '<p class="meta">Nothing yet.</p>') + "</div>", ("Done", app), "done"
    else:
        fresh = view == "new" or view in ("", "work") and to and not said   # with nothing under way, a new task
        middle, named, on = "", ("New task" if fresh else "Chat", app), "new" if fresh else "chief"
    words = BEGINNINGS[int(begun) - 1] if begun in ("1", "2", "3") and not middle else ""
    if middle and on != "launch":   # there it stands at its place
        middle = alarm(home, token, app) + middle
    drawn = desk(named, side(token, now, inbox, app if only else "", app, found, work, on), f'<div class="work"><article>{middle}</article></div>' if middle else FRESH if on == "new" and to and not begun else conversation(home, app, said, anew=view == "new"),
                 field(token, app, open_, words, moving, one.key if one else "", view == "needs" and not only and len(found) > 1, cannot(home, app) if middle or on == "new" and (not to or begun) else "", to if on == "new" and not begun else ""), right)   # the conversation says it itself
    return keep_chosen(drawn, app) if only else drawn


def under_hood(home, token, now, inbox, said, box, view, port, out, commit, only, doing, within=None):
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
    named = ("Open a project",) if add else (HOOD[view], opened["name"] if opened else "", shown)
    row = "".join(f'<a class="tab{" on" if name == TABS[view] else ""}" href="/?view={name}">{HOOD[name]}</a>' for name in dict.fromkeys(TABS.values())) + ('<a class="tab" href="/?view=search">Search</a>' if listed else "")
    row = f'<section class="hood{" many" if tabs else ""}" aria-label="Details">{row}{choice(tabs, view, shown) if tabs else ""}</section>'
    top = (begins(named, renews(10) if view in ("system", "agents") and listed else renews(5) if doing.working and add else "") +   # the two pictures of now keep themselves current; nothing is typed on them, but for the first steps where there is no application, and the page that adds one is kept current while work is under way, when it holds no form
           f'{FIGURES}{header_bar(token, now, inbox, app, "" if add else row)}{"" if listed else begin(home, token, doing, within)}')
    if front:
        if add:   # one thing at a time: the list is one press away
            return top + (adding(home, token, doing, within) if listed else "") + "</html>"
        if not app:
            return top + f'<div class="wide">{ADD}{listing(found)}</div></html>'
        about = next((one for one in found if one["name"] == app), None)
        if about is None:   # known by what the record holds of it, and nothing of it waits
            stop = service.guard.stop_reason(None, home.stop_file) or service.run.stopped_alone(home, app) or ""
            about = {"name": app, "usable": False, "on": None, "problem": UNLISTED, "state": "halted" if stop else "idle", "waiting": 0, "queued": 0, "doing": None, "room": "", "ran": None, "stop": stop}
        kinds = next((one["kinds"] for one in ready.found(home, app)), ())
        needs = f'<p><a href="/?view=needs">{need_you(about["waiting"])}</a></p>' if about["waiting"] else ""
        ways = "" if tabs else LEAVE + ADD.replace("/?", "/?only=&amp;")   # both leave the choice, as the menu's All does where there is a menu
        return top + f'<div class="wide">{ways}{project(about, needs, service.drafts(home, app), service.made(home, app), service.start(home, app), kinds, inbox)}</div></html>'
    if view == "system":   # these two are asked for again and again, so of the pipeline only what is counted above is read for them
        slept = f'<p class="meta">{e(service.not_running_words(now["slept"]))}</p>' if now["slept"] else ""
        return top + f'<div class="wide">{slept}{system(service.topology(home, port, app), found)}</div></html>'
    if view == "agents":
        lines = service.log(home, limit=None)
        ran = [(place, line) for place, line in enumerate(lines) if line.get("job")]
        apart = [one for one in ran if tabs and not app and one[1].get("app") not in listed and one[1].get("app") != shown][-10:]   # room of their own: newer lines of the open tab's don't push them out
        last = sorted([one for one in ran if shown in (None, one[1].get("app"))][-25:] + apart, key=lambda one: -one[0])
        pictures = waits_for([one for one in service.graph(home, app=shown) if one.get("nodes")], inbox)
        return top + f'<div class="wide">{"".join(drawn(one, token) for one in pictures)}<p><a href="/?view=pipeline">All that waits, is held or was made lately</a></p>{crew(service.agents(home, lines, shown), [line for _, line in last], service.output(home, box[0], out) if out else None, inbox)}</div></html>'
    if view == "changes":
        return top + f'<div class="wide">{commits(service.commits(home, app=shown), service.commit(home, box[0], commit) if commit else None)}</div></html>'
    if view == "connections":
        import connect   # here, not at the top: it reads the modules this one does
        names = "".join(f'<li class="agent-row"><b><a href="{e("/?" + urllib.parse.urlencode({"only": one["name"], "view": "applications"}))}">{e(one["name"])}</a></b><small>{e(one["state"])}</small></li>' for one in found if not app or one["name"] == app)
        ways = ADD if not app else "" if tabs else LEAVE + ADD.replace("/?", "/?only=&amp;")   # as where one project is shown
        return top + (f'<div class="wide"><h3>Projects</h3>{f"<ul class=rows-of>{names}</ul>" if names else ""}{f"<p>{ways}</p>" if ways else ""}{speaking(home, token)}{connections(connect.connections(home, app))}'
                      f'<p><a href="/?view=system">See how it all fits together</a></p></div></html>')
    gone = [one for one in here if not one["listed"]]   # of every one no longer listed, in every tab, unless one application was chosen
    mine = [one for one in here if one["listed"] and shown in (None, one["app"])]   # what the open tab is about; the page never opens on what is of an application no longer listed
    yours, others = ([one for one in mine if bool(one["need"]["yours"]) is whose] for whose in (True, False))   # by what service.need says, as everywhere
    elsewhere = not yours and (any(one["need"]["yours"] for one in here) or any(app in (None, name) for name in now["goals"]))   # something needs the owner that is no item of this tab: one of another application, or a goal that fell short
    drafts, pictures = service.drafts(home, shown), waits_for(service.graph(home, app=shown), inbox)
    gone += strays(lambda: service.drafts(home)) + strays(lambda: service.recent(home, most=None))[:12]
    drawable, off = [one for one in pictures if one.get("nodes")], [one for one in pictures if not one.get("nodes")]
    chips = "".join(f'<span class="chip" title="{e(node["name"])}: {e(node["state"])}"><span class="dot {STANDS.get(node["state"], "wrong")}"></span>{e(node["name"])}</span>' for one in drawable for node in one["nodes"] if node["kind"] == "job")
    lit = f"{box[0]}/{box[1]}" if opened else ""   # the box that is shown in full
    item = service.item(home, yours[0]["id"], shares=True) if yours and not opened else None   # whole, with its verdict, as at its own address
    unlisted = "" if app else "".join(f'<a href="{e("/?" + urllib.parse.urlencode({"ask": one["id"]}))}">{cut(one["text"].splitlines()[0], 70, coded)}<br><small>{e(one["state"])} · {e(one["app"])} · {e(one["job"])} · asked</small></a>' for one in service.asks(home, but=listed))
    def link(one):
        return (f'<a class="{"on" if item and one["id"] == item["id"] else ""}" href="/?item={e(one["id"])}">{cut(title_of(one), 70, coded) or e(one["kind"])}'
                f'<br><small>{e(one["need"]["ask"] if "need" in one else one["status"])} · {e(one["app"])} · {e(one["job"])} · {e(one["kind"])}</small></a>')
    def group(name, items, empty=""):
        return f"<h3>{e(name)}</h3>" + "".join(link(one) for one in items) if items else f"<h3>{e(empty)}</h3>" if empty else ""
    engines_shown = "".join(f'<div class="job"><b>{e(one["name"])}</b> <small>{e(one["kind"])} · {e(one["runs"])} · {"ready" if one["ready"] else "<span class=stopped>can not be started</span>"}</small></div>'
                            for one in service.engines_set(home))
    import connect   # here, not at the top: it reads the modules this one does
    unconnected = "".join(unmet(line) for line in connect.state_of(home) if "NOT " in line or "none named" in line or "is not" in line)
    see = '<a href="/?view=needs">See what needs you</a>'
    body = boxed(opened, inbox) if opened else f'<p class="meta">{see if elsewhere else "Nothing needs you."}</p>'
    if opened and opened["kind"] == "job" and opened["mode"] != "shadow":
        body += f'<h3>Its freedom</h3><p>{button("demote", token, "Put " + opened["name"] + " in shadow", app=opened["app"], job=opened["name"])}</p>'
    if item:
        body = whole(home, token, item)
    return (top +
            f'<details class="flows" open><summary>Pipeline{chips}</summary>{"".join(drawn(one, token, lit) for one in drawable)}'
            f'{"<div class=offs>Not running: " + "".join(drawn(one, token) for one in off) + "</div>" if off else ""}</details>'
            f'<main><nav>{"<h3>Needs you</h3>" + see if elsewhere else group("Needs you", yours, "Nothing needs you")}{group("Goes on by itself", others)}{group("Drafts: nothing happens with these", drafts)}{group("Of applications no longer listed", gone)}{"<h3>Asked of applications no longer listed</h3>" + unlisted if unlisted else ""}'
            f'{group("Lately", service.recent(home, app=shown))}<h3>Engines</h3>{engines_shown or "<p class=meta>None is set up: nyx connect, in a terminal, lists the ones to connect.</p>"}{"<h3>Not connected</h3>" + unconnected if unconnected else ""}</nav>'
            f'<article>{f"<div class=said>{e(said)}</div>" if said else ""}{body}</article></main></html>')


def closing(token, work):
    """What the window of `nyx desktop` shows when it was closed while something was at work: it comes back once, to ask.
    It is a question and not a view: no header, for its two answers are the ways on, and nothing read that could keep it waiting."""
    says = (f"<h2>Work is under way</h2><p>{e(work[:1].upper() + work[1:])}. Closing Nyx ends it, and what it has done so far may be lost.</p>" if work
            else "<h2>Close Nyx?</h2><p>Nothing is under way.</p>")
    return (begins(("Close Nyx?",), '<meta http-equiv="refresh" content="5">') + f'<section class="closing"><b>Nyx</b>{says}'
            f'<div class="choices">{button("keep", token, "Keep Nyx open")}{button("close", token, "End it and close" if work else "Close Nyx", "halt" if work else "")}</div></section></html>')


def about_at(app, id):
    """The address of what words to the chief were about, by the id chief.open_item gave it: an asking, or an item."""
    kind, _, asking = id.partition("/")
    return "/?" + urllib.parse.urlencode({"only": app, **({"ask": asking} if kind == "owner" and asking else {"item": id})})


def chief_at(app, **more):
    """The address of the conversation with this application's chief."""
    return "/chief?" + urllib.parse.urlencode({"only": app, **more})


# The one script there is, on an application's home alone, for the field. Without it the button sends, and nothing is said of Enter.
# Words not yet sent are kept for this window alone, by the browser, for each thing they are about, so that a look at another costs none of them.
# A beginning that is pressed fills the field where it stands, behind words that are there. The page asks the server for itself, and what became another is changed where it stands (`become`): no page and no frame is loaded anew
# under its reader, so nothing flashes, what was unfolded, typed and scrolled to stays, and so does why something was refused. Only what became a page about another piece of work is loaded as one.
# What stands about a piece of work is left as it is while something is being written or chosen on it. The conversation's frame holds no script: this one draws it, an answer as it is being said, and sends its buttons.
# The list of commands is moved through with the arrows. Words such as "start" send nobody a question where a plan waits: they lead to its button.
# While they are on their way the field is locked, and says so; Escape opens it again, and takes back nothing that has arrived: what was said is asked for again then, and once more for words that arrived late.
# Words that did not arrive go back into the field, under the number their form had: sent again, they are asked once.
BECOME = """
const become = (now, next) => {   // makes one part of a page what the server says it is now, touching only what differs
  if (now.nodeType !== 1) { if (now.data !== next.data) now.data = next.data; return; }
  if (now.isEqualNode(next)) return;
  for (const {name} of [...now.attributes]) if (name !== "open" && !next.hasAttribute(name)) now.removeAttribute(name);   // what is unfolded is the reader's
  for (const {name, value} of next.attributes) if (name !== "open" && now.getAttribute(name) !== value) now.setAttribute(name, value);
  if (now.nodeName === "TEXTAREA" && now.value !== now.defaultValue) return;   // and so is what they wrote
  let at = now.firstChild; const kind = one => one.nodeName + " " + (one.id || one.className || ""), away = (from, what) => { let steps = 0; for (let one = from; one; one = one.nextSibling, steps++) if (kind(one) === what) return steps; return Infinity; };
  for (const one of [...next.childNodes]) {
    if (at && !one.id && !at.id && at.nodeName !== one.nodeName) {   // something was taken out before this, or put in: what stands nearer tells which
      const out = away(at, kind(one)); if (out < Infinity && out <= away(one, kind(at))) for (let left = out; left; left--) { const gone = at; at = at.nextSibling; gone.remove(); }
    }
    const there = one.id ? [...now.children].find(each => each.id === one.id) : at && !at.id && at.nodeName === one.nodeName ? at : null;
    if (!there) { now.insertBefore(now.ownerDocument.importNode(one, true), at); continue; }
    if (there === at) at = at.nextSibling; else now.insertBefore(there, at);
    become(there, one);
  }
  while (at) { const left = at; at = at.nextSibling; left.remove(); }
};
"""
SCRIPT = BECOME + """
const form = document.querySelector('form[action$="/chief-ask"]'), box = form.elements.text, line = document.createElement("p"), about = form.elements.about;
const mine = "unsent " + form.elements.only.value + (about ? " " + (form.dataset.piece || about.value) : ""), says = "/ for commands";
const parts = from => [".side", ".mid .work"].map(one => (from.querySelector(one) || {}).outerHTML).join(""); let was = parts(document);   // as the server wrote it, before anything here changes it
const asked = async (where, how) => { const answer = await fetch(where, {cache: "no-store", ...how}); return new DOMParser().parseFromString(await answer.text(), "text/html"); };
const keep = words => { try { words ? sessionStorage.setItem(mine, words) : sessionStorage.removeItem(mine); } catch {} };
const kept = () => { try { return sessionStorage.getItem(mine) || ""; } catch { return ""; } };
const unlock = () => { box.readOnly = false; line.textContent = says; keep(box.value); };
const talk = document.querySelector("iframe"), store = (name, words) => { try { if (words === undefined) return sessionStorage.getItem(name); sessionStorage.setItem(name, words); } catch { return null; } };
const inside = () => talk && talk.contentDocument && talk.contentDocument.body, dressed = new WeakSet();
const cards = () => { for (const task of inside().querySelectorAll(".proposal textarea")) {   // what the owner changed on a card is kept for this window
  if (dressed.has(task)) continue;
  dressed.add(task);
  const id = "task " + task.form.elements.turn.value, left = store(id);
  if (left) task.value = left;
  task.addEventListener("input", () => store(id, task.value)); } };
const held = change => {   // the newest stands at the bottom and is followed there, by the sheet alone; who has scrolled up to read is kept at their place
  const roll = inside().querySelector(".turns"), was = roll ? [roll.scrollTop, roll.scrollHeight] : [0, 0]; change();
  if (roll && was[0] < -40 && roll.scrollTop === was[0]) roll.scrollTop -= roll.scrollHeight - was[1];
};
const still = matchMedia("(prefers-reduced-motion: reduce)");
let flows = null;   // the answer under way: which turn it is of, how much of it stands here, and the page that holds all of it so far
const cut = (all, most) => {   // the first letters of an answer, with the marks around them
  const part = all.cloneNode(true), walk = part.ownerDocument.createTreeWalker(part, NodeFilter.SHOW_TEXT); let left = most, last = null;
  while (left > 0 && walk.nextNode()) { last = walk.currentNode; if (last.data.length > left) last.data = last.data.slice(0, left); left -= last.data.length; }
  if (!last) { part.replaceChildren(); return part; }
  for (let one = last; one !== part; one = one.parentNode) while (one.nextSibling) one.nextSibling.remove();   // what comes after them is not there yet
  return part;
};
const said_ = (from, id) => { const turn = from.querySelector("#" + CSS.escape(id)); return turn && turn.querySelector(":scope > .theirs"); };
const flow = now => {   // letter after letter, as fast as they come: what is behind is caught up with within a moment
  if (!flows) return;
  const all = said_(flows.page, flows.id), whole = all ? all.textContent.length : 0;
  flows.shown = Math.min(whole, flows.shown + Math.max(.06, (whole - flows.shown) / 450) * Math.max(0, Math.min(100, now - flows.at))); flows.at = now;   // a frame's clock can read a hair earlier than the moment noted in draw: no time has passed then, and no letter is taken back
  const here = said_(inside(), flows.id); if (here && all) held(() => become(here, cut(all, Math.floor(flows.shown))));
  if (flows.shown < whole) return void requestAnimationFrame(flow);
  flows.moves = false; if (flows.over) { const page = flows.page; flows = null; draw(page); }
};
const draw = page => {   // the conversation as it is now
  const body = inside(), said = body.querySelector(".top .said"), top = page.querySelector(".top");
  if (!top) return;
  if (said && !top.querySelector(".said")) top.append(page.importNode(said, true));   // why a button did nothing stays until the next one
  const busy = page.querySelector(".turn:has(> .theirs + .meta > .dot.busy)"), id = busy ? busy.id : flows && said_(page, flows.id) ? flows.id : "";
  if (!id || still.matches) flows = null;
  else {
    if (!flows || flows.id !== id) flows = {id, shown: said_(body, id) ? said_(body, id).textContent.length : 0, at: performance.now(), moves: false};
    flows.page = page; flows.over = !busy;
    if (flows.over && flows.shown < said_(page, id).textContent.length) { if (!flows.moves) { flows.moves = true; flows.at = performance.now(); requestAnimationFrame(flow); } return; }   // what comes with its end is shown at its end
    if (flows.over) flows = null;
  }
  const next = flows ? page.cloneNode(true) : page;
  if (flows) { const all = said_(next, id); all.replaceWith(cut(all, Math.floor(flows.shown))); }
  held(() => become(body, next.body)); cards();
  if (flows && !flows.moves) { flows.moves = true; flows.at = performance.now(); requestAnimationFrame(flow); }
};
let sending = 0, following = 0;   // while words are on their way the frame shows them, and is asked for by nobody else
const follow = async () => {
  clearTimeout(following); const mine = {}; follow.last = mine;
  if (!sending) try { const page = await asked(talk.src); if (follow.last === mine && !sending) draw(page); } catch {}   // Nyx is closed, or busy: looked at again
  if (follow.last === mine) following = setTimeout(follow, +inside().dataset.again || 10000);
};
const again = () => { if (talk) follow(); };
const met = () => {   // once for each document the frame loads, which it does by itself once
  if (!inside() || !inside().querySelector(".top") || dressed.has(talk.contentDocument)) return;
  dressed.add(talk.contentDocument); cards(); clearTimeout(following); following = setTimeout(follow, +inside().dataset.again || 10000);
  if (talk.contentWindow.location.hash === "#started") look();   // the new piece of work stands on the left
  talk.contentDocument.addEventListener("submit", async event => {
    const by = event.submitter, to = new URL(by && by.getAttribute("formaction") || event.target.getAttribute("action"), location.href), given = new URLSearchParams(new FormData(event.target));
    event.preventDefault();
    if (sending) return;
    if (by) by.disabled = true;
    sending++; let page = null;
    try { page = await asked(to, {method: "POST", body: given}); } catch {}
    sending--; if (by) by.disabled = false;
    const said = inside().querySelector(".top .said"); if (said) said.remove();
    if (!page || !page.querySelector(".top")) { line.textContent = "Nyx did not answer. Press it again."; return follow(); }
    draw(page); follow(); if (to.pathname.endsWith("/chief-start")) look();
  });
};
if (talk) talk.addEventListener("load", met);
const side = document.querySelector(".side nav"), at = "side " + form.elements.only.value;
if (side) {
  const done = side.querySelector(".finished"), way = "done " + form.elements.only.value;
  if (done && store(way) === "open") done.open = true;   // as this window left it; where what is open is among it, it is open whatever was left
  side.addEventListener("click", event => { const one = event.target.closest(".finished > summary"); if (one) store(way, one.parentNode.open ? "shut" : "open"); });   // before it turns
  side.scrollTop = +store(at) || 0;
  const on = side.querySelector(":scope > .on, .finished > .on"); if (on) on.scrollIntoView({block: "nearest"});
  addEventListener("pagehide", () => store(at, String(side.scrollTop)));
}
const change = document.querySelector("aside"), fold = shut => { const folds = change && change.querySelector(".fold"); if (!folds) return; change.classList.toggle("shut", shut); folds.setAttribute("aria-expanded", String(!shut)); folds.title = shut ? "Show" : "Fold away";
    const next = new URL(location.href); shut ? next.searchParams.delete("change") : next.searchParams.set("change", "no"); folds.href = next; };   // for another tab, which opens as the button says
if (change) {
  const here = new URL(location.href);
  if (here.searchParams.get("change") === "no") { store("change", "shut"); here.searchParams.delete("change"); history.replaceState(history.state, "", here); }   // the address says it once, and from then on the button does
  fold(store("change") === "shut");
  change.addEventListener("click", event => {
    if (!event.target.closest(".fold") || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault(); const shut = !change.classList.contains("shut"); fold(shut); store("change", shut ? "shut" : "open");
  });
}
line.className = "meta"; line.setAttribute("role", "status"); box.after(line);
const before = kept(), anew = (performance.getEntriesByType("navigation")[0] || {}).type === "navigate";
if (before) box.value = !anew || before.includes(box.value) ? before : before + "\\n" + box.value;
unlock(); box.setSelectionRange(box.value.length, box.value.length); const first = document.querySelector(".search input[type=text]") || box; first.setSelectionRange(first.value.length, first.value.length); first.focus({preventScroll: true});   // where words are looked for, that is what is typed first
const list = form.querySelector(".typed"), typed = [...list.children];
const offer = () => { const begun = /^\\/[a-z]*$/i.test(box.value) && !box.readOnly;   // while its name is typed, and not after
  for (const one of typed) one.hidden = !one.value.startsWith(box.value.toLowerCase());
  list.hidden = !begun || typed.every(one => one.hidden); mark(0); };
let at_ = 0;   // which of the commands on show is marked: the arrows move it, Enter and Tab take it
const mark = to => { const shown = list.hidden ? [] : typed.filter(one => !one.hidden); at_ = shown.length ? (to + shown.length) % shown.length : 0;
  for (const one of typed) { one.classList.toggle("on", one === shown[at_]); one.setAttribute("aria-selected", String(one === shown[at_])); }
  box.setAttribute("aria-expanded", String(!!shown.length)); shown.length ? box.setAttribute("aria-activedescendant", shown[at_].id) : box.removeAttribute("aria-activedescendant");
  if (shown.length) shown[at_].scrollIntoView({block: "nearest"}); };
box.setAttribute("aria-controls", "typed"); box.setAttribute("aria-autocomplete", "list");
for (const one of typed) one.addEventListener("click", () => { box.value = one.value; keep(box.value); box.focus(); offer(); if (!one.value.endsWith(" ")) form.requestSubmit(); });
offer();
let wrote = 0;
box.addEventListener("input", () => { wrote = Date.now(); keep(box.value); offer(); });
const ways = [...document.querySelectorAll("a[data-begin]")], begun = ways.map(way => way.textContent);
for (const way of ways) way.addEventListener("click", event => {
  event.preventDefault();
  if (box.readOnly) return;
  box.value = !box.value.trim() || begun.includes(box.value) ? way.textContent : box.value.trimEnd() + "\\n" + way.textContent;
  keep(box.value); box.focus();
});
const yes = () => document.querySelector('form[action$="/approve-all"] button'), revise = () => document.querySelector(".revise");   // a plan is answered with a key as well, while nothing is typed: Escape leaves the field, a approves, s asks for changes
addEventListener("keydown", event => {
  if (!yes() || event.ctrlKey || event.metaKey || event.altKey || event.repeat || event.target.closest("input, textarea, select")) return;
  if (event.key === "a") yes().click();
  if (event.key === "s" && revise()) { event.preventDefault(); revise().open = true; revise().querySelector("textarea").focus(); }
});
let listens = false;   // whether what the chief says in short can be heard
const count = () => {   // the two answers to what is ticked name its number, and wait until something is
  const all = document.querySelectorAll('input[form="many"]:checked').length;
  for (const one of document.querySelectorAll("#many button[data-says]")) { one.textContent = one.dataset.says + (all ? ` (${all})` : ""); one.disabled = !all; }
};
document.addEventListener("change", event => { if (event.target.matches('input[form="many"]')) count(); });
addEventListener("pageshow", () => count());
const dress = () => {   // what this script adds to a page, and adds again to a part of it that was changed
  if (listens) for (const one of document.querySelectorAll(".in-short")) { if (one.querySelector(".hear")) continue; const press = document.createElement("button"); press.type = "button"; press.className = "hear"; press.textContent = "Listen"; press.addEventListener("click", () => plays ? hush() : aloud(one.dataset.says)); one.append(press); }
  count();
  if (yes()) yes().title = "a";
  if (revise()) revise().querySelector("summary").title = "s";
  for (const code of document.querySelectorAll(".typed-in code")) {   // a command the owner carries out: it is copied with a press; a click in it marks all of it, where a window has no clipboard
    if (code.nextElementSibling && code.nextElementSibling.className === "small copies") continue;
    const copy = document.createElement("button"); copy.type = "button"; copy.className = "small copies"; copy.textContent = "Copy"; code.after(copy);
    copy.addEventListener("click", async () => { try { await navigator.clipboard.writeText(code.textContent); copy.textContent = "Copied"; } catch { getSelection().selectAllChildren(code); copy.textContent = "Marked: press Ctrl+C"; } });
  }
};
dress();
const live = () => document.querySelector("pre.live"); if (live()) live().scrollTop = live().scrollHeight;
const folds_ = () => [...document.querySelectorAll(".mid .work details")], named = one => one.querySelector("summary").textContent.replace(/[0-9]+/g, "");
const chosen = () => folds_().some(one => one.open && one.querySelector("form")) || [...document.querySelectorAll("input, textarea")].some(one => one !== box && one.id !== "work" && (/^(checkbox|radio)$/.test(one.type) ? one.checked !== one.defaultChecked : one.value !== one.defaultValue));   // something is being answered here: a box to tick has a value of its own, whatever was ticked
const used = () => box.readOnly || chosen();
const work = document.querySelector(".mid .work");
try { const back = JSON.parse(store("back") || "null"); store("back", "null");   // loaded anew by itself: what was open and where it was read stay
  if (back && back.at === location.href) { for (const one of folds_()) if (back.open.includes(named(one))) one.open = true; if (work) work.scrollTop = back.top; } } catch {}
const PARTS = [".side", ".mid .work", "aside"], about_ = from => (from.dataset.piece || "") + " " + !!from.elements.about + " " + !!from.elements.to;
const alike = page => { const next = page.querySelector('form[action$="/chief-ask"]'); return !!next && about_(next) === about_(form) && !!page.querySelector("iframe") === !!talk && PARTS.every(one => !page.querySelector(one) === !document.querySelector(one)); };
const show = page => {   // the page is still about the same: only what differs is changed, and nothing is loaded
  const low = live() && live().scrollTop + live().clientHeight >= live().scrollHeight - 4, next = page.querySelector('form[action$="/chief-ask"]');
  for (const one of document.querySelectorAll(".copies")) one.remove();
  for (const one of PARTS) if (document.querySelector(one)) become(document.querySelector(one), page.querySelector(one));
  for (const name of ["token", "about"]) if (form.elements[name]) form.elements[name].value = next.elements[name].value;
  for (const one of form.querySelectorAll("p.about")) one.remove();
  for (const one of [...next.querySelectorAll("p.about")]) box.before(document.importNode(one, true));
  next.dataset.moving ? form.dataset.moving = "yes" : delete form.dataset.moving;
  document.title = page.title; fold(store("change") === "shut"); dress(); if (live() && low) live().scrollTop = live().scrollHeight;
  was = parts(page);
};
let looking = 0;
const look = async () => {
  clearTimeout(looking); let page = null;
  try { const answer = await fetch(location.href, {cache: "no-store"}); if (answer.ok) page = new DOMParser().parseFromString(await answer.text(), "text/html"); } catch {}   // Nyx is closed, or busy: looked at again
  clearTimeout(looking); looking = setTimeout(look, form.dataset.moving ? 5000 : 10000);   // work can begin by itself: a page of nothing under way looks too, less often
  if (!page || parts(page) === was) return;
  if (used()) { if (!box.readOnly) line.textContent = "There is something new here. It is shown once you are done, or load the page again."; return; }
  if (alike(page)) { if (line.textContent.startsWith("There is something new")) line.textContent = says; return show(page); }
  if (box.value && Date.now() - wrote < 15000) return;
  if (starts || call && (call.speaking || call.hearing || call.words.length || plays)) return;   // nobody is cut off in the middle of a sentence
  store("back", JSON.stringify({at: location.href, open: folds_().filter(one => one.open).map(named), top: work ? work.scrollTop : 0})); location.reload();
};
if (form.dataset.stands && location.pathname.endsWith("/chief-ask")) history.replaceState(null, "", "chief?only=" + encodeURIComponent(form.elements.only.value));   // the page an answer brought has no address of its own to be asked for again
looking = setTimeout(look, form.dataset.moving ? 5000 : 10000);
box.addEventListener("keydown", event => {
  const taken = list.hidden || event.isComposing || event.keyCode === 229 ? null : typed.find(one => one.classList.contains("on"));
  if (taken && !event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") { event.preventDefault(); mark(at_ + (event.key === "ArrowDown" ? 1 : -1)); return; }
    if (event.key === "Tab" && box.value !== taken.value) { event.preventDefault(); box.value = taken.value; keep(box.value); offer(); return; }
    if (event.key === "Enter") { event.preventDefault(); if (!event.repeat) taken.click(); return; }
    if (event.key === "Escape") { event.preventDefault(); list.hidden = true; mark(0); return; }
  }
  if (event.key === "Escape" && !box.readOnly && !box.value) box.blur();
  if (event.key === "Escape" && box.readOnly) { sent.abort(); stop(); unlock(); again(); setTimeout(again, 5000); }
  if (event.key !== "Enter" || event.shiftKey || event.isComposing || event.keyCode === 229) return;
  event.preventDefault();
  if (!event.repeat && !box.readOnly && box.value.trim()) form.requestSubmit();
});
const begins = /^(please )?(start|begin|approve|go|yes|ok|okay)( (ahead|and|it|this|the|plan|start|build|building|work))*[.!]*$/i;
if (talk) met();
let sent = new AbortController();
const send = async words => {   // the conversation is open: the words stand in it at once, and the page stays
  const given = new URLSearchParams(new FormData(form)), body = inside(), turns = body.querySelector(".turns"), shape = talk.className, mine = talk.contentDocument.createElement("div"), bubble = mine.cloneNode(), way = mine.cloneNode();
  mine.className = "turn"; bubble.className = "mine"; bubble.textContent = words; way.className = "meta"; way.textContent = "Sending"; mine.append(bubble, way);
  if (turns) { turns.prepend(mine); turns.scrollTop = 0; }
  talk.className = ""; const old = document.querySelector(".mid > .said"), first = document.querySelector(".mid .fresh"); if (old) old.remove(); if (first) first.hidden = true;
  sent = new AbortController(); sending++; let page = null;
  try { page = await asked("chief-ask", {method: "POST", body: given, signal: sent.signal}); } catch {}
  sending--; const next = page && page.querySelector('form[action$="/chief-ask"]');
  if (!next || next.elements.text.value) mine.remove();   // else it stands there until the conversation is drawn with it
  if (!next) {
    if (sent.signal.aborted) return;
    if (page) return HTMLFormElement.prototype.submit.call(form);   // an answer that is no such page, as from an earlier start of Nyx, is shown as it is
    unlock(); if (first) first.hidden = false; talk.className = shape; box.value = box.value || words; keep(box.value); line.textContent = "Nyx did not answer. Your words are here: send them again, and they are asked once."; return follow();
  }
  form.elements.once.value = next.elements.once.value;
  const left = next.elements.text.value, said = page.querySelector(".mid > .said");   // the words come back where they were not taken, and why
  if (said) talk.after(document.importNode(said, true));
  if (first) page.querySelector(".mid .fresh") ? first.hidden = false : first.remove();
  talk.className = page.querySelector("iframe") ? page.querySelector("iframe").className : ""; unlock(); box.value = left || box.value; keep(box.value); offer(); box.focus();
  if (alike(page)) show(page);
  follow();
};
form.addEventListener("submit", event => {
  const words = box.value.trim(), leaves = event.submitter && event.submitter.name === "leave";
  if (box.readOnly) return event.preventDefault();
  if (yes() && begins.test(words)) { event.preventDefault(); line.textContent = "That is said with a button: press " + yes().textContent + "."; yes().focus(); return; }   // the yes is to the tasks that stand here, and never read out of words
  const stays = inside() && location.pathname.endsWith("/chief") && !leaves && !words.startsWith("/") && !form.elements.to;
  if (stays) { event.preventDefault(); if (!words) return; send(box.value); }
  box.readOnly = true; list.hidden = true; line.textContent = "Sending. Escape opens the field again."; keep(""); if (stays) box.value = ""; });
addEventListener("pageshow", event => { if (event.persisted) unlock(); });
// The voice, where its owner switched it on: a conversation, begun once and open until it is ended. What is said between two pauses goes the way of typed words,
// the answer is read as it comes, sentence after sentence, and who speaks into it is heard. Words that were heard press nothing.
const token_ = () => ({"X-Nyx-Token": form.elements.token.value}), talks = document.createElement("button"), mutes = document.createElement("button");
let starts = false;   // it is being begun: the browser may be asking its owner for the microphone
let call = null;   // the conversation: its microphone, what was heard and is not sent yet, and what is still to be read aloud
let sounds = null, plays = null; const line_ = [];   // what plays, the sentence that is playing, and those that follow it
const hush = () => { line_.length = 0; if (plays) { const one = plays; plays = null; one.stop(); } };
const sound = async words => { const answer = await fetch("voice-say", {method: "POST", headers: token_(), body: words}); if (!answer.ok) throw new Error(await answer.text()); return sounds.decodeAudioData(await answer.arrayBuffer()); };
const plays_ = async () => {   // one after another; each is fetched while the one before it is heard
  if (plays || !line_.length) return;
  const mine = plays = {stop() {}}, next = line_.shift();
  try {
    const all = await next.sound; if (plays !== mine) return;
    const one = sounds.createBufferSource(); one.buffer = all; one.connect(sounds.destination); plays = one; if (sounds.state !== "running") await sounds.resume();
    one.onended = () => { if (plays === one) { plays = null; if (call) { call.quiet = Date.now(); if (next.to) call.heard = next.to; } plays_(); } }; one.start();
  } catch (why) { if (plays === mine) plays = null; line.textContent = why.message || "It could not be read aloud."; plays_(); }
};
const aloud = (words, to) => { if (!words.trim()) return; if (!sounds) sounds = new AudioContext(); const one = {sound: sound(words), to}; one.sound.catch(() => {}); line_.push(one); if (call) call.told = (call.told + " " + words).slice(-2000); plays_(); };
const wave = (parts, rate) => {   // what was said as a wav of 16 bits, at a rate a model of speech takes
  const step = Math.max(1, Math.floor(rate / 16000)), from = new Float32Array(parts.reduce((sum, one) => sum + one.length, 0)); let at = 0; for (const one of parts) { from.set(one, at); at += one.length; }
  const count = Math.floor(from.length / step), view = new DataView(new ArrayBuffer(44 + 2 * count)), text = (at, words) => [...words].forEach((one, number) => view.setUint8(at + number, one.charCodeAt(0))), hz = Math.round(rate / step);
  text(0, "RIFF"); view.setUint32(4, 36 + 2 * count, true); text(8, "WAVEfmt "); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true); view.setUint32(24, hz, true); view.setUint32(28, 2 * hz, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true); text(36, "data"); view.setUint32(40, 2 * count, true);
  for (let number = 0; number < count; number++) { let sum = 0; for (let each = 0; each < step; each++) sum += from[number * step + each]; view.setInt16(44 + 2 * number, Math.max(-1, Math.min(1, sum / step)) * 32767, true); }
  return view.buffer;
};
const bare = words => words.toLowerCase().replace(/[^\\p{L}\\p{N}]+/gu, " ").trim();
const heard_ = (mine, bytes) => {   // one after another, so that what was said first is sent first
  mine.hearing++;
  const before = mine.line, told = mine.told;
  mine.line = (async () => {
    try {
      const answer = await fetch("voice-hear", {method: "POST", headers: {...token_(), "Content-Type": "audio/wav"}, body: bytes}), words = (await answer.text()).trim(); await before;
      if (call !== mine) return;
      const echo = bare(words).split(" ").length > 2 && (" " + bare(told) + " ").includes(" " + bare(words) + " ");   // its own voice, come back through the room
      if (!answer.ok) mine.why = words; else if (bare(words) && !echo) { mine.why = ""; mine.words.push(words); if (mine.into && mine.turn) { mine.seen.add(mine.turn); mine.turn = ""; } }   // who speaks into an answer wants no more of it; what was not begun yet is still to be heard
    } catch { mine.why = "Nyx did not answer."; } finally { mine.hearing--; }
  })();
};
const keeps_ = () => { const mine = call; if (mine && mine.seen) store(spot_, JSON.stringify({seen: [...mine.seen].slice(-60), turn: mine.turn, heard: mine.heard, text: mine.text.slice(0, 40)})); };   // where the talk stands, for the next page of this window
const ends = () => { starts = false; const mine = call; if (!mine) return; call = null; clearInterval(mine.beat); hush(); for (const each of mine.way.getTracks()) each.stop(); mine.ear.disconnect(); store("talking", "0"); store("muted", "0"); store(spot_, "null"); talks.textContent = "Talk"; talks.classList.remove("on"); mutes.hidden = true; if (!box.readOnly) line.textContent = says; };
const draft_ = "draft " + form.elements.only.value, spot_ = "talk " + form.elements.only.value;
const gives = () => { const left = store(draft_); if (left && !box.value && !box.readOnly && !sending) { box.value = left; keep(left); store(draft_, ""); } };   // what was half written when something was said comes back
const spoken = turn => {   // the words of an answer as they stand now, a line for each of its parts, without what no ear wants
  const all = turn.querySelector(":scope > .theirs"); if (!all) return ""; const copy = all.cloneNode(true);
  for (const one of copy.querySelectorAll("pre, table")) one.remove();
  for (const one of copy.querySelectorAll("p, li, h1, h2, h3, h4, h5, h6, br")) one.after("\\n");
  return copy.textContent;
};
const goes = mine => {   // ten times a second: what was heard is sent, what is answered is read, and the line says whose turn it is
  const body = inside(), all_ = body ? [...body.querySelectorAll(".turns > .turn[id]")].reverse() : [], now = Date.now(), works = one => !!one.querySelector(".dot.busy"), answers = one => !!one.querySelector(":scope > .theirs");
  if (body && !mine.seen && body.querySelector(".top")) {   // what was answered before the talk is not read; on another page of it, what was not heard yet is
    let left = null; try { left = JSON.parse(store(spot_) || "null"); } catch {}
    mine.seen = new Set(left ? left.seen : all_.filter(one => !works(one)).map(one => one.id)); if (left && left.turn) { mine.turn = left.turn; mine.read = mine.heard = left.heard; mine.text = left.text; }
  }
  if (mine.seen && !mine.speaking && !mine.hearing && !sending) {
    const turn = all_.find(one => one.id === mine.turn) || all_.find(one => !mine.seen.has(one.id) && (works(one) || answers(one)));
    if (turn) {
      const over = !works(turn) && !(flows && flows.id === turn.id), all = over ? spoken(turn) : spoken(turn).trimEnd();   // the line that is being written has no end yet
      if (mine.turn !== turn.id) { mine.turn = turn.id; mine.read = mine.heard = 0; mine.text = ""; }
      if (!all.startsWith(mine.text) && !(mine.text.startsWith(all) && !over)) mine.read = mine.heard = 0;   // it says something else now: what it said before was on its way to this
      if (mine.read < all.length) {
        const rest = all.slice(mine.read), ends_ = over ? rest.length : Math.max(...[...rest.matchAll(/[.!?](?=\\s)|\\n(?=\\s*\\S)/g)].map(one => one.index + 1), 0);
        if (ends_ && mine.read < 900) { mine.read += ends_; rest.slice(0, ends_).trim() ? aloud(rest.slice(0, ends_), mine.read) : 0; if (mine.read >= 900 && mine.read < all.length) aloud("The rest is on the page."); }
      }
      mine.text = all.slice(0, Math.min(40, mine.read));   // of what was read alone: the end of a line that is being written may still change
      if (over && (mine.read >= all.length || mine.read >= 900) && !plays && !line_.length) { if (!all.trim()) aloud("That could not be answered. The page says why."); mine.seen.add(turn.id); mine.turn = ""; }
    }
  }
  if (mine.words.length && !mine.speaking && !mine.hearing && !box.readOnly && !sending) {
    const words = mine.words.splice(0).join(" "); mine.last = now;
    if (yes() && begins.test(words)) aloud("That is your yes, and it is a button: press " + yes().textContent + ".");   // a yes is pressed, and never read out of a voice
    else if (form.elements.to) { box.value = (box.value.trim() + " " + words).trim(); keep(box.value); }   // what begins work at once is sent by hand
    else { if (box.value.trim()) store(draft_, box.value); if (!form.elements.aloud) { const one = document.createElement("input"); one.type = "hidden"; one.name = "aloud"; form.append(one); } form.elements.aloud.value = "yes"; box.value = words; form.requestSubmit(); form.elements.aloud.value = ""; }
  }
  if (now - Math.max(mine.last, mine.quiet) > 600000) { ends(); line.textContent = "The talk ended: nothing was said for ten minutes."; return; }
  const says_ = mine.why || (mine.muted ? "Your microphone is off. The talk goes on." : mine.speaking ? "Listening to you" : mine.hearing ? "Understanding what you said" : plays || line_.length ? "Speaking. Talk to interrupt." : sending || all_.some(works) ? "Thinking" : "Listening. Just talk.");
  if (line.textContent !== says_) line.textContent = says_;
};
const begins_ = async () => {
  if (call || starts) return;
  starts = true; talks.textContent = "End the talk"; line.textContent = "Waiting for the microphone";
  let way = null; const off = words => { if (way) for (const each of way.getTracks()) each.stop(); if (starts) { starts = false; talks.textContent = "Talk"; line.textContent = words; } };
  try {
    if (!sounds) sounds = new AudioContext();
    way = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}}); if (!starts) return off("");
    await Promise.race([sounds.resume(), new Promise(done => setTimeout(done, 1500))]); if (!starts) return off("");
    if (sounds.state !== "running") return off("Press Talk to go on talking.");   // the browser wants a press first
  } catch { return off("This window may not use the microphone. Allow it for this page, and press Talk again."); }
  starts = false;
  const ear = sounds.createScriptProcessor(4096, 1, 1), mine = call = {way, ear, words: [], line: null, hearing: 0, speaking: false, muted: store("muted") === "1", seen: null, turn: "", text: "", read: 0, heard: 0, told: "", into: false, last: Date.now(), quiet: 0, why: ""};
  const each = 4096 / sounds.sampleRate * 1000; let kept_ = [], loud = 0, still_ = 0, levels = [];   // the pieces kept, how long it is loud and how long it is quiet, in ms, and how loud it was of late
  ear.onaudioprocess = event => {
    if (call !== mine) return;
    if (mine.muted) { kept_ = []; levels = []; loud = still_ = 0; mine.speaking = false; return; }
    const piece = new Float32Array(event.inputBuffer.getChannelData(0)); let sum = 0; for (const one of piece) sum += one * one;
    const level = Math.sqrt(sum / piece.length); levels.push(level); if (levels.length * each > 5000) levels.shift();
    const over = level > Math.max(.01, Math.min(...levels) * 2.5) * (plays ? 2 : 1);   // the quietest moment of the last seconds is what the room sounds like: nobody speaks that long without one. While Nyx speaks, a little of that comes back
    kept_.push(piece);
    if (over) { loud += each; still_ = 0; } else { still_ += each; if (!mine.speaking) loud = Math.max(0, loud - each); }
    if (!mine.speaking) { while (kept_.length * each > 900) kept_.shift(); if (loud > (plays ? 330 : 160)) { mine.speaking = true; mine.last = Date.now(); mine.into = !!(plays || line_.length || mine.heard); hush(); mine.read = mine.heard; } return; }   // what came just before it was sure is a part of it. Where it was no speech, the answer goes on with the sentence it broke off
    if (still_ > 1000 || kept_.length * each > 120000) { const all = kept_; kept_ = []; loud = still_ = 0; mine.speaking = false; mine.last = Date.now(); heard_(mine, wave(all, sounds.sampleRate)); }
  };
  sounds.createMediaStreamSource(way).connect(ear); ear.connect(sounds.destination);   // it gives out nothing, and runs only where it is connected
  mine.beat = setInterval(() => goes(mine), 100); store("talking", "1"); talks.textContent = "End the talk"; talks.classList.add("on"); mutes.hidden = false; mutes.textContent = mine.muted ? "Unmute" : "Mute";
  fetch("voice-hear", {method: "POST", headers: {...token_(), "Content-Type": "audio/wav"}, body: wave([new Float32Array(16000)], 16000)}).catch(() => {});   // the model of speech is loaded while the first words are said
};
const voices = async () => {
  try { if ((await (await fetch("voice")).text()) !== "on") return; } catch { return; }
  listens = true; dress();
  if (!navigator.mediaDevices || !window.AudioContext) return;
  for (const one of [mutes, talks]) { one.type = "button"; one.className = "talks"; } mutes.hidden = true; talks.textContent = "Talk"; talks.title = "Talk with your chief instead of typing";
  talks.addEventListener("click", () => { if (starts) { starts = false; talks.textContent = "Talk"; line.textContent = says; } else call ? ends() : begins_(); }); mutes.addEventListener("click", () => { if (call) { call.muted = !call.muted; store("muted", call.muted ? "1" : "0"); mutes.textContent = call.muted ? "Unmute" : "Mute"; } });
  const sends = form.querySelector("button:not([type=button]):not([name=leave])"); sends.before(mutes, talks);
  addEventListener("pagehide", keeps_); setInterval(gives, 300);
  if (store("talking") === "1") begins_();   // the conversation goes on where its owner goes to another page of this window
};
voices();
"""
RENEWS = BECOME + """
const pace = page => { const said = page.querySelector('meta[name="renews"]'); return said ? +said.content * 1000 : 0; }, script = page => { const one = page.querySelector("script"); return one ? one.textContent : ""; };
const look = async () => {
  let page = null;
  try {
    const answer = await fetch(location.href, {cache: "no-store", headers: {"X-Nyx-Look": "again"}});   // by this Nyx knows that nobody opened the page anew
    if (answer.status >= 400 && answer.status < 500) return location.reload();   // what it showed is no longer there: the answer says why
    if (answer.ok) page = new DOMParser().parseFromString(await answer.text(), "text/html");
  } catch {}
  if (!page && !document.querySelector(".unanswered")) {   // Nyx is closed, or can't tell: what stands here is of before, and is looked at again
    const line = document.createElement("p"); line.className = "stopped unanswered"; line.setAttribute("role", "status"); line.textContent = "Nyx has not answered since " + new Date().toTimeString().slice(0, 5) + ". This page shows how it stood before.";
    (document.querySelector(".wide") || document.body).prepend(line);
  }
  if (page && script(page) && script(page) !== script(document)) return location.reload();   // it became a page that does more, which has a script and a policy of its own
  if (page) { document.title = page.title; become(document.body, page.body); }
  const next = page ? pace(page) : pace(document); if (next) setTimeout(look, next);
};
if (pace(document)) setTimeout(look, pace(document));
"""   # for a page that only shows: it changes where it stands, and what is unfolded, scrolled or moved sideways stays
SOURCES = {one: f"'sha256-{base64.b64encode(hashlib.sha256(one.encode()).digest()).decode()}'" for one in (SCRIPT, RENEWS)}   # what the policy of such a page allows, and nothing else


def chief_page(home, token, app, item=None, words="", said="", told=None, to="", turn=""):
    """An application's home with the conversation with its chief open: what was said in a frame, which is asked for by itself,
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
    return keep_chosen(desk(("Chat", app), side(token, now, inbox, app, app, found, work, "chief"), answered_to(app, *told) if told else conversation(home, app, said, turn=turn), field(token, app, item, words, moves(work), piece, to=to)), app)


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


def chief_talk(home, token, app, said="", ended=lambda app: None, typed=None, first="", part="talk", so_far=lambda app: None):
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
    now, later, numbers = so_far(app), [] if part == "head" else chief.waiting(home, app), {}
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
    if part != "head" and turns:
        try:
            st = home.state()
            try:
                numbers = {row[0][:8]: row[0] for row in st.db.execute("select id from items where app = ?", (app,))}
            finally:
                st.db.close()
        except (OSError, sqlite3.Error):   # then no number leads anywhere
            pass
    def link(words):
        """Where a number the chief named leads: to an item of this application that is in the record, or an asking, and nowhere else."""
        if re.fullmatch(r"(owner|ask)/[0-9a-f]{8,32}", words):
            return about_at(app, "owner/" + words.partition("/")[2])
        found = numbers.get(words[:8]) if re.fullmatch(r"[0-9a-f]{8,64}", words) else None
        return about_at(app, found) if found and found.startswith(words) else None
    id, words = typed or ("", "")
    card = next((turn for turn in turns if typed and turn.get("id") == id and turn["ended"] == "answered" and turn.get("proposal")), None)
    placed = card is not None and (begun is None or id not in begun)   # its card shows the words the owner sent
    own = words.strip() not in ("", sent, card["proposal"]["words"] if card else "")   # they stand nowhere else
    copied = (f'<p>These words of yours were not sent. Copy them if you need them, then <a href="{e(chief_at(app, part="talk"))}">go on with the conversation</a>:</p><pre class="sent copy">{e(words)}</pre>') if own and not placed else ""
    changed = placed and begun is not None and words.strip() != card["proposal"]["words"]   # the field they go on writing in
    waits = any(not note["ended"] for note in later)
    moves = (under or unsure or waits) and not own and not changed   # asked for anew by itself, but never from under words the owner wrote, or that field
    onward = f'<p>The chief is answering. <a href="{e(chief_at(app, part="talk"))}">Go on with the conversation</a>, once your words are sent or copied.</p>' if under and not moves and not copied else ""
    def one(turn):
        about = f'<p class="meta">About: <a href="{e(about_at(app, turn["about"]["id"]))}">{heading(turn["about"]["title"])}</a></p>' if turn.get("about") else ""
        if turn["ended"] == "answered":
            came = (f'<div class="theirs">{written(turn["answer"], link)}</div>' if turn["answer"] else "") + proposal(token, app, turn, False if begun is None else begun.get(turn.get("id")), turn.get("id") in off, moves, words if turn is card else None, off.get(turn.get("id")))
        elif under and not turn["ended"] and turn is turns[-1]:
            _, told, does = now if now and now[0] == turn["id"] else ("", "", "")
            came = (f'<div class="theirs">{written(marks_closed(told), link)}</div>' if told else "") + f'<p class="meta"><span class="dot busy"></span>Answering{f": {e(does)}" if does else ""}</p>'
        elif unsure and not turn["ended"]:
            came = '<p class="meta">Whether it is being answered can&#x27;t be told now</p>'
        else:   # one left without an end, with nobody at work on it, is of a Nyx that died
            came = (f'<p class="meta">{e(chief.ENDED[turn["ended"] or "died"] + (": " + turn["why"] if turn["why"] else ""))}</p>'
                    + ("" if under else button("chief-again", token, "Send again", "small", only=app, turn=turn["id"])))
        notes = [*(["Its remote did not answer: this is of the main branch as last fetched."] if turn.get("stale") else []), *filter(None, [turn.get("lost")])]
        return f'<div class="turn" id="turn-{e(turn.get("id", ""))}">{about}<div class="mine">{e(turn["words"])}</div>{came}' + "".join(f'<p class="meta">{e(note)}</p>' for note in notes) + "</div>"
    def not_yet(note):
        """An asking that was not begun: it waits, or why it is not tried any more."""
        out = button("chief-leave", token, "Leave it out", "small", only=app, turn=note["id"])
        came = (f'<p class="meta">Not asked: {e(note["ended"])}</p><div class="choices">{button("chief-again", token, "Send again", "small", only=app, turn=note["id"])}{out}</div>' if note["ended"]
                else f'<p class="meta"><span class="dot busy"></span>Waiting: {e(re.split("[:;]", note["why"])[0])}. It is asked by itself, in its turn</p>{out}')
        return f'<div class="turn" id="turn-{e(note["id"])}"><div class="mine">{e(note["words"])}</div>{came}</div>'
    word = "resting" if service.resting(stands["why"]) else stands["state"]
    spot = {"ready": "fine", "answering": "busy", "resting": "skip", "stopped": "off", "not set up": "skip"}.get(word, "")
    act = button("chief-stop", token, "Stop", "halt small", only=app) if under else "" if part == "head" else f'<details><summary>Clear</summary>{button("chief-clear", token, "Clear all that was said", "small", only=app)}</details>' if turns else ""   # opened first: it stands where Stop stood a moment ago
    anew = "5;url=" + chief_at(app, part=part).lstrip("/") if said or unsure else "2"   # a refusal stands at its button's address, which can't be asked for again, and long enough to be read
    said_so_far = "" if part == "head" else f'<div class="turns">{"".join(map(not_yet, reversed(later)))}{"".join(map(one, reversed(turns)))}</div>'
    # the newest comes first and the sheet lays it at the bottom, where the list opens and stays while it grows, with no script
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Chief</title>'
            + (f'<noscript><meta http-equiv="refresh" content="{e(anew)}"></noscript>' if moves else "") + f'{SHEET}<body class="chief talk"{f" data-again={5000 if unsure else 1000 if not under else 300}" if moves else ""}>{FIGURES}'
            + f'<div class="top">{figure("chief", "people")}<b>Chief</b> of <a href="{e("/?" + urllib.parse.urlencode({"only": app}))}" target="_top">{e(app)}</a> · '
            + (e(stands["engine"]) + " · " if stands["engine"] else "") + f'<span class="dot {spot}"></span>{e(word)}' + (f' since {e(moment(stands["since"], short=True))}' if stands["since"] else "") + f" {act}"
            + (to_mend(why_not(stands["why"]), stands["mend"]) if stands["why"] else "") + unread + (f'<p class="said failed" role="alert">{e(said)}{way}</p>' if said else "") + copied + onward
            + f'</div>{said_so_far}</body></html>')


IN_FRAME = ("/chief-again", "/chief-leave", "/chief-stop", "/chief-clear", "/chief-start", "/chief-not-now")   # the buttons whose answer is shown in the frame of the conversation
NOT_BEGUN = "this computer could not start the work"
NOT_STARTED = "this computer could not start the work. It was not asked, and is counted all the same"
LONGEST_FORM = 65536   # bytes of one form
NEWER = 'Nyx was updated since this window was opened, and still runs the earlier version. <a href="/?view=closing">Close it</a>, and open Nyx again.'


def shut(words=""):
    """What is shown to whoever asks without the key of this start: nothing of any application, and how the owner gets in."""
    typed_ = f'<pre class="sent copy">{e(words)}</pre>' if words else ""
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Nyx</title>{SHEET}<section class="closing"><b>Nyx</b>'
            f'<p>This page opens only from Nyx itself. Nothing was done. Open Nyx again, or the address that <code>nyx ui</code> printed.</p>{typed_}</section></html>')


def below(base, body):
    """A page whose every own address stands below `base`. What anyone wrote is escaped, so a quotation mark is always the page's own."""
    return re.sub(r'((?:href|action|src)=")/(?!/)', lambda found: f"{found[1]}{base}/", body)


def handler(home, token, port, beside, window=None, door="", base=""):
    """`door` is the key of this start: the address that Nyx opens or prints carries it, and the browser that came with it is known from then on by a cookie. Any program of this computer can ask for the
    page, one of an agent's too, and who reads it can press its buttons: so nobody else is shown anything. A browser sends a cookie to every port of one address, and an agent can listen at one: so the
    whole page stands below `base`, a folder whose name nobody else is told, and the cookie is for that folder alone."""
    known = f"nyx-{port}"
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args): pass

        def send(self, code, body, kind="text/html; charset=utf-8", location=None, framed=False, lasting=False, cookie=""):
            """`framed` is for the conversation with the chief alone, which may stand in a frame of this page and no other. A page that holds that
            frame, and one that holds a script, are told by what `desk`, `conversation` and `renews` write: what anyone else wrote is escaped, and makes neither.
            `lasting` is for a file asked for by the mark of its content: a browser keeps that, and nothing else."""
            data = body
            if self.inside and kind.startswith("text/html"):   # whoever asks from outside is not told its name
                data = below(base, handed_out(body, token) if window and window.hands_out else body)
            data, body = (data, "") if isinstance(data, bytes) else (data.encode("utf-8"), body)
            self.send_response(code)
            for name, value in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "private, max-age=31536000, immutable" if lasting else "no-store"), ("X-Frame-Options", "SAMEORIGIN" if framed else "DENY"), ("X-Content-Type-Options", "nosniff"), ("Cross-Origin-Resource-Policy", "same-origin"),
                                ("Content-Security-Policy", "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'" + ("; frame-ancestors 'self'" if framed else "") + ("; frame-src 'self'" if '<iframe name="talk"' in body else "")
                                 + next((f"; script-src {source}; connect-src 'self'" for one, source in SOURCES.items() if f"<script>{one}</script>" in body), "")), ("Referrer-Policy", "no-referrer")):
                self.send_header(name, value)
            if cookie:
                self.send_header("Set-Cookie", cookie)
            if location and location.startswith("/"):
                location = base + location
            if location:   # after a button, back to the application that was chosen, where one was
                self.send_header("Location", location + ("&" + urllib.parse.urlencode({"only": self.only}) if getattr(self, "only", "") else ""))
            self.end_headers()
            self.wfile.write(data)

        def local(self):
            """Only this computer, asking for this page by its own address: another site's script can't reach it under another name."""
            return self.client_address[0] in ("127.0.0.1", "::1") and self.headers.get("Host") in hosts

        def came_in(self):
            """Is this the browser that the owner opened the page with, asking below the folder of this start?"""
            if not self.inside:
                return False
            held = [value for name, _, value in (one.strip().partition("=") for one in self.headers.get("Cookie", "").split(";")) if name == known]
            return any(secrets.compare_digest(value.encode(), door.encode()) for value in held)

        inside = False

        def entered(self):
            """The address without the folder of this start, where it stands below it."""
            self.inside = self.path.startswith(f"{base}/")
            self.path = self.path[len(base):] if self.inside else self.path

        def do_GET(self):
            self.entered()
            url = urllib.parse.urlsplit(self.path)
            if not self.local():
                return self.send(403, "refused")
            if url.path == "/" and not self.inside and (key := urllib.parse.parse_qs(url.query).get("door")):   # the key leaves the address at once, so that it is in no history and no copied link
                if not secrets.compare_digest(key[0].encode(), door.encode()):
                    return self.send(403, shut())
                rest = urllib.parse.urlencode([one for one in urllib.parse.parse_qsl(url.query) if one[0] != "door"])
                return self.send(303, "", location="/" + (f"?{rest}" if rest else ""), cookie=f"{known}={door}; Path={base}/; HttpOnly; SameSite=Lax")
            if url.path in FILES:   # asked for by another mark, as by a page of another version, it is given and not kept
                return self.send(200, *FILES[url.path], lasting=self.path == marked(url.path, FILES[url.path][0]))
            if not self.came_in():
                return self.send(403, shut())
            query = urllib.parse.parse_qs(url.query)
            if url.path == "/voice":
                import voice   # here, not at the top: it reads the modules this one does
                return self.send(200, "on" if voice.on(home) else "off", "text/plain; charset=utf-8")
            if url.path == "/chief":
                return self.chief_shown(*(query.get(name, [""])[0][:200] for name in ("only", "part", "about", "show", "turn")))
            if url.path == "/out" and window:
                to, key = (query.get(name, [""])[0] for name in ("to", "key"))
                if not to.startswith(("https://", "http://")) or not hmac.compare_digest(key.encode(), out_key(token, to).encode()):
                    return self.lost(403, "refused: this address is not one that Nyx shows")
                window.out(to)
                return self.send(204, "")   # nothing to show: the browser of the window stays where it is
            if url.path == "/picture":
                import pictures   # here, not at the top: it reads the modules this one does
                app, sha = (query.get(name, [""])[0] for name in ("app", "sha"))
                one = (pictures.latest(home, app, query["name"][0]) if "name" in query else pictures.shown(home, app, sha)) if app in run.applications(home) else None
                return self.send(200, *one) if one else self.send(404, "not found")
            if url.path == "/favicon.ico":   # a browser asks for it by itself: nothing is read for that
                return self.send(404, "not found")
            if url.path != "/":
                return self.lost(404, "not found: this page has nothing at that address")
            if query.get("view") == ["details"]:   # the tab that was open last, kept while this server runs
                return self.send(303, "", location="/?" + urllib.parse.urlencode({**({"only": query["only"][0][:200]} if "only" in query else {}), "view": beside.tab}))
            if query.get("view", [""])[0] in HOOD and not self.headers.get("X-Nyx-Look"):   # a page that asks for itself again was not opened by anyone
                beside.tab = query["view"][0]
            if window:
                window.loaded = True
                if query.get("view") == ["closing"]:
                    return self.send(200, closing(token, window.work()))
            try:
                whole = page(home, token, query.get("item", [""])[0], query.get("said", [""])[0][:300], (query.get("app", [""])[0][:200], query.get("box", [""])[0][:200]), query.get("view", [""])[0], port, query.get("out", [""])[0][:200], query.get("commit", [""])[0][:40], query.get("ask", [""])[0][:40], query.get("only", [""])[0][:200], beside, query.get("did", [""])[0][:20], query.get("about", [""])[0][:80], query.get("change", [""])[0][:10], query.get("begin", [""])[0][:10], query.get("job", [""])[0][:200], query["in"][0][:1000] if "in" in query else None, query.get("words", [""])[0][:2000], query.get("kind", [""])[0][:10], beside.many.get(query["many"][0], "gone") if "many" in query else None)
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

        def chief_shown(self, only, part, about, show="", turn=""):
            """`turn` is the id of one that the conversation opens at. The conversation with an application's chief: that application's home with it open, or the part of it that its frame shows. Opening it asks the chief nothing."""
            import chief   # here, not at the top: only the conversation needs it
            if not only:   # the home itself: of the first application listed, or how to begin
                return self.send(200, page(home, token, view="chief", beside=beside))
            try:
                service.chosen(home, only)
            except service.Unlisted as error:
                return self.unlisted(error, part in ("talk", "head"))
            if part in ("talk", "head"):
                return self.send(200, chief_talk(home, token, only, ended=beside.ended, part=part, so_far=beside.so_far), framed=True)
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
            self.send(200, chief_page(home, token, only, item, said=said, turn=turn))

        def voiced(self):
            """What was said, as words, or words, as sound. The key of this start comes in a header, which no page of another site can send."""
            import voice   # here, not at the top: it reads the modules this one does
            plain = lambda code, words: self.send(code, words, "text/plain; charset=utf-8")
            if not self.local() or not self.came_in() or not secrets.compare_digest(self.headers.get("X-Nyx-Token", "").encode(), token.encode()):
                return plain(403, "refused: this page is of an earlier start of Nyx; open it again")
            length, hears = int(self.headers.get("Content-Length") or 0) if (self.headers.get("Content-Length") or "0").isdecimal() else 0, self.path == "/voice-hear"
            if length > (voice.LONGEST_SOUND if hears else LONGEST_FORM):
                self.close_connection = True
                return plain(413, "that is too long")
            given = self.rfile.read(length)
            try:
                if hears:
                    return plain(200, voice.heard(home, given, self.headers.get("Content-Type", "")))
                sound = voice.spoken(home, given.decode("utf-8", "replace"))
            except voice.Silent as error:
                return plain(503, str(error)[:300])
            self.send_response(200)
            for name, value in (("Content-Type", "audio/wav"), ("Content-Length", str(len(sound))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(sound)

        def do_POST(self):
            self.entered()
            if self.path in ("/voice-hear", "/voice-say"):
                return self.voiced()
            try:
                length = max(0, int(self.headers.get("Content-Length", 0)))
                given = self.rfile.read(min(length, 16 * LONGEST_FORM))   # read past the limit, so that the browser hears the answer
                if length > LONGEST_FORM:   # never cut and then kept
                    return self.lost(413, "too long: nothing was changed", "") if self.local() and self.came_in() else self.send(403, "refused")
                form = {name: values[0] for name, values in urllib.parse.parse_qs(given.decode("utf-8")).items()}
            except ValueError:
                form = {}
            if window and self.local() and self.path == "/window" and self.headers.get("X-Nyx") and secrets.compare_digest(self.headers.get("X-Nyx-Door", "").encode(), door.encode()):   # `nyx desktop` started once more; a page of another site can't send this header
                return self.send(200, window.again(self.headers["X-Nyx"] == "with its loop", self.headers.get("X-Token", "")[:200]), "text/plain; charset=utf-8")
            if not self.local():
                return self.send(403, "refused")
            if not self.came_in():   # as where Nyx was started anew under an open page: what was typed there is given back to copy
                return self.send(403, shut(form.get("text", "") or form.get("idea", "")), framed="/" + self.path.rpartition("/")[2] in IN_FRAME)   # also where it stands below an earlier start's folder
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
            who, id, self.only, self.plan = service.owner(home), form.get("id", ""), form.get("only", "")[:200], form.get("plan", "")[:64]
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
                        if form.get("to") and not item:   # a new task: what `nyx ask <app> <job> <words>` does, and its job begins now
                            result = service.ask(home, only, form["to"][:200], words, service.owner(home))
                            if result["result"] != "asked":
                                raise chief.Refused(f"{result['result']}: {result['reason']}")
                            self.take_up(only, form["to"][:200])
                            press.where = "/?" + urllib.parse.urlencode({"only": only, "ask": result["reason"]})
                            return self.send(303, "", location=press.where)
                        item = chief.open_item(home, only, item["id"]) if item else None
                        self.put(chief, only, words, item, form.get("aloud") == "yes")
                        where = press.where = chief_at(only, about=item["id"]) if item else where
                    elif self.path == "/chief-again":
                        note = next((one for one in chief.waiting(home, only) if one["id"] == form.get("turn", "") and one["ended"]), None)
                        turn = chief.leave(home, only, note["id"]) if note else next((one for one in chief.turns(home, only) if one.get("id") == form.get("turn", "")), None)   # of two presses one is given it
                        if turn is None:
                            raise chief.Refused("that asking is not kept any more")
                        if not note and chief.answering(home, only):   # pressed twice, as a rule: it is not asked again after itself
                            raise chief.Refused("the chief is answering already: one asking at a time")
                        try:
                            self.put(chief, only, turn["words"], turn["about"])
                        except chief.Refused as error:
                            if note:
                                chief.keep(home, only, note | {"ended": error.why})
                            raise
                    elif self.path == "/chief-leave":
                        chief.leave(home, only, form.get("turn", ""))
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
                self.send(200, chief_page(home, token, only, item, words, said, to="" if item or leave else form.get("to", "")[:200]).replace('<form class="ask"', '<form class="ask" data-stands="yes"' if leave and not said else '<form class="ask"') if asks else chief_talk(home, token, only, said, beside.ended, typed, first, so_far=beside.so_far), framed=not asks)

        def put(self, chief, app, words, about, aloud=False):
            """Ask an application's chief. Where Nyx is busy, or others wait already, it is kept, and asked by itself in its turn."""
            why = "what you asked before it goes first" if any(not one["ended"] for one in chief.waiting(home, app)) else ""
            try:
                asking = None if why else chief.begin(home, app, words, about, aloud)
            except chief.Passing as error:
                asking, why = None, error.why
            except state.Busy:
                asking, why = None, "the record is in use on this computer"
            if asking is None:
                beside.later(app, chief.Later(home, app, words, about, why, aloud))
            elif not beside.ask(app, asking):
                raise chief.Refused(NOT_STARTED)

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
                result = service.stop(home, service.owner(home), app)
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

        def take_up(self, app, *jobs):
            """Have the jobs that were asked begin now, one after the other, and finish on their own."""
            def later():
                import decide, goal   # here, not at the top: they read the modules this one does
                def cycle(*jobs, how=lambda job, made: run.cycle(home, made, only=(app, job))):
                    for job in jobs:
                        with contextlib.suppress(Exception):   # a cycle is running, or the job failed: the asking is kept, and the loop takes it up
                            how(job, engines.available(home.host(), home))
                cycle(*jobs, how=lambda job, made: run.asked_now(home, app, job, made))   # a builder that is at work keeps no asking waiting
                with contextlib.suppress(Exception):   # the same: what waits for the chief is taken up by the loop
                    for _ in range(50):   # it was asked, or said yes: what that let go on is done, until nothing more comes of it
                        if not decide.chief_of(home.host(), app) or run.stopped(home, app) is not None or not (decide.look(home, app) or goal.look(home, app)):
                            break
                        config = service.settings(run.applications(home), app) or {"jobs": {}}
                        plans = {name for name, job in config["jobs"].items() if "item" in job["makes"]}
                        cycle(*(name for name in plans if config["jobs"][name]["enabled"]))   # a plan that was sent back, or what a goal still misses
                        cycle(*(name for name, job in config["jobs"].items() if job["enabled"] and "pull-request" in job["makes"] and plans & set(job["reads"])))
            beside.go(later)

        def answered(self, id, said, did=""):
            """After a button: an answer to an item leads back to what needs the owner, where what came of it stands on top; anything else to the pipeline."""
            if self.path == "/instead" and self.plan and not did:   # one task of a plan: back to the plan
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"ask": self.plan, "said": "That task is planned again; the others stay as they are." if said.startswith("asked") else said}))
            did = (did or self.path[1:]) if self.path in ("/approve", "/merge", "/edit", "/reject", "/instead", "/again", "/undo", "/judge", "/posted", "/not-posted", "/posted-again") else ""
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
                if form.get("view") == "launch":   # asked on that page, and answered there
                    return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": form.get("of", ""), "view": "launch", **({"said": f"{result['result']}: {result['reason']}"[:300]} if result["result"] == "refused" else {})}))
            elif self.path == "/merge":   # the same as `nyx merge <id>`: the owner's own merge of the change they were shown
                result = service.merge(home, id, form.get("fingerprint", ""), who, form.get("without", ""))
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
                result = service.not_posted(home, id, form.get("why", "").strip() or ("" if service.doubtful(service.item(home, id) or {"status": ""}) else "skipped"), who)   # how a doubt was settled is always said
            elif self.path == "/posted-again":   # the same as `nyx posted <id> --again`
                result = service.ask_anew(home, id, who)
            elif self.path == "/judge":
                result = service.judge(home, id, form.get("verdict", ""), " ".join(form.get("why", "").split())[:300], who)
            elif self.path == "/stop":
                app = form.get("app", "")
                result = service.stop(home, who, app or None)
                if app:
                    self.only = app
                    return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": app, "view": "work", "said": f"{app} is paused. The other projects go on." if result["result"] == "stopped" else f"{result['result']}: {result['reason']}"}))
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
                    said, strong = [], f"{name}-strong"   # the same program, asked to plan and to be the chief
                    for one in (name, *([strong] if strong in connect.KNOWN else [])):
                        try:
                            said += connect.engine(home, one, say=lambda line: None)
                        except connect.Refused as error:
                            return False, [*said, f"{one} is not connected: {error}", f"{name} is connected and can build; press again to try the one that plans." if said else "Nothing was changed."]
                    return True, [f"{spoken_of([name])} is connected."]
                if name not in (*connect.agents_here(), *connect.models_here()):
                    beside.tell("engine", False, "Only a coding agent or a model that is on this computer is connected here; nothing was changed.")
                elif stop is not None:   # under a stop no engine is asked
                    beside.tell("engine", False, f"stopped: {stop}")
                else:
                    beside.start("engine", f"{spoken_of([name])} is tried, which can take a few minutes", trial)
                return self.back("/")
            elif self.path == "/add":   # the same as `nyx add <folder | owner/name>`; the keys it names are asked for in a terminal
                import opening   # here, not at the top: it reads the modules this one does
                words = (form.get("chosen") or form.get("project", "")).strip()
                def add():
                    config, folder, problems = ops.add_named(home, words)
                    if config is None and folder is not None and not opening.look(home, folder)["why"]:   # it is asked its goal next
                        return True, [], str(folder)
                    if config is None:
                        return False, ["Nothing was opened.", *problems], str(folder or "")
                    name = config["name"]
                    missing = [key for key in config.get("secrets", {}) if key not in keys.held(home, name)]
                    return True, [f"{name} is open.", *([f"It names {len(missing)} key(s) this computer doesn't hold. In a terminal: nyx connect app {name}"] if missing else [])], ""
                if home.host() is None:
                    beside.tell("project", False, "This computer's settings come first; nothing was opened.")
                elif not words or len(words) > 300 or not words.isprintable():
                    beside.tell("project", False, "No project was named; nothing was opened.")
                else:
                    beside.start("project", f"{words} is looked at; a repository is fetched first, which can take some minutes", add)
                return self.back("/?view=add")
            elif self.path == "/open":   # the same as `nyx open <folder> "<goal>"`; what it reads and writes is all on this computer, but for one question to GitHub where that was chosen
                import opening   # here, not at the top: it reads the modules this one does
                folder, plain = form.get("folder", ""), lambda name: form.get(name, "").replace("\r\n", "\n")
                ticked = lambda name: form.get(name) == "yes"
                if not folder or beside.now.folder != folder:
                    beside.tell("project", False, "That project is not the one chosen here: choose it again. Nothing was opened.")
                    return self.back("/?view=add")
                try:
                    done = opening.opened(home, folder, plain("goal"), plain("tests").splitlines(), ticked("leave"), ticked("github"), ticked("market"), plain("posts") if ticked("market") else "", ticked("mine"), team={name: plain(name) for name in ROLES})
                except state.Busy:
                    done = {"app": "", "lines": ["the record is in use on this computer; try again in a moment"]}
                if not done["app"]:
                    beside.tell("project", False, "Nothing was opened.", *done["lines"], typed={name: plain(name) for name in ("goal", "tests", "github", "market", "posts", "leave", "mine", *ROLES)})
                    return self.back("/?view=add")
                beside.forget()
                self.take_up(done["app"], *(one for one, _ in done["asks"]))
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": done["app"], **({"ask": done["ask"]} if done["ask"] else {}), **({"said": " ".join(done["lines"])[:300]} if done["lines"] else {})}))
            elif self.path in ("/approve-ticked", "/reject-ticked"):   # the posts and replies that were shown in full and ticked, each answered by itself
                ticks = [(name.removeprefix("tick."), key) for name, key in form.items() if name.startswith("tick.")]
                name = beside.answer_many(token, who, self.path[1:].removesuffix("-ticked"), ticks)
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"view": "needs", "many": name}))
            elif self.path == "/approve-all":   # one yes to each plan that stood on the page, to its exact content, as `nyx approve <id>` gives one; to the plans of one asking and to nothing else
                said, id = [], form.get("about", "")
                self.only = app = self.only or service.whose(home, id)   # the home of the first application names none
                asking = next((one for one in service.asks(home, most=None, app=app) if one["id"] == id), {"items": []}) if app else {"items": []}
                its = {item["id"] for item in asking["items"] if item["kind"] == "item" and item["status"] == run.WAITING}
                for one in form.get("plans", "").split()[:20]:
                    plan, _, fingerprint = one.partition(":")
                    said.append(service.approve(home, plan, fingerprint, who) if plan in its else {"result": "refused", "reason": "it is no plan of this task that waits; answer it at its own page"})
                kept = sum(one["result"] == run.DONE for one in said)
                wrong = next((one["reason"] for one in said if one["result"] != run.DONE), "")
                config = service.settings(run.applications(home), app) or {"jobs": {}}
                asked = asking.get("job")
                builders = [name for name, job in config["jobs"].items() if job["enabled"] and asked in job["reads"] and "pull-request" in job["makes"]]
                if kept and builders:
                    self.take_up(app, *builders)
                words = f"{kept} of {len(said)} approved" + (f"; the rest was not: {wrong}" if wrong else ". The work begins now, the first task first." if builders else "")
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"ask": id, "said": words[:300]}))
            elif self.path == "/deploy-how":   # how its owner puts an application live: kept in host.toml, and nothing is run
                import deploy   # here, not at the top: it reads the modules this one does
                app = form.get("app", "")
                result = deploy.set_up(home, app, form.get("command", ""), form.get("address", ""), who)
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": app, "view": "launch", "said": "" if result["result"] == run.DONE else f"{result['result']}: {result['reason']}"}))
            elif self.path == "/deploy":   # the same as `nyx deploy <app> <commit>`: exactly the commit that stood on the page
                import deploy   # here, not at the top: it reads the modules this one does
                app, commit, came = form.get("app", ""), form.get("commit", ""), []
                begun_ = threading.Event()
                def goes():
                    try:
                        came.append(deploy.carried(home, app, commit, who))
                    except Exception as error:   # said where the owner looks, not lost with the thread
                        came.append({"result": run.REFUSED, "reason": f"it ended on {type(error).__name__}"})
                    begun_.set()
                beside.go(goes)
                begun_.wait(1.5)   # a refusal comes at once and is said; the rest is told by the page
                refused_ = came and came[0]["result"] == run.REFUSED
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": app, "view": "launch", "said": f"Not put live: {came[0]['reason']}" if refused_ else ""}))
            elif self.path == "/preview":   # one commit is started to be looked at, or ended
                import preview   # here, not at the top: it reads the modules this one does
                app, commit, back = form.get("app", ""), form.get("commit", ""), form.get("back", "")
                if form.get("ended"):
                    beside.go(lambda: preview.stop(home, app, commit))
                else:
                    begun_ = threading.Event()
                    beside.go(lambda: (preview.start(home, app, commit, who), begun_.set()))
                    begun_.wait(1.5)   # plain pages are there at once; the rest is told by the page
                return self.send(303, "", location=back if re.fullmatch(r"/\?(item|ask)=[0-9A-Za-z]{1,64}", back) else "/")
            elif self.path == "/background":   # the same as `nyx background on` and `off`
                if not who:
                    return self.lost(403, "refused: this computer has no owner yet", "")
                said, ok = ops.stay_on(home, pathlib.Path(__file__).with_name("nyx.py"), form.get("on") == "yes")
                there = {"only": form["app"], "view": "launch"} if form.get("app") else {"view": "settings"}   # back to where it was pressed: the settings name no application
                return self.send(303, "", location="/?" + urllib.parse.urlencode({**there, "said": said if ok else f"Not changed: {said}"}))
            elif self.path == "/look-newer":   # the one press by which the page asks for a newer version; it installs nothing
                if begun := beside.look():
                    begun.wait(1.5)   # most are over by then; of one that is not, the page says so and asks again
                return self.send(303, "", location="/?view=settings")
            elif self.path == "/voice":   # its owner's switch for talking with the chief
                import voice   # here, not at the top: it reads the modules this one does
                result = voice.switch(home, form.get("name", "") if form.get("on") == "yes" else "", who)
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"view": "connections", "said": "" if result["result"] == run.DONE else f"Not changed: {result['reason']}"}))
            elif self.path == "/team":   # its owner says which engine does which work
                import staff   # here, not at the top: it reads the modules this one does
                app, now = form.get("app", ""), home.host() or {}
                grant, of = now.get("applications", {}).get(form.get("app", ""), {}), lambda kind: {name.removeprefix(kind): value for name, value in form.items() if name.startswith(kind)}
                changed = lambda kind, kept: {job: name for job, name in of(kind).items() if name != kept.get(job, "")}   # only what the owner changed is written
                number = form.get("at_once", "")
                result = staff.chosen(home, app, who, changed("job.", grant.get("engines", {})), changed("spare.", grant.get("spare", {})), form.get("chief") if form.get("chief") and form["chief"] != grant.get("chief") else None, int(number) if re.fullmatch("[0-9]{1,3}", number) and int(number) != grant.get("at_once", 1) else None,
                                      {name: not was for name, value in of("offered.").items() if (was := value == "on") != (form.get(f"lessons.{name}") == "yes")} or None)   # held against how the page was drawn: one that was open for a while takes back nothing that was set elsewhere since
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": app, "view": "team", "said": "Saved." if result["result"] == run.DONE else f"Not changed: {result['reason']}"}))
            elif self.path == "/market":   # its owner switches on the job that writes posts, and asks for the first
                import opening   # here, not at the top: it reads the modules this one does
                app = form.get("app", "")
                result = opening.marketed(home, app, form.get("posts", ""), who)
                if result["result"] == "asked":
                    with contextlib.suppress(RuntimeError):   # no thread can be started: the asking is kept, and the loop takes it up
                        self.take_up(app, "marketing")
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": app, "view": "launch", "said": "The first post is being written." if result["result"] == "asked" else f"{result['result']}: {result['reason']}"}))
            elif self.path == "/occasion":
                import campaign   # here, not at the top: it reads the modules this one does
                app = form.get("app", "")
                result = campaign.plan(home, app, form.get("about", ""), service.at(form.get("at", "")), who)
                if result["result"] == "asked":
                    with contextlib.suppress(RuntimeError):   # no thread can be started: the asking is kept, and the loop takes it up
                        self.take_up(app, "marketing")
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": app, "view": "launch", "said": "Its posts are being written." if result["result"] == "asked" else f"Not planned: {result['reason']}"}))
            elif self.path == "/picture-take":
                import deploy, pictures   # here, not at the top: they read the modules this one does
                app, application = form.get("app", ""), run.applications(home).get(form.get("app", ""))
                result = service.answer(run.REFUSED, "there is no such project") if application is None else pictures.press(home, app, deploy.way(home.host(), app)[1], who, beside.go, form.get("page", ""))
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": app, "view": "launch", "said": result["reason"][:1].upper() + result["reason"][1:]}))
            elif self.path == "/market-ask":   # the first post of an account that is connected
                import opening   # here, not at the top: it reads the modules this one does
                app = form.get("app", "")
                result = service.ask(home, app, "marketing", opening.FIRST_POST, who) if who else service.answer(run.REFUSED, "this computer has no owner yet")
                if result["result"] == "asked":
                    with contextlib.suppress(RuntimeError):   # no thread can be started: the asking is kept, and the loop takes it up
                        self.take_up(app, "marketing")
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": app, "view": "launch", "said": "The first post is being written." if result["result"] == "asked" else f"{result['result']}: {result['reason']}"}))
            elif self.path == "/market-on":   # its owner lets the account that was connected in a terminal be posted from, each post after their yes
                import opening   # here, not at the top: it reads the modules this one does
                app = form.get("app", "")
                result = opening.posting(home, app, who)
                if result["result"] == "asked":
                    with contextlib.suppress(RuntimeError):   # as above
                        self.take_up(app, "marketing")
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": app, "view": "launch", "said": "The first post is being written." if result["result"] == "asked" else f"{result['result']}: {result['reason']}"}))
            elif self.path in ("/link", "/links", "/link-try", "/link-off"):   # its owner connects an account, chooses the networks, asks one or takes one away
                import links   # here, not at the top: it reads the modules this one does
                app = form.get("app", "")
                if self.path == "/link":
                    result = links.begin(home, app, form.get("network", ""), {name: form.get(name, "") for name in ("address", "client", "own", "key")}, who, go=beside.go)
                elif self.path == "/links":
                    result = links.choose(home, app, [name.removeprefix("net.") for name in form if name.startswith("net.")], who)
                else:
                    result = (links.tried if self.path == "/link-try" else links.off)(home, app, form.get("output", ""), who, form.get("kind", ""))
                said = result["reason"][:1].upper() + result["reason"][1:]
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": app, "view": "links", "said": (said + "." if said else "") if result["result"] == run.DONE else f"Not done: {result['reason']}"}))
            elif self.path == "/by-itself":   # its owner says what an account may post without their yes
                import opening   # here, not at the top: it reads the modules this one does
                app, count, bounds = form.get("app", ""), lambda name: int(form[name]) if re.fullmatch("[0-9]{1,3}", form.get(name, "")) else -1, None
                if form.get("on") == "yes":
                    never = [word.strip() for word in form.get("never", "").split(",") if word.strip()]
                    bounds = {"after": count("after"), "a_day": count("a_day"), **({"hours": form["hours"].replace(" ", "")} if form.get("hours", "").strip() else {}), **({"never": never} if never else {}), "replies": form.get("replies") == "yes"}
                result = opening.by_itself(home, app, form.get("output", ""), bounds, who)
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": app, "view": "launch", "said": ("It posts by itself " if bounds else "From now on ") + f"{result['reason']}." if result["result"] == run.DONE else f"Not changed: {result['reason']}"}))
            elif self.path == "/listen":   # its owner lets what users write become work
                import opening   # here, not at the top: it reads the modules this one does
                app = form.get("app", "")
                result = opening.listened(home, app, form.get("where", ""), form.get("leave") == "yes", who)
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": app, "view": "launch", "said": f"{result['reason']}." if result["result"] == run.DONE else f"{result['result']}: {result['reason']}"}))
            elif self.path == "/new":   # a project from an idea alone
                import opening   # here, not at the top: it reads the modules this one does
                plain, ticked = lambda name: form.get(name, "").replace("\r\n", "\n"), lambda name: form.get(name) == "yes"
                try:
                    done = opening.begun(home, plain("idea"), plain("name"), plain("where"), ticked("leave"), ticked("market"), plain("posts") if ticked("market") else "", ticked("mine"), team={name: plain(name) for name in ROLES})
                except state.Busy:
                    done = {"app": "", "lines": ["the record is in use on this computer; try again in a moment"]}
                if not done["app"]:
                    beside.tell("project", False, "Nothing was started.", *done["lines"], typed={name: plain(name) for name in ("idea", "name", "where", "market", "posts", "leave", "mine", *ROLES)})
                    return self.back("/?view=add")
                beside.forget()
                self.take_up(done["app"], *(one for one, _ in done["asks"]))
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"only": done["app"], **({"ask": done["ask"]} if done["ask"] else {}), **({"said": " ".join(done["lines"])[:300]} if done["lines"] else {})}))
            elif self.path == "/goal":   # what the owner says of a goal that fell short: words go on with it, none leave it as it is
                import goal   # here, not at the top: it reads the modules this one does
                id = form.get("about", "")
                self.only = self.only or service.whose(home, id)
                result = goal.answered(home, id, form.get("text", "").replace("\r\n", "\n"), who)
                if result["result"] == "asked":
                    with contextlib.suppress(RuntimeError):   # no thread can be started: the asking is kept, and the loop takes it up
                        self.take_up(self.only, next(one["job"] for one in service.asks(home, most=None, app=self.only) if one["id"] == id))
                said = {"said": f"{result['result']}: {result['reason']}"} if result["result"] not in ("asked", run.DONE) else {}
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"ask": id, **said}))
            elif self.path == "/replan":   # a plan its owner wants different: its job is asked again with their words, and only then is the earlier plan turned down
                app, about, words = self.only, form.get("about", ""), form.get("text", "").replace("\r\n", "\n").strip()   # a browser sends each line break as two characters
                self.only = app = app or service.whose(home, about)   # the home of the first application names none
                asking = next((one for one in service.asks(home, most=None, app=app) if one["id"] == about), None) if app else None
                if asking is None or not words:
                    return self.send(303, "", location="/?" + urllib.parse.urlencode({"ask": about, "said": "Nothing was changed: say what should be different." if asking else "Nothing was changed: that asking is not known."}))
                with state.lock(home.data):   # Busy here, before anything is asked: the earlier plan could not be turned down now, and would stand beside the new one
                    pass
                result = service.ask(home, app, asking["job"], f"{asking['text'].strip()}{ANEW}{words}", who)
                if result["result"] != "asked":
                    return self.send(303, "", location="/?" + urllib.parse.urlencode({"ask": about, "said": f"{result['result']}: {result['reason']}"[:300]}))
                mine = {item["id"]: item for item in asking["items"]}
                for plan, _, fingerprint in (one.partition(":") for one in form.get("plans", "").split()[:20]):
                    if plan in mine and mine[plan]["kind"] == "item" and mine[plan]["status"] == run.WAITING and mine[plan]["fingerprint"] == fingerprint:
                        service.reject(home, plan, who)
                self.take_up(app, asking["job"])
                return self.send(303, "", location="/?" + urllib.parse.urlencode({"ask": result["reason"]}))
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


def server(home, port=0, window=None):
    """The page's server, bound to this computer only, at a free port unless one is named: whoever held a port before could have left
    a script in the browser (a service worker) that sees every address asked there, the next start's key too, before Nyx does. `window` is what the page may ask of the window of `nyx desktop` it is shown in."""
    made = http.server.ThreadingHTTPServer(("127.0.0.1", port), http.server.BaseHTTPRequestHandler)
    made.beside = Beside(home)   # whoever ends the server ends this too
    made.beside.runs = version.running()
    if window:
        window.beside = made.beside
    made.door, made.base = secrets.token_urlsafe(32), "/" + secrets.token_hex(16)
    made.opens = f"http://127.0.0.1:{made.server_address[1]}/?door={made.door}"   # the one address that lets a browser in
    made.RequestHandlerClass = handler(home, secrets.token_urlsafe(32), made.server_address[1], made.beside, window, made.door, made.base)
    return made
