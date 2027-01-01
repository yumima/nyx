# SPDX-License-Identifier: AGPL-3.0-only
"""Everything the page offers is pressed, in Nyx's real window with a real mouse, on sample data: each link, fold and button of each page. What a person finds with one press is to be found here first."""
import json, pathlib, subprocess, sys, tempfile, threading, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import run, ui
from test_links_out import hidden, reaches
from test_page_reads_once import Kept
OUTSIDE = ["https://code.example/o/r/pull/1", "https://social.example/@me/1"]


@unittest.skipUnless(reaches(), "needs GTK with WebKit, xvfb-run and dbus-run-session")
class Walked(Kept):
    def walked(self, mode, handed, **least):
        def more(st):
            st.add_item("hub", "example", "fix", "pull-request", {"title": "a change at its code host", "branch": "nyx/fix-0", "commit": "1" * 40}, ()); st.set_item("hub", run.HELD, "kept by the test", ref=OUTSIDE[0])
            st.add_item("gone", "example", "post", "outbox", {"text": "a post that is out"}, ()); st.set_item("gone", run.DONE, "posted", ref=OUTSIDE[1])
        self.record(more); server = ui.server(self.home, 0); self.addCleanup(server.server_close); self.addCleanup(server.shutdown); threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            ran = subprocess.run(hidden(folder, sys.executable, str(ROOT / "tests/walk.py"), str(ROOT), f"http://127.0.0.1:{server.server_address[1]}{server.base}#{server.door}", folder + "/walk", mode, "/", "/?only=example&view=done", "/?only=example&item=gone"), capture_output=True, text=True, timeout=330)
        found = [line for line in ran.stdout.splitlines() if line.startswith("{")]; self.assertTrue(found, ran.stderr[-1500:]); told = json.loads(found[-1])
        self.assertEqual(told["bad"], []); self.assertEqual(told["done"]["left"], 0, "not all of it was walked"); self.assertEqual(told["handed"], handed)
        for what, count in least.items(): self.assertGreater(told["done"][what], count, what)   # that it walked at all
    def test_every_link_leads_where_it_says_and_the_window_stays_with_nyx(self): self.walked("links", OUTSIDE, pages=20, links=30, outs=3)


for name in [name for name in dir(Kept) if name.startswith("test_")]:
    setattr(Walked, name, None)   # its set-up, without its tests


if __name__ == "__main__":
    unittest.main()
