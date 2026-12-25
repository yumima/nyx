# SPDX-License-Identifier: AGPL-3.0-only
"""What Nyx's own network connectors share: one request to the one host, and the four requests of a connector.

A connector here is one program, run sealed with this file beside it. It reads one JSON object from standard input and
writes one to standard output. Its key, when its source or output names one, is in NYX_SECRET. See docs/DESIGN.md, section 4.
"""
import contextlib
import datetime
import hashlib
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

MOST = 2_000_000   # bytes read of one answer
WAITS = {"act": 20}   # seconds one request waits, where it is not 60: the seal gives a whole call 120, and an effect can take several requests
wait = 60


def ask(url, method="GET", body=None, headers=None):
    """One request; the answer's bytes. A refusal or a failure raises, and the program ends with it: unknown, to Nyx."""
    return answered(url, method, body, headers)[0]


def answered(url, method="GET", body=None, headers=None, most=None):
    """The same request: the answer's bytes, MOST of them or as many as `most` says, and its headers."""
    sent = {"User-Agent": "nyx-connector", "Accept": "application/json", **({"Content-Type": "application/json"} if body is not None else {}), **(headers or {})}
    request = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method, headers=sent)
    with urllib.request.urlopen(request, timeout=wait) as answer:
        return answer.read(most or MOST), answer.headers


def told(url, method="GET", body=None, headers=None):
    return json.loads(ask(url, method, body, headers))


def key():
    return os.environ.get("NYX_SECRET", "")


def bearer():
    return {"Authorization": f"Bearer {key()}"} if key() else {}


def root(location):
    """The address a location begins with, and its path."""
    parts = urllib.parse.urlsplit(location)
    return f"{parts.scheme}://{parts.netloc}", parts.path


def digest(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()[:12]


def plain(markup):
    """A page's or a post's words, without its markup."""
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", markup)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>", "\n", text)
    return re.sub(r"[ \t]+", " ", html.unescape(re.sub(r"<[^>]+>", "", text))).strip()


class Unfit(Exception):
    """An effect that is certain not to have happened: it can't be sent as it is, or the network refused it. `passing`
    says that the effect itself is not at fault, so the same one may be taken later: a key that ran out, too many requests, no answer."""
    def __init__(self, why, passing=False):
        super().__init__(why)
        self.passing = passing


class Renewed(Exception):
    """Raised by a connector of Nyx's own that may, right after its network gave it a new key and before it did anything
    else: Nyx keeps the key, and asks the same again with it."""
    def __init__(self, key):
        super().__init__("a new key")   # the key itself is in no words
        self.key = key


PASSING = (401, 403, 429)   # refusals that say nothing of the effect: the key, what it may do, how much was asked


def refused(error, headers=None):
    """An HTTP refusal in one line: its status and the server's own words, left out when they repeat the key or what the request carried."""
    try:
        answer = json.loads(error.read(MOST))
    except Exception:   # no JSON, or it broke off: the status is known all the same
        answer = None
    said = ": ".join(answer[name] for name in ("error", "message") if isinstance(answer.get(name), str)) if isinstance(answer, dict) else ""
    line = " ".join("".join(mark if mark.isprintable() else " " for mark in said).split())
    parts = key().split(":")   # one with colons is sent by its parts; the first alone is an account's name or an app's
    first, *others = key().split() or [""]   # and one of several words by each of them
    private = [key(), ":".join(parts[1:]), *(part for part in parts[1:] if len(part) >= 4), *([first] if others else []), *(part for word in [first.partition(":")[2], *others] for part in (word, *word.split(":")) if len(part) >= 4), *(part for value in (headers or {}).values() for part in (value, value.rsplit(" ", 1)[-1]))]
    if any(one and one in line for one in private):
        line = ""
    return f"the network answered {error.code}" + (f": {line[:200]}" if line else "")


@contextlib.contextmanager
def before(headers=None):
    """Around what `act` does before the request that sends its effect: whatever fails there, it is certain that nothing was sent."""
    try:
        yield
    except (Unfit, Renewed):
        raise
    except urllib.error.HTTPError as error:
        raise Unfit(refused(error, headers), error.code in (*PASSING, 408) or error.code >= 500) from None
    except Exception as error:
        raise Unfit(f"the network could not be asked: {type(error).__name__}", True) from None


def send(url, body, headers):
    """The one request that sends an effect; its answer. A 4xx answer to it is a certain refusal, but for 408. Any other failure raises as it is, and the effect stays unknown; so does a 4xx from an address it was led on to."""
    try:
        return told(url, "POST", body, headers)
    except urllib.error.HTTPError as error:
        if 400 <= error.code < 500 and error.code != 408 and error.url == url:
            raise Unfit(refused(error, headers), error.code in PASSING) from None
        raise


def words(content):
    """The text of an effect as it is sent: what was approved, and the output's disclosure line after it."""
    text = content.get("text") if isinstance(content, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise Unfit("an effect sent through this connector has a text")
    return text.strip() + (f"\n\n{content['disclosure']}" if isinstance(content.get("disclosure"), str) and content["disclosure"].strip() else "")


def close(one, other):
    """Whether two texts are the same but for their spacing: a network lays a post out its own way."""
    return "".join(one.split()) == "".join(other.split())


def when(text):
    """A time a network wrote, in seconds; None when it can't be read."""
    try:
        return datetime.datetime.fromisoformat(str(text)).timestamp()
    except ValueError:
        return None


def sought(request, posts, fits, most):
    """find's answer from an account's latest posts, the newest first, each {"at", ...}: the one that fits and was made
    since the action was started; "not there" only when every post since then was looked at; else that it can't be told."""
    since = request.get("since")
    if not isinstance(since, (int, float)):
        return {}   # without the time the action was started, an older post with the same words can't be told from it
    for one in posts:
        if one["at"] is not None and one["at"] >= since - 120 and fits(one):
            return one
    whole = len(posts) < most or any(one["at"] is not None and one["at"] < since - 120 for one in posts)
    return {"found": False} if whole and all(one["at"] is not None for one in posts) else {}


def counts(**found):
    """Figures as Nyx takes them: each a name and a whole number; one the network didn't give is left out."""
    return {name: value for name, value in found.items() if isinstance(value, int) and not isinstance(value, bool) and value >= 0}


def today():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")


def figures_of(location):
    """Whether a source's location asks for the account's figures, and the location without that ending."""
    plain = location.rstrip("/")
    return (True, plain[:-len("/figures")]) if plain.endswith("/figures") else (False, location)


def said(counted):
    return ", ".join(f"{count} {name.replace('_', ' ')}" for name, count in counted.items()) or "no figures given"


def serve(**does):
    """Answer the one request on standard input with the function of its name; a request this connector has no function for ends it.
    An effect that is certain not to have been sent is answered as not done, with the reason, and with `later` when the same one may be taken later."""
    global wait
    request = json.load(sys.stdin)
    wait = WAITS.get(request.get("do"), wait)
    if request.get("do") not in does:
        raise SystemExit(f"this connector doesn't {request.get('do')}")
    try:
        answer = does[request["do"]](request)
    except Renewed as error:
        answer = {"key": error.key, "again": True}
    except Unfit as error:
        answer = {"done": False, "why": str(error), **({"later": True} if error.passing else {})}
    json.dump(answer, sys.stdout)
