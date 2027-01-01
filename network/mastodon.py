# SPDX-License-Identifier: AGPL-3.0-only
"""A Mastodon account, through its instance's own API and the account's own token.

As a source: location https://<instance>/@<account> reads what mentions the account; https://<instance>/tags/<tag>
reads a hashtag's public posts. Each post is one item, and its text names the status it is, for a reply; that of one that
mentions the account says its visibility too.
https://<instance>/@<account>/figures reads the account's figures, one item a day: how many follow it, and for each of
its latest posts how many answered, boosted and favourited it.
As an output: location https://<instance>/@<account>. An effect is {"text": ..., "reply_to": "<status>"}; reply_to may
be left out. A reply to a "private" or "direct" status is sent with that visibility. "@<author> " is put before a reply
that does not name whom it answers, because the network tells nobody of one that does not. Undoing a post deletes it.
The token needs the rights to read and to write. `check` says which account it signs in as, asks for one status as a
reply does, and changes nothing.
"""
import re
import time
import urllib.parse

import common

SEEN = 40   # posts looked at, at most
NAME = re.compile(r"(?<![=/\w@])@(\w+(?:[.-]+\w+)*(?:@\w+(?:[.-]+\w+)*)?)")   # @name, or @name@instance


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
    mentions = not path.startswith("/tags/")
    if not mentions:
        posts = common.told(f"{root}/api/v1/timelines/tag/{urllib.parse.quote(path[len('/tags/'):].strip('/'))}?limit={SEEN}", headers=common.bearer())
    else:
        posts = [one["status"] for one in common.told(f"{root}/api/v1/notifications?types[]=mention&limit={SEEN}", headers=common.bearer()) if isinstance(one.get("status"), dict)]
    return {"items": [{"id": str(one["id"]), "at": one.get("created_at", ""),
                       "text": f"status {one['id']} by {(one.get('account') or {}).get('acct', '')}, {one.get('url', '')}{', visibility ' + str(one.get('visibility') or 'unknown') if mentions else ''}\n\n{common.plain(one.get('content', ''))}"[:20_000]} for one in posts]}


def answering(location, parent, text):
    """What a reply to a status is sent with: the text, naming the author it answers, and that status's visibility when not everyone sees it."""
    root, path = common.root(location)
    author, host = parent["account"]["acct"], root.partition("://")[2]
    named = {name.lower() for name in NAME.findall(text)}
    if author.lower() != path.strip("/").lstrip("@").lower():
        to = [author]
    else:   # the account going on under its own post tells nobody, unless that one went only to those it names
        to = [one["acct"] for one in parent.get("mentions") or []] if parent.get("visibility") == "direct" else []
        if parent.get("visibility") == "direct" and not to and not named:
            raise common.Unfit("the post it answers went to nobody, and this one names nobody it could go to")
    missing = [one for one in to if not named & {one.lower(), f"{one}@{host}".lower()}]
    text = "".join(f"@{one} " for one in missing) + text
    return {"status": text} | ({"visibility": parent["visibility"]} if parent.get("visibility") in ("private", "direct") else {})


def act(request):
    root, _ = common.root(request["location"])
    content = request["content"]
    body = {"status": common.words(content)}
    if content.get("reply_to"):
        with common.before(common.bearer()):
            parent = common.told(f"{root}/api/v1/statuses/{urllib.parse.quote(str(content['reply_to']), safe='')}", headers=common.bearer())
            body = answering(request["location"], parent, body["status"]) | {"in_reply_to_id": str(content["reply_to"])}
    one = common.picture(request)
    if one is not None:
        with common.before(common.bearer()):
            data, kind = common.form("file", one, description=one["shows"])
            with common.given():
                put = common.told(f"{root}/api/v2/media", "POST", data, {**common.bearer(), **kind})
            for wait in (1, 2, 4, 8):   # a server may take a moment with it, and names no address until then
                if put.get("url"):
                    break
                time.sleep(wait)
                put = common.told(f"{root}/api/v1/media/{urllib.parse.quote(str(put['id']), safe='')}", headers=common.bearer())
            if not put.get("url"):
                raise common.Unfit("the network is not done with the picture", True)
        body["media_ids"] = [str(put["id"])]
    made = common.send(f"{root}/api/v1/statuses", body, {**common.bearer(), "Idempotency-Key": request["id"]})   # sent twice, it is one post
    return {"done": True, "ref": made.get("url") or f"{root}/statuses/{made['id']}", "undo": {"status": str(made["id"])}}


def find(request):
    root, _ = common.root(request["location"])
    me = common.told(f"{root}/api/v1/accounts/verify_credentials", headers=common.bearer())
    posts = common.told(f"{root}/api/v1/accounts/{me['id']}/statuses?limit={SEEN}&exclude_reblogs=true", headers=common.bearer())
    # The network writes a name its own way, often without its instance, and a reply may be sent with more of them before it.
    unnamed, names = lambda words: NAME.sub("", words), lambda words: [name.partition("@")[0].lower() for name in NAME.findall(words)]
    sent, parent = common.words(request["content"]), str(request["content"].get("reply_to") or "")
    if not unnamed(sent).strip():
        return {}   # nothing but names: no words to know it by
    def fits(one):
        words = common.plain(one["post"].get("content", ""))
        for _ in range(len(names(words)) - len(names(sent)) if parent else 0):   # those put before it
            words = NAME.sub("", words.lstrip(), count=1) if words.lstrip().startswith("@") else words
        return str(one["post"].get("in_reply_to_id") or "") == parent and names(words) == names(sent) and common.close(unnamed(words), unnamed(sent))
    found = common.sought(request, [{"at": common.when(one.get("created_at")), "post": one} for one in posts], fits, SEEN)
    if "post" in found:
        host, told = root.partition("://")[2].lower(), {str(one.get("acct", "")).lower() for one in found["post"].get("mentions") or []}
        whole = [name.lower().removesuffix(f"@{host}") for name in NAME.findall(sent) if "@" in name]
        if any(name not in told for name in whole):
            return {}   # one of that name at another instance may be the one it went to
        return {"found": True, "ref": found["post"].get("url") or f"{root}/statuses/{found['post']['id']}", "undo": {"status": str(found["post"]["id"])}}
    return found


def undo(request):
    root, _ = common.root(request["location"])
    common.ask(f"{root}/api/v1/statuses/{urllib.parse.quote(str(request['undo']['status']))}", "DELETE", headers=common.bearer())
    return {"done": True}


def check(request):
    root, _ = common.root(common.figures_of(request["location"])[1])
    me = common.told(f"{root}/api/v1/accounts/verify_credentials", headers=common.bearer())
    common.told(f"{root}/api/v1/accounts/{me['id']}/statuses?limit=1", headers=common.bearer())   # without the right to read them no reply can be sent
    return {"as": str(me["acct"])}


common.serve(read=read, act=act, find=find, undo=undo, figures=figures, check=check)
