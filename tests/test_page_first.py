# SPDX-License-Identifier: AGPL-3.0-only
"""The page as a new owner first sees it: how to begin, what the bar counts, lines that cross no card, and what is not connected."""
import os, pathlib, re, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, engines, run, service, ui
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests

VIEWS = ("", "work", "pipeline", "system", "agents", "changes")


def points(path):
    """21 points along every curve and every straight part of a path written with the marks M, C, L, H and V."""
    found, at = [], None
    for mark, rest in re.findall(r"([MCLHV])([^MCLHV]*)", path):
        n = [float(one) for one in re.findall(r"-?\d+(?:\.\d+)?", rest)]
        if mark == "M":
            at = (n[0], n[1]); continue
        if mark == "C":
            ends = [at, (n[0], n[1]), (n[2], n[3]), (n[4], n[5])]
        else:
            ends = [at, (n[0], at[1]) if mark == "H" else (at[0], n[0]) if mark == "V" else (n[0], n[1])]
        for step in range(21):
            t = step / 20
            parts = ((1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3) if mark == "C" else (1 - t, t)
            found.append(tuple(sum(part * end[axis] for part, end in zip(parts, ends)) for axis in (0, 1)))
        at = ends[-1]
    return found


class First(Fixture):
    def shown(self, view=""): return ui.page(self.home, "t", view=view)
    def jobs(self, *pairs):
        """Add jobs to the application's settings, each a name and what it reads."""
        path = self.app / ".nyx/app.toml"
        for name, read in pairs:
            path.write_text(path.read_text() + f'[jobs.{name}]\nenabled = true\npurpose = "{name}"\nreads = ["{read}"]\nmakes = ["item"]\nmode = "draft"\nschedule = "nightly"\n')
            (self.app / f".nyx/jobs/{name}.md").write_text("what to do\n"); (self.app / f".nyx/cases/{name}.toml").write_text("")
        self.commit("more jobs")

    def test_with_no_application_every_view_says_how_to_begin_and_with_one_none_does(self):
        away = unittest.mock.patch.dict(os.environ, HOME=str(self.root)); away.start(); self.addCleanup(away.stop)   # the real home folder is never looked through
        listed = (self.home.config / "apps").read_text(); (self.home.config / "apps").write_text("")
        for view in VIEWS:
            with self.subTest(view=view):
                body = self.shown(view)
                self.assertEqual(body.count("How to begin"), 1); self.assertNotIn("No application is set up yet", body); self.assertNotIn("<script", body)
                (steps,) = re.findall(r'<section class="begin"[^>]*>(.*?)</section>', body, re.S); self.assertEqual(re.search(r'<ol class="setup">.*?</ol>', steps, re.S)[0].count("<li"), 3)
                self.assertIn("✓ Your name", steps); self.assertNotIn("✓ A coding agent", steps); self.assertNotIn('action="/add"', steps)
                with unittest.mock.patch.object(ui, "connected", return_value=["plain"]): (steps,) = re.findall(r'<section class="begin"[^>]*>(.*?)</section>', self.shown(view), re.S)
                self.assertIn("✓ A coding agent", steps); self.assertEqual(re.search(r'<ol class="setup">.*?</ol>', steps, re.S)[0].count("<li"), 3)
                self.assertIn('action="/add"', steps); self.assertNotIn("nyx add", steps)
                with unittest.mock.patch.object(engines, "available", return_value={"plain": None}): self.assertIn("✓ A coding agent", self.shown(view))
                with unittest.mock.patch.object(engines, "available", return_value={"plain": None}), unittest.mock.patch.object(connect, "state_of", return_value=["engine     plain          NOT CONNECTED: its key is not kept. nyx connect engine plain"]): self.assertNotIn("✓ A coding agent", self.shown(view))
        (self.home.config / "apps").write_text(listed)
        for view in VIEWS: self.assertNotIn("How to begin", self.shown(view), view)

    def test_the_bar_counts_only_what_needs_the_owner_and_leads_to_it(self):
        bar = lambda: self.shown().split("</header>")[0]
        self.assertNotIn("tab due", bar()); self.assertNotIn("view=needs", bar())
        item = self.waiting()
        self.assertIn('Nyx</a><a class="tab due" href="/?only=&amp;view=needs">1 needs you</a>', bar())
        st = self.home.state(); st.approve(item["id"], run.agreed(run.applications(self.home)["example"].config, item), "the-owner"); st.set_item(item["id"], run.HELD, "held for a test"); st.db.close()
        self.assertNotIn("tab due", bar()); self.assertIn("1 goes on by itself", self.shown("applications")); self.assertIn("<h3>Working</h3>", self.shown())   # it has its yes: it is said, and not counted as the owner's

    def test_a_job_named_as_a_reading_has_no_line_to_itself_and_no_line_crosses_a_card(self):
        self.jobs(("tests", "tests"), ("one", "two"), ("two", "one"), ("late", "two"))
        (picture,) = service.graph(self.home)
        self.assertIn(("in/tests", "job/tests"), picture["edges"]); self.assertFalse([edge for edge in picture["edges"] if edge[0] == edge[1]])
        pair = {**picture, "nodes": [node for node in picture["nodes"] if node["id"] in ("job/one", "job/two")], "edges": [("job/one", "job/two"), ("job/two", "job/one")]}
        for one in (picture, pair):
            drawn = ui.drawn(one, "t")
            wide, high = map(float, re.search(r'<svg [^>]*viewBox="0 0 (\d+) (\d+)"', drawn).groups())
            cards = [tuple(map(float, found)) for found in re.findall(r'<rect class="card [^"]*" x="(-?\d+)" y="(-?\d+)" width="(\d+)" height="(\d+)"', drawn)]
            paths = re.findall(r'<path class="edge[^"]*"[^>]* d="([^"]+)"', drawn)
            self.assertEqual((len(cards), len(paths)), (len(one["nodes"]), len(one["edges"])))
            for path in paths:
                along = points(path); self.assertTrue(along)
                for px, py in along:
                    self.assertTrue(0 <= px <= wide and 0 <= py <= high, (path, px, py))
                    for x, y, w, h in cards: self.assertFalse(x + 1 < px < x + w - 1 and y + 1 < py < y + h - 1, (path, px, py))

    def test_what_is_not_connected_is_a_name_a_sentence_for_each_need_and_its_command(self):
        self.assertEqual(ui.unmet("app        shop           NOT CONNECTED: 1 key(s) not kept (<b>); code host: no key. 2 source(s) and output(s) at a network. To try each: nyx connect app shop"),
                         '<div class="job need"><b>shop</b><p>1 key(s) not kept (&lt;b&gt;).</p><p>Code host: no key.</p><code>nyx connect app shop</code></div>')
        unusable = ui.unmet("app        shop           NOT USABLE: no .nyx. nyx check /a/shop")
        for text in ("<b>shop</b>", "<p>No .nyx.</p>", "<code>nyx check /a/shop</code>"): self.assertIn(text, unusable)
        month = ui.unmet("month      claude: what 2 cost is not known"); self.assertIn("claude: what 2 cost is not known", month); self.assertNotIn("<code>", month)
        body = self.shown("pipeline")
        for name, command in (("plain", "nyx connect engine plain"), ("watcher", "nyx connect watcher &lt;https address&gt;")):
            self.assertRegex(body, f'<div class="job need"><b>{name}</b><p>[A-Z][^<]*[^.<]\\.</p><code>{re.escape(command)}</code></div>')

    def test_on_a_narrow_screen_the_bar_wraps_and_a_picture_scrolls_in_its_own_box(self):
        narrow = ui.STYLE.split("@media (max-width: 720px)")[1]
        self.assertRegex(narrow, r"header \{[^}]*flex-wrap: wrap"); self.assertRegex(ui.STYLE, r"\.scroll \{[^}]*overflow-x: auto")
        (picture,) = service.graph(self.home); self.assertIn('<div class="scroll drawn"><svg', ui.drawn(picture, "t"))


if __name__ == "__main__":
    unittest.main()
