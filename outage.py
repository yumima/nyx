# SPDX-License-Identifier: AGPL-3.0-only
"""What is live is down: the cause is looked for without waiting for its owner. See docs/DESIGN.md, section 5.

    outage.look(home, "shop")      # the loop's: asks the planner about an outage, once

The monitor sees that an address does not answer. Where Nyx put the application there itself, and it has a chief, the planner is asked
for what mends it, once for each outage and A_WEEK times in a week at most: an address that comes and goes is no reason to build for ever.
What it is told is Nyx's own: since when, what the address answered, and what was changed between the version that is live and the one
before. What is made of it goes the way of any change. It goes live on its owner's press alone, and so does the way back to an earlier version.
"""
import contextlib
import datetime
import json
import time
import urllib.parse

import decide
import deploy
import nyx
import run
import service
import state

PATIENCE = 600     # seconds an address is down before anybody is asked: a host that starts anew is back by then
A_WEEK = 3         # outages of one application that are looked into by themselves in seven days


def now(home, st, app):
    """The outage of what Nyx put live, or None: {"address", "since", "cause", "item", "live": the deployment that is there, "before": the one to go back to or None, "ask": what the planner was asked, "" for nothing, "outside": whether it looked and found nothing in the project that explains it}."""
    address = deploy.way(home.host(), app)[1]
    standing = address and st.standing(app, nyx.MONITOR, f"down/{address}")
    item = st.item(standing[0]) if standing else None
    if not item or item["status"] != run.WAITING:
        return None
    kept = deploy.history(home, st, app)
    there = deploy.live(kept)
    if there is None:
        return None
    before = next((one for one in kept if one["came"] == deploy.LIVE and one["commit"] != there["commit"]), None)
    return {"address": address, "since": datetime.datetime.fromisoformat(item["content"]["since"]).timestamp(), "cause": item["content"]["cause"], "item": item["id"], "live": there, "before": before,
            "ask": (asked := st.said_of(f"mends/{item['id']}") or ""), "outside": bool(asked) and came_to_nothing(st, app, asked)}


def came_to_nothing(st, app, asked):
    """Did the planner take up what it was asked, and make nothing of it?"""
    job, input = next((one["job"] for one in st.asks(app=app) if one["id"] == asked), ""), f"owner/{asked}"
    return bool(job) and not st.unseen(app, job, [input]) and not st.made_by(state.action_id(app, job, "run", [input]))


def words(application, found):
    """What the planner is told: facts of Nyx's own, and the titles of the commits that went live last."""
    changed = ""
    if found["before"]:
        with contextlib.suppress(run.subprocess.SubprocessError, OSError):
            changed = run.git(application.path, "log", "--format=%h %s", "--max-count=20", f"{found['before']['commit']}..{found['live']['commit']}")
    host = urllib.parse.urlsplit(found["address"]).hostname
    return (f"Mend the outage of {host}\n\nThe application is live at {found['address']} and has not answered as it should since {datetime.datetime.fromtimestamp(found['since']):%Y-%m-%d %H:%M}: {found['cause']}. Commit {found['live']['commit'][:12]} is live there"
            + (f"; the one that was live before it is {found['before']['commit'][:12]}" if found["before"] else "") + ".\n"
            + (f"\nWhat changed between the two:\n{changed}\n" if changed else "")
            + "\nFind out from the project's files whether its own code or settings can cause this. If so, plan the smallest change that mends it, with a test that fails without it. "
              "If nothing in the project explains it, make no task: the cause is then outside, such as the host or its address, and the owner looks there.")


def look(home, app):
    """Have what mends an outage planned, once. Returns a line for what was asked, [] where nothing was."""
    if not decide.chief_of(home.host(), app) or run.stopped(home, app) is not None:
        return []
    application = run.applications(home).get(app)
    if application is None or application.config is None:
        return []
    planner = next((name for name, job in application.config["jobs"].items() if job["enabled"] and "owner" in job["reads"] and "item" in job["makes"]), None)
    st = home.state()
    try:
        found = now(home, st, app)
        if planner is None or not found or found["ask"] or time.time() - found["since"] < PATIENCE:
            return []
        lately = [at for at in json.loads(st.said_of(f"outages/{app}") or "[]") if at > time.time() - 7 * 86400]
        if len(lately) >= A_WEEK:
            return []
        id = state.digest([app, "outage", found["item"]])[:16]
        with state.keeping(st) as record, record.whole():
            record.ask(id, app, planner, words(application, found)[:service.ASKED], nyx.CHIEF)
            record.say(f"mends/{found['item']}", id)
            record.say(f"mended by/{id}", found["address"])
            record.say(f"outages/{app}", json.dumps([*lately, time.time()]))
            run.record(home, app=app, stage="outage", item=found["item"], result="asked", by=nyx.CHIEF)
        return [f"{app} is down at its address: {planner} is asked for what mends it"]
    finally:
        st.db.close()
