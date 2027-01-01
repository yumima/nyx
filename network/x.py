# SPDX-License-Identifier: AGPL-3.0-only
"""An account at X, through X's own API and the access token of a sign-in that Nyx renews.

Location: https://api.x.com/@<name>.
As a source it reads what mentions the account in the last 14 days, the newest 50 posts of it and no more, because X
charges for each post read. Each is one item, and its first line names the post, for a reply. The account's own are left out.
https://api.x.com/@<name>/figures reads the account's figures, one item a day: how many follow it, and for each of its
latest posts how many answered, reposted, quoted and liked it.
As an output an effect is {"text": ..., "reply_to": "<the post's id>"}; reply_to may be left out. The picture Nyx gives
with it is put up first, with what it shows in words, which needs the right media.write. A text is at most 280
characters as X counts them: an address is 23, and an emoji and most letters outside the European scripts are 2. Undoing a post deletes it.
Each request but `figures` and `undo` asks first whose sign-in it is, and one for another account than the location's ends there.
`check` asks that alone, and changes nothing.
"""
import base64
import html
import re
import time
import urllib.error
import urllib.parse

import common

SEEN = 50       # posts looked at, at most
DAYS = 14       # as far back as a mention is new work
LONGEST = 280   # characters of one post, as common.weighed counts them
ANOTHER = "the sign-in is for another account"
PASSING = ("missing-scopes", "client-forbidden", "unsupported-authentication", "credits-depleted", "spend-cap-reached", "usage-capped", "user-suspended")   # what X names a 403 that is of the app or the account, and not of the post
NAME = re.compile(r"(?<!\w)@\w+")
REWRITTEN = re.compile(r"https?://|\w\.[^\W\d_]{2}|@\w")   # what X may write its own way in a text: an address, also one without its https://, and a name


def me(request, wrong=SystemExit):
    """The network's address and the account the token signs in as; raises `wrong` when that is not the location's."""
    root, path = common.root(common.figures_of(request["location"])[1])
    account = common.told(f"{root}/2/users/me?user.fields=public_metrics", headers=common.bearer())["data"]
    if account["username"].lower() != path.strip("/").lstrip("@").lower():
        raise wrong(ANOTHER)
    return root, account


def listed(root, account, what, **fields):
    """One page of the account's posts, or of what mentions it. An answer with errors in the place of posts is none: it doesn't say that there are none."""
    query = urllib.parse.urlencode({"max_results": SEEN, **{name.replace("_fields", ".fields"): value for name, value in fields.items()}})
    answer = common.told(f"{root}/2/users/{urllib.parse.quote(str(account['id']), safe='')}/{what}?{query}", headers=common.bearer())
    if "data" not in answer and answer.get("errors"):
        raise SystemExit("the network answered with errors and no posts")
    return answer


def unread(answer):
    """Has the network more than it answered with?"""
    return bool((answer.get("meta") or {}).get("next_token"))


def words(post):
    """A post's text, whole where it is a long one."""
    return (post.get("note_post") or {}).get("text") or post.get("text") or ""


def address(username, id):
    return f"https://x.com/{username}/status/{id}"


def brought(metrics):
    return common.counts(replies=metrics.get("reply_count"), reposts=metrics.get("repost_count"), quotes=metrics.get("quote_count"), likes=metrics.get("like_count"))


def figures(request):
    """What became of effects sent through this account: for each, by what undoing it needs, its figures; None for one that is missing."""
    root, _ = common.root(request["location"])
    ids, known = [str(how["post"]) for how in request["of"]], {}
    for start in range(0, len(ids), 100):   # as many as the network answers for at once
        asked = ",".join(urllib.parse.quote(id, safe="") for id in ids[start:start + 100])
        found = common.told(f"{root}/2/tweets?ids={asked}&post.fields=public_metrics", headers=common.bearer()).get("data") or []
        known |= {str(one["id"]): brought(one.get("public_metrics") or {}) for one in found}
    return {"figures": [known.get(id) for id in ids]}


def read(request):
    root, account = me(request)
    if common.figures_of(request["location"])[0]:
        about, name = account.get("public_metrics") or {}, account["username"]
        posts = listed(root, account, "tweets", exclude="retweets", post_fields="created_at,entities,note_post,public_metrics").get("data") or []
        lines = [f"figures of {name} on {common.today()}", common.said(common.counts(followers=about.get("followers_count"), following=about.get("following_count"), posts=about.get("post_count"))),
                 *(f"\npost {one['id']} of {str(one.get('created_at', ''))[:10]}, {address(name, one['id'])}: {common.said(brought(one.get('public_metrics') or {}))}\n{as_written(one)[:200]}" for one in posts)]
        return {"items": [{"id": f"figures@{common.today()}", "at": common.today(), "text": "\n".join(lines)[:20_000]}]}
    since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - DAYS * 86400))
    answer = listed(root, account, "mentions", start_time=since, post_fields="created_at,entities,note_post", expansions="author_id", user_fields="username")
    names = {str(one["id"]): one["username"] for one in (answer.get("includes") or {}).get("users") or []}
    items = []
    for one in answer.get("data") or []:
        author = str(one.get("author_id") or "")
        if author != str(account["id"]):   # what the account wrote itself is nothing to answer
            items.append({"id": str(one["id"]), "at": one.get("created_at", ""),
                          "text": f"post {one['id']} by {names.get(author, 'someone')}, {address(names.get(author, 'i'), one['id'])}\n\n{as_written(one)}"[:20_000]})   # x.com/i/ leads to a post without its author's name
    return {**({"more": f"mentions older than the newest {SEEN} were not read"} if unread(answer) else {}), "items": items}   # no second page: each post read costs money


def sent(url, body, headers):
    """The one request that sends an effect. A refusal is certain, but for one that says a request may be under way or done
    already, which leaves unknown what became of it. A 403 that names neither the app nor what it may do is of the post
    itself, such as words said before or a post that takes no answer: it is final, for the same one would be refused each time."""
    try:
        return common.told(url, "POST", body, headers)
    except urllib.error.HTTPError as error:
        said = common.body(error)
        kind = str(said.get("type") or "").rpartition("/")[2] if isinstance(said, dict) else ""
        if 400 <= error.code < 500 and error.code not in (408, 409) and error.url == url and not kind.startswith("idempotency-"):
            raise common.Unfit(common.refused(error, headers, said or {}), kind in PASSING if error.code == 403 else error.code in (*common.PASSING, 402)) from None
        raise


def put_up(root, one):
    """Give X a picture and what it shows in words; the name X gives it, "" for none. A picture no post uses is seen by nobody, so what fails here sent nothing."""
    if one is None:
        return ""
    with common.given():
        made = common.told(f"{root}/2/media/upload", "POST", {"media": base64.b64encode(one["data"]).decode(), "media_category": "tweet_image"}, common.bearer())["data"]["id"]
    common.told(f"{root}/2/media/metadata", "POST", {"id": str(made), "metadata": {"alt_text": {"text": one["shows"]}}}, common.bearer())
    return str(made)


def act(request):
    content = request["content"]
    text = common.words(content)
    if common.weighed(text) > LONGEST:
        raise common.Unfit(f"a post there is at most {LONGEST} characters as X counts them, and this one has {common.weighed(text)} with its disclosure line")
    with common.before(common.bearer()):
        try:
            root, account = me(request, lambda why: common.Unfit(why, True))
        except urllib.error.HTTPError as error:
            if error.code == 402:   # the credits ran out: the effect is not at fault
                raise common.Unfit(common.refused(error, common.bearer()), True) from None
            raise
        media = put_up(root, common.picture(request))
    body = {"text": text, **({"media": {"media_ids": [media]}} if media else {}), **({"reply": {"in_reply_to_tweet_id": str(content["reply_to"])}} if content.get("reply_to") else {})}
    made = sent(f"{root}/2/tweets", body, {**common.bearer(), "Idempotency-Key": request["id"]})["data"]   # where X takes the key for this app, and within a day, a second one makes no second post; Nyx looks for the first before it sends again
    return {"done": True, **where(account, made["id"])}


def where(account, id):
    return {"ref": address(account["username"], id), "undo": {"post": str(id)}}


def as_written(post):
    """A post's text as it was sent: X puts an address of its own in the place of each, and escapes some marks."""
    text = html.unescape(words(post))   # first: an address may hold what looks like an escape
    for part in (post, post.get("note_post") or {}):
        for one in (part.get("entities") or {}).get("urls") or []:
            if one.get("url") and re.fullmatch(r"https://(?:x|twitter)\.com/\w+/status/\d+/photo/\d+", str(one.get("expanded_url") or "")):   # X puts one behind the words of a post with a picture
                text = text.replace(one["url"], "").rstrip()
            elif one.get("url") and one.get("expanded_url"):
                text = text.replace(one["url"], one["expanded_url"])
    return text


def find(request):
    root, account = me(request)
    text, parent = common.words(request["content"]), str(request["content"].get("reply_to") or "")
    answer = listed(root, account, "tweets", exclude="retweets", post_fields="created_at,entities,note_post", expansions="referenced_posts")
    def fits(one):
        answers = [str(other.get("id")) for other in one["post"].get("referenced_posts") or [] if other.get("type") == "replied_to"]
        if parent not in answers if parent else answers:
            return False
        said = as_written(one["post"])
        for _ in range(len(NAME.findall(said)) - len(NAME.findall(text)) if parent else 0):   # those X put before it
            said = re.sub(r"^\s*@\w+", "", said)
        return common.close(said, text)
    posts = [{"at": common.when(one.get("created_at")), "post": one} for one in answer.get("data") or []]
    found = common.sought(request, posts, fits, len(posts) if unread(answer) else SEEN)   # reposts are left out of a page after it is cut, so a short one may not be the last
    if "post" in found:
        return {"found": True, **where(account, found["post"]["id"])}
    return {} if REWRITTEN.search(text) or request["content"].get("picture") else found   # it may be there in X's own spelling: that can't be told


def undo(request):
    root, _ = common.root(request["location"])
    answer = common.told(f"{root}/2/tweets/{urllib.parse.quote(str(request['undo']['post']), safe='')}", "DELETE", headers=common.bearer())
    return {"done": (answer.get("data") or {}).get("deleted") is True}


def check(request):
    return {"as": me(request)[1]["username"]}


common.serve(read=read, act=act, find=find, undo=undo, figures=figures, check=check)
