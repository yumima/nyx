# SPDX-License-Identifier: AGPL-3.0-only
"""An account at TikTok, its figures read and photos put in its inbox as a draft, through TikTok's own API and the
access token of a sign-in that Nyx renews.

Location: https://open.tiktokapis.com/@<name>/figures, one item a day: how many follow the account, and for each of its
newest 20 videos how often it was seen, liked, answered and shared. Nothing else is read there.
Reading and sending ask first whose sign-in it is, and one for another account than the location's ends there. `check` asks that,
and for an output whether a draft may be put there. TikTok can answer 200 with an error in it, which ends the reading like any other.
As an output an effect is {"text": ..., "photos": [https addresses], "title": ...}; title may be left out. TikTok fetches
the photos itself, JPEG or WebP, from a domain or address prefix the owner verified for their app, and follows no redirect. The draft
waits in the inbox of TikTok's own app, and only the owner posts it: nothing here does, and nothing takes the draft back.
"""
import re
import time
import urllib.error

import common

SEEN = 20   # videos looked at: as many as the network lists at once
PHOTOS, TITLE, WORDS = 35, 90, 4000   # the most of one draft: its photos, and the length of its title and of its text as `size` counts them
PASSES = ("access_token_invalid", "scope_not_authorized", "rate_limit_exceeded", "reached_active_user_cap", "spam_risk_too_many_pending_share",
          "spam_risk_too_many_posts", "app_version_check_failed", "url_ownership_unverified")   # refusals that say nothing against the post


def word(text):
    """A word of the network's own, such as the name of an error; "" for anything else."""
    return text if isinstance(text, str) and re.fullmatch(r"[a-z_]{1,60}", text) else ""


def named(answer):
    """The code of the error an answer holds, "ok" where all went well; None when it holds none."""
    error = answer.get("error") if isinstance(answer, dict) else None
    return error.get("code") if isinstance(error, dict) else None


def told(url, method="GET", body=None, wrong=SystemExit):
    answer = common.told(url, method, body, common.bearer())
    code = named(answer)
    if code != "ok":
        raise wrong(f"the network answered with the error {word(code)}" if word(code) else "the network answered with an error")
    return answer


def me(request, wrong=SystemExit):
    """The account the token signs in as; raises `wrong` when that is not the location's."""
    root, path = common.root(common.figures_of(request["location"])[1])
    user = told(f"{root}/v2/user/info/?fields=username,follower_count,following_count,likes_count,video_count", wrong=wrong)["data"]["user"]
    if user["username"].lower() != path.strip("/").lstrip("@").lower():
        raise wrong("the sign-in is for another account")
    return user


def day(at):
    return time.strftime("%Y-%m-%d", time.gmtime(at)) if type(at) is int else "a day not given"


def read(request):
    if not common.figures_of(request["location"])[0]:
        raise SystemExit("only the figures of an account are read there")
    user, (root, _) = me(request), common.root(request["location"])
    found = told(f"{root}/v2/video/list/?fields=id,create_time,title,share_url,view_count,like_count,comment_count,share_count", "POST", {"max_count": SEEN})["data"]
    brought = lambda one: common.counts(views=one.get("view_count"), likes=one.get("like_count"), comments=one.get("comment_count"), shares=one.get("share_count"))
    lines = [f"figures of {user['username']} on {common.today()}",
             common.said(common.counts(followers=user.get("follower_count"), following=user.get("following_count"), likes=user.get("likes_count"), videos=user.get("video_count"))),
             *(f"\nvideo {one['id']} of {day(one.get('create_time'))}, {one.get('share_url') or ''}: {common.said(brought(one))}\n{(one.get('title') or '')[:200]}" for one in found.get("videos") or [])]
    return {**({"more": f"videos older than the newest {SEEN} were not read"} if found.get("has_more") else {}),
            "items": [{"id": f"figures@{common.today()}", "at": common.today(), "text": "\n".join(lines)[:20_000]}]}


def check(request):
    """Whose sign-in it is; for an output also whether it may put a draft there, which asking after a draft nobody made tells."""
    who = me(request)["username"]
    if request.get("acts") and posting(request, "status/fetch", {"publish_id": "none"})[1] == "scope_not_authorized":
        raise SystemExit("the network answered with the error scope_not_authorized")
    return {"as": who}


def size(text):
    """How long a text is as TikTok counts it: in UTF-16, where most emoji are 2."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def posting(request, path, body):
    """One request about a draft: (what it answered, "") or, refused for certain, (None, the network's word for why). Any other failure raises as it is. The network's message is never repeated."""
    url = common.root(request["location"])[0] + "/v2/post/publish/" + path + "/"
    try:
        answer = common.told(url, "POST", body, common.bearer())
    except urllib.error.HTTPError as error:
        if not 400 <= error.code < 500 or error.code == 408 or error.url != url:   # an address it was led on to says nothing of what was sent
            raise
        return None, word(named(common.body(error))) or str(error.code)
    code = named(answer)
    return (answer.get("data"), "") if code in (None, "ok") else (None, word(code) or "an error with no name")


def act(request):
    content = request["content"]
    text, title, photos = common.words(content), content.get("title", ""), content.get("photos")
    if content.get("reply_to"):
        raise common.Unfit("photos at TikTok answer nothing: leave reply_to out")
    if not isinstance(title, str) or size(title) > TITLE:
        raise common.Unfit(f"a title there is a text of at most {TITLE} characters")
    if size(text) > WORDS:
        raise common.Unfit(f"a text there is at most {WORDS} characters, and this one has {size(text)} with its disclosure line")
    if not isinstance(photos, list) or not 1 <= len(photos) <= PHOTOS or not all(isinstance(one, str) and re.fullmatch(r"https://[^\s/@]+/\S+", one) for one in photos):
        raise common.Unfit(f"a draft there has 1 to {PHOTOS} photos, each the https address of a picture with no sign-in in it")
    with common.before(common.bearer()):
        me(request, lambda why: common.Unfit(why, True))
    data, refusal = posting(request, "content/init", {"media_type": "PHOTO", "post_mode": "MEDIA_UPLOAD", "post_info": {"title": title.strip(), "description": text},
                                                      "source_info": {"source": "PULL_FROM_URL", "photo_images": photos, "photo_cover_index": 0}})
    if refusal:
        raise common.Unfit(f"TikTok refused it: {refusal}" + (": the photos must lie at a domain you verified for your app there" if refusal == "url_ownership_unverified" else ""), refusal in (*PASSES, "401", "403", "429"))
    return {"taken": data["publish_id"]}


def find(request):
    """What became of a draft TikTok took, by its publish id. Without one it can't be told: TikTok lists no drafts."""
    if not request.get("taken"):
        return {}
    data, refusal = posting(request, "status/fetch", {"publish_id": request["taken"]})
    if refusal in ("invalid_publish_id", "token_not_authorized_for_specified_publish_id"):
        return {}
    if refusal:
        raise common.Unfit(f"TikTok does not say what became of it: {refusal}", True)
    stands = data.get("status")
    if stands in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE"):
        return {"found": True, "ref": f"TikTok inbox: {request['taken']}", "undo": None}
    if stands in ("PROCESSING_DOWNLOAD", "PROCESSING_UPLOAD"):
        return {"taken": request["taken"]}
    if stands == "FAILED":
        raise common.Unfit("TikTok gave it up: " + (word(data.get("fail_reason")) or "no reason given"))
    return {}


common.serve(read=read, act=act, find=find, check=check)
