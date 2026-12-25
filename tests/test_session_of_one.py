# SPDX-License-Identifier: AGPL-3.0-only
"""The session of one application: everything it shows and asks is of that application alone."""
import pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run, service, session
from test_one_application import Two


class SessionOfOne(Two):
    def setUp(self):
        Two.setUp(self)
        self.settings(lambda text: text.replace('reads = ["code"]', 'reads = ["code", "owner"]'))   # only the application another has jobs that can be asked
    def play(self, app, *lines):
        said, worked, lines = [], [], list(lines)
        def ask(prompt):
            said.append(prompt)
            if not lines:
                raise EOFError
            return lines.pop(0)
        session.run(self.home, ask, said.append, lambda app, job: worked.append((app, job)) or [f"{app} {job} ran"], app=app)
        return "\n".join(said), worked
    def test_everything_in_it_is_of_the_chosen_application_alone(self):
        lines = ("/status", "/inbox", "/log", "/asks", "/agent", "/dashboard", "/report")
        said, worked = self.play("another", *lines)
        self.assertIn("Nyx  ·  another  ·", said); self.assertIn("another/notes ❯ ", said); self.assertNotIn("example", said); self.assertEqual(worked, [])
        self.assertIn("example", self.play(None, *lines)[0])
    def test_words_go_to_its_agents_only_and_a_run_of_another_application_is_refused(self):
        said, worked = self.play("another", "note this change please", "/run example notes", "/agent example/notes")
        self.assertEqual(worked, [("another", "notes")]); self.assertEqual(service.asks(self.home)[0]["app"], "another")
        self.assertIn("This session is of another alone: /run another <job>", said); self.assertIn("No agent 'example/notes' takes", said)
    def test_an_item_of_another_application_is_neither_judged_nor_undone_in_it(self):
        st = self.home.state()
        try: theirs = next(one["id"] for one in st.items() if one["app"] == "example")
        finally: st.db.close()
        with unittest.mock.patch.object(service, "judge", side_effect=AssertionError("judged")), unittest.mock.patch.object(service, "undo", side_effect=AssertionError("undone")):
            said, worked = self.play("another", f"/judge {theirs} wrong no", f"/undo {theirs}", f"/judge {theirs[:8]} right")
        self.assertEqual(said.count("This session is of another alone: that item is of example."), 3)
    def test_a_stop_and_a_resume_in_it_are_of_that_application_alone(self):
        said, worked = self.play("another", "/stop")
        self.assertIn("another alone is halted", said); self.assertFalse(self.home.stop_file.exists()); self.assertIsNone(run.stopped(self.home, "example")); self.assertIsNotNone(run.stopped(self.home, "another"))
        self.home.stop_file.touch()
        self.play("another", "/resume")
        self.assertIsNone(run.stopped_alone(self.home, "another")); self.assertTrue(self.home.stop_file.exists())   # the stop of everything is not lifted from here
    def test_a_name_nothing_is_known_by_is_refused_and_the_command_opens_the_session_of_that_one(self):
        with self.assertRaises(service.Unlisted): self.play("nothing")
        code, said = self.command("session", "nothing"); self.assertEqual(code, 4); self.assertIn("example", said); self.assertIn("another", said)
        with unittest.mock.patch.object(session, "run", return_value=0) as opened:
            self.assertEqual(nyx.command(self.home, "session", ["another"], run, service), 0)
        opened.assert_called_once_with(self.home, app="another"); self.assertIn("nyx session <application>", nyx.__doc__)


if __name__ == "__main__":
    unittest.main()
