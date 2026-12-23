# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx as a program on a Linux desktop: the page served for a window, and the entry that lists it."""
import pathlib, sys, tempfile, unittest, urllib.request
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import desktop
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class Desktop(Fixture):
    def test_the_window_is_given_the_workbench_of_a_page_served_to_this_computer_only(self):
        seen = []
        def window(url, folder):
            with urllib.request.urlopen(url, timeout=10) as answer: seen.append((url, answer.status, answer.read().decode()))
        self.assertEqual(desktop.run(self.home, port=0, loop=False, show=window), 0)
        (url, status, body), = seen
        self.assertTrue(url.startswith("http://127.0.0.1:")); self.assertTrue(url.endswith("/?view=work")); self.assertEqual(status, 200); self.assertIn("+ New task", body)
        with self.assertRaises(OSError): urllib.request.urlopen(url, timeout=2)   # the window is closed, and the page with it
    def test_a_computer_with_no_window_of_its_own_is_still_shown_the_first_that_opens(self):
        tried = []
        def none(url, folder): tried.append("none"); return False
        def opens(url, folder): tried.append("opens"); return True
        self.assertEqual(desktop.show("http://127.0.0.1:1/", self.root, views=(none, opens)), "opens"); self.assertEqual(tried, ["none", "opens"])
    def test_the_entry_starts_this_nyx_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as share:
            entry = desktop.install(share).read_text()
            self.assertIn(f"Exec={sys.executable} {pathlib.Path(desktop.__file__).with_name('nyx.py')} desktop\n", entry); self.assertIn("Terminal=false", entry)
            self.assertTrue((pathlib.Path(share) / "icons/hicolor/scalable/apps/nyx.svg").read_text().startswith("<svg"))


if __name__ == "__main__":
    unittest.main()
