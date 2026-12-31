# SPDX-License-Identifier: AGPL-3.0-only
"""`python3 tests --system` runs the tests whose outcome depends on the system, known by what they use, and none is left out unseen."""
import fcntl, importlib.util, os, pathlib, subprocess, sys, tempfile, unittest
HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("nyx_test_runner", HERE / "__main__.py"); runner = importlib.util.module_from_spec(spec); spec.loader.exec_module(runner)
FILE = """import os, unittest
class Plain(unittest.TestCase):
    def test_sum(self): self.assertEqual(1 + 1, 2)
    def test_rights(self): os.%s("a", 0o600)
    @unittest.skipIf(keys.%s, "why")
    def test_marked(self): pass
class Shared(unittest.TestCase):
    def setUp(self): os.%s("a", "b")
    def test_either(self): pass
""" % ("ch" + "mod", "MA" + "C", "sym" + "link")   # in two, or this file would name them itself


class OfSystem(unittest.TestCase):
    def named(self, text, part=None, name="test_thing.py"):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder); (root / name).write_text(text)
            if part is not None: (root / "thing.py").write_text(part)
            return runner.of_system(root / name, root)
    def test_a_test_is_known_by_what_it_or_its_set_up_uses(self):
        self.assertEqual(self.named(FILE), ["test_thing.Plain.test_rights", "test_thing.Plain.test_marked", "test_thing.Shared.test_either"])
    def test_every_test_of_a_part_written_anew_for_a_system_runs(self):
        self.assertIsNone(self.named(FILE, "import sys\nMA" + 'C = sys.platform == "x"\n')); self.assertIsNotNone(self.named(FILE, "import sys\n"))
        for part in ("seal", "keys", "desktop", "ops"):
            if (path := HERE / f"test_{part}.py").exists(): self.assertIsNone(runner.of_system(path), part)
    def test_the_guards_of_the_seal_and_of_ending_are_among_them(self):
        """What only another system would show broken: programs that are ended, a sealed room, files whose rights were taken."""
        for name in ("test_ends_whole.py", "test_copies.py", "test_flow.py", "test_update_ended.py"): self.assertTrue(runner.of_system(HERE / name), name)
        self.assertEqual(runner.of_system(HERE / "test_grading.py"), [])   # words held against words: the same everywhere
    def test_the_folder_of_a_run_that_was_killed_is_removed_by_the_next_and_no_other(self):
        with tempfile.TemporaryDirectory() as top:
            top = pathlib.Path(top); killed, goes_on, others = top / "run.a", top / "run.b", top / "run.c"
            for one in (killed, goes_on, others): one.mkdir(); (one / "kept").touch()
            (killed / "held").touch(); (top / "run.d").symlink_to(others)
            with open(goes_on / "held", "w") as held:
                fcntl.flock(held, fcntl.LOCK_EX)
                with runner.own_folder.of_a_run("run.", top) as (mine, _):
                    self.assertEqual({one.name for one in top.iterdir()}, {"run.b", "run.c", "run.d", mine.name}); self.assertTrue((goes_on / "kept").exists())
                    with runner.own_folder.of_a_run("run.", top): self.assertTrue(mine.exists())   # two at once leave each other alone
            self.assertFalse(mine.exists())
    def test_a_folder_whose_rights_were_taken_or_that_was_never_finished_is_removed_too(self):
        with tempfile.TemporaryDirectory() as top:
            top = pathlib.Path(top); shut, begun = top / "run.a", top / "run.b"; (shut / "work/shut/deep").mkdir(parents=True); (shut / "held").touch(); (shut / "work/shut").chmod(0); begun.mkdir(); os.utime(begun, (1, 1))
            with runner.own_folder.of_a_run("run.", top): self.assertFalse(shut.exists()); self.assertFalse(begun.exists())
    def test_a_folder_is_in_use_until_the_last_program_of_its_run_has_ended(self):
        with tempfile.TemporaryDirectory() as top:
            top = pathlib.Path(top); killed = "import os, pathlib, subprocess, sys; sys.path.insert(0, sys.argv[1]); import own_folder\nwith own_folder.of_a_run('run.', sys.argv[2]) as (folder, held): print(subprocess.Popen(['sleep', '60'], pass_fds=(held,), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid, folder, flush=True); os._exit(9)"
            pid, left = subprocess.run([sys.executable, "-c", killed, str(HERE), str(top)], capture_output=True, text=True).stdout.split(); left = pathlib.Path(left)
            try:
                with runner.own_folder.of_a_run("run.", top): self.assertTrue(left.exists())
            finally: os.kill(int(pid), 9)
            for _ in range(200):
                with runner.own_folder.of_a_run("run.", top): pass
                if not left.exists(): break
                __import__("time").sleep(.02)
            self.assertFalse(left.exists())


if __name__ == "__main__":
    unittest.main()
