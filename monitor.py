# SPDX-License-Identifier: AGPL-3.0-only
"""The monitor: Nyx asks each address in an application's [monitor] urls whether it answers, and keeps one item for each
that is down. See docs/DESIGN.md, section 11.

    monitor.watch(home)          # one round, now: [(application, address, "up" | "down" | "unknown", why)]
    monitor.beside(home, say)    # a round every five minutes, for as long as this program runs

It starts no engine, uses no key to ask and changes nothing of what it asks. Where [monitor] alarm names an output, an
address that is down makes a letter to the owner, and so does its answering again: the guard decides on both. An address
is down after two failed tries a minute apart. When no address of any application answers at all, the fault may be here,
and that is unknown.
"""
import datetime
import http.client
import ipaddress
import socket
import ssl
import threading
import time
import urllib.parse

import nyx
import run
import state

EVERY = 300            # seconds between two rounds
SIGNED = "Nyx sent this by itself, from your computer."
LAST = "This is the last such letter today; the inbox tells the rest."
APART = 60             # seconds between the two tries of one round
SECONDS = 10           # how long an address has to answer
HOPS = 5               # redirects within one host that are followed
ENDING = 14 * 86400    # a certificate that ends sooner than this is an item
GONE = (404, 410)      # answers that say the page is not there; so does any from 500 on
SILENT = "no answer in 10 seconds"
SHARE = 3              # or sooner than this part of its life, where that is less: some live for days and are renewed in time
ANSWERED, SHUT, DROPPED, UNTRUSTED = "answered ", "it refused the connection", "it dropped the connection", "its certificate is not valid"   # how a cause begins that came from the address itself: it was reached, so the network works
OFFLINE = "no address of any application answered at all: the fault may be this computer's network"


def trusted():
    """The certificates an address is held to: this computer's own list."""
    return ssl.create_default_context()


def cause(error):
    """Why an address could not be asked, in a few words of Nyx's own."""
    if isinstance(error, ssl.SSLCertVerificationError):
        return f"{UNTRUSTED}: {error.verify_message.removesuffix('.')}"
    if isinstance(error, socket.gaierror):
        return "its name is not found"
    if isinstance(error, TimeoutError):
        return SILENT
    if isinstance(error, ConnectionRefusedError):
        return SHUT
    if isinstance(error, (ConnectionError, ssl.SSLError, http.client.HTTPException)):   # someone took the call, and said nothing that can be used
        return DROPPED
    return f"it could not be asked: {type(error).__name__}"


def within(address, to, host):
    """Where a redirect leads, when that is an address on the same host that can be asked; "" for any other."""
    try:
        onward = urllib.parse.urljoin(address, urllib.parse.quote(to.encode("latin-1", "replace"), safe="%/:=&?~#+!$,;'@()*[]"))   # some write a space or a letter as it is, and a browser follows that too
        return onward if nyx.askable_address(onward) and urllib.parse.urlsplit(onward).hostname == host else ""
    except ValueError:
        return ""


def near(address):
    """Is this address on this computer or its own network? That one answers says nothing of the way out."""
    host = urllib.parse.urlsplit(address).hostname
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        return "." not in host or host.endswith((".local", ".localhost", ".lan", ".internal", ".home.arpa"))


def unproven(answers):
    """The addresses that failed while nothing shows that they could be reached at all: no other answered in any way.
    One far away is shown to be in reach only by another that is far away."""
    reached = {address for address, (why, ends) in answers.items() if not why or why.startswith((ANSWERED, SHUT, DROPPED, UNTRUSTED))}
    return {address for address in answers if address not in reached and not any(near(address) or not near(other) for other in reached)}


def ask(address):
    """Ask one address once: (why it is not up, or "" when it is; when its certificate ends and how long it lives, in seconds, or None). A
    redirect is followed within its own host only: one to another host is itself the answer."""
    ends = None
    try:
        first = urllib.parse.urlsplit(address).hostname
        for hop in range(HOPS + 1):
            parts = urllib.parse.urlsplit(address)
            secure = parts.scheme == "https"
            port = parts.port or (443 if secure else 80)   # always named: http.client reads the end of a bare IPv6 address as its port
            link = (http.client.HTTPSConnection(parts.hostname, port, timeout=SECONDS, context=trusted()) if secure
                    else http.client.HTTPConnection(parts.hostname, port, timeout=SECONDS))
            try:
                link.connect()
                if hop == 0 and secure:
                    held = link.sock.getpeercert()
                    ends = ssl.cert_time_to_seconds(held["notAfter"]), ssl.cert_time_to_seconds(held["notAfter"]) - ssl.cert_time_to_seconds(held["notBefore"])
                link.request("GET", (parts.path or "/") + (f"?{parts.query}" if parts.query else ""), headers={"User-Agent": "nyx-monitor", "Accept": "*/*", "Connection": "close"})
                answer = link.getresponse()
                status, to = answer.status, answer.getheader("Location")
                answer.close()   # what the page says is not read
            finally:
                link.close()
            onward = within(address, to, first) if to and status in (301, 302, 303, 307, 308) else ""
            if not onward:
                break
            address = onward
        else:   # it goes on and on, and no browser would show it
            return f"{ANSWERED}with more than {HOPS} redirects", ends
        return (f"{ANSWERED}{status}" if status >= 500 or status in GONE else ""), ends
    except Exception as error:
        return cause(error), ends


def tries(addresses):
    """Ask each address once, all at the same time: {address: what `ask` answered}. One that has not answered when the
    time is up is silent: the lookup of a name obeys no timeout of a connection's."""
    found = {}
    def one(address):
        found[address] = ask(address)
    threads = [threading.Thread(target=one, args=(address,), daemon=True) for address in addresses]
    until = time.monotonic() + SECONDS + 1
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(max(0, until - time.monotonic()))
    return {address: found.get(address, (SILENT, None)) for address in addresses}


def watch(home, due_only=False, now=None, sleep=None):
    """One round: ask every address of every usable application that is not stopped, again a minute later when any
    failed, and keep what was found. Returns [(application, address, "up" | "down" | "unknown", why)]. With due_only,
    nothing is asked within five minutes of the last round. No lock is held while an address is asked."""
    now = time.time() if now is None else now
    everything = run.applications(home)
    apps = {name: one.config for name, one in everything.items() if one.config is not None}
    running = lambda: [(name, address) for name, config in apps.items() if run.stopped(home, name) is None for address in dict.fromkeys(config["monitor"]["urls"])]
    listed = running()
    if not listed and not (home.data / "state.db").is_file():   # nothing to ask and nothing kept: nothing is made
        return []
    st = home.state()
    try:
        known = all(one.config is not None for one in everything.values())   # one whose settings can't be read now may be the one an item is of
        gone = [item for item in st.items(run.WAITING) if item["job"] == nyx.MONITOR and "address" in item["content"]
                and (item["content"]["address"] not in apps[item["app"]]["monitor"]["urls"] if item["app"] in apps else known)]
        left = [name for name in st.failing_apps() if name not in apps and known]   # no application here now: what failed of its sources is never read again
        broken = [item["app"] for item in st.items(run.WAITING) if item["job"] == nyx.MONITOR and item["content"].get("what") == "cycle" and item["app"] not in apps and known]
        urls = lambda name: apps[name]["monitor"]["urls"] if name in apps else ()
        late = [name for name in {item["app"] for item in st.items("new", run.HELD)} if (name in apps or known) and unsent(st, name, urls(name))]
        if gone or left or broken or late:
            with state.lock(home.data, patient=True):
                for name in left:
                    for source in st.failing_of(name):
                        run.settled(home, st, name, f"source/{source}", "its application is no longer listed", now)
                        st.source_read(name, source)
                for name in broken:
                    run.settled(home, st, name, "cycle", "its application is no longer listed", now)
                for item in gone:
                    run.settled(home, st, item["app"], f"{item['content']['what']}/{item['content']['address']}", "its address is no longer in [monitor] urls", now)
                for name in late:
                    withdraw(home, st, name, urls(name), "its address is no longer in [monitor] urls" if name in apps else "its application is no longer listed")
        if not listed or due_only and 0 <= now - float(st.said_of("monitor") or 0) < EVERY:   # a last round that lies ahead was kept before the clock was set back
            return []
        addresses = list(dict.fromkeys(address for name, address in listed))   # one that two applications list is asked once
        waves = [(now, tries(addresses))]
        if any(why for why, ends in waves[0][1].values()):
            (sleep or time.sleep)(APART)
            still = running()   # a stop may have come meanwhile; what was added meanwhile is asked in the next round
            listed = [pair for pair in listed if pair in still]
            waves.append((now + APART, tries(list(dict.fromkeys(address for name, address in listed)))))   # all of them again: only so can it be told whether everything fails
        dark = [unproven(answers) for at, answers in waves]
        with state.lock(home.data, patient=True):
            st.say("monitor", repr(now))
            st.forget_tries(now - run.KEEP_DAYS * 86400)
            return [(name, address, *kept(home, st, everything[name], address, waves, dark, now)) for name, address in listed]
    finally:
        st.db.close()


def unsent(st, app, urls):
    """The letters of an application that are held or were never taken to the guard, and whose address is not in `urls`. The
    address is told from the letter itself, whose words are Nyx's own: the outage it is of may be closed, or forgotten."""
    return [item for item in st.items("new", run.HELD, app=app)
            if item["job"] == nyx.MONITOR and item["kind"] != "item" and item["content"]["subject"].split(" ")[0] not in urls]


def closed(home, st, item, why):
    """Close a letter that is still new or held and is not to go out any more. Returns its state. One whose sending was
    started is never said to be unsent, and is in the ledger like any that went out."""
    id, did = item["id"], st.result(item["id"])
    if did is not None:   # Nyx ended between sending it and noting that
        status, reason, ref = run.DONE, "carried out", did["ref"]
    elif st.started(id) is not None:
        status, reason, ref = run.UNKNOWN, f"{why}, and it can't be told whether this was sent before", None
    else:
        status, reason, ref = run.REFUSED, f"{why}, and this was never sent", None
    if status != run.REFUSED:   # noted before the item is closed, so that the line is not lost if Nyx ends between the two
        run.record(home, app=item["app"], job=nyx.MONITOR, stage="act", item=id, kind=item["kind"], result=status, ref=ref or "", **({} if ref else {"reason": reason}))
    st.set_item(id, status, reason, ref)
    return status


def withdraw(home, st, app, urls, why):
    """Close each letter of an application whose address is not in `urls`, so that none goes out later about an address
    Nyx no longer asks. The caller holds the one lock."""
    for item in unsent(st, app, urls):
        closed(home, st, item, why)


def letters_of(app, output, outage):
    """The ids of the two letters of one outage: that the address is down, and that it answers again."""
    return [state.action_id(app, nyx.MONITOR, output, [outage, word]) for word in ("down", "back")]


def ended(st, config, text):
    """A letter's text with its end, which says so where it is the last that the day's limit lets out."""
    midnight = datetime.datetime.combine(datetime.date.today(), datetime.time()).timestamp()
    most = min(config["outputs"][config["monitor"]["alarm"]]["max_a_day"], nyx.ALARMS_A_DAY)
    return text.split("\n\n")[0] + (f"\n\n{LAST}" if st.alarms_since(midnight, config["name"]) + 1 >= most else "") + f"\n\n{SIGNED}"


def attend(home, st, application):
    """Before the letters that wait are tried again: close each that is no longer so, and bring the others up to date.
    Returns the ids of those that are not to be tried now. The caller has the right to work on this application."""
    config, wait = application.config, set()
    app, output = config["name"], config["monitor"].get("alarm")
    withdraw(home, st, app, config["monitor"]["urls"], "its address is no longer in [monitor] urls")
    host = home.host()
    to = None if host is None else host.get("applications", {}).get(app, {}).get("alarm_to")
    for item in [item for item in st.items("new", run.HELD, app=app) if item["job"] == nyx.MONITOR and item["kind"] != "item"]:
        address, down = item["content"]["subject"].split(" ")[0], item["content"]["subject"].endswith(" is down")
        standing = st.standing(app, nyx.MONITOR, f"down/{address}")
        if item["kind"] != output:
            closed(home, st, item, "[monitor] alarm names this output no longer")
        elif item["id"] not in letters_of(app, output, standing[0]) if standing else down:
            closed(home, st, item, "the address is down again" if standing and not down else "that outage is over")
        elif time.time() - float(st.said_of("monitor") or 0) > 3 * EVERY:   # Nyx was away: whether it is still so is looked at first
            wait.add(item["id"])
        elif st.started(item["id"]) is None:   # nothing of it went out: it goes to the address the owner names now
            content = {**item["content"], "to": to or item["content"]["to"], "text": ended(st, config, item["content"]["text"])}
            if content != item["content"]:
                st.renewed(item["id"], content)
    return wait


def alarm(home, st, application, outage, over=False):
    """Make the one letter to the owner that an address is down or, with `over`, that it answers again, and take it to the
    guard. `outage` is the monitor's item of that address. The words are fixed, and hold nothing that was read. The caller
    holds the one lock."""
    config = application.config
    app, output = config["name"], config["monitor"].get("alarm")
    if not output:
        return
    down, back = letters_of(app, output, outage["id"])   # one of each for an outage, however many rounds find it
    if over:
        told = st.item(down)
        if told is None or told["status"] == run.REFUSED:
            return
        if told["status"] in ("new", run.HELD) and closed(home, st, told, "the address answers again") == run.REFUSED:   # settled here: once the outage is closed no round comes back to it. One that was started may have gone out, and counts as told
            return
    host = home.host()
    to = "" if host is None else host.get("applications", {}).get(app, {}).get("alarm_to")   # "": the settings can't be read now, so the letter waits and is given its address by `attend`
    if to is None:
        return
    id, address, since = back if over else down, outage["content"]["address"], outage["content"]["since"]
    subject, text = (f"{address} answers again", f"{address} answers again. It was down since {since}.") if over else (f"{address} is down", f"{address} does not answer since {since}.")
    if st.add_item(id, app, nyx.MONITOR, output, {"to": to, "subject": subject, "text": ended(st, config, text)}, ()) or st.item(id)["status"] == "new":   # new still: Nyx ended before the guard was asked
        run.carry(home, st, application, st.item(id))


def kept(home, st, application, address, waves, dark, now):
    """Keep what one round found of one address: each try, a ledger line when it stands differently than before, its
    items and the letters to the owner. Returns (how it stands, why). The caller holds the one lock."""
    app = application.config["name"]
    went = [None if address in out else not answers[address][0] for (at, answers), out in zip(waves, dark)]
    for (at, answers), ok in zip(waves, went):
        st.tried(app, address, at, ok)
    stands = "up" if True in went else "down" if went == [False, False] else "unknown"
    why = {"up": "", "down": waves[-1][1][address][0], "unknown": OFFLINE}[stands]
    if st.news(f"monitor/{app}/{address}", f"{stands}/{why}", unsaid="up/"):
        run.record(home, app=app, job=nyx.MONITOR, stage="monitor", result=stands, ref=address, reason=why)
    minute = lambda at: f"{datetime.datetime.fromtimestamp(at):%Y-%m-%d %H:%M}"
    if stands == "down":
        id = run.raised(home, st, app, f"down/{address}", {"title": f"{address} is down", "what": "down", "address": address, "since": minute(now), "cause": why},
                        lambda content: f"{address} is down since {content['since']}: {why}", now)
        alarm(home, st, application, st.item(id))
    elif stands == "up":
        standing = st.standing(app, nyx.MONITOR, f"down/{address}")
        if standing:   # before the item is closed: ended between the two, the next round finds it standing and makes the letter, never a second one
            alarm(home, st, application, st.item(standing[0]), over=True)
        run.settled(home, st, app, f"down/{address}", "it answers again", now)
    ends = next((answers[address][1] for at, answers in reversed(waves) if answers[address][1] is not None), None)
    if ends is not None:
        ends, life = ends
        title, standing = f"the certificate of {address} ends on {minute(ends)}", st.standing(app, nyx.MONITOR, f"certificate/{address}")
        if standing and (st.item(standing[0]) or {"content": {}})["content"].get("ends") != minute(ends):   # another certificate than the one the item is of
            run.settled(home, st, app, f"certificate/{address}", f"its certificate now ends on {minute(ends)}", now)
        if ends - now < min(ENDING, life / SHARE):
            run.raised(home, st, app, f"certificate/{address}", {"title": title, "what": "certificate", "address": address, "ends": minute(ends)}, lambda content: title, now)
        else:
            run.settled(home, st, app, f"certificate/{address}", f"its certificate now ends on {minute(ends)}", now)
    return stands, why


def beside(home, say, every=60, watch=watch, sleep=time.sleep):
    """Look each minute whether a round is due, for as long as this program runs, beside the loop and not within it. A
    round that fails is said when that changes, not each minute."""
    def keep():
        was = ""
        while True:
            failed = ""
            try:
                watch(home, due_only=True)
            except Exception as error:   # the monitor outlives a round that fails
                failed = type(error).__name__
            if failed != was:
                say(f"monitor: this round failed: {failed}" if failed else "monitor: asking again")
            was = failed
            sleep(every)   # bound when this file is read: replacing time.sleep to end the loop does not reach this thread
    made = threading.Thread(target=keep, daemon=True)
    made.start()
    return made
