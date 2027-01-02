# SPDX-License-Identifier: AGPL-3.0-only
"""What people write to an application's own account: what is its owner's to answer, and a word to each once what they wrote of is mended. See docs/DESIGN.md, section 15.

    hearing.account(config, source)                # the output that answers where this source reads, or ""
    hearing.owners(home, st, config, source, one)  # is this for the owner? Then it waits for them, and no job is given it
    hearing.look(home, app)                        # the loop's: drafts a word to each person whose report went live, each with its own yes

Nothing here asks an engine. What is delicate is told by the guard's own words, and the word to a person is Nyx's, for the owner to change."""
import re
import subprocess
import time

import deploy
import guard
import nyx
import run
import state

THANKS = "Thank you for telling us. This is mended now, and the new version is live."
GIVEN = "Thank you for the idea. You can use it now: it is in the new version, which is live."   # to who wished for something: nothing was broken
DAILY = {"password", "dead", "death", "died", "kill", "child", "accident", "war "}   # of the guard's delicate words, those a fault is often told with: no answer to them goes alone, and the jobs still sort them
GRAVE = ("kill myself", "kill me", "kill you", "kill your", "kill him", "kill her", "want to die", "end my life", "my child", "my kid", "death threat", "someone died", "somebody died",
         "ambulance", "lots of blood", "electric shock", "got hurt", "was hurt", "hurt myself", "concussion", "in hospital", "to hospital", "unconscious")   # the same words, where no program is meant
LIMB = "wrist|arm|leg|ankle|elbow|shoulder|collarbone|rib|hip|jaw|tooth|bone|skull"
PART = f"{LIMB}|back|neck|hand|finger|foot|toe|knee|nose|teeth|face|skin"
BROKEN = re.compile(rf" (?:(?:broke|broken|breaking|fractured?|sprained|dislocated) (?:(?!on |in |for |by |with )\w+ ){{0,2}}(?:{LIMB})s?|(?:broke|broken|breaking|fractured?|sprained|dislocated|burned|burnt|injured|cut) (?:both )?(?:of )?(?:my|his|her|their|our) (?:\w+ )?(?:{PART})s?"
                    rf"|(?:my|his|her|their) (?:\w+ )?(?:{PART})s? (?:is|are|was|were|got) (?:\w+ )?(?:broken|fractured|sprained|dislocated|burned|burnt|bleeding)|(?:was|got|am|is|are|were|been|badly|seriously) injured) "
                    r"(?!buttons?|links?|menus?|builds?|devices?|end|ends|prints?|login|versions?|support|charts?|track\w*|fields?|icons?|pages?|screens?|api)")   # somebody, and no program
WRITER = re.compile(r"(?:status|post|comment) \S+(?: on post \S+)? by ([^,\n]+)")   # the line Nyx's own connector puts above what somebody wrote
UNNAMED = "someone"   # what the connectors write where the network gives no name: it says nothing of who it is
RECENT = 14 * 86400   # seconds: what was written longer ago and led to nothing is not shown any more
TOLD = 20        # words drafted for one release, at most
KNOWN = 60       # titles of reports a job is shown, the newest
LOOKS = 400      # commits of the main branch that are looked at for the one that brought a change


def account(config, source):
    """The output through which somebody who wrote to this source is answered: the same account at the same network, or ""."""
    of = lambda table: (table.get("connector"), str(table.get("location", "")).rstrip("/").casefold())
    table = config.get("sources", {}).get(source)
    return next((name for name, one in config.get("outputs", {}).items() if table and of(one) == of(table)), "")


def post_of(text, account_):
    """The address of a post as the line above it names it, where it is on the account's own server; else the account's."""
    line = str(text).partition("\n")[0]
    who = WRITER.match(line)
    found = re.search(r"https://[^\s,]+", line[who.end():] if who else line)
    host = lambda address: address.split("/")[2] if address.startswith("https://") else ""
    return found[0] if found and host(account_) and host(found[0]) == host(account_) else account_


def heavy(words):
    """The first delicate thing in these words that no trouble with a program is told with, or "". The line above them, with the name of whoever wrote it, is none of them."""
    head, parted, rest = words.partition("\n\n")
    words = rest if parted and run.POSTED.match(head) else words
    spaced = " " + re.sub(r"[\W_]+", " ", guard.plain(words)) + " "
    hurt = BROKEN.search(spaced)
    return hurt[0].strip() if hurt else next((one.strip() for one in (*GRAVE, *nyx.DELICATE) if one not in DAILY and " " + one in spaced), "")


def kept(st, item):
    """Is this one that Nyx keeps for the owner? Its own record says so, never what an item holds: an engine writes that."""
    return st.said_of(f"owners/{item['id']}") is not None


def owners(home, st, config, source, one):
    """Is this, which somebody wrote to the application's account, for its owner to answer? It waits for them, and no job is given it until they said that it may."""
    app, id, text = config["name"], state.action_id(config["name"], "heard", "item", [source, one["id"]]), one.get("text")
    found = st.item(id)
    if found is None:
        word = heavy(text) if isinstance(text, str) and account(config, source) else ""
        if not word:
            return False
        who = WRITER.match(text)
        content = {"title": f"{who[1][:60] if who else 'Somebody'} wrote to you: it is about “{word}”", "report": text}
        with st.whole():
            st.say(f"owners/{id}", source)
            st.add_item(id, app, next(name for name, job in config["jobs"].items() if source in job["reads"]), "item", content, ("P", "U"))
            st.set_item(id, run.WAITING, "it is for you: no job answers it, or is given it")
            run.record(home, app=app, job="", stage="sense", item=id, kind="item", result=run.WAITING, reason="what somebody wrote is for the owner")
        return True
    return found["status"] != run.DONE


def wrote(home, item, open_=None):
    """What somebody wrote that this item is about or answers, word for word; "" where there is none or it is not kept. `open_` is the record, where it is open already."""
    st = open_ or home.state()
    try:
        if kept(st, item):
            return str(item["content"].get("report", ""))
        name, shown = item["content"].get("reply_to"), (st.made_from(item["id"]) or ((), ()))[0]
        return next((text for text in shown if name and (found := run.POSTED.match(text)) and found[1] == name), "")
    finally:
        if open_ is None:
            st.db.close()


def whom(home, item, open_=None):
    """The name of whoever an item answers, or "" where it answers nobody or that isn't kept."""
    who = WRITER.match(wrote(home, item, open_)) if item["content"].get("reply_to") else None
    return who[1] if who else ""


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


def unheard(st, config):
    """What people wrote to its accounts that led to nothing: no answer, no report, and no word for the owner. [what a job was shown of it], the newest first, once every job that reads it has worked through it."""
    app, found, led = config["name"], {}, set()
    for run_, given, shown, at in st.given_since(app, time.time() - RECENT):
        sources = [one.partition("/")[0] for one in given]
        posts = [(source, match[1]) for source, text in zip(sources, shown) if account(config, source) and (match := run.POSTED.match(text))]
        if len(given) != len(shown) or not posts:
            continue
        made = [item for item in map(st.item, st.made_by(run_)) if item]
        if len(posts) == 1 and any(item["kind"] == "item" for item in made):   # of several it can't be told which one a report is of
            led.add(posts[0])
        led.update((source, item["content"].get("reply_to")) for item in made for source, _ in posts if item["kind"] == account(config, source))
        for source, id, text in zip(sources, given, shown):
            if account(config, source) and (match := run.POSTED.match(text)):
                found[source, match[1]] = (max(at, found.get((source, match[1]), (0,))[0]), id, text)
    readers = lambda source: [name for name, job in config["jobs"].items() if job["enabled"] and source in job["reads"]]
    return [text for (source, post), (_, id, text) in sorted(found.items(), key=lambda one: one[1][0], reverse=True)
            if (source, post) not in led and not any(st.unseen(app, job, [id]) for job in readers(source))]


def brought(application, st, pull):
    """The commit that brought this merged change to the main branch, or "" where it can't be told. It is read with git alone: the first one on the main branch to which the change would add nothing."""
    about, commit = f"brought/{pull['id']}", pull["content"].get("commit")
    if (known := st.said_of(about)) or not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        return known or ""
    ask = lambda *args: subprocess.run(["git", "-C", str(application.path), *args], capture_output=True, text=True, timeout=120)
    found = commit if ask("merge-base", "--is-ancestor", commit, application.ref).returncode == 0 else ""   # merged as it is
    if not found and (base := ask("merge-base", commit, application.ref)).returncode == 0:
        for one in ask("rev-list", "--first-parent", "--reverse", f"{base.stdout.strip()}..{application.ref}").stdout.split()[:LOOKS]:   # squashed
            made, tree = ask("merge-tree", "--write-tree", one, commit), ask("rev-parse", f"{one}^{{tree}}")
            if made.returncode == 0 and tree.returncode == 0 and made.stdout.split()[:1] == tree.stdout.split():
                found = one
                break
    if found:
        with state.keeping(st) as record:
            record.say(about, found)
    return found


def holds(application, live, commits):
    """Is each of these commits in what is live?"""
    return bool(commits) and all(subprocess.run(["git", "-C", str(application.path), "merge-base", "--is-ancestor", one, live], capture_output=True, timeout=120).returncode == 0 for one in commits)


def fixes(application, st, every, tasks, item):
    """The commits that mended what a report tells of: one for each task that came of it. [] while one is still to come, was turned down, or can't be found in the main branch. One in whose place another stands is passed over for that one."""
    mine = [one for one in tasks.get(f"{item['job']}/{item['id']}", ()) if one["status"] != run.REPLACED]
    found = [brought(application, st, every[one["id"]]) if one["id"] in every else "" for one in mine]
    return found if all(found) else []


def gone(home, st, application, id):
    """Why a word that something is mended can't be sent now, or "": what mended it is to be live at this moment, as it was when the word was drafted."""
    commits = st.said_of(f"mended/{id}")
    if commits is None:
        return ""
    there = deploy.live(deploy.history(home, st, application.config["name"]))
    if there is None or there["came"] != deploy.LIVE:
        return "it says that something is mended, and whether that is live now can't be told"
    return "" if holds(application, there["commit"], commits.split()) else "it says that something is mended, and what is live now does not hold that"


def standing(st, app, job):
    """What a job is shown beside what somebody wrote: the titles of its reports, so that five people with one trouble make one report; [] where there is none. One that is over is not among them: who tells of it again has it again."""
    titles = list(dict.fromkeys(one["content"]["title"][:200] for one in reversed(st.items(app=app)) if one["job"] == job and one["kind"] == "item" and not kept(st, one) and (one["status"] != run.DONE or st.stands_for(one["id"])) and isinstance(one["content"].get("title"), str)))[:KNOWN]
    return [{"id": "earlier", "text": "The titles of the reports there are. Where what you are given tells of the same thing, use that title exactly as it is. These make no report by themselves.\n" + "\n".join(titles)}] if titles else []


def look(home, app):
    """Draft a word to each person whose report went live with what is live now. Returns a line for each, [] where there is none."""
    application = run.applications(home).get(app)
    if application is None or application.config is None or run.stopped(home, app) is not None:
        return []
    config, st, told, due = application.config, home.state(), [], []
    try:
        kept_ = deploy.history(home, st, app)
        there = deploy.live(kept_)
        if there is None or there["came"] != deploy.LIVE or there.get("back") or st.said_of(f"heard/{app}") == there["commit"]:   # one that was live before mends nothing
            return []
        found, tasks, commits = reports(st, config), {}, {}
        if found:   # everything is read before anything is held: git takes its time
            for one in st.items(app=app):
                if one["kind"] == "item":
                    for source in {given[0].partition("#")[0] for made, _ in st.runs_of(one["id"]) if len(given := st.noted(made, "given") or []) == 1}:
                        tasks.setdefault(source, []).append(one)
            merges = {one["content"].get("for"): one for one in st.items(run.DONE, app=app) if one["kind"] == "pull-request"}
        for item, output, post, shown, at in found:
            if item["id"] not in commits:
                brought_ = fixes(application, st, merges, tasks, item)
                first = min((one["at"] for one in kept_ if one["came"] == deploy.LIVE and holds(application, one["commit"], brought_)), default=None) if holds(application, there["commit"], brought_) else None
                commits[item["id"]] = (brought_, first)
            brought_, first = commits[item["id"]]
            if first is not None and at < first:   # who writes of it once it is live still has the trouble
                due.append((item, output, post, shown, brought_))
        with state.keeping(st) as record:
            for item, (_, first) in commits.items():
                if first is not None:
                    record.let_go(item)   # it is over: the same trouble told again is a report of its own
            for item, output, post, shown, brought_ in due:
                who = WRITER.match(shown)
                told_of = [f"thanked/{app}/{output}/{post}", *([f"thanked/{app}/{output}/{item['id']}/{who[1].casefold()}"] if who and who[1] != UNNAMED else [])]   # one word to one person, however many posts they wrote of it
                if len(told) == TOLD:
                    break
                if any(st.said_of(one) is not None for one in told_of):
                    continue
                job = next((name for name, one in config["jobs"].items() if one["enabled"] and output in one["makes"] and one["mode"] not in ("shadow", "draft")), "")
                if not job:
                    continue
                content = {"text": GIVEN if item["content"].get("kind") == "wish" else THANKS, "reply_to": post}
                id = state.action_id(app, job, output, content)
                step = state.action_id(app, job, "run", [f"mended/{post}"])
                with record.whole():
                    for one in told_of:
                        record.say(one, item["id"])
                    record.say(f"mended/{id}", " ".join(brought_))   # asked again before it is sent, and why it counts for no job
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
