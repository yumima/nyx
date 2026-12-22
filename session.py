# SPDX-License-Identifier: AGPL-3.0-only
"""The terminal session: `nyx` alone. See docs/DESIGN.md, section 6.

It shows what waits and takes one short line at a time. Everything it does goes through the service, one item
per command, and a yes is asked for only with the item's exact content on the screen.
"""
import json

import service
import state

HELP = """  <number>            show that item in full        a <number>   approve it (asks, with its content shown)
  r <number>          reject it                     u <id>       take back an effect that was carried out
  stop | resume       halt everything, or let it run             log | report | status
  Enter               look again                    q            leave"""


def card(item, say):
    say(f"{item['id'][:8]}  {item['app']} · {item['job']} · {item['kind']} · {item['status']}")
    if item["reason"]:
        say(f"  {item['reason']}")
    for line in json.dumps(item["content"], indent=2, ensure_ascii=False, sort_keys=True).splitlines():
        say(f"  │ {line}")
    say(f"  fingerprint {item['fingerprint'][:16]}")


def overview(home, say):
    now, waiting = service.status(home), service.inbox(home)
    broken = f"  ·  LEDGER BROKEN: {now['ledger'][0]}" if now["ledger"] else ""
    say(f"Nyx  ·  {'STOPPED: ' + now['stop'] if now['stop'] else 'running'}  ·  {len(waiting)} waiting{broken}")
    for number, item in enumerate(waiting, 1):
        text = service.title(item)
        say(f"  {number}  {item['status']:<8} {item['app']} · {item['job']} · {item['kind']:<10} {text[:60]}")
    if not waiting:
        say("  Nothing waits for you.")
    return waiting


def run(home, ask=input, say=print):
    who, waiting = service.owner(home), overview(home, say)
    while True:
        try:
            words = ask("nyx> ").split()
        except (EOFError, KeyboardInterrupt):
            return 0
        verb, rest = (words[0], words[1:]) if words else ("", [])
        chosen = None
        number = verb if verb.isdigit() else rest[0] if verb in ("a", "r") and len(rest) == 1 and rest[0].isdigit() else ""
        if number:
            chosen = service.item(home, waiting[int(number) - 1]["id"]) if 0 < int(number) <= len(waiting) else None
            if chosen is None:
                say("  No item has that number; press Enter to look again.")
                continue
        try:
            if step(home, who, verb, rest, chosen, ask, say) == "leave":
                return 0
            if verb == "":
                waiting = overview(home, say)
        except state.Busy:
            say("  held: a cycle is running on this computer; try again when it has finished")


def step(home, who, verb, rest, chosen, ask, say):
    """One line of the session."""
    if True:
        if verb == "q":
            return "leave"
        elif verb == "":
            pass
        elif verb.isdigit():
            card(chosen, say)
            for line in service.timeline(home, chosen["id"]):
                say(f"  {line['stage']:<7} {line.get('result', '')} {line.get('reason', '')}")
        elif verb == "a" and chosen:
            card(chosen, say)
            if ask("  Approve this exact content? [y/N] ").strip().lower() == "y":
                result = service.approve(home, chosen["id"], chosen["fingerprint"], who)
                say(f"  {result['result']}: {result['reason']}")
            else:
                say("  Not approved.")
        elif verb == "r" and chosen:
            result = service.reject(home, chosen["id"], who)
            say(f"  {result['result']}: {result['reason']}")
        elif verb == "u" and len(rest) == 1:
            result = service.undo(home, rest[0], who)
            say(f"  {result['result']}: {result['reason']}")
        elif verb in ("stop", "resume") and not rest:
            result = getattr(service, verb)(home, who)
            say(f"  {result['result']}: {result['reason']}")
        elif verb == "status":
            for app, about in service.status(home)["applications"].items():
                say(f"  {app:<16} " + (" · ".join(f"{job} {mode}" for job, mode in about["jobs"].items()) if about["usable"] else f"NOT USABLE: {about['problems'][0]}"))
        elif verb == "log":
            for line in service.log(home, limit=15):
                say("  " + "  ".join(str(line.get(key, ""))[:60] for key in ("app", "job", "stage", "kind", "result", "reason")))
        elif verb == "report":
            for line in service.report_lines(home):
                say("  " + line)
        else:
            say(HELP)
