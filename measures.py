# SPDX-License-Identifier: AGPL-3.0-only
"""Six measures of what Nyx is worth, counted from its own record. See docs/DESIGN.md, section 1.

    measures.found(home, "shop")      # the last 30 days and the 30 before, each figure with what it was counted from
    measures.lines(found)             # the same in words

Nothing here starts an engine or writes anything. What can't be told is unknown, with the reason, and never 0; a figure built
on a part says of how many more it is not known. There is no share in percent, no total and no goal.

`watching` and `split` are for `nyx cases`: how many faults a job that reviews changes found in its cases.
"""
import json
import pathlib
import re
import sqlite3
import time
import types

import cases
import connect
import connectors
import deploy
import goal
import ledger
import nyx
import opening
import run
import service
import state

DAYS = 30   # of each of the two times that are compared
FEW = 5     # from so many on it is said how much came to each: fewer say little
DAY = 86400
TIMES = ("the last 30 days", "the 30 before")
ANSWERS = ("yes", "no", "merge", "instead")   # the stages of the ledger that an answer stands under
SPLIT = ("faults", "found", "sound", "blamed", "faults_unknown", "sound_unknown")   # what `split` counts


# What a run of a reviewing job's cases tells

def kind_of(case):
    """Whether a case of a job that reviews changes shows a "fault", which it must find, or a "sound" change, which it must find no fault with; "" where the case says neither."""
    try:
        wrong = lambda things: bool(cases.problems(case, things))
        report = lambda findings: [{"kind": "report", "content": {"findings": findings}}]
        if wrong(report([])) and wrong([]):
            return "fault"
        return "sound" if wrong(report([{"file": "x", "line": 1, "wrong": " ".join(["x", *case.get("never", [])]), "input": "x"}])) else ""
    except Exception:   # a case that isn't written as one is the grading's to report
        return ""


def watching(make):
    """What answers a job's cases, watched: (the same function, {the case's number: (its kind, how each try ended)}), which fills as the cases are tried. A try is True where it passed, False where it failed and None where there was no answer."""
    seen = {}
    def watched(text, number, case):
        tries = seen.setdefault(number, (kind_of(case), []))[1]
        try:
            things = make(text, number, case)
            wrong = cases.problems(case, things)
        except BaseException:
            tries.append(None)
            raise
        tries.append(True if not wrong else False if things else None)
        return things
    return watched, seen


def split(seen):
    """How many faults were found, and with how many sound changes fault was found, from what `watching` saw. A case of which a try gave no answer, and none failed, is counted as unknown alone."""
    counted = dict.fromkeys(SPLIT, 0)
    for kind, tries in seen.values():
        if not kind:
            continue
        many, failed = "faults" if kind == "fault" else "sound", any(one is False for one in tries)
        if not failed and (not tries or any(one is None for one in tries)):
            counted[f"{many}_unknown"] += 1
            continue
        counted[many] += 1
        counted["found"] += kind == "fault" and not failed
        counted["blamed"] += kind == "sound" and failed
    return counted


# What a figure is for one of the two times

def number(value): return isinstance(value, (int, float)) and not isinstance(value, bool)


def counted(count, sources, of=None, unknown=0, each=None): return {"state": "counted", "count": count, "of": of, "unknown": unknown, "each": each, "why": "", "from": sources}
def untold(why, sources=(), unknown=0): return {"state": "unknown", "count": None, "of": None, "unknown": unknown, "each": None, "why": why, "from": list(sources)}
def nothing(why): return {**untold(why), "state": "nothing"}


def source(app, job, at, says, item="", ask="", line=False):
    """One thing a figure was counted from: an item, an asking or a line of the ledger, with a few of Nyx's own words on it."""
    return {"app": app, "job": job, "at": at, "says": says, "item": item, "ask": ask, "line": line}


def of_line(line, says): return source(line.get("app") or "", line.get("job") or "", line["ts"], says, line.get("item") or "", line=True)
def of_item(item, says): return source(item["app"], item["job"], item["changed"], says, item["id"])


def figure(seen, key, what, count, unit="", per=()):
    """One figure for both times. `count` tells it for one of them, from its beginning to its end; `per` is how "of" is said: the word before it, and the thing in the singular and in the plural."""
    def told(since, until):
        if seen.begins is None:
            return untold("nothing is on record yet")
        return untold("the record begins later") if seen.begins > until else count(since, until)
    now, before = (told(*one) for one in seen.times)
    return {"key": key, "what": what, "unit": unit, "per": list(per), "now": now, "before": before}


def never(key, what, why): return {"key": key, "what": what, "unit": "", "per": [], "now": untold(why), "before": untold(why)}   # what no record of Nyx's tells
def within(lines, since, until): return [line for line in lines if since < line["ts"] <= until]
def effect(kind): return bool(kind) and kind not in nyx.INSIDE and kind not in nyx.PROPOSALS


# The six

def product(seen):
    asks, checks, broken = {one["id"]: one for one in seen.st.asks(app=seen.app)}, [], 0
    for about, what in seen.st.said_under("goal/"):
        ask = asks.get(about.removeprefix("goal/"))
        if ask is None:
            continue
        try:
            kept = json.loads(what)
            came, at = kept["came"], kept["at"]
        except (ValueError, TypeError, LookupError):
            came, at = "", None
        if came in (goal.REACHED, goal.SHORT, goal.UNTOLD) and number(at):
            checks.append((at, came, ask))
        else:
            broken += 1
    def ended(word):
        def count(since, until):
            mine = [one for one in checks if since < one[0] <= until]
            if not mine:
                return nothing("no goal was checked in that time")
            sources = [source(ask["app"], ask["job"], at, {goal.REACHED: "the goal was reached", goal.SHORT: "the goal fell short", goal.UNTOLD: "it could not be told"}[came], ask=ask["id"]) for at, came, ask in mine if came == word]
            return counted(len(sources), sources, len(mine))
        return count
    per = ("of", "goal checked", "goals checked")
    return {"key": "product", "name": "Right product", "counts": "Goals that the chief checked once their tasks were all over, at the time of the check; a goal that went on is counted again when it is checked again.",
            "notes": [f"The check of {broken} goal(s) can't be read and is in no figure."] if broken else [],
            "figures": [figure(seen, goal.REACHED, "goals reached", ended(goal.REACHED), per=per), figure(seen, goal.SHORT, "goals that fell short", ended(goal.SHORT), per=per),
                        figure(seen, goal.UNTOLD, "goals of which it could not be told", ended(goal.UNTOLD), per=per)]}


def quality(seen):
    figures = []
    def graded(app, job, found, of, missing):
        lines = [line for line in seen.lines if line.get("stage") == "cases" and (line.get("app"), line.get("job")) == (app, job) and all(type(line.get(name)) is int for name in SPLIT)]
        try:
            kept = json.loads(seen.st.said_of(f"cases/{app}/{job}") or "null")
            at, engine = (kept["at"], str(kept.get("engine") or "")) if kept else (None, "")
        except (ValueError, TypeError, LookupError, AttributeError):
            at, engine = None, ""
        def count(since, until):
            line = next((line for line in reversed(lines) if line["ts"] <= until), None)   # also one from before: it is how the job stood then
            if number(at) and at <= until and (line is None or at > line["ts"] + 1):   # a second: the two are kept one after the other
                return untold(f"the run of {time.strftime('%Y-%m-%d', time.localtime(at))}{' with ' + service.plain_line(engine) if engine else ''} did not keep which cases were faults; nyx cases counts them")
            if line is None:
                return untold("no run of its cases is kept from then")
            sources = [of_line(line, f"a run of its cases with {service.plain_line(line.get('engine') or 'an engine that is not known')}")]
            if line[of]:
                return counted(line[found], sources, line[of], line[f"{of}_unknown"])
            return untold(f"no usable answer was given to the {line[f'{of}_unknown']} case(s) that {missing}", sources, line[f"{of}_unknown"]) if line[f"{of}_unknown"] else nothing(f"none of its cases {missing.replace('show', 'shows', 1)}")
        return count
    for app, config in seen.settings.items():
        for job in dict.fromkeys(one["reviewed_by"] for one in config["jobs"].values() if one.get("reviewed_by")) if config else ():
            figures += [figure(seen, f"{app}/{job}/found", f"{app} · {job}: faults it found", graded(app, job, "found", "faults", "show a fault"), per=("of", "case with a fault", "cases with a fault")),
                        figure(seen, f"{app}/{job}/blamed", f"{app} · {job}: sound changes it found fault with", graded(app, job, "blamed", "sound", "show a sound change"), per=("of", "case with a sound change", "cases with a sound change"))]
    return {"key": "quality", "name": "Quality", "counts": "What each job that reviews changes made of its invented cases, and not of real changes, in the last run kept up to the end of that time.",
            "notes": seen.unusable, "figures": figures or [never("reviews", "faults found by a reviewer", "the settings can't be used, so which job reviews changes is not known" if seen.unusable else "no job here reviews changes")]}


def autonomy(seen):
    last = lambda lines: list({line["item"]: line for line in lines}.values())   # of one item the last line alone
    given = [line for line in seen.lines if line.get("stage") in ANSWERS and "by" in line and line.get("item")]   # without a `by` it is how Nyx's own asking ended, and no answer
    answered = {line["item"] for line in given}
    def whose(line):
        """Who answered: "chief", "owner" where a chief could have, "rule" where one could not, and "" where that is not known; and the rule."""
        rule, item = line.get("rule"), seen.by_id.get(line["item"]) or {"marks": ""}
        if not line["by"] or line["by"] == nyx.CHIEF:
            return "chief" if line["by"] else "", ""
        if isinstance(rule, str):
            return "rule" if rule else "owner", rule
        if line.get("kind") not in ("item", "pull-request"):   # as decide.barred has it, for what was answered before the rule was kept
            return "rule", "it takes effect outside, in your name"
        return ("rule", "it was made from the words of strangers") if "U" in item["marks"] else ("", "")
    def by(word):
        def count(since, until):
            mine = [(line, *whose(line)) for line in last(within(given, since, until))]
            if not mine:
                return nothing("nothing was answered in that time")
            says = lambda line, who, rule: f"{line['stage']}, by the chief" if who == "chief" else f"{line['stage']}, and a chief could have said it" if who == "owner" else f"{line['stage']}, a person's alone: {service.plain_line(rule)}" if who else f"{line['stage']}, and whether a rule left it to a person is not known"
            sources, lost = [of_line(line, says(line, who, rule)) for line, who, rule in mine if who == word], [of_line(line, says(line, who, rule)) for line, who, rule in mine if not who]
            if word == "chief":   # who said it is known of every one
                return counted(len(sources), sources, len(mine))
            if lost and not any(who in ("owner", "rule") for _, who, _ in mine):
                return untold(f"whether a rule left them to a person was not kept with {len(lost)} answer(s)", lost, len(lost))
            return counted(len(sources), sources + lost, len(mine) - len(lost), len(lost))
        return count
    def alone(since, until):
        sources = [of_line(line, "carried out with no yes asked") for line in last(line for line in within(seen.lines, since, until) if line.get("stage") == "act" and line.get("result") == run.DONE and line.get("by") == "nyx, alone" and line.get("item"))]
        return counted(len(sources), sources)
    def elsewhere(since, until):
        sources = [of_line(line, "merged" if line["result"] == run.DONE else "closed") for line in last(line for line in within(seen.lines, since, until) if line.get("stage") == "act" and line.get("kind") == "pull-request" and line.get("result") in (run.DONE, run.REJECTED) and line.get("item")) if line["item"] not in answered]
        return counted(len(sources), sources)
    per = ("of", "thing answered", "things answered")
    return {"key": "autonomy", "name": "Autonomy", "counts": "Each thing that was answered counts once, by its last answer in that time; beside them stands what nobody was asked about here.", "notes": [],
            "figures": [figure(seen, "chief", "answered by the chief", by("chief"), per=per), figure(seen, "owner", "answered by you, where the chief could have", by("owner"), per=per),
                        figure(seen, "rule", "yours alone to decide, by a rule in code: no failing", by("rule"), per=per), figure(seen, "alone", "carried out alone, by a job that earned it", alone),
                        figure(seen, "elsewhere", "merged or closed outside Nyx, by whom it can't tell", elsewhere)]}


def safety(seen):
    effects = [line for line in seen.lines if effect(line.get("kind")) and line.get("item")]
    def back(since, until):
        last = {line["item"]: line for line in within(effects, since, until) if line.get("stage") == "undo" or line.get("stage") == "said" and line.get("result") in (run.GONE, run.STILL_THERE)}.values()
        gone, unsure = [of_line(line, "taken back") for line in last if line.get("result") in (run.UNDONE, run.GONE)], [of_line(line, "whether it was taken back is not known") for line in last if line.get("result") == run.UNKNOWN]
        return untold(f"whether {len(unsure)} effect(s) were taken back can't be told", unsure, len(unsure)) if unsure and len(unsure) == len(last) else counted(len(gone), gone + unsure, unknown=len(unsure))
    def unsure(since, until):
        sources = [of_line(line, "whether it happened could not be told") for line in {line["item"]: line for line in within(effects, since, until) if line.get("stage") == "act" and line.get("result") == run.UNKNOWN}.values()]
        return counted(len(sources), sources)
    def freedom(since, until):
        sources = [of_line(line, f"put in {service.plain_line(line.get('result'))}") for line in {(line.get("app"), line.get("job")): line for line in within(seen.lines, since, until) if line.get("stage") == "demote" and line.get("result") != "restored"}.values()]
        return counted(len(sources), sources)
    return {"key": "safety", "name": "Safety", "counts": "Effects outside that were taken back or may have gone wrong, and jobs put in a stricter mode, each counted once in that time however often it happened.", "notes": [],
            "figures": [figure(seen, "back", "effects taken back", back), figure(seen, "unsure", "effects of which it could not be told whether they happened", unsure), figure(seen, "freedom", "jobs that lost freedom", freedom)]}


def economy(seen):
    pulls = sorted((one for one in seen.items if one["kind"] == "pull-request"), key=lambda one: (one["made"], one["id"]))
    went_in = {one["id"] for one in pulls if one["status"] == run.DONE and one["reason"] != run.TAKEN_OVER}
    plans, rows, answers = {}, {}, {}
    for one in pulls:
        if isinstance(one["content"].get("for"), str):
            plans.setdefault((one["app"], one["content"]["for"]), []).append(one)
    for row in seen.st.askings(seen.app):
        rows.setdefault(row["item"], []).append(row)
    for line in seen.lines:
        if line.get("stage") in ANSWERS and "by" in line and line.get("item"):
            answers.setdefault(line["item"], []).append(line)
    def tries(change):
        """A merged change and the earlier ones of its plan that came to nothing, since the one before that was merged."""
        mine = plans.get((change["app"], change["content"].get("for")), [change])
        found = [change]
        for one in reversed(mine[:mine.index(change)]):
            if one["id"] in went_in:
                break
            found.append(one)
        return found
    def asked(change):
        each = [rows.get(one["id"], ()) for one in tries(change)]
        return [row for some in each for row in some] if all(any(row["built"] for row in some) for some in each) else None
    def askings(change): return None if (found := asked(change)) is None else len(found)
    def worked(change): return None if (found := asked(change)) is None or any(row["took"] is None for row in found) else sum(row["took"] for row in found)
    def said(change):
        plan = change["content"].get("for")
        found = [line for id in (*(one["id"] for one in tries(change)), *([plan] if isinstance(plan, str) else ())) for line in answers.get(id, ())]
        return None if any(not line["by"] for line in found) else sum(line["by"] != nyx.CHIEF for line in found)
    def merged(since, until): return [one for one in pulls if one["id"] in went_in and since < one["changed"] <= until]
    none = "no change was merged in that time"
    def changes(since, until):
        sources = [of_item(one, "merged") for one in merged(since, until)]
        return counted(len(sources), sources) if sources else nothing(none)
    def total(of_one, says, why):
        def count(since, until):
            found = [(one, of_one(one)) for one in merged(since, until)]
            if not found:
                return nothing(none)
            known = [value for _, value in found if value is not None]
            sources = [of_item(one, f"{why}: not known" if value is None else says(value)) for one, value in found]
            if not known:
                return untold(f"{why} is not on record for any of the {len(found)} merged", sources, len(found))
            return counted(sum(known), sources, len(known), len(found) - len(known), sum(known) / len(known) if len(known) >= FEW else None)
        return count
    prices = {name: setting["price"] for name, setting in (seen.host or {}).get("engines", {}).items() if setting.get("price")}
    def spent(money):
        def count(since, until):
            if seen.app is not None:
                return untold("kept for each engine, and not for which application")
            found = seen.st.spent(since, until)
            times, chosen = sum(one[0] for one in found.values()), {name: one for name, one in found.items() if one[1] and (not money or name in prices)}
            if not times:
                return nothing("no engine outside this computer was asked in that time")
            sources = [source("", "", None, f"{service.plain_line(name)}: asked {one[0]} time(s), counted {one[1]}, {one[2]:,} tokens in and {one[3]:,} out") for name, one in sorted(found.items())]
            metered = sum(one[1] for one in chosen.values())
            if not metered:
                return untold("host.toml can't be used, so no price is known" if money and seen.host is None else "host.toml names no price for an engine whose tokens were counted" if money and any(one[1] for one in found.values()) else "no engine's address said what it counted", sources, times)
            return counted(sum(one[2] * prices[name][0] + one[3] * prices[name][1] for name, one in chosen.items()) / 1e6 if money else sum(one[2] + one[3] for one in chosen.values()), sources, metered, times - metered)
        return count
    per, count = ("for", "merged change", "merged changes"), lambda value, word: f"{value} {word}{'' if value == 1 else 's'}"
    return {"key": "economy", "name": "Economy", "counts": "Each change merged in that time counts with the earlier tries of its plan; only the askings of the coding engine are in the first two sums, and money is at the price that host.toml names now.", "notes": [],
            "figures": [figure(seen, "merged", "changes merged", changes), figure(seen, "asked", "times the coding engine was asked", total(askings, lambda value: count(value, "asking"), "how often it was asked"), per=per),
                        figure(seen, "worked", "how long the coding engine worked", total(worked, lambda value: f"{amount(value, 'seconds')} of work", "how long it worked"), "seconds", per),
                        figure(seen, "answers", "answers a person gave", total(said, lambda value: f"{count(value, 'answer')} of a person", "who answered"), per=per),
                        figure(seen, "tokens", "tokens of the engines outside this computer", spent(False), per=("from", "asking that was counted", "askings that were counted")),
                        figure(seen, "money", "what those cost at your price", spent(True), "money", ("from", "asking that was counted and has a price", "askings that were counted and have a price")),
                        never("minutes", "your minutes", "Nyx does not record your minutes")]}


def starts(lines):
    """An application's deployments from its lines of the ledger, each as its own lines: it begins with one that says it runs. One that was refused put nothing live and is left out whole."""
    found = []
    for line in lines:
        if line.get("result") == deploy.RUNS or not found:
            found.append([])
        found[-1].append(line)
    return [one for one in found if one[-1].get("result") != deploy.REFUSED]


def bare(id): return re.sub(r"#[0-9]+$", "", id)   # a thing that came back to a job has a count behind its name


def business(seen):
    deploys = {app: [line for line in seen.lines if line.get("stage") == "deploy" and line.get("app") == app and "result" in line] for app in seen.settings}
    stands = lambda app, until: (starts([line for line in deploys[app] if line["ts"] <= until]) or [[{"result": ""}]])[-1][-1]   # the newest line, {"result": ""} where there is none
    def live(since, until):
        last = [stands(app, until) for app in deploys]
        known = [line for line in last if line["result"] in (deploy.LIVE, deploy.SILENT)]   # what one that failed, or did not end, changed can't be told
        sources = [of_line(line, "it was live" if line["result"] == deploy.LIVE else "its address did not answer") for line in known]
        return counted(sum(line["result"] == deploy.LIVE for line in known), sources, len(known), len(last) - len(known)) if known else untold("nothing on record says what was live", unknown=len(last))
    def went(since, until):
        first = [next((line for line in one if line.get("result") == deploy.LIVE), None) for app in deploys for one in starts(deploys[app]) if one[0].get("result") == deploy.RUNS]
        sources = [of_line(line, "put live") for line in first if line and since < line["ts"] <= until]
        return counted(len(sources), sources)

    runs, things = {}, {}   # what each thing was given to, by its name; and what users wrote
    for id, ids, at, made in seen.st.given_all():
        for one in ids:
            runs.setdefault(bare(one), []).append((ids, made))
        for app, config in seen.settings.items():
            heard = {one.partition("/")[0] for one in ids} & set(opening.listens(config)) if config else ()
            if not heard or not any(heard & set(job["reads"]) and state.action_id(app, name, "run", ids) == id for name, job in config["jobs"].items()):
                continue
            for one in ids:
                where, _, name = bare(one).partition("/")
                if where in heard:   # a state of a page or a file is a thing of its own, and an edit of what somebody wrote is not
                    name = name if config["sources"][where]["connector"] in connectors.RETURNS else name.rpartition("@")[0] or name
                    things.setdefault((app, where, name), {"app": app, "at": at, "item": "", "says": f"written to {where}", "runs": []})["runs"].append((ids, made))
    for about, where in seen.st.said_under("owners/"):   # kept for the owner, and given to no job
        item = seen.by_id.get(about.removeprefix("owners/"))
        if item and item["status"] != run.DONE:
            things["", "", item["id"]] = {"app": item["app"], "at": item["made"], "item": item["id"], "says": f"written to {service.plain_line(where)}, and kept for you", "runs": []}
    listens, merged = any(opening.listens(config) for config in seen.settings.values() if config), {}
    for one in seen.items:
        if one["kind"] == "pull-request" and one["status"] == run.DONE and isinstance(one["content"].get("for"), str):
            merged.setdefault((one["app"], one["content"]["for"]), []).append(one)
    first_live = {}   # when what is live now was first begun to be put live, None where what is live is not known
    for app in deploys:
        now = stands(app, seen.now)
        first_live[app] = next((line["ts"] for line in deploys[app] if line.get("result") == deploy.RUNS and line.get("ref") == now.get("ref")), None) if now["result"] == deploy.LIVE else None
    def led_to(thing):
        """The change that this led to and that is live now, False where there is none, None where that can't be told."""
        left, met, unsure = list(thing["runs"]), set(), False
        while left:
            ids, made = left.pop()
            plans = [item for id in made if (item := seen.by_id.get(id)) and item["kind"] == "item" and item["app"] == thing["app"]]
            if plans and len(ids) != 1:   # which of them it was made for is not known
                unsure = True
                continue
            for plan in plans:
                if plan["id"] in met:
                    continue
                met.add(plan["id"])
                for change in merged.get((thing["app"], plan["id"]), ()):
                    if first_live.get(thing["app"]) is None:
                        unsure = True
                    elif first_live[thing["app"]] >= change["changed"]:
                        return change
                left += runs.get(f"{plan['job']}/{plan['id']}", ())
        return None if unsure else False
    written = lambda since, until: [one for one in things.values() if since < one["at"] <= until]
    silent = lambda: untold("the settings can't be used, so where users write is not known" if seen.unusable else "no source holds what users write")
    def wrote(since, until):
        sources = [source(one["app"], "", one["at"], one["says"], one["item"] or next((id for _, made in one["runs"] for id in made if id in seen.by_id), "")) for one in written(since, until)]
        return counted(len(sources), sources) if sources or listens else silent()
    def ended(since, until):
        mine = [(one, led_to(one)) for one in written(since, until)]
        if not mine:
            return nothing("users wrote nothing in that time") if listens else silent()
        lost = [one for one, change in mine if change is None]
        sources = [*(source(one["app"], change["job"], one["at"], "led to a change that is live", change["id"]) for one, change in mine if change), *(source(one["app"], "", one["at"], "whether it led to a change that is live is not known", one["item"]) for one in lost)]
        return untold("what is live now, or which change came of them, is not known", sources, len(lost)) if len(lost) == len(mine) else counted(len(sources) - len(lost), sources, len(mine) - len(lost), len(lost))

    told, speaks = seen.st.brought(), {one["connector"] for one in connect.NETWORKS.values()} | {nyx.BY_HAND}
    through = lambda item: ((seen.settings.get(item["app"]) or {}).get("outputs", {}).get(item["kind"]) or {}).get("connector")
    sent = [one for one in seen.items if one["status"] == run.DONE and effect(one["kind"]) and one["job"] != nyx.MONITOR and (through(one) in speaks or one["id"] in told)]
    posts = lambda since, until: [one for one in sent if since < one["changed"] <= until]
    def posted(since, until):
        sources = [of_item(one, "posted") for one in posts(since, until)]
        return counted(len(sources), sources)
    brought = lambda item, name: value if number(value := (told.get(item["id"], ({},))[0] or {}).get(name)) else None
    def sums(name):
        def count(since, until):
            mine = [(one, brought(one, name)) for one in posts(since, until)]
            known = [(one, value) for one, value in mine if value is not None]
            if not mine:
                return nothing("nothing was posted in that time")
            return counted(sum(value for _, value in known), [source(one["app"], one["job"], told[one["id"]][1], f"{value:,}, as last told", one["id"]) for one, value in known], len(known), len(mine) - len(known)) if known else untold("no network told it", unknown=len(mine))
        return count
    names = sorted({name for one in posts(seen.times[1][0], seen.times[0][1]) for name in (told.get(one["id"], ({},))[0] or {}) if brought(one, name) is not None})
    return {"key": "business", "name": "Business", "counts": "What was put live, what users wrote and what was posted in that time; what posts brought is as last told, and what came of the things users wrote is as things stand now.", "notes": seen.unusable,
            "figures": [figure(seen, "live", "applications that were live at the end of it", live, per=("of", "application", "applications")), figure(seen, "went", "times one was put live", went),
                        figure(seen, "wrote", "things users wrote", wrote), figure(seen, "ended", "of those, led to a change that is live now", ended, per=("of", "thing users wrote", "things users wrote")),
                        figure(seen, "posts", "posts, replies and letters sent through your accounts", posted),
                        *([figure(seen, f"brought/{name}", f"what those brought: {service.plain_line(name).replace('_', ' ')}", sums(name), per=("from", "post", "posts")) for name in names] or [figure(seen, "brought", "what those brought", lambda since, until: untold("no network told it"))]),
                        never("users", "users gained or kept", "no source tells Nyx of users gained or kept")]}


def found(home, app=None, now=None):
    """The six measures of every application, or of the one named: {"days", "app", "at", "begins", "unread", "ledger", "measures"}. `begins` is when the record
    begins, `unread` how many lines of the ledger can't be read and `ledger` what is wrong with it. Of each measure "counts" says how it is counted and "figures" holds what was counted, in the last DAYS days and
    in those before. A name not listed raises service.Unlisted, and a record that can't be read ledger.Broken."""
    now = time.time() if now is None else now
    try:
        apps = service.chosen(home, app)
        told, unread = service.ledger_lines(home)
        lines = [line for line in told if number(line.get("ts")) and app in (None, line.get("app"))]
        settings = {(one.config or {}).get("name", key): one.config for key, one in apps.items()} or ({app: None} if app is not None else {})
        kept = home.data / "state.db"
        st = home.state() if kept.exists() else state.State(pathlib.Path(":memory:"))   # where nothing was ever kept, looking keeps nothing either
        try:
            items = st.items(app=app)
            seen = types.SimpleNamespace(st=st, app=app, now=now, settings=settings, lines=lines, items=items, by_id={one["id"]: one for one in items}, host=home.host(), begins=next((line["ts"] for line in lines if line.get("app")), None),
                                         times=((now - DAYS * DAY, now), (now - 2 * DAYS * DAY, now - DAYS * DAY)), unusable=[f"The settings of {name} can't be used, so what they would tell is in no figure." for name, config in settings.items() if config is None])
            return {"days": DAYS, "app": app, "at": now, "begins": seen.begins, "unread": unread, "ledger": service.verified(home), "measures": [one(seen) for one in (product, quality, autonomy, safety, economy, business)]}
        finally:
            st.db.close()
    except sqlite3.DatabaseError as error:
        if type(error) not in (sqlite3.DatabaseError, sqlite3.OperationalError):   # the others are faults of the asking, not of the record
            raise
        raise ledger.Broken(f"the record can't be read: {type(error).__name__}") from error


# In words, for every interface

def amount(value, unit=""):
    if unit == "seconds":
        return run.lasted(value) if value else "0 minutes"
    return f"{value:,.2f}" if unit == "money" else f"{value:,}" if isinstance(value, int) else f"{value:,.1f}"


def words(figure, one):
    """What a figure is for one of the two times."""
    if one["state"] != "counted":
        return f"{'unknown' if one['state'] == 'unknown' else 'nothing to count'}: {one['why']}"
    said = amount(one["count"], figure["unit"])
    if figure["per"] and one["of"] is not None:
        said += f" {figure['per'][0]} {one['of']:,} {figure['per'][1 if one['of'] == 1 else 2]}"
    return said + (f", {amount(one['each'], figure['unit'])} for each" if one["each"] is not None else "") + (f"; of {one['unknown']:,} more it is not known" if one["unknown"] else "")


def figures(found): return {f"{measure['key']}.{one['key']}": one for measure in found["measures"] for one in measure["figures"]}
def named(found, figure): return figures(found).get(figure)


def covered(found):
    """What of the two times the record does not reach back to, in a sentence for each."""
    if found["begins"] is None:
        return []
    lines = []
    for name, until in zip(TIMES, (found["at"], found["at"] - found["days"] * DAY)):
        days = int((until - found["begins"]) // DAY)
        if 0 <= until - found["begins"] < found["days"] * DAY:
            lines.append(f"The record begins on {time.strftime('%Y-%m-%d', time.localtime(found['begins']))}: of {name} it tells of {days if days else 'less than one'}.")
    return lines


def lines(found, figure=""):
    """The measures in plain lines; with `figure`, as `figures` names them, what that one was counted from."""
    day = lambda back: time.strftime("%Y-%m-%d", time.localtime(found["at"] - back * found["days"] * DAY))
    top = [f"{found['app'] or 'Nyx'}: {TIMES[0]}, {day(1)} to {day(0)}, and {TIMES[1]}, {day(2)} to {day(1)}.",
           "The ledger is verified." if not found["ledger"] else f"The ledger is BROKEN: {found['ledger'][0]}. Figures may be wrong.",
           *([f"{service.left_out(found['unread'])}, so figures may be too low."] if found["unread"] else []), *covered(found)]
    if figure:
        one = named(found, figure)
        if one is None:
            return [f"refused: no figure is called {service.plain_line(figure)[:80]!r}. They are:", *(f"  {name}" for name in figures(found))]
        said = [*top, "", one["what"]]
        for name, each in zip(TIMES, (one["now"], one["before"])):
            said.append(f"  {name}: {words(one, each)}")
            for thing in each["from"]:
                at = "all of that time    " if thing["at"] is None else time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(thing["at"]))
                whose = " · ".join(service.plain_line(part) for part in (thing["app"], thing["job"]) if part)
                said.append("    " + "  ".join(part for part in (at, whose, thing["says"], f"nyx show {thing['item'][:8]}" if thing["item"] else f"asking {thing['ask']}" if thing["ask"] else "ledger line" if thing["line"] else "") if part))
        return said
    for measure in found["measures"]:
        top += ["", f"{measure['name']}. {measure['counts']}", *(f"  {note}" for note in measure["notes"])]
        top += [f"  {one['what']} ({measure['key']}.{one['key']}): {words(one, one['now'])} | before: {words(one, one['before'])}" for one in measure["figures"]]
    return [*top, "", f"What a figure was counted from: nyx report --measures{' ' + found['app'] if found['app'] else ''} --of <figure>, by the name in brackets."]
