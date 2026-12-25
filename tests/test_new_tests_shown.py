# SPDX-License-Identifier: AGPL-3.0-only
"""A change that adds tests is proposed with whether those tests fail without it, as Nyx measured it."""
import contextlib, pathlib, subprocess, sys, threading, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service
import test_flow

NEEDS = "test -f fixed.txt\n"


class Shown(test_flow.Fixture):
    settings, happened, asking, state_items = (vars(test_flow.Flow)[name] for name in ("settings", "happened", "asking", "state_items"))

    def setUp(self):
        test_flow.Flow.setUp(self); self.asking()
        (self.app / "tests").mkdir(); (self.app / "tests/test_old.sh").write_text("true\n")
        self.settings('on_commit = ["test -f fixed.txt", "echo all good"]', 'on_commit = ["for one in tests/test_*.sh; do sh $one || exit $?; done"]')

    def told(self, files, meanwhile=lambda: None):
        """The test line of the change that writes these files while something else happens, and how many times the tests ran on it or on its new tests alone."""
        self.assertEqual(service.ask(self.home, "example", "build", "do it", "the-owner")["result"], "asked")
        folders, real = [], run.tested
        def tested(home, application, one, folder=None):
            folders.append(pathlib.Path(folder or application.path).name)
            return real(home, application, one, folder)
        def writes(app, job, brief, inputs, folder):
            for path, text in files.items():
                (pathlib.Path(folder) / path).parent.mkdir(exist_ok=True); (pathlib.Path(folder) / path).write_text(text)
            meanwhile()
            return "done, and its test proves it"
        with unittest.mock.patch.object(run, "tested", tested):
            self.assertEqual(self.happened({"plain": lambda *a: [], "coder": writes})["build"], "held")
        self.assertEqual(list((self.home.data / "work/example").iterdir()), [])   # no copy stays
        (pr,) = [one for one in self.state_items() if one["kind"] == "pull-request"]
        return pr["content"]["tests"], sum(name.startswith("build-") for name in folders)

    def test_new_tests_that_pass_without_the_change_are_said_not_to_show_it(self):
        text, runs = self.told({"fixed.txt": "fixed\n", "tests/test_new.sh": "true\n"})
        self.assertIn(run.VACUOUS, text); self.assertEqual(runs, 2)

    def test_new_tests_that_fail_without_the_change_are_said_to(self):
        text, runs = self.told({"fixed.txt": "fixed\n", "tests/test_new.sh": NEEDS})
        self.assertIn(run.SHOWN, text); self.assertNotIn(run.VACUOUS, text); self.assertEqual(runs, 2)

    def test_tests_that_do_not_finish_without_the_change_tell_nothing(self):
        text, _ = self.told({"fixed.txt": "fixed\n", "tests/test_new.sh": "test -f fixed.txt || exit 137\n"})
        self.assertIn(run.UNTOLD + "the tests didn't all finish without the change", text)

    def test_a_main_branch_whose_own_tests_fail_tells_nothing(self):
        (self.app / "tests/test_old.sh").write_text(NEEDS); self.commit("main is red")
        text, _ = self.told({"fixed.txt": "fixed\n", "tests/test_new.sh": NEEDS})
        self.assertIn(run.UNTOLD + "the main branch's own tests don't all pass", text)

    def test_where_the_tests_may_not_run_that_is_said_and_none_is_run(self):
        (self.home.config / "host.toml").write_text(test_flow.HOST.replace('tests = "open"\n', ""))
        text, runs = self.told({"fixed.txt": "fixed\n", "tests/test_new.sh": NEEDS})
        self.assertIn(run.UNTOLD + "the tests were not run on this change", text); self.assertEqual(runs, 0)

    def test_a_change_with_no_new_test_is_measured_once_and_nothing_is_said_of_it(self):
        text, runs = self.told({"fixed.txt": "fixed\n", "tests/test_old.sh": NEEDS})
        self.assertEqual(runs, 1); self.assertNotIn("Nyx:", text)

    def test_a_pass_shows_nothing_where_the_test_is_in_a_file_that_was_there_or_only_data_was_added(self):
        text, _ = self.told({"fixed.txt": "fixed\n", "tests/test_old.sh": NEEDS, "tests/data.json": "{}\n"})
        self.assertIn(run.UNTOLD + "it changes tests that were there too", text); self.assertNotIn(run.VACUOUS, text)

    def test_a_failure_shows_nothing_where_a_helper_that_was_there_is_left_out(self):
        (self.app / "tests/helper.sh").write_text("true\n"); self.commit("a helper")
        text, runs = self.told({"fixed.txt": "fixed\n", "tests/helper.sh": "helps() { true; }\n", "tests/test_new.sh": ". ./tests/helper.sh; helps\n"})   # passes with the change's helper alone, whatever was fixed
        self.assertIn(run.UNTOLD + "it changes tests that were there too", text); self.assertNotIn("Nyx: " + run.SHOWN, text); self.assertEqual(runs, 1)

    def test_added_data_alone_is_no_new_test(self):
        text, _ = self.told({"fixed.txt": "fixed\n", "tests/data.json": "{}\n"})
        self.assertIn(run.UNTOLD + "no file it adds is named as a test", text); self.assertNotIn(run.VACUOUS, text)

    def test_a_measurement_that_fails_takes_nothing_from_the_change(self):
        for fails in (OSError("full"), subprocess.TimeoutExpired("git", 120)):
            with self.subTest(fails=fails), unittest.mock.patch.object(run, "on_main", side_effect=fails):
                text, _ = self.told({"fixed.txt": "fixed\n", "tests/test_new.sh": NEEDS})   # told: it was proposed all the same
                self.assertIn(run.UNTOLD + "measuring it failed", text)
            self.tearDown(); self.setUp()
        real = run.git
        def slow(path, *args):
            if any("-without" in str(one) for one in args): raise subprocess.TimeoutExpired("git", 120)
            return real(path, *args)
        with unittest.mock.patch.object(run, "git", slow):
            text, _ = self.told({"fixed.txt": "fixed\n", "tests/test_new.sh": NEEDS})
        self.assertIn(run.UNTOLD + "they could not be put on a copy", text)

    def test_what_is_measured_against_is_the_commit_the_change_was_made_from(self):
        def moves():   # the main branch goes on while the engine works, and is broken there
            (self.app / "tests/test_old.sh").write_text("false\n"); self.commit("main moved, and is red")
        text, _ = self.told({"fixed.txt": "fixed\n", "tests/test_new.sh": "true\n"}, moves)
        self.assertIn(run.VACUOUS, text)

    def test_gits_list_of_copies_is_changed_only_while_the_lock_on_it_is_held(self):
        held, seen = threading.Lock(), []
        def git(path, *args):
            if args[:1] == ("worktree",): seen.append(held.locked())
            return "x"
        def tested(*args): seen.append(not held.locked()); return "tests"   # and not while the tests run
        application = types.SimpleNamespace(path=self.app, ref="main", config={"name": "example"})
        with unittest.mock.patch.multiple(run, git=git, tested=tested, cleared=lambda *args: seen.append(held.locked())):
            self.assertEqual(run.with_only(self.home, application, "a", "b", ["c"], self.root / "copy", contextlib.nullcontext(), held), "tests")
            self.assertEqual(run.on_main(self.home, application, "a", held), "tests")
        self.assertGreaterEqual(len(seen), 7); self.assertTrue(all(seen))


if __name__ == "__main__":
    unittest.main()
