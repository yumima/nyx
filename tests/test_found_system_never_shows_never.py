# SPDX-License-Identifier: AGPL-3.0-only
"""The System view says a job ran before it ever ran: `topology` keeps 0 as the time of the last run, and `ui.system` shows it as a date, so a Nyx that never ran a cycle reads "last ran Jan 01 1970" instead of "never"."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service, ui
import test_path


class System(test_path.Path):
    def test_a_nyx_that_never_ran_a_cycle_shows_never_and_not_a_date(self):
        self.assertEqual(service.topology(self.home, 1234)["nyx"]["last"], 0)   # no run yet: 0 stands for none, not for a moment
        self.assertIn("never", ui.system(service.topology(self.home, 1234)))
        self.assertNotIn("1970", ui.system(service.topology(self.home, 1234)))


if __name__ == "__main__":
    unittest.main()
