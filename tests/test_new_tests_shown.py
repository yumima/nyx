# SPDX-License-Identifier: AGPL-3.0-only
"""A change that adds or edits tests is proposed with whether those tests fail without it, as Nyx measured it."""
import contextlib, pathlib, subprocess, sys, threading, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, run, service
import test_flow

NEEDS = "test -f fixed.txt\n"


class Shown(test_flow.Fixture):
    settings, happened, asking, state_items = (vars(test_flow.Flow)[name] for name in ("settings", "happened", "asking", "state_items"))

    def setUp(self):
        test_flow.Flow.setUp(self); self.asking()
        (self.app / "tests").mkdir(); (self.app / "tests/test_old.sh").write_text("true\n")
        self.settings('on_commit = ["test -f fixed.txt", "echo all good"]', 'on_commit = ["for one in tests/test_*.sh; do sh $one || exit $?; done"]')

    def old(self, **files):
        """Files that are in tests/ on the main branch before the change."""
        for name, text in files.items(): (self.app / f"tests/{name}.sh").write_text(text)
        self.commit("tests that were there")

    def told(self, files, meanwhile=lambda: None):
        """The test line of the change that writes these files, or deletes those whose text is None, while something else happens, and how many times the tests ran on it or on its new and edited tests alone."""
        self.assertEqual(service.ask(self.home, "example", "build", "do it", "the-owner")["result"], "asked")
        folders, real = [], run.tested
        def tested(home, application, one, folder=None):
            folders.append(pathlib.Path(folder or application.path).name)
            return real(home, application, one, folder)
        def writes(app, job, brief, inputs, folder):
            for path, text in files.items():
                if text is None:
                    (pathlib.Path(folder) / path).unlink(missing_ok=True)   # it can be asked twice
                    continue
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

    def test_an_edited_test_that_passes_on_a_main_branch_that_was_red_tells_nothing(self):
        self.old(test_old=NEEDS)
        text, runs = self.told({"fixed.txt": "fixed\n", "tests/test_old.sh": "true\n"})
        self.assertIn(run.UNTOLD + "the main branch's own tests don't all pass", text); self.assertNotIn(run.VACUOUS, text); self.assertEqual(runs, 2)

    def test_a_command_that_fails_without_the_change_tells_nothing_beside_one_that_is_red_or_does_not_finish(self):
        for second, why in (("test -f fixed.txt", "the main branch's own tests don't all pass"), ("test ! -f tests/test_new.sh || test -f fixed.txt || exit 137", "the tests didn't all finish without the change")):
            with self.subTest(second=second):
                self.settings('|| exit $?; done"]', f'|| exit $?; done", "{second}"]')
                text, runs = self.told({"fixed.txt": "fixed\n", "tests/test_new.sh": NEEDS})
                self.assertIn(run.UNTOLD + why, text); self.assertNotIn(run.SHOWN, text); self.assertEqual(runs, 2)
            self.tearDown(); self.setUp()

    def test_where_the_tests_may_not_run_that_is_said_and_none_is_run(self):
        (self.home.config / "host.toml").write_text(test_flow.HOST.replace('tests = "open"\n', ""))
        text, runs = self.told({"fixed.txt": "fixed\n", "tests/test_new.sh": NEEDS})
        self.assertIn(run.UNTOLD + "the tests were not run on this change", text); self.assertEqual(runs, 0)

    def test_an_edited_test_that_fails_without_the_change_is_said_to_wherever_the_line_is_read(self):
        text, runs = self.told({"fixed.txt": "fixed\n", "tests/test_old.sh": NEEDS})
        self.assertIn(run.SHOWN, text); self.assertEqual(runs, 2); self.assertEqual(service.tests_ended(text), "passed")
        (id,) = [one["id"] for one in self.state_items() if one["kind"] == "pull-request"]
        self.assertEqual(service.item(self.home, id)["content"]["tests"], text)
        self.assertEqual(api.answer(self.home, f"/items/{id}", {})["item"]["content"]["tests"], text)

    def test_an_edited_test_that_passes_without_the_change_is_said_not_to_show_it(self):
        text, runs = self.told({"fixed.txt": "fixed\n", "tests/test_old.sh": "true # x\n"})
        self.assertIn(run.VACUOUS, text); self.assertNotIn(run.SHOWN, text); self.assertEqual(runs, 2)

    def test_added_and_edited_tests_are_measured_together(self):
        for edited, new in ((NEEDS, "true\n"), ("true # x\n", NEEDS)):
            with self.subTest(edited=edited, new=new):
                text, runs = self.told({"fixed.txt": "fixed\n", "tests/test_old.sh": edited, "tests/test_new.sh": new})
                self.assertIn(run.SHOWN, text); self.assertEqual(runs, 2)
            self.tearDown(); self.setUp()

    def test_an_edited_helper_is_put_in_beside_the_tests(self):
        for helper, word in (("helps() { true; }\n", run.VACUOUS), ("helps() { test -f fixed.txt; }\n", run.SHOWN)):
            with self.subTest(helper=helper):
                self.old(helper="true\n")
                text, runs = self.told({"fixed.txt": "fixed\n", "tests/helper.sh": helper, "tests/test_new.sh": ". ./tests/helper.sh; helps\n"})
                self.assertIn(word, text); self.assertEqual(runs, 2)
            self.tearDown(); self.setUp()

    def test_a_deleted_or_renamed_test_does_not_fail_in_place_of_a_new_one(self):
        for new, body, word in (("test_new", "true\n", run.VACUOUS), ("test_moved", '. ./tests/helper.sh; test -n "$NEWER"\n', run.VACUOUS), ("test_moved", NEEDS, run.SHOWN)):
            with self.subTest(new=new, body=body):
                self.old(helper="true\n", test_gone='. ./tests/helper.sh; test -z "$NEWER"\n')   # with the change's helper it fails: left in the copy, it would be taken for the new one
                text, runs = self.told({"fixed.txt": "fixed\n", "tests/helper.sh": "NEWER=1\n", "tests/test_gone.sh": None, f"tests/{new}.sh": body})
                self.assertIn(word, text); self.assertEqual(runs, 2)
            self.tearDown(); self.setUp()

    def test_a_change_that_puts_no_test_in_or_nothing_else_is_run_once_and_told_nothing(self):
        for files in ({"fixed.txt": "fixed\n"}, {"fixed.txt": "fixed\n", "tests/test_gone.sh": None}, {"tests/test_old.sh": "true # x\n"}):
            with self.subTest(files=files):
                self.old(test_gone="true\n")
                text, runs = self.told(files)
                self.assertEqual(runs, 1); self.assertNotIn("Nyx:", text)
            self.tearDown(); self.setUp()

    def test_added_data_alone_is_no_new_test(self):
        text, runs = self.told({"fixed.txt": "fixed\n", "tests/data.json": "{}\n"})
        self.assertIn(run.UNTOLD + "no file it adds or edits is named as a test", text); self.assertNotIn(run.VACUOUS, text); self.assertEqual(runs, 1)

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
            text, _ = self.told({"fixed.txt": "fixed\n", "tests/test_new.sh": NEEDS, "tests/test_old.sh": NEEDS})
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
