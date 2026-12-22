# SPDX-License-Identifier: AGPL-3.0-only
"""The service: the one set of functions behind every interface. See docs/DESIGN.md, section 6.

Queries only read. Commands check the stop, pass the guard and write the ledger before they answer, and
each takes exactly one item. Who is calling comes from the interface, which passes `who`; an interface
never lets its user type that name.

A command answers {"result": done | waiting | held | refused | unknown, "reason": ...}.
"""
import json

import guard
import ledger
import nyx
import run
import state

OPEN = (run.WAITING, run.HELD)


def owner(home):
    """The account of the person who runs this computer, from host.toml; None when it isn't named."""
    host = home.host()
    return host["owner"] if host else None


def rank(item, config):
    """Where an item stands in the inbox, lowest first. Fixed here, from the item's kind alone, so nothing an engine
    or a stranger wrote can move it up. 4 effects, which reach customers or the public · 5 proposals · 6 everything else."""
    if config and item["kind"] in config.get("outputs", {}):
        return 4
    return 5 if item["kind"] in nyx.PROPOSALS else 6


def shown(item):
    """An item as the interfaces show it, with the fingerprint a yes must carry."""
    return {**item, "fingerprint": state.digest(item["content"])}


# Queries

def status(home):
    st, apps = home.state(), run.applications(home)
    counts = {name: len(st.items(name)) for name in (run.WAITING, run.HELD, run.DRAFT, run.DONE, run.REFUSED, run.REJECTED, run.UNKNOWN)}
    st.db.close()
    return {"stop": guard.stop_reason(None, home.stop_file), "ledger": ledger.verify(home.ledger), "owner": owner(home), "items": counts,
            "applications": {name: {"usable": config is not None, "problems": wrong,
                                    "jobs": {job: values["mode"] for job, values in config["jobs"].items() if values["enabled"]} if config else {}}
                             for name, (path, ref, config, wrong) in apps.items()}}


def inbox(home):
    """Everything that waits, the most important first and the oldest first within one rank."""
    st, apps = home.state(), run.applications(home)
    items = [shown(item) | {"rank": rank(item, settings(apps, item["app"]))} for item in st.items(*OPEN)]
    st.db.close()
    return sorted(items, key=lambda item: (item["rank"], item["made"]))


def drafts(home):
    """What jobs made that their mode only lets them show: nothing happens with these."""
    st = home.state()
    items = [shown(item) for item in st.items(run.DRAFT)]
    st.db.close()
    return items


def settings(apps, name):
    return apps[name][2] if name in apps else None


def item(home, id):
    st = home.state()
    found = st.find_item(id)
    st.db.close()
    return shown(found) if found else None


def timeline(home, id):
    """The ledger's lines about one item, in order: how Nyx got here."""
    return [line for line in log(home, limit=None) if line.get("item") == id]


def log(home, refused=False, limit=50):
    try:
        lines = [json.loads(line) for line in home.ledger.read_text(encoding="utf-8").splitlines()]
    except FileNotFoundError:
        lines = []
    lines = [line for line in lines if not refused or line.get("result") == run.REFUSED]
    return lines if limit is None else lines[-limit:]


# Commands

def answer(result, reason): return {"result": result, "reason": reason}


def approve(home, id, fingerprint, who):
    """Record one person's yes to one item's exact content, then let the guard decide what happens."""
    with state.lock(home.data):
        st = home.state()
        try:
            found = st.find_item(id)
            if found is None:
                return answer(run.REFUSED, f"no single item begins with {id!r}")
            if found["status"] not in OPEN:
                return answer(run.REFUSED, f"the item is {found['status']}, and no longer waits")
            if fingerprint != state.digest(found["content"]):
                return answer(run.REFUSED, "the content is not the one you were shown; look at the item again")
            config = settings(run.applications(home), found["app"])
            if config is None:
                return answer(run.REFUSED, f"the settings of {found['app']} are not usable")
            if not who or who not in config["authority"]["people"]:
                return answer(run.REFUSED, f"{who!r} is not among the people {found['app']} names")
            st.approve(found["id"], found["content"], who)
            run.record(home, app=found["app"], job=found["job"], stage="yes", item=found["id"], kind=found["kind"], by=who, content=fingerprint)
            return answer(*run.carry(home, st, config, found))
        finally:
            st.db.close()


def reject(home, id, who):
    with state.lock(home.data):
        st = home.state()
        try:
            found = st.find_item(id)
            if found is None or found["status"] not in OPEN:
                return answer(run.REFUSED, f"no waiting item begins with {id!r}")
            config = settings(run.applications(home), found["app"])
            if config is None or not who or who not in config["authority"]["people"]:
                return answer(run.REFUSED, f"{who!r} is not among the people {found['app']} names")
            st.set_item(found["id"], run.REJECTED, f"rejected by {who}")
            run.record(home, app=found["app"], job=found["job"], stage="no", item=found["id"], kind=found["kind"], by=who or "")
            return answer(run.REJECTED, "nothing happens")
        finally:
            st.db.close()


def stop(home, who):
    """Halt everything on this computer. Every job checks the file before it acts."""
    home.config.mkdir(parents=True, exist_ok=True)
    home.stop_file.touch()
    run.record(home, stage="stop", result="stopped", by=who or "")
    return answer("stopped", f"{home.stop_file} written")


def resume(home, who):
    """Lift the stop. Accepted from the terminal only: no page and no job can call this."""
    home.stop_file.unlink(missing_ok=True)
    run.record(home, stage="stop", result="running", by=who or "")
    return answer("running", f"{home.stop_file} removed; held items are tried again at the next cycle")
