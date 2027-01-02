# SPDX-License-Identifier: AGPL-3.0-only
"""Words found again in what Nyx keeps: the tasks, changes, posts and reports of an application, what its owner asked, and the talk with its chief. See docs/DESIGN.md, section 6.

    search.found(home, "late invoice", app="shop")     # the newest first, each with the line where the words are

It reads Nyx's own record on this computer: no engine is asked, no network, and nothing is changed. All the words typed have to
be in a thing, in any order. Capital letters and accents make no difference, and a word is found inside a longer one, so that one
of a language that puts no space between its words is found too."""
import re
import unicodedata

import run
import service

KINDS = {"task": "Tasks and plans", "change": "Changes", "post": "Posts and replies", "report": "Reports and issues", "asked": "What you asked", "talk": "The talk with the chief"}
ONE = {"task": "Task", "change": "Change", "post": "Post", "report": "Report", "asked": "You asked", "talk": "Chat"}   # what a single one of each is called
OF = {"item": "task", "pull-request": "change", "report": "report", "issue": "report"}   # a draft is one of a post, and any other kind of item is one of an application's outputs, and takes effect outside
MOST = 50       # of what was found that is shown, the newest
LONGEST = 200   # characters of what is typed
LINE = 160      # characters of the line that is shown
OUTSIDE = "made from what others wrote"   # beside what an engine wrote of a stranger's words
NO_WORDS = {"branch", "commit", "tested", "base", "for", "alone", "sha256"}   # fields that hold a number or a name of Nyx's own, and no words


def plain(text):
    """Words as they are compared: small letters, without accents. The marks that stand for an accent are those a letter is parted into here."""
    return text.lower() if text.isascii() else re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFKD", text)).casefold()


def texts(value):
    """Every text an item's content holds."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for name, one in value.items():
            if name not in NO_WORDS:
                yield from texts(one)
    elif isinstance(value, list):
        for one in value:
            yield from texts(one)


def spots(line, wanted):
    """Where these words stand in a line: [(from, to)], in order and apart."""
    letters = [(letter, at) for at, mark in enumerate(line) for letter in plain(mark)]
    whole, held = "".join(letter for letter, _ in letters), set()
    for word in wanted:
        start = whole.find(word)
        while start >= 0:
            held.update(at for _, at in letters[start:start + len(word)])
            after = letters[start + len(word) - 1][1] + 1
            while after < len(line) and unicodedata.combining(line[after]):   # an accent that stands behind its letter belongs to it
                held.add(after)
                after += 1
            start = whole.find(word, start + len(word))
    found = []
    for at in sorted(held):
        if found and found[-1][1] == at:
            found[-1][1] = at + 1
        else:
            found.append([at, at + 1])
    return [tuple(one) for one in found]


def line_of(text, wanted):
    """The line that holds the most of these words, the first of them, cut around the words where it is long."""
    line = " ".join(max(text.splitlines(), key=lambda one: sum(word in plain(one) for word in wanted), default="").split())
    if len(line) <= LINE:
        return line
    first = next((at for at, _ in spots(line, wanted)), 0)
    start = max(0, first - LINE // 3)
    start = start and (line.find(" ", start, first) + 1 or start)   # behind a whole word, where there is one
    return ("…" if start else "") + line[start:start + LINE].strip() + ("…" if start + LINE < len(line) else "")


def found(home, words, app=None, kind="", most=MOST):
    """What holds these words: {"words", "app", "kind", "found": how many, "shown": the newest `most` of them, "gone": how many items hold no words any more, "days": how long those are kept, "unread": what could not be looked through}.
    Each has "app", "kind", one of KINDS, "id", "title", "at", "stands", "line", where the words are, "by", who wrote that line where it was somebody outside, and "outside", whether it was made from such words. With `app`, of that
    application alone; a name nothing is known by raises service.Unlisted, and so does a kind there is none of."""
    import chief, hearing   # here, not at the top: they read modules that read the service
    if kind and kind not in KINDS:
        raise service.Unlisted(f"there is no kind {kind[:40]!r} to search; the kinds are: {', '.join(KINDS)}")
    apps = service.chosen(home, app)
    wanted, hits, unread, st = list(dict.fromkeys(plain(words[:LONGEST]).split())), [], [], home.state()
    def look(text):
        held = plain(text)
        return bool(wanted) and all(word in held for word in wanted)
    try:
        items, gone = st.contents(app) if not kind or kind in {*OF.values(), "post"} else [], 0
        for item in items:
            of = OF.get(item["kind"], "post")
            if kind in ("", of):
                if item["content"].get("forgotten") is True:
                    gone += 1
                elif look(text := "\n".join(texts(item["content"]))):
                    hits.append((item["changed"], of, item, text))
        asks = st.asks(app=app) if kind in ("", "asked") else []
        hits += [(one["at"], "asked", one, one["text"]) for one in asks if look(one["text"])]
        for name in (apps if app is None else [app]) if kind in ("", "talk") else ():
            try:
                hits += [(turn["at"], "talk", turn | {"app": name}, text) for turn in chief.turns(home, name) if look(text := f"{turn['words']}\n{turn['answer']}")]
            except chief.Refused as error:
                unread.append(f"{name}: {error.why}")
        hits.sort(key=lambda hit: -hit[0])
        kept, shown = {about.removeprefix("owners/") for about, _ in st.said_under("owners/")}, []
        for at, of, one, text in hits[:most]:
            line, by, outside = line_of(text, wanted), "", False
            if of == "asked":
                input = f"owner/{one['id']}"
                title = one["text"]
                stands = "set aside" if (st.stuck(one["app"], one["job"], input) or {}).get("aside") else "waiting" if st.unseen(one["app"], one["job"], [input]) else "taken up"
            elif of == "talk":
                title, stands = one["words"], "answered" if one["ended"] == "answered" else "not answered"
            else:
                whom, outside = hearing.whom(home, one, st), "U" in one["marks"]
                title, stands = f"Reply to {whom}" if whom else service.title(one).removeprefix(f"{one['job']}: ") or one["kind"], service.ended_as(one)
                if one["id"] in kept and line == line_of(str(one["content"].get("report", "")), wanted):   # word for word what somebody wrote
                    who = hearing.WRITER.match(str(one["content"]["report"]))
                    by = who[1] if who else "somebody"
            shown.append({"app": one["app"], "kind": of, "id": one["id"], "title": " ".join(title.split()), "at": at, "stands": stands, "line": line, "by": by, "outside": outside})
    finally:
        st.db.close()
    return {"words": " ".join(words[:LONGEST].split()), "app": app or "", "kind": kind, "found": len(hits), "shown": shown, "gone": gone, "days": run.KEEP_DAYS, "unread": unread}


def told(answer):
    """What is said over and under what was found, for the page and a terminal alike: (how many there are, or what can be searched, [what could not be])."""
    parts, left = [name[0].lower() + name[1:] for name in ([KINDS[answer["kind"]]] if answer["kind"] else KINDS.values())], []
    if not answer["words"]:
        head = f"Words are looked for in: {', '.join(parts)}. Everything stays on this computer."
    elif not answer["found"]:
        head = f"Nothing was found in: {', '.join(parts)}."
    else:
        head = f"{answer['found']} found" + (f". The newest {len(answer['shown'])} are shown; one word more finds fewer." if answer["found"] > len(answer["shown"]) else ", the newest first." if answer["found"] > 1 else ".")
    if answer["gone"]:
        left.append(f"{answer['gone']} closed item{' is' if answer['gone'] == 1 else 's are'} not searched: words made from what others wrote, or from private data, are kept for {answer['days']} days.")
    if answer["kind"] in ("", "talk"):
        left.append(f"The talk with the chief is kept for {answer['days']} days.")
    return head, left + [f"Not searched: {one}." for one in answer["unread"]]


def says_more(one, title, wanted):
    """Does the line of one that was found say more than its title as it is shown? Not where the title is how the line begins and has the words in it."""
    return bool(one["by"]) or not one["line"].startswith(title.rstrip("…").rstrip()) or not all(word in plain(title) for word in wanted)


def lines(answer):
    """The same for a terminal, where nothing from outside is acted on."""
    import time
    one_line, (head, left) = service.plain_line, told(answer)
    said = [head]
    for one in answer["shown"]:
        number = {"asked": f"ask/{one['id'][:8]}", "talk": "chat"}.get(one["kind"], one["id"][:8])
        said.append(f"{number:<12}  {time.strftime('%Y-%m-%d %H:%M', time.localtime(one['at']))}  {one['app']} · {ONE[one['kind']]} · {one['stands']}   {one_line(service.nyx.shortly(one['title'], 80))}")
        if says_more(one, service.nyx.shortly(one["title"], 80), plain(answer["words"]).split()) or one["outside"]:
            said.append("              " + (f"{one_line(one['by'])} wrote: " if one["by"] else "") + one_line(one["line"]) + (f"   ({OUTSIDE})" if one["outside"] and not one["by"] else ""))
    return said + left
