# SPDX-License-Identifier: AGPL-3.0-only
"""One occasion told at each of an application's accounts at once, such as the day it goes out. See docs/DESIGN.md, section 15.

    campaign.plan(home, app, about, starts, who)   # the owner says what it is about and when: one post is written for each account
    campaign.found(home, st, app)                  # each that stands, with its posts and the time of each
    campaign.held(home, st, config, item)          # why a post with a time does not go out now, or ""

The words are the marketing job's, as for any other asking, and each post has its own yes. Nyx keeps the time, and holds the posts
back while the application is down, or once its owner took one of them back."""
import datetime
import json
import time

import nyx
import run
import service
import state

ABOUT = 1000             # characters of what it is about
FURTHEST = 30            # days ahead: a yes for a time reaches no further than service.LATEST
LATE = 6 * 3600          # seconds after its time that a post held back is still sent; later its owner is asked anew
SPACE = 4 * 3600         # seconds between two posts of one campaign at one account
SHOWN = 3                # as many as the page tells of


def accounts(config):
    """Where the marketing job's posts go: {output: its table}."""
    makes = config["jobs"].get("marketing", {}).get("makes", [])
    return {name: config["outputs"][name] for name in makes if name in config.get("outputs", {})}


def asking(about, outputs):
    """What the marketing job is asked, in Nyx's fixed words around the owner's own."""
    listed = "\n".join(f"- `{name}`, at {table['location']}" + (f": at most {most} characters, with the line under it" if (most := service.WORDS_ALONE.get(table["connector"])) else "") for name, table in outputs.items())
    return (f"{about}\n\nThis is one occasion, told at each account at the same time. Make exactly one post for each of these kinds, {len(outputs)} in all, each in words that fit the people there and not the same text twice:\n{listed}\n"
            "Where a picture is offered that shows it, give it to each post that can have one. Name no time in the words: the owner chooses it.")


def plan(home, app, about, starts, who):
    """Ask for the posts of one occasion. `starts` is the time they are for, in seconds. Returns service.answer's."""
    about, application = " ".join(about.split()), run.applications(home).get(app)
    outputs = accounts(application.config) if application is not None and application.config is not None else {}
    if not outputs:
        return service.answer(run.REFUSED, "no account is connected that posts are written for")
    if not about or len(about) > ABOUT:
        return service.answer(run.REFUSED, f"say what it is about, in {ABOUT} characters at most")
    if starts is None or not time.time() < starts < time.time() + FURTHEST * 86400:
        return service.answer(run.REFUSED, f"its time is ahead of now, by {FURTHEST} days at most")
    return service.ask(home, app, "marketing", asking(about, outputs), who,
                       also=lambda st, id: st.say(f"campaign/{app}/{id}", json.dumps({"about": about, "starts": starts, "outputs": list(outputs), "at": time.time()})))


def kept(st, app):
    """What was kept of each, the newest first: {"id", "about", "starts", "outputs", "at"}."""
    head = f"campaign/{app}/"
    return sorted(({"id": about.removeprefix(head), **json.loads(what)} for about, what in st.said_under(head)), key=lambda one: -one["at"])


def run_for(app, one):
    """The name of the run that writes the posts of one occasion."""
    return state.action_id(app, "marketing", "run", [f"owner/{one['id']}"])


def posts(st, app, one):
    """The ids of the posts that were written for it."""
    return st.made_by(run_for(app, one))


def timed(st, app, one):
    """Its posts in the order of their accounts, each with its time: [(the item, the time)]. A second one at an account comes SPACE after the first."""
    times, listed = {}, []
    for item in sorted((item for item in map(st.item, posts(st, app, one)) if item and item["kind"] in one["outputs"]), key=lambda item: one["outputs"].index(item["kind"])):
        number = times[item["kind"]] = times.get(item["kind"], -1) + 1
        listed.append((item, one["starts"] + number * SPACE))
    return listed


def writes(st, app, run):
    """Does this run write the posts of an occasion? Each of them then waits for its own yes, also at an account that posts by itself."""
    return any(run == run_for(app, one) for one in kept(st, app))


def due(st, config, item):
    """The time a post goes out at where its yes names none: that of its occasion, while it is ahead; 0 for any other, and for one a person posts by hand."""
    if config.get("outputs", {}).get(item["kind"], {}).get("connector") in (None, nyx.BY_HAND):
        return 0
    return next((at for one in kept(st, config["name"]) for each, at in timed(st, config["name"], one) if each["id"] == item["id"] and at > time.time()), 0)


def found(home, st, app):
    """Each that stands, the newest first, with its posts: {"id", "about", "starts", "posts": [(the item, its time)], "missing": the accounts nothing was written for}."""
    told = []
    for one in [one for one in kept(st, app) if one["at"] > time.time() - 2 * FURTHEST * 86400][:SHOWN]:
        listed = timed(st, app, one)
        told.append({**one, "posts": listed, "missing": [name for name in one["outputs"] if name not in {item["kind"] for item, _ in listed}] if listed else []})
    return told


def held(home, st, config, item):
    """Why a post that was approved for a time, and whose time has come, is not sent now: ("wait", the reason) for one that goes out by itself later,
    ("ask", the reason) for one its owner is asked about anew, ("", "") for one that may go."""
    app, when = config["name"], st.not_before(item["id"], run.agreed(config, item))
    if not when:
        return "", ""
    mine = None
    for one in kept(st, app):
        others = posts(st, app, one)
        mine = one if item["id"] in others else mine
        if item["id"] in others and (back := [other for other in map(st.item, others) if other and other["id"] != item["id"] and float(st.said_of(f"back/{other['id']}") or 0) > yes_at(st, item["id"])]):
            return "ask", f"another post of the same occasion, at {back[0]['kind']}, was taken back after you approved this one"
    if mine is None and (config.get("outputs", {}).get(item["kind"], {}).get("connector") not in (*nyx.AUTO_CONNECTORS, "tiktok") or item["content"].get("reply_to")):
        return "", ""   # a letter, or an answer to somebody
    late = mine is not None and time.time() - when > LATE   # an occasion is over; any other post is as good the day after
    if run.fallen(st, config, run.own_addresses(home.host(), app)) is True:
        return ("ask", "the application was down at its time") if late else ("wait", "the application is down: it is sent once it answers again")
    return ("ask", f"its time, {datetime.datetime.fromtimestamp(when):%Y-%m-%d %H:%M}, is long past") if late else ("", "")


def yes_at(st, id):
    """When a person first said yes to it, of the yeses that count now."""
    return st.yeses().get(id, 0)
