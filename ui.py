# SPDX-License-Identifier: AGPL-3.0-only
"""The admin page: `nyx ui`. See docs/DESIGN.md, section 6.

One page, served only to this computer, over the same service the commands use, opening on the list of every
application, each with a page of its own, and seven views: what needs the owner, the workbench, the pipeline with what
waits and one item in full, the system, the agents, the changes and the connections, which are as Nyx last recorded
them and take nothing. With two or more applications each has a tab, and no view but those with a tab for all of them shows more than one; an item has a page of its own, its question and its answers first. It can approve, reject, undo, judge, stop and demote, have a plan built again of which no change came, and change the words of an effect that waits,
which then waits for a yes to the new ones. Of an item that is a person's to post by hand it takes the two answers:
posted, with the address of the post where there is one, and not posted, with why; and of an effect that may have been
sent the same two, that it went out, and that it did not, with why; one that did not can then be asked for again, and waits for a new yes. It can't resume or restore: those
are the terminal's. No script runs in it but the one of the chief's page, and everything a job or a stranger wrote is shown as text.

On a computer with no application it shows three steps, one open at a time, each done by what is really there: the
owner's name, an installed coding agent and a project are set here, with buttons. The form that adds a project is also
at the list of applications, behind a link. A project with no .nyx is surveyed and given a draft of one from there, by
a model on this computer only; the merge is the person's. No key is ever typed into it: a key is given in a terminal.

The conversation with an application's chief is a page of its own, /chief?only=<application>: a form that stands still, and
above it, in a frame, what was said, which is asked for anew every 2 seconds while an answer is on its way, so nothing
reloads under what is being typed. These two alone may be framed, and only by this page; every other answer refuses it.
The chief is started by Send, or Send again, and by nothing else. No key is typed there either. The page around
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
import sqlite3
import subprocess
import threading
import time
import typing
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

# One small figure for each kind of actor, the same as in the README's pictures; a page uses one by its name.
FIGURES = '<svg class="figures" width="0" height="0" aria-hidden="true"><defs><symbol id="person" viewBox="0 0 32 32"><circle class="flat" cx="16" cy="10.5" r="6.5"/><path class="flat" d="M3.5,30 C3.5,22 9.5,19 16,19 C22.500,19 28.5,22 28.5,30 z"/></symbol><symbol id="robot" viewBox="0 0 32 32"><path class="line" d="M16,7 V3.5"/><circle class="flat" cx="16" cy="3" r="2.2"/><rect class="flat" x="1.5" y="13.5" width="4" height="7" rx="2"/><rect class="flat" x="26.5" y="13.5" width="4" height="7" rx="2"/><rect class="flat" x="5" y="7" width="22" height="20" rx="7"/><circle class="eye" cx="11.8" cy="15.5" r="2.8"/><circle class="eye" cx="20.2" cy="15.5" r="2.8"/><path class="mark thin" d="M12,21.5 q4,2.6 8,0"/></symbol><symbol id="chief" viewBox="0 0 32 32"><path class="flat" d="M8,7 L10.5,1.5 L16,5 L21.5,1.5 L24,7 z"/><rect class="flat" x="1.500" y="14.5" width="4" height="7" rx="2"/><rect class="flat" x="26.5" y="14.5" width="4" height="7" rx="2"/><rect class="flat" x="5" y="8" width="22" height="20" rx="7"/><circle class="eye" cx="11.8" cy="16.5" r="2.8"/><circle class="eye" cx="20.2" cy="16.5" r="2.8"/><path class="mark thin" d="M12,22.5 q4,2.6 8,0"/></symbol><symbol id="shield" viewBox="0 0 32 32"><path class="flat" d="M16,2.5 L27.5,7 V15 C27.5,22.5 22.5,27.5 16,30 C9.5,27.5 4.500,22.5 4.500,15 V7 z"/><path class="mark" d="M10.5,16 l4,4 l7.5,-8.5"/></symbol><symbol id="core" viewBox="0 0 32 32"><path class="line" d="M11,3 V8 M16,3 V8 M21,3 V8 M11,24 V29 M16,24 V29 M21,24 V29 M3,11 H8 M3,16 H8 M3,21 H8 M24,11 H29 M24,16 H29 M24,21 H29"/><rect class="flat" x="7" y="7" width="18" height="18" rx="4"/><rect class="eye" x="12" y="12" width="8" height="8" rx="2"/></symbol><symbol id="window" viewBox="0 0 32 32"><rect class="flat" x="2.5" y="5" width="27" height="22" rx="5"/><rect class="eye" x="5.500" y="12" width="21" height="12" rx="2.5"/><circle class="eye" cx="7.5" cy="8.6" r="1.3"/><circle class="eye" cx="11.5" cy="8.6" r="1.3"/></symbol><symbol id="prompt" viewBox="0 0 32 32"><rect class="flat" x="2.5" y="5" width="27" height="22" rx="5"/><path class="mark mid" d="M9,12.5 l5,3.5 l-5,3.5 M17,20 h6"/></symbol><symbol id="branch" viewBox="0 0 32 32"><path class="line" d="M9,10 V22 M23,13 C23,19 9,16 9,22"/><circle class="flat" cx="9" cy="7" r="3.8"/><circle class="flat" cx="9" cy="25" r="3.8"/><circle class="flat" cx="23" cy="10" r="3.8"/></symbol><symbol id="globe" viewBox="0 0 32 32"><circle class="line" cx="16" cy="16" r="12.5"/><ellipse class="line" cx="16" cy="16" rx="5.5" ry="12.5"/><path class="line thin" d="M4,16 H28 M6,9.5 H26 M6,22.5 H26"/></symbol></defs></svg>'


def figure(name, role, size=22):
    """One of those figures, in the colour of its role: people, nyx, app, engine or outside."""
    return f'<svg class="fig c-{role}" viewBox="0 0 32 32" width="{size}" height="{size}" aria-hidden="true"><use href="#{name}"/></svg>'


STYLE = """
:root { color-scheme: light dark; --tint: #007aff; --band: #f5f5f7; --card: #fff; --pill: #e9e9ee; --wire: #b9b9c0; --line: color-mix(in srgb, currentColor 15%, transparent); --soft: color-mix(in srgb, currentColor 60%, transparent); }
@media (prefers-color-scheme: dark) { :root { --tint: #0a84ff; --band: #101012; --card: #1c1c1e; --pill: #2c2c2e; --wire: #5a5a60; } }
* { box-sizing: border-box; } html { scrollbar-gutter: stable; }
body { margin: 0; font: 15px/1.5 -apple-system, BlinkMacSystemFont, system-ui, sans-serif; -webkit-font-smoothing: antialiased; overflow-wrap: break-word; }
small { font-size: .8rem; } code { font-family: ui-monospace, monospace; overflow-wrap: anywhere; } input, select, textarea { font: inherit; max-width: 100%; }
a, summary { min-height: 1.75rem; padding: .2rem 0; } a { display: inline-block; max-width: 100%; overflow-wrap: anywhere; } summary { cursor: pointer; } button, select, input[type=text], input[type=datetime-local] { min-height: 1.75rem; }
header { display: flex; flex: none; flex-wrap: wrap; gap: .35rem; align-items: center; min-height: 4rem; padding: .75rem 1.25rem; border-bottom: 1px solid var(--line); }
header b { font-size: 1.05rem; margin-right: .5rem; } header span { color: var(--soft); overflow-wrap: anywhere; } header form { margin-left: auto; } header button { padding: .3rem 1rem; }
.stopped { color: #b3261e; font-weight: 600; }
main { display: grid; grid-template-columns: minmax(18rem, 26rem) minmax(0, 1fr); min-height: calc(100vh - 3.4rem); } main > * { min-width: 0; }
nav { border-right: 1px solid var(--line); padding: .5rem; }
nav a { display: block; padding: .55rem .75rem; border-radius: .5rem; color: inherit; text-decoration: none; }
nav a:hover, nav a.on { background: var(--line); }
.job { margin: 0; padding: .4rem .75rem; } .job form { float: right; } nav small, .meta, dt { color: var(--soft); } nav h3, article h3 { margin: 1rem .75rem .25rem; font-size: .75rem; text-transform: uppercase; letter-spacing: .05em; color: var(--soft); }
article { padding: 1.25rem 1.75rem; max-width: 52rem; } article, .wide { overflow-x: auto; }
h2 { margin: 0 0 .25rem; font-size: 1.15rem; }
pre { padding: .9rem 1rem; border: 1px solid var(--line); border-radius: .5rem; white-space: pre-wrap; overflow-wrap: anywhere; font: 13px/1.5 ui-monospace, monospace; }
article h3 { margin: 1.5rem 0 .4rem; } dl { margin: 1rem 0; } dt { font-size: .8rem; margin-top: .7rem; } dd { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.change { overflow-x: auto; white-space: pre; } .add { color: #1a6b3c; } .cut { color: #b3261e; }
table { border-collapse: collapse; width: 100%; font-size: .9rem; } td { min-width: 3.5rem; overflow-wrap: break-word; } td a, td code { overflow-wrap: inherit; } .long { overflow-wrap: anywhere; } td.at { white-space: nowrap; } td { padding: .25rem .75rem .25rem 0; vertical-align: top; border-top: 1px solid var(--line); }
form { display: inline; } button { font: inherit; padding: .45rem 1rem; border-radius: .5rem; border: 1px solid var(--line); background: none; color: inherit; cursor: pointer; }
button.small { padding: .1rem .6rem; font-size: .8rem; margin-top: .2rem; } button.yes { background: #1a6b3c; border-color: #1a6b3c; color: #fff; } button.halt { border-color: #b3261e; color: #b3261e; }
.said { padding: .6rem 1rem; border-radius: .5rem; background: var(--line); margin-bottom: 1rem; }
.flows { padding: .6rem 1.25rem 1rem; border-bottom: 1px solid var(--line); background: var(--band); overflow-x: auto; }
.flows > summary { cursor: pointer; list-style: none; display: flex; gap: .5rem; align-items: center; flex-wrap: wrap; font-size: .8rem; color: var(--soft); padding: .2rem 0; } .flows > summary::-webkit-details-marker { display: none; }
.flows > summary::before { content: "▸"; } .flows[open] > summary::before { content: "▾"; } .chip { display: inline-flex; align-items: center; padding: .1rem .6rem; border-radius: 1rem; background: var(--card); border: 1px solid var(--line); color: CanvasText; }
.flow { margin: .6rem 0 0; } .flow svg { margin: 0 auto; } .offs { display: flex; gap: .5rem; flex-wrap: wrap; margin-top: .8rem; font-size: .8rem; color: var(--soft); align-items: center; }
.in p.now { display: flex; align-items: center; } .now .word { flex: 1; overflow: hidden; text-overflow: ellipsis; } .now .dot { flex: none; } .now .when { margin-left: .5rem; }
.card.shadow { stroke-dasharray: 5 4; filter: none; } a.box.dim { opacity: .6; } .tag.mode { background: none; border: 1px solid var(--line); } header .count { padding: .1rem .6rem; border-radius: 1rem; background: var(--pill); font-size: .8rem; color: inherit; } header .count.due { background: #ff9f0a; color: #fff; }
.flow.off { max-width: 15rem; } .flow h3 { margin: 0 0 .25rem; font-size: .8rem; font-weight: 600; color: var(--soft); } .flow p { margin: .2rem 0; font-size: .85rem; } .flow svg { display: block; }
.card { fill: var(--card); stroke: var(--line); stroke-width: 1; filter: drop-shadow(0 1px 2px rgb(0 0 0 / .08)) drop-shadow(0 4px 12px rgb(0 0 0 / .06)); }
.card.reading, .card.target { fill: var(--pill); filter: none; stroke: none; }
.edge { fill: none; stroke: var(--wire); stroke-width: 1.5; stroke-linecap: round; } .edge.live { stroke: var(--tint); stroke-width: 2; } .tip { fill: var(--wire); } .tip-live { fill: var(--tint); }
.in { padding: .55rem .8rem; font-size: .8rem; line-height: 1.3; height: 100%; overflow: hidden; color: CanvasText; } .in b { font-size: .92rem; font-weight: 600; margin-right: .4rem; } .in small { font-size: .75rem; } .in small, .when { color: var(--soft); } .in p.now { clear: both; }
a.box { cursor: pointer; } a.box:hover .card, a.box.on .card { stroke: var(--tint); stroke-width: 1.5; } a.box .in { pointer-events: none; } a.box .in form { pointer-events: auto; }
pre.words { white-space: pre-wrap; font: inherit; font-size: .9rem; padding: .8rem 1rem; border-radius: .6rem; background: var(--pill); max-width: 50rem; }
.in p { margin: .3rem 0 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .in form { float: right; }
.in.reading, .in.target { display: flex; flex-direction: column; justify-content: center; padding: 0 1rem; } .in.reading b, .in.target b { font-size: .82rem; } .in.reading small, .in.target small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.dot { display: inline-block; width: .55rem; height: .55rem; border-radius: 50%; margin-right: .4rem; background: #8e8e93; } .timeline { display: block; background: var(--card); border-radius: 12px; border: 1px solid var(--line); } .timeline .tick { stroke: var(--line); } .timeline .lane { stroke: var(--line); stroke-dasharray: 2 4; }
.timeline text { font-size: 12px; fill: var(--soft); } .timeline .who { font-size: 12px; fill: CanvasText; } .bar.fine { fill: #34c759; } .bar.wrong { fill: #ff3b30; } .bar.busy { fill: var(--tint); }
pre.said { max-height: 32rem; overflow: auto; background: var(--card); } a.chip { text-decoration: none; } .tag.by-agent { background: var(--tint); color: #fff; } .tag.by-merge { background: none; border: 1px solid var(--line); }
.dot.fine { background: #34c759; } .dot.skip { background: #ff9f0a; } .dot.wrong { background: #ff3b30; }
.tags { display: flex; gap: .3rem; align-items: center; } .tag { padding: .05rem .5rem; border-radius: 1rem; background: var(--pill); font-size: .75rem; } .tag.open { background: #ff9f0a; color: #fff; } .tag.right { background: color-mix(in srgb, #30a46c 18%, transparent); color: #1a6b3c; } .tag.wrong { background: color-mix(in srgb, #e5484d 16%, transparent); color: #b3261e; }
header a.tab { color: var(--soft); text-decoration: none; padding: .25rem .7rem; border-radius: 1rem; font-size: .9rem; max-width: 14rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } header a.tab.on { background: var(--pill); color: inherit; font-weight: 600; }
.wide { padding: 1.25rem; background: var(--band); min-height: calc(100vh - 3.4rem); } .wide h3 { margin: 1.5rem 0 .5rem; font-size: .75rem; text-transform: uppercase; letter-spacing: .05em; color: var(--soft); }
.topo { display: block; } .lab { font-size: 12px; fill: var(--soft); } .card.nyx { stroke: var(--tint); stroke-width: 1.5; } .card.chief { stroke: #af52de; stroke-width: 1.5; }
.figures { position: absolute; } .fig { vertical-align: -5px; margin-right: .4rem; fill: currentColor; stroke: currentColor; } .in.sys .fig { float: right; margin: 0 0 0 .4rem; }
.flat { stroke: none; } .eye { fill: var(--card); stroke: none; } .line { fill: none; stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; } .mark { fill: none; stroke: var(--card); stroke-width: 2.6; stroke-linecap: round; stroke-linejoin: round; } .mark.thin, .line.thin { stroke-width: 1.8; } .mark.mid { stroke-width: 2.2; }
.c-people { color: #a044d6; } .c-nyx { color: var(--tint); } .c-app { color: #1f9d48; } .c-engine { color: #d97a00; } .c-outside { color: #5f6b7a; }
.card.r-people { fill: #f7eefc; stroke: #a044d6; stroke-width: 1.5; } .card.r-nyx { fill: #ecf4ff; } .card.r-app { fill: #ebf8ef; stroke: #1f9d48; } .card.r-engine { fill: #fff5e6; stroke: #d97a00; } .card.r-outside { fill: #f1f3f6; stroke: #8a94a3; stroke-width: 1; }
@media (prefers-color-scheme: dark) { .c-people { color: #c77dff; } .c-app { color: #4cd97b; } .c-engine { color: #ffb340; } .c-outside { color: #a3adba; }
  .card.r-people { fill: #23142d; stroke: #c77dff; } .card.r-nyx { fill: #0c1f36; } .card.r-app { fill: #0e2616; stroke: #4cd97b; } .card.r-engine { fill: #2b1f0a; stroke: #ffb340; } .card.r-outside { fill: #1b1e23; stroke: #6c7683; } }
.in.sys { white-space: normal; } .in.sys small { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .in.sys code { font: 12px ui-monospace, monospace; color: inherit; }
.agents { display: grid; grid-template-columns: repeat(auto-fill, minmax(19rem, 1fr)); gap: 1rem; } a.agent { display: block; padding: .9rem 1rem; border-radius: 14px; background: var(--card); border: 1px solid var(--line); color: inherit; text-decoration: none; box-shadow: 0 1px 2px rgb(0 0 0 / .06), 0 4px 12px rgb(0 0 0 / .05); }
a.agent:hover { border-color: var(--tint); } .agent b { font-size: 1rem; } .agent p { margin: .35rem 0 0; font-size: .85rem; } .agent small { color: var(--soft); } .agent .state { float: right; font-size: .8rem; font-weight: 600; } .agent .tags { flex-wrap: wrap; }
.agent .when .dot { margin: 0 0 0 .2rem; width: .45rem; height: .45rem; } .dot.busy { background: var(--tint); animation: beat 1.2s ease-in-out infinite; } @keyframes beat { 50% { opacity: .35; } } .wide table { background: var(--card); border-radius: 12px; } .wide td { padding: .35rem .8rem; }
.judge { display: flex; gap: .4rem; align-items: center; margin-top: .6rem; } .judge input[type=text] { font: inherit; flex: 1; max-width: 26rem; padding: .4rem .6rem; border: 1px solid var(--line); border-radius: .5rem; background: none; color: inherit; } .judge label { display: inline-flex; align-items: center; min-height: 1.75rem; } .when { margin-left: auto; font-size: .75rem; }
button.run { padding: .1rem .7rem; font-size: .75rem; font-weight: 600; border: 0; border-radius: 1rem; background: color-mix(in srgb, var(--tint) 14%, transparent); color: var(--tint); }
:focus-visible { outline: 2px solid var(--tint); outline-offset: 2px; } a.box:focus-visible .card { stroke: var(--tint); stroke-width: 3; }
pre.copy { user-select: all; } .hand .judge { align-items: flex-end; max-width: 34rem; } .hand .judge .why { flex: 1 1 12rem; flex-direction: column; align-items: stretch; } .hand .judge input[type=text] { width: 100%; max-width: none; box-sizing: border-box; } .hand h4 { margin: .6rem 0 0; } pre.sent { font: inherit; padding: .9rem 1.1rem; border: 2px solid var(--tint); background: var(--card); margin: .4rem 0; } .answers { margin: 1rem 0; } .answers p { margin: 0 0 .5rem; } .later { display: flex; flex-wrap: wrap; gap: .5rem; align-items: center; margin-top: .6rem; } .later input { font: inherit; padding: .4rem .6rem; }
.ask label { display: flex; flex-direction: column; gap: .3rem; } .judge { flex-wrap: wrap; } .judge .why { display: flex; flex: 1; gap: .4rem; align-items: center; } details { margin: .8rem 0; }
.bench { display: grid; grid-template-columns: 17rem minmax(0, 1fr) minmax(0, 1.3fr); height: calc(100vh - 3.4rem); } .bench > * { overflow: auto; min-width: 0; } .bench nav a small { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.bench article { max-width: none; border-right: 1px solid var(--line); } .bench aside { padding: 1rem 1.25rem; background: var(--band); } .bench aside h3 { margin: 0 0 .5rem; font-size: .75rem; text-transform: uppercase; letter-spacing: .05em; color: var(--soft); }
.bench a.new { margin: .25rem 0 .5rem; text-align: center; font-weight: 600; color: var(--tint); background: color-mix(in srgb, var(--tint) 12%, transparent); } .ask { display: flex; flex-direction: column; gap: .6rem; max-width: 46rem; }
.ask textarea { font: inherit; min-height: 9rem; padding: .7rem .9rem; border: 1px solid var(--line); border-radius: .7rem; background: var(--card); color: inherit; resize: vertical; } .ask select { font: inherit; padding: .45rem .6rem; border: 1px solid var(--line); border-radius: .5rem; background: var(--card); color: inherit; }
.ask button { align-self: flex-start; background: var(--tint); border-color: var(--tint); color: #fff; font-weight: 600; } .made { padding: .8rem 1rem; margin: .6rem 0; border: 1px solid var(--line); border-radius: .7rem; background: var(--card); } .made p { margin: .3rem 0; }
.begin { padding: 1.25rem; border-bottom: 1px solid var(--line); } .begin > * { max-width: 46rem; } .begin li { margin: .4rem 0; } .begin li > form { margin: .6rem 0 1rem; } .begin .choices { display: flex; flex-wrap: wrap; gap: .5rem; } .begin li.later { display: list-item; color: var(--soft); } .begin .said { margin: .5rem 0; overflow-wrap: anywhere; } .begin .said p { margin: .2rem 0; } .said.failed { border-left: 4px solid #b3261e; }
.begin input[type=text] { font: inherit; width: 100%; max-width: 30rem; padding: .7rem .9rem; border: 1px solid var(--line); border-radius: .7rem; background: var(--card); color: inherit; } button.go { background: var(--tint); border-color: var(--tint); color: #fff; }
.picks { display: flex; flex-wrap: wrap; gap: .4rem; max-height: 14rem; overflow-y: auto; } .ask .picks button { background: var(--card); color: inherit; border-color: var(--line); font-weight: normal; text-align: left; max-width: 100%; overflow-wrap: anywhere; }
header a.count { text-decoration: none; } .need p { margin: .1rem 0; font-size: .85rem; } .need code, .begin code { overflow-wrap: anywhere; } .scroll { overflow-x: auto; }
.wanted, .came { max-width: 46rem; margin: 0 0 1rem; padding: 1rem 1.2rem; border: 1px solid var(--line); border-radius: 14px; background: var(--card); overflow-wrap: anywhere; } .wanted p, .came p { margin: .3rem 0; } .closely { border-left: 4px solid #ff9f0a; padding-left: .6rem; overflow-wrap: anywhere; }
.suggested { max-width: 46rem; margin: .6rem 0; padding: .6rem .9rem; border-radius: .6rem; background: var(--pill); overflow-wrap: anywhere; } .suggested p { margin: .2rem 0; }
.ways { display: flex; flex-wrap: wrap; gap: .9rem 1.4rem; align-items: flex-start; margin: .9rem 0; } .way { max-width: 100%; } .way > small { display: block; max-width: 15rem; margin-top: .3rem; color: var(--soft); } .way code { display: block; margin-top: .2rem; overflow-wrap: anywhere; } .way details { margin: 0; } .way summary { padding: .45rem 0; cursor: pointer; } .way .later { margin: 0; }
a.go { display: inline-block; padding: .45rem 1rem; border-radius: .5rem; background: var(--tint); color: #fff; text-decoration: none; }
.came { border-left-width: 5px; } .came.good { border-color: #30a46c; background: color-mix(in srgb, #30a46c 14%, var(--card)); } .came.soon { border-color: #ff9f0a; background: color-mix(in srgb, #ff9f0a 14%, var(--card)); } .came.bad { border-color: #e5484d; background: color-mix(in srgb, #e5484d 14%, var(--card)); }
.whole { max-width: 52rem; padding: 0; } .tile { position: relative; } a.yours { position: absolute; top: .8rem; right: .9rem; font-size: .85rem; padding: .2rem .8rem; border-radius: 1rem; background: #ff9f0a; color: #1c1c1e; font-weight: 600; text-decoration: none; } .queue li { margin: .5rem 0; }
.ties th { text-align: left; font-size: .8rem; color: var(--soft); } .ties td, .ties td:last-child { white-space: normal; overflow-wrap: anywhere; width: 33%; } .ties p { margin: .1rem 0; } .ties code { user-select: all; }
.closing { max-width: 34rem; margin: 12vh auto 0; padding: 1.5rem; } .closing .choices { display: flex; flex-wrap: wrap; gap: .75rem; margin-top: 1.25rem; }
.strip { display: flex; gap: .3rem; padding: .7rem 1.25rem 0; box-shadow: inset 0 -1px 0 var(--line); overflow: auto hidden; scrollbar-width: thin; }
.strip a { display: flex; flex: none; align-items: center; gap: .45rem; max-width: 18rem; padding: .5rem 1rem .55rem; border: 1px solid transparent; border-radius: .7rem .7rem 0 0; color: var(--soft); text-decoration: none; font-size: .9rem; }
.strip a:hover { background: var(--pill); color: inherit; } .strip a.on { background: var(--band); color: inherit; font-weight: 600; border-color: var(--line); border-bottom-color: var(--band); box-shadow: inset 0 2.5px 0 var(--tint); }
.strip .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .strip .dot { flex: none; margin: 0; } .strip .count { padding: 0 .5rem; border-radius: 1rem; background: #ff9f0a; color: #1c1c1e; font-size: .75rem; font-weight: 600; }
.strip ~ .bench { height: calc(100vh - 6.6rem); } .strip + .flows { margin-top: 0; padding-top: 1rem; } .strip + .flows h3 { display: none; }
header a.tab:focus, .strip a:focus { background: color-mix(in srgb, var(--tint) 14%, transparent); color: inherit; } header a.tab:active, .strip a:active { background: var(--tint); color: #fff; } .strip a:focus-visible { outline-offset: -3px; }
body.chief { display: flex; flex-direction: column; height: 100vh; margin: 0; background: var(--card); } .chief iframe { flex: 1; min-height: 0; width: 100%; border: 0; } .chief > .said { margin: 0; border-radius: 0; overflow-wrap: anywhere; }
.chief .top { padding: .8rem 1rem; border-bottom: 1px solid var(--line); overflow-wrap: anywhere; } .chief .top p { margin: .3rem 0; } .chief .ask { max-width: none; padding: .8rem 1rem; border-top: 1px solid var(--line); } .chief .ask p { margin: 0; overflow-wrap: anywhere; } .chief .ask textarea { min-height: 5rem; }
.ask button.leave { border: 0; background: none; padding: 0; color: var(--tint); font-weight: normal; text-decoration: underline; }
body.talk { display: block; height: auto; } .talk .top { position: sticky; top: 0; background: var(--card); } .talk .top details { display: inline-block; } .turns { padding: 1rem; } .turns p { overflow-wrap: anywhere; }
.mine, .theirs { white-space: pre-wrap; overflow-wrap: anywhere; } .mine { width: fit-content; max-width: 85%; margin: .8rem 0 .8rem auto; padding: .6rem .9rem; border-radius: 1rem; background: var(--tint); color: #fff; }
@media (max-width: 1099px) { main { grid-template-columns: minmax(14rem, 30%) minmax(0, 1fr); } .bench, .strip ~ .bench { grid-template-columns: 17rem minmax(0, 1fr); height: auto; } .bench article { border-right: 0; } .bench aside { grid-column: 1 / -1; border-top: 1px solid var(--line); } }
@media (max-width: 720px) { header { flex-wrap: wrap; gap: .25rem; } header form { margin-left: 0; } .bench, .strip ~ .bench, main { grid-template-columns: minmax(0, 1fr); height: auto; min-height: 0; } nav { border-right: 0; border-bottom: 1px solid var(--line); }
  article { padding: 1rem; } .agents { grid-template-columns: minmax(0, 1fr); } p { overflow-wrap: anywhere; } body.chief { height: auto; min-height: 100vh; } .chief iframe { min-height: 16rem; }
  table, tbody { display: block; } tr { display: flex; flex-wrap: wrap; border-top: 1px solid var(--line); } td { min-width: 0; max-width: 100%; border-top: 0; } .ties td, .ties td:last-child { width: 100%; } .ties th { padding-right: .75rem; }
  a, summary, button, select, input[type=text], input[type=datetime-local], .judge label { min-height: 2.5rem; } a, summary { padding: .55rem 0; } header a.tab { padding: .55rem .7rem; } a.yours { top: .4rem; padding: .55rem .8rem; } a.go { padding: .55rem 1rem; }
  .ask select, .ask textarea, .judge input[type=text], input[type=datetime-local] { width: 100%; min-width: 0; max-width: 100%; } .ask, .judge { max-width: 100%; } .judge { flex-wrap: wrap; } }
"""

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


def suggested(one):
    """What suggest.of says of an item, directly under its question: the suggestion with its reason, or why there is none, then Nyx's own sentences. "" for None."""
    if one is None:
        return ""
    if one["came"] == suggest.SUGGESTED:
        said = f'<p><b>{e("Suggested: " + one["label"])}</b> <small>by {e(one["engine"])}</small></p><p>Its reason: {e(suggest.says(one["why"]))}</p><p class="meta">{e(one["measured"])}</p><p>Wrong if, it says: {e(suggest.says(one["wrong_if"]))}</p><p>{e("Then: " + one["then"])}</p>'
    else:
        begins = f"{one['engine']} can't tell; it lacks: " if one["came"] == suggest.UNTOLD else "No suggestion: "
        said = f'<p>{e(begins + (suggest.says(one["missing"]) if one["came"] == suggest.UNTOLD else one["missing"]))}</p>'
    return (f'<div class="suggested">{said}' + (f'<p class="meta">{e("It was shown only a part of: " + one["cut"])}</p>' if one["cut"] else "")
            + "".join(f'<p class="closely">Nyx notes: {e(line)}</p>' for line in one["careful"]) + "</div>")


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
        elif label == service.AGAIN:
            form = button("again", token, label, css, spoken, id=item["id"])
        elif label in (service.REJECT, service.LET_GO, service.WITHDRAW):
            form = button("reject", token, label, css, spoken, id=item["id"], **({"letting": "yes"} if label == service.LET_GO else {}))
        elif label == service.THERE:
            form = f'<a class="{css}" href="{e(need["place"])}" rel="noreferrer noopener" aria-label="{e(spoken)}">{e(label)}</a>'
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


def two_lines(item):
    """What an item that sends nothing is about: its title and the first of what is said of it."""
    title, more = service.title(item), next((value for name in ("summary", "spec", "text") if isinstance(value := item["content"].get(name), str)), "")
    more = " ".join(more.split())
    return f"<p><b>{cut(title, 120) or e(item['kind'])}</b></p>" + (f"<p>{e(more[:160])}{'…' if len(more) > 160 else ''}</p>" if more and more != " ".join(title.split()) else "")


def noted(need): return f'<p class="closely">{e(need["note"])}</p>' if need["note"] else ""


def calls(call):
    """The tool an effect calls, and what the settings give it beside the item's own fields: a yes is to these too."""
    return (f'<p class="meta">{e("The tool " + call["tool"] + " at " + call["at"] + " is given each of these fields" + (", and what the settings fix:" if call["fixed"] else "."))}</p>'
            + (fields(call["fixed"]) if call["fixed"] else "")) if call else ""


def card(home, token, item, apps):
    """One item that is the owner's to answer: its application, the question, what is suggested, what it is about, and the answers. A yes is
    to the exact content, so all of that is there: an effect's words in full, anything else folded."""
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
        about = two_lines(item) + (f"<details><summary>All of it</summary>{fields(item['content'])}</details>" if yes else "")
    return (f'<section class="wanted"><p class="meta">{figure("window", "app", 18)}{e(item["app"])}</p><h2>{e(need["ask"])}</h2>{suggested(one)}{noted(need)}{about}{answers(token, item, need, one)}'
            f'<p><a href="/?item={e(item["id"])}" aria-label="{e("Details: " + called(item))}">Details</a></p></section>')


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


def whole(home, token, item):
    """One item in full: its question and its answers first, then what it is, then folded its technical details, the
    change and how Nyx got here."""
    apps, is_open = run.applications(home), item["status"] in service.OPEN
    hand, unsure = service.handing(home, item), service.doubting(home, item, apps)
    sent, change, verdict = None if hand else service.sending(home, item, apps), service.change(home, item), item.get("verdict")
    need = service.need(home, item, apps) if service.asks_something(home, item, apps) else None
    if need:
        there = "".join(f' <a href="{e(address)}" rel="noreferrer noopener">{e(address)}</a>' for address in need["there"])
        one = suggest.of(home, item, apps, need)
        head = f'<h2>{e(need["ask"])}{there}</h2>{suggested(one)}{noted(need)}{answers(token, item, need, one)}' + (f'<p><small>{e(service.OWN)}.</small></p>' if item["job"] == service.nyx.MONITOR and not service.set_aside(item) else "")
    else:
        withdraw = button("reject", token, service.WITHDRAW, "", f"Withdraw: {called(item)}", id=item["id"]) if service.can_withdraw(home, item, apps) else ""
        head = f'<h2>{cut(service.title(item), 120) or e(item["kind"])}</h2><p>{e(item["reason"])}</p>{undoing(token, item) if service.undoable(home, item, apps) else ""}{asking_anew(token, item) if service.can_ask_anew(home, item, apps) else ""}{withdraw}'
    told = "Judged " + verdict["verdict"] + " by " + verdict["who"] + (": " + verdict["why"] if verdict["why"] else "") + "." if verdict else ""
    asks = judging(token, item, told + " Say again:" if told else "Was this right?") if judged(item, sent is not None or service.effect(home, item)) else f"<p><small>{e(told)}</small></p>" if told else ""
    where = f'<p><a href="{e(item["ref"])}" rel="noreferrer noopener">{e(item["ref"])}</a></p>' if service.linked(item["ref"]) else ""
    seen = f" · found {item['times']} time(s){', and no longer' if item['over'] else ''}" if "times" in item else ""
    named = f"<p><b>{cut(service.title(item), 120)}</b></p>" if need and not sent and service.title(item) else ""
    call = service.calling(home, item, apps) if is_open or item["status"] == run.DRAFT else None
    what = posting(hand) if hand else doubted(unsure) if unsure else letter(item, sent) if sent else fields(item["content"]) + calls(call) if call else named + fields({name: value for name, value in item["content"].items() if name not in TECHNICAL and not (name == "title" and isinstance(value, str) and len(value) <= 120)})
    technical = fields({"kind": item["kind"], "job": item["job"], "state": item["status"], "why": item["reason"], "fingerprint": f'{item["fingerprint"][:16]}: a yes is for this content only',
                        **({"reference": item["ref"]} if item["ref"] else {}), **{name: item["content"][name] for name in TECHNICAL if name in item["content"]}})
    lines = "".join(f"<tr><td class=at>{e(moment(line.get('ts')))}</td><td>{loose(str(line.get('stage', '')))}</td><td>{loose(str(line.get('result', '') or line.get('by', '')))}</td>"
                    f"<td>{loose(str(line.get('reason', '')) if line.get('reason') != line.get('result') else '')}</td></tr>" for line in service.timeline(home, item["id"]))
    as_case = service.case(home, item["id"])[0] if verdict else None
    rounds = "".join(f"<p>{e(line)}</p>" for line in service.rounds_told(item))
    asked = f"<h3>Changes asked for</h3>{rounds}" if rounds else ""
    merge = f"<p>{e(service.merge_words(item))}</p>" if service.merge_words(item) else ""
    shares = "".join(f"<p>{e(line)}</p>" for line in item.get("shares_told", ()))
    fold = lambda name, body: f"<details><summary>{e(name)}</summary>{body}</details>" if body else ""
    return (f'{head}{asks}<p class="meta">{e(item["app"])} · {e(item["job"])} · {e(moment(item["made"]))}{seen}</p>{asked}{merge}{shares}{where}{what}'
            f'{fold("Technical details", technical)}{fold("The change", changed(change) if change else "")}{fold("How Nyx got here", f"<table>{lines}</table>" if lines else "")}'
            f'{fold("As a case for .nyx/cases/" + item["job"] + ".toml", "<pre>" + e(as_case) + "</pre>" if as_case else "")}')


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


WIDE, HIGH, PILL, LOW, ACROSS, DOWN, LANE, EDGE = 240, 108, 208, 44, 76, 18, 14, 14   # a job's card, a smaller pill, the room between, a passing line's lane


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
    under = height
    height += LANE * len(back)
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
    def round_(number, a, b):   # out into the room right of one card, down below all of them, and up in the room left of the other
        (x, y, w, h), (left, top, _, deep) = place[a], place[b]
        out, low, into, end = min(x + w + 12 + 4 * number, width - 4), under + LANE * number, max(left - 16 - 4 * number, 4), top + deep / 2
        return f'<path class="edge live" marker-end="url(#tip-live)" d="M{x + w:.0f},{y + h / 2:.0f} H{out:.0f} V{low:.0f} H{into:.0f} V{end:.0f} H{left - 4:.0f}"/>'
    def card(node):
        x, y, w, h = place[node["id"]]
        if node["kind"] != "job":
            word = node["note"]
            inside = f'<b>{e(node["name"])}</b><small title="{e(word)}">{e(word)}</small>'
        else:
            state = {"idle": "fine", "not yet run": "", "skipped": "skip"}.get(node["state"], "wrong")
            word = node["problem"] or (node["last"] if node["state"] in ("idle", "skipped") and node["last"] else node["state"])
            waiting = f'<span class="tag open">{node["open"]} open</span>' if node["open"] else ""
            waiting += "".join(f'<span class="tag {name}">{node[name]} {name}</span>' for name in ("right", "wrong") if node[name])   # its record, by people's word
            inside = (f'{button("run", token, "Run", "run", "Run " + node["name"] + " now", app=one["app"], job=node["name"])}<b>{e(node["name"])}</b><small>{e(node["schedule"]).replace("_", " ")}</small>'
                      f'<p class="now"><span class="dot {state}"></span><span class="word" title="{e(word)}">{e(word[:60])}</span><span class="when">{e(moment(node["ran"], short=True))}</span></p>'
                      f'<p class="tags"><span class="tag">{e(node["engine"] or "no engine")}</span><span class="tag mode">{e(node["mode"])}</span>{waiting}</p>')
        where = "/?" + urllib.parse.urlencode({"app": one["app"], "box": node["id"]})   # a click on a box shows it in full, below
        mark = " on" if chosen == one["app"] + "/" + node["id"] else ""
        dim = " shadow" if node.get("mode") == "shadow" else ""   # a job that does nothing on its own looks it
        return (f'<a class="box{mark}{" dim" if dim else ""}" href="{e(where)}"><title>{e(node["name"])}: details{e(" · " + word) if word else ""}</title>'   # what a pointer over the card is told: the whole of what may end in an ellipsis on it
                f'<rect class="card {node["kind"]}{dim}" x="{x:.0f}" y="{y:.0f}" width="{w}" height="{h}" rx="{14 if node["kind"] == "job" else h / 2:.0f}"/>'
                f'<foreignObject x="{x:.0f}" y="{y:.0f}" width="{w}" height="{h}"><div class="in {node["kind"]}">{inside}</div></foreignObject></a>')
    tip = lambda name: f'<marker id="{name}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path class="{name}" d="M1,1 L9,5 L1,9 z"/></marker>'
    return (f'<section class="flow"><h3>{e(one["app"])}</h3><div class="scroll"><svg viewBox="0 0 {width} {height:.0f}" width="{width}" height="{height:.0f}" role="img" aria-label="the jobs of {e(one["app"])}">'
            f'<defs>{tip("tip")}{tip("tip-live")}</defs>{"".join(line(chain) for chain in chains)}{"".join(round_(number, a, b) for number, (a, b) in enumerate(back))}{"".join(card(node) for node in one["nodes"])}</svg></div></section>')


def system(told):
    """Everything involved and where it is, as one picture: the owner and this computer's Nyx in the middle, the
    applications it looks after on the left, the code hosts and their chiefs on the right, the engines below."""
    nyx, apps, engines_shown = told["nyx"], told["applications"], told["engines"]
    hosts = [one for one in apps if one["host"]]
    W, GAP, LEFT, MID, RIGHT, TOP = 300, 14, 20, 500, 980, 150
    place, cards, lines = {}, [], []
    def card(key, x, y, h, kind, title, rows, state="fine", role="nyx", drawn="shield"):
        place[key] = (x, y, W, h)
        inside = figure(drawn, role) + (f'<b><span class="dot {state}"></span>{e(title)}</b>' if state else f"<b>{e(title)}</b>") + "".join(f'<small title="{re.sub("<[^>]*>", "", row)}">{row}</small>' for row in rows if row)   # a row is escaped already; without its marks it is its own title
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
             e(one["problem"]) if not one["usable"] else f'{one["jobs"]} agents · tests {"run here" if one["tests"] else "not run here"}'], "fine" if one["usable"] else "wrong", "app", "window")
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
    across = max(len(engines_shown), 1) * (W + 40) - 40
    x = MID + W / 2 - across / 2
    for one in engines_shown:
        card(f'engine/{one["name"]}', round(x), low, 104, "job", one["name"], [f'{e(one["kind"])} · {e(one["runs"])} · <code>{e(one["where"])}</code>', e(one["model"]),
             "does: " + e(", ".join(one["jobs"])) if one["jobs"] else "no agent uses it", "" if one["ready"] else "can not be started"], "fine" if one["ready"] else "wrong", "engine", "core")
        wire("nyx", f'engine/{one["name"]}', "task down · answer up" if one is engines_shown[0] else "", "down")
        x += W + 40
    width = max([px + pw for px, py, pw, ph in place.values()]) + 20
    shift = -min(0, min(px for px, py, pw, ph in place.values()) - 20)
    height = low + 104 + 20
    tip = '<marker id="tip" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path class="tip" d="M1,1 L9,5 L1,9 z"/></marker>'
    return (f'<div class="scroll"><svg class="topo" viewBox="{-shift:.0f} 0 {width + shift:.0f} {height:.0f}" width="{width + shift:.0f}" height="{height:.0f}" role="img" aria-label="what is involved, and where">'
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
            words = f'{moment(ran["at"], short=True)} · {took(ran["took"]) or "how long is not known"} · {"did its work" if ran["ok"] else "failed or was skipped"}'
            bars.append(f'<rect class="bar {"fine" if ran["ok"] else "wrong"}" x="{min(x(begun), LEFT + WIDE - 4):.1f}" y="{y + 5}" width="{max(4.0, x(ran["at"]) - x(begun)):.1f}" height="{ROW - 10}" rx="3"><title>{e(words)}</title></rect>')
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
        dot = {"working": "busy", "idle": "fine", "failed": "wrong", "no engine": "wrong", "skipped": "skip"}.get(agent["state"], "")
        word = f'working since {moment(agent["since"], short=True)}' if agent["state"] == "working" else agent["state"]
        record = agent["record"]
        tags = "".join(f'<span class="tag {name}">{record[name]} {label}</span>' for name, label in (("right", "right"), ("wrong", "wrong"), ("open", "open"), ("unjudged", "not judged"), ("refused", "refused")) if record.get(name))
        where = "/?" + urllib.parse.urlencode({"app": agent["app"], "box": "job/" + agent["job"]})
        runs = "".join(f'<span class="dot {"fine" if ran["ok"] else "wrong"}" title="{"did its work" if ran["ok"] else "failed or was skipped"}{" · " + took(ran["took"]) if took(ran["took"]) else ""}"></span>' for ran in agent["runs"][-12:])   # its last runs, oldest first
        last = took(agent["runs"][-1]["took"]) if agent["runs"] and agent["runs"][-1]["at"] >= (agent["ran"] or 0) else ""   # only of the run the line is about: one that found nothing new is not in the list
        review = service.review_words(agent["review"])
        return (f'<a class="agent" href="{e(where)}"><span class="state"><span class="dot {dot}"></span>{e(word)}</span>{figure("robot", "nyx")}<b>{e(agent["job"])}</b> <small>{e(agent["app"])}</small>'
                f'<p>{e(agent["purpose"])}</p><p><small>engine</small> {e(service.by_words(agent))} · <small>{e(agent["mode"])} · {e(agent["schedule"]).replace("_", " ")}</small></p>'
                f'<p><small>reads</small> {e(", ".join(agent["reads"]))} <small>makes</small> {e(", ".join(agent["makes"]))}</p>'
                f'<p><small>last run</small> {e(moment(agent["ran"]) or "never")}{" · took " + last if last else ""} · {e(agent["last"] or "")}</p><p class="tags">{tags or "<small>no record yet</small>"}<span class="when">{runs}</span></p>'
                + (f"<p><small>review</small> {e(review)}</p>" if review else "") + "</a>")
    rows = "".join(f"<tr><td class=at>{e(moment(line.get('ts')))}</td><td>{loose(str(line.get('app', '')))}</td><td>{loose(str(line.get('job', '')))}</td><td>{loose(str(line.get('stage', '')))}</td>"
                   f"<td>{loose(str(line.get('kind', '')))}</td><td>{loose(str(line.get('result', '') or line.get('by', '')))}</td><td>{loose(str(line.get('reason', '')) if line.get('reason') != line.get('result') else '')}</td></tr>" for line in lines)
    def told(agent, one):
        where = "/?" + urllib.parse.urlencode({"view": "agents", "app": agent["app"], "out": one["name"]})
        return f'<a class="chip" href="{e(where)}"><span class="dot {"busy" if one["live"] else ""}"></span>{e(agent["job"])} · {e(moment(one["at"]))}{" · being written" if one["live"] else ""}</a>'
    outputs = "".join(told(agent, one) for agent in found for one in agent["outputs"])
    opened = "" if said is None else (f'<h3>What the coding engine said: {e(said["name"])}{" · being written now" if said["live"] else " · " + e(moment(said["at"]))}</h3>'
                                      + ("<p class=meta>Only its end is shown; the file has all of it.</p>" if said["cut"] else "") + f'<pre class="said">{e(said["text"]) or "nothing yet"}</pre>')
    return (opened + (f'<h3>The last day</h3>{timeline(found, time.time())}' if found else "")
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
    state = box["problem"] or (box["last"] if box["state"] in ("idle", "skipped") and box["last"] else box["state"])   # the same word as on its card
    lines = "".join(f"<tr><td class=at>{e(moment(line.get('ts')))}</td><td>{loose(str(line.get('stage', '')))}</td><td>{loose(str(line.get('kind', '')))}</td><td>{loose(str(line.get('result', '') or line.get('by', '')))}</td>"
                    f"<td>{loose(str(line.get('reason', '')) if line.get('reason') != line.get('result') else '')}</td></tr>" for line in reversed(box["lines"]))
    idle = "" if not box["causes"] else ("<h3>Why it made nothing</h3><table>" + "".join(f"<tr><td>{count}</td><td>{loose(cause)}</td></tr>" for cause, count in box["causes"]) + "</table>"
                                         + "".join(f'<p class="meta">{e(moment(one["at"]))} · {e(one["cause"])}</p><pre class="words">{e(one["said"]) or "the engine said nothing"}</pre>' for one in box["nothing"]))
    return (f'<h2>{e(box["name"])}</h2><p class="meta">job · {e(box["app"])} · <b>{e(box["mode"])}</b> · {e(box["schedule"]).replace("_", " ")} · last ran {e(moment(box["ran"]) or "never")}</p><p>{e(box["purpose"])}</p>'
            f'<dl><dt>now</dt><dd>{e(state)}</dd><dt>engine</dt><dd>{e(service.by_words(box))}</dd><dt>reads</dt><dd>{e(", ".join(box["reads"]))}</dd>'
            f'<dt>makes</dt><dd>{e(", ".join(box["makes"]))}</dd><dt>record</dt><dd>{e(service.said(box["record"]))}{", " + str(box["record"]["open"]) + " open" if box["record"].get("open") else ""}</dd>'
            f'<dt>on its present instructions</dt><dd>{e(service.said(box["present"]))}</dd></dl>'
            f'{items}<h3>What it last did</h3>{"<table>" + lines + "</table>" if lines else "<p class=meta>Nothing recorded yet.</p>"}'
            f'{idle}<h3>Its instructions, from the main branch</h3><pre class="words">{e(box["instructions"]) or "none"}</pre>'
            + (("<h3>Its record by what it was told</h3><table>" + "".join(f"<tr><td class=at>{e(moment(one['at']))}</td><td>main at <code>{e(one['main'])}</code>{' · now' if one['present'] else ''}</td><td>{e(service.said(one['record']))}</td>"
                f"<td>{one['runs']} runs{', ' + str(one['failed']) + ' failed or was skipped' if one['failed'] else ''}{', ' + str(one['nothing']) + ' made nothing' if one['nothing'] else ''}</td></tr>" for one in box["versions"]) + "</table>"
                + (f"<p class=\"meta\">What it was told when main was at <code>{e(box['better']['main'])}</code> did better by people's word: {e(service.said(box['better']['record']))}. Going back is a change to the main branch, and the chief's.</p>" if box["better"] else "")) if box["versions"] else "")
            + ("<h3>Lessons, from the reasons people gave with their verdicts</h3><ul>" + "".join(f'<li><span class="tag {e(one["verdict"])}">{e(one["verdict"])}</span> {e(one["text"])} <small>{e(LESSON[one["state"]])} · {e(one["reach"])} · on its cases: {e(one["tested"] or "not tested")}{" · " + e(one["without"]) if one["without"] else ""}</small></li>' for one in box["lessons"]) + "</ul>" if box["lessons"] else ""))


SPOT = {"done": "fine", "working": "busy", "waiting": "skip", "set aside": "wrong"}   # an asking's state as a dot


def bench(home, token, chosen="", said="", app="", others=()):
    """The workbench: on the left what the owner asked and the agents, in the middle one asking and what was made of it,
    on the right the change itself. With no asking chosen, the middle is where a new one is written. `others` are askings
    listed besides those of `app`."""
    asked, agents, askable = [*service.asks(home, app=app or None), *others], service.agents(home, app=app or None), service.askable(home, app=app or None)
    def to(**query):
        return e("/?" + urllib.parse.urlencode(query))
    def under(*words):
        """The small line of an entry on the left, which ends in an ellipsis where it has no room."""
        return f'<small title="{e(" · ".join(words))}">{e(" · ".join(words))}</small>'
    ask = next((one for one in asked if one["id"] == chosen), None)
    def link(one):
        return (f'<a class="{"on" if ask and one["id"] == ask["id"] else ""}" href="{to(view="work", ask=one["id"])}"><span class="dot {SPOT.get(one["state"], "wrong")}"></span>{cut(one["text"].splitlines()[0], 60)}'
                f'{under(one["state"], one["job"], one["app"], moment(one["at"], True))}</a>')
    spot = {"idle": "fine", "not yet run": "", "skipped": "skip", "working": "busy"}
    crew = "".join(f'<a href="{to(view="agents")}"><span class="dot {spot.get(one["state"], "wrong")}"></span>{e(one["job"])}{under(one["app"], one["engine"] or "no engine", one["state"])}</a>' for one in agents)
    left = (f'<nav><a class="new" href="{to(view="work")}">+ New task</a>{"<h3>Asked</h3>" + "".join(link(one) for one in asked) if asked else ""}'
            f'<h3>Agents</h3>{crew or "<p class=meta>No agent is enabled.</p>"}</nav>')
    note = f"<div class=said>{e(said)}</div>" if said else ""
    if ask is None:
        options = "".join(f'<option value="{e(one["app"])}/{e(one["job"])}">{e(one["job"])} of {e(one["app"])}: {e(one["purpose"][:80])} (makes {e(", ".join(one["makes"]))})</option>' for one in askable)
        middle = (f'<h2>What should be done?</h2><p class="meta">Say it in your own words. The agent you choose works on a copy of the main branch; what it makes waits for review, and nothing is merged by Nyx.</p>'
                  f'<form class="ask" method="post" action="/ask"><input type="hidden" name="token" value="{e(token)}"><label>Agent<select name="to">{options}</select></label>'
                  f'<label>The work<textarea name="text" maxlength="{service.ASKED}" required placeholder="Describe the work" autofocus></textarea></label><button>Ask this agent</button></form>'
                  if askable else '<h2>No agent takes requests yet</h2><p class="meta">An application lets one of its jobs be asked by listing <code>owner</code> in what the job reads, in its <code>.nyx/app.toml</code>.</p>')
        return f'<div class="bench">{left}<article>{note}{middle}</article><aside><h3>The change</h3><p class="meta">Nothing is chosen.</p></aside></div>'
    made, change, apps = "", None, run.applications(home)
    for item in ask["items"]:
        content = item["content"]
        change = change or service.change(home, item)
        sent, hand = service.sending(home, item, apps), service.handed(service.settings(apps, item["app"]), item)
        unsure = service.doubting(home, item, apps)
        need = service.need(home, item, apps) if item["status"] in service.OPEN or unsure else None
        one = suggest.of(home, item, apps, need) if need else None
        way = f'<p><b>{e(need["ask"])}</b></p>{suggested(one)}{noted(need)}{answers(token, item, need, one)}' if need else undoing(token, item) if service.undoable(home, item, apps) else asking_anew(token, item) if service.can_ask_anew(home, item, apps) else ""
        where = f' · <a href="{e(item["ref"])}" rel="noreferrer noopener">{e(item["ref"])}</a>' if str(item["ref"] or "").startswith("https://") else ""
        words = (f"<p>{e(str(content.get('summary', '')))}</p>" if item["kind"] == "pull-request"   # a change is shown beside it, an effect as it is sent; anything else is its fields, each in full
                 else posting(hand) if hand else doubted(unsure) if unsure else letter(item, sent) if sent else fields(content) + calls(call) if (call := service.calling(home, item, apps)) and need
                 else fields({name: value for name, value in content.items() if name != "title"}))
        made += (f'<div class="made"><b>{cut(service.title(item), 120) or e(item["kind"])}</b><p class="meta">{e(item["kind"])} · <b>{e(item["status"])}</b>{where}</p><p>{e(item["reason"])}</p>{"<p><b>" + e(item["waits"]) + "</b></p>" if item.get("waits") else ""}{words}'
                 f'{"<p class=meta>Tests on this change: " + e(str(content["tests"])) + "</p>" if "tests" in content else ""}{way}<p><a href="/?item={e(item["id"])}">everything about it</a></p></div>')
    told = service.output(home, ask["app"], ask["log"]) if ask["log"] else None
    waits = {"waiting": "It waits for its agent: within a minute, or when the work now running is done.", "working": "Its agent is working on it now. This page keeps itself current."}.get(ask["state"], "")
    middle = (f'<h2>{cut(ask["text"].splitlines()[0], 120)}</h2><p class="meta">asked of {e(ask["job"])} of {e(ask["app"])} by {e(ask["who"])} · {e(moment(ask["at"]))} · <b>{e(ask["state"])}</b></p>'
              f'<pre class="words">{e(ask["text"])}</pre>{"<p class=meta>" + waits + "</p>" if waits else ""}'
              f'{"<h3>What was made of it</h3>" + made if made else "<p class=meta>Nothing was made of it.</p>" if ask["state"] in ("done", "set aside") else ""}'
              f'{"<h3>What its engine said" + (", so far" if told["live"] else "") + "</h3><pre class=said>" + e(told["text"]) + "</pre>" if told else ""}')
    right = changed(change) if change else '<p class="meta">No change to show.</p>'
    return f'<div class="bench">{left}<article>{note}{middle}</article><aside><h3>The change</h3>{right}</aside></div>'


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
        until = time.monotonic() + wait
        if self.busy():   # a button still being answered may be about to start one
            engines.over()
        while self.busy() and time.monotonic() < until:
            time.sleep(0.05)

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
    near = ops.checkouts_near(listed=service.nyx.app_paths(home.config / "apps"))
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
        return (f'<p><span class="dot {"fine" if one["ok"] else "wrong" if one["ok"] is False else ""}"></span>{e(one["said"])}</p>' + (f'<p class="meta">{more}</p>' if more else "")
                + (f'<p>{"To try it: " if one["ok"] else "Next: "}<code>{e(one["command"])}</code></p>' if one["command"] else ""))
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
ALL_OFF = "no job is switched on: enabled = true for one in its .nyx/app.toml, merged into its main branch"


def need_you(count): return f"{count} need{'s' if count == 1 else ''} you"


PER_APPLICATION = ("work", "pipeline", "agents", "changes")   # the views that show one application at a time, with no tab for all of them


def strip(tabs, view, current):
    """The tabs of the applications, `tabs` as service.projects tells of each, in the order given. `current` is the one that is open, or None for all of them; `view` is what each tab opens, "" for an application's own page."""
    def tab(on, query, inner, label=""):
        return f'<a{" class=on aria-current=page" if on else ""} href="{e("/" + ("?" + urllib.parse.urlencode(query) if query else ""))}"{label}>{inner}</a>'
    def one_tab(one):
        stands = need_you(one["waiting"]) if one["waiting"] else one["state"]
        inner = f'<span class="dot {SPOTS[one["state"]]}"></span><span class="name">{e(one["name"])}</span>' + (f'<span class="count">{one["waiting"]}</span>' if one["waiting"] else "")
        return tab(one["name"] == current, {"only": one["name"], **({"view": view} if view else {})}, inner, f' title="{e(one["name"])}" aria-label="{e(one["name"])}: {e(stands)}"')
    every = "" if view in PER_APPLICATION else tab(current is None, {"only": "", "view": view} if view else {}, '<span class="name">All</span>')   # the empty only= is what `page` never fills in
    return f'<div class="strip" role="navigation" aria-label="Applications">{every}{"".join(one_tab(one) for one in tabs)}</div>'


def listing(found):
    """Every application as a card, grouped by how it stands; a card leads to that application's page, and what needs the owner there to that."""
    def card(one):
        where, due = ("/?" + urllib.parse.urlencode({"only": one["name"], **more}) for more in ({}, {"view": "needs"}))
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


def project(about, needs, drafts, made=(), start=None, token="", kinds=()):
    """One application's page: how it stands, what needs the owner there (`needs`, the cards as `needing` draws them), what it only showed and what its agents made, by kind.
    With `start`, what service.start says of it, between the drafts and what was made: its newest survey in a few lines,
    the jobs that can be asked under their labels, and the form that asks one. With `kinds`, whether it is ready, as `readiness`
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
        options = "".join(f'<optgroup label="{named(group)}">' + "".join(f'<option value="{e(start["app"])}/{e(one["job"])}">{e(one["job"])}: {e(one["purpose"])}</option>' for one in group["jobs"]) + "</optgroup>" for group in start["groups"])
        return (f'<h2>Ask its agents</h2>{survey}{tables}<form class="ask" method="post" action="/ask"><input type="hidden" name="token" value="{e(token)}"><label>Agent<select name="to">{options}</select></label>'
                f'<label>The work<textarea name="text" maxlength="{service.ASKED}" required placeholder="Describe the work"></textarea></label><button>Ask this agent</button></form>')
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


def page(home, token, chosen="", said="", box=("", ""), view="", port=None, out="", commit="", ask="", only="", beside=None, did="", about=""):
    """The whole page. `did` and `about` name the last answer given and the item it was given to, and `said` is what came of it. With `only`, an application's name, every view shows that application alone, and every link and
    form of the page carries the name on, so it stays chosen until the owner goes back to all of them; the tabs of the applications name their own. `beside` is the
    work the first steps started."""
    doing = beside.now if beside else Doing()   # read before anything else: what a step that is said to be over made is there when the page looks
    with drawing.of(home) as once:   # all this page shows is read once, for this page; a button is answered with the home itself
        drawn = sheet(once, token, chosen, said, box, view, port, out, commit, ask, only, doing, did, about)
    return keep_chosen(drawn, only) if only else drawn


def keep_chosen(drawn, only):
    """What was drawn, with the chosen application's name in each of its links and forms."""
    carried = e(urllib.parse.urlencode({"only": only}))
    drawn = re.sub(r'href="/\?(?!only=)', lambda found: f'href="/?{carried}&amp;', drawn)
    return drawn.replace("</form>", f'<input type="hidden" name="only" value="{e(only)}"></form>')


VIEWS = {"needs": "Needs you", "work": "Work", "pipeline": "Pipeline", "system": "System", "agents": "Agents", "changes": "Changes", "connections": "Connections"}   # each view, as the header and the page's title call it


def begins(named, more=""):
    """How every page begins: `named` says which page it is, in its title, and `more` is what else its head holds."""
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{e(" · ".join(filter(None, (*named, "Nyx"))))}</title>{more}<link rel="stylesheet" href="/style.css">')


def header_bar(token, now, inbox, app, view, front=False):
    """The header. `now` and `inbox` are what service.status and service.needs tell, or None where that can't be read, which
    is said. `app` is the application that was chosen, `view` the entry that is on. Without a `token` it has no button."""
    def tab(label, on, **query):
        whole = f' title="{e(label)}"' if len(label) > 16 else ""   # an application's name that may end in an ellipsis
        return f'<a class="tab{" on" if on else ""}" href="{e("/" + ("?" + urllib.parse.urlencode(query) if query else ""))}"{whole}>{e(label)}</a>'
    listed = list(now["applications"]) if now else []
    its = app or (listed[0] if len(listed) == 1 else "")   # with one application there is nothing to choose
    talk = f'<a class="tab{" on" if view == "chief" else ""}" href="{e(chief_at(its) if its else "/chief")}">Chief</a>'
    due = sum(one["need"]["yours"] for one in inbox if not app or one["app"] == app) if now else 0   # with one application chosen, what is its own
    first = (f'<a class="tab{" on" if view == "needs" else ""}" href="/?view=needs" aria-label="Needs you: {due or ("nothing" if now else "not known")}">Needs you'
             + (f' <span class="count due">{due}</span>' if due else "") + "</a>")
    views = (talk + first + tab("Applications", front and not app) + (tab(app, front, only=app) if app else "")   # the chosen one is named, and its own page is one step away; `keep_chosen` adds its name to every link here but the one to all of them
             + "".join(tab(label, view == name, view=name) for name, label in VIEWS.items() if name != "needs"))
    if not now:
        standing = '<span class="stopped">How Nyx stands can&#x27;t be read now</span>'
    else:
        standing = f'<span class="stopped">Stopped: {e(now["stop"])}. Resume from the terminal: nyx resume</span>' if now["stop"] else (f'<span class="stopped">Halted alone: {e(", ".join(now["alone"]))}. From the terminal: nyx resume &lt;application&gt;</span>' if now["alone"] else "<span>stop off</span>")
        standing += f'<span class="stopped">Ledger broken: {e(now["ledger"][0])}</span>' if now["ledger"] else ""
    return f'<header><b>Nyx</b>{views}{standing}{"" if not token or now and now["stop"] else button("stop", token, "Stop everything", "halt")}</header>'


def bar(home, token, app="", view=""):
    """The header of a page that shows nothing of the record itself. Where the record or a folder can't be read it is there all the same, so that no words are lost for it."""
    try:
        with drawing.of(home) as once:
            now, inbox = service.status(once), service.needs(once)
    except Exception:   # whatever is wrong in what is kept of any application, the header is not worth the owner's words
        now, inbox = None, None
    drawn = header_bar(token, now, inbox, app, view)
    return keep_chosen(drawn, app) if app else drawn


def lost(home, token, said):
    """The page that stands for one that can't be shown: why, under the header, so that every view is one step away."""
    return f'{begins(("Not shown",))}{bar(home, token)}<div class="wide"><p>{e(said)}</p></div></html>'


def sheet(home, token, chosen, said, box, view, port, out, commit, ask, only, doing, did="", about=""):
    now, inbox = service.status(home), service.needs(home)
    app = only or None   # the one application the views are about, or all of them
    add = view == "add" and not app   # the list of applications with the form that adds one: this computer is looked through only when that is asked for
    view = view if view in VIEWS else ""
    front = view == "" and not chosen and not any(box) and not said   # nothing asked for but, at most, an application: the list of them, or that one's page. What a button of the pipeline answered is said there
    view = view or ("" if front else "item" if chosen and not any(box) else "pipeline")   # an item has a page of its own
    if app:
        service.chosen(home, app)   # a name nothing is known by is refused here, before anything is read for it
    found = [] if view == "item" else service.projects(home, inbox)
    listed, told = list(now["applications"]), {one["name"]: one for one in found}
    tabs = [told[name] for name in listed if name in told] + sorted((one for one in found if one["name"] not in listed), key=lambda one: one["name"])   # never by state, so that no tab moves
    if not listed or len(tabs) < 2 or front and not app:   # the first steps, one application, and the list of them have no tabs
        tabs = []
    shown = app   # the one application this view shows; `app` is the one that was chosen, which the header and every link follow
    if tabs and not app and view in PER_APPLICATION:
        shown = box[0] if any(one["name"] == box[0] for one in tabs) else view == "work" and ask and service.whose(home, ask) or tabs[0]["name"]
    def strays(rows):
        """Of rows about every application, those of one no longer listed: it may have no tab, so with none chosen they stand in every tab, and nothing is lost from sight."""
        return [one for one in rows() if one["app"] not in listed and one["app"] != shown] if tabs and not app else []
    moving = view == "work" and any(one["id"] == ask and one["state"] in ("waiting", "working") for one in service.asks(home, app=shown))   # an asking still under way keeps its page current; where something is typed, nothing reloads
    here = [one for one in inbox if not app or one["app"] == app]   # with one application chosen, what is its own
    alone = not now["applications"] and not (app or said or ask) and (front or view == "work")   # the first steps are the page
    item = service.item(home, chosen, shares=True) if view == "item" else None
    opened = service.detail(home, *box) if view == "pipeline" and all(box) else None
    on = view if view != "item" else "needs" if item and any(one["id"] == item["id"] and one["need"]["yours"] for one in inbox) else "pipeline"   # an item is under the view that lists it
    named = (("First steps",) if alone else ("Add a project",) if add and front else (app or "Applications",) if front
             else ((service.title(item) or item["kind"])[:120] if item else "Not known", "Item") if view == "item" else (VIEWS[view], opened["name"] if opened else "", shown))
    top = (begins(named, '<meta http-equiv="refresh" content="10">' if view in ("system", "agents") and now["applications"] else '<meta http-equiv="refresh" content="5">' if moving or doing.working and (alone or add and front) else "") +   # the two pictures of now keep themselves current; nothing is typed on them, but for the first steps where there is no application, whose own page is kept current while work is under way, when they hold no form
           f'{FIGURES}{header_bar(token, now, inbox, app, on, front)}{"" if now["applications"] else begin(home, token, doing)}{strip(tabs, view, shown) if tabs else ""}')
    if alone:   # only what still waits for an application no longer listed is under them
        return top + (f'<div class="wide">{listing(found)}</div>' if found else "") + "</html>"
    if front:
        if not app:
            return top + (adding(home, token, doing) if add else "") + f'<div class="wide">{"" if add else ADD}{listing(found)}</div></html>'
        about = next((one for one in found if one["name"] == app), None)
        if about is None:   # known by what the record holds of it, and nothing of it waits
            stop = service.guard.stop_reason(None, home.stop_file) or service.run.stopped_alone(home, app) or ""
            about = {"name": app, "usable": False, "on": None, "problem": "no application is listed by this name now", "state": "halted" if stop else "idle", "waiting": 0, "queued": 0, "doing": None, "ran": None, "stop": stop}
        kinds = next((one["kinds"] for one in ready.found(home, app)), ())
        return top + f'<div class="wide">{project(about, needing(home, token, here, app), service.drafts(home, app), service.made(home, app), service.start(home, app), token, kinds)}</div></html>'
    if view == "needs":   # what came of the last answer stands on top, then the next card
        box_said = outcome(token, service.came(home, did, about, said), did) if said else ""
        return top + f'<div class="wide">{box_said}{needing(home, token, here, app or "")}</div></html>'
    if view == "item":
        note = f'<div class="said">{e(said)}</div>' if said else ""
        return top + f'<div class="wide"><article class="whole">{note}{whole(home, token, item) if item else "<p class=meta>No single item is known by this.</p>"}</article></div></html>'
    if view == "work":
        return top + bench(home, token, ask, said, shown or "", strays(lambda: service.asks(home, but=listed))) + "</html>"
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
    waiting = [one for one in mine if one["status"] == "waiting"]
    held = [one for one in mine if one["status"] == "held"]
    unposted = [one for one in mine if one["status"] == run.YOURS]   # what a person is to post by hand
    unsure = [one for one in mine if "unsure" in one]   # what may have been sent, or may still be there
    drafts, pictures = service.drafts(home, shown), service.graph(home, app=shown)
    gone += strays(lambda: service.drafts(home)) + strays(lambda: service.recent(home, most=None))[:12]
    drawable, off = [one for one in pictures if one.get("nodes")], [one for one in pictures if not one.get("nodes")]
    spot = {"idle": "fine", "not yet run": "", "skipped": "skip", "working": "busy"}   # folded, the picture is still one dot for each agent
    chips = "".join(f'<span class="chip"><span class="dot {spot.get(node["state"], "wrong")}"></span>{e(node["name"])}</span>' for one in drawable for node in one["nodes"] if node["kind"] == "job")
    lit = f"{box[0]}/{box[1]}" if opened else ""   # the box that is shown in full
    item = service.item(home, chosen, shares=True) if chosen else (mine[0] if mine and not opened else None)
    def link(one):
        return (f'<a class="{"on" if item and one["id"] == item["id"] else ""}" href="/?item={e(one["id"])}">{cut(service.title(one), 70) or e(one["kind"])}'
                f'<br><small>{e(one["status"])} · {e(one["app"])} · {e(one["job"])} · {e(one["kind"])}</small></a>')
    def group(name, items, empty=""):
        return f"<h3>{e(name)}</h3>" + "".join(link(one) for one in items) if items else f"<h3>{e(empty)}</h3>" if empty else ""
    engines_shown = "".join(f'<div class="job"><b>{e(one["name"])}</b> <small>{e(one["kind"])} · {e(one["runs"])} · {"ready" if one["ready"] else "<span class=stopped>can not be started</span>"}</small></div>'
                            for one in service.engines_set(home))
    import connect   # here, not at the top: it reads the modules this one does
    unconnected = "".join(unmet(line) for line in connect.state_of(home) if "NOT " in line or "none named" in line or "is not" in line)
    body = boxed(opened) if opened else '<p class="meta">Nothing waits for you.</p>'
    if opened and opened["kind"] == "job" and opened["mode"] != "shadow":
        body += f'<h3>Its freedom</h3><p>{button("demote", token, "Put " + opened["name"] + " in shadow", app=opened["app"], job=opened["name"])}</p>'
    if item:
        body = whole(home, token, item)
    return (top +
            f'<details class="flows"{"" if chosen else " open"}><summary>Pipeline{chips}</summary>{"".join(drawn(one, token, lit) for one in drawable)}'
            f'{"<div class=offs>Not running: " + "".join(drawn(one, token) for one in off) + "</div>" if off else ""}</details>'
            f'<main><nav>{group("Waits for your yes", waiting, "Nothing waits for your yes")}{group("Yours to post", unposted)}{group("Not known: say what became of it", unsure)}{group("Held", held)}{group("Drafts: nothing happens with these", drafts)}{group("Of applications no longer listed", gone)}'
            f'{group("Lately", service.recent(home, app=shown))}<h3>Engines</h3>{engines_shown or "<p class=meta>None is set up: nyx connect, in a terminal, lists the ones to connect.</p>"}{"<h3>Not connected</h3>" + unconnected if unconnected else ""}</nav>'
            f'<article>{f"<div class=said>{e(said)}</div>" if said else ""}{body}</article></main></html>')


def closing(home, token, work):
    """What the window of `nyx desktop` shows when it was closed while something was at work: it comes back once, to ask.
    Whoever goes on to a view from there keeps Nyx open: each link of the header says so. The header has no button there,
    for its answer would lead on to another page with the question left open."""
    says = (f"<h2>Work is under way</h2><p>{e(work[:1].upper() + work[1:])}. Closing Nyx ends it, and what it has done so far may be lost.</p>" if work
            else "<h2>Close Nyx?</h2><p>Nothing is under way.</p>")
    kept = re.sub(r'href="(/[^"]*)"', lambda found: f'href="{found[1]}{"&amp;" if "?" in found[1] else "?"}kept=yes"', bar(home, ""))
    return (begins(("Close Nyx?",), '<meta http-equiv="refresh" content="5">') + f'{kept}<section class="closing"><b>Nyx</b>{says}'
            f'<div class="choices">{button("keep", token, "Keep Nyx open")}{button("close", token, "End it and close" if work else "Close Nyx", "halt" if work else "")}</div></section></html>')


def chief_at(app, **more):
    """The address of the conversation with this application's chief."""
    return "/chief?" + urllib.parse.urlencode({"only": app, **more})


# The one script there is, on the chief's page alone. Without it the button sends, and nothing is said of Enter.
# Words not yet sent are kept for this window alone, by the browser, so that a look at another view costs none of them.
# While they are on their way the field is locked, and says so; Escape opens it again, and takes back nothing that has arrived: what was said is
# loaded again then, for what stops the sending stops that too, and once more for words that arrived late.
SCRIPT = """
const form = document.querySelector("form.ask"), box = form.elements.text, line = document.createElement("p");
const mine = "unsent " + form.elements.only.value, says = "Enter sends, Shift+Enter begins a new line.";
const keep = words => { try { words ? sessionStorage.setItem(mine, words) : sessionStorage.removeItem(mine); } catch {} };
const kept = () => { try { return sessionStorage.getItem(mine) || ""; } catch { return ""; } };
const unlock = () => { box.readOnly = false; line.textContent = says; keep(box.value); };
const talk = document.querySelector("iframe"), again = () => { talk.src = talk.src; };
line.className = "meta"; line.setAttribute("role", "status"); box.after(line);
if (!box.value) box.value = kept();
unlock(); box.focus(); box.setSelectionRange(box.value.length, box.value.length);
box.addEventListener("input", () => keep(box.value));
box.addEventListener("keydown", event => {
  if (event.key === "Escape" && box.readOnly) { stop(); unlock(); again(); setTimeout(again, 5000); }
  if (event.key !== "Enter" || event.shiftKey || event.isComposing || event.keyCode === 229) return;
  event.preventDefault();
  if (!event.repeat && !box.readOnly && box.value.trim()) form.requestSubmit();
});
form.addEventListener("submit", () => { box.readOnly = true; line.textContent = "Sending. Escape opens the field again."; keep(""); });
addEventListener("pageshow", event => { if (event.persisted) unlock(); });
"""
SCRIPT_SOURCE = f"'sha256-{base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode()}'"   # what the policy of that page allows, and nothing else


def chief_page(home, token, app, item=None, words="", said=""):
    """The conversation with an application's chief as a whole page: what was said in a frame, which alone is asked for anew,
    and under it the form, which stands still, with the script by which Enter sends it. `item` is what chief.open_item told of what is open beside the words, `words`
    what stands in the field, and `said` why nothing was asked. With no application, the ones there are to choose from."""
    import chief   # here, not at the top: only the conversation needs it
    top = f'{begins(("Chief", app))}<body class="chief">{bar(home, token, app, "chief")}'
    if not app:
        links = " ".join(f'<a href="{e(chief_at(name))}" target="_top">{e(name)}</a>' for name in run.applications(home))
        return top + f'{FIGURES}<div class="top">{figure("chief", "people")}<b>Chief</b><p>Each application has a chief of its own. Choose whose: {links}</p></div></body></html>'
    about = (f'<input type="hidden" name="about" value="{e(item["id"])}"><p>About: {e(item["title"])} '
             '<button class="leave" name="leave" value="yes" formnovalidate>leave it out</button></p>') if item else ""   # a button, since a link would lose what is typed
    return (top + f'<iframe name="talk" title="The conversation" src="{e(chief_at(app, part="talk"))}"></iframe>'
            + (f'<p class="said failed" role="alert">{e(said)}</p>' if said else "")
            + f'<form class="ask" method="post" action="/chief-ask"><input type="hidden" name="token" value="{e(token)}"><input type="hidden" name="only" value="{e(app)}"><input type="hidden" name="once" value="{secrets.token_hex(8)}">{about}'
              f'<textarea name="text" maxlength="{chief.WORDS}" required aria-label="{e("What you ask the chief of " + app)}">\n{e(words)}</textarea><button>Send</button></form><script>{SCRIPT}</script></body></html>')


def unkept(error):
    """What is said of an error of the disk or of the record: the system's own words for it, without the path."""
    return "Nyx's data folder could not be read or written: " + ((error.strerror if isinstance(error, OSError) else str(error)) or type(error).__name__)


def unread(id):
    """What stands for the open item while the record can't be read: its number is kept, so that the words are not sent without it."""
    return {"id": id, "title": "what was open, which can't be read now"}


def given_back(home, why, form):
    """The answer to words for a chief that no form can hold any more: why nothing was asked, the words to copy, and the way to a new form, with what they are about."""
    about = {"about": form["about"][:200]} if form.get("about") else {}
    return (f'{begins(("Chief",))}{bar(home, "", view="chief")}'
            f'<div class="wide"><p>Nothing was asked: {e(why)}. <a href="{e(chief_at(form.get("only", "")[:200], **about))}">Open it again</a> and send your words from there:</p><pre class="sent copy">{e(form.get("text", ""))}</pre></div></html>')


def to_mend(why, mend):
    return f"<p>{e(why)}</p>" + (f"<p>To mend it: <code>{e(mend)}</code></p>" if mend else "")


def chief_talk(home, token, app, said="", ended=lambda app: None):
    """What the frame of that page shows: how the chief stands and what was said, asked for anew only while an answer is on
    its way. `said` is why a button here did nothing, and `ended` tells the last turn asked for at this page once it has ended."""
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
    def one(turn):
        about = f'<p class="meta">About: {e(turn["about"]["title"])}</p>' if turn.get("about") else ""
        if turn["ended"] == "answered":
            came = f'<div class="theirs">{e(turn["answer"])}</div>'
        elif under and not turn["ended"] and turn is turns[-1]:
            came = '<p class="meta"><span class="dot busy"></span>Answering</p>'
        elif unsure and not turn["ended"]:
            came = '<p class="meta">Whether it is being answered can&#x27;t be told now</p>'
        else:   # one left without an end, with nobody at work on it, is of a Nyx that died
            came = (f'<p class="meta">{e(chief.ENDED[turn["ended"] or "died"] + (": " + turn["why"] if turn["why"] else ""))}</p>'
                    + ("" if under else button("chief-again", token, "Send again", "small", only=app, turn=turn["id"])))
        notes = [*(["Its remote did not answer: this is of the main branch as last fetched."] if turn.get("stale") else []), *filter(None, [turn.get("lost")])]
        return f'{about}<div class="mine">{e(turn["words"])}</div>{came}' + "".join(f'<p class="meta">{e(note)}</p>' for note in notes)
    spot = {"ready": "fine", "answering": "busy", "stopped": "wrong", "not set up": "skip"}.get(stands["state"], "")
    act = button("chief-stop", token, "Stop", "halt small", only=app) if under else f'<details><summary>Clear</summary>{button("chief-clear", token, "Clear all that was said", "small", only=app)}</details>' if turns else ""   # opened first: it stands where Stop stood a moment ago
    anew = "5;url=" + chief_at(app, part="talk") if said or unsure else "2"   # a refusal stands at its button's address, which can't be asked for again, and long enough to be read
    # the newest stands on top and the document itself scrolls, so that a browser that asks for it anew stays where the reader is
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Chief</title>'
            + (f'<meta http-equiv="refresh" content="{e(anew)}">' if under or unsure else "") + f'<link rel="stylesheet" href="/style.css"><body class="chief talk">{FIGURES}'
            + f'<div class="top">{figure("chief", "people")}<b>Chief</b> of <a href="{e("/?" + urllib.parse.urlencode({"only": app}))}" target="_top">{e(app)}</a> · '
            + (e(stands["engine"]) + " · " if stands["engine"] else "") + f'<span class="dot {spot}"></span>{e(stands["state"])}' + (f' since {e(moment(stands["since"], short=True))}' if stands["since"] else "") + f" {act}"
            + (to_mend(stands["why"], stands["mend"]) if stands["why"] else "") + unread + (f'<p class="said failed" role="alert">{e(said)}</p>' if said else "")
            + f'</div><div class="turns">{"".join(map(one, reversed(turns)))}</div></body></html>')   # the newest on top, and the document itself scrolls: a browser that asks for it anew stays where the reader is


IN_FRAME = ("/chief-again", "/chief-stop", "/chief-clear")   # the buttons whose answer is shown in the frame of the conversation
NOT_STARTED = "this computer could not start the work. It was not asked, and is counted all the same"
LONGEST_FORM = 65536   # bytes of one form
NEWER = 'Nyx was updated since this window was opened, and still runs the earlier version. <a href="/?view=closing">Close it</a>, and open Nyx again.'


def handler(home, token, port, beside, window=None):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args): pass

        def send(self, code, body, kind="text/html; charset=utf-8", location=None, framed=False, scripted=False):
            """`framed` is for the conversation with the chief alone: it may hold a frame, and be in one, of this page and no other. `scripted` is for the page of it that holds SCRIPT."""
            data = body.encode("utf-8")
            self.send_response(code)
            for name, value in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"), ("X-Frame-Options", "SAMEORIGIN" if framed else "DENY"),
                                ("Content-Security-Policy", "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'" + ("; frame-src 'self'; frame-ancestors 'self'" if framed else "") + (f"; script-src {SCRIPT_SOURCE}" if scripted else "")), ("Referrer-Policy", "no-referrer")):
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
            if url.path == "/style.css":
                return self.send(200, STYLE, "text/css; charset=utf-8")
            query = urllib.parse.parse_qs(url.query)
            if window and query.get("kept") == ["yes"] and not window.answer:   # a link of the page that asks whether to close
                window.answer = "keep"
            if url.path == "/chief":
                return self.chief_shown(*(query.get(name, [""])[0][:200] for name in ("only", "part", "about")))
            if url.path == "/favicon.ico":   # a browser asks for it by itself: nothing is read for that
                return self.send(404, "not found")
            if url.path != "/":
                return self.lost(404, "not found: this page has nothing at that address")
            if window:
                window.loaded = True
                if query.get("view") == ["closing"]:
                    return self.send(200, closing(home, token, window.work()))
            try:
                whole = page(home, token, query.get("item", [""])[0], query.get("said", [""])[0][:300], (query.get("app", [""])[0][:200], query.get("box", [""])[0][:200]), query.get("view", [""])[0], port, query.get("out", [""])[0][:200], query.get("commit", [""])[0][:40], query.get("ask", [""])[0][:40], query.get("only", [""])[0][:200], beside, query.get("did", [""])[0][:20], query.get("about", [""])[0][:80])
                self.send(200, whole.replace("</header>", f'</header><p class="said">{NEWER}</p>', 1) if window and window.changed() else whole)
            except service.Unlisted as error:
                self.unlisted(error)

        def lost(self, code, said, key=token):
            """What can't be shown or done is said on a page with the header, never on a bare one that leads nowhere."""
            self.send(code, lost(home, key, said))

        def unlisted(self, error, framed=False):
            if not framed:
                return self.lost(404, str(error))
            self.send(404, f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Nyx</title><link rel="stylesheet" href="/style.css"><p>{e(str(error))}</p></html>', framed=True)

        def chief_shown(self, only, part, about):
            """The conversation with an application's chief: the page, or the part of it that its frame shows. Opening it asks the chief nothing."""
            import chief   # here, not at the top: only the conversation needs it
            try:
                if only:
                    service.chosen(home, only)
            except service.Unlisted as error:
                return self.unlisted(error, part == "talk")
            if only and part == "talk":
                return self.send(200, chief_talk(home, token, only, ended=beside.ended), framed=True)
            item, said = None, ""
            try:
                item = chief.open_item(home, only, about) if only and about else None
            except (OSError, sqlite3.Error) as error:
                item, said = unread(about), unkept(error)
            self.send(200, chief_page(home, token, only, item, said=said), framed=True, scripted=bool(only))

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
                if self.path in IN_FRAME:
                    return self.send(403, "refused: this page is of an earlier start of Nyx; open it again", framed=True)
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
                        self.send(200, '<!doctype html><html lang="en"><meta charset="utf-8"><title>Nyx</title><link rel="stylesheet" href="/style.css"><section class="closing"><b>Nyx</b><p>Nyx is closing. If this window stays, close it.</p></section></html>')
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
                    elif self.path == "/chief-stop":
                        chief.stop(home, only)
                    else:
                        chief.clear(home, only)
                        beside.asked.pop(only, None)   # gone from memory too
                except service.Unlisted as error:
                    return self.send(404, given_back(home, str(error), form)) if asks else self.unlisted(error, True)
                except chief.Refused as error:
                    said = f"refused: {error.why}" + (f". To mend it: {error.mend}" if error.mend else "")
                except service.ledger.Broken as error:
                    said = f"refused: {error}"
                except state.Busy:
                    said = "refused: the record is in use on this computer; try again in a moment"
                except (OSError, sqlite3.Error) as error:   # a full disk: what can't be noted is not begun. Nothing is sent within the try, so this is never a browser that went away
                    said = f"refused: {unkept(error)}. Nothing was " + {"/chief-stop": "stopped", "/chief-clear": "cleared"}.get(self.path, "asked")
                if not said and not leave:
                    return self.send(303, "", location=where)
                self.send(200, chief_page(home, token, only, item, words, said) if asks else chief_talk(home, token, only, said, beside.ended), framed=True, scripted=asks)

        def answered(self, id, said, did=""):
            """After a button: an answer to an item leads back to what needs the owner, where what came of it stands on top; anything else to the pipeline."""
            did = (did or self.path[1:]) if self.path in ("/approve", "/edit", "/reject", "/again", "/undo", "/judge", "/posted", "/not-posted", "/posted-again") else ""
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
                only = (form.get("app", ""), form.get("job", ""))
                if not any((one["app"], one["job"]) == only for one in service.jobs(home)):
                    result = {"result": "refused", "reason": "no such enabled job"}
                else:
                    self.only = self.only or only[0]   # back to the tab of the application whose job was run
                    with state.lock(home.data), state.working(home.data, only[0]):   # Busy here means a cycle is working on this application, and the page says so
                        pass
                    service.ledger.ready(home.ledger)   # said now, where it is seen: nothing is started that could not be recorded
                    def later():
                        try:
                            run.cycle(home, engines.available(home.host(), home), only=only)
                        except Exception as error:   # said where the owner looks, not lost with the thread
                            run.record(home, app=only[0], job=only[1], stage="decide", result="skipped", reason=f"asked for from the page: {type(error).__name__}")
                    beside.go(later)
                    result = {"result": "started", "reason": f"{only[1]} of {only[0]}; reload this page to see what it made"}
            elif self.path == "/ask":   # the same as `nyx ask <app> <job> <words>`: kept, and its job started here and left to finish on its own
                app, _, job = form.get("to", "").partition("/")
                result = service.ask(home, app, job, form.get("text", ""), who)
                if result["result"] == "asked":
                    def later():
                        with contextlib.suppress(Exception):   # a cycle is running, or the job failed: the asking is kept, and the loop takes it up
                            run.cycle(home, engines.available(home.host(), home), only=(app, job))
                    beside.go(later)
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
