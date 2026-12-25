# SPDX-License-Identifier: AGPL-3.0-only
"""A job's cases that run the tests of an application with both `serve` and a live host can't be tried under any setting, but the reason given is to set tests = "sealed", even where it is set."""
import pathlib, sys, types, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run


class ServedCaseReason(unittest.TestCase):
    def test_a_served_application_is_told_why_its_cases_can_not_be_tried(self):
        config = {"name": "example", "jobs": {"fix": {}},
                  "build": {"prepare": [], "blocked_hosts": ["shop.example.com"], "serve": "make serve", "ready_url": "https://localhost:8443/health"}}
        application = types.SimpleNamespace(config=config, files={"cases/fix.toml": b'[[case]]\ninput = "x"\nmakes = 1\npasses = true\n'})
        for way in ("sealed", "open"):
            with self.subTest(tests=way):
                host = {"applications": {"example": {"tests": way}}}
                make, why = run.trying(None, application, "fix", None, host)   # it answers before it needs a home or an engine
                self.assertIsNone(make)
                self.assertEqual(why, run.live(host, config))                  # the true reason: neither setting helps


if __name__ == "__main__":
    unittest.main()
