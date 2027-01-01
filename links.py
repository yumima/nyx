# SPDX-License-Identifier: AGPL-3.0-only
"""The accounts of one application, connected by its owner on Nyx's own page. See docs/DESIGN.md, section 15.

    links.rows(home, app)                          # each network the owner chose, and how the account there stands
    links.begin(home, app, network, given, who)    # connect it: at once, or a sign-in that is under way
    links.tried(home, app, output, who)            # ask the network who the key signs in as; nothing is sent
    links.off(home, app, output, who)              # the key is deleted here, and nothing is posted there any more
    links.choose(home, app, networks, who)         # which networks the page offers

What connects is connect.py, as in a terminal: a key is kept only once it signed in as the account that was named. What is typed here
as a key goes to the key store and nowhere else: it is in no record, in no address and on no page, but for an app's client ID, which is part of the address of a sign-in.
"""
import contextlib
import json
import re
import secrets
import threading
import time

import connect
import keys
import nyx
import opening
import renewal
import run
import service
import signin

FIELDS = {   # what is asked for on the page, each: its name, its words, whether it is a secret
    "x": (("address", "The account, such as https://x.com/name", False), ("client", "Client ID of your app", True), ("own", "Client secret; may stay empty where the app has none", True)),
    "tiktok": (("address", "The account, such as https://www.tiktok.com/@name", False), ("client", "Client key of your app", True), ("own", "Client secret of your app", True)),
    "facebook": (("address", "The Page's number", False), ("key", "Page access token", True)),
    "mastodon": (("address", "The account, such as https://mastodon.social/@name", False), ("key", "Access token", True)),
    "bluesky": (("address", "The account, such as @name.bsky.social", False), ("key", "App password", True)),
}
TITLES = {"facebook": "Facebook"}
NEEDS = {   # what is said on the page where a terminal's words do not fit
    "facebook": "You need a Page access token of your own app at https://developers.facebook.com/apps, for this Page, with pages_read_engagement, pages_read_user_content, pages_manage_posts and pages_manage_engagement. One made from a long-lived user token does not run out within hours",
    "mastodon": "You need an access token: on your server, under Preferences, Development, New application, with read:accounts, read:statuses, read:notifications, write:statuses and write:media",
    "bluesky": "You need an app password, from https://bsky.app/settings/app-passwords. Never type the account's own password here",
    "x": "You need an app of your own at https://console.x.com, with OAuth 2.0 set up for reading and writing, and with this callback address, exactly: {redirect}",
    "tiktok": "You need an app of your own at https://developers.tiktok.com, with Login Kit for desktop, the rights user.info.basic, user.info.profile, user.info.stats and video.list, and with this redirect address, exactly: {redirect}",
}
TERMS = {"tiktok": "Nyx reads the account's figures here and posts nothing. TikTok must approve your app and these rights first"}
OLD = 1200          # seconds after which a key that was being tried is tried by nobody
LONGEST = 4000      # characters of one thing typed
ORDER = (*nyx.NETWORKS_FIRST, "mastodon", "bluesky")
UNDER_WAY = {}      # (application, network) -> {"state": "busy" | "failed" | "left", "said", "page"}: of this start of Nyx alone
GUARD = threading.Lock()


def offered(home, app):
    """The networks the page offers for an application: those its owner chose, or Nyx's own six."""
    return list((home.host() or {}).get("applications", {}).get(app, {}).get("networks", nyx.NETWORKS_FIRST))


def network_of(table):
    """Which row an output belongs to: by its connector, or for one a person posts by hand, by where that is."""
    if table["connector"] != nyx.BY_HAND:
        return table["connector"]
    return next((name for name, row in connect.NETWORKS.items() if row["connector"] == nyx.BY_HAND and f'"{table["location"]}"' in row["tables"]), "")


def rows(home, app):
    """Each network that is offered or has an account already: {"network", "title", "needs", "terms", "by_hand", "fields", "offered", "accounts": [{"output", "place", "key", "said", "ok"}], "going"}."""
    application = run.applications(home).get(app)
    config, chosen = application.config if application is not None and application.config is not None else {}, offered(home, app)
    held, at = keys.held(home, app), {}
    signs = home.state()
    for kind in ("outputs", "sources"):   # one that is only read has no output
        for name, table in config.get(kind, {}).items():
            network = network_of(table)
            place = connect.place_of(service.state.account_of(table)) if "secret" in table else table["location"]
            if network in connect.NETWORKS and network != "mail" and not any((one["place"], one["key"]) == (place, table.get("secret", "")) for one in at.get(network, [])):
                secret = table.get("secret", "")
                lacks = "" if not secret else (renewal.lacks(home, app, table) if table["connector"] in renewal.SERVICES else "" if secret in held else "its key is not on this computer")
                if not lacks and secret and (last := signs.sign_in(app, {**table, "location": service.state.account_of(table)})) and not last[0]:   # the last time it was asked, the network did not take it
                    lacks = last[1]
                at.setdefault(network, []).append({"output": name, "kind": kind, "place": place, "key": secret, "held": secret in held, "ok": not lacks,
                                                   "said": lacks or ("connected" if secret else "you post there yourself" if kind == "outputs" else "read without a key")})
    signs.db.close()
    going = {name: dict(one) for (at_, name), one in list(UNDER_WAY.items()) if at_ == app and not (one["state"] != "busy" and at.get(name) and all(each["ok"] for each in at[name]))}   # one that was connected since, as in a terminal, did not fail
    return [{"network": name, "title": TITLES.get(name, row["title"].removesuffix(", by hand")), "needs": NEEDS.get(name, row["needs"][:1].upper() + row["needs"][1:]).replace("{redirect}", signin.redirect()), "terms": TERMS.get(name, row["terms"]), "by_hand": row["connector"] == nyx.BY_HAND, "fields": FIELDS.get(name, ()),
             "offered": name in chosen, "note": practises(home, app) if any(each["kind"] == "outputs" and each["ok"] and each["output"] in config["jobs"].get("marketing", {}).get("makes", ()) for each in at.get(name, [])) else "", "accounts": at.get(name, []), "going": going.get(name, {})}
            for name, row in sorted(connect.NETWORKS.items(), key=lambda one: ORDER.index(one[0]) if one[0] in ORDER else len(ORDER)) if name != "mail" and (name in chosen or name in at or name in going)]


def owned(home, who):
    return bool(who) and who == service.owner(home)


def choose(home, app, networks, who):
    """Keep which networks the page offers. One with an account is shown whatever is chosen."""
    if not owned(home, who):
        return service.answer(run.REFUSED, "only the owner of this computer chooses its networks")
    if app not in run.applications(home):
        return service.answer(run.REFUSED, f"no application named {app!r} is listed")
    networks = [name for name in connect.NETWORKS if name in networks and name != "mail"]
    try:
        connect.renewed(home, lambda text, host: connect.setting(text, host, app, "networks", networks))
    except (connect.Refused, service.state.Busy, OSError) as error:
        return service.answer(run.REFUSED, str(error) or type(error).__name__)
    return service.answer(run.DONE, "")


def clean(given):
    """What was typed, each on one line; None where one is too long or holds what no key does."""
    given = {name: str(value).strip() for name, value in given.items()}
    return given if all(len(value) <= LONGEST and value.isprintable() for value in given.values()) else None


def begin(home, app, network, given, who, go=lambda work: threading.Thread(target=work, daemon=True).start()):
    """Connect an account at a network, on the owner's press. What needs no key is done at once; the rest goes on beside, and `rows` tells how far it is. Returns service.answer's."""
    if not owned(home, who):
        return service.answer(run.REFUSED, "only the owner of this computer connects an account")
    row, application = connect.NETWORKS.get(network), run.applications(home).get(app)
    if row is None or network == "mail" or application is None or application.config is None:
        return service.answer(run.REFUSED, "there is no such network, or the project's settings can't be used now")
    if stop := run.stopped(home, app):
        return service.answer(run.REFUSED, f"paused: {stop}")
    def busy():
        """Which one is being connected now, or "": each changes the same settings, and a sign-in comes back to one port."""
        return next((f"{connect.NETWORKS[name]['title']} is being connected for {of} now: finish that first, or wait until it ends by itself, five minutes at most" for (of, name), one in list(UNDER_WAY.items()) if one["state"] == "busy"), "")
    if why := busy():
        return service.answer(run.REFUSED, why)
    if row["connector"] == nyx.BY_HAND:
        why = opening.handed(home, app, network, who)
        return service.answer(run.REFUSED, why) if why else service.answer(run.DONE, "; ".join(filter(None, ("posts are written for it, and you post them yourself", practises(home, app)))))
    given = clean(given)
    wanted = [name for name, _, _ in FIELDS[network] if name != "own"]
    if given is None or not all(given.get(name) for name in wanted):
        return service.answer(run.REFUSED, "something is missing, or is no key")
    address = f"https://graph.facebook.com/{given['address']}" if network == "facebook" and re.fullmatch("[0-9]+", given["address"]) else given["address"]
    try:
        at = connect.account_at(address)
    except connect.Refused:   # its words repeat what was typed, which may be a key in the wrong field
        return service.answer(run.REFUSED, "the first field is no account's address")
    if at[0] not in (None, network):
        return service.answer(run.REFUSED, f"that is an account at another network than {row['title']}")
    with GUARD:
        if why := busy():
            return service.answer(run.REFUSED, why)
        mine = UNDER_WAY[(app, network)] = {"state": "busy", "said": "Trying it", "page": "", "address": given["address"]}
    def work():
        try:
            left = connected(home, app, network, address, given, who, mine)
            with GUARD:
                if left:
                    mine.update(state="left", said=left, page="")
                else:
                    UNDER_WAY.pop((app, network), None)
            run.record(home, app=app, stage="connected", result="done", reason=network, by=who)
        except connect.Refused as error:
            mine.update(state="failed", said=str(error), page="")
        except Exception as error:   # said where the owner looks, and without its words: they could hold what was typed
            mine.update(state="failed", said=f"it ended on {type(error).__name__}", page="")
    try:
        go(work)
    except RuntimeError:
        mine.update(state="failed", said="this computer can't start the work now")
    return service.answer(run.DONE, "")


def connected(home, app, network, address, given, who, mine):
    """What `begin` does beside the page: "" once the account can be used, or what is left for its owner. Raises connect.Refused."""
    def say(line):
        if line.startswith(renewal.SERVICES.get(network, {}).get("authorize", "-")):   # the service's own page, by the one address Nyx knows: nothing else becomes a link
            mine.update(page=line, said="Allow it at the service. Nyx waits five minutes")
    def secret(question):
        return given.get("key", "") if network not in renewal.SERVICES else given.get("own", "") if question.startswith("client secret") else given.get("client", "")
    swept(home, app)
    asked = connect.account_at(address)
    if asked[0] is None and (really := connect.network_of(asked[1])) != network:
        raise connect.Refused(f"that server is no {connect.NETWORKS[network]['title']} server")
    if waits := opening.account_ready(run.applications(home)[app])[1]:
        found = run.applications(home)[app]
        raise connect.Refused(f"{waits} was connected and waits to be switched on, under Launch: do that first" if opening.keeps(home, app) else
                              f"{waits} was connected, and its settings wait for your merge: merge the branch {service.account_waiting(*found.settled, found.config.get('outputs', {}))} in the project's own repository first")
    config = run.applications(home)[app].config
    named = lambda table: tuple(part.lower() for part in connect.named_by(service.state.account_of(table)) or ())
    there = next((table for table in (*config.get("outputs", {}).values(), *config.get("sources", {}).values())
                  if table["connector"] == network and "secret" in table and named(table) == tuple(part.lower() for part in asked[1:])), None)
    if there is not None and network not in renewal.SERVICES:
        rekeyed(home, app, there, given["key"])
        return ""
    if network not in service.ACCOUNTS and there is None:   # its settings come first, as `nyx connect account` asks for them
        if why := opening.read_first(home, app, network, asked[2], who):
            raise connect.Refused(why)
        try:
            connect.account(home, app, address, say=say, secret=secret, ask=lambda question: "n")
        except Exception as error:   # a name that was mistyped does not stay in the settings
            if why := opening.read_first(home, app, network, asked[2], who, back=True):
                raise connect.Refused(f"{error if isinstance(error, connect.Refused) else type(error).__name__}; and what was added to the settings for it could not be taken out: {why}") from None
            raise
        return ""
    connect.account(home, app, address, say=say, secret=secret, ask=lambda question: "n")
    if there is not None or network not in service.ACCOUNTS:
        return ""
    application = run.applications(home)[app]
    if not opening.keeps(home, app):
        return f"its key is kept. Its settings are on a branch of the project's own repository: merge {service.account_waiting(*application.settled, application.config.get('outputs', {}))} there"
    result = opening.posting(home, app, who, first=False)
    return "" if result["result"] == run.DONE else f"its key is kept, and its jobs are not switched on: {result['reason']}"


def swept(home, app):
    """Drop what was being tried as a key when Nyx ended. One that is young may be tried in a terminal now, and a name the settings hold is a key like any other."""
    declared = run.applications(home)[app].config.get("secrets", {})
    for name in keys.held(home, app):
        if re.fullmatch(r".+-new-[0-9a-f]{16}", name) and name not in declared and (keys.kept_at(home, app, name) or time.time()) < time.time() - OLD:
            keys.drop(home, app, name)


def practises(home, app):
    """What is told of a marketing job that its owner keeps from posting, and that connecting leaves so; "" for any other."""
    application = run.applications(home).get(app)
    mode = (application.config if application is not None and application.config is not None else {"jobs": {}})["jobs"].get("marketing", {}).get("mode")
    return f"the marketing job stays in the mode you gave it, {mode}, and sends nothing" if mode in ("shadow", "draft") else ""


def rekeyed(home, app, table, value):
    """Another key for an account the settings name already; the earlier one stands until the new one signed in as the same account."""
    found, fresh = run.applications(home)[app], f"{table['secret']}-new-{secrets.token_hex(8)}"
    named = connect.named_by(service.state.account_of(table))
    try:
        keys.put(home, app, fresh, value)
        signed, _ = connect.signed_in(found.where(home), {**table, "location": service.state.account_of(table), "secret": fresh})
        if named is None or signed.lstrip("@").lower() != named[1].lower():
            raise connect.Refused(f"the key signs in as {signed}, not as the account it is for")
        keys.put(home, app, table["secret"], value)
    except (keys.Unavailable, OSError, ValueError) as error:
        raise connect.Refused(f"the key can't be kept on this computer: {type(error).__name__}") from None
    finally:
        with contextlib.suppress(keys.Unavailable, OSError, ValueError):
            keys.drop(home, app, fresh)
    connect.noted(home, app, [("key_changed", table["secret"]), ("signed_in", table, signed)])


def table_of(home, app, output, kind):
    application = run.applications(home).get(app)
    config = application.config if application is not None and application.config is not None else {}
    return application, config.get(kind, {}).get(output) if kind in ("outputs", "sources") else None   # an output and a source may have one name


def tried(home, app, output, who, kind="outputs"):
    """Ask the network who the key signs in as, and nothing else."""
    application, table = table_of(home, app, output, kind)
    if not owned(home, who) or table is None or "secret" not in table:
        return service.answer(run.REFUSED, "there is no such account")
    if stop := run.stopped(home, app):
        return service.answer(run.REFUSED, f"paused: {stop}")
    at = {**table, "location": service.state.account_of(table)}
    try:
        signed, note = connect.signed_in(application.where(home), at)
        named = connect.named_by(at["location"])
        if named and signed.lstrip("@").lower() != named[1].lower():
            raise connect.Refused(f"its key signs in as {signed}, which is another account")
    except connect.Refused as error:
        connect.noted(home, app, [("signed_in", at, "", str(error))])
        return service.answer(run.REFUSED, str(error))
    connect.noted(home, app, [("signed_in", table, signed)])
    return service.answer(run.DONE, f"It works: it signs in as {signed}" + (f" ({note})" if note else ""))


def off(home, app, output, who, kind="outputs"):
    """Disconnect an account: nothing goes out by itself any more, and its key is deleted on this computer. Its settings stay, so that connecting it again goes on where it was. One a person posts to is taken out of the settings."""
    application, table = table_of(home, app, output, kind)
    if not owned(home, who) or table is None:
        return service.answer(run.REFUSED, "there is no such account")
    if table["connector"] == nyx.BY_HAND:
        why = opening.unhanded(home, app, output, who)
        return service.answer(run.REFUSED, why) if why else service.answer(run.DONE, "nothing is written for it any more")
    if "secret" not in table:
        return service.answer(run.REFUSED, "it is read without a key, so there is none to delete")
    st = home.state()
    try:
        bounds = run.autopost(home, st, app)
    finally:
        st.db.close()
    for name, other in application.config.get("outputs", {}).items():
        lets = name in bounds and not bounds[name].get("off") or name not in bounds and other.get("alone") is True and name in opening.may_post(application)   # by bounds of its own, or by the older leave for all of its jobs
        if other.get("secret") == table["secret"] and lets:
            result = opening.by_itself(home, app, name, None, who)
            if result["result"] != run.DONE:
                return result
    try:
        with renewal.one(home, app, table["secret"]) if table["connector"] in renewal.SERVICES else contextlib.nullcontext():
            keys.drop(home, app, table["secret"], sure=True)
    except (renewal.Later, keys.Unavailable, OSError, ValueError) as error:
        return service.answer(run.REFUSED, f"its key could not be deleted: {error or type(error).__name__}")
    connect.noted(home, app, [("key_changed", table["secret"])])
    run.record(home, app=app, stage="disconnected", result="done", reason=output, by=who)
    return service.answer(run.DONE, "Disconnected: its key is deleted here. At the network itself you can also take back what you allowed")
