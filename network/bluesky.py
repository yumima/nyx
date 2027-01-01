# SPDX-License-Identifier: AGPL-3.0-only
"""A Bluesky account, through its server's own API and an app password of the account.

Location: https://<server>/@<handle>, such as https://bsky.social/@name.example.com.
As a source it reads what mentions, answers or quotes the account, in the last 14 days and among its newest 500 notifications. Each post is one
item, and its text names the post it is, for a reply.
https://<server>/@<handle>/figures reads the account's figures, one item a day: how many follow it, and for each of its
latest posts how many answered, reposted, quoted and liked it.
As an output an effect is {"text": ..., "reply_to": "<the post's at:// name>"}; reply_to may be left out. A text is
at most 300 characters. The addresses, #hashtags and @names in it are marked so that each shows as a link; a name nobody
has there, or that can't be looked up now, stays plain text. Undoing a post deletes it.
Each request signs in, and a server allows an account a few hundred sign-ins a day: Nyx refuses a job that reads
this source more often than hourly.
`check` signs in, says which account that is, and changes nothing.
"""
import datetime
import re
import time
import urllib.parse

import common

POST, LONGEST, SEEN = "app.bsky.feed.post", 300, 50
PAGE, PAGES = 100, 5   # notifications in one answer, and how many answers are read: likes and reposts are among them
DAYS = 14   # as far back as a mention is new work: an account that was just connected is not answered for its past
ENOUGH = 20   # seconds after which no further page is read and no further name is asked for: the seal gives a whole call 120


def signed(request):
    """Sign in: the server's address, the account's name there, and what each request carries."""
    root, path = common.root(common.figures_of(request["location"])[1])
    session = common.told(f"{root}/xrpc/com.atproto.server.createSession", "POST", {"identifier": path.strip("/").lstrip("@"), "password": common.key()})
    return root, session["did"], session.get("handle", ""), {"Authorization": f"Bearer {session['accessJwt']}"}


def brought(post):
    return common.counts(replies=post.get("replyCount"), reposts=post.get("repostCount"), quotes=post.get("quoteCount"), likes=post.get("likeCount"))


def figures(request):
    """What became of effects sent through this account: for each, by what undoing it needs, its figures; None for one that can't be read."""
    root, did, _, auth = signed(request)
    names = [f"at://{did}/{POST}/{how['rkey']}" for how in request["of"]]
    known = {}
    for start in range(0, len(names), 25):   # as many as the network answers for at once
        asked = "&".join("uris=" + urllib.parse.quote(name, safe="") for name in names[start:start + 25])
        known |= {post["uri"]: brought(post) for post in common.told(f"{root}/xrpc/app.bsky.feed.getPosts?{asked}", headers=auth).get("posts", [])}
    return {"figures": [known.get(name) for name in names]}


def read(request):
    root, did, handle, auth = signed(request)
    if common.figures_of(request["location"])[0]:
        me = common.told(f"{root}/xrpc/app.bsky.actor.getProfile?actor={urllib.parse.quote(did, safe='')}", headers=auth)
        feed = common.told(f"{root}/xrpc/app.bsky.feed.getAuthorFeed?actor={urllib.parse.quote(did, safe='')}&limit={SEEN}&filter=posts_no_replies", headers=auth).get("feed", [])
        posts = [one["post"] for one in feed if isinstance(one.get("post"), dict) and (one["post"].get("author") or {}).get("did") == did]   # its own, not what it reposted
        lines = [f"figures of {handle or did} on {common.today()}", common.said(common.counts(followers=me.get("followersCount"), following=me.get("followsCount"), posts=me.get("postsCount"))),
                 *(f"\npost {post['uri']} of {str((post.get('record') or {}).get('createdAt', ''))[:10]}: {common.said(brought(post))}\n{str((post.get('record') or {}).get('text', ''))[:200]}" for post in posts)]
        return {"items": [{"id": f"figures@{common.today()}", "at": common.today(), "text": "\n".join(lines)[:20_000]}]}
    listed, cursor, more, began, oldest = [], "", "", time.monotonic(), time.time() - DAYS * 86400
    recent = lambda one: (common.when(one.get("indexedAt")) or time.time()) >= oldest   # without a time it is told, not dropped
    for _ in range(PAGES):
        if listed and time.monotonic() - began > ENOUGH:   # what was read is told; an older one is no reason to lose it
            more = "older notifications were not read in the time there is"
            break
        try:
            page = common.told(f"{root}/xrpc/app.bsky.notification.listNotifications?limit={PAGE}" + (f"&cursor={urllib.parse.quote(cursor, safe='')}" if cursor else ""), headers=auth)
        except Exception:
            if not listed:
                raise
            more = "older notifications could not be read"
            break
        listed += page.get("notifications", [])
        cursor = page.get("cursor")
        if not cursor or not all(map(recent, page.get("notifications", []))):   # the newest come first
            break
    else:
        more = f"notifications older than the newest {PAGE * PAGES} were not read"
    return {**({"more": more} if more else {}), "items": [{"id": one["uri"], "at": one.get("indexedAt", ""),
                       "text": f"post {one['uri']} by {(one.get('author') or {}).get('handle', '')}\n\n{(one.get('record') or {}).get('text', '')}"[:20_000]}
                      for one in listed if one.get("reason") in ("mention", "reply", "quote") and recent(one)]}


def resolver(root, auth):
    """What answers whose a handle is: None when nobody has it, or when that can't be told in the time there is. The words are what was approved; a mark on a name is no reason not to send them."""
    known, began = {}, time.monotonic()
    def account(handle):
        name = handle.lower()
        if name not in known and time.monotonic() - began <= ENOUGH:
            try:
                known[name] = common.told(f"{root}/xrpc/com.atproto.identity.resolveHandle?handle={urllib.parse.quote(name, safe='')}", headers=auth).get("did")
            except Exception:
                known[name] = None
        return known.get(name)
    return account


def facets(text, account):
    """What in a text shows as a link, each with its place counted in bytes as the network counts: addresses, hashtags, and the names for which `account` answers whose they are."""
    found = []
    def mark(start, words, kind, **what):
        at = len(text[:start].encode())
        found.append({"index": {"byteStart": at, "byteEnd": at + len(words.encode())}, "features": [{"$type": f"app.bsky.richtext.facet#{kind}", **what}]})
    onward = 0
    while match := re.compile(r"(?i:https?)://[^\s<>\"'\]/?#\u2018\u2019\u201c\u201d]+(?:[/?#][^\s<>\"\]\u201c\u201d]*)?").search(text, onward):
        address, deep = match.group(), 0
        for at, letter in enumerate(address):   # a parenthesis that closes none of the address's own is the sentence's, and ends it
            deep += {"(": 1, ")": -1}.get(letter, 0)
            if deep < 0:
                address = address[:at]
                break
        ends = {"'": "'", "\u2018": "\u2019"}.get(text[match.start() - 1:match.start()])   # one that stands in quotes ends at the next; else an apostrophe within it is its own
        address = (address.partition(ends)[0] if ends else address).rstrip(".,;:!?'\u2019\u2026")
        onward = match.start() + len(address)   # what comes after this one may hold the next
        scheme, _, rest = address.partition("://")
        if rest:
            mark(match.start(), address, "link", uri=f"{scheme.lower()}://{rest}")
    for match in re.finditer(r"(?<!\S)#(\S+)", text):
        tag = match.group(1).rstrip(".,;:!?)]}\"'\u2019\u201d\u2026")
        if len(tag) <= 64 and any(letter.isalpha() for letter in tag):   # the network takes no longer tag
            mark(match.start(), "#" + tag, "tag", tag=tag)
    for match in re.finditer(r"(?<![^\s(])@((?:[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?\.)+[a-zA-Z](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?)", text):
        did = account(match.group(1))
        if did:
            mark(match.start(), match.group(), "mention", did=did)
    return sorted(found, key=lambda one: one["index"]["byteStart"])


PICTURE = 1_000_000   # bytes: the least the network has held to


def act(request):
    text = common.words(request["content"])
    if len(text) > LONGEST:
        raise common.Unfit(f"a post there is at most {LONGEST} characters, and this one has {len(text)} with its disclosure line")
    with common.before():
        root, did, handle, auth = signed(request)
    record = {"$type": POST, "text": text, "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")}
    marked = facets(text, resolver(root, auth))
    if marked:
        record["facets"] = marked
    if request["content"].get("reply_to"):
        with common.before(auth):
            posts = common.told(f"{root}/xrpc/app.bsky.feed.getPosts?uris={urllib.parse.quote(str(request['content']['reply_to']), safe='')}", headers=auth)["posts"]
            if not posts:
                raise common.Unfit("the post it answers is not there any more")
            to = {"uri": posts[0]["uri"], "cid": posts[0]["cid"]}
            record["reply"] = {"root": ((posts[0].get("record") or {}).get("reply") or {}).get("root") or to, "parent": to}
    one = common.picture(request)
    if one is not None:
        if len(one["data"]) > PICTURE:
            raise common.Unfit(f"a picture there is at most {PICTURE // 1000} kB, and this one has {len(one['data']) // 1000}")
        with common.before(auth):
            blob = common.told(f"{root}/xrpc/com.atproto.repo.uploadBlob", "POST", one["data"], {**auth, "Content-Type": one["type"]})["blob"]
        record["embed"] = {"$type": "app.bsky.embed.images", "images": [{"image": blob, "alt": one["shows"], "aspectRatio": {"width": one["width"], "height": one["height"]}}]}
    made = common.send(f"{root}/xrpc/com.atproto.repo.createRecord", {"repo": did, "collection": POST, "record": record}, auth)
    return {"done": True, **where(made["uri"], handle or did)}


def where(uri, name):
    key = uri.rsplit("/", 1)[-1]
    return {"ref": f"https://bsky.app/profile/{name}/post/{key}", "undo": {"rkey": key}}


def find(request):
    root, did, handle, auth = signed(request)
    listed = common.told(f"{root}/xrpc/com.atproto.repo.listRecords?repo={urllib.parse.quote(did, safe='')}&collection={POST}&limit={SEEN}", headers=auth).get("records", [])
    text, parent = common.words(request["content"]), str(request["content"].get("reply_to") or "")
    said = lambda one: one["post"].get("value") or {}
    fits = lambda one: common.close(said(one).get("text", ""), text) and str(((said(one).get("reply") or {}).get("parent") or {}).get("uri") or "") == parent
    found = common.sought(request, [{"at": common.when((one.get("value") or {}).get("createdAt")), "post": one} for one in listed], fits, SEEN)
    return {"found": True, **where(found["post"]["uri"], handle or did)} if "post" in found else found


def undo(request):
    root, did, _, auth = signed(request)
    common.ask(f"{root}/xrpc/com.atproto.repo.deleteRecord", "POST", {"repo": did, "collection": POST, "rkey": str(request["undo"]["rkey"])}, auth)
    return {"done": True}


def check(request):
    _, did, handle, _ = signed(request)
    return {"as": handle or did}


common.serve(read=read, act=act, find=find, undo=undo, figures=figures, check=check)
