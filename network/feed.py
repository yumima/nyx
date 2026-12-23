# SPDX-License-Identifier: AGPL-3.0-only
"""A source: an RSS or Atom feed. Each entry is one item. Location: the feed's address."""
import xml.etree.ElementTree

import common


def read(request):
    tree = xml.etree.ElementTree.fromstring(common.ask(request["location"], headers={"Accept": "application/atom+xml, application/rss+xml, application/xml, text/xml, */*"}))
    name = lambda node: node.tag.rsplit("}", 1)[-1]
    found = []
    for entry in tree.iter():
        if name(entry) not in ("item", "entry"):
            continue
        said = {}
        for part in entry:
            said.setdefault(name(part), (part.text or "").strip() or part.get("href", ""))
        title, link = said.get("title", ""), said.get("link", "")
        text = common.plain(said.get("description") or said.get("summary") or said.get("content") or "")
        at = said.get("pubDate") or said.get("updated") or said.get("published") or ""
        found.append({"id": common.digest(f"{said.get('guid') or said.get('id') or link}\n{title}\n{text}"), "text": f"{title}\n{link}\n\n{text}"[:20_000], "at": at})
    return {"items": found[:100]}


common.serve(read=read)
