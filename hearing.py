# SPDX-License-Identifier: AGPL-3.0-only
"""What people write to an application's own account: what is its owner's to answer, and a word to each once what they wrote of is mended. See docs/DESIGN.md, section 15.

    hearing.account(config, source)                # the output that answers where this source reads, or ""
    hearing.owners(home, st, config, source, one)  # is this for the owner? Then it waits for them, and no job is given it
    hearing.look(home, app)                        # the loop's: drafts a word to each person whose report went live, each with its own yes

Nothing here asks an engine. What is delicate is told by the guard's own words, and the word to a person is Nyx's, for the owner to change."""
import re

import deploy
import guard
import nyx
import run
import state

THANKS = "Thank you for telling us. This is mended now, and the new version is live."
DAILY = {"password", "dead", "death", "died", "kill", "child", "court", "accident", "threat", "election", "war ", "reporter"}   # of the guard's delicate words, those a fault is often told with: no answer to them goes alone, and the jobs still sort them
TOLD = 20        # words drafted for one release, at most
KNOWN = 60       # titles of reports a job is shown, the newest
SHOWS = 2000     # characters of what somebody wrote that the owner is shown


def account(config, source):
    """The output through which somebody who wrote to this source is answered: the same account at the same network, or ""."""
    of = lambda table: (table.get("connector"), str(table.get("location", "")).rstrip("/").casefold())
    table = config.get("sources", {}).get(source)
    return next((name for name, one in config.get("outputs", {}).items() if table and of(one) == of(table)), "")


def heavy(words):
    """The first delicate thing in these words that no trouble with a program is told with, or ""."""
    spaced = " " + re.sub(r"[\W_]+", " ", guard.plain(words)) + " "
    return next((one.strip() for one in nyx.DELICATE if one not in DAILY and " " + one in spaced), "")


def kept(st, item):
    """Is this one that Nyx keeps for the owner? Its own record says so, never what an item holds: an engine writes that."""
    return st.said_of(f"owners/{item['id']}") is not None


def owners(home, st, config, source, one):
    """Is this, which somebody wrote to the application's account, for its owner to answer? It waits for them, and no job is given it until they said that it may."""
    text = one.get("text")
    word = heavy(text) if isinstance(text, str) and account(config, source) else ""
    if not word:
        return False
    app, id = config["name"], state.action_id(config["name"], "heard", "item", [source, one["id"]])
    found = st.item(id)
    if found is None:
        content = {"title": f"Somebody wrote to you: it is about “{word}”", "report": text[:SHOWS]}
        with st.whole():
            st.say(f"owners/{id}", source)
            st.add_item(id, app, next(name for name, job in config["jobs"].items() if source in job["reads"]), "item", content, ("P", "U"))
            st.set_item(id, run.WAITING, "it is for you: no job answers it, or is given it")
            run.record(home, app=app, job="", stage="sense", item=id, kind="item", result=run.WAITING, reason="what somebody wrote is for the owner")
        return True
    return found["status"] != run.DONE


def wrote(home, item):
    """What somebody wrote that this item is about or answers, word for word; "" where there is none or it is not kept."""
    st = home.state()
    try:
        if kept(st, item):
            return str(item["content"].get("report", ""))
        name, shown = item["content"].get("reply_to"), (st.made_from(item["id"]) or ((), ()))[0]
        return next((text for text in shown if name and (found := run.POSTED.match(text)) and found[1] == name), "")[:SHOWS]
    finally:
        st.db.close()


def reports(st, config):
    """Each item that was made of one thing somebody wrote to an account: [(the item, the account's output, the post's name, what the run was shown, when)]."""
    found = []
    for item in st.items(run.DONE, app=config["name"]):
        if item["kind"] != "item" or kept(st, item):
            continue
        for made, at in st.runs_of(item["id"]):
            given, shown = st.noted(made, "given"), st.noted(made, "input")
            if not given or not shown or len(given) != 1 or len(shown) != 1:   # of several it can't be told who wrote of it
                continue
            source = given[0].partition("/")[0]
            output, post = account(config, source), run.POSTED.match(shown[0])
            if output and post:
                found.append((item, output, post[1], shown[0], at))
    return found


def mended(st, app, item, since, by):
    """Is every task that came of this report merged before that time, and one of them after somebody wrote of it? Who writes of it later still has the trouble. A task that was turned down leaves it open, and so does one that is still to come."""
    tasks = [one for one in st.items(app=app) if one["kind"] == "item" and one["id"] != item["id"]
             and any(len(given := st.noted(made, "given") or []) == 1 and given[0].partition("#")[0] == f"{item['job']}/{item['id']}" for made, _ in st.runs_of(one["id"]))]
    merges = {one["content"].get("for"): one["changed"] for one in st.items(run.DONE, app=app) if one["kind"] == "pull-request" and one["changed"] < by}
    return bool(tasks) and all(task["id"] in merges for task in tasks) and max(merges[task["id"]] for task in tasks) > since


def standing(st, app, job):
    """What a job is shown beside what somebody wrote: the titles of its reports, so that five people with one trouble make one report; [] where there is none."""
    titles = list(dict.fromkeys(one["content"]["title"][:200] for one in reversed(st.items(app=app)) if one["job"] == job and one["kind"] == "item" and not kept(st, one) and isinstance(one["content"].get("title"), str)))[:KNOWN]
    return [{"id": "earlier", "text": "The titles of the reports there are. Where what you are given tells of the same thing, use that title exactly as it is. These make no report by themselves.\n" + "\n".join(titles)}] if titles else []


def look(home, app):
    """Draft a word to each person whose report went live with what is live now. Returns a line for each, [] where there is none."""
    application = run.applications(home).get(app)
    if application is None or application.config is None or run.stopped(home, app) is not None:
        return []
    config, st, told = application.config, home.state(), []
    try:
        there = deploy.live(deploy.history(home, st, app))
        if there is None or there.get("back") or st.said_of(f"heard/{app}") == there["commit"]:   # one that was live before mends nothing
            return []
        with state.keeping(st) as record:
            for item, output, post, shown, at in reports(st, config):
                if len(told) == TOLD or st.said_of(f"thanked/{app}/{output}/{post}") is not None or not mended(st, app, item, at, there["at"]):
                    continue
                job = next((name for name, one in config["jobs"].items() if one["enabled"] and output in one["makes"] and one["mode"] not in ("shadow", "draft")), "")
                if not job:
                    continue
                content = {"text": THANKS, "reply_to": post}
                id = state.action_id(app, job, output, content)
                step = state.action_id(app, job, "run", [f"mended/{post}"])
                with record.whole():
                    record.say(f"thanked/{app}/{output}/{post}", item["id"])
                    record.step(step, "input", lambda: [shown])   # whom it answers is told from this, as for any other reply
                    record.step(step, f"made/{id}", lambda: True)
                    record.say(f"anew/{id}", "it tells somebody that what they wrote of is mended: you say so, or nobody does")
                    record.add_item(id, app, job, output, content, ("P", "U"))
                    record.set_item(id, run.WAITING, "it tells somebody that what they wrote of is mended: you say so, or nobody does")
                    run.record(home, app=app, job=job, stage="heard", item=id, kind=output, result=run.WAITING, reason=f"item {item['id'][:8]} went live")
                told.append(f"{app}: a word to somebody whose report went live waits for you")
            if len(told) < TOLD:
                record.say(f"heard/{app}", there["commit"])
        return told
    finally:
        st.db.close()
