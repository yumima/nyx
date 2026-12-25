# SPDX-License-Identifier: AGPL-3.0-only
"""A change that adds tests is proposed with whether those tests fail without it, as Nyx measured it."""
import pathlib, sys, unittest, unittest.mock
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

    def told(self, files):
        """The test line of the change that writes these files, and how many times the tests ran on it or on its new tests alone."""
        self.assertEqual(service.ask(self.home, "example", "build", "do it", "the-owner")["result"], "asked")
        folders, real = [], run.tested
        def tested(home, application, one, folder=None):
            folders.append(pathlib.Path(folder or application.path).name)
            return real(home, application, one, folder)
        def writes(app, job, brief, inputs, folder):
            for path, text in files.items():
                (pathlib.Path(folder) / path).parent.mkdir(exist_ok=True); (pathlib.Path(folder) / path).write_text(text)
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


if __name__ == "__main__":
    unittest.main()
