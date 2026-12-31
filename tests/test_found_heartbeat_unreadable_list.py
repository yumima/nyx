# SPDX-License-Identifier: AGPL-3.0-only
"""The heartbeat ends for good, and says nothing, where the list of applications can't be read after 26 hours without a cycle."""
import functools, pathlib, sys, threading, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import ops
import test_ops, test_path


class UnreadableList(test_ops.Fixture):
    def test_a_list_of_applications_that_cant_be_read_is_said_and_does_not_end_the_heartbeat(self):
        (self.home.config / "host.toml").write_text('heartbeat = "https://watch.example.com/nyx"\n' + test_path.HOST)
        st = self.home.state()
        try: st.say("cycle", str(int(time.time()) - 27 * 3600))   # the last cycle that came to its end
        finally: st.db.close()
        (self.home.config / "apps").write_bytes(b"/srv/caf\xe9\n")   # a folder's name that is not UTF-8
        over, lines, bodies, broke = threading.Event(), [], [], []
        self.addCleanup(over.set)
        def say(line): lines.append(line); over.set()   # one line is enough: the heartbeat ends as it does with the loop
        beat = functools.partial(ops.pulse, send=lambda url, body: bodies.append(body), started=0)
        with unittest.mock.patch.object(threading, "excepthook", lambda what: broke.append(what.exc_type.__name__)):
            ops.beating(self.home, say, over, every=0.01, beat=beat).join(10)
        self.assertEqual(broke, [], "the heartbeat's thread broke off, and tells the watcher nothing even once the list is mended")
        self.assertEqual(len(lines), 1, "what stands in the way was not said")
        self.assertEqual(bodies, [])   # and what can't be read was not said to be well


if __name__ == "__main__":
    unittest.main()
