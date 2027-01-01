# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx's page opens only to the browser its owner opened it with: a program of an agent reaches every port of this computer, and whoever reads the page can press its buttons."""
import http.client, pathlib, re, shutil, stat, subprocess, sys, threading, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import chief, desktop, nyx, ui
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class OwnDoor(Fixture):
    def setUp(self):
        Fixture.setUp(self); self.server = ui.server(self.home, 0, window=desktop.Shown(self.home)); self.port = self.server.server_address[1]; self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start(); self.way = self.server.opens.partition(str(self.port))[2]
    def ask(self, path, form=None, **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10); conn.request("GET" if form is None else "POST", path, None if form is None else urllib.parse.urlencode(form), {name.replace("_", "-"): one for name, one in headers.items()})
        answer = conn.getresponse(); body = answer.read().decode("utf-8", "replace"); conn.close(); return answer, body
    def test_who_comes_without_the_key_is_shown_nothing_and_changes_nothing(self):
        came, base = self.ask(self.way)[0].headers["Set-Cookie"].partition(";")[0], self.server.base; token = re.search(r'name="token" value="([^"]+)"', self.ask(base + "/", Cookie=came)[1])[1]
        for below, held in (("", {}), ("", {"Cookie": came}), ("/guessed", {"Cookie": came}), (base, {}), (base, {"Cookie": f"nyx-{self.port}=guessed"}), (base, {"Cookie": f"nyx-{self.port}="}), (base, {"Cookie": "nyx-1=" + self.server.door})):   # the key alone, or the folder alone, is not enough
            for path in ("/", "/?only=example&view=launch", "/?view=system", "/chief?only=example", "/chief?only=example&part=talk", "/picture?app=example&name=x", "/out?to=https://example.com", "/voice", "/nothing", "/?door=guessed", "/?door="):
                answer, body = self.ask(below + path, **held); self.assertEqual(answer.status, 403, path); self.assertNotIn("example", body); self.assertNotIn('name="token"', body); below or self.assertNotIn(base, body); self.assertNotIn("Set-Cookie", answer.headers)
            for path in ("/yes", "/merge", "/stop", "/chief-ask", "/close", "/keep", "/window", "/voice-say"):   # even with a token that was seen somewhere
                answer, body = self.ask(below + path, {"token": token, "only": "example", "app": "example", "text": "half a thought"}, X_Nyx_Token=token, X_Nyx="alone", **held); self.assertEqual(answer.status, 403, path); self.assertNotIn(token, body)
        long = self.ask("/approve", {"text": "x" * 70000}); self.assertEqual((long[0].status, long[1]), (403, "refused"))
        self.assertEqual(self.ask(base + "/stop", {"token": token, "app": "example"}, Cookie=came)[0].status, 303); self.assertTrue(list((self.home.config / "stopped").glob("*")))   # the same press, from the owner's browser
    def test_what_was_typed_on_a_page_of_an_earlier_start_is_given_back(self):
        self.assertIn("half a &lt;thought&gt;", self.ask("/chief-ask", {"token": "old", "only": "example", "text": "half a <thought>"})[1])
        answer, body = self.ask("/" + "0" * 32 + "/chief-start", {"text": "half a <thought>"}); self.assertIn("half a &lt;thought&gt;", body); self.assertEqual(answer.headers["X-Frame-Options"], "SAMEORIGIN")   # in the frame it stood in
    def test_each_start_takes_a_port_of_its_own(self):   # a page that was served at the last one could have left a script in the browser that sees the key
        asked = []
        def made(at, *given): asked.append(at); raise OSError("enough")
        with unittest.mock.patch.object(ui.http.server, "ThreadingHTTPServer", made):
            for begin in (lambda: ui.server(self.home), lambda: desktop.run(self.home, loop=False, show=None), lambda: nyx.main(["ui"])): self.assertRaises(OSError, begin)
        self.assertEqual(asked, [("127.0.0.1", 0)] * 3)
    def test_the_address_that_nyx_opens_lets_a_browser_in_and_the_key_leaves_it_at_once(self):
        answer, _ = self.ask(self.way + "&view=work&only=example"); self.assertEqual((answer.status, answer.headers["Location"]), (303, self.server.base + "/?view=work&only=example"))
        for words in ("HttpOnly", "SameSite=Lax", f"Path={self.server.base}/;"): self.assertIn(words, answer.headers["Set-Cookie"])
        answer, body = self.ask(self.server.base + "/", Cookie="other=1; " + answer.headers["Set-Cookie"].partition(";")[0]); self.assertEqual(answer.status, 200); self.assertNotIn(self.server.door, body)
    def test_every_address_of_a_page_stands_below_the_folder_of_its_start(self):
        for path in ("/", "/?only=example", "/?only=example&view=launch", "/?view=system", "/chief?only=example", "/chief?only=example&part=talk", "/nothing"):
            body = self.ask(self.server.base + path, Cookie=f"nyx-{self.port}={self.server.door}")[1]; found = re.findall(r'(?:href|action|src)="(/[^"]*)"', body)
            self.assertTrue(found, path); self.assertEqual([one for one in found if not one.startswith(self.server.base + "/")], [], path)
        with unittest.mock.patch.object(chief, "standing", side_effect=OSError("busy")): self.assertIn('content="5;url=chief?', ui.chief_talk(self.home, "token", "example", "said"))
        for script in ui.SOURCES: self.assertIsNone(re.search(r'(?:href|action|src)="/|fetch[(]"/', script))   # a script asks beside itself, and is sent as its hash says
    def test_the_note_of_a_window_is_read_by_its_owner_alone(self):
        found = []
        def show(url, folder, **more): found.extend((stat.S_IMODE(one.stat().st_mode), url in one.read_text()) for one in (self.home.data / "windows").iterdir() if one.name.isdigit())
        desktop.run(self.home, loop=False, show=show); self.assertEqual(found, [(0o600, True)])
    @unittest.skipUnless(sys.platform == "linux" and shutil.which("bwrap"), "no bubblewrap here")
    def test_a_program_in_a_room_with_the_network_is_shown_nothing(self):
        said = subprocess.run(["bwrap", "--unshare-all", "--share-net", "--ro-bind", "/", "/", "--proc", "/proc", "--dev", "/dev", sys.executable, "-c", f"import http.client; c = http.client.HTTPConnection('127.0.0.1', {self.port}); c.request('GET', '/'); a = c.getresponse(); print(a.status, b'token' in a.read())"], capture_output=True, text=True, timeout=30)
        self.assertEqual(said.stdout.split(), ["403", "False"], said.stderr)


if __name__ == "__main__":
    unittest.main()
