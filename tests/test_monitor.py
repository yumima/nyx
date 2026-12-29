# SPDX-License-Identifier: AGPL-3.0-only
"""The monitor: each address asked, one item for each that is down, and what can't be told said as unknown."""
import contextlib, http.server, io, json, os, pathlib, shutil, socket, ssl, subprocess, sys, threading, time, tomllib, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import monitor, nyx, run, service, state
import test_path
from test_path import APP, ENGINES

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
patch = unittest.mock.patch.object


def serving(case, context=None):
    """A server for one test: (its address, {path: (status, Location or None)}, the paths it was asked for). A path not named answers 200."""
    answers, asked = {}, []
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            asked.append(self.path); status, to = answers.get(self.path, (200, None))
            self.send_response(status)
            if to: self.send_header("Location", to)
            self.send_header("Content-Length", "0"); self.end_headers()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    if context: server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    case.addCleanup(server.server_close); case.addCleanup(server.shutdown)
    return f"{'https' if context else 'http'}://127.0.0.1:{server.server_address[1]}", answers, asked


class Monitor(Fixture):
    def setUp(self):
        super().setUp()
        self.site, self.answers, self.asked = serving(self)
        self.a, self.b, self.waited, self.now = f"{self.site}/a", f"{self.site}/b", [], int(time.time())
        self.monitored(self.a, self.b)
    def monitored(self, *urls):
        (self.app / ".nyx/app.toml").write_text(APP.replace("urls = []", f"urls = {json.dumps(urls)}")); self.commit("addresses")
    def round(self, after=0, **more): return monitor.watch(self.home, **{"now": self.now + after, "sleep": self.waited.append, **more})
    def fails(self, *paths, status=503): self.answers.update({path: (status, None) for path in paths})

    def test_an_address_that_is_down_is_one_item_until_it_answers_again(self):
        self.fails("/a")
        self.assertEqual(self.round(), [("example", self.a, "down", "answered 503"), ("example", self.b, "up", "")]); self.assertEqual(self.waited, [60])
        self.round(300); self.round(600)
        (item,) = service.inbox(self.home)
        self.assertEqual((item["kind"], item["job"], item["rank"]), ("item", nyx.MONITOR, 1)); self.assertEqual(service.item(self.home, item["id"])["times"], 3)
        self.assertIn(f"{self.a} is down since ", item["reason"])
        self.assertTrue(any(line.startswith(f"example · {self.a}: DOWN now; 0% of 6 tries answered") for line in service.report_lines(self.home)))
        self.answers.clear(); self.round(900)
        self.assertEqual(service.inbox(self.home), []); self.assertEqual(service.item(self.home, item["id"])["reason"], "it answers again, after 15 minutes")
        self.fails("/a", status=404); self.round(1200)
        (again,) = service.inbox(self.home); self.assertNotEqual(again["id"], item["id"]); self.assertIn("answered 404", again["reason"])
        said = [line["result"] for line in service.log(self.home, limit=None) if line.get("stage") == "monitor" and line.get("ref") == self.a]
        self.assertEqual(said, ["down", "up", "down"])   # said when it changes, not each round
    def test_an_address_added_between_the_two_tries_waits_for_the_next_round(self):
        self.monitored(self.a); self.fails("/a")
        self.assertEqual([address for app, address, stands, why in self.round(sleep=lambda seconds: self.monitored(self.a, self.b))], [self.a])
        with patch(run, "stopped", side_effect=["halted", None, None, None]): self.assertEqual(self.round(300), [])
    def test_one_failed_try_is_not_an_outage(self):
        self.fails("/a")
        self.assertEqual([stands for app, address, stands, why in self.round(sleep=lambda seconds: self.answers.clear())], ["up", "up"])
        self.assertEqual(service.inbox(self.home), [])
        self.assertIn(f"example · {self.a}: 50% of 2 tries answered", service.report_lines(self.home))   # not down, and not hidden either
    def test_when_everything_fails_at_once_it_is_unknown_and_changes_no_item(self):
        silent = patch(monitor, "ask", lambda address: (monitor.SILENT, None)); silent.start()
        self.assertEqual([(stands, why) for app, address, stands, why in self.round()], [("unknown", monitor.OFFLINE)] * 2); self.assertEqual(service.inbox(self.home), [])
        lines = [line for line in service.report_lines(self.home) if self.site in line]
        self.assertEqual(len(lines), 2); self.assertTrue(all("unknown" in line and "%" not in line for line in lines), lines)
        silent.stop(); self.fails("/a"); self.round(300); (item,) = service.inbox(self.home)
        with silent: self.round(600)
        (still,) = service.inbox(self.home); self.assertEqual(still["id"], item["id"]); self.assertEqual(service.item(self.home, item["id"])["times"], 1)
    def test_an_answer_that_says_no_proves_the_network_so_one_address_alone_can_be_down(self):
        self.monitored(self.a); self.fails("/a")
        self.assertEqual(self.round(), [("example", self.a, "down", "answered 503")]); self.assertEqual(len(service.inbox(self.home)), 1)
        self.monitored(self.a, "http://silent.example.com/"); real = monitor.ask
        with patch(monitor, "ask", lambda address: real(address) if address == self.a else (monitor.SILENT, None)):
            self.assertEqual([stands for app, address, stands, why in self.round(300)], ["down", "unknown"])   # one on this computer shows nothing of the way out
        far = ["https://one.example.com/", "https://two.example.com/"]; self.monitored(*far)
        for why in ("answered 503", monitor.SHUT, monitor.DROPPED, f"{monitor.UNTRUSTED}: certificate has expired"):
            with self.subTest(why), patch(monitor, "ask", lambda address: (why, None) if address == far[0] else (monitor.SILENT, None)):
                self.assertEqual([stands for app, address, stands, why in self.round(600)], ["down", "down"])
    def test_why_an_address_can_not_be_asked_is_said_in_nyxs_own_words(self):
        with socket.socket() as silent:
            silent.bind(("127.0.0.1", 0)); silent.listen()
            with socket.socket() as probe: probe.bind(("127.0.0.1", 0)); shut = probe.getsockname()[1]   # held by nobody: macOS leaves one that is only held without an answer
            self.assertEqual(monitor.ask(f"http://127.0.0.1:{shut}/"), ("it refused the connection", None))
            taken = threading.Thread(target=lambda: silent.accept()[0].close(), daemon=True); taken.start()
            self.assertEqual(monitor.ask(f"http://127.0.0.1:{silent.getsockname()[1]}/"), (monitor.DROPPED, None)); taken.join(5)
            with patch(monitor, "SECONDS", 0.2): self.assertEqual(monitor.ask(f"http://127.0.0.1:{silent.getsockname()[1]}/"), ("no answer in 10 seconds", None))
        with patch(socket, "getaddrinfo", side_effect=socket.gaierror(-2, "unknown")): self.assertEqual(monitor.ask("http://nowhere.example.com/"), ("its name is not found", None))
        with patch(monitor.http.client, "HTTPConnection", side_effect=ConnectionRefusedError) as made: monitor.ask("http://[::1]/")
        self.assertEqual(made.call_args.args, ("::1", 80))   # its last part is not taken for a port
        held = threading.Event(); self.addCleanup(held.set)
        with patch(monitor, "SECONDS", -0.9), patch(monitor, "ask", lambda address: held.wait(5)): self.assertEqual(monitor.tries(["x"]), {"x": (monitor.SILENT, None)})   # whatever it hangs in, the round goes on
    def test_a_redirect_is_followed_within_its_host_and_no_further(self):
        self.answers.update({"/old": (301, "/gone"), "/gone": (410, None)}); self.assertEqual(monitor.ask(f"{self.site}/old"), ("answered 410", None))
        other, answers, asked = serving(self)
        for to in ("http://[bad/", f"{self.site.rsplit(':', 1)[0]}:99999/"): self.answers["/odd"] = (302, to); self.assertEqual(monitor.ask(f"{self.site}/odd"), ("", None), to)
        self.answers["/round"] = (301, "/round"); self.assertEqual(monitor.ask(f"{self.site}/round"), ("answered with more than 5 redirects", None))
        self.answers["/away"] = (302, other.replace("127.0.0.1", "localhost") + "/x")
        self.assertEqual(monitor.ask(f"{self.site}/away"), ("", None)); self.assertEqual(asked, [])
    @unittest.skipUnless(shutil.which("openssl"), "needs the openssl program")
    def test_a_certificate_that_is_not_valid_is_a_cause_and_one_that_ends_soon_an_item(self):
        key, certificate = self.root / "key.pem", self.root / "certificate.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out", str(certificate), "-days", "5", "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1"], check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); context.load_cert_chain(certificate, key)
        site, answers, asked = serving(self, context); address = f"{site}/"; self.monitored(address)
        why, ends = monitor.ask(address); self.assertTrue(why.startswith("its certificate is not valid: "), why); self.assertIsNone(ends)
        with patch(monitor, "SHARE", 0.5), patch(monitor, "trusted", lambda: ssl.create_default_context(cafile=str(certificate))):
            self.assertEqual(self.round(), [("example", address, "up", "")])
            (item,) = service.inbox(self.home); self.assertEqual((item["rank"], item["content"]["what"], item["content"]["address"]), (2, "certificate", address))
            self.round(300); (same,) = service.inbox(self.home); self.assertEqual(same["id"], item["id"])
            real = monitor.ask
            with patch(monitor, "ask", lambda address: (real(address)[0], (real(address)[1][0] + 86400, 86400 * 5))): self.round(450)
            (other,) = service.inbox(self.home); self.assertNotEqual(other["id"], item["id"]); self.assertIn("now ends on", service.item(self.home, item["id"])["reason"]); item = other   # another certificate, another item
            with patch(monitor, "SHARE", 3): self.round(600)   # most of its life is left
        self.assertEqual(service.inbox(self.home), []); self.assertIn("its certificate now ends on ", service.item(self.home, item["id"])["reason"])
    def test_a_round_waits_for_no_job_comes_every_five_minutes_and_its_items_take_no_answer(self):
        self.fails("/a")
        with state.working(self.home.data, "example"): self.assertEqual(len(self.round()), 2)
        self.assertEqual(self.round(299, due_only=True), []); self.assertEqual(len(self.round(-86400, due_only=True)), 2); self.round(0); self.assertEqual(len(self.round(300, due_only=True)), 2)
        (item,) = service.inbox(self.home); own = {"result": "refused", "reason": service.OWN}
        self.assertEqual(self.yes(item), own); self.assertEqual(service.reject(self.home, item["id"], "the-owner"), own)
        self.assertEqual(service.edit(self.home, item["id"], {"title": "x"}, "the-owner"), own); self.assertEqual(service.judge(self.home, item["id"], "wrong", "", "the-owner"), own)
        self.assertNotIn(("example", nyx.MONITOR), service.records(self.home))
        import ui; body = ui.page(self.home, "t", chosen=item["id"]); self.assertIn(service.OWN, body.replace("&#x27;", "'"))
        for path in ("/approve", "/reject", "/judge", "/edit"): self.assertNotIn(f'action="{path}"', body)
        st = self.home.state(); text = run.summary(st, run.applications(self.home)["example"], self.now); st.db.close()
        self.assertIn("0 wait for a person's yes", text)   # that issue may be public
        run.cycle(self.home, ENGINES); self.assertEqual(service.item(self.home, item["id"])["status"], "waiting")
    def test_the_commands_say_what_is_down(self):
        def command(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): code = nyx.main(list(args))
            return code, out.getvalue()
        self.fails("/a")
        with patch(monitor, "watch", side_effect=KeyError): code, said = command("run", "--once")
        self.assertEqual(code, 0); self.assertIn("monitor: this round failed: KeyError", said); self.assertIn("notes", said)   # and the jobs were done
        with patch(monitor.time, "sleep"): code, said = command("run", "--once")
        self.assertEqual(code, 0); self.assertIn(f"{'example':<16} {nyx.MONITOR:<14} {self.a}: down: answered 503\n", said); self.assertIn(f"{self.b}: up\n", said)
        for words in (("status",), ("status", "example")): self.assertIn(f"DOWN: {self.a}", command(*words)[1])
        self.assertNotIn("needs you:", command("status")[1]); self.assertIn("1 goes on by itself", command("status")[1])   # it takes no answer, so it is not counted as the owner's
        self.assertIn(f"{self.a} does not answer. This closes by itself when the address answers again.", command("inbox")[1]); self.assertEqual(service.status(self.home)["down"], {"example": [self.a]})
    def test_an_address_taken_out_closes_its_item_and_a_stop_asks_nothing(self):
        self.fails("/a"); self.round(); (item,) = service.inbox(self.home)
        self.monitored(self.b); self.assertEqual(self.round(300), [("example", self.b, "up", "")])
        self.assertEqual(service.inbox(self.home), []); self.assertIn("no longer in [monitor] urls", service.item(self.home, item["id"])["reason"])
        self.fails("/b"); self.asked.clear()
        self.assertEqual(self.round(400, sleep=lambda seconds: service.stop(self.home, "the-owner")), []); self.assertEqual(self.asked, ["/b"])   # a stop between the two tries
        service.resume(self.home, "the-owner"); self.round(500); self.assertEqual(len(service.inbox(self.home)), 1)
        apps = self.home.config / "apps"; kept = apps.read_text(); apps.write_text(""); self.round(550); self.assertEqual(service.inbox(self.home), []); apps.write_text(kept)   # its application is no longer listed
        service.stop(self.home, "the-owner"); self.asked.clear()
        self.assertEqual(self.round(600), []); self.assertEqual(self.asked, [])
    def test_only_a_plain_address_is_monitored_and_no_job_has_the_monitors_name(self):
        files = nyx.read_folder(self.app)
        load = lambda url: nyx.load({**files, "app.toml": APP.replace("urls = []", f"urls = {json.dumps([url])}").encode()})
        for url in ("ftp://x.example.com", "https://", "https://a b", "https://me:pw@example.com/", "https://x:99999/", "example.com"):
            config, wrong = load(url); self.assertIsNone(config, url); self.assertIn("monitor.urls", " ".join(wrong), url)
            if url: self.assertNotIn(url, " ".join(wrong))   # what is said is recorded, and an address can carry a password
        for url in ("https://example.com", "http://[::1]:80/a?b=c"): self.assertEqual(load(url)[1], [], url)
        self.assertIn("jobs.nyx monitor: this name is Nyx's own", " ".join(nyx.shape(tomllib.loads(APP.replace("[jobs.notes]", '[jobs."nyx monitor"]'))))); self.assertNotIn("Nyx's own", " ".join(nyx.shape(tomllib.loads(APP.replace("[jobs.notes]", "[jobs.monitor]")))))
    def test_a_round_that_fails_is_said_when_that_changes_and_the_next_one_comes(self):
        over, lines, rounds = threading.Event(), [], iter([None, OSError, OSError, None])
        def watch(home, due_only):
            try: failure = next(rounds)
            except StopIteration: over.set(); return []
            if failure: raise failure
            return []
        monitor.beside(self.home, lines.append, over, every=0.01, watch=watch).join(5); self.assertTrue(over.is_set())
        self.assertEqual(lines, ["monitor: this round failed: OSError", "monitor: asking again"])
    def test_how_long_it_lasted_is_said_to_the_minute(self):
        self.assertEqual([run.lasted(seconds) for seconds in (0, 959, 3900, 187200)], ["1 minute", "15 minutes", "1 hour 5 minutes", "2 days 4 hours"])


if __name__ == "__main__":
    unittest.main()
