# SPDX-License-Identifier: AGPL-3.0-only
"""A Reddit account, through Reddit's own API and an app of the owner's that Reddit approved.

Location: https://oauth.reddit.com/user/<name>. The key is <client id>:<client secret>:<refresh token>; each request to
this program asks for an access token with it, at the one further host Nyx's own code lets it reach (`further`).
As a source it reads the answers to the account and what mentions it, among the newest 100 of its inbox and of the last
14 days, and marks nothing as read. Private messages are left out. Each is one item, and its first line names it, for a reply.
https://oauth.reddit.com/r/<subreddit>/search?q=<words> reads the newest threads there that hold these words, each with
the subreddit's own rules before it.
https://oauth.reddit.com/user/<name>/figures reads the account's figures, one item a day: its karma, and for each of its
latest posts its score and how many comments it has.
As an output an effect is {"subreddit", "title", "text" or "link"}, a post, or {"reply_to": "<the thing's name, t1_... or
t3_...>", "text"}. Undoing deletes it. `rules` tells the rules of the subreddit an effect goes to, and sends nothing.
`check` says which account the key signs in as, and changes nothing.
"""
import base64
import re
import time
import urllib.error
import urllib.parse

import common

SEEN, DAYS = 100, 14   # things looked at, at most, and as far back as an answer is new work
TITLE, POST, REPLY = 300, 40_000, 10_000   # the most characters Reddit takes
THING, PLACE = re.compile(r"t[13]_[a-z0-9]{1,12}"), re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]{1,22}")
GONE = (None, "", "[deleted]")


def signed(request):
    """Ask for an access token: the API's address, and what each request to it carries."""
    agent = {"User-Agent": f"python:nyx-connector:{request.get('version', 'untagged')}"}   # the program and its version, and no person
    client, _, rest = common.key().partition(":")
    secret, _, refresh = rest.partition(":")
    if not (client and secret and refresh):
        raise SystemExit("the key is <client id>:<client secret>:<refresh token>")
    basic = base64.b64encode(f"{client}:{secret}".encode()).decode()
    made = common.told(f"{request['further']}/api/v1/access_token", "POST", form={"grant_type": "refresh_token", "refresh_token": refresh}, headers={**agent, "Authorization": f"Basic {basic}"})
    return common.root(request["location"])[0], {**agent, "Authorization": f"Bearer {made['access_token']}"}


def children(url, auth):
    """The things of one of Reddit's listings: [{"name", ...}]."""
    return [one["data"] for one in common.told(url, headers=auth)["data"]["children"]]


def rules_of(root, auth, place):
    """A subreddit's own rules, each in one line."""
    found = common.told(f"{root}/r/{place}/about/rules?raw_json=1", headers=auth)["rules"]
    return [" ".join(f"{one.get('short_name') or ''}: {one.get('description') or ''}".split()).strip(": ")[:500] for one in found]


def day(one):
    return time.strftime("%Y-%m-%d", time.gmtime(one.get("created_utc") or 0))


def item(one, before=""):
    words = "\n\n".join(part for part in (one.get("title") or one.get("link_title") or "", one.get("selftext") or one.get("body") or "") if part)
    there = one.get("permalink") or one.get("context") or ""
    return {"id": one["name"], "at": day(one), "text": f"post {one['name']} by {one.get('author') or '[deleted]'} in r/{one.get('subreddit') or ''}, https://www.reddit.com{there}\n\n{before}{words}"[:20_000]}


def read(request):
    asked, location = common.figures_of(request["location"])
    parts = urllib.parse.urlsplit(location)
    search, account = re.fullmatch(r"/r/([^/]+)/search/?", parts.path), re.fullmatch(r"/user/([^/]+)/?", parts.path)
    words = urllib.parse.parse_qs(parts.query).get("q", [""])[0].strip()
    if not (account or search and PLACE.fullmatch(search[1]) and words and not asked):
        raise SystemExit("this location is neither an account nor a search in a subreddit")
    root, auth = signed(request)
    if search:
        query = urllib.parse.urlencode({"q": words, "restrict_sr": 1, "sort": "new", "type": "link", "limit": 25, "raw_json": 1})
        found = children(f"{root}/r/{search[1]}/search?{query}", auth)
        rules = rules_of(root, auth, search[1]) if found else []
        before = f"rules of r/{search[1]}:\n" + ("\n".join(rules) or "it names none") + "\n\n"
        return {"items": [item(one, before) for one in found]}
    if asked:
        me = common.told(f"{root}/api/v1/me?raw_json=1", headers=auth)
        posts = children(f"{root}/user/{account[1]}/submitted?sort=new&limit=25&raw_json=1", auth)
        whole = lambda **found: common.said({name: value for name, value in found.items() if isinstance(value, int)})   # a score and karma can be below 0
        lines = [f"figures of {me['name']} on {common.today()}", whole(karma=me.get("total_karma"), post_karma=me.get("link_karma"), comment_karma=me.get("comment_karma")),
                 *(f"\npost {one['name']} of {day(one)} in r/{one.get('subreddit', '')}: {whole(score=one.get('score'), comments=one.get('num_comments'))}\n{str(one.get('title', ''))[:200]}" for one in posts)]
        return {"items": [{"id": f"figures@{common.today()}", "at": common.today(), "text": "\n".join(lines)[:20_000]}]}
    listed = children(f"{root}/message/inbox?mark=false&limit={SEEN}&raw_json=1", auth)
    recent = [one for one in listed if (one.get("created_utc") or time.time()) >= time.time() - DAYS * 86400]
    more = {"more": f"what is older than the newest {SEEN} of the inbox was not read"} if len(listed) >= SEEN and len(recent) == len(listed) else {}
    return {**more, "items": [item(one) for one in recent if str(one.get("name", "")).startswith("t1_")]}   # t1: a comment; t4, a private message, is not read


def check(request):
    root, auth = signed(request)
    return {"as": common.told(f"{root}/api/v1/me?raw_json=1", headers=auth)["name"]}


def meant(content):
    """An effect as Reddit takes it: (the path it is sent to, its fields). Unfit when it is neither a post nor a reply."""
    if content.get("reply_to"):
        if not THING.fullmatch(str(content["reply_to"])):
            raise common.Unfit("reply_to is the name of a post or a comment there, t3_... or t1_...")
        path, form, most = "/api/comment", {"thing_id": content["reply_to"], "text": common.words(content)}, REPLY
    else:
        place, title = str(content.get("subreddit") or "").strip().removeprefix("r/"), content.get("title")
        if not PLACE.fullmatch(place):
            raise common.Unfit("a post there names its subreddit")
        if not isinstance(title, str) or not title.strip() or len(title.strip()) > TITLE:
            raise common.Unfit(f"a post there has a title of at most {TITLE} characters")
        path, form, most = "/api/submit", {"sr": place, "title": title.strip()}, POST
        if content.get("link"):
            if content.get("text"):
                raise common.Unfit("a post there has a text or a link, not both")
            if str(content.get("disclosure") or "").strip():
                raise common.Unfit("a link there has no room for the disclosure line: put the link into a text")
            if not re.fullmatch(r"https?://\S+", str(content["link"])):
                raise common.Unfit("the link is no web address")
            form |= {"kind": "link", "url": content["link"]}
        else:
            form |= {"kind": "self", "text": common.words(content)}
    if len(form.get("text", "")) > most:
        raise common.Unfit(f"a text there is at most {most} characters, and this one has {len(form['text'])} with its disclosure line")
    return path, form


def entered(request):
    """The sign-in before an effect: whatever refuses it, nothing was sent and the effect is not at fault."""
    with common.before():
        try:
            return signed(request)
        except urllib.error.HTTPError as error:
            raise common.Unfit(common.refused(error), True) from None


def where(one):
    return {"ref": f"https://www.reddit.com{one['permalink']}" if one.get("permalink") else f"https://www.reddit.com/comments/{one['name'][3:]}", "undo": {"name": one["name"]}}


def act(request):
    path, form = meant(request["content"])
    root, auth = entered(request)
    answer = common.send(root + path, None, auth, form={**form, "api_type": "json", "raw_json": 1})["json"]
    if answer.get("errors"):   # refused within an answer of 200: [[its name, its words, the field], ...]
        names = [str(one[0]) for one in answer["errors"]]
        raise common.Unfit("the network refused it: " + ", ".join(name for name in names if re.fullmatch(r"[A-Z_]{1,60}", name)), "RATELIMIT" in names)
    made = answer["data"]["things"][0]["data"] if "thing_id" in form else answer["data"]
    if not THING.fullmatch(made["name"]):
        raise ValueError("the answer names nothing that was made")
    return {"done": True, **where(made)}


def find(request):
    path, form = meant(request["content"])
    root, auth = signed(request)
    name = common.told(f"{root}/api/v1/me?raw_json=1", headers=auth)["name"]
    listed = children(f"{root}/user/{name}/{'comments' if 'thing_id' in form else 'submitted'}?sort=new&limit={SEEN}&raw_json=1", auth)
    def fits(one):
        one = one["post"]
        if "thing_id" in form:
            return one.get("parent_id") == form["thing_id"] and common.close(one.get("body") or "", form["text"])
        return (str(one.get("subreddit", "")).lower() == form["sr"].lower() and common.close(one.get("title") or "", form["title"])
                and (one.get("url") == form["url"] if form["kind"] == "link" else common.close(one.get("selftext") or "", form["text"])))
    found = common.sought(request, [{"at": one.get("created_utc"), "post": one} for one in listed], fits, SEEN)
    return {"found": True, **where(found["post"])} if "post" in found else found


def named(root, auth, names):
    """What Reddit holds now under these names: {name: thing}, without what was deleted."""
    names = [name for name in names if THING.fullmatch(str(name))]
    found = children(f"{root}/api/info?id={','.join(names)}&raw_json=1", auth) if names else []
    return {one["name"]: one for one in found if one.get("author") not in GONE}


def undo(request):
    root, auth = signed(request)
    name = str(request["undo"]["name"])
    if not THING.fullmatch(name):
        raise SystemExit("what is to be undone has no name")
    common.ask(f"{root}/api/del", "POST", headers=auth, form={"id": name})   # it answers the same whether or not it deleted
    return {"done": name not in named(root, auth, [name])}


def figures(request):
    """What became of effects sent through this account: for each, by what undoing it needs, its figures; None for one that can't be read."""
    root, auth = signed(request)
    names = [str(how.get("name")) for how in request["of"]]
    held = {}
    for start in range(0, len(names), SEEN):
        held |= named(root, auth, names[start:start + SEEN])
    return {"figures": [common.counts(score=held[name].get("score"), comments=held[name].get("num_comments")) or None if name in held else None for name in names]}


def rules(request):
    """The rules of the subreddit an effect goes to: for a reply, of the one the thing it answers is in."""
    content = request["content"]
    root, auth = signed(request)
    if content.get("reply_to"):
        place = named(root, auth, [content["reply_to"]])[content["reply_to"]]["subreddit"]
    else:
        place = str(content.get("subreddit") or "").strip().removeprefix("r/")
    if not PLACE.fullmatch(place):
        raise SystemExit("this effect names no subreddit")
    return {"of": f"r/{place}", "rules": [] if place.lower().startswith("u_") else rules_of(root, auth, place)}   # u_<name> is an account's own page, which has none


common.serve(read=read, act=act, find=find, undo=undo, figures=figures, check=check, rules=rules)
