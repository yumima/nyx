# SPDX-License-Identifier: AGPL-3.0-only
"""The page opens on every application, and each has a page of its own."""
import http.client, pathlib, sys, threading, unittest, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import service, ui
from test_one_application import Two


class Shown(Two):
    def setUp(self):
        Two.setUp(self)
        self.server = ui.server(self.home, 0); self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
    def ask(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", path, None, {"Host": f"127.0.0.1:{self.port}"})
        answer = conn.getresponse(); body = answer.read().decode(); conn.close()
        return answer.status, body
    def test_the_first_page_lists_every_application_as_a_card_and_each_has_a_page_of_its_own(self):
        for item in service.inbox(self.home, "example"): service.reject(self.home, item["id"], "the-owner")
        before = (self.home.data / "ledger.jsonl").read_bytes()
        status, body = self.ask("/")
        self.assertEqual(status, 200); self.assertNotIn("<script", body)
        for text in ('<a class="agent" href="/?only=another">', '<a class="agent" href="/?only=example">', "<h3>needs you</h3>", "<h3>idle</h3>", 'href="/?only=another&amp;view=needs" aria-label="another: 1 needs you">1 needs you</a>', '<a class="tab on" href="/">Applications</a>', '<a class="tab" href="/?view=pipeline">Pipeline</a>'): self.assertIn(text, body)
        self.assertLess(body.index("<h3>needs you</h3>"), body.index("<h3>idle</h3>")); self.assertNotIn("<h3>halted</h3>", body); self.assertNotIn('class="flows"', body)
        self.assertIn('class="flows"', self.ask("/?view=pipeline")[1]); self.assertIn('<a class="tab on" href="/?view=pipeline">Pipeline</a>', self.ask("/?view=pipeline")[1])
        item = service.inbox(self.home, "another")[0]
        self.assertIn(item["fingerprint"], self.ask(f"/?item={item['id']}")[1])   # an item's link still opens it
        status, body = self.ask("/?only=another")
        self.assertEqual(status, 200); self.assertIn(f'<a href="/?only=another&amp;item={item["id"]}" aria-label="Details: ', body); self.assertIn("needs you", body); self.assertNotIn("example", body.split("</header>")[1])
        self.assertIn("Nothing needs you", self.ask("/?only=example")[1])
        status, body = self.ask("/?only=" + urllib.parse.quote("<b>nobody</b>"))
        self.assertEqual(status, 404); self.assertIn("another", body); self.assertIn("example", body); self.assertIn("&lt;b&gt;nobody", body); self.assertNotIn("<b>nobody", body)
        self.assertIn('class="flows"', self.ask("/?item=&said=started")[1])   # what a button of the pipeline answered is said there, not on the list
        (self.home.config / "apps").write_text(f"{self.app}\n")   # one taken off the list: what waits for it is still in sight, and its page still opens
        body = self.ask("/")[1]; self.assertIn('href="/?only=another"', body); self.assertIn("no application is listed by this name now", body); self.assertEqual(self.ask("/?only=another")[0], 200)
        (self.home.config / "apps").write_text(f"{self.app}\n{self.other}\n")
        service.stop(self.home, "the-owner", "example")
        body = self.ask("/")[1]; self.assertIn("<h3>halted</h3>", body); self.assertIn("halted: ", body)
        self.assertNotIn('action="/resume"', body); self.assertNotIn('name="app"', body)   # no button halts or resumes one application
        self.assertEqual((self.home.data / "ledger.jsonl").read_bytes()[:len(before)], before)


if __name__ == "__main__":
    unittest.main()
