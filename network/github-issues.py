# SPDX-License-Identifier: AGPL-3.0-only
"""A source: a repository's open issues at GitHub, the newest changes first. Location: https://api.github.com/repos/<owner>/<name>.
The 300 entries that changed last are read, and when more are open that is said. Left out are pull requests, which the
same list holds, and what Nyx itself opened, known by its mark.
A public repository needs no key; a private one a token that can read its issues. Without a key GitHub answers
this computer's address 60 times an hour in all: Nyx refuses a job that reads this source more often than hourly without one."""
import json

import common

PAGES, EACH = 3, 100    # pages asked for at most, and the entries of one, the most the code host gives
MOST = 20_000_000       # bytes read of one page: a hundred long issues are more than other answers are
MARK = "<!-- nyx:"      # what Nyx leaves in everything it opens


def read(request):
    asked, listed, more = f"{request['location'].rstrip('/')}/issues?state=open&sort=updated&per_page={EACH}", {}, False
    for page in range(1, PAGES + 1):
        answer, headers = common.answered(f"{asked}&page={page}", headers={"Accept": "application/vnd.github+json", **common.bearer()}, most=MOST)
        for one in json.loads(answer):
            listed.setdefault(one["number"], one)   # one that changed while the pages were read may be on two of them
        more = any('rel="next"' in link for link in headers.get_all("Link") or [])
        if not more:
            break
    found = []
    for one in listed.values():
        if "pull_request" in one or MARK in (one.get("body") or ""):   # neither is feedback
            continue
        labels = ", ".join(label["name"] for label in one.get("labels", []) if isinstance(label, dict))
        text = f"#{one['number']} {one['title']}\nby {(one.get('user') or {}).get('login', '')}" + (f", labelled {labels}" if labels else "") + f"\n{one.get('html_url', '')}\n\n{one.get('body') or ''}"
        found.append({"id": f"{one['number']}@{one.get('updated_at', '')}", "text": text[:20_000], "at": one.get("updated_at", "")})
    return {"items": found, **({"more": f"only the {PAGES * EACH} entries that changed last were read, and more are open"} if more else {})}


common.serve(read=read)
