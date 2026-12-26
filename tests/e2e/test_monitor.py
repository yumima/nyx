# SPDX-License-Identifier: AGPL-3.0-only
"""The monitor, end to end, as far as it goes within seconds: an address that answers, one that failed once, a stop and
a redirect. An address is down only after a second try a minute later, and no setting shortens that minute: the item of
one that is down, and its end, are tested in tests/test_monitor.py."""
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
