# SPDX-License-Identifier: AGPL-3.0-only
"""A source: a repository's open issues at GitHub, the newest changes first. Location: https://api.github.com/repos/<owner>/<name>.
A public repository needs no key; a private one a token that can read its issues. Without a key GitHub answers
this computer's address 60 times an hour in all: Nyx refuses a job that reads this source more often than hourly without one."""
import common


def read(request):
    listed = common.told(request["location"].rstrip("/") + "/issues?state=open&sort=updated&per_page=50", headers={"Accept": "application/vnd.github+json", **common.bearer()})
    found = []
    for one in listed:
        if "pull_request" in one:   # the same list holds pull requests, which are not feedback
            continue
        labels = ", ".join(label["name"] for label in one.get("labels", []) if isinstance(label, dict))
        text = f"#{one['number']} {one['title']}\nby {(one.get('user') or {}).get('login', '')}" + (f", labelled {labels}" if labels else "") + f"\n{one.get('html_url', '')}\n\n{one.get('body') or ''}"
        found.append({"id": f"{one['number']}@{one.get('updated_at', '')}", "text": text[:20_000], "at": one.get("updated_at", "")})
    return {"items": found}


common.serve(read=read)
