# SPDX-License-Identifier: AGPL-3.0-only
"""Connectors: how a job reads a source and how an approved effect is carried out. See docs/DESIGN.md, section 4.

Nyx's own, which need nothing but this computer:

  folder   a source: each file in a folder is one item
  file     an output: each effect is one line added to a file

Nyx's own that reach a network, each one program in network/: web, feed, github-issues, github-runs and facebook, which are sources, and
mastodon, bluesky and mail, an account that is read and written from. mcp is both: one tool is read, or one is called to
carry out an effect.

by-hand is an output with no program: a person carries it out, and every request to it is refused here.

An application's own, named ./connectors/<file> in its .nyx: one program, taken from the main branch.

A program of either kind is run sealed, with the one key its table names and the network limited to the host of its location;
one of Nyx's own may have one further host, named in FURTHER and nowhere else.

Every connector answers the same four requests: read, act, find, undo. One that can also answers `figures`: what
became of effects it carried out, in numbers, and `check`: which account its key signs in as, with nothing read or sent. One of Nyx's own that is named
in `RENEWS` may answer any of them with `{"key": …, "again": true}`, a renewed value of its one key, and then has done nothing
else: it is kept encrypted in the old one's place, and the same request is asked once more with it.
From any other connector a `key` is refused, and so is the whole answer. The key of one listed in `renewal.SERVICES` is
renewed by Nyx itself, outside the seal, and the connector is given its access token alone. An answer to `read` may carry
`more`: what was left unread, in a few words. Whatever a source returns counts as a stranger's text. `act` leaves the action's id where `find` can see it, so an action sent twice
happens once. Any answer that doesn't fit counts as unknown.
"""
import contextlib
import dataclasses
import base64
import hashlib
import json
import pathlib
import re
import subprocess
import tempfile
import urllib.parse

import keys
import nyx
import renewal
import seal
import state

LOCAL = nyx.LOCAL
NETWORK = pathlib.Path(__file__).resolve().with_name("network")   # Nyx's own connectors that reach a network, and what they share
FURTHER = {"reddit": "www.reddit.com"}   # the one further host a connector of Nyx's own may reach, over https, by the connector's name: where its sign-in is asked for. Fixed here, and no setting names one
CHECKS = ("mastodon", "bluesky", "facebook", "mail")   # those of them that say who a key signs in as
RENEWS = ()   # those of Nyx's own, by name, that may answer with a renewed key; an application's own never may
LONGEST_KEY = 4000


class NotReady(Exception):
    """A connector can't be used now, and nothing was started."""


class Unsigned(NotReady):
    """A key could not be renewed, and nothing was started."""


class Ended(NotReady):
    """A connector's program was started and ended without an answer. What it did before that can't be told: for an effect it is unknown, never "nothing was started"."""


class NotLooked(NotReady):
    """Whether an effect that was started happened could not be looked for now: it stays started, is looked for again, and is never sent again before that."""


class NotSent(Exception):
    """A connector says an effect can't be sent as it is, and that nothing was sent."""


class NotNow(NotSent):
    """The same, but what stood in the way may pass: the effect itself was not at fault."""


@dataclasses.dataclass(frozen=True)
class Where:
    """What a connector works with, for one application."""
    home: object          # run.Home
    app: str
    files: dict           # the application's .nyx, from its main branch

    @property
    def base(self): return self.home.files(self.app)


def own(table): return table["connector"].startswith(nyx.OWN)


def not_ready(where, table):
    """Why this connector can't be used now, or "" when it can. Asked before anything is started, and asks no network."""
    reason = unusable(where, table)
    if reason or table["connector"] in (*LOCAL, nyx.BY_HAND):
        return reason
    if table["connector"] in renewal.SERVICES:
        return renewal.lacks(where.home, where.app, table)
    if "secret" in table and keys.get(where.home, where.app, table["secret"]) is None:
        if keys.get(where.home, where.app, table["secret"], renewed=True) is not None:
            return f"the key {table['secret']!r} is a sign-in Nyx renews for another connector, and is handed to that one alone"
        return f"the key {table['secret']!r} is not on this computer: nyx key set {where.app} {table['secret']}"
    return ""


def unusable(where, table):
    """The same, with its key left out."""
    if table["connector"] in (*LOCAL, nyx.BY_HAND):
        return ""
    if not own(table) and not (NETWORK / f"{table['connector']}.py").is_file():
        return f"connector {table['connector']!r} is not built"
    if not seal.available():
        return f"this computer can't seal a program: {seal.MISSING}"
    try:
        urllib.parse.urlsplit(table["location"]).port
    except ValueError:
        return f"the location of {table['connector']!r} is not an address"
    return ""


def place(base, table):
    """Where a local connector works: inside the folder Nyx keeps for this application, and nowhere else."""
    path = (base / table["location"]).resolve()
    if base.resolve() not in path.parents:
        raise ValueError(f"{table['location']!r} leaves the application's folder")
    return path


def pieces(secret):
    """A key and its parts between colons, for it is sent by them, alone or some together: <account>:<password>, or an app's own two of three in a Basic sign-in."""
    split = secret.split(":", 8)
    runs = {(start, end): ":".join(split[start:end]) for start in range(len(split)) for end in range(start + 1, len(split) + 1)}
    told = {where for where, part in runs.items() if len(part) < 4 and where != (1, len(split))}   # a letter or two of a password that has colons in it stands in every line, and says nothing
    if len(runs[0, 1]) < 6 and len(split) > 1:   # the first alone is an account's name or an app's, and a short one stands in too much
        told.add((0, 1))
    return {secret, *(part for where, part in runs.items() if where not in told)}


def last_words(said, secret="", words=False):
    """The last line a program wrote to its error output: printable, 200 characters at most, and without the key it was
    given, as it is or as a program may have written it; with `words`, a key of several words, each of which is sent alone. Nor does it hold anything the ledger would refuse."""
    plain = lambda text: "".join(letter for letter in text if letter.isprintable()).strip()
    line = next((line for line in map(plain, reversed(said.decode("utf-8", "replace").splitlines())) if line), "")
    parts = {*secret.splitlines(), *pieces(secret), *(piece for word in (secret.split() if words else ()) for piece in (word, *pieces(word)))}
    forms = {plain(form) for part in parts if part for form in (
        part, repr(part)[1:-1], json.dumps(part)[1:-1], urllib.parse.quote(part), urllib.parse.quote(part, safe=""), urllib.parse.quote_plus(part),
        base64.b64encode(part.encode()).decode().rstrip("="), base64.urlsafe_b64encode(part.encode()).decode().rstrip("="))} - {""}
    if any(form in line for form in forms if len(form) < 6):   # too short to take out: what is left would say where it stood
        return "its last words may hold its key, and are not told"
    for form in sorted(forms, key=len, reverse=True):
        line = line.replace(form, "…")
    while any(pattern.search(line) for pattern in nyx.SECRETS.values()):   # taking one out can uncover another that was joined to it
        for pattern in nyx.SECRETS.values():
            line = pattern.sub("…", line)
    return line[:200]


def once(where, table, request, key=None):
    """One request to a connector that is a program, sealed, and its answer as it came; `call` is what others use. `key` is the value it is given, read here when none is named."""
    renews = table["connector"] in renewal.SERVICES   # its key is looked at under the key's own lock, in `access`: while another program renews it, it looks spent
    reason = "a person carries this out by hand: Nyx sends nothing there" if table["connector"] == nyx.BY_HAND else (unusable if renews else not_ready)(where, table)
    if reason:
        raise NotReady(reason)
    if renews:
        try:
            key = renewal.access(where.home, where.app, table)
        except (renewal.SignIn, renewal.Later) as error:
            raise Unsigned(str(error)) from None
    name = table["connector"][len(nyx.OWN):] if own(table) else table["connector"] + ".py"
    location = urllib.parse.urlsplit(table["location"])
    host = (location.hostname, location.port or nyx.REACHES[location.scheme]) if location.scheme in nyx.REACHES and location.hostname else None   # no address, no network
    further = None if own(table) or host is None else FURTHER.get(table["connector"])
    asked = json.dumps({**request, "location": table["location"], **{name: table[name] for name in ("tool", "arguments") if name in table},
                        **({"further": f"https://{further}", "version": nyx.get_git_tag()} if further else {})}).encode()   # last, so that nothing in the request or the table stands in its place
    with tempfile.TemporaryDirectory() as folder:
        (pathlib.Path(folder) / "connector").write_bytes(where.files[f"connectors/{name}"] if own(table) else (NETWORK / name).read_bytes())
        if not own(table):
            (pathlib.Path(folder) / "common.py").write_bytes((NETWORK / "common.py").read_bytes())
        (pathlib.Path(folder) / "connector").chmod(0o755)
        env = {"NYX_SECRET": key or keys.get(where.home, where.app, table["secret"])} if "secret" in table else {}
        command = ["python3", "connector"] if name.endswith(".py") else ["./connector"]
        try:
            said = seal.run(command, asked, folder, env=env, host=host, **({"further": (further, 443)} if further else {}))
        except subprocess.CalledProcessError as error:
            secret = env.get("NYX_SECRET") or ""
            raise Ended(last_words(error.stderr or b"", secret, words=table["connector"] in RENEWS) or f"its connector ended with {error.returncode} and said nothing") from None
    answer = json.loads(said)
    if not isinstance(answer, dict):
        raise ValueError("a connector answers with one JSON object")
    return answer


def call(where, table, request):
    """One request to a connector that is a program, an application's own or one of Nyx's, sealed. Returns its answer, a
    JSON object without any key. One named in RENEWS may first answer with a renewed key and nothing else done; it is
    kept, and the same is asked again."""
    if table["connector"] not in RENEWS or "secret" not in table:
        answer = once(where, table, request)
        if "key" in answer:
            raise ValueError("a connector that may not renew its key answered with one")
        return answer
    early = NotNow if request.get("do") == "act" else NotReady   # what is said while it is certain that nothing was sent
    held = where.home, where.app, table["secret"]
    with contextlib.ExitStack() as stack:
        try:
            stack.enter_context(keys.turn(*held))
        except keys.Unavailable as error:
            raise early(f"{error}: it is tried again") from None
        except OSError as error:
            raise early(f"the folder of its key can't be opened: {type(error).__name__}") from None
        for renewals in range(2):
            old = keys.get(*held)   # read once: what is renewed is the very value the connector was given
            if old is None:
                raise early(not_ready(where, table) or "its key can't be read now")
            try:
                answer = once(where, table, request, old)
            except Ended:
                raise
            except NotReady as error:   # nothing was started
                raise early(str(error)) from None
            if "key" not in answer:
                return answer
            fresh = answer["key"]
            if set(answer) != {"key", "again"} or answer["again"] is not True:
                raise ValueError("a connector that renews its key does nothing else in the same answer")
            renewed(where, table, old, fresh, early)
    raise early("its connector renewed its key twice, and did nothing else")


def renewed(where, table, old, fresh, early):
    """Keep a renewed key in the old one's place, unless the owner changed it meanwhile. The value is told nowhere."""
    if isinstance(fresh, str) and fresh.strip() and fresh.isprintable() and len(fresh) <= LONGEST_KEY:
        with contextlib.suppress(keys.Unavailable, OSError, ValueError):
            keys.replace(where.home, where.app, table["secret"], old, fresh)
            return
    raise early(f"its network renewed its key, and the new one could not be kept on this computer; if it is refused from now on: nyx key set {where.app} {table['secret']}")


def read(where, source):
    """What a source holds: a list of {id, text}. The id changes when the text does; the cycle hands a job only ids it hasn't seen."""
    return reading(where, source)[0]


def reading(where, source):
    """What a source holds, as `read` gives it, and what its connector says it left unread, in a few words, or ""."""
    if source["connector"] == "folder":
        found, folder = [], place(where.base, source)
        for path in sorted(folder.glob("*")) if folder.is_dir() else []:
            if path.is_file():
                data = path.read_bytes()
                found.append({"id": f"{path.name}@{hashlib.sha256(data).hexdigest()[:12]}", "text": data.decode("utf-8", errors="replace")})
        return found, ""
    answer = call(where, source, {"do": "read", "since": None})
    items, more = answer.get("items"), answer.get("more")
    if not isinstance(items, list) or not all(isinstance(one, dict) and isinstance(one.get("id"), str) and isinstance(one.get("text"), str) for one in items):
        raise ValueError("a source answers with items, each with an id and a text")
    return [{"id": one["id"], "text": one["text"]} for one in items], "" if not isinstance(more, str) or not more.strip() else "its connector left something unread" if own(source) else " ".join(more.split())[:150]   # an application's own may hold a stranger's words, or its key


RETURNS = ("web", "folder", "mcp")   # sources whose things change and may change back: what they say again after saying something else is new


def things(source, items):
    """Which thing of its source each item is a state of: [(thing, item)]. None where that can't be told: for another
    connector, and where one reading holds several items of one name, or several without one."""
    if source["connector"] not in RETURNS:
        return [(None, item) for item in items]
    names = [item["id"].rpartition("@")[0] for item in items]   # "" for an id without an @
    return [(name if names.count(name) == 1 else None, item) for name, item in zip(names, items)]


SAID = (   # what the last line of a connector that ended with an error shows, and the words for it
    (r"HTTP Error (\d{3})", "it answered {}"),
    (r"CERTIFICATE_VERIFY_FAILED", "its certificate is not valid"),
    (r"timed out|TimeoutError", "it gave no answer in time"),
    (r"AUTHENTICATIONFAILED|(?i:login failed|invalid credentials|authentication failed)|^smtplib\.SMTPAuthenticationError", "it refused the sign-in"),
    (r"the network answered \d{3}, number 190\b|^Refusal: the token\b", "it refused the sign-in"),   # as network/facebook.py says it
    (r"the network answered (\d{3})", "it answered {}"),
    (r"^imaplib\.", "its mailbox could not be read"),
    (r"^the tool answered with an error", "its tool answered with an error"),
    (r"^(?:urllib\.error\.|http\.client\.|ssl\.|socket\.|ConnectionError|ConnectionRe|RemoteDisconnected|OSError)", "it could not be reached"),
    (r"ParseError|JSONDecodeError|^(?:KeyError|TypeError|ValueError|AttributeError|IndexError|UnicodeDecodeError)", "it answered with something its connector can't read"),
)


def key_refused(why):
    """Whether what `why` said of a source or an output means that its key was not taken. A 403 alone doesn't: networks answer it for too many requests too."""
    return why in ("it refused the sign-in", "it answered 401")


def why(source, error):
    """Why a source could not be read, in Nyx's own words. What its connector wrote is never repeated: it may hold a stranger's words or a key."""
    if isinstance(error.__cause__, Ended):   # as check raises it
        error = error.__cause__
    if isinstance(error, (Ended, subprocess.CalledProcessError)):   # Ended carries the program's last line, so it is not told as another NotReady is
        said = str(error) if isinstance(error, Ended) else error.stderr or b""
        lines = (said.decode("utf-8", "replace") if isinstance(said, bytes) else said).strip().splitlines()
        for pattern, words in SAID if lines else ():   # only the words above are told, and a status
            if found := re.search(pattern, lines[-1]):
                return words.format(*found.groups())
        return "its connector ended with an error"
    if isinstance(error, NotReady):
        return str(error)
    if isinstance(error, subprocess.TimeoutExpired):
        return "it gave no answer in time"
    if isinstance(error, OSError):
        return "it can't be opened on this computer"
    return "it answered with something that is no list of items"


def act(where, output, id, content):
    """Carry out one approved effect: {"ref": where it is, "undo": what undoing it needs}. Raises when that can't be told."""
    if output["connector"] == "file":
        path = place(where.base, output)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"id": id, "content": content}, sort_keys=True, ensure_ascii=False) + "\n")
        return {"ref": f"{path}#{id}", "undo": {"id": id}}
    try:
        answer = call(where, output, {"do": "act", "id": id, "content": content})
    except Unsigned as error:   # certain: nothing was started
        raise NotNow(str(error)) from None
    if answer.get("done") is False and isinstance(answer.get("why"), str):   # found unfit before anything was sent
        raise (NotNow if answer.get("later") is True else NotSent)(answer["why"][:300])
    if answer.get("done") is not True or not isinstance(answer.get("ref"), str):
        raise ValueError("the connector didn't say it was done")
    return {"ref": answer["ref"], "undo": answer.get("undo")}


def find(where, output, id, content=None, since=None):
    """After a crash: the earlier result, state.ABSENT when it certainly didn't happen, None when that can't be told.
    A connector is told the content and when the action was started: where a network keeps no id of ours, the effect
    is known by its words, among what was sent since then. Raises NotLooked when the connector could not be asked at all."""
    try:
        if output["connector"] == "file":
            path = place(where.base, output)
            lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
            return {"ref": f"{path}#{id}", "undo": {"id": id}} if any(json.loads(line).get("id") == id for line in lines) else state.ABSENT
        answer = call(where, output, {"do": "find", "id": id, "content": content, "since": since})
        if answer.get("found") is True and isinstance(answer.get("ref"), str):
            return {"ref": answer["ref"], "undo": answer.get("undo")}
        return state.ABSENT if answer.get("found") is False else None
    except Ended:
        return None
    except NotReady as error:
        raise NotLooked(str(error)) from None
    except Exception:
        return None


FIGURES = 8   # how many figures one effect has at most


def figures(where, output, hows):
    """What became of effects carried out through one output, asked of its connector by what undoing each needs: for
    each, in their order, {name: count}, or None where it can't be told. Numbers only, each under a plain name: whatever
    else a connector answers is unknown, and so is everything when it has no answer to this request."""
    unknown = [None] * len(hows)
    if output["connector"] in LOCAL or not hows:
        return unknown
    try:
        found = call(where, output, {"do": "figures", "of": hows}).get("figures")
    except Exception:   # it can't be asked now, or it doesn't tell figures
        return unknown
    fits = lambda one: isinstance(one, dict) and 0 < len(one) <= FIGURES and all(
        isinstance(name, str) and re.fullmatch(r"[a-z_]{1,20}", name) and isinstance(count, int) and not isinstance(count, bool) and 0 <= count < 10 ** 12 for name, count in one.items())
    return [one if fits(one) else None for one in found] if isinstance(found, list) and len(found) == len(hows) else unknown


def check(where, table):
    """Which account a source's or an output's key signs in as, asked of its connector, with nothing read or sent: a
    name, or None when the connector has no answer to this request. Raises NotReady when the connector can't be
    asked at all, and when one of Nyx's own that does answer it gave no name: the key was not taken, or the network
    was not reached. One of Nyx's own may add a `note`, told in brackets after the name."""
    if table["connector"] in (*LOCAL, nyx.BY_HAND):
        return None
    knows = table["connector"] in CHECKS
    note = None
    try:
        answer = call(where, table, {"do": "check"})
        name, note = answer.get("as"), answer.get("note")
    except Ended as error:   # one with no answer to this request ends with an error too: only Nyx's own that do answer it are known not to be connected
        if knows:
            raise NotReady(f"the sign-in failed: {error}") from error   # the cause, for why
        name = None
    except NotReady:
        raise
    except Exception:
        name = None
    if isinstance(name, str) and name.strip():
        return " ".join(name.split())[:100] + (f" ({' '.join(note.split())[:200]})" if knows and isinstance(note, str) and note.strip() else "")
    if knows:
        raise NotReady("the sign-in failed: its key was not taken, or the network was not reached")
    return None   # an application's own connector, or a source that signs in nowhere: it can't say


def tool(where, output):
    """Looks up, on a server that speaks MCP, the one tool an output calls, and calls none. Raises NotReady when the
    server can't be asked, or has no such tool."""
    try:
        answer = call(where, output, {"do": "check"})
    except NotReady as error:
        raise NotReady(why(output, error)) from None
    if answer.get("there") is False:
        raise NotReady(f"the server has no tool named {output['tool']}")
    if answer.get("there") is not True:
        said = answer.get("why")
        raise NotReady(" ".join(said.split())[:200] if isinstance(said, str) and said.strip() else "it can't be told whether the server has the tool")


def undo(where, output, how):
    """Take one effect back. True only when the connector says it is gone."""
    if output["connector"] == "file":
        path = place(where.base, output)
        lines = path.read_text(encoding="utf-8").splitlines()
        kept = [line for line in lines if json.loads(line).get("id") != how["id"]]
        path.write_text("".join(line + "\n" for line in kept), encoding="utf-8")
        return len(kept) < len(lines)
    return call(where, output, {"do": "undo", "undo": how}).get("done") is True
