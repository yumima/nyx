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
LONGEST = 200   # characters of what is typed that are looked for
WORDS = 10      # and words of it
LINE = 160      # characters of the line that is shown
OUTSIDE = "made from what others wrote"   # beside what an engine wrote of a stranger's words
NO_WORDS = {*service.TECHNICAL, "kind"}   # fields that hold a number, a path or a name of Nyx's own, and no words
OF_PICTURE = ("name", "shows")   # of a picture: what it is called and what it says it shows
AT_ONCE = 1000   # characters taken apart at once: a long run of accents, as a stranger may send, costs more than its length otherwise
ACCENTS = re.compile("[\u0300-\u036f]+")


def plain(text):
    """Words as they are compared: small letters, without accents. The marks that stand for an accent are those a letter is parted into here."""
    if text.isascii():
        return text.lower()
    text = ACCENTS.sub("", text)
    return "".join(ACCENTS.sub("", unicodedata.normalize("NFKD", text[at:at + AT_ONCE])) for at in range(0, len(text), AT_ONCE)).casefold()


def texts(value):
    """Every text an item's content holds."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for name, one in value.items():
            if name == "picture" and isinstance(one, dict):
                yield from texts({part: one[part] for part in OF_PICTURE if part in one})
            elif name not in NO_WORDS:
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


def typed(words):
    """What is looked for of what was typed: (its words as they are compared, each once, what is said where that is not all of it, or "")."""
    whole = list(dict.fromkeys(plain(words).split()))
    taken = list(dict.fromkeys(plain(words[:LONGEST]).split()))[:WORDS]
    return taken, "" if len(words.strip()) <= LONGEST and len(whole) <= WORDS else f"Only the first {WORDS} words, and {LONGEST} characters, are looked for."


def line_of(lines, held, wanted):
    """Which line holds the most of these words, the first of them, and that line cut around the words where it is long: (its place, its words). `held` are the same lines as they are compared."""
    best = max(range(len(lines)), key=lambda at: sum(word in held[at] for word in wanted), default=None)
    return (0, "") if best is None else (best, cut_around(" ".join(lines[best].split()), wanted))


def cut_around(line, wanted):
    if len(line) <= LINE:
        return line
    first = next((at for at, _ in spots(line, wanted)), 0)
    start = max(0, first - LINE // 3)
    start = start and (line.find(" ", start, first) + 1 or start)   # behind a whole word, where there is one
    return ("…" if start else "") + line[start:start + LINE].strip() + ("…" if start + LINE < len(line) else "")


def found(home, words, app=None, kind="", most=MOST, talk=True):
    """What holds these words: {"words", "app", "kind", "found": how many, "shown": the newest `most` of them, "gone": how many items hold no words any more, "days": how long those are kept, "unread": what could not be looked through,
    "cut": what is said where not all that was typed is looked for}.
    Each has "app", "kind", one of KINDS, "id", "title", "at", "stands", "line", where the words are, "by", who wrote that line where it was somebody outside, "said", whose words of the talk that line holds, and "outside", whether it was made from such words. Without `talk`, the talk with the chief is left out. With `app`, of that
    application alone; a name nothing is known by raises service.Unlisted, and so does a kind there is none of."""
    import chief, hearing   # here, not at the top: they read modules that read the service
    kinds = [name for name in KINDS if talk or name != "talk"]
    if kind and kind not in kinds:
        raise service.Unlisted(f"there is no kind {kind[:40]!r} to search here; the kinds are: {', '.join(kinds)}")
    apps = service.chosen(home, app)
    (wanted, short), hits, unread, st = typed(words), [], [], home.state()
    def look(at, of, one, text, kept):
        """Put it among the hits where it holds every word. Its lines are kept for the newest of each place alone: the others are counted, and not shown."""
        lines = text.splitlines() if wanted else []
        held = [plain(line) for line in lines]
        whole = "\n".join(held)
        if not wanted or not all(word in whole for word in wanted):
            return kept
        hits.append((at, of, one, (lines, held) if kept < most else None))
        return kept + 1
    try:
        gone = 0
        if not kind or kind in {*OF.values(), "post"}:
            kept = 0
            for item in sorted(st.contents(app), key=lambda item: -item["changed"]):
                of = OF.get(item["kind"], "post")
                if kind not in ("", of):
                    continue
                if item["content"].get("forgotten") is True:
                    gone += 1
                else:
                    kept = look(item["changed"], of, item, "\n".join(texts(item["content"])), kept)
        kept = 0
        for one in st.asks(app=app) if kind in ("", "asked") else ():   # the newest first
            kept = look(one["at"], "asked", one, one["text"], kept)
        talks = {}
        for name in (apps if app is None else [app]) if talk and kind in ("", "talk") else ():
            kept = 0
            talks[name] = chief.answering(home, name)   # before the turns: one that ends meanwhile is not taken for one that died
            try:
                for turn in reversed(chief.turns(home, name)):
                    kept = look(turn["at"], "talk", turn | {"app": name}, f"{turn['words']}\n{turn['answer']}", kept)
            except chief.Refused as error:
                unread.append(f"{name}: {error.why}")
        hits.sort(key=lambda hit: -hit[0])
        now = service.doing(home) if any(of == "asked" for _, of, _, _ in hits[:most]) else []
        theirs, shown = {about.removeprefix("owners/") for about, _ in st.said_under("owners/")}, []
        for at, of, one, (lines, held) in hits[:most]:
            best, line = line_of(lines, held, wanted)
            by, said, outside = "", "", False
            if of == "asked":
                title, stands = one["text"], service.asked_stands(st, apps, now, one, not st.unseen(one["app"], one["job"], [f"owner/{one['id']}"]))
            elif of == "talk":
                title, said = one["words"], "You asked" if best < len(one["words"].splitlines()) else "The chief answered"
                if not one["ended"] and not talks[one["app"]]:   # it may have begun since
                    talks[one["app"]] = chief.answering(home, one["app"])
                stands = one["ended"] if one["ended"] == "answered" else "being answered" if not one["ended"] and talks[one["app"]] else f"not answered: {chief.ENDED.get(one['ended'] or 'died', one['ended'])}"
            else:
                whom, outside = hearing.whom(home, one, st), "U" in one["marks"]
                title, stands = f"Reply to {whom}" if whom else service.title(one).removeprefix(f"{one['job']}: ") or one["kind"], service.ended_as(one)
                if one["id"] in theirs and lines[best] in str(one["content"].get("report", "")).splitlines():   # word for word what somebody wrote
                    who = hearing.WRITER.match(str(one["content"]["report"]))
                    by = who[1] if who else "somebody"
            shown.append({"app": one["app"], "kind": of, "id": one["id"], "title": " ".join(title.split()), "at": at, "stands": stands, "line": line, "by": by, "said": said, "outside": outside})
    finally:
        st.db.close()
    return {"words": " ".join(words[:LONGEST].split()), "app": app or "", "kind": kind, "found": len(hits), "shown": shown, "gone": gone, "days": run.KEEP_DAYS, "unread": unread, "cut": short}


def told(answer):
    """What is said over and under what was found, for the page and a terminal alike: (how many there are, or what can be searched, [what could not be])."""
    parts, left = [name[0].lower() + name[1:] for name in ([KINDS[answer["kind"]]] if answer["kind"] else KINDS.values())], []
    if not answer["words"]:
        head = f"Words are looked for in: {', '.join(parts)}. Everything stays on this computer."
    elif not answer["found"]:
        head = f"Nothing was found in: {', '.join(parts)}."
    else:
        head = f"{answer['found']} found" + (f". The newest {len(answer['shown'])} are shown; one word more finds fewer." if answer["found"] > len(answer["shown"]) else ", the newest first." if answer["found"] > 1 else ".")
    head += f" {answer['cut']}" if answer["cut"] else ""
    if answer["gone"]:
        left.append(f"{answer['gone']} closed item{' is' if answer['gone'] == 1 else 's are'} not searched: words made from what others wrote, or from private data, are kept for {answer['days']} days.")
    if answer["kind"] in ("", "talk"):
        left.append(f"The talk with the chief is kept for {answer['days']} days.")
    return head, left + [f"Not searched: {one}." for one in answer["unread"]]


def says_more(one, title, wanted):
    """Does the line of one that was found say more than its title as it is shown? Not where the title is how the line begins and has the words in it."""
    return bool(one["by"]) or one["said"] == "The chief answered" or not one["line"].startswith(title.rstrip("…").rstrip()) or not all(word in plain(title) for word in wanted)


def lines(answer):
    """The same for a terminal, where nothing from outside is acted on."""
    import time
    one_line, (head, left) = service.plain_line, told(answer)
    said = [head]
    for one in answer["shown"]:
        number = {"asked": f"ask/{one['id'][:8]}", "talk": "chat"}.get(one["kind"], one["id"][:8])
        more = says_more(one, service.nyx.shortly(one["title"], 80), typed(answer["words"])[0])
        before = f"{one_line(one['by'])} wrote: " if one["by"] else f"{one['said']}: " if one["said"] else ""   # whose words they are, in front of them
        said.append(f"{number:<12}  {time.strftime('%Y-%m-%d %H:%M', time.localtime(one['at']))}  {one['app']} · {ONE[one['kind']]} · {one['stands']}   {'' if more else before}{one_line(service.nyx.shortly(one['title'], 80))}")
        if more or one["outside"]:
            said.append("              " + before * more + one_line(one["line"]) + (f"   ({OUTSIDE})" if one["outside"] and not one["by"] else ""))
    return said + left
