# SPDX-License-Identifier: AGPL-3.0-only
"""nyx demo: its parts, each by itself, their list, what it refuses, and that it leaves nothing behind."""
import contextlib, io, os, pathlib, subprocess, sys, tempfile, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import demo, nyx, ops, run


class Demo(unittest.TestCase):
    def shown(self, *words, code=0):
        said = []
        self.assertEqual(demo.main(list(words), said.append), code, "\n".join(said))
        return "\n".join(said)
    def test_each_part_runs_by_itself_and_goes_as_it_should(self):
        for name in demo.PARTS:
            with self.subTest(part=name):
                text = self.shown(name)
                self.assertIn(f"== {name}: ", text); self.assertIn("\n1. ", text); self.assertNotIn("not as it should be", text)
                for other in set(demo.PARTS) - {name}: self.assertNotIn(f"== {other}: ", text)
    def test_the_first_part_shows_a_cycle_a_yes_the_ledger_and_a_lesson(self):
        text = self.shown("cycle")
        for words in ("demo · post: waiting", "refused: 'a-stranger'", "done: carried out", "chain verified", "told: - wrong: say what changed"): self.assertIn(words, text)
    def test_the_whole_shows_every_part_in_order_and_ends_with_their_commands(self):
        ran = []
        parts = {name: (lambda tour, place, name=name: (ran.append(name), tour.step("a step", True)), shows, commands) for name, (_, shows, commands) in demo.PARTS.items()}
        with unittest.mock.patch.dict(demo.PARTS, parts): text = self.shown()
        self.assertEqual(ran, list(demo.PARTS)); end = text[text.index("What was shown"):]; self.assertIn("nyx ui", end)
        for name, (_, _, commands) in demo.PARTS.items(): self.assertIn(f"{name:<9} {commands}", end)
    def test_the_list_names_each_part_and_runs_none(self):
        with unittest.mock.patch.object(demo, "Place", side_effect=AssertionError("a part was run")):
            self.assertEqual([line.split()[0] for line in self.shown("--list").splitlines()], list(demo.PARTS))
    def test_an_unknown_name_is_refused_with_the_names(self):
        text = self.shown("everything", code=4); self.assertIn("refused", text)
        for name in demo.PARTS: self.assertIn(name, text)
    def test_the_command_hands_its_words_over_and_ops_keeps_nothing_of_the_demo(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(nyx.operate(None, "demo", ["--list"]), 0); self.assertEqual(nyx.operate(None, "demo", ["nothing"]), 4)
        self.assertIn("cycle", out.getvalue()); self.assertFalse(hasattr(ops, "demo") or hasattr(ops, "DEMO"))
    def test_a_step_that_goes_wrong_and_a_part_that_breaks_off_fail_the_command(self):
        def wrong(tour, place): tour.step("a step", False)
        def broken(tour, place): raise ValueError("it broke off")
        for part in (wrong, broken):
            with self.subTest(part=part.__name__), unittest.mock.patch.dict(demo.PARTS, {"cycle": (part, "", "")}):
                text = self.shown("cycle", code=1); self.assertIn("not as it should be", text); self.assertIn("Not every step went as it should", text)
        with unittest.mock.patch.object(demo.service, "approve", return_value={"result": "done", "reason": "carried out"}): self.assertIn("not as it should be", self.shown("cycle", code=1))   # Nyx itself does wrong: the stranger's yes is taken
    def test_without_git_it_is_skipped_and_never_passed(self):
        with unittest.mock.patch.object(demo.shutil, "which", return_value=None): text = self.shown("cycle", code=1)
        self.assertIn("skipped: git is not installed", text); self.assertIn("Nothing could be shown", text)
    def test_nothing_outside_its_own_folder_is_written(self):
        with tempfile.TemporaryDirectory() as folder:
            top = pathlib.Path(folder); (top / "home").mkdir(); (top / "tmp").mkdir(); (top / "mine").mkdir()
            subprocess.run(["git", "init", "-q", str(top / "mine")], check=True, capture_output=True)
            there = lambda: {str(path.relative_to(top)): path.read_bytes() if path.is_file() else None for path in top.rglob("*")}
            env = {**os.environ, "HOME": str(top / "home"), "TMPDIR": str(top / "tmp"), "NYX_CONFIG": str(top / "home/config"), "NYX_DATA": str(top / "home/data"), "PYTHONDONTWRITEBYTECODE": "1",
                   "GIT_DIR": str(top / "mine/.git"), "GIT_WORK_TREE": str(top / "mine")}   # as where a hook of a repository calls it
            before = there(); done = subprocess.run([sys.executable, str(ROOT / "nyx.py"), "demo"], env=env, cwd=top / "mine", capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr); self.assertEqual(there(), before)
    def test_the_environment_is_as_it_was_afterwards(self):
        before = dict(os.environ); self.shown(); self.assertEqual(dict(os.environ), before)


if __name__ == "__main__":
    unittest.main()
