# SPDX-License-Identifier: AGPL-3.0-only
"""A run that was skipped is shown as failed on the Agents view: `cycle` records a skipped run as `ran(ok=False)` and the ledger line as result "skipped", but `service.agents` reads only `ok` and shows "failed" — skipped is never reported as failed."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service, ui
import test_path


Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests


class Agents(Fixture):
    def test_a_skipped_run_is_shown_as_skipped_and_never_as_failed(self):
        (self.home.config / "host.toml").write_text('owner = "the-owner"\n[engines.plain]\nkind = "model"\nruns = "local"\nurl = "http://127.0.0.1:11435"\nmodel = "m"\n')
        def broken(app, job, *a): raise TimeoutError("no answer")
        happened = run.cycle(self.home, {"plain": broken})   # the engine fails: every run is skipped, none is worked on
        self.assertTrue(all(what.startswith("skipped") for _, _, what in happened), happened)
        self.assertIn("skipped", service.log(self.home, limit=None)[-1]["result"])   # the ledger itself says skipped
        shown = {one["job"]: one["state"] for one in service.agents(self.home)}
        self.assertNotEqual(shown["notes"], "failed"); self.assertNotEqual(shown["post"], "failed")
        self.assertEqual(shown["notes"], "skipped"); self.assertEqual(shown["post"], "skipped")


if __name__ == "__main__":
    unittest.main()
