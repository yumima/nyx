# SPDX-License-Identifier: AGPL-3.0-only
"""With two or more applications the page has a tab for each, and a view about one application never stacks them."""
import html, http.client, pathlib, re, sys, threading, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import service, ui
from test_one_application import Two

VIEWS = ("needs", "work", "pipeline", "system", "agents", "changes", "connections")


class Tabs(Two):
    def setUp(self):
        Two.setUp(self)
        self.server = ui.server(self.home, 0); self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
    def ask(self, method, path, form=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, urllib.parse.urlencode(form) if form is not None else None, {"Host": f"127.0.0.1:{self.port}", **({"Content-Type": "application/x-www-form-urlencoded"} if form is not None else {})})
        answer = conn.getresponse(); body = answer.read().decode().replace("owner/example", "its repository"); conn.close()   # both applications of the fixture name that repository
        return answer.status, body, answer.getheader("Location") or ""
    def seen(self, path):
        status, body, _ = self.ask("GET", path)
        self.assertEqual(status, 200, path); self.assertNotIn("<script", body); self.assertNotIn(' style="', body)
        return body
    def strip(self, body):
        """The tabs of a page: (address, name, open) of each, none where it has no strip."""
        found = re.search(r'</header><div class="strip" role="navigation" aria-label="Applications">(.*?)</div>', body)
        return [(address, name, bool(on)) for on, address, name in re.findall(r'<a( class=on aria-current=page)? href="([^"]*)"[^>]*>.*?<span class="name">(.*?)</span>', found[1])] if found else []
    def names(self, body): return [name for _, name, _ in self.strip(body)]
    def open(self, body): return [name for _, name, on in self.strip(body) if on]
    def list(self, *folders): (self.home.config / "apps").write_text("".join(f"{folder}\n" for folder in folders))
    def reject(self, app):
        for item in service.inbox(self.home, app): self.assertEqual(service.reject(self.home, item["id"], "the-owner")["result"], "rejected")

    def test_a_view_about_one_application_opens_the_first_tab_and_shows_that_one_alone(self):
        for view in ui.PER_APPLICATION:
            tabs = lambda chosen: [(f"/?only={name}&amp;view={view}", name, name == chosen) for name in ("example", "another")]
            body = self.seen(f"/?view={view}"); header = body.split("</header>")[0]
            self.assertEqual(self.strip(body), tabs("example"), view); self.assertIn("example", self.below(body), view); self.assertNotIn("another", self.below(body), view)
            self.assertIn('Needs you <span class="count due">2</span>', header, view); self.assertNotIn("only=", header, view)   # nothing was chosen: the header is about all of them
            self.assertIn('aria-label="another: 1 needs you"><span class="dot skip"></span><span class="name">another</span><span class="count">1</span></a>', body, view)
            body = self.seen(f"/?view={view}&only=another")
            self.assertEqual(self.strip(body), tabs("another"), view); self.assertIn("another", self.below(body), view); self.assertNotIn("example", self.below(body), view)
    def test_the_other_views_have_a_tab_for_all_of_them_that_leaves_the_choice(self):
        for view in ("needs", "system", "connections"):
            body = self.seen(f"/?view={view}&only=another")
            self.assertEqual(self.strip(body), [(f"/?only=&amp;view={view}", "All", False), (f"/?only=example&amp;view={view}", "example", False), (f"/?only=another&amp;view={view}", "another", True)])
            self.assertNotIn("example", self.below(body), view)
            body = self.seen(html.unescape(self.strip(body)[0][0])); self.assertEqual(self.open(body), ["All"], view)
            for name in ("example", "another"): self.assertIn(name, self.below(body), view)
        self.assertEqual(self.strip(self.seen("/?only=another")), [("/", "All", False), ("/?only=example", "example", False), ("/?only=another", "another", True)])
    def test_the_list_an_item_and_a_single_application_have_no_tabs(self):
        self.assertEqual(self.names(self.seen("/?view=pipeline")), ["example", "another"])
        for path in ("/", "/?view=add", f"/?item={service.inbox(self.home, 'another')[0]['id']}"): self.assertNotIn('class="strip"', self.seen(path), path)
        self.reject("another"); self.list(self.app)
        for path in ("/?only=example", *(f"/?view={view}" for view in VIEWS)): self.assertNotIn('class="strip"', self.seen(path), path)
    def test_an_opened_box_opens_the_tab_of_its_application(self):
        body = self.seen("/?app=another&box=job%2Fpost"); self.assertEqual(self.open(body), ["another"]); self.assertNotIn("example", self.below(body))
        self.assertEqual(self.open(self.seen("/?app=nobody&box=job%2Fpost")), ["example"])
    def test_a_job_that_was_run_leads_back_to_the_tab_of_its_application(self):
        token = re.search(r'name="token" value="([^"]+)"', self.seen("/?view=pipeline"))[1]
        with unittest.mock.patch.object(ui.run, "cycle"):
            status, _, where = self.ask("POST", "/run", {"token": token, "app": "another", "job": "notes"})
            for one in self.server.beside.started: one.join(10)   # it ends while the cycle is still the stand-in
            self.assertEqual(status, 303); self.assertIn("started", where); self.assertTrue(where.endswith("&only=another"), where)
            self.assertEqual(self.open(self.seen(where)), ["another"])
            for app, job in (("nobody", "notes"), ("another", "nothing")):
                status, _, where = self.ask("POST", "/run", {"token": token, "app": app, "job": job})
                self.assertEqual(status, 303); self.assertIn("refused", where); self.assertNotIn("only=", where)
    def test_one_no_longer_listed_that_something_waits_for_has_the_last_tab_and_stays_in_sight(self):
        id = service.inbox(self.home, "another")[0]["id"]
        self.other.rename(self.root / "third"); self.list(self.app, self.root / "nothing")
        body = self.seen("/?view=pipeline")
        self.assertEqual(self.names(body), ["example", "nothing", "another"]); self.assertEqual(self.open(body), ["example"]); self.assertIn("<h3>Of applications no longer listed</h3>", body)
        for path in ("/?view=pipeline", "/?app=nothing&box=job%2Fpost", "/?view=needs", "/?view=needs&only=another", "/?view=pipeline&only=another"): self.assertIn(id, self.seen(path), path)
        self.assertNotIn(id, self.seen("/?view=pipeline&only=example"))
        for view in ui.PER_APPLICATION: self.assertEqual(self.open(self.seen(f"/?view={view}&only=another")), ["another"], view)
    def test_a_name_is_shown_as_text(self):
        self.list(self.app, self.root / "<b>bold"); body = self.seen("/?view=system")
        for text in ('<span class="name">&lt;b&gt;bold</span>', 'aria-label="&lt;b&gt;bold: not usable"', 'href="/?only=%3Cb%3Ebold&amp;view=system"'): self.assertIn(text, body)
        self.assertNotIn("<b>bold", body)
    def test_no_tab_moves_with_how_its_application_stands(self):
        self.reject("example")
        self.assertEqual([one["name"] for one in service.projects(self.home)], ["another", "example"]); self.assertEqual(self.names(self.seen("/?view=pipeline")), ["example", "another"])
        self.assertEqual(service.stop(self.home, "the-owner", "example")["result"], "stopped")
        body = self.seen("/?view=pipeline"); self.assertEqual(self.names(body), ["example", "another"]); self.assertIn('aria-label="example: halted"><span class="dot wrong"></span>', body)
    def test_the_workbench_leaves_room_for_the_tabs_and_not_on_a_narrow_window(self):
        wide, narrow = ui.STYLE.split("@media (max-width: 720px)")
        self.assertIn(".strip ~ .bench { height: calc(100vh - 6.6rem); }", wide); self.assertRegex(narrow, r"\.strip ~ \.bench[^{}]*\{[^}]*height: auto")


if __name__ == "__main__":
    unittest.main()
