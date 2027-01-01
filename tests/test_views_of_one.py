# SPDX-License-Identifier: AGPL-3.0-only
"""Each view of the page, and each query behind it, for one application alone."""
import http.client, pathlib, re, sys, threading, unittest, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import service, ui
from test_one_application import Two


class Views(Two):
    def setUp(self):
        Two.setUp(self)
        self.server = ui.server(self.home, 0); self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
    def ask(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", path, None, {"Cookie": f"nyx-{self.port}={self.server.door}", "Host": f"127.0.0.1:{self.port}"})
        answer = conn.getresponse(); body = answer.read().decode().replace("owner/example", "its repository"); conn.close()   # both applications of the fixture name that repository
        return answer.status, body
    def test_each_query_of_a_view_answers_for_the_named_application_alone_and_refuses_a_name_not_known(self):
        self.settings(lambda text: text.replace('reads = ["code"]', 'reads = ["code", "owner"]'))   # the second application's jobs take what the owner asks
        self.assertEqual(service.ask(self.home, "another", "notes", "note this", "the-owner")["result"], "asked")
        before = (self.home.data / "ledger.jsonl").read_bytes()
        for query in (service.jobs, service.agents, service.graph, service.recent, service.commits):
            self.assertEqual({one["app"] for one in query(self.home)}, {"example", "another"}, query.__name__); self.assertEqual({one["app"] for one in query(self.home, app="another")}, {"another"}, query.__name__)
        for query in (service.jobs, service.agents, service.asks, service.askable, service.graph, service.recent, service.commits, service.topology):
            with self.assertRaises(service.Unlisted, msg=query.__name__) as refused: query(self.home, app="nothing")
            self.assertIn("example", str(refused.exception))
        self.assertEqual([one["text"] for one in service.asks(self.home, app="another")], ["note this"]); self.assertEqual(service.asks(self.home, app="example"), []); self.assertEqual(len(service.asks(self.home)), 1)
        self.assertEqual({(one["app"], one["job"]) for one in service.askable(self.home, app="another")}, {("another", "notes"), ("another", "post")}); self.assertEqual(service.askable(self.home, app="example"), [])
        self.assertEqual([one["name"] for one in service.topology(self.home, app="another")["applications"]], ["another"]); self.assertEqual(len(service.topology(self.home)["applications"]), 2)
        self.assertEqual((self.home.data / "ledger.jsonl").read_bytes(), before)   # a look leaves no line
    def test_each_view_shows_the_chosen_application_alone_and_every_link_and_form_keeps_it(self):
        before = (self.home.data / "ledger.jsonl").read_bytes()
        for view in (*ui.HOOD, *ui.AT_HOME):
            status, body = self.ask(f"/?view={view}&only=another"); rest, header = re.sub(r'<div class="strip".*?</div>', "", self.below(body), flags=re.S), re.sub(r'<section class="hood.*?</section>', "", body.split("</header>")[0], flags=re.S)
            self.assertEqual(status, 200, view); self.assertNotIn("example", rest, view); self.assertIn("another", rest, view); self.assertIn("example", self.below(self.ask(f"/?view={view}")[1]), view)
            for name in set(ui.TABS.values()) if view in ui.HOOD else (): self.assertIn(f'<a class="tab{" on" if name == ui.TABS[view] else ""}" href="/?only=another&amp;view={name}">', body)
            self.assertIn('<a class="tab name" href="/?only=another">Nyx</a>', header); self.assertNotIn('href="/"', body); self.assertEqual(rest.count('href="/?'), rest.count('href="/?only=another') + rest.count('<a class="begins" href="/?only=&amp;view=add">'), view)   # every link of the page keeps it, but for the menu's other entries and the one that opens another project
            self.assertEqual(header.count('href="/?'), header.count('href="/?only=another') + 1, view)   # and for the number, which is of all of them
            self.assertEqual(body.count("</form>"), body.count('<input type="hidden" name="only" value="another"></form>'), view); self.assertEqual(body.count("</form>"), body.count('name="only"'), view)   # and so does every form, once
            status, body = self.ask(f"/?view={view}&only=" + urllib.parse.quote("<b>nobody</b>"))
            self.assertEqual(status, 404, view); self.assertIn("another", body); self.assertIn("example", body); self.assertNotIn("<b>nobody", body); self.assertNotIn('action="/resume"', body)
        body = self.ask("/?view=agents")[1]; self.assertIn('<a class="tab" href="/?view=changes">Changes</a>', body); self.assertIn('<a class="tab name" href="/">Nyx</a>', body); self.assertNotRegex(re.sub(r'<section class="hood.*?</section>', "", body.split("</header>")[0], flags=re.S), r"only=\w"); self.assertNotIn("only=", self.below(body))
        body = self.ask("/?view=pipeline&only=another")[1]
        self.assertIn(f'href="/?only=another&amp;item={service.inbox(self.home, "another")[0]["id"]}"', body); self.assertNotIn(service.inbox(self.home, "example")[0]["id"], body); self.assertIn('href="/?only=&amp;view=needs">2 need you</a>', body)   # whichever is chosen, as many as the link leads to
        self.assertEqual(self.ask("/?only=&view=needs")[1].count('class="wanted"'), 2); self.assertEqual(self.ask("/?only=another&view=needs")[1].count('class="wanted"'), 1)
        body = self.ask("/?view=pipeline&app=another&box=job%2Fpost")[1]; self.assertNotIn("example", self.below(body)); self.assertNotRegex(re.sub(r'<section class="hood.*?</section>', "", body.split("</header>")[0], flags=re.S), r"only=\w")   # a box opens its application, and chooses none
        self.assertEqual(self.ask("/?only=" + "x" * 300)[0], 404); self.assertEqual(self.ask("/?view=agents&only=" + urllib.parse.quote("/" * 100))[0], 404)   # a name too long to ask a file for is not a known one
        self.assertEqual((self.home.data / "ledger.jsonl").read_bytes(), before)
    def test_a_button_leads_back_to_the_chosen_application_and_one_off_the_list_and_halted_says_so(self):
        token = re.search(r'name="token" value="([^"]+)"', self.ask("/?view=pipeline")[1]).group(1)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("POST", "/run", urllib.parse.urlencode({"token": token, "app": "another", "job": "nothing", "only": "another"}), {"Cookie": f"nyx-{self.port}={self.server.door}", "Host": f"127.0.0.1:{self.port}", "Content-Type": "application/x-www-form-urlencoded"})
        answer = conn.getresponse(); answer.read(); conn.close()
        self.assertEqual(answer.status, 303); self.assertTrue(answer.getheader("Location").endswith("&only=another"), answer.getheader("Location"))
        service.stop(self.home, "the-owner", "another"); (self.home.config / "apps").write_text(f"{self.app}\n")
        for path in ("/?only=another", "/?view=applications&only=another"): self.assertIn("Paused: ", self.ask(path)[1])   # something of it still waits: needs you, and halted is said
        (self.home.config / "apps").write_text(f"{self.app}\n{self.other}\n")
        for item in service.inbox(self.home, "another"): service.reject(self.home, item["id"], "the-owner")
        (self.home.config / "apps").write_text(f"{self.app}\n")
        self.assertIn("no application is listed by this name now", self.ask("/?only=another")[1])
        body = self.ask("/?view=applications&only=another")[1]; self.assertIn("Halted: ", body); self.assertIn("halted", body.split("</header>")[1].split("</h2>")[1][:80])   # nothing waits: halted, not idle

if __name__ == "__main__":
    unittest.main()
