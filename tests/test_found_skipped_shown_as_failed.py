# SPDX-License-Identifier: AGPL-3.0-only
"""A run that did not do its work is never reported as failed: one that an error ended broke off, and one that was held back was skipped, in the same words on every view."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service, ui
import test_path


Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests


class Agents(Fixture):
    def test_a_run_that_an_error_ended_broke_off_and_is_never_called_failed(self):
        (self.home.config / "host.toml").write_text('owner = "the-owner"\n[engines.plain]\nkind = "model"\nruns = "local"\nurl = "http://127.0.0.1:11435"\nmodel = "m"\n')
        def broken(app, job, *a): raise TimeoutError("no answer")
        happened = run.cycle(self.home, {"plain": broken})   # the engine fails: no run does its work
        self.assertTrue(all(what.startswith("skipped") for _, _, what in happened), happened)
        self.assertIn("skipped", service.log(self.home, limit=None)[-1]["result"])   # the ledger itself says skipped
        shown = {one["job"]: one["state"] for one in service.agents(self.home)}
        self.assertNotEqual(shown["notes"], "failed"); self.assertNotEqual(shown["post"], "failed")
        self.assertEqual((shown["notes"], shown["post"]), ("broke off", "broke off"))


if __name__ == "__main__":
    unittest.main()
