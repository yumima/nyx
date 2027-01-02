# SPDX-License-Identifier: AGPL-3.0-only
"""Everything the page offers is pressed, in Nyx's real window with a real mouse, on sample data: each link, fold and button of each page. What a person finds with one press is to be found here first."""
import json, os, pathlib, signal, subprocess, sys, tempfile, threading, time, unittest, unittest.mock
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import run, ui, version
from test_links_out import hidden, reaches
from test_page_reads_once import Kept
OUTSIDE = ["https://code.example/o/r/pull/1", "https://social.example/@me/1"]


def walk(address, mode, *starts, seconds=240, longer=40):
    """What tests/walk.py told of its walk, None where it told nothing, and the end of its log and of its errors. One that doesn't end by itself is ended here, with every program it started."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        words = hidden(folder, sys.executable, str(ROOT / "tests/walk.py"), str(ROOT), address, folder + "/walk", mode, *starts); words[2:2] = [f"WALK={seconds}", f"TMPDIR={folder}"]
        out, errors, log, late = pathlib.Path(folder, "out"), pathlib.Path(folder, "errors"), pathlib.Path(folder, "walk/log"), ""
        with open(out, "w") as told, open(errors, "w") as wrong: began = subprocess.Popen(words, stdout=told, stderr=wrong, start_new_session=True)   # files, not pipes: a program left over could hold a pipe open
        try: began.wait(seconds + longer)
        except subprocess.TimeoutExpired: late = f"it was ended after {seconds + longer} seconds\n"
        finally:
            if began.poll() is None:
                os.killpg(began.pid, signal.SIGTERM); time.sleep(1)   # the screen takes its lock in /tmp away; not waited for, so that the group's number stays its own
                os.killpg(began.pid, signal.SIGKILL); began.wait()
        found = [line for line in out.read_text(errors="replace").splitlines() if line.startswith("{")]
        kept = log.read_text(errors="replace")[-3000:] if log.exists() else ""
        return json.loads(found[-1]) if found and not late else None, f"{late}its log:\n{kept or 'none: the walk never began'}\nits errors:\n{errors.read_text(errors='replace')[-1500:]}"


@unittest.skipUnless(reaches(), "needs GTK with WebKit, xvfb-run and dbus-run-session")
class Walked(Kept):
    def walked(self, mode, handed, **least):
        def more(st):
            st.add_item("hub", "example", "fix", "pull-request", {"title": "a change at its code host", "branch": "nyx/fix-0", "commit": "1" * 40}, ()); st.set_item("hub", run.HELD, "kept by the test", ref=OUTSIDE[0])
            st.add_item("gone", "example", "post", "outbox", {"text": "a post that is out"}, ()); st.set_item("gone", run.DONE, "posted", ref=OUTSIDE[1])
        empty = self.root / "no copy of Nyx"; empty.mkdir(); there = unittest.mock.patch.object(version, "HERE", empty); there.start(); self.addCleanup(there.stop)   # every button is pressed, the one that looks for a newer version too: it asks nobody from here
        self.record(more); server = ui.server(self.home, 0); self.addCleanup(server.server_close); self.addCleanup(server.shutdown); threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        told, shown = walk(f"http://127.0.0.1:{server.server_address[1]}{server.base}#{server.door}", mode, "/", "/?only=example&view=done", "/?only=example&item=gone")
        self.assertTrue(told, shown)
        self.assertEqual(told["bad"], [], shown); self.assertEqual(told["done"]["left"], 0, "not all of it was walked\n" + shown);self.assertEqual(told["handed"], handed)
        for what, count in least.items(): self.assertGreater(told["done"][what], count, what)   # that it walked at all
    def test_every_link_leads_where_it_says_and_the_window_stays_with_nyx(self): self.walked("links", OUTSIDE, pages=20, links=30, outs=3)


for name in [name for name in dir(Kept) if name.startswith("test_")]:
    setattr(Walked, name, None)   # its set-up, without its tests


if __name__ == "__main__":
    unittest.main()
