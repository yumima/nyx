# SPDX-License-Identifier: AGPL-3.0-only
"""nyx demo, its parts about how freely a job works and what the owner sees: alone, stop, apps, monitor and suggest."""
import pathlib, sys, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import demo


class Freedom(unittest.TestCase):
    def shown(self, *words, code=0):
        said = []
        self.assertEqual(demo.main(list(words), said.append), code, "\n".join(said))
        return "\n".join(said)
    def test_a_job_earns_acting_alone_and_is_put_in_shadow(self):
        text = self.shown("alone")
        for words in ("and it takes 20", "done: carried out alone, with no yes asked", "is in shadow on this computer", "draft: job 'post' is in shadow", "restored: "): self.assertIn(words, text)
    def test_one_application_is_stopped_and_everything_and_both_are_lifted(self):
        text = self.shown("stop")
        for words in ("shop alone is halted", "blog · post: waiting", "blog: skipped, stopped", "a yes to the blog's post: held: stopped", "the blog's post: done: carried out"): self.assertIn(words, text)
        self.assertNotIn("skipped:", text)   # said only of a step the walk could not show
    def test_each_application_is_shown_alone(self):
        text = self.shown("apps")
        for word in ("status", "inbox", "report"):
            for name in ("shop", "blog"): self.assertIn(f"nyx {word} {name}: ", text)
    def test_an_address_is_down_and_answers_again(self):
        text = self.shown("monitor")
        for words in ("down: answered 503", "does not answer", "the alert is over: it answers again"): self.assertIn(words, text)
    def test_a_suggestion_stands_beside_what_waits_and_answers_nothing(self):
        text = self.shown("suggest")
        for words in ("suggested by stand-in: Reject", "to take it: nyx reject "): self.assertIn(words, text)
    def test_a_stop_that_does_not_hold_fails_the_command(self):
        with unittest.mock.patch.object(demo.service, "stop", return_value={"result": "stopped", "reason": "written"}): self.assertIn("not as it should be", self.shown("stop", code=1))


if __name__ == "__main__":
    unittest.main()
