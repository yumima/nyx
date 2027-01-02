# SPDX-License-Identifier: AGPL-3.0-only
"""A walk through the page as its owner takes it: from every page home and what is under the hood are one step away, no link leads nowhere, every address answers, and the style lets no page be broken at a usual width."""
import collections, html, html.parser, http.client, pathlib, re, sys, threading, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import desktop, run, service, ui
from browser import Browser
from test_one_application import ENGINES, Two

LONG = "A title that goes on and on, " * 8 + "to its very end"
ADDRESS = "https://code.example.com/owner/example/pull/" + "1234567890" * 12
TABS = ["Agents", "Changes", "Setup", "Search"]
PRESSED = ("a", "summary", "button", "select", "input[type=text]", "input[type=datetime-local]", ".judge label")


class Page(html.parser.HTMLParser):
    """What a page holds: its title, its links and frames, and the ways on that every page has and the row of tabs, each (its words, where it leads, is it on)."""
    def __init__(self, body):
        super().__init__(); self.title, self.links, self.frames, self.entries, self.tabs, self.headers = "", [], [], [], [], 0
        self.within, self.entry = [], None; self.feed(body); self.close()
    def handle_starttag(self, tag, attrs):
        given = dict(attrs); kinds = (given.get("class") or "").split()
        if tag in ("header", "title", "svg") or tag == "section" and "hood" in kinds: self.within.append(tag); self.headers += tag == "header"
        if tag == "a": self.links.append((given["href"], given.get("target")))
        if tag == "iframe": self.frames.append(given["src"])
        if tag == "a" and "tab" in kinds: self.entry = ["", given["href"], "on" in kinds]
    def handle_endtag(self, tag):
        if tag == "a" and self.entry: (self.tabs if "section" in self.within else self.entries).append(tuple(self.entry)); self.entry = None
        if tag in self.within: self.within.remove(tag)
    def handle_data(self, data):
        if self.entry: self.entry[0] += data
        elif self.within == ["title"]: self.title += data


def rules(style):
    """The rules of a style, each (the widest window it is for or None, one selector, {property: value}), in their order."""
    found, narrow, at = [], None, 0
    for match in re.finditer(r"([^{}]*)\{|\}", style):
        if match[0] == "}":
            if at == 1 and narrow is not None: narrow = None
            at -= 1; continue
        head = match[1].strip(); at += 1
        if head.startswith("@"):
            narrow = int(wide[1]) if (wide := re.search(r"max-width: (\d+)px", head)) else "other"; continue
        held = dict(re.split(r":\s*", one.strip(), maxsplit=1) for one in style[match.end():style.index("}", match.end())].split(";") if one.strip())
        found += [(narrow, " ".join(one.split()), held) for one in head.split(",")]
    return found


def pixels(size):
    """A length in pixels, None for one that depends on something else."""
    found = re.fullmatch(r"(\d*\.?\d+)(px|rem)", size); return float(found[1]) * (16 if found[2] == "rem" else 1) if found else None


class Walk(Two):
    def setUp(self):
        Two.setUp(self)
        self.settings(lambda text: text.replace('reads = ["code"]', 'reads = ["code", "owner"]'))
        self.asked = service.ask(self.home, "another", "notes", LONG, "the-owner")["reason"]
        st = self.home.state()
        for app in ("example", "another"):
            st.add_item(f"pull-{app}", app, "notes", "pull-request", {"title": LONG, "summary": "words"}, ()); st.set_item(f"pull-{app}", "done", "merged", ADDRESS)
            st.add_item(f"draft-{app}", app, "notes", "item", {"title": LONG}, ()); st.set_item(f"draft-{app}", run.DRAFT, "only shown")
        st.db.close()
        self.port = self.serve()
    def serve(self, window=None):
        made = ui.server(self.home, 0, *([window] if window else [])); self.addCleanup(made.server_close); self.addCleanup(made.shutdown)   # as `nyx ui` makes it
        threading.Thread(target=made.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start(); self.servers = getattr(self, "servers", {}) | {made.server_address[1]: made}; return made.server_address[1]
    def ask(self, path, form=None, port=None, host=None):
        port = port or self.port; conn = Browser(self.servers[port], timeout=30)
        conn.request("POST" if form else "GET", path, urllib.parse.urlencode(form) if form else None, {"Host": host or f"127.0.0.1:{port}"})
        answer = conn.getresponse(); body = answer.read().decode(); conn.close()
        return (answer.status, body) if form or answer.status != 303 else self.ask(answer.headers["Location"], None, port, host)   # as a browser goes on
    def every_way(self, page, path):
        """The ways on are the same whatever is shown: Nyx, the number of what needs the owner, the details, whose tabs stand there once they are open, and the settings."""
        self.assertEqual((page.headers, [words for words, _, _ in page.entries]), (1, ["Nyx", "2 need you", *([] if page.tabs else ["Details"]), "Settings"]), path)
        asked = [dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(where).query)) for _, where, _ in page.entries]; self.assertEqual([one.get("view") for one in asked], [None, "needs", *([] if page.tabs else ["details"]), "settings"], path); self.assertNotIn("only", asked[1], path)

    def test_from_every_page_home_and_the_hood_are_one_step_away_and_no_link_leads_nowhere(self):
        waiting, seen, kinds, titles = collections.deque([("/", False)]), set(), collections.Counter(), {}
        while waiting:
            path, framed = waiting.popleft(); url = urllib.parse.urlsplit(path); query = urllib.parse.parse_qs(url.query, keep_blank_values=True)
            kind = (url.path, query.get("view", [""])[0], tuple(sorted(query)), query.get("box", [""])[0].partition("/")[0])
            if path in seen or kinds[kind] == 2: continue
            seen.add(path); kinds[kind] += 1
            status, body = self.ask(path); page = Page(body)
            self.assertEqual(status, 200, path); self.assertNotIn("No single item is known by this", body, path)
            if framed:
                self.assertEqual((page.headers, page.entries), (0, []), path); self.assertTrue(page.links, path); self.assertEqual({target for _, target in page.links}, {"_top"}, path)
            else:
                self.every_way(page, path); self.assertTrue(page.title.endswith(" · Nyx"), path); hooded, adding, setting = bool(page.tabs), query.get("view") == ["add"], query.get("view") == ["settings"]
                self.assertEqual(body.count('<form class="ask" method="post" action="/chief-ask"'), 0 if hooded or adding or setting else 1, path); self.assertEqual([words for words, _, _ in page.tabs], TABS if hooded else [], path)
                if hooded:
                    (on,) = [words for words, _, is_on in page.tabs if is_on]; self.assertEqual(ui.HOOD[ui.TABS[next(view for view, label in ui.HOOD.items() if label == page.title.split(" · ")[0])]], on, path)   # what a tab leads on to stands under it
                elif adding: self.assertTrue(page.title.startswith("Open a project"), path)   # one thing to do, with nothing beside it
                elif setting: self.assertTrue(page.title.startswith("Settings"), path)
                elif "item" in query: self.assertTrue(page.title.startswith(service.title(service.item(self.home, query["item"][0]))[:20]), (path, page.title))
                elif "ask" in query: self.assertTrue(page.title.startswith("A title"), (path, page.title))
                elif not page.title.startswith(("A title", "New in")): self.assertIn(page.title.split(" · ")[0], ("Chat", "New task", "Needs you", "Done", "Launch", "Connections", "Team", "Search"), path)   # a home opens on the work that is under way
                titles.setdefault(page.title, path)
            for where in [where for where, _ in page.links]: self.assertTrue(where.startswith(("/", "https://")), (path, where))
            waiting.extend([(where, False) for where, _ in page.links if where.startswith("/")] + [(where, True) for where in page.frames])
        reached = {(one.path, urllib.parse.parse_qs(one.query).get("view", [""])[0]) for one in map(urllib.parse.urlsplit, seen)}
        self.assertLessEqual({("/", view) for view in ("", "add", "needs", "new", "settings", *ui.HOOD)} | {("/chief", "")}, reached)   # the walk went everywhere
        for part in ("item=", "box=job", "box=out", "commit=", "ask=", "part=talk", "only=another"): self.assertTrue([path for path in seen if part in path], part)
        self.assertGreater(len(titles), 12)
    def test_every_former_address_answers(self):
        waits, commit = service.inbox(self.home, "another")[0]["id"], service.commits(self.home, app="another")[0]["commit"]
        for path, words in (("/", 'class="entry on"'), ("/?only=another", 'class="entry on"'), ("/?view=needs", 'class="wanted"'), ("/?view=needs&only=another", 'class="wanted"'), ("/?view=work", 'class="entry on"'), (f"/?view=work&ask={self.asked}", '<ol class="way-of"'),
                            ("/?view=pipeline", 'class="flows"'), ("/?view=system", 'class="topo"'), ("/?view=agents", 'class="agent"'), ("/?view=changes", "who changed it"), (f"/?view=changes&app=another&commit={commit}", commit[:10]), ("/?view=connections", "<h3>Engines</h3>"), ("/?view=add", 'action="/add"'),
                            ("/?app=another&box=job%2Fnotes", "Its instructions, from the main branch"), (f"/?item={waits}", 'action="/approve"'), (f"/?item={waits}&said=held%3A+later", "held: later"), ("/?item=&said=started", 'class="flows"'), ("/?view=needs&did=reject&about=pull-another&said=refused%3A+no", 'class="came bad"'),
                            ("/chief", "What should be done?"), ("/chief?only=another", "What should be done?"), (f"/chief?only=another&about={waits}", "About: "), ("/chief?only=another&part=talk", "<b>Chief</b>")):
            status, body = self.ask(path); self.assertEqual(status, 200, path); self.assertIn(words, body, path)
        self.assertEqual(self.ask("/style.css"), (200, ui.STYLE))
    def test_what_is_not_known_or_not_taken_is_said_under_the_same_header(self):
        plain = Page(self.ask("/")[1]).entries
        for path, form, status in (("/nothing", None, 404), ("/?only=nobody", None, 404), ("/?view=work&only=nobody", None, 404), ("/chief?only=nobody", None, 404),
                                   ("/approve", {"token": "of an earlier start"}, 403), ("/chief-ask", {"token": "of an earlier start", "text": "words"}, 403), ("/ask", {"text": "x" * ui.LONGEST_FORM}, 413)):
            answer, body = self.ask(path, form); page = Page(body); self.assertEqual(answer, status, path); self.every_way(page, path)
            self.assertEqual([one[:2] for one in page.entries], [one[:2] for one in plain], path)
            if form: self.assertNotIn('name="token"', body, path)   # another site could have sent it: no key is in the answer
        self.assertEqual(self.ask("/favicon.ico"), (404, "not found"))
        for path in ("/", "/nothing", "/approve", "/ask"): self.assertEqual(self.ask(path, {"text": "x" * ui.LONGEST_FORM} if path == "/ask" else None, host="evil.example.com"), (403, "refused"))   # and nothing is told to another name
    def test_an_item_is_marked_among_the_work_of_its_application(self):
        on = lambda id: re.findall(r'<a class="entry on" href="([^"]*)"', self.ask(f"/?item={id}")[1]); id = service.inbox(self.home, "another")[0]["id"]
        self.assertEqual(on(id), [f"/?only=another&amp;item={id}"]); self.assertEqual(on("draft-example"), ["/?only=example&amp;item=draft-example"]); self.assertEqual(on("nothing"), [])
    def test_the_question_whether_to_close_has_its_two_answers_and_nothing_before_them(self):
        shown = desktop.Shown(self.home); port = self.serve(shown); shown.closed()
        with unittest.mock.patch.object(service, "status", side_effect=AssertionError("nothing slow is read for it")): body = self.ask("/?view=closing", port=port)[1]
        page = Page(body); self.assertEqual((page.headers, page.links, page.title), (0, [], "Close Nyx? · Nyx")); self.assertEqual(re.findall(r'action="(/[^"]+)"', body), ["/keep", "/close"])
        self.ask("/?view=work&kept=yes", port=port); self.assertEqual(shown.answer, "")   # opening an address answers nothing

    def test_a_title_that_is_cut_has_the_whole_in_its_title_attribute(self):
        for path in ("/?view=applications&only=another", "/?view=done&only=another", "/?view=pipeline&only=another", f"/?view=work&ask={self.asked}", "/?item=pull-another", "/?app=another&box=job%2Fnotes"):
            body = self.ask(path)[1]; self.assertIn(f'<span title="{LONG}">A title', body, path); self.assertRegex(body, r"[^<]…</span>", path)
        body = self.ask("/?view=needs&did=approve&about=pull-another&said=done%3A+merged")[1]; self.assertRegex(body, rf'<div class="came [^>]*><p><b>[^<]*</b> <a href="/\?item=pull-another"><span title="{LONG}">A title[^<]*…</span></a>')   # what came of the last answer
        self.assertEqual(ui.cut("<b>", 9), "&lt;b&gt;"); self.assertEqual(ui.cut('a"' * 9, 3), f'<span title="{html.escape(chr(97) + chr(34)) * 9}">a&quot;…</span>'); self.assertEqual(ui.cut("", 9), "")
        body = self.ask("/?view=applications&only=another")[1]; self.assertIn(f">{ADDRESS}</a>", body)
        held = {selector: held for narrow, selector, held in rules(ui.STYLE) if narrow is None and "overflow-wrap" in held}
        for selector in ("td", "a", "code", "body"): self.assertIn(held[selector]["overflow-wrap"], ("anywhere", "break-word"), selector)
        for narrow, selector, held in rules(ui.STYLE):   # what never wraps ends in an ellipsis, scrolls, or is a time
            if held.get("white-space") in ("nowrap", "pre"): self.assertTrue(held.get("text-overflow") == "ellipsis" or "auto" in held.get("overflow-x", "") or selector == "td.at", selector)
    def test_no_ordinary_word_of_a_table_is_broken_in_its_middle(self):
        held = {}
        for narrow, selector, one in rules(ui.STYLE):
            if narrow is None: held.setdefault(selector, {}).update(one)
        self.assertEqual([held[selector]["overflow-wrap"] for selector in ("td", "td a", "td code", ".long")], ["break-word", "inherit", "inherit", "anywhere"])   # `anywhere` lets a column be narrower than its words
        for selector in ("article", ".wide"): self.assertEqual(held[selector]["overflow-x"], "auto", selector)   # words that still have no room scroll there, and not the page
        self.assertEqual(ui.loose("a reviewer of pull-requests & responsibilities"), "a reviewer of pull-requests &amp; responsibilities"); self.assertEqual(ui.loose(""), "")
        self.assertEqual(ui.loose("see /a/path/of/some<length now"), 'see <span class="long">/a/path/of/some&lt;length</span> now'); self.assertEqual(ui.loose("1-2-3-4-5-6-7-8-9-0"), '<span class="long">1-2-3-4-5-6-7-8-9-0</span>')
        st = self.home.state(); st.add_item("odd", "another", "notes", "pull-request", {"title": "x" * 60}, ()); st.set_item("odd", "done", "merged", "y" * 60); st.db.close()
        line = {"ts": 1, **{name: name[0] * 60 for name in ("app", "job", "stage", "kind", "result", "reason")}}
        commit = {"at": 1, "app": "a" * 60, "who": "w" * 60, "kind": "person", "with": "v" * 60, "subject": "s" * 60, "commit": "bcef434" * 5}
        pages = [self.ask(path)[1] for path in ("/?view=changes", "/?view=applications&only=another", "/?view=agents", "/?app=another&box=job%2Fnotes")] + [ui.commits([commit], None)]
        with unittest.mock.patch.object(service, "timeline", lambda *given, **named: [line]): pages.append(self.ask("/?item=odd")[1])
        for at, body in enumerate(pages):
            cells = re.findall(r"<td>(.*?)</td>", body); self.assertTrue(cells, at)
            for cell in cells: self.assertNotRegex(html.unescape(re.sub(r"<[^>]*>", "", re.sub(r'<(\w+) class="long".*?</\1>', " ", cell))), r"[^\s-]{17,}")   # one that can't break holds its column open
        self.assertIn(f'<span class="long">{"x" * 60}</span>', pages[1]); self.assertIn("<code>bcef434</code>", pages[4]); self.assertIn(f'<span class="long">{"r" * 60}</span>', pages[5])
    def test_a_title_with_an_address_stays_in_one_piece_but_in_a_table(self):
        words = "https://shop.example.com/ is down"; piece = '<span class="long">https://shop.example.com/</span> is down'
        self.assertEqual((ui.cut(words, 80), ui.cut(words, 80, ui.loose)), (words, piece))
        st = self.home.state(); st.add_item("down", "another", "notes", "pull-request", {"title": words}, ()); st.set_item("down", "done", "merged"); st.db.close()
        self.assertIn(f"<h2>{words}</h2>", self.ask("/?item=down")[1]); self.assertIn(piece, self.ask("/?view=applications&only=another")[1])   # a cell is held open by a run that can't break
    def test_the_style_has_no_font_below_12_and_nothing_wider_than_360_outside_a_box_that_scrolls(self):
        seen, sizes = 0, {name: size for name, size in re.findall(r"--(t-\w+): ([\d.]+rem);", ui.STYLE)}; self.assertEqual(sorted(map(pixels, sizes.values())), [13, 15, 18, 22])   # four sizes, and no more of the page's own
        for _, selector, held in rules(ui.STYLE):
            for name in ("font-size", "font"):
                size = re.match(r"\S+?(?=/|\s|$)", re.sub(r"var\(--(t-\w+)\)", lambda one: sizes[one[1]], held.get(name, "")))
                if size and size[0] not in ("inherit",): self.assertGreaterEqual(pixels(size[0]) or 0, 12, (selector, held[name])); seen += 1   # only in px or rem: one relative to its surroundings can't be told here
            for name in ("width", "min-width", "flex-basis"):
                self.assertLessEqual(pixels(held.get(name, "0px")) or 0, 360, (selector, name))
            for size in re.findall(r"(?<![\w.])[\d.]+(?:px|rem)", re.sub(r"minmax\(([^,]*),[^)]*\)", r"\1", held.get("grid-template-columns", ""))): self.assertLessEqual(pixels(size), 360, selector)   # of a column that may grow, what it is at least
        self.assertGreater(seen, 30)
        header, = [held for narrow, selector, held in rules(ui.STYLE) if (narrow, selector) == (699, ".side header")]; self.assertEqual((header.get("flex"), header.get("min-width")), ("1 1 auto", "0"))   # it may shrink, so that what it says of a stop wraps
        flat = [(narrow, selector) for narrow, selector, held in rules(ui.STYLE) if held.get("font-size")]; self.assertIn((None, "small"), flat)   # a browser's own `smaller` goes below 12
        self.assertNotRegex(ui.STYLE, r"code \{ font-family: monospace")   # that one word alone makes a browser take 13 of 16 of the size
    def test_a_drawing_keeps_its_size_and_scrolls_in_its_own_box(self):
        for _, selector, held in rules(ui.STYLE):
            if re.search(r"svg|\.topo|\.timeline$", selector): self.assertFalse({"width", "max-width", "height"} & set(held), selector)
        self.assertIn((None, ".scroll", {"overflow-x": "auto"}), rules(ui.STYLE))
        for _, selector, held in rules(ui.STYLE):   # a border drawn inside its size would make a drawing smaller
            if selector == ".timeline" and "border" in held: self.assertEqual(held.get("box-sizing"), "content-box")
        for view, many in (("system", 1), ("agents", 2), ("pipeline", 1)):
            body = self.ask(f"/?view={view}")[1]; drawings = re.findall(r'(<div class="scroll(?: drawn)?">)?<svg ([^>]*role="img"[^>]*)>', body); self.assertEqual(len(drawings), many, view)
            for box, given in drawings:
                self.assertTrue(box, view); wide, high = re.search(r'viewBox="\S+ \S+ (\S+) (\S+)"', given).groups(); self.assertIn(f' width="{wide}" height="{high}"', given)
    def test_whatever_is_pressed_is_high_enough_and_the_home_puts_its_third_column_under_the_work(self):
        told = rules(ui.STYLE)
        for narrow, least in ((None, 28), (720, 40)):
            high = {selector: pixels(held["min-height"]) for at, selector, held in told if at == narrow and "min-height" in held}
            for selector in PRESSED: self.assertGreaterEqual(high.get(selector, 0), least, (narrow, selector))
        for _, selector, held in told:   # and nothing more particular takes it back
            if re.search(r"(^|[ >])(a|button|summary)([.:\[]|$)", selector): self.assertFalse({"max-height", "height"} & set(held), selector); self.assertGreaterEqual(pixels(held.get("min-height", "28px")), 28, selector)
        self.assertGreaterEqual(min(ui.HIGH, ui.LOW), 40)   # a card of the picture is pressed too
        self.assertIn((1099, ".desk aside", {"grid-column": "2", "border-left": "0", "border-top": "1px solid var(--line)"}), told); self.assertIn((699, ".side nav", {"display": "none"}), told)


if __name__ == "__main__":
    unittest.main()
