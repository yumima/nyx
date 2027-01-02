# SPDX-License-Identifier: AGPL-3.0-only
"""What an application's chief decides by itself, so that its owner is asked only what the chief can't decide. See docs/DESIGN.md, section 5.

    decide.look(home, "shop")                  # the loop's: asks the chief about what waits, and carries out each yes

The owner names a chief in host.toml: chief = "<engine>" under [applications.<name>]. From then on a plan and a change that
wait for a yes go to it first, unless approval = "owner" stands there too. It is asked as `suggest` asks, once for an
item as it stands, with the whole of its change. Its yes is carried out. Its no goes back to the job that made the thing, with
its reason, BACK times at most for one task; the no after that goes to the owner, and so does what it can't tell.

What it may never decide is said here and held in code, whatever it answers: `barred` for the item, `guard` for the yes
itself, and `merging` for what reached the main branch since the change was tested.
"""
import json
import re

import guard
import nyx
import run
import service
import state
import suggest

A_DAY = 100   # how often a day a chief is asked by itself for one application; suggestions = <number> in its table can only lower it


BACK = 2      # how often a chief sends one task back before its owner is asked


OPENS = {"api", "access", "auth", "private", "public", "signing", "encryption", "license", "ssh", "host"}   # beside it, a key is one that opens something


def chief_of(host, app):
    """The engine that decides for this application, or "" where its owner does."""
    grant = (host or {}).get("applications", {}).get(app, {})
    return "" if grant.get("approval") == "owner" else grant.get("chief", "")


def about_keys(path):
    """Is this a file about keys that open something? A key alone is as often one of a keyboard or of a table: it counts where the file is named so or ends in .key, as a private key's own file does, or beside a word that says what it opens."""
    parts = [[word.lower() for word in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", part)] for part in path.split("/")]
    words = {word for part in parts for word in part}
    return path.lower().endswith(".key") or bool(words & (suggest.KEYS - {"key", "keys"})) or any(part[:1] in (["key"], ["keys"]) and len(part) <= 2 for part in parts) or bool(words & {"key", "keys"} and words & OPENS)


def barred(home, st, application, item):
    """Why only the owner decides about this item, or "". Told from Nyx's own record and from git, never from what an engine said."""
    kind, content = item["kind"], item["content"]
    if kind not in ("item", "pull-request"):
        return "it takes effect outside, in your name"
    if "U" in item["marks"]:
        return "it was made from the words of strangers"
    if kind == "pull-request":
        paths = run.question(home, st, application, item)[0]["paths"]
        close = [part["short"] or part["what"] for part in service.rests_on(st, application.config, item) if part["look"]]
        if close:
            return "; ".join(close)
    else:
        paths = content.get("files") or []
    if not isinstance(paths, (list, tuple)) or not all(isinstance(path, str) for path in paths):
        return "which files it touches can't be told"
    if any(guard.matches(path, suggest.WATCHED) for path in paths):
        return "it touches what guards the application"
    words = {word.lower() for path in paths for word in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", path)}
    return "it touches files about keys" if any(about_keys(path) for path in paths) else "it touches files about payments" if words & suggest.PAYS else ""


def left(st, item):
    """Why the chief's yes to this very content was not carried out, or ""."""
    kept = json.loads(st.said_of(f"chief left/{item['id']}") or "null")
    return kept[1] if kept and kept[0] == state.digest(item["content"]) else ""


def yes(need, row):
    """Is this answer of the chief's a yes to what waits?"""
    return bool(row) and row["came"] == suggest.SUGGESTED and row["label"] in (service.APPROVE, service.MERGE, service.FIX, service.AGAIN) and not ({"change", "touches", "task", "item"} & set(filter(None, row["cut"].split(", "))))


def tried_again(st, item):
    """How often the chief had this plan taken up again after no change came of it."""
    return int(st.said_of(f"again by chief/{item['id']}") or 0)


def no(row):
    """Is this answer of the chief's a no, given of all that waits and with what is wrong?"""
    return bool(row) and row["came"] == suggest.SUGGESTED and row["label"] == service.REJECT and bool(row["why"]) and not row["cut"]


def sent(st, item):
    """How often the chief sent this task back already: a plan with those it stands in the place of, a change with those made of its plan before."""
    if item["kind"] == "pull-request":
        return int(st.said_of(f"sent back/{item['content'].get('for')}") or 0)
    count, id = 0, item["id"]
    while (before := st.instead_of(id)) and count <= BACK:
        count, id = count + (before["who"] == nyx.CHIEF), before["item"]
    return count


def goes_back(st, application, item):
    """Can the chief's no send this back to the job that made it: is there one that would do it again, and was it not sent back too often?"""
    if sent(st, item) >= BACK:
        return False
    if item["kind"] == "item":
        row = st.instead(item["id"])
        return not service.not_instead(st, application.config, item) and not (row and row["stands"] == "nothing" and row["who"] == nyx.CHIEF)   # nothing else came of its words: asked again it would end the same way
    plan, job = st.item(item["content"].get("for") or ""), application.config["jobs"].get(item["job"])
    return bool(plan) and plan["kind"] == "item" and plan["status"] == run.DONE and "forgotten" not in plan["content"] and bool(job) and job["enabled"] and plan["job"] in job["reads"]


def unfinished(st, application, item):
    """What a reviewed change still lacks, in its reviewer's words and by its tests, where that alone keeps it from the chief; "" otherwise. It is work, and no decision: it is done before anybody is asked."""
    if item["kind"] != "pull-request" or item["status"] != run.HELD or "U" in item["marks"] or not goes_back(st, application, item):
        return ""
    if service.waits_for_main(st, item):   # its tests fail as the main branch's own do: that is no work left to do
        return ""
    look = [part for part in service.rests_on(st, application.config, item) if part["look"]]
    kept = st.noted(item["id"], f"review/{item['content'].get('commit', '')}")
    if not look or not kept or not kept["answers"] or kept["garbled"] or any(part["what"] not in ("Finish line", "Still listed by its reviewer", "Tests of this commit") for part in look):
        return ""
    tests = [part for part in look if part["what"] == "Tests of this commit"]
    if tests and (item["content"].get("tested") != item["content"].get("commit") or service.tests_ended(item["content"].get("tests")) != "failed"):   # not run, or not known how they ended: nothing says that there is work to do, and it goes to whoever decides
        return ""
    lacks = [f"The finish line is not met: {sentence}" + (f" ({why})" if why else "") for (said, why), sentence in zip(kept["answers"], kept["done"]) if said == run.FAILS]
    lacks += [f"{one['file']}: {one['wrong']}" for one in kept["findings"] or () if "more" not in one]
    lacks += [f"Its tests do not pass: {line}" for part in tests for line in part["lines"]]
    return "\n".join(lacks)


def first(home, st, item, apps, need, known):
    """What an item needs, once the chief comes first: `need` as it is where there is no chief or it is not the chief's; else with
    `yours` off while the chief has yet to decide or its yes is about to be carried out, and with a word of why where it leaves it to the owner."""
    application = apps.get(item["app"])
    host = service.told_once(known, "host", home.host)
    if not need["yours"] or application is None or application.config is None or not chief_of(host, item["app"]):
        return need
    labels = {option["label"] for option in need["options"]}
    once_more = item["kind"] == "item" and item["status"] == run.DONE and service.AGAIN in labels and tried_again(st, item) < BACK   # no change came of it: a try more costs little, and after BACK of them its owner is asked
    if not (once_more or item["kind"] == "item" and item["status"] == run.WAITING and service.APPROVE in labels or item["kind"] == "pull-request" and item["status"] == run.HELD and labels & {service.MERGE, service.FIX}):
        return need
    says = lambda why: need | {"note": " ".join(part for part in (need["note"], f"The chief leaves this to you: {service.plain_line(why)}.") if part)}
    why = ("" if service.FIX in labels else barred(home, st, application, item)) or left(st, item)   # to ask for a fix merges nothing: its plan and its change are decided when they come
    if why and (lacks := unfinished(st, application, item)):
        return need | {"yours": False, "lacks": lacks, "by": chief_of(host, item["app"]), "asks": need["ask"], "ask": "Nothing to do. What its review still found goes back with it, and it is built again."}
    if why:
        return says(why)
    stands = suggest.mark(st, item, need)
    row, broke = st.suggestion(item["id"], stands), suggest.failed(st, item["id"], stands)
    wanted = st.instead(item["id"]) if item["kind"] == "item" else None
    if wanted and wanted["stands"] == "asked" and run.NOT_GIVEN in wanted["why"]:   # it would never be done again by itself, so it is not said to be
        return says(f"it wants this done another way, and {item['job']} can't be asked: {wanted['why']}")
    if no(row) and goes_back(st, application, item):
        return need | {"yours": False, "chief": chief_of(host, item["app"]), "asks": need["ask"], "ask": "Nothing to do. The chief sends this back with what is wrong, and it is done again."}
    if row and not yes(need, row):
        return need if row["came"] == suggest.SUGGESTED and not row["cut"] else says(f"it was shown only a part of the {row['cut']}" if row["cut"] else row["missing"] or "it gave no answer")
    if not row:
        ready = service.told_once(known, "engines", lambda: suggest.engines.available(host, home))
        name, lacks = suggest.allowed(home, st, application, item, need, host, ready)
        if name is None or broke:
            return says(f"it can't be asked now: {broke[0] if broke else lacks}")
    waits = service.there_yet(st, item) if row else ""
    if row and service.tested_with(st, item) is None:
        return need | {"yours": False, "chief": chief_of(host, item["app"]), "asks": need["ask"], "ask": f"Nothing to do. The chief said yes, and {service.TESTING}."}
    if waits:
        return need | {"yours": False, "chief": chief_of(host, item["app"]), "asks": need["ask"], "note": need["note"].replace(f"Not merged yet: {waits}.", "").strip(), "ask": f"Nothing to do. The chief said yes, and it is merged by itself once it can be: {waits}."}
    return need | {"yours": False, "chief": chief_of(host, item["app"]), "asks": need["ask"],
                   "ask": "Nothing to do. The chief decides this, and you are asked only if it can't."}


def look(home, app, asked=None):
    """Ask the chief about what waits and carry out each yes; where there is no chief, only ask for advice, as `suggest.look`
    does. Returns a line for each. The chief is asked with no lock held; each yes takes the lock, and is held against the item as it is then."""
    said = service.looked_there(home, app)   # first: nobody is asked for a merge the code host would refuse
    said += service.looked_here(home, app)
    said += suggest.look(home, app, asked)
    if not chief_of(home.host(), app):
        return said
    apps, st = run.applications(home), home.state()
    try:
        listed = service.needs(home, app, apps)
        lacking = [item for item in listed if item["need"].get("lacks")]
        ready = [(item, st.suggestion(item["id"], suggest.mark(st, item, item["need"]))) for item in listed if item["need"].get("chief")]
    except service.Unlisted:
        return said
    finally:
        st.db.close()
    def carried(item, row):
        came = service.by_chief(home, item["id"], item["fingerprint"], row)
        said.append(f"{item['app']} {item['job']} the chief said yes to {item['id'][:8]}: {came['result']}: {came['reason']}")
    later = []
    for item in lacking:
        came = service.back_by_chief(home, item["id"], item["fingerprint"], suggest.came_to(suggest.SUGGESTED, label=service.REJECT, why=item["need"]["lacks"], cut="", engine=item["need"]["by"]))
        said.append(f"{item['app']} {item['job']} {item['id'][:8]} goes back, unfinished: {came['result']}: {came['reason']}")
    for item, row in ready:
        if yes(item["need"], row):
            later.append((item, row)) if row["label"] == service.MERGE and service.to_test(home, item) else carried(item, row)
        elif no(row):
            came = service.back_by_chief(home, item["id"], item["fingerprint"], row)
            said.append(f"{item['app']} {item['job']} the chief sent {item['id'][:8]} back: {came['result']}: {came['reason']}")
    for item, row in later:   # last, for tests can take long: nothing that needs none waits behind them
        if came := service.tested_together(home, item):
            said.append(f"{item['app']} {item['job']} the chief said yes to {item['id'][:8]}: {came}")
        else:
            carried(item, row)
    return said
