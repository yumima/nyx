# SPDX-License-Identifier: AGPL-3.0-only
"""`nyx update` that is asked to end while it tests a version, by a closed terminal or a signal, ends what the tests started and takes its working copy away."""
import contextlib, io, os, pathlib, signal, subprocess, sys, tempfile, threading, time, unittest, unittest.mock
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import nyx, ops, run

LONG = '''import os, pathlib, subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
note = pathlib.Path(os.environ["CHILD"])
beside = note.with_name("child.new")
beside.write_text(str(child.pid))
beside.replace(note)
time.sleep(60)
'''
UPDATE = '''import pathlib, signal, sys
signal.signal(signal.SIGHUP, signal.SIG_DFL)   # these tests may themselves run under nohup
signal.signal(signal.SIGINT, signal.default_int_handler)   # or in the background of a script, where Ctrl-C is ignored
root, copy, config, data = sys.argv[1:]
sys.path.insert(0, root)
import nyx, ops, run
ops.update(copy, run.Home(pathlib.Path(config), pathlib.Path(data)))
'''


def until(true, seconds=20):
    """Wait for this to be so: whether it was in time."""
    end = time.monotonic() + seconds
    while not (so := true()) and time.monotonic() < end:
        time.sleep(0.02)
    return bool(so)


def gone(pid):
    return subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()[:1] in ("", "Z")


def end_group_of(pid):
    with contextlib.suppress(OSError):   # gone already, as it should be
        os.killpg(os.getpgid(pid), signal.SIGKILL)   # with the tests that started it


class UpdateEnded(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name).resolve()
        self.copy, self.places, far = self.root / "copy", self.root / "places", self.root / "far"
        self.places.mkdir()
        for words in (("--bare", far), (self.copy,)):
            subprocess.run(["git", "init", "-q", *map(str, words)], check=True, capture_output=True)
        self.git("remote", "add", "origin", str(far))
        self.version("v0.0.1", "")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.copy), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout

    def version(self, name, tests):
        (self.copy / "tests").mkdir(exist_ok=True)
        (self.copy / "nyx.py").write_text("")
        (self.copy / "tests/__main__.py").write_text(f"# {name}\n{tests}")
        self.git("add", "-A"); self.git("commit", "-q", "-m", name); self.git("tag", name); self.git("push", "-q", "origin", name)

    def newer(self, tests):
        """A version whose tests are these is there to update to, and this copy is at the one before."""
        self.version("v0.0.2", tests)
        self.git("checkout", "-q", "--detach", "v0.0.1")

    def test_what_an_update_is_doing_is_shown_all_the_while(self):
        self.newer("import os, time\nassert os.environ['NYX_TESTS_SHOWN']\nprint('noise')\nfor n in (1, 2): print(n, 'of 2 files', flush=True); time.sleep(1.2)\n"); shown, said = [], []
        self.assertTrue(ops.update(self.copy, run.Home(self.root / "config", self.root / "data"), said.append, shown.append)[1])
        self.assertEqual((shown[0], shown[-1]), ("Looking for a newer version", "Moving your settings, record and folders to this version")); self.assertIn("Ctrl-C stops them, and nothing is changed", said[0])
        self.assertIn("Testing v0.0.2: 0 s", shown); self.assertTrue(any(line.startswith("Testing v0.0.2: 1 of 2 files, ") for line in shown), shown); self.assertTrue(any(line.startswith("Testing v0.0.2: 2 of 2 files, ") for line in shown), shown)
        self.assertEqual((ops.lasted(9), ops.lasted(65), ops.lasted(600)), ("9 s", "1 min 05 s", "10 min 00 s"))
    def test_one_line_is_written_over_in_a_terminal_and_a_file_gets_few(self):
        out, now = io.StringIO(), [0]; out.isatty = lambda: True; shown = nyx.Doing(out)
        shown("Testing: 1"); shown("Testing: 2" + "x" * 5000); shown.say("done"); shown.close()
        self.assertTrue(out.getvalue().startswith("\r\033[KTesting: 1\r\033[KTesting: 2")); self.assertTrue(out.getvalue().endswith("\r\033[Kdone\n")); self.assertLess(len(out.getvalue()), 1000); self.assertEqual(out.getvalue().count("\n"), 1)
        out = io.StringIO(); shown = nyx.Doing(out, lambda: now[0]); shown("Looking")
        for second in range(61): now[0] = second; shown(f"Testing: {second} s")
        shown.close(); self.assertEqual(out.getvalue(), "Looking\nTesting: 0 s\nTesting: 30 s\nTesting: 60 s\n")
    def test_a_closed_terminal_and_an_ask_to_end_leave_nothing_behind(self):
        self.newer(LONG)
        note = self.root / "child"
        for asks, then in ((signal.SIGHUP, signal.SIGHUP), (signal.SIGTERM, signal.SIGTERM), (signal.SIGINT, signal.SIGHUP), (signal.SIGINT, signal.SIGINT)):   # Ctrl-C and then a closed terminal
            with self.subTest(f"{asks.name}, {then.name}"):
                note.unlink(missing_ok=True)
                program = subprocess.Popen([sys.executable, "-c", UPDATE, str(ROOT), str(self.copy), str(self.root / "config"), str(self.root / "data")], start_new_session=True,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, "CHILD": str(note), "TMPDIR": str(self.places)})
                self.addCleanup(program.wait); self.addCleanup(program.kill)
                self.assertTrue(until(note.exists), "the tests of the new version did not start")
                child = int(note.read_text())
                self.addCleanup(end_group_of, child)
                program.send_signal(asks); program.send_signal(then)   # a terminal that closes may say so twice
                self.assertNotEqual(program.wait(timeout=20), 0)
                self.assertTrue(until(lambda: gone(child)), "what the tests started still runs")
                self.assertEqual(list(self.places.iterdir()), [])
                listed = [line for line in self.git("worktree", "list", "--porcelain").splitlines() if line.startswith("worktree ")]
                self.assertEqual(len(listed), 1, listed)
                self.assertEqual(self.git("describe", "--tags").strip(), "v0.0.1")

    def test_the_earlier_handlers_are_put_back_and_none_is_set_beside_the_main_thread(self):
        self.newer("raise SystemExit(1)\n")
        mine = lambda *told: None
        self.addCleanup(signal.signal, signal.SIGTERM, signal.signal(signal.SIGTERM, mine))
        noted, answers, real = [], [], ops.tested
        def tested(tree, **more):
            noted.append(signal.getsignal(signal.SIGTERM))
            return real(tree, **more)
        def update():
            answers.append(ops.update(self.copy, run.Home(self.root / "config", self.root / "data"), say=lambda line: None))
        with unittest.mock.patch.object(ops, "tested", tested):
            update()
            self.assertIsNot(noted[0], mine)
            self.assertIs(signal.getsignal(signal.SIGTERM), mine)
            beside = threading.Thread(target=update); beside.start(); beside.join()
        self.assertIs(noted[1], mine)
        self.assertEqual(answers, [("v0.0.2 fails its own tests; nothing was updated", False)] * 2)
    def test_a_copy_git_was_ended_in_the_middle_of_making_is_taken_away(self):
        self.newer("raise SystemExit(1)\n"); real = ops.asked
        def cut(*words, **more):   # what a signal leaves: git's own lock on a copy that is not whole
            if "add" not in words: return real(*words, **more)
            real(*words, **more); real("git", "-C", self.copy, "worktree", "lock", words[-2]); (pathlib.Path(words[-2]) / ".git").unlink()
            raise KeyboardInterrupt
        with unittest.mock.patch.object(ops, "asked", cut), self.assertRaises(KeyboardInterrupt):
            ops.update(self.copy, run.Home(self.root / "config", self.root / "data"), say=lambda line: None)
        self.assertEqual(self.git("worktree", "list", "--porcelain").count("worktree "), 1)


if __name__ == "__main__":
    unittest.main()
