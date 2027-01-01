# SPDX-License-Identifier: AGPL-3.0-only
"""Each way an application, a job or a run can stand has a mark whose shape no other has, and the same one in every view."""
import pathlib, re, shutil, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, run, service, ui
from test_one_application import ENGINES, Two
from test_walk import rules

MARKS = ("idle", "busy", "needs", "wrong", "off", "fine", "skip")


class Marks(Two):
    def seen(self, view="", only=""): return ui.page(self.home, "token", view=view, only=only)
    def reject(self, app):
        for item in service.inbox(self.home, app): self.assertEqual(service.reject(self.home, item["id"], "the-owner")["result"], "rejected")
    def menu(self, body, app="example"): return re.search(rf'aria-label="{app}: [^"]*"><span class="dot (\w+)">', body)[1]
    def listed(self, app="example"): return re.search(rf'<span class="dot (\w+)"></span>(?:[\w ]+</span>)?(?:<svg class="fig(?:(?!</svg>).)*</svg>)?<b>{app}</b>', self.listing())[1]
    def listing(self): return self.seen("applications")
    def system(self, title="example"): return set(re.findall(rf'<b><span class="dot (\w+)"></span>{title}</b>', self.seen("system")))
    def everywhere(self, mark, app="example"):
        """The mark of an application in the menu, in the list, in its own view and on System."""
        self.assertEqual((self.menu(self.seen("pipeline"), app), self.listed(app), self.system(app)), (mark, mark, {mark})); self.assertIn(f'<h2><span class="dot {mark}"></span>{app}</h2>', self.seen("applications", app))

    def test_every_mark_has_a_shape_of_its_own_in_the_style_alone(self):
        shapes, told = {}, rules(ui.STYLE)
        for mark in MARKS:
            held = {}
            for narrow, selector, one in told:
                if narrow is None and selector in (".dot", f".dot.{mark}"): held.update(one)
            shapes[mark] = (held.get("clip-path"), held.get("border"), held.get("border-right-color"))
        self.assertEqual(len(set(shapes.values())), len(MARKS), shapes); self.assertNotIn((None, None, None), shapes.values())
        for _, selector, held in told:   # no place takes a shape away, nor draws one with a sign of a font
            if re.search(r"\.dot[.\w-]*(::\w+)?$", selector) and selector not in (".dot", *(f".dot.{mark}" for mark in MARKS)): self.assertFalse(set(held) & {"background", "border", "clip-path", "content", "width", "height"}, selector)
    def test_the_five_states_have_five_marks_and_none_is_that_of_work_that_went_well(self):
        five = [ui.SPOTS[state] for state in ("working", "idle", "needs you", "not usable", "halted")]
        self.assertEqual(five, ["busy", "idle", "needs", "wrong", "off"]); self.assertEqual(set(ui.SPOTS), set(service.STATES))
        self.assertEqual([ui.STANDS.get(state, "wrong") for state in ("working", "idle", "not yet run", "failed", "broke off")], ["busy", "idle", "idle", "wrong", "wrong"])
        self.assertNotIn("fine", [*ui.SPOTS.values(), *ui.STANDS.values()])
        self.assertEqual([ui.spot({"state": "idle", "on": on}) for on in (0, None, 2)], ["off", "idle", "idle"]); self.assertEqual(ui.spot({"state": "needs you", "on": 0}), "needs")
    def test_what_needs_the_owner_and_what_is_at_work_have_their_marks_in_every_view(self):
        self.assertEqual([one.dot for one in ui.pieces(self.home, "example", service.needs(self.home)) if one.group == "needs"], ["needs"]); self.assertIn('<span class="dot needs needs">', self.seen(only="example"))
        self.everywhere("needs"); self.reject("example"); self.everywhere("idle")
        ready = unittest.mock.patch.object(engines, "available", return_value=ENGINES); ready.start(); self.addCleanup(ready.stop)   # a job without an engine is not idle
        with run.noted(self.home, "example", "notes"):
            self.everywhere("busy"); self.assertIn('<span class="dot working busy">', self.seen(only="example")); self.assertEqual(self.system("Nyx"), {"busy"})
            self.assertIn('title="notes: working"><span class="dot busy"></span>notes', self.seen("pipeline")); self.assertRegex(self.seen("agents"), r'<span class="state"><span class="dot busy"></span>working since ')
        self.assertIn('title="notes: idle"><span class="dot idle"></span>notes', self.seen("pipeline")); self.assertIn('<span class="state"><span class="dot idle"></span>idle</span>', self.seen("agents"))
    def test_a_job_at_work_says_so_also_where_that_run_used_up_the_month_of_its_engine(self):
        gone = "engine 'far': 2 of 2 spent this month"
        with unittest.mock.patch.object(run, "choose", side_effect=lambda *any, **more: (None, gone)):
            with run.noted(self.home, "example", "notes"):
                for view in ("pipeline", "agents"):
                    body = self.seen(view, "example"); card = next(one for one in re.findall(r'<div class="in job">.*?</div>', body, re.S) if "<b>notes</b>" in one)
                    self.assertIn('<span class="dot busy"></span><span class="word" title="working">working</span>', card, view); self.assertIn('<span class="tag">far</span>', card, view); self.assertNotIn("no engine", card, view); self.assertNotIn("spent this month", body, view)
                self.assertIn("<dt>now</dt><dd>working</dd>", ui.boxed(service.detail(self.home, "example", "job/notes")))
            card = next(one for one in re.findall(r'<div class="in job">.*?</div>', self.seen("pipeline", "example"), re.S) if "<b>notes</b>" in one)
            self.assertIn('<span class="dot skip"></span><span class="word" title="rests until ', card); self.assertIn('<span class="tag">far</span>', card)   # the run is over: now it rests
    def test_what_is_stopped_is_switched_off_and_a_second_stop_changes_nothing(self):
        self.reject("example"); self.assertEqual(self.system("Nyx"), {"idle"})
        for _ in range(2):
            self.assertEqual(service.stop(self.home, "the-owner")["result"], "stopped")
            self.everywhere("off"); self.assertEqual(self.system("Nyx"), {"off"}); self.assertIn("halted: ", self.listing()); self.assertIn("stopped: ", self.seen("system")); self.assertIn("halted · 2 agents", self.seen("system"))
    def test_one_with_no_job_switched_on_is_switched_off_and_says_so(self):
        self.reject("another"); self.settings(lambda text: text.replace("enabled = true", "enabled = false")); self.everywhere("off", "another")
        self.assertIn(ui.ALL_OFF, self.listing()); self.assertIn("no job is switched on", self.seen("system")); self.assertIn('<span class="dot off"></span>another: No job is enabled.', self.seen("pipeline", "another"))
    def test_a_broken_ledger_is_wrong_under_a_stop_too(self):
        service.stop(self.home, "the-owner")
        with self.home.ledger.open("a") as ledger: ledger.write("not a line\n")
        self.assertEqual(self.system("Nyx"), {"wrong"}); self.assertIn("LEDGER BROKEN", self.seen("system"))
    def test_the_runs_of_the_last_day_differ_in_shape(self):
        now = time.time(); drawn = ui.timeline([{"job": "notes", "since": None, "runs": [{"at": now - 3600 * back, "took": 60.0, "came": came} for back, came in ((3, "worked"), (2, "skipped"), (1, "failed"))]}], now)
        bars = {name: (float(y), float(height)) for name, y, height in re.findall(r'<rect class="bar (\w+)" x="[\d.]+" y="([\d.]+)" width="[\d.]+" height="([\d.]+)"', drawn)}
        self.assertLess(bars["wrong"][0], bars["fine"][0]); self.assertGreater(bars["wrong"][1], bars["fine"][1]); self.assertEqual(bars["skip"], bars["fine"])
        (hollow,) = [held for _, selector, held in rules(ui.STYLE) if selector == ".bar.skip"]; self.assertEqual(hollow["fill"], "none"); self.assertIn("stroke", hollow)
        self.assertEqual(hollow["pointer-events"], "all"); self.assertRegex(drawn, r'<rect class="bar skip"[^>]*><title>[^<]*was skipped')   # its inside, which is not drawn, still shows its title
    def test_marketing_that_is_switched_off_has_that_mark_in_launch(self):
        shown = lambda: re.search(r'<h3><span class="dot (\w+)"></span>Marketing<small>([^<]*)</small>', ui.launch(self.home, "token", "another")).groups()
        self.assertEqual(shown(), ("off", "off"))   # there is no such job yet
        for part, end in (("jobs", "md"), ("cases", "toml")): shutil.copy(self.other / f".nyx/{part}/post.{end}", self.other / f".nyx/{part}/marketing.{end}")
        self.settings(lambda text: text + "[jobs.marketing]" + text.split("[jobs.post]")[1]); self.assertEqual(shown(), ("fine", "1 waiting for you"))   # what another job of it would post counts too
        self.settings(lambda text: text.replace("enabled = true", "enabled = false")); self.assertEqual(shown(), ("off", "switched off"))
    def test_an_engine_says_its_address_or_its_command_and_nothing_of_what_it_has_not(self):
        def told(*tables):
            (self.home.config / "host.toml").write_text('owner = "the-owner"\n' + "".join(f"[engines.{table}\n" for table in tables)); self.assertIsNotNone(self.home.host())
            found = service.topology(self.home); return {one["name"]: one["where"] for one in found["engines"]}, ui.system(found)
        where, drawn = told('hand]\nkind = "model"\nruns = "local"\ncommand = ["no-such-program", "-p", "more"]', 'plain]\nkind = "model"\nruns = "local"', 'near]\nkind = "model"\nruns = "local"\nurl = "http://127.0.0.1:8080/v1"\nmodel = "a"')
        self.assertEqual(where, {"hand": "no-such-program -p", "plain": "", "near": "127.0.0.1:8080"})
        self.assertIn("<code>no-such-program -p</code>", drawn); self.assertIn("can not be started", drawn); self.assertIn(">model · local</small>", drawn)
        for nothing in ("no address", "no command", "<code></code>"): self.assertNotIn(nothing, drawn)
        for url in ("https://far.example.com:port/v1", "https:///v1"):
            where, drawn = told(f'far]\nkind = "model"\nruns = "outside"\nmonthly_cap = 5\nmodel = "a"\nurl = "{url}"')
            self.assertEqual(where, {"far": "no address that can be read"}, url); self.assertIn("<code>no address that can be read</code>", drawn)


if __name__ == "__main__":
    unittest.main()
