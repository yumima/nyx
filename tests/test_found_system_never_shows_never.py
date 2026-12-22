# SPDX-License-Identifier: AGPL-3.0-only
"""The System view says "never" for a Nyx that has not run a cycle: 0 stands for no run, and is never shown as a date."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service, ui
import test_path


Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests


class System(Fixture):
    def test_a_nyx_that_never_ran_a_cycle_shows_never_and_not_a_date(self):
        self.assertEqual(service.topology(self.home, 1234)["nyx"]["last"], 0)   # no run yet: 0 stands for none, not for a moment
        self.assertIn("never", ui.system(service.topology(self.home, 1234)))
        self.assertNotIn("1970", ui.system(service.topology(self.home, 1234)))


if __name__ == "__main__":
    unittest.main()
