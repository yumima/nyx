# SPDX-License-Identifier: AGPL-3.0-only
"""With two or more applications the page has a menu of them, and a tab about one application never stacks them."""
import html, http.client, pathlib, re, shutil, subprocess, sys, threading, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service, ui
from test_one_application import ENGINES, Two

VIEWS = ("needs", "work", "pipeline", "system", "agents", "changes", "connections")


class Tabs(Two):
    def setUp(self):
        Two.setUp(self)
        self.server = ui.server(self.home, 0); self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
    def ask(self, method, path, form=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, urllib.parse.urlencode(form) if form is not None else None, {"Cookie": f"nyx-{self.port}={self.server.door}", "Host": f"127.0.0.1:{self.port}", **({"Content-Type": "application/x-www-form-urlencoded"} if form is not None else {})})
        answer = conn.getresponse(); body = answer.read().decode().replace("owner/example", "its repository"); conn.close()   # both applications of the fixture name that repository
        return answer.status, body, answer.getheader("Location") or ""
    def seen(self, path):
        status, body, _ = self.ask("GET", path)
        self.assertEqual(status, 200, path); self.assertNotIn("<script", body.replace(f"<script>{ui.SCRIPT}</script>", "").replace(f"<script>{ui.RENEWS}</script>", "")); self.assertNotIn(' style="', body)
        return body
    def strip(self, body):
        """The menu of a page: (address, name, open) of each entry, none where it has no menu."""
        found = re.search(r'<div class="strip" role="navigation" aria-label="Applications">(.*?)</div>', body)
        return [(address, name, bool(on)) for on, address, name in re.findall(r'<a( class=on aria-current=page)? href="([^"]*)"[^>]*>.*?<span class="name">(.*?)</span>', found[1])] if found else []
    def names(self, body): return [name for _, name, _ in self.strip(body)]
    def open(self, body): return [name for _, name, on in self.strip(body) if on]
    def list(self, *folders): (self.home.config / "apps").write_text("".join(f"{folder}\n" for folder in folders))
    def reject(self, app):
        for item in service.inbox(self.home, app): self.assertEqual(service.reject(self.home, item["id"], "the-owner")["result"], "rejected")

    def test_a_view_about_one_application_opens_the_first_and_shows_that_one_alone(self):
        for view in ui.PER_APPLICATION:
            tabs = lambda chosen: [(f"/?only={name}&amp;view={view}", name, name == chosen) for name in ("example", "another")]
            body = self.seen(f"/?view={view}"); header = re.sub(r'<section class="hood.*?</section>', "", body.split("</header>")[0], flags=re.S)
            self.assertEqual(self.strip(body), tabs("example"), view); self.assertIn("example", self.below(body), view); self.assertNotIn("another", self.below(body), view)
            self.assertIn('>2 need you</a>', header, view); self.assertNotRegex(header, r"only=\w", view)   # nothing was chosen: the header names none
            self.assertIn('aria-label="another: 1 needs you"><span class="dot needs"></span><span class="name">another</span><span class="count">1</span></a>', body, view)
            body = self.seen(f"/?view={view}&only=another")
            self.assertEqual(self.strip(body), tabs("another"), view); self.assertIn("another", self.below(body), view); self.assertNotIn("example", self.below(body), view)
    def test_the_other_views_have_an_entry_for_all_of_them_that_leaves_the_choice(self):
        for view in ("applications", "system", "connections"):
            body = self.seen(f"/?view={view}&only=another")
            self.assertEqual(self.strip(body), [(f"/?only=&amp;view={view}", "All", False), (f"/?only=example&amp;view={view}", "example", False), (f"/?only=another&amp;view={view}", "another", True)])
            self.assertNotIn("example", self.below(body), view)
            body = self.seen(html.unescape(self.strip(body)[0][0])); self.assertEqual(self.open(body), [] if view == "applications" else ["All"], view)   # the list of them is their menu
            for name in ("example", "another"): self.assertIn(name, self.below(body), view)
    def test_a_home_has_the_menu_of_the_others_and_no_entry_for_all(self):
        for path in ("/?only=another", "/?view=needs&only=another", "/chief?only=another", f"/?item={service.inbox(self.home, 'another')[0]['id']}"): self.assertEqual(self.strip(self.seen(path)), [("/?only=example", "example", False), ("/?only=another", "another", True)], path)
        self.assertEqual(self.open(self.seen("/")), ["example"])   # the first listed, whichever needs the owner
    def test_the_list_and_a_single_application_have_no_menu(self):
        self.assertEqual(self.names(self.seen("/?view=pipeline")), ["example", "another"])
        for path in ("/?view=applications", "/?view=add"): self.assertNotIn('class="strip"', self.seen(path), path)
        self.reject("another"); self.list(self.app)
        for path in (f"/?view={view}" for view in VIEWS if view in ui.HOOD): self.assertNotIn('class="strip"', self.seen(path), path)
        for path in ("/", "/?only=example"): self.assertEqual(self.names(self.seen(path)), ["example"], path); self.assertIn("Open a project…</a>", self.seen(path))   # at home it is where another one is opened
    def test_with_one_application_the_list_and_adding_a_project_are_reached_after_anything_was_pressed(self):
        ways = ('<a class="chip" href="/?only=&amp;view=applications">All applications</a>', '<a class="chip" href="/?only=&amp;view=add">Open a project</a>')
        body = self.seen("/?only=another&view=applications")
        for way in ways: self.assertNotIn(way, body)   # with two the menu has All, which leads to the list and its link
        self.reject("another"); self.reject("example"); self.list(self.app)   # nothing needs the owner, so no number leads out of the choice
        pressed = re.search(r'<a class="[^"]*" href="([^"]*)"><svg.*?</svg>Chat</a>', self.seen("/"))[1]
        details = re.search(r'href="([^"]*)">Details</a>', self.seen(html.unescape(pressed)))[1]; self.assertIn("only=example", details)
        tabs = self.seen(self.ask("GET", html.unescape(details))[2]); body = self.seen(html.unescape(re.search(r'href="([^"]*)">Setup</a>', tabs)[1]))
        for way in ways: self.assertIn(way, body)
        body = self.seen("/?only=&view=applications"); self.assertIn('href="/?only=example&amp;view=applications"', body); self.assertIn('href="/?view=add"', body); self.assertNotIn(ways[0], body)
        self.assertIn('action="/add"', self.seen("/?only=&view=add"))
        for way in ways: self.assertIn(way, self.seen("/?only=another&view=applications"))   # nor does one no longer listed hold the owner
    def test_an_opened_box_opens_its_application(self):
        body = self.seen("/?app=another&box=job%2Fpost"); self.assertEqual(self.open(body), ["another"]); self.assertNotIn("example", self.below(body))
        self.assertEqual(self.open(self.seen("/?app=nobody&box=job%2Fpost")), ["example"])
    def test_a_job_that_was_run_leads_back_to_its_application(self):
        token = re.search(r'name="token" value="([^"]+)"', self.seen("/?view=pipeline"))[1]
        with unittest.mock.patch.object(ui.run, "cycle"):
            status, _, where = self.ask("POST", "/run", {"token": token, "app": "another", "job": "notes"})
            for one in self.server.beside.started: one.join(10)   # it ends while the cycle is still the stand-in
            self.assertEqual(status, 303); self.assertIn("started", where); self.assertTrue(where.endswith("&only=another"), where)
            self.assertEqual(self.open(self.seen(where)), ["another"])
            for app, job in (("nobody", "notes"), ("another", "nothing")):
                status, _, where = self.ask("POST", "/run", {"token": token, "app": app, "job": job})
                self.assertEqual(status, 303); self.assertIn("refused", where); self.assertNotIn("only=", where)
    def test_one_no_longer_listed_that_something_waits_for_is_last_and_stays_in_sight(self):
        id = service.inbox(self.home, "another")[0]["id"]
        self.other.rename(self.root / "third"); self.list(self.app, self.root / "nothing")
        body = self.seen("/?view=pipeline")
        self.assertEqual(self.names(body), ["example", "nothing", "another"]); self.assertEqual(self.open(body), ["example"]); self.assertIn("<h3>Of applications no longer listed</h3>", body)
        for path in ("/?view=pipeline", "/?app=nothing&box=job%2Fpost", "/?view=needs", "/?view=needs&only=another", "/?view=pipeline&only=another", "/?only=another"): self.assertIn(id, self.seen(path), path)
        self.assertNotIn(id, self.seen("/?view=pipeline&only=example")); self.assertEqual(self.names(self.seen("/")), ["example", "nothing", "another"])
        for view in ui.PER_APPLICATION: self.assertEqual(self.open(self.seen(f"/?view={view}&only=another")), ["another"], view)
    def test_what_the_record_holds_of_one_no_longer_listed_that_nothing_waits_for_stays_in_sight(self):
        third = self.root / "third"; shutil.copytree(self.other, third); self.list(self.app, self.other, third)
        path = third / ".nyx/app.toml"; path.write_text(path.read_text().replace('name = "another"', 'name = "third"').replace('reads = ["code"]', 'reads = ["code", "owner"]'))
        for told in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "third"], ["update-ref", "refs/remotes/origin/main", "HEAD"]): subprocess.run(["git", "-C", str(third), *told], check=True, capture_output=True)
        run.cycle(self.home, ENGINES); self.reject("third")
        st = self.home.state(); made = st.items(app="third"); self.assertTrue(made); draft, closed = made[0]["id"], made[1]["id"]
        with st.db: st.db.execute("update items set status = 'draft' where id = ?", (draft,))
        st.db.close()
        asking = service.ask(self.home, "third", "notes", "a note of the third", "the-owner"); self.assertEqual(asking["result"], "asked")
        self.list(self.app, self.other)
        for path in ("/?view=pipeline", "/?app=another&box=job%2Fpost"):
            body = self.seen(path); self.assertEqual(self.names(body), ["example", "another"])
            for id in (draft, closed): self.assertEqual(body.count(f"item={id}\""), 1, path)
            self.assertIn(f'<a href="/?ask={asking["reason"]}">a note of the third', body, path)
        self.assertIn("<td>third</td>", self.seen("/?view=agents"))
        for view in ui.PER_APPLICATION: self.assertNotIn("third", self.seen(f"/?view={view}&only=another"), view)   # with one chosen, that one alone
    def test_an_asking_opens_the_home_of_its_application_and_is_followed_there(self):
        self.settings(lambda text: text.replace('reads = ["code"]', 'reads = ["code", "owner"]'))
        id = service.ask(self.home, "another", "notes", "note this one", "the-owner")["reason"]
        body = self.seen(f"/?view=work&ask={id}")
        self.assertEqual(self.open(body), ["another"]); self.assertIn("<h2>note this one</h2>", body); self.assertIn("data-moving=yes", body); self.assertNotIn('http-equiv="refresh"', body); self.assertNotIn("What should be done?", body)   # by the script, which waits while something is typed
        self.assertEqual(self.open(self.seen("/?view=work&ask=nothing")), ["example"])
    def test_an_asking_of_one_no_longer_listed_that_made_nothing_is_listed_and_opens_however_many_are_newer(self):
        self.settings(lambda text: text.replace('reads = ["code"]', 'reads = ["code", "owner"]'))
        st = self.home.state(); st.ask("old0", "third", "notes", "a note of the third", "the-owner")
        for number in range(31): st.ask(f"new{number}", "another", "notes", f"newer {number}", "the-owner")
        st.db.close()
        for number in range(26): run.record(self.home, app="third" if number == 0 else "example", job="notes", stage="decide", result="done")
        self.assertIn("a note of the third", self.seen("/?view=pipeline"))
        body = self.seen("/?view=work&ask=old0"); self.assertIn("<h2>a note of the third</h2>", body)
        self.assertEqual(self.ask("GET", "/?view=work&only=third")[0], 200); self.assertEqual(self.ask("GET", "/?view=work&only=fourth")[0], 404)
        self.assertIn("<td>third</td>", self.seen("/?view=agents")); self.assertNotIn("<td>third</td>", self.seen("/?view=agents&only=example"))
    def test_the_chosen_ones_home_is_one_step_from_every_view(self):
        id = service.inbox(self.home, "another")[0]["id"]
        for path in (*(f"/?view={view}&only=another" for view in VIEWS), f"/?only=another&item={id}"):
            self.assertIn('<a class="tab name" href="/?only=another">Nyx</a>', self.seen(path).split("</header>")[0], path)
    def test_a_name_is_shown_as_text(self):
        self.list(self.app, self.root / "<b>bold"); body = self.seen("/?view=system")
        for text in ('<span class="name">&lt;b&gt;bold</span>', 'aria-label="&lt;b&gt;bold: not usable"', 'href="/?only=%3Cb%3Ebold&amp;view=system"'): self.assertIn(text, body)
        self.assertNotIn("<b>bold", body); self.assertNotIn("<b>bold", self.seen("/?only=%3Cb%3Ebold"))
    def test_no_entry_moves_with_how_its_application_stands(self):
        self.reject("example")
        self.assertEqual([one["name"] for one in service.projects(self.home)], ["another", "example"]); self.assertEqual(self.names(self.seen("/?view=pipeline")), ["example", "another"])
        self.assertEqual(service.stop(self.home, "the-owner", "example")["result"], "stopped")
        body = self.seen("/?view=pipeline"); self.assertEqual(self.names(body), ["example", "another"]); self.assertIn('aria-label="example: halted"><span class="dot off"></span>', body)
    def test_the_tabs_stand_in_the_header_and_in_a_line_of_their_own_where_it_is_too_narrow(self):
        header = self.seen("/?view=system").split("</header>")[0]; self.assertIn('<section class="hood', header); self.assertNotIn(">Details</a>", header)
        wide, narrow = ui.STYLE.split("@media (max-width: 1099px)"); self.assertNotIn(".hood { order", wide); self.assertIn("header .hood { order: 1; flex: 0 0 100%;", narrow); self.assertRegex(wide, r"\.hood \{[^}]*flex-wrap: wrap")


if __name__ == "__main__":
    unittest.main()
