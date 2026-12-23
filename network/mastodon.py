# SPDX-License-Identifier: AGPL-3.0-only
"""A Mastodon account, through its instance's own API and the account's own token.

As a source: location https://<instance>/@<account> reads what mentions the account; https://<instance>/tags/<tag>
reads a hashtag's public posts. Each post is one item, and its text names the status it is, for a reply.
https://<instance>/@<account>/figures reads the account's figures, one item a day: how many follow it, and for each of
its latest posts how many answered, boosted and favourited it.
As an output: location https://<instance>/@<account>. An effect is {"text": ..., "reply_to": "<status>"}; reply_to may
be left out. Undoing a post deletes it.
`check` says which account the token signs in as, and changes nothing.
"""
import urllib.parse

import common

SEEN = 40   # posts looked at, at most


def brought(one):
    return common.counts(replies=one.get("replies_count"), boosts=one.get("reblogs_count"), favourites=one.get("favourites_count"))


def figures(request):
    """What became of effects sent through this account: for each, by what undoing it needs, its figures; None for one that can't be read."""
    root, _ = common.root(request["location"])
    found = []
    for how in request["of"]:
        try:
            found.append(brought(common.told(f"{root}/api/v1/statuses/{urllib.parse.quote(str(how['status']), safe='')}", headers=common.bearer())))
        except Exception:   # deleted there, or not answered: unknown, and the others are still read
            found.append(None)
    return {"figures": found}


def read(request):
    asked, location = common.figures_of(request["location"])
    root, path = common.root(location)
    if asked:
        me = common.told(f"{root}/api/v1/accounts/verify_credentials", headers=common.bearer())
        posts = common.told(f"{root}/api/v1/accounts/{me['id']}/statuses?limit={SEEN}&exclude_reblogs=true", headers=common.bearer())
        lines = [f"figures of {path.strip('/')} on {common.today()}", common.said(common.counts(followers=me.get("followers_count"), following=me.get("following_count"), posts=me.get("statuses_count"))),
                 *(f"\nstatus {one['id']} of {str(one.get('created_at', ''))[:10]}, {one.get('url', '')}: {common.said(brought(one))}\n{common.plain(one.get('content', ''))[:200]}" for one in posts)]
        return {"items": [{"id": f"figures@{common.today()}", "at": common.today(), "text": "\n".join(lines)[:20_000]}]}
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


def check(request):
    root, _ = common.root(common.figures_of(request["location"])[1])
    return {"as": str(common.told(f"{root}/api/v1/accounts/verify_credentials", headers=common.bearer())["acct"])}


common.serve(read=read, act=act, find=find, undo=undo, figures=figures, check=check)
