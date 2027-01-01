# SPDX-License-Identifier: AGPL-3.0-only
"""Keys that Nyx renews. See docs/DESIGN.md, section 8.

Some services give a sign-in in two parts: an access token that ends after an hour or a day, and a refresh token that is
handed in for the next pair, often once only. Such a sign-in is kept as one key, a record in JSON behind keys.RENEWED.
Nyx renews it here, outside the seal, and a connector is given the access token alone.

One program at a time renews a key. Before the refresh token is sent, the record is marked as unanswered, and the new one
is kept before the new access token is used: whatever cuts this short, a token that may be spent is never sent twice,
and the owner is asked to sign in again.
"""
import base64
import contextlib
import fcntl
import http.client
import json
import ssl
import time
import urllib.parse

import keys
import state

# The services whose sign-in Nyx renews, by their connector's name. These addresses are fixed here, and no application's
# settings can name one. Each has: title; api, the one host the access token may go to; token, the host and the path that
# are the one place a renewal may go; client, the form field of the client id: 'client_id' or 'client_key'; and
# secret_in, where the client's secret goes: 'basic' or 'body'.
# Signing in, which signin.py does, needs further: authorize, the https address of the sign-in page; rights, a tuple, the
# least the connector needs, and to_post, where there are any, those that only an output needs; between, what separates them in the address: ' ' or ','; proof, how the PKCE challenge is
# written: 'base64url' or 'hex'; needs_secret, whether an app there always has a secret; app, one line that says where the
# owner makes the app and what to set there, holding {redirect}; and typed, a regular expression with one group, the
# account's name, for the address a person types.
SERVICES = {
    "x": {"title": "X", "api": "api.x.com", "token": ("api.x.com", "/2/oauth2/token"), "client": "client_id", "secret_in": "basic",
          "authorize": "https://x.com/i/oauth2/authorize", "rights": ("tweet.read", "tweet.write", "users.read", "media.write", "offline.access"), "between": " ", "proof": "base64url", "needs_secret": False,
          "app": "an app of your own at console.x.com with OAuth 2.0 set up, read and write, and this callback address, exactly: {redirect}",
          "typed": r"https://(?:www\.)?x\.com/@?([A-Za-z0-9_]{1,15})/?"},
    "tiktok": {"title": "TikTok", "api": "open.tiktokapis.com", "token": ("open.tiktokapis.com", "/v2/oauth/token/"), "client": "client_key", "secret_in": "body",
               "authorize": "https://www.tiktok.com/v2/auth/authorize/", "rights": ("user.info.basic", "user.info.profile", "user.info.stats", "video.list"), "to_post": ("video.upload",), "between": ",", "proof": "hex", "needs_secret": True,
               "app": "an app of your own at developers.tiktok.com with Login Kit for desktop, the rights user.info.basic, user.info.profile, user.info.stats and video.list, for photos video.upload too, and this redirect address: {redirect}",
               "typed": r"https://(?:www\.)?tiktok\.com/@([A-Za-z0-9_.]{1,24})/?"},
}
MARGIN = 300      # seconds before its end that a token is renewed
WAIT = 20         # seconds for one network step
PATIENCE = 60     # seconds to wait for a key's lock
MOST = 65536      # bytes read of an answer
LONGEST = 315360000   # seconds a token may last: ten years
TEXTS = ("service", "client", "secret", "access", "refresh", "why")   # the fields of a record that are text; `ends` is a number
REFUSALS = ("invalid_grant", "invalid_client", "unauthorized_client", "invalid_request", "unsupported_grant_type", "invalid_scope", "access_denied")   # OAuth 2.0's own words for a refusal (RFC 6749, 4.1.2.1 and 5.2); X says invalid_request of a refresh token that is used up
CHANGED = "its sign-in was changed meanwhile"
UNREAD = "its key can't be read now"
UNKEPT = (keys.Unavailable, OSError, ValueError)   # what keeping a key raises when it was not kept


class SignIn(Exception):
    """Only the owner can mend it, by signing in again."""


class Later(Exception):
    """No sign-in was lost, and what stood in the way may pass."""


class NotReached(Exception):
    """The connection was never made."""


class Unanswered(Exception):
    """The request may have arrived, and no usable answer came."""


def wrapped(record):
    """A record as it is kept among the keys."""
    return keys.RENEWED + json.dumps(record)


def kept(home, app, name):
    """The record kept under this name, or None when there is none that can be used. Raises one of UNKEPT when it is there and can't be read now."""
    value = keys.fetch(home, app, name)
    if value is None or not value.startswith(keys.RENEWED):
        return None
    try:
        record = json.loads(value[len(keys.RENEWED):])
    except (ValueError, RecursionError):
        return None
    if not isinstance(record, dict) or set(record) != {*TEXTS, "ends"} or not all(isinstance(record[field], str) for field in TEXTS):
        return None
    return record if type(record["ends"]) in (int, float) else None


@contextlib.contextmanager
def one(home, app, name):
    """Hold a key's lock: one program, and one thread of it, renews a key at a time."""
    folder = home.data / "working"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        handle = open(folder / state.lock_of(f"key {app}/{name}"), "w")
    except OSError:
        raise Later("the lock of its sign-in can't be opened") from None
    with handle:   # closing it ends the hold
        until = time.monotonic() + PATIENCE
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= until:
                    raise Later("its sign-in is being renewed by another program") from None
                time.sleep(0.05)
        yield


def connection(host):
    return http.client.HTTPSConnection(host, 443, timeout=WAIT, context=ssl.create_default_context())


def asked(service, form, client, secret, before=lambda: None):
    """One request to the service's token address: (status, the JSON object it answered with, or None when it is none).
    `before` is called once the connection is there and before anything is sent. No redirect is followed, and nothing is asked twice."""
    (host, path), form = service["token"], dict(form)
    headers = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json", "User-Agent": "nyx"}
    if secret and service["secret_in"] == "basic":
        headers["Authorization"] = "Basic " + base64.b64encode(f"{client}:{secret}".encode()).decode()
    else:
        form[service["client"]] = client
        if secret:
            form["client_secret"] = secret
    body, line = urllib.parse.urlencode(form).encode(), connection(host)
    try:
        try:
            line.connect()
        except OSError:
            raise NotReached("the service could not be reached") from None
        before()
        try:
            line.request("POST", path, body, headers)
            answer = line.getresponse()
            status = answer.status
        except (OSError, http.client.HTTPException, ValueError):
            raise Unanswered("the service gave no answer") from None
        try:
            said = answer.read(MOST)
        except (OSError, http.client.HTTPException, ValueError):   # it broke off: its status still tells what it told
            said = b""
    finally:
        line.close()
    try:
        found = json.loads(said)
    except (ValueError, RecursionError):
        found = None
    return status, found if isinstance(found, dict) else None


def is_token(value): return isinstance(value, str) and value != "" and value.isprintable() and " " not in value


def taken(answer, asked_at, earlier=""):
    """What an answer gives: (access, refresh, ends), or None when it is no answer that can be used. `earlier` is the
    refresh token that stays when the answer names none."""
    if not isinstance(answer, dict):
        return None
    access, kind, lasts, refresh = (answer.get(field) for field in ("access_token", "token_type", "expires_in", "refresh_token"))
    refresh = earlier if refresh is None else refresh
    if not is_token(access) or not is_token(refresh) or not isinstance(kind, str) or kind.lower() != "bearer":
        return None
    return (access, refresh, asked_at + lasts) if type(lasts) is int and 1 <= lasts <= LONGEST else None


def renewing(home, app, name):
    """Is a program renewing this key now?"""
    try:
        with open(home.data / "working" / state.lock_of(f"key {app}/{name}")) as handle:
            fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return False
    except BlockingIOError:
        return True
    except OSError:   # no such file: nobody ever did
        return False


def lacks(home, app, table, held=False):
    """Why this connector can't be used, or "". No network is asked and nothing is renewed: pages and the inbox call this.
    `held` says that the caller holds the key's lock, so that a mark it finds is one that was left."""
    connector, api = table["connector"], SERVICES[table["connector"]]["api"]
    try:
        location = urllib.parse.urlsplit(table["location"])
        there = location.scheme == "https" and location.netloc.lower() == api   # the whole of it: neither a user name nor a port
    except ValueError:
        there = False
    if not there:
        return f"connector {connector!r} reaches {api} alone, and its location names another address"
    if "secret" not in table:
        return 'it needs a key: secret = "<name>"'
    try:
        record = kept(home, app, table["secret"])
        if record is not None and record["why"] == "unanswered" and not held and not renewing(home, app, table["secret"]):
            record = kept(home, app, table["secret"])   # it may have been renewed between the two: only a mark that is still there was left
            held = True
    except UNKEPT:
        return UNREAD
    if record is not None and record["service"] == connector and (not record["why"] or record["why"] == "unanswered" and not held):
        return ""
    why = record["why"] if record is not None and record["service"] == connector else ""
    return f"not connected: sign in again: nyx connect account {app} {state.account_of(table)}" + {
        "refused": " (the service refused to renew the sign-in)",
        "unanswered": " (no answer came when the sign-in was renewed, so its token may be spent)"}.get(why, "")


def access(home, app, table):
    """The access token of this connector's key, renewed first when it is about to end. Raises SignIn or Later."""
    connector, name = table["connector"], table.get("secret", "")

    def ended():
        """What is said when the record was left marked, or refused."""
        why = lacks(home, app, table, held=True)
        return Later(why) if why == UNREAD else SignIn(why) if why else Later(CHANGED)   # signed in anew since

    with one(home, app, name):
        if lacks(home, app, table, held=True):
            raise ended()
        try:
            record = kept(home, app, name)
        except UNKEPT:
            raise Later(UNREAD) from None
        if record is None:   # dropped since the line above
            raise Later(CHANGED)
        now = time.time()
        if record["ends"] - now > MARGIN:
            return record["access"]
        since = keys.kept_at(home, app, name)   # after the record was read: a key the owner keeps from here on is seen as another by `mark`
        marked = {**record, "why": "unanswered"}

        def mark():
            try:
                same = keys.replace(home, app, name, wrapped(record), wrapped(marked))
            except UNKEPT:
                raise Later("this computer did not keep the key, so its sign-in was not renewed") from None
            if not same:
                raise Later(CHANGED)

        def keep(new):
            """Keep what came of it in the marked record's place, unless somebody signed in anew or dropped the key: looked at and written in one hold.
            A sign-in that still holds keeps its time, so that what was found of it still counts; one that is refused or left marked does not."""
            try:
                same = keys.replace(home, app, name, wrapped(marked), wrapped(new), 0 if new["why"] else since)
            except UNKEPT:   # the mark stays
                raise ended() from None
            if not same:
                raise Later(CHANGED)

        try:
            status, answer = asked(SERVICES[connector], {"grant_type": "refresh_token", "refresh_token": record["refresh"]}, record["client"], record["secret"], before=mark)
        except NotReached:
            raise Later("the service could not be reached to renew the sign-in") from None
        except Unanswered:
            raise ended() from None
        if status == 429:
            keep(record)
            raise Later("the service takes no more requests now")
        if status == 401 or 400 <= status < 500 and answer is not None and answer.get("error") in REFUSALS:
            keep({**record, "why": "refused"})
            raise ended()
        if status in (403, 408):   # turned away before it was carried out, by the service's edge or for coming too slowly: the refresh token is not spent
            keep(record)
            raise Later("the service did not take the request to renew the sign-in")
        new = taken(answer, now, record["refresh"]) if status == 200 else None
        if new is None:   # the refresh token may be spent, after any other 4xx too: the mark stays
            raise ended()
        keep({**record, "access": new[0], "refresh": new[1], "ends": new[2]})
        return new[0]
