# SPDX-License-Identifier: AGPL-3.0-only
"""A source: an RSS or Atom feed. Each entry is one item, the first 100 of them. Location: the feed's address.
A name counts only with its namespace, so a picture's title is not taken for its entry's. An entry's text is the whole of
it where the feed carries that, else its summary. Of a feed longer than one answer the entries that came whole are read,
and what was left unread is said."""
import re
import xml.etree.ElementTree

import common

ENTRIES = 100
HOMES = ("", "{http://purl.org/rss/1.0/}", "{http://www.w3.org/2005/Atom}", "{http://purl.org/atom/ns#}")   # where the names of a feed's own parts live, beside the namespace its entries are in
ENCODED, DATE = "{http://purl.org/rss/1.0/modules/content/}encoded", "{http://purl.org/dc/elements/1.1/}date"
BREAKS = ("p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6")


def parts(entry, *names):
    """An entry's own parts of these names, in the order of the names. One that carries its namespace is looked for as it is."""
    for name in names:
        tags = (name,) if name.startswith("{") else tuple(home + name for home in (*HOMES, entry.tag.rpartition("}")[0] + "}"))
        yield from (part for part in entry if part.tag in tags)


def said(entry, *names):
    """The first of these parts that says something, as it is written."""
    return next((text for part in parts(entry, *names) if (text := (part.text or "").strip())), "")


def walked(node):
    name = node.tag.rsplit("}", 1)[-1].lower() if isinstance(node.tag, str) else "script"   # a comment has no name, and says nothing either
    if name in ("script", "style"):
        return ""
    return (node.text or "") + "".join(walked(child) + (child.tail or "") for child in node) + ("\n" if name in BREAKS else "")


def words(node):
    """What a part says, without markup: written as text, or as elements of its own, as xhtml is."""
    try:
        return re.sub(r"[ \t]+", " ", walked(node)).strip() if len(node) else common.plain(node.text or "")
    except RecursionError:   # hundreds of elements within each other: its words, without their lines
        return " ".join(" ".join(node.itertext()).split())


def link(entry):
    """An entry's address: a link's text, as RSS has it, else the one Atom calls alternate, else any."""
    named = [part for part in parts(entry, "link") if part.get("href")]
    return said(entry, "link") or next((part.get("href") for part in [*(part for part in named if part.get("rel", "alternate") == "alternate"), *named]), "")


def read(request):
    data = common.ask(request["location"], headers={"Accept": "application/atom+xml, application/rss+xml, application/xml, text/xml, */*"})
    cut, parser = len(data) >= common.MOST, xml.etree.ElementTree.XMLPullParser(["end"])
    parser.feed(data)
    if not cut:   # a feed that came whole and is broken fails here
        parser.close()
    entries = [node for _, node in parser.read_events() if isinstance(node.tag, str) and node.tag.rpartition("}")[2] in ("item", "entry")]
    found = []
    for entry in entries[:ENTRIES]:
        title = next((words(part) if len(part) else (part.text or "").strip() for part in parts(entry, "title")), "")
        text = next((text for part in parts(entry, ENCODED, "content", "description", "summary") if (text := words(part))), "")
        address, short = link(entry), common.plain(said(entry, "description", "summary", "content"))   # it is known by its short text, whichever of them is shown
        found.append({"id": common.digest(f"{said(entry, 'guid', 'id') or address}\n{title}\n{short or text}"), "text": f"{title}\n{address}\n\n{text}"[:20_000],
                      "at": said(entry, "pubDate", "updated", "published", DATE)})
    more = [f"the feed is longer than {common.MOST} bytes, and what comes after them was not read"] if cut else []
    if len(entries) > ENTRIES:
        more.insert(0, f"{len(entries) - ENTRIES} entries after the first {ENTRIES} were not read")
    return {"items": found, **({"more": "; ".join(more)} if more else {})}


common.serve(read=read)
