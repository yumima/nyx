# SPDX-License-Identifier: AGPL-3.0-only
"""An account's figures at TikTok, through TikTok's own API and the access token of a sign-in that Nyx renews.

Location: https://open.tiktokapis.com/@<name>/figures, one item a day: how many follow the account, and for each of its
newest 20 videos how often it was seen, liked, answered and shared. Nothing else is read there, and nothing is sent:
TikTok takes no post of words alone.
Each request asks first whose sign-in it is, and one for another account than the location's ends there. `check` asks that
alone. TikTok can answer 200 with an error in it, which ends the program like any other.
"""
import re
import time

import common

SEEN = 20   # videos looked at: as many as the network lists at once


def told(url, method="GET", body=None):
    answer = common.told(url, method, body, common.bearer())
    error = answer.get("error") if isinstance(answer, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    if code != "ok":
        raise SystemExit(f"the network answered with the error {code}" if isinstance(code, str) and re.fullmatch(r"[a-z_]{1,40}", code) else "the network answered with an error")
    return answer


def me(request):
    """The account the token signs in as; the program ends when that is not the location's."""
    root, path = common.root(common.figures_of(request["location"])[1])
    user = told(f"{root}/v2/user/info/?fields=username,follower_count,following_count,likes_count,video_count")["data"]["user"]
    if user["username"].lower() != path.strip("/").lstrip("@").lower():
        raise SystemExit("the sign-in is for another account")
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
    return {"as": me(request)["username"]}


common.serve(read=read, check=check)
