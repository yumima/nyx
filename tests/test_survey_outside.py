# SPDX-License-Identifier: AGPL-3.0-only
"""A project without usable settings, surveyed by one named model outside this computer, on the person's yes each time."""
import contextlib, io, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, nyx, run, service, state
import test_survey

HOST = '''owner = "the-owner"
[engines.cloud]
kind = "model"
runs = "outside"
monthly_cap = 4
url = "https://model.example/v1"
model = "m"
[engines.other]
kind = "model"
runs = "outside"
monthly_cap = 4
command = ["/opt/tools/asker", "{task}"]
[engines.hand]
kind = "coding"
runs = "outside"
monthly_cap = 4
command = ["python3", "{task}"]
[engines.near]
kind = "model"
runs = "local"
url = "http://127.0.0.1:1"
model = "m"
'''


class Outside(test_survey.Fixture):
    bare = test_survey.Survey.bare
    def setUp(self):
        super().setUp()
        (self.home.config / "host.toml").write_text(HOST)
        self.folder = str(self.bare())
    def model(self):
        return test_survey.scripted({"read": [{"path": "README.md", "from": 1, "to": 1}]}, {"proposals": [{"kind": "report", "content": test_survey.REPORT}]})
    def lines(self): return [line for line in service.log(self.home, limit=None) if line.get("stage") == "survey"]
    def command(self, target, engine, model, typed=None, terminal=True):
        """The command as a person gives it: (its exit code, what it printed, the stand-in for what is typed)."""
        out, stdin = io.StringIO(), unittest.mock.Mock()
        stdin.isatty.return_value = terminal
        with unittest.mock.patch.object(engines, "available", return_value={"cloud": model}), unittest.mock.patch.object(sys, "stdin", stdin), \
                unittest.mock.patch("builtins.input", side_effect=[typed]) as asked, contextlib.redirect_stdout(out):   # an error in the list is raised
            code = nyx.command(self.home, "survey", [target, "--outside", engine], run, service)
        return code, out.getvalue(), asked

    def test_without_the_yes_nothing_outside_is_asked_and_the_way_to_give_it_is_said(self):
        cloud, other = self.model(), self.model()
        said = service.survey(self.home, self.folder, {"cloud": cloud, "other": other})
        self.assertTrue(said[0].startswith("skipped: "), said); self.assertEqual((cloud.asked, other.asked, self.lines()), ([], [], []))
        self.assertTrue(any("--outside cloud" in line and "model.example" in line for line in said), said)
        self.assertTrue(any("--outside other" in line and "the program asker" in line for line in said), said)
    def test_a_wrong_name_is_refused_and_no_other_engine_takes_its_place(self):
        for name, why in (("nobody", "not listed"), ("hand", "coding engine"), ("near", "runs on this computer"), ("other", "not ready")):
            with self.subTest(name):
                cloud, near = self.model(), self.model()
                (line,) = service.survey(self.home, self.folder, {"cloud": cloud, "near": near}, outside=name, where="model.example")
                self.assertTrue(line.startswith("skipped: "), line); self.assertIn(why, line); self.assertEqual((cloud.asked, near.asked), ([], []))
        self.assertEqual(self.lines(), [])
    def test_the_yes_lets_that_one_engine_read_once_and_is_not_remembered(self):
        cloud, near = self.model(), self.model()
        said = service.survey(self.home, self.folder, {"near": near, "cloud": cloud}, outside="cloud", where="model.example")
        self.assertTrue(said[0].startswith("kept "), said); self.assertEqual((len(cloud.asked), near.asked), (2, []))
        lines = self.lines()
        self.assertEqual([(line["result"], line["engine"]) for line in lines], [("allowed", "cloud"), ("done", "cloud")])
        for line in lines: self.assertIn("the person let engine 'cloud'", line["reason"])
        fresh = self.model()
        self.assertTrue(service.survey(self.home, self.folder, {"cloud": fresh})[0].startswith("skipped: ")); self.assertEqual(fresh.asked, [])
    def test_a_project_whose_settings_are_there_and_not_usable_goes_to_no_outside_model(self):   # they may forbid it
        cloud = self.model(); (self.app / ".nyx/app.toml").write_text("name = \n"); self.commit("a slip in the settings")
        self.assertIn("a .nyx that is not usable", service.survey(self.home, str(self.app), {"cloud": cloud}, outside="cloud", where="model.example")[0])
        self.assertFalse(any("--outside" in line for line in service.survey(self.home, str(self.app), {"cloud": cloud})))
        code, said, asked = self.command(str(self.app), "cloud", cloud, "cloud"); self.assertEqual(code, 3); self.assertIn("a .nyx that is not usable", said); asked.assert_not_called(); self.assertEqual(cloud.asked, [])
    def test_a_nyx_that_is_a_link_or_a_file_is_not_taken_for_none(self):
        for make in (lambda path: path.symlink_to("settings"), lambda path: path.write_text("see elsewhere")):
            cloud, there = self.model(), pathlib.Path(self.folder) / ".nyx"; there.unlink(missing_ok=True); make(there)
            for words in (("add", "-A"), ("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "--no-gpg-sign", "-qm", "settings")): run.git(self.folder, *words)
            self.assertIn("a .nyx that is not usable", service.survey(self.home, self.folder, {"cloud": cloud}, outside="cloud", where="model.example")[0]); self.assertEqual(cloud.asked, [])
            self.assertFalse(any("--outside" in line for line in service.survey(self.home, self.folder, {"cloud": cloud})))
    def test_an_engine_that_was_pointed_elsewhere_since_the_yes_is_not_asked(self):
        cloud = self.model(); (line,) = service.survey(self.home, self.folder, {"cloud": cloud}, outside="cloud", where="elsewhere.example")
        self.assertIn("does not go where the yes was given for", line); self.assertEqual(cloud.asked, [])
    def test_the_yes_does_not_lift_the_month(self):
        for _ in range(2): self.assertTrue(service.survey(self.home, self.folder, {"cloud": self.model()}, outside="cloud", where="model.example")[0].startswith("kept "))
        cloud = self.model()
        self.assertEqual(service.survey(self.home, self.folder, {"cloud": cloud}, outside="cloud", where="model.example"), ["skipped: engine 'cloud': 4 of 4 spent this month"]); self.assertEqual(cloud.asked, [])
    def test_a_month_that_is_not_known_is_refused(self):
        cloud = self.model()
        with unittest.mock.patch.object(state.State, "asked_since", return_value=None):
            (line,) = service.survey(self.home, self.folder, {"cloud": cloud}, outside="cloud", where="model.example")
        self.assertTrue(line.startswith("skipped: "), line); self.assertIn("unknown", line); self.assertEqual(cloud.asked, [])
    def test_the_projects_own_cap_holds(self):
        (self.home.config / "host.toml").write_text(HOST + "[applications.bare]\nmonthly_cap = 0\n")
        cloud = self.model()
        (line,) = service.survey(self.home, self.folder, {"cloud": cloud}, outside="cloud", where="model.example")
        self.assertTrue(line.startswith("skipped: "), line); self.assertIn("its own monthly_cap", line); self.assertEqual(cloud.asked, [])
    def test_a_survey_that_fails_after_the_yes_still_leaves_its_line(self):
        said = service.survey(self.home, self.folder, {"cloud": test_survey.scripted({"proposals": []})}, outside="cloud", where="model.example")
        self.assertEqual(said, ["skipped: the engine made no report"]); self.assertEqual([line["result"] for line in self.lines()], ["allowed"])
    def test_where_there_are_usable_settings_they_decide_and_the_yes_changes_nothing(self):
        (self.app / ".nyx/app.toml").write_text((self.app / ".nyx/app.toml").read_text() + '\n[engines]\nmodel = ["another"]\n'); self.commit("only another engine")
        cloud = self.model()
        said = service.survey(self.home, "example", {"cloud": cloud}, outside="cloud", where="model.example")
        self.assertIn("doesn't allow engine", said[0]); self.assertIn("changed nothing", said[-1]); self.assertEqual(cloud.asked, [])
    def test_the_command_sends_nothing_unless_the_engines_name_is_typed_in_a_terminal(self):
        for typed, terminal in (("no", True), (EOFError(), True), (KeyboardInterrupt(), True), ("cloud", False)):
            with self.subTest(typed=repr(typed), terminal=terminal):
                cloud = self.model()
                code, said, asked = self.command(self.folder, "cloud", cloud, typed, terminal)
                self.assertEqual((code, cloud.asked, asked.called), (1, [], terminal)); self.assertIn("Nothing was sent.", said)
        self.assertEqual(self.lines(), [])
    def test_the_command_says_what_is_sent_and_where_and_goes_on_at_the_typed_name(self):
        cloud = self.model()
        code, said, asked = self.command(self.folder, "cloud", cloud, "cloud")
        self.assertEqual((code, len(cloud.asked), asked.call_count), (0, 2, 1))
        for words in ("cloud", "model.example", "names of the project's files", "not committed", "password"): self.assertIn(words, said)
    def test_the_command_asks_for_no_yes_that_is_not_needed(self):
        cloud = self.model()
        code, said, asked = self.command(self.folder, "hand", cloud)
        self.assertEqual((code, cloud.asked, asked.called), (3, [], False)); self.assertIn("coding engine", said)
        (self.app / "README.md").write_text("A shop.\n"); self.commit("a readme")
        code, said, asked = self.command("example", "cloud", cloud)   # public, with usable settings: its own rules let this engine read it
        self.assertEqual((code, len(cloud.asked), asked.called), (0, 2, False)); self.assertIn("changed nothing", said)
    def test_the_window_is_told_which_engines_could_read_and_where_each_goes(self):
        ready = {name: self.model() for name in ("cloud", "other", "hand", "near")}
        with unittest.mock.patch.object(engines, "available", return_value=ready):
            self.assertEqual(service.outside_readers(self.home), [{"name": "cloud", "where": "model.example"}, {"name": "other", "where": "the program asker"}])
        self.assertEqual([one.asked for one in ready.values()], [[], [], [], []])


if __name__ == "__main__":
    unittest.main()
