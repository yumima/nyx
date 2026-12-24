# SPDX-License-Identifier: AGPL-3.0-only
"""Each view of the page, and each query behind it, for one application alone."""
import http.client, pathlib, sys, threading, unittest, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import service, ui
from test_one_application import Two

VIEWS = ("work", "pipeline", "system", "agents", "changes")


class Views(Two):
    def setUp(self):
        Two.setUp(self)
        self.server = ui.server(self.home, 0); self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
    def ask(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", path, None, {"Host": f"127.0.0.1:{self.port}"})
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
    def test_each_view_shows_the_chosen_application_alone_and_its_tabs_keep_it(self):
        before = (self.home.data / "ledger.jsonl").read_bytes()
        for view in VIEWS:
            status, body = self.ask(f"/?view={view}&app=another"); rest = body.split("</header>")[1]
            self.assertEqual(status, 200, view); self.assertNotIn("example", rest, view); self.assertIn("another", rest, view); self.assertIn("example", self.ask(f"/?view={view}")[1].split("</header>")[1], view)
            for name in VIEWS: self.assertIn(f'<a class="tab{" on" if name == view else ""}" href="/?view={name}&amp;app=another">', body)
            self.assertIn('<a class="tab" href="/">All applications</a>', body); self.assertEqual(body.count('href="/"'), 1); self.assertIn('<a class="tab" href="/?app=another">another</a>', body)
            status, body = self.ask(f"/?view={view}&app=" + urllib.parse.quote("<b>nobody</b>"))
            self.assertEqual(status, 404, view); self.assertIn("another", body); self.assertIn("example", body); self.assertNotIn("<b>nobody", body); self.assertNotIn('action="/resume"', body)
        self.assertIn('<a class="tab on" href="/?app=another">another</a>', self.ask("/?app=another")[1])
        body = self.ask("/?view=agents")[1]; self.assertIn('<a class="tab" href="/?view=pipeline">Pipeline</a>', body); self.assertIn('<a class="tab" href="/">Applications</a>', body)
        body = self.ask("/?view=pipeline&app=another")[1]
        self.assertIn(f'href="/?item={service.inbox(self.home, "another")[0]["id"]}"', body); self.assertNotIn(f'href="/?item={service.inbox(self.home, "example")[0]["id"]}"', body); self.assertIn("2 for your yes", body)   # the header counts this computer's
        self.assertEqual(self.ask("/?app=nobody&box=job%2Fpost")[0], 404)
        self.assertEqual((self.home.data / "ledger.jsonl").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
