# SPDX-License-Identifier: AGPL-3.0-only
"""The survey: a model reads an application's main branch, and what it found is kept as one report."""
import contextlib, io, json, pathlib, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, nyx, run, service, state
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests

REPORT = {"what": "a shop", "build": "make", "tests": "make test", "users": "", "automated": "nothing found", "not_known": ["who uses it"], "extra": "x"}


def scripted(*answers):
    left, asked = list(answers), []
    def ask(system, turns):
        asked.append((system, [dict(turn) for turn in turns]))
        return json.dumps(left.pop(0))
    engine = engines.asking(ask, 4000)
    engine.asked = asked
    return engine


class Survey(Fixture):
    def setUp(self):
        super().setUp()
        (self.app / "README.md").write_text("A shop.\nBuilt with make.\n"); self.commit("a readme")
        self.model = lambda: scripted({"read": [{"path": "README.md", "from": 1, "to": 2}]}, {"proposals": [{"kind": "report", "content": REPORT}]})
    def bare(self):
        """A checkout with no .nyx, listed nowhere."""
        bare = self.root / "bare"; bare.mkdir()
        git = lambda *args: subprocess.run(["git", "-C", str(bare), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)
        git("init", "-q", "-b", "main"); (bare / "README.md").write_text("A tool.\n"); git("add", "."); git("commit", "-qm", "one")
        return bare
    def test_a_listed_application_is_read_from_its_main_branch_and_one_report_is_kept(self):
        (self.app / "README.md").write_text("changed in the checkout\n")
        model = self.model()
        said = service.survey(self.home, "example", {"plain": model})
        self.assertTrue(said[0].startswith("kept "), said)
        self.assertIn("A shop.", model.asked[1][1][-1]["content"]); self.assertNotIn("changed in the checkout", model.asked[1][1][-1]["content"])
        st = self.home.state(); (item,) = [one for one in st.items() if one["job"] == service.SURVEY]; st.db.close()
        self.assertEqual((item["app"], item["kind"], item["status"], item["marks"]), ("example", "report", run.DONE, ""))
        self.assertEqual({name: item["content"][name] for name in ("what", "build", "users")}, {"what": "a shop", "build": "make", "users": "not known"})
        self.assertEqual(item["content"]["not_known"], ["who uses it", "users: the report did not say"]); self.assertNotIn("extra", item["content"])
        self.assertEqual(item["content"]["commit"], run.git(self.app, "rev-parse", "origin/main"))
        self.assertEqual(service.inbox(self.home), []); self.assertEqual(run.git(self.app, "branch", "--list", "nyx/*"), "")
        self.assertIn(("survey", "done"), [(line.get("stage"), line.get("result")) for line in service.log(self.home, limit=None)])
        self.assertTrue(service.status(self.home)["applications"]["example"]["usable"]); service.agents(self.home); service.recent(self.home); service.report_lines(self.home)
    def test_a_checkout_without_a_nyx_folder_is_surveyed_by_a_local_model_and_by_none_outside(self):
        bare = self.bare()
        said = service.survey(self.home, str(bare), {"plain": self.model()})
        self.assertTrue(said[0].startswith("kept "), said)
        st = self.home.state(); (item,) = [one for one in st.items() if one["job"] == service.SURVEY]; st.db.close()
        self.assertEqual((item["app"], item["marks"]), ("bare", "P"))
        (self.home.config / "host.toml").write_text('owner = "the-owner"\n[engines.cloud]\nkind = "model"\nruns = "outside"\nmonthly_cap = 5\n')
        cloud = self.model()
        (line,) = service.survey(self.home, str(bare), {"cloud": cloud})
        self.assertIn("runs outside this computer", line); self.assertTrue(line.startswith("skipped: ")); self.assertEqual(cloud.asked, [])
    def test_an_outside_model_is_held_to_the_guards_rule_and_to_its_month(self):
        (self.home.config / "host.toml").write_text('owner = "the-owner"\n[engines.cloud]\nkind = "model"\nruns = "outside"\nmonthly_cap = 2\n')
        self.assertTrue(service.survey(self.home, "example", {"cloud": self.model()})[0].startswith("kept "))   # public, two askings: its month is used up
        cloud = self.model()
        self.assertEqual(service.survey(self.home, "example", {"cloud": cloud}), ["skipped: engine 'cloud': 2 of 2 spent this month"]); self.assertEqual(cloud.asked, [])
    def test_nothing_is_kept_when_stopped_or_when_the_model_makes_no_report(self):
        self.assertEqual(service.survey(self.home, "example", {"plain": scripted({"proposals": [{"kind": "item", "content": REPORT}]})}), ["skipped: the engine made no report"])
        self.assertEqual(service.survey(self.home, "nowhere", {"plain": self.model()}), ["skipped: nowhere is no application listed on this computer and no folder"])
        self.home.stop_file.write_text("the owner said so\n")
        model = self.model()
        self.assertTrue(service.survey(self.home, "example", {"plain": model})[0].startswith("skipped: stopped")); self.assertEqual(model.asked, [])
        st = self.home.state(); self.assertEqual([one for one in st.items() if one["job"] == service.SURVEY], []); st.db.close()
    def test_an_application_is_found_by_its_path_only_at_the_top_of_its_repository_and_its_own_engines_hold(self):
        link = self.root / "link"; link.symlink_to(self.app)
        self.assertTrue(service.survey(self.home, str(link), {"plain": self.model()})[0].startswith("kept "))   # a listed one, named by another way to its folder
        bare = self.bare(); (bare / "src").mkdir()
        model = self.model()
        self.assertEqual(service.survey(self.home, str(bare / "src"), {"plain": model}), [f"skipped: {bare / 'src'} is a folder inside a repository, not its top folder"]); self.assertEqual(model.asked, [])
        (self.app / ".nyx/app.toml").write_text((self.app / ".nyx/app.toml").read_text() + '\n[engines]\nmodel = ["another"]\n'); self.commit("only another engine")
        (line,) = service.survey(self.home, "example", {"plain": model})
        self.assertIn("doesn't allow engine", line); self.assertEqual(model.asked, [])   # a model on this computer is held to the application's own choice too
    def test_what_the_model_said_reaches_the_terminal_without_a_control_character(self):
        nasty = scripted({"proposals": [{"kind": "report", "content": {**REPORT, "what": "a shop\x1b]0;other\x07\nand more", "not_known": ["who\x1b[2Juses it"]}}]})
        said = service.survey(self.home, "example", {"plain": nasty})
        self.assertTrue(said[0].startswith("kept "), said); self.assertNotIn("\x1b", "".join(said)); self.assertNotIn("\x07", "".join(said)); self.assertIn("  what: a shop]0;other and more", said)
    def test_a_stop_put_on_while_it_waited_starts_no_engine(self):
        model, real = self.model(), state.line
        @contextlib.contextmanager
        def line(folder):
            self.home.stop_file.write_text("the owner said so\n")   # while it waited in the line
            with real(folder): yield
        with unittest.mock.patch.object(state, "line", line):
            self.assertTrue(service.survey(self.home, "example", {"plain": model})[0].startswith("skipped: stopped"))
        self.assertEqual(model.asked, [])
    def test_a_survey_waits_for_no_cycle_and_says_so(self):
        model = self.model()
        with state.working(self.home.data, "example"):
            self.assertEqual(service.survey(self.home, "example", {"plain": model}), ["skipped: a cycle is working on this application; try again when it is done"])
        self.assertEqual(model.asked, [])
    def test_the_command_prints_what_happened_and_says_skipped_with_3(self):
        for said, code in ((["kept 12345678: nyx show 12345678"], 0), (["skipped: no model engine is set up"], 3)):
            out = io.StringIO()
            with unittest.mock.patch.object(service, "survey", return_value=said) as survey, contextlib.redirect_stdout(out):
                self.assertEqual(nyx.command(self.home, "survey", ["example"], run, service), code)
            survey.assert_called_once_with(self.home, "example"); self.assertEqual(out.getvalue(), said[0] + "\n")
        self.assertIn("nyx survey <application>", nyx.__doc__)


if __name__ == "__main__":
    unittest.main()
