# SPDX-License-Identifier: AGPL-3.0-only
"""The walk through the window always ends, and says where it stood: a first page that never comes, a page that holds it, a walk that is ended from outside, one that never began."""
import http.server, pathlib, subprocess, sys, threading, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import test_window_walked   # the module, not its class, whose walk would run here again
from test_links_out import reaches


@unittest.skipUnless(reaches(), "needs GTK with WebKit, xvfb-run and dbus-run-session")
class Ends(unittest.TestCase):
    def serve(self, silent):
        """A page whose link leads to one that never stops working; with silent, no page is ever answered."""
        over = threading.Event()
        class Page(http.server.BaseHTTPRequestHandler):
            def log_message(self, *told): pass
            def do_GET(self):
                if silent: over.wait(60); return
                body = b"<script>for(;;);</script>" if self.path == "/held" else b'<header><a href="/">home</a></header><a href="/held">on</a>'
                self.send_response(200); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page); server.daemon_threads = True
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown); self.addCleanup(over.set)
        return f"http://127.0.0.1:{server.server_address[1]}"
    def test_a_first_page_that_never_comes_ends_the_walk(self):
        told, shown = test_window_walked.walk(self.serve(True), "links", "/", seconds=5, longer=60)
        self.assertTrue(told, shown); self.assertEqual(told["bad"], [["the first page never loaded"]]); self.assertIn("the first page never loaded", shown)
    def test_a_step_that_never_ends_is_cut_off_and_named(self):
        told, shown = test_window_walked.walk(self.serve(False), "links", "/", seconds=10, longer=90)   # time enough for a busy computer to reach the link
        self.assertTrue(told, shown); self.assertIn(["the walk was stuck in one step"], told["bad"], shown); self.assertIn("STUCK in", shown); self.assertIn("in walk\n", shown)
    def test_a_walk_ended_from_outside_shows_its_log_and_leaves_nothing_running(self):
        started, real = [], subprocess.Popen
        def kept(*words, **how): started.append(real(*words, **how)); return started[-1]
        with unittest.mock.patch.object(test_window_walked.subprocess, "Popen", kept): told, shown = test_window_walked.walk(self.serve(True), "links", "/", seconds=60, longer=-45)
        self.assertIsNone(told); self.assertIn("it was ended after 15 seconds", shown); self.assertIn("BEGUN", shown)
        def left(): return [one for one in subprocess.run(["ps", "-A", "-o", "pgid=,stat="], capture_output=True, text=True, check=True).stdout.splitlines() if one.split()[0] == str(started[0].pid) and "Z" not in one.split()[1]]
        until = time.monotonic() + 10
        while left() and time.monotonic() < until: time.sleep(.1)
        self.assertEqual(left(), [])


class NeverBegan(unittest.TestCase):
    def test_a_walk_that_never_began_is_told_as_that(self):
        with unittest.mock.patch.object(test_window_walked, "hidden", lambda folder, *words: ["env", "-i", sys.executable, "-c", "import sys; sys.exit('no screen')"]): told, shown = test_window_walked.walk("http://127.0.0.1:9", "links", "/", seconds=30)
        self.assertIsNone(told); self.assertIn("the walk never began", shown); self.assertIn("no screen", shown)


if __name__ == "__main__":
    unittest.main()
