# SPDX-License-Identifier: AGPL-3.0-only
"""A Mastodon account, through its instance's own API and the account's own token.

As a source: location https://<instance>/@<account> reads what mentions the account; https://<instance>/tags/<tag>
reads a hashtag's public posts. Each post is one item, and its text names the status it is, for a reply.
As an output: location https://<instance>/@<account>. An effect is {"text": ..., "reply_to": "<status>"}; reply_to may
be left out. Undoing a post deletes it.
"""
import urllib.parse

import common

SEEN = 40   # posts looked at, at most


def read(request):
    root, path = common.root(request["location"])
    if path.startswith("/tags/"):
        posts = common.told(f"{root}/api/v1/timelines/tag/{urllib.parse.quote(path[len('/tags/'):].strip('/'))}?limit={SEEN}", headers=common.bearer())
    else:
        posts = [one["status"] for one in common.told(f"{root}/api/v1/notifications?types[]=mention&limit={SEEN}", headers=common.bearer()) if isinstance(one.get("status"), dict)]
    return {"items": [{"id": str(one["id"]), "at": one.get("created_at", ""),
                       "text": f"status {one['id']} by {(one.get('account') or {}).get('acct', '')}, {one.get('url', '')}\n\n{common.plain(one.get('content', ''))}"[:20_000]} for one in posts]}


def act(request):
    root, _ = common.root(request["location"])
    content = request["content"]
    body = {"status": common.words(content)} | ({"in_reply_to_id": str(content["reply_to"])} if content.get("reply_to") else {})
    made = common.told(f"{root}/api/v1/statuses", "POST", body, {**common.bearer(), "Idempotency-Key": request["id"]})   # sent twice, it is one post
    return {"done": True, "ref": made.get("url") or f"{root}/statuses/{made['id']}", "undo": {"status": str(made["id"])}}


def find(request):
    root, _ = common.root(request["location"])
    me = common.told(f"{root}/api/v1/accounts/verify_credentials", headers=common.bearer())
    posts = common.told(f"{root}/api/v1/accounts/{me['id']}/statuses?limit={SEEN}&exclude_reblogs=true", headers=common.bearer())
    text, parent = common.words(request["content"]), str(request["content"].get("reply_to") or "")
    if "@" in text:
        return {}   # the network writes a name its own way, so a post that names someone is not known by its words
    fits = lambda one: common.close(common.plain(one["post"].get("content", "")), text) and str(one["post"].get("in_reply_to_id") or "") == parent
    found = common.sought(request, [{"at": common.when(one.get("created_at")), "post": one} for one in posts], fits, SEEN)
    if "post" in found:
        return {"found": True, "ref": found["post"].get("url") or f"{root}/statuses/{found['post']['id']}", "undo": {"status": str(found["post"]["id"])}}
    return found


def undo(request):
    root, _ = common.root(request["location"])
    common.ask(f"{root}/api/v1/statuses/{urllib.parse.quote(str(request['undo']['status']))}", "DELETE", headers=common.bearer())
    return {"done": True}


common.serve(read=read, act=act, find=find, undo=undo)
