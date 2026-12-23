# SPDX-License-Identifier: AGPL-3.0-only
"""A Bluesky account, through its server's own API and an app password of the account.

Location: https://<server>/@<handle>, such as https://bsky.social/@name.example.com.
As a source it reads what mentions or answers the account. Each post is one item, and its text names the post it is, for a reply.
As an output an effect is {"text": ..., "reply_to": "<the post's at:// name>"}; reply_to may be left out. A text is
at most 300 characters. Undoing a post deletes it.
Each request signs in, and a server allows an account a few hundred sign-ins a day: Nyx refuses a job that reads
this source more often than hourly.
"""
import datetime
import re
import urllib.parse

import common

POST, LONGEST, SEEN = "app.bsky.feed.post", 300, 50


def signed(request):
    """Sign in: the server's address, the account's name there, and what each request carries."""
    root, path = common.root(request["location"])
    session = common.told(f"{root}/xrpc/com.atproto.server.createSession", "POST", {"identifier": path.strip("/").lstrip("@"), "password": common.key()})
    return root, session["did"], session.get("handle", ""), {"Authorization": f"Bearer {session['accessJwt']}"}


def read(request):
    root, _, _, auth = signed(request)
    listed = common.told(f"{root}/xrpc/app.bsky.notification.listNotifications?limit={SEEN}", headers=auth).get("notifications", [])
    return {"items": [{"id": one["uri"], "at": one.get("indexedAt", ""),
                       "text": f"post {one['uri']} by {(one.get('author') or {}).get('handle', '')}\n\n{(one.get('record') or {}).get('text', '')}"[:20_000]}
                      for one in listed if one.get("reason") in ("mention", "reply")]}


def links(text):
    """Where the addresses in a text are, counted in bytes as the network counts, so each shows as a link."""
    found = []
    for match in re.finditer(r"https?://[^\s<>\"')\]]+", text):
        start = len(text[:match.start()].encode())
        found.append({"index": {"byteStart": start, "byteEnd": start + len(match.group().encode())}, "features": [{"$type": "app.bsky.richtext.facet#link", "uri": match.group()}]})
    return found


def act(request):
    text = common.words(request["content"])
    if len(text) > LONGEST:
        raise common.Unfit(f"a post there is at most {LONGEST} characters, and this one has {len(text)} with its disclosure line")
    root, did, handle, auth = signed(request)
    record = {"$type": POST, "text": text, "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")}
    if links(text):
        record["facets"] = links(text)
    if request["content"].get("reply_to"):
        (parent,) = common.told(f"{root}/xrpc/app.bsky.feed.getPosts?uris={urllib.parse.quote(str(request['content']['reply_to']), safe='')}", headers=auth)["posts"]
        to = {"uri": parent["uri"], "cid": parent["cid"]}
        record["reply"] = {"root": ((parent.get("record") or {}).get("reply") or {}).get("root") or to, "parent": to}
    made = common.told(f"{root}/xrpc/com.atproto.repo.createRecord", "POST", {"repo": did, "collection": POST, "record": record}, auth)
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


common.serve(read=read, act=act, find=find, undo=undo)
