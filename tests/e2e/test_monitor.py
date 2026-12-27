# SPDX-License-Identifier: AGPL-3.0-only
"""The monitor, end to end: an address that answers, one that failed once, one that is down until it answers again, a stop
and a redirect. An address is down only after a second try a minute later; the closed world makes that minute a second
where a test asks for it (NYX_E2E_SOON)."""
import pathlib, subprocess, sys, time, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class Monitor(world.World):
    def monitored(self, path="/"):
        """The application names this address of its site; returns the address."""
        address = f"https://{self.site.host}{path}"; self.begin()
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace("urls = []", f'urls = ["{address}"]')); self.merge()
        self.assertIn("shop: ok", self.nyx("check")); self.assertEqual(self.site.asked, []); return address
    def paths(self): return [path for method, path, body in self.site.asked]
    def test_an_address_that_answers_makes_no_item(self):
        address = self.monitored()
        for count in (1, 2): self.assertIn(f"{address}: up\n", self.nyx("run", "--once")); self.assertEqual(self.paths(), ["/"] * count)
        self.assertEqual(self.items(), [])   # none of its certificate either: it lives for 2 days, and its last third is not reached
        self.assertNotIn(address, self.nyx("inbox", code=None)); self.assertIn(f"shop · {address}: 100% of 2 tries answered", self.nyx("report"))
    def test_one_that_failed_once_waits_for_a_second_try_and_is_no_item_yet(self):
        address = self.monitored()
        for words, said in ((("run", "--once"), 500), (("run", "--once"), None), (("run",), 500)):   # None: it breaks off without an answer
            with self.subTest(words=words, said=said):
                self.site.says["/"] = said; self.site.asked.clear()
                running = subprocess.Popen([sys.executable, str(world.ROOT / "nyx.py"), *words], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self.env, cwd=self.home, start_new_session=True)
                try:
                    end = time.monotonic() + 30
                    while time.monotonic() < end and not self.site.asked: time.sleep(0.1)
                    time.sleep(2)   # long enough for an item, were one made at the first failure
                    self.assertEqual(self.items(), []); self.assertNotIn(address, self.nyx("inbox", code=None))
                    self.assertEqual(self.paths(), ["/"]); self.assertIsNone(running.poll(), "it did not wait for a second try")
                finally: running.terminate(); running.wait(30)   # not killed: the loop ends the programs it started
    def test_one_that_is_down_is_one_item_until_it_answers_and_the_next_outage_is_a_new_one(self):
        address = self.monitored(); self.env["NYX_E2E_SOON"] = "yes"; self.site.says["/"] = 503
        for _ in range(3): self.assertIn(f"{address}: down", self.nyx("run", "--once"))   # one outage, however many rounds
        (item,) = self.items(); self.assertEqual((item["content"]["address"], item["content"]["what"], item["status"]), (address, "down", "waiting")); id = item["id"][:8]; self.assertEqual(self.paths(), ["/"] * 6)
        inbox = self.nyx("inbox"); self.assertIn(id, inbox); self.assertIn(f"{address} is down", inbox); self.assertIn("503", self.nyx("show", id))
        page, ask = self.page(); status, text = ask("GET", "/?view=needs"); self.assertEqual(status, 200); self.assertIn(f"{address} is down", text); page.kill()
        self.site.says.clear(); self.assertIn(f"{address}: up\n", self.nyx("run", "--once")); self.assertEqual(self.items(), []); self.assertIn("it answers again", self.nyx("show", id))
        self.site.says["/"] = 500; self.assertIn(f"{address}: down", self.nyx("run", "--once")); (second,) = self.items(); self.assertNotEqual(second["id"][:8], id); self.assertIn("verified", self.nyx("status"))
    def test_an_outage_is_one_letter_to_the_owner_and_one_when_it_is_over(self):
        address = self.monitored(); settings = self.app / ".nyx/app.toml"
        settings.write_text(settings.read_text().replace("[monitor]\n", '[monitor]\nalarm = "alarms"\n') + '[secrets]\nmail-key = "the mailbox"\n[outputs.alarms]\nconnector = "mail"\nlocation = "smtps://smtp.example.com"\nsecret = "mail-key"\nmax_a_day = 20\n'); self.merge()
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\nalarm_to = "me@example.com"\n'); self.assertIn("shop: ok", self.nyx("check"))
        self.nyx("key", "set", "shop", "mail-key", typed=[f"{self.post.account}:{self.post.password}"])
        self.env["NYX_E2E_SOON"] = "yes"; self.site.says["/"] = 503
        for _ in range(2): self.assertIn(f"{address}: down", self.nyx("run", "--once"))
        (down,) = self.post.letters; self.assertEqual(down["to"], ["me@example.com"]); self.assertIn(b"is down", down["data"]); self.assertIn(b"does not answer since", down["data"]); self.assertNotIn(b"503", down["data"])
        (item,) = self.items(); self.assertEqual((item["kind"], item["content"]["address"]), ("item", address)); self.assertNotIn("alarm", self.nyx("ready", "shop"))   # it lacks nothing
        self.site.says.clear(); self.assertIn(f"{address}: up", self.nyx("run", "--once")); self.nyx("run", "--once"); self.assertEqual(len(self.post.letters), 2)
        self.assertEqual(self.post.letters[1]["to"], ["me@example.com"]); self.assertIn(b"answers again. It was down since", self.post.letters[1]["data"]); self.assertEqual(self.items(), [])
        self.assertNotIn("me@example.com", self.nyx("log", "shop"))
    def test_under_a_stop_no_address_is_asked(self):
        address = self.monitored(); self.site.says["/"] = 500
        for stop in (("stop",), ("stop", "shop")):   # of everything, and of this application alone
            with self.subTest(stop=stop):
                self.nyx(*stop); self.assertNotIn(address, self.nyx("run", "--once")); self.assertEqual((self.site.asked, self.items()), ([], [])); self.nyx("resume", *stop[1:])
        self.site.says.clear(); self.assertIn(f"{address}: up\n", self.nyx("run", "--once")); self.assertEqual(self.paths(), ["/"])
    def test_a_redirect_is_followed_within_the_site_and_another_host_is_never_asked(self):
        address = self.monitored("/old"); self.site.says["/old"] = (301, "/new")
        self.assertIn(f"{address}: up\n", self.nyx("run", "--once")); self.assertEqual(self.paths(), ["/old", "/new"])
        self.site.asked.clear(); self.site.says["/old"] = (302, "https://elsewhere.example.com/")   # it has no stand-in: were it asked, that would be written down
        self.assertIn(f"{address}: up\n", self.nyx("run", "--once"))   # that answer is the site's own
        self.assertEqual((self.paths(), self.strays.read_text(), self.items()), (["/old"], "", []))


if __name__ == "__main__":
    unittest.main()
