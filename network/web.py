# SPDX-License-Identifier: AGPL-3.0-only
"""A source: one page. Its words are one item, new each time they change. Location: the page's address."""
import common


def read(request):
    words = common.plain(common.ask(request["location"], headers={"Accept": "text/html, text/plain, */*"}).decode("utf-8", "replace"))
    return {"items": [{"id": common.digest(words), "text": words[:200_000]}]}   # named by its words: markup that changes with every visit makes nothing new


common.serve(read=read)
