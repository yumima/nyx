# SPDX-License-Identifier: AGPL-3.0-only
"""A guided start of one application: its newest survey, the jobs that can be asked under their labels, and how one is asked."""
import pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, run, service, ui
from test_one_application import Two


class Start(Two):
    def setUp(self):
        Two.setUp(self)
        self.settings(lambda text: text.replace('reads = ["code"]', 'reads = ["code", "owner"]').replace('purpose = "note what changed"', 'label = "engineering"\npurpose = "note what changed"'))
    def survey(self, id, what):
        st = self.home.state()
        try:
            with st.db:
                st.add_item(id, "another", service.SURVEY, "report", {"title": "Survey of another", "what": what, "build": "make", "tests": "make test", "users": "not known", "automated": "<b>none</b>", "not_known": []}, [])
                st.set_item(id, run.DONE, "kept by the test", None)
        finally:
            st.db.close()
    def count(self):
        st = self.home.state()
        try:
            return len(st.items())
        finally:
            st.db.close()
    def test_start_says_the_newest_survey_the_jobs_under_their_labels_and_the_command_and_changes_nothing(self):
        before, items = (self.home.data / "ledger.jsonl").read_bytes(), self.count()
        with unittest.mock.patch.object(engines, "available", side_effect=AssertionError):   # no engine is asked for, let alone started
            code, said = self.command("start", "another")
            self.assertEqual(code, 0); self.assertIn("no survey of another is kept; to make one: nyx survey another", said); self.assertTrue(said.endswith('to ask one: nyx ask another <job> "<words>"\n'))
            self.assertLess(said.index("engineering:"), said.index("notes")); self.assertLess(said.index("notes"), said.index("no label:")); self.assertLess(said.index("no label:"), said.index("post")); self.assertIn("note what changed", said)
            self.survey("s-old", "an old shop"); time.sleep(0.01); self.survey("s-new", "a shop")
            code, said = self.command("start", "another")
            self.assertIn("in full: nyx show s-new", said); self.assertIn("  what: a shop", said); self.assertNotIn("an old shop", said)
            code, said = self.command("start", "example")
            self.assertEqual(code, 0); self.assertIn("no job of example takes what you ask", said); self.assertNotIn("to ask one", said)
            code, said = self.command("start", "nothing"); self.assertEqual(code, 4); self.assertIn("another", said)
            self.assertEqual(self.command("start")[0], 2)
        self.assertEqual((self.home.data / "ledger.jsonl").read_bytes(), before); self.assertEqual(self.count(), items + 2)   # only the two surveys the test kept
    def test_an_application_whose_settings_cant_be_read_is_said_as_not_usable_never_as_having_no_jobs(self):
        self.settings(lambda text: text + "\nnot toml [\n")
        name = next(name for name, one in run.applications(self.home).items() if one.config is None)
        code, said = self.command("start", name)
        self.assertEqual(code, 4); self.assertIn("NOT USABLE: ", said); self.assertIn("its jobs are not known", said); self.assertNotIn("no job of", said)
        page = ui.page(self.home, "token", view="applications", only=name); self.assertIn("Its jobs are not known.", page); self.assertNotIn("No job of it takes", page)
    def test_the_page_of_one_application_shows_the_same_groups_with_the_command_that_asks(self):
        self.survey("s-one", "a shop")
        page = ui.page(self.home, "token", view="applications", only="another")
        for text in ("<summary>Ask its agents</summary>", "<h3>engineering</h3>", "<h3>no label</h3>", '<code>nyx ask another &lt;job&gt; "&lt;words&gt;"</code>', "&lt;b&gt;none&lt;/b&gt;", 'name="only" value="another"'): self.assertIn(text, page)
        self.assertNotIn("<b>none</b>", page); self.assertNotIn('action="/ask"', page); self.assertNotIn("<select", page)   # the terminal's alone
        theirs = ui.page(self.home, "token", view="applications", only="example"); self.assertIn("No job of it takes what you ask", theirs); self.assertNotIn("nyx ask", theirs)
        about = next(one for one in service.projects(self.home) if one["name"] == "another")
        self.assertNotIn("Ask its agents", ui.project(about, [], []))


if __name__ == "__main__":
    unittest.main()
