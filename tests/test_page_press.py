# SPDX-License-Identifier: AGPL-3.0-only
"""A press on the page is felt at once: its answer and the page after it start few programs, the style shows that it was heard,
the style sheet is kept by the browser, and what stands in the header stays where it is."""
import http.client, pathlib, re, subprocess, sys, unittest, unittest.mock, urllib.parse
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import drawing, nyx, run, service, state, suggest, ui
import test_page_reads_once
from test_walk import rules

MOST = 21   # programs of one answer and the page after it, with two applications that name no keys
Fixture = type("Fixture", (test_page_reads_once.Kept,), {name: value for name, value in vars(test_page_reads_once.Now).items() if not name.startswith("test_")})


class Press(Fixture):
    def setUp(self):
        Fixture.setUp(self); self.key = re.search(r'name="token" value="([^"]+)"', self.ask("GET", "/?view=needs")[0])[1]
    def pressed(self, path, **form):
        """One press and the page its answer leads to, as a browser asks for them: (what came of it, that page, the programs of both)."""
        started, real = [], subprocess.Popen
        class Counted(real):
            def __init__(self, words, *given, **named): started.append(list(words)); real.__init__(self, words, *given, **named)
        drawing.SETTINGS.clear()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        with unittest.mock.patch.object(subprocess, "Popen", Counted):
            conn.request("POST", path, urllib.parse.urlencode({"token": self.key, **form}), {"Content-Type": "application/x-www-form-urlencoded"})
            answer = conn.getresponse(); answer.read(); self.assertEqual(answer.status, 303); where = answer.getheader("Location")
            conn.close(); body = self.ask("GET", where)[0]
        return urllib.parse.unquote_plus(where), body, started
    def suggest(self, id):
        """A suggestion for this item as it stands, so that the owner's answer is kept beside it."""
        def keep(st):
            item = st.find_item(id); mark = suggest.mark(st, item, service.answerable(self.home, st, item, run.applications(self.home), {}))
            st.keep_suggestion({name: "" for name in state.SUGGESTION} | {"item": id, "mark": mark, "app": item["app"], "job": item["job"], "kind": item["kind"], "engine": "wise", "came": "suggested", "label": "Approve now", "at": 1.0})
        self.record(keep)
    def answers(self, id): return self.record(lambda st: [one["answered"] for one in st.suggestions_answered() if one["item"] == id])
    def few(self, started): self.assertTrue(started); self.assertLessEqual(len(started), MOST, "\n".join(map(str, started)))

    def test_a_yes_and_the_page_after_it_start_few_programs(self):
        self.record(lambda st: st.set_item("example-pull-0", run.WAITING, "kept by the test"))
        for id, came in (("example-post-0", "said=done"), ("example-pull-0", "said=")):
            self.suggest(id); where, body, started = self.pressed("/approve", id=id, fingerprint=service.item(self.home, id)["fingerprint"])
            self.assertIn(came, where); self.assertNotIn("refused: the content", where); self.assertIn('class="came', body); self.few(started); self.assertEqual(self.answers(id), ["yes"])
        self.assertEqual(len(self.sent()), 1)
    def test_a_no_and_the_page_after_it_start_few_programs(self):
        for id in ("example-post-0", "example-pull-0", "another-plan-0"):
            self.suggest(id); where, body, started = self.pressed("/reject", id=id)
            self.assertIn("said=rejected", where); self.assertIn('class="came', body); self.few(started); self.assertEqual(self.answers(id), ["no"])
    def test_a_verdict_with_its_reason_and_the_page_after_it_start_few_programs(self):
        where, body, started = self.pressed("/judge", id="example-plan-0", verdict="wrong", why="it was built already")
        self.assertIn("said=wrong", where); self.assertIn("waits as a lesson", body); self.few(started)
        (lesson,) = service.lessons(self.home, "example"); self.assertEqual((lesson["text"], lesson["state"]), ("it was built already", "proposed"))   # held against the instructions of the main branch
    def test_a_job_that_is_started_and_the_page_after_it_start_few_programs(self):
        with unittest.mock.patch.object(run, "cycle") as cycle: where, body, started = self.pressed("/run", app="example", job="post")   # the work itself goes on behind the page
        self.assertIn("started: post of example", where); self.assertIn("started: post of example", body); self.few(started); self.assertEqual(cycle.call_args.kwargs["only"], ("example", "post"))
    def test_the_page_after_an_answer_shows_what_was_merged_meanwhile(self):
        real = service.judge
        def judge(*given): result = real(*given); self.change("build what is planned", "build it better"); return result
        with unittest.mock.patch.object(service, "judge", judge): where = self.pressed("/judge", id="example-plan-0", verdict="right")[0]
        self.assertIn("build it better", self.ask("GET", "/?view=agents&only=example")[0]); self.assertIn("said=right", where)
    def test_a_decision_reads_the_main_branch_as_git_tells_it_and_nothing_that_is_kept_for_a_page(self):
        def same(ref):
            files = nyx.read_main(self.app, ref); self.assertEqual(run.main_ref(self.app, False)[0], ref); self.assertEqual(drawing.plain(self.app), (ref, files, *nyx.load(files)))
        path = self.app / ".nyx/app.toml"; ui.page(self.home, "t"); self.assertIn(str(self.app), drawing.SETTINGS)
        for kept in drawing.SETTINGS.values():
            for commit in kept: kept[commit] = (None, ["made up"], {})
        same("origin/main"); self.assertEqual(run.applications(self.home)["example"].problems, [])
        self.told(self.app, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main"); same("origin/HEAD")
        self.told(self.app, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/gone"); same("origin/main")
        path.write_text(path.read_text().replace("build what is planned", "only on this branch")); self.told(self.app, "commit", "-qam", "x"); same("origin/main"); self.assertNotIn(b"only on this branch", drawing.plain(self.app)[1]["app.toml"])
        self.told(self.app, "update-ref", "-d", "refs/remotes/origin/main"); same("main")
        for folder in (self.root, self.root / "nothing"):
            with self.assertRaises(OSError): drawing.plain(folder)


class Felt(Fixture):
    def got(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30); conn.request("GET", path)
        answer = conn.getresponse(); body = answer.read().decode(); conn.close(); return answer.status, body, answer.headers
    def test_whatever_is_pressed_shows_it_at_once(self):
        told = rules(ui.STYLE); held = {}
        for narrow, selector, one in told: held.setdefault((narrow, selector), {}).update(one)
        for selector in ("button:active", "summary:active", ".side > label:active"): self.assertEqual(held[None, selector]["opacity"], ".5", selector)   # nothing a page presses is of another kind; a box is not pressed by its button, nor a label by the words in it
        self.assertIn("a:not(nav a):not(.strip a):not(.tab):not(.chip):not(:has(button:active)):active { opacity: .5; }", ui.STYLE)
        for selector in ("a.tab:active", ".strip a:active", "nav a:active", "a.chip:active"): self.assertIn("inset", held[None, selector]["box-shadow"], selector)
        self.assertIn("background", held[None, "a.agent:active"])
        for selector in ("a", "button", "summary"):   # and it lasts until the next page is there: at once when pressed, held for a moment when let go
            self.assertIn("opacity 0s .4s, box-shadow 0s .4s", held[None, selector]["transition"], selector); self.assertEqual(held[None, selector + ":active"]["transition-delay"], "0s", selector)
        self.assertIn("stroke", held[None, "a.box:not(:has(button:active)):active .card"])
        for _, selector, one in told: self.assertFalse("opacity" in one and ":active" not in selector and re.search(r"(^|[ >])(a|button|summary|label)([.:\[]|$)", selector) and selector not in ("a.box.dim", ".mid > .ask:has(textarea:read-only) button:not(.leave)"), selector)   # none takes it back; a dim box shows it by its edge
    def test_nothing_lies_over_a_page_that_has_just_come_and_less_motion_is_kept_to(self):
        self.assertNotIn("view-transition", ui.STYLE)   # while a browser fades one page into the next, what is pressed is lost
        plain, less = ui.STYLE.split("@media (prefers-reduced-motion: reduce) {"); self.assertIn(".dot.busy, .way-of li.busy::before { animation: none; }", less)
        self.assertEqual(re.findall(r"(?<!-)transform: (?!rotate)[^;]*;", ui.STYLE), ["transform: scale(.97);"]); self.assertIn("@media (prefers-reduced-motion: no-preference) { button:active { transform: scale(.97); } }", plain)
    def test_the_header_and_the_tabs_keep_their_size_from_view_to_view(self):
        for narrow, selector, held in rules(ui.STYLE):
            if re.search(r"a\.tab(\.on|:\w+)", selector): self.assertFalse(set(held) - {"background", "color", "box-shadow", "transition-delay"}, selector)   # the open one differs in colour alone: a bolder one would push the others aside
        self.assertIn("min-height: 3.5rem", re.search(r"\nheader \{([^}]*)\}", ui.STYLE)[1])   # as high with the menu of the applications as without
        seen = {re.sub(r'(?<=class="tab) on(?=")|<details.*?</details>|(?<=class="hood) many(?=")', "", re.search(r"<header>.*?</header>", self.got(f"/?view={view}")[1], re.S)[0], flags=re.S) for view in ui.HOOD}; self.assertEqual(len(seen), 1)
    def test_the_style_sheet_is_kept_under_the_mark_of_its_content_and_no_page_is(self):
        talk = "/chief?only=example&part=talk"; found = set()
        for path in ("/", "/?view=system", "/nothing", talk, "/chief?only=nobody&part=talk"):
            _, body, heads = self.got(path); self.assertEqual(heads["Cache-Control"], "no-store", path); found |= set(re.findall(r'<link rel="stylesheet" href="([^"]*)">', body)); self.assertIn('<meta name="color-scheme" content="light dark">', body)
        (sheet,) = found; self.assertRegex(sheet, r"^/style\.css\?v=[0-9a-f]{16}$"); self.assertNotEqual(ui.marked("/style.css", ui.STYLE + " "), sheet)
        status, body, heads = self.got(sheet); self.assertEqual((status, body), (200, ui.STYLE)); self.assertIn("immutable", heads["Cache-Control"]); self.assertRegex(heads["Cache-Control"], r"max-age=\d{7,}")
        for path in ("/style.css", "/style.css?v=0123456789abcdef"): self.assertEqual((self.got(path)[1], self.got(path)[2]["Cache-Control"]), (ui.STYLE, "no-store"), path)   # under another mark it is not kept
    def test_the_mark_stands_in_the_header_and_the_icon_is_given_by_this_server(self):
        whole = (ROOT / "docs/nyx.svg").read_text(); drawn = re.search(r'viewBox="9 9 114 106">(.*)</svg>\n<text', whole, re.S)[1]
        self.assertIn(drawn, ui.SIGN); self.assertIn(' height="28" ', ui.SIGN); self.assertNotIn("<text", ui.SIGN); self.assertEqual(ui.ICON, (ROOT / "site/icon.svg").read_text().strip())
        for path in ("/", "/?view=system", "/nothing"):
            body = self.got(path)[1]; header = re.search(r"<header>.*?</header>", body, re.S)[0]; self.assertEqual(header.count(ui.SIGN), 1, path)
            icon = re.search(r'<link rel="icon" type="image/svg\+xml" href="([^"]*)">', body)[1]
        status, body, heads = self.got(icon); self.assertEqual((status, body, heads["Content-Type"]), (200, ui.ICON, "image/svg+xml")); self.assertIn("; img-src 'self';", heads["Content-Security-Policy"]); self.assertIn("immutable", heads["Cache-Control"])
        light, dark = (re.findall(r"\.sign \.g[^{}]*\{ fill: (#\w+)", one) for one in ui.STYLE.split("@media (prefers-color-scheme: dark) { .sign")); self.assertEqual((light, dark), (["#c98500"], ["#ffd479"]))
        self.assertIn((None, "header .sign"), [(narrow, selector) for narrow, selector, held in rules(ui.STYLE) if held.get("order") == "-1"])


if __name__ == "__main__":
    unittest.main()
