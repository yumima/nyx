# SPDX-License-Identifier: AGPL-3.0-only
"""The session takes the answer to an item that is yours to post, shows it in its own form, and takes no line that begins with nyx for a task."""
import pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import service, session
import test_by_hand

Base = type("Base", (test_by_hand.Fixture,), {name: value for name, value in vars(test_by_hand.ByHand).items() if not name.startswith("test_")})   # its set-up, without its tests
WHERE, OUTSIDE = "https://post.example.com/1", "typed in a terminal, outside the session"


class Posted(Base):
    def sit(self, *typed, app=None):
        """What one sitting says to these lines. None of them may become a task; the jobs it ran are kept in self.ran."""
        said, lines, self.ran = [], [*typed, "/quit"], []
        with unittest.mock.patch.object(session.Session, "task") as task:
            session.run(self.home, lambda prompt: lines.pop(0), said.append, lambda *job: self.ran.append(job) or [], app)
        self.assertFalse(task.called, typed)
        return "\n".join(said)

    def test_what_can_be_done_is_shown_as_it_is_typed_in_the_session(self):
        id = self.handed(); said = self.sit("/show 1", "/reject 1", "/report")
        for words in ("Type here: /posted 1 [address]", "Type here: /posted 1 --not <why>", f"so a no says why: /posted {id[:8]} --not <why>"): self.assertIn(words, said)
        self.assertNotIn("nyx posted", said); self.assertEqual(self.now(id)["status"], "yours to post")
    def test_a_yes_in_the_session_says_how_it_is_answered_there(self):
        id = self.made()["id"]; said = self.sit("/approve 1", "y"); self.assertIn(f"then say so: /posted {id[:8]} [address], or /posted {id[:8]} --not <why>", said); self.assertNotIn("nyx posted", said)
    def test_it_is_answered_by_its_number_or_its_id(self):
        id = self.handed(); self.assertIn("  done: posted by hand by the-owner", self.sit(f"/posted 1 {WHERE}")); self.assertEqual((self.now(id)["status"], self.now(id)["ref"]), ("done", WHERE))
        self.assertIn("refused: no item that is yours to post", self.sit(f"/posted {id[:8]}"))   # it was answered
        other = self.handed(title="Another"); self.assertIn("done: ", self.sit(f"/posted {other[:8]}")); self.assertEqual(self.now(other)["status"], "done")
    def test_what_was_not_posted_says_why(self):
        id = self.handed(); self.assertNotIn("not posted: ", self.sit("/posted 1 --not", "/posted 7", "/posted zzzz", "/posted 1 http://post.example.com/1")); self.assertEqual(self.now(id)["status"], "yours to post")
        self.assertIn("  not posted: not posted, said the-owner: the site was down", self.sit("/posted 1 --not the site was down")); self.assertEqual(self.now(id)["status"], "not posted")
    def test_a_line_that_begins_with_nyx_is_carried_out_with_the_same_arguments(self):
        id = self.made()["id"]; self.assertIn("'whenever' is not a time", self.sit(f'nyx approve {id[:8]} --at "whenever"')); self.assertIn("is not a time", self.sit(f'nyx approve {id[:8]} --at ""')); self.assertEqual(self.now(id)["status"], "waiting")
        self.assertIn("yours to post: ", self.sit(f"nyx approve {id[:8]}", "y"))
        self.sit(f'nyx posted {id[:8]} --not "the site was down"'); self.assertEqual(self.now(id)["reason"], "not posted, said the-owner: the site was down")
        other = self.made(title="Another")["id"]; self.assertIn("rejected: ", self.sit(f"nyx reject {other[:8]}")); self.assertEqual(self.now(other)["status"], "rejected")
        self.sit("nyx run example post"); self.assertEqual(self.ran, [("example", "post")])
    def test_a_stop_as_a_terminal_takes_it_is_of_everything_in_a_session_of_one_application_too(self):
        self.sit("nyx stop", app="example"); self.assertTrue(self.home.stop_file.exists()); self.assertFalse(self.home.stop_of("example").exists())
        self.sit("nyx resume", app="example"); self.assertFalse(self.home.stop_file.exists())
        self.sit("/stop", app="example"); self.assertFalse(self.home.stop_file.exists()); self.assertTrue(self.home.stop_of("example").exists())
    def test_p_is_still_a_plan(self):
        with unittest.mock.patch.object(session.Session, "command") as command: session.Session(self.home, lambda _: "", lambda _: None, lambda *_: []).line("/p add a dark mode")
        command.assert_called_once_with("plan", ["add", "a", "dark", "mode"])
    def test_an_applications_name_after_it_is_taken_too(self):
        self.sit("nyx stop example"); self.assertTrue(self.home.stop_of("example").exists()); self.assertFalse(self.home.stop_file.exists())
        self.sit("nyx resume example"); self.assertFalse(self.home.stop_of("example").exists())
        self.assertIn("example, the last 7 days", self.sit("nyx report example")); self.assertIn("refused: no application is named 'nothing'", self.sit("nyx status nothing"))
    def test_any_other_is_said_to_be_typed_in_a_terminal(self):
        id = self.made()["id"]
        for line in ("nyx", "nyx connect account", "nyx ask example post write one more", "nyx new write one more", "nyx run --once", "nyx run --due example", "nyx log --refused", "nyx report 3", f"nyx approve {id[:8]} --at", f"nyx approve {id[:8]} --content {'0' * 64}", "nyx is slow today"):
            self.assertIn(OUTSIDE, self.sit(line), line); self.assertEqual(self.ran, [], line)
        self.assertIn(OUTSIDE, self.sit("nyx stop another", app="example")); self.assertFalse(self.home.stop_file.exists())   # a session of one application gives no command to another
        self.assertEqual(service.item(self.home, id)["status"], "waiting")


if __name__ == "__main__":
    unittest.main()
