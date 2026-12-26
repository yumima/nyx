# SPDX-License-Identifier: AGPL-3.0-only
"""An asking kept while its job is already at work on an earlier one is said to be working, though that run began before it was asked and the job takes it up on its next run."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service
from test_one_application import Two


class AskedWhileItsJobRuns(Two):
    def test_an_asking_made_after_the_run_began_is_waiting_and_not_working(self):
        self.settings(lambda text: text.replace('reads = ["code"]', 'reads = ["code", "owner"]'))   # the second application's jobs take what the owner asks
        states = lambda: {one["text"]: one["state"] for one in service.asks(self.home, app="another")}
        self.assertEqual(service.ask(self.home, "another", "notes", "the first", "the-owner")["result"], "asked")
        self.assertEqual(states(), {"the first": "waiting"})
        with run.noted(self.home, "another", "notes"):   # the job is at work from here on, as a cycle notes it
            self.assertEqual(states(), {"the first": "working"})
            self.assertEqual(service.ask(self.home, "another", "notes", "the second", "the-owner")["result"], "asked")
            self.assertEqual(states(), {"the first": "working", "the second": "waiting"})


if __name__ == "__main__":
    unittest.main()
