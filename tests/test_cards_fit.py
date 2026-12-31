# SPDX-License-Identifier: AGPL-3.0-only
"""The cards of the picture of an application's jobs, drawn by the real window: whatever an engine is called and however much a job's record counts, no row of tags is cut off by the card's edge."""
import itertools, json, pathlib, subprocess, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import ui
from test_links_out import hidden, reaches

LOOKS = r'''
import json, sys; sys.path.insert(0, sys.argv[1]); import desktop
Gdk, GLib, Gtk, WebKit2 = desktop.toolkit(); view = WebKit2.WebView(); window = Gtk.Window(); window.set_default_size(1500, 900); window.add(view); window.show_all()
SEES = """JSON.stringify([...document.querySelectorAll(".in.job")].filter(one => one.closest("svg")).map(one => { const edge = one.getBoundingClientRect(); return [one.querySelector(".tags").innerText, Math.round(one.querySelector(".tags").getBoundingClientRect().bottom - edge.bottom)]; }))"""
def look(): view.evaluate_javascript(SEES, -1, None, None, None, came)
def came(v, r):
    try: said = v.evaluate_javascript_finish(r).to_string()
    except GLib.GError: said = "[]"
    if said != "[]": print(said, flush=True); __import__("os")._exit(0)
    GLib.timeout_add(300, look)   # a busy computer has not laid the page out yet
view.connect("load-changed", lambda v, event: event == WebKit2.LoadEvent.FINISHED and GLib.timeout_add(400, look))
view.load_html(open(sys.argv[2]).read(), None); GLib.timeout_add(60000, lambda: __import__("os")._exit(3)); Gtk.main()
'''


class CardsFit(unittest.TestCase):
    @unittest.skipUnless(reaches(), "needs GTK with WebKit, xvfb-run and dbus-run-session")
    def test_no_row_of_tags_is_cut_off(self):
        node = {"kind": "job", "state": "idle", "problem": "", "last": "", "schedule": "on new", "ran": 1.0}; pictures = []
        for engine, mode, (opened, right, wrong) in itertools.product(("hearth", "claude-code", "claude-code-strong", "claude-code-builder", "WWWWWWWWWWWWWWWW", "an-engine-with-quite-a-long-name-of-its-own"), ("draft", "shadow", "autonomous"), ((0, 0, 0), (1, 0, 0), (0, 11, 1), (12, 340, 25))):
            for columns in (1, 5):   # one job, and as many beside each other as make the cards narrow
                nodes = [node | {"id": f"job/{at}", "name": f"job{at}", "column": at, "engine": engine, "mode": mode, "open": opened, "right": right, "wrong": wrong} for at in range(columns)]
                pictures.append(ui.drawn({"app": "example", "nodes": nodes, "edges": []}, "t"))
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            page = pathlib.Path(folder) / "page.html"; page.write_text(f"<!doctype html><meta charset=utf-8><style>{ui.STYLE}</style>" + "".join(pictures))
            ran = subprocess.run(hidden(folder, sys.executable, "-c", LOOKS, str(ROOT), str(page)), capture_output=True, text=True, timeout=90)
        self.assertEqual(ran.returncode, 0, ran.stderr[-800:]); cards = json.loads(ran.stdout.strip().splitlines()[-1]); self.assertEqual(len(cards), 72 * 6)
        self.assertEqual([one for one in cards if one[1] > -4], [])


if __name__ == "__main__":
    unittest.main()
