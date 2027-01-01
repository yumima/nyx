# SPDX-License-Identifier: AGPL-3.0-only
"""One Facebook Page, through Meta's Graph API and a Page access token of the owner's own app.

Location: https://graph.facebook.com/<page id>, the Page's number. Only a Page: the interface lets no program post to a
personal profile or a group.
As a source it reads the comments on the posts the Page published in the last 14 days, the answers under them too, and
not what the Page wrote itself. Each comment is one item, and its first line names the comment to answer and its post.
https://graph.facebook.com/<page id>/figures reads the Page's figures, one item a day: how many follow it, and for each
of its latest posts how many reacted, commented and shared it. A count the network leaves out is left out.
As an output an effect is {"text": ..., "link": "<an address>", "reply_to": "<the comment's name>"}; link and reply_to may
be left out, and an answer has no link of its own. Without reply_to it is a post of the Page, with it an answer to that
comment. Undoing one deletes it.
`check` says which Page the token is for and when it runs out, refuses one that is not for this Page, that lacks a right
reading needs, or for an output posting and answering, naming each, or whose access to what people wrote is over, and changes nothing.
The token goes in the Authorization header, and never in an address.
"""
import contextlib
import json
import re
import time
import urllib.error
import urllib.parse

import common

VERSION = "v27.0"   # of the Graph API: each is answered for about two years
DAYS = 14           # as far back as a post's comments are read
POSTS = 100         # the newest posts whose comments are read
AT_ONCE = (25, 5, 1)   # posts asked for in one answer: fewer, once an answer with more of them was too large
LARGEST = 8_000_000   # bytes read of one answer: a busy Page's comments are more than other answers are
TOO_MUCH = 1        # the network's own number for a request that asks for too much data at once
COMMENTS, ANSWERS = 25, 10   # the newest comments read of one post, and the newest answers under one comment
ENOUGH = 20         # seconds after which no further answer is asked for: the seal gives a whole call 120
RIGHTS = ("pages_read_engagement", "pages_read_user_content")   # what reading needs, and no more: the last one shows what other people wrote
WRITES = ("pages_manage_posts", "pages_manage_engagement")   # what an output needs beside: to post, and to answer
SEEN = 50           # the newest posts or answers `find` looks at
TROUBLE = (1, 2)    # its numbers for a failure of its own: whether what was sent is there can't be told
LATER = (4, 10, 17, 32, 190, *range(200, 300), 368, 613, 80001)   # its numbers for what says nothing of the effect: too many requests, a token that ran out (190), a right it lacks (10 and the 200s), and a Page held back for a while (368)
BATCH = 50        # requests the network takes in one batch


class Refusal(Exception):
    """The network's refusal, in one line: its status, its own words and its own number for it, which is None when it gave none."""
    def __init__(self, why, status=0, number=None):
        super().__init__(why)
        self.status, self.number = status, number


class TooLarge(Exception):
    """An answer with more in it than the network gives, or than is read."""


def graph(root, path, method="GET", body=None, headers=None):
    """One request to the Graph API; its answer. A refusal raises Refusal, an answer that is too large TooLarge, any other failure raises as it is."""
    url = f"{root}/{VERSION}/{path}"
    try:
        data = common.answered(url, method, body, {**common.bearer(), **(headers or {})}, LARGEST + 1)[0]
    except urllib.error.HTTPError as error:
        try:
            answer = json.loads(error.read(common.MOST)).get("error")
        except Exception:   # no JSON, or it broke off: the status is known all the same
            answer = None
        answer = answer if isinstance(answer, dict) else {}
        number = answer.get("code") if isinstance(answer.get("code"), int) else None
        line = " ".join("".join(mark if mark.isprintable() else " " for mark in str(answer.get("message") or "")).split())
        line = "" if common.key() and common.key() in line else line[:120]
        if number == TOO_MUCH:
            raise TooLarge(f"the network answered {error.code}: it was asked for too much at once") from None
        raise Refusal(f"the network answered {error.code}" + (f", number {number}" if number is not None else "") + (f": {line}" if line else ""), error.code, number) from None
    if len(data) > LARGEST:
        raise TooLarge("the network's answer is larger than is read")
    return json.loads(data)


def page(request):
    """The network's address, the number of the Page a location names, and whether its figures are asked for."""
    asked, location = common.figures_of(request["location"])
    root, path = common.root(location)
    if not re.fullmatch(r"/[0-9]+/?", path):
        raise Refusal("a Page is named by its number: https://graph.facebook.com/<page id>")
    return root, path.strip("/"), asked


def query(**fields):
    return urllib.parse.urlencode(fields)


def total(one, edge):
    return ((one.get(edge) or {}).get("summary") or {}).get("total_count")


BROUGHT = "reactions.limit(0).summary(total_count),comments.limit(0).summary(total_count),shares"


def brought(post):
    return common.counts(reactions=total(post, "reactions"), comments=total(post, "comments"), shares=(post.get("shares") or {}).get("count"))


def read(request):
    root, me, asked = page(request)
    if asked:
        about = graph(root, f"{me}?" + query(fields="name,followers_count"))
        posts = graph(root, f"{me}/published_posts?" + query(limit=AT_ONCE[0], fields=f"id,message,created_time,{BROUGHT}")).get("data", [])
        lines = [f"figures of {about.get('name') or me} on {common.today()}", common.said(common.counts(followers=about.get("followers_count"))),
                 *(f"\npost {one['id']} of {str(one.get('created_time', ''))[:10]}: {common.said(brought(one))}\n{str(one.get('message') or '')[:200]}" for one in posts)]
        return {"items": [{"id": f"figures@{common.today()}", "at": common.today(), "text": "\n".join(lines)[:20_000]}]}
    shown = "id,message,created_time,from{id,name},permalink_url"
    fields = f"id,created_time,comments.order(reverse_chronological).limit({COMMENTS}){{{shown},comments.order(reverse_chronological).limit({ANSWERS}){{{shown}}}}}"
    oldest, began, items, unread, after = int(time.time()) - DAYS * 86400, time.monotonic(), [], [], ""
    recent = lambda post: (common.when(post.get("created_time")) or time.time()) >= oldest   # without a time it is read, not dropped
    sizes, asked_for = list(AT_ONCE), 0
    while asked_for < POSTS:
        if asked_for and time.monotonic() - began > ENOUGH:
            unread.append("older posts were not read in the time there is")
            break
        try:
            answer = graph(root, f"{me}/published_posts?" + query(limit=sizes[0], since=oldest, fields=fields, **({"after": after} if after else {})))
        except Exception as error:
            if isinstance(error, TooLarge) and len(sizes) > 1:   # a busy Page: the same posts, fewer at once
                sizes.pop(0)
                continue
            if not asked_for:
                raise
            unread.append("older posts could not be read")   # what was read is told
            break
        posts, asked_for = answer.get("data", []), asked_for + sizes[0]
        for post in filter(recent, posts):
            comments = post.get("comments") or {}
            for top in comments.get("data", []):
                under = top.get("comments") or {}
                for one in (top, *under.get("data", [])):
                    who = one.get("from") or {}
                    if str(who.get("id") or "") != me:   # what the Page wrote itself is nothing to answer
                        items.append({"id": str(one["id"]), "at": one.get("created_time", ""),
                                      "text": f"comment {top['id']} on post {post['id']} by {' '.join(str(who.get('name') or 'someone').split())}, {one.get('permalink_url', '')}\n\n{one.get('message') or ''}"[:20_000]})   # an answer under a comment is answered under that comment too
                if "next" in (under.get("paging") or {}):
                    unread.append("older answers under a comment were not read")
            if "next" in (comments.get("paging") or {}):
                unread.append("older comments on a post were not read")
        paging = answer.get("paging") or {}
        after = (paging.get("cursors") or {}).get("after")
        if "next" not in paging or not all(map(recent, posts)):   # `next` itself is never followed: it is an address with the token in it
            break
        if not after:
            unread.append("older posts could not be read")
            break
    else:
        unread.append(f"posts older than the newest {POSTS} were not read")
    return {**({"more": "; ".join(dict.fromkeys(unread))} if unread else {}), "items": items}


def day(moment):
    return time.strftime("%Y-%m-%d", time.gmtime(moment))


def check(request):
    root, me, _ = page(request)
    whose = graph(root, "me?" + query(fields="id,name"))
    if str(whose.get("id")) != me:
        raise Refusal(f"the token is for {whose.get('id')}, not for the Page {me}")
    asked = f"{VERSION}/debug_token?" + query(input_token=common.key())   # inside the body of a batch, so that the token is in no address
    (answer,) = common.told(f"{root}/", "POST", {"batch": [{"method": "GET", "relative_url": asked}], "include_headers": False}, common.bearer())
    told = json.loads(answer["body"]).get("data") if isinstance(answer, dict) and answer.get("code") == 200 else None
    if not isinstance(told, dict) or not isinstance(told.get("scopes"), list):
        raise Refusal("the network did not say what the token may do")
    if told.get("is_valid") is not True or told.get("type") != "PAGE":
        raise Refusal("the token is no valid Page access token")
    elsewhere = {one.get("scope") for one in told.get("granular_scopes") or [] if one.get("target_ids") and me not in map(str, one["target_ids"])}   # given for other Pages only
    missing = [right for right in (*RIGHTS, *(WRITES if request.get("acts") else ())) if right not in told["scopes"] or right in elsewhere]
    if missing:
        raise Refusal(f"the token lacks {', '.join(missing)}")
    ends, reads = told.get("expires_at"), told.get("data_access_expires_at")
    if isinstance(reads, int) and 0 < reads < time.time():
        raise Refusal(f"the token's access to what people wrote ended on {day(reads)}: authorize the app again, and make a new one")
    note = "when its token runs out is not known" if not isinstance(ends, int) else f"its token runs out on {day(ends)}" if ends else "its token has no end date"
    return {"as": me, "note": " ".join(str(whose.get("name") or "a Page").split())[:60] + "; " + note + (f"; it reads what people wrote until {day(reads)}" if isinstance(reads, int) and reads else "")}


def figures(request):
    """What became of effects sent through this Page: for each, by what undoing it needs, its figures; None for one that
    can't be read. Many are asked for in one request, and none after ENOUGH seconds."""
    began, (root, _, _) = time.monotonic(), page(request)
    asked = [f"{VERSION}/{named(how['comment'])}?" + query(fields="like_count,comment_count") if "comment" in how else f"{VERSION}/{named(how['post'])}?" + query(fields=BROUGHT) for how in request["of"]]
    answers = []
    while len(answers) < len(asked):
        some = asked[len(answers):][:BATCH]
        try:
            told = common.told(f"{root}/", "POST", {"batch": [{"method": "GET", "relative_url": one} for one in some], "include_headers": False}, common.bearer()) if time.monotonic() - began < ENOUGH else []
        except Exception:   # these are unknown, and the others are still read
            told = []
        answers += told if isinstance(told, list) and len(told) == len(some) else [None] * len(some)
    return {"figures": [figure(how, answer) for how, answer in zip(request["of"], answers)]}


def figure(how, answer):
    """The figures one answer of a batch holds, or None: deleted there, or not answered."""
    try:
        one = json.loads(answer["body"]) if answer["code"] == 200 else None
        return one and (common.counts(likes=one.get("like_count"), replies=one.get("comment_count")) if "comment" in how else brought(one))
    except (TypeError, KeyError, ValueError, AttributeError):
        return None


def named(name):
    """The name of a post or a comment, which is numbers joined by lines; anything else would be another address."""
    if not re.fullmatch(r"[0-9]+(?:_[0-9]+)*", str(name)):
        raise Refusal("a post or a comment there is named by numbers, such as 122_456")
    return str(name)


@contextlib.contextmanager
def before():
    """Around what `act` does before the request that sends its effect: whatever fails there, it is certain that nothing was sent."""
    try:
        yield
    except common.Unfit:
        raise
    except Refusal as error:
        raise common.Unfit(str(error), error.number in (*LATER, *TROUBLE) or error.status in (408, *common.PASSING) or error.status >= 500) from None
    except Exception as error:
        raise common.Unfit(f"the network could not be asked: {type(error).__name__}", True) from None


def act(request):
    content = request["content"]
    text, link, to = common.words(content), content.get("link"), content.get("reply_to")
    if link and to:
        raise common.Unfit("an answer has no link of its own: put the address in its text")
    if link and not (isinstance(link, str) and re.fullmatch(r"https?://[^\s/]+\S*", link)):
        raise common.Unfit("the link is no address that begins with https:// or http://")
    with before():
        root, me, _ = page(request)
        if to:
            about = graph(root, f"{named(to)}?" + query(fields="id,can_comment,parent{id}"))
            if about.get("parent"):   # the network may put an answer to it somewhere else, where it could not be found again
                raise common.Unfit(f"what it answers is an answer itself: the comment it stands under is {named(about['parent'].get('id'))}")
            if about.get("can_comment") is not True:   # a post has no such field, and the network refuses the question
                raise common.Unfit("the comment it answers can't be answered")
        one = common.picture(request)
        if one is not None and (to or link):
            raise common.Unfit("a post with a picture there has no link of its own and answers nothing: put the address in its text")
    path = f"{named(to)}/comments" if to else f"{me}/photos" if one else f"{me}/feed"
    data, kind = common.form("source", one, caption=text, alt_text_custom=one["shows"]) if one else ({"message": text, **({"link": link} if link else {})}, {})
    try:
        made = graph(root, path, "POST", data, kind)
    except Refusal as error:
        if getattr(error.__context__, "url", None) != f"{root}/{VERSION}/{path}":   # the HTTP error it was made from: an address it was led on to says nothing of what was sent
            raise
        if error.number in LATER:
            raise common.Unfit(str(error), True) from None
        if 400 <= error.status < 500 and error.status != 408 and error.number not in TROUBLE:
            raise common.Unfit(str(error), error.status in common.PASSING) from None
        raise   # it may be there: unknown
    return {"done": True, **where(named(made["post_id"] if one else made["id"]), to)}


def where(name, to):
    return {"ref": f"https://www.facebook.com/{name}", "undo": {"comment" if to else "post": name}}


def find(request):
    root, me, _ = page(request)
    content = request["content"]
    text, link, to = common.words(content), content.get("link"), content.get("reply_to")
    if to:
        answer = graph(root, f"{named(to)}/comments?" + query(order="reverse_chronological", limit=SEEN, fields="id,message,created_time,from{id}"))
    else:
        answer = graph(root, f"{me}/published_posts?" + query(limit=SEEN, fields="id,message,created_time,attachments{unshimmed_url}"))
    posts = [{"at": common.when(one.get("created_time")), "post": one} for one in answer.get("data", [])]
    author = lambda one: str((one.get("from") or {}).get("id") or "")
    leads = lambda one: [part.get("unshimmed_url") for part in (one.get("attachments") or {}).get("data", [])]
    same = lambda one: common.close(str(one["post"].get("message") or ""), text)
    fits = lambda one: same(one) and (author(one["post"]) == me if to else True if content.get("picture") else link in leads(one["post"]) if link else all(str(lead) in text for lead in leads(one["post"])))
    doubt = lambda one: same(one) and (not to or not author(one["post"])) and not fits(one)   # the same words, but whose they are or where they lead can't be told
    whole = "next" not in (answer.get("paging") or {})   # the network may answer with fewer than were asked for and have more
    found = common.sought(request, posts, fits, len(posts) + 1 if whole else len(posts))
    if "post" in found:
        return {"found": True, **where(named(found["post"]["id"]), to)}
    return {} if common.sought(request, posts, doubt, len(posts) + 1).get("post") else found


def undo(request):
    root, _, _ = page(request)
    how = request["undo"]
    return {"done": graph(root, named(how.get("comment") or how.get("post")), "DELETE").get("success") is True}


common.serve(read=read, act=act, find=find, undo=undo, figures=figures, check=check)
