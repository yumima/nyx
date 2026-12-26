# SPDX-License-Identifier: AGPL-3.0-only
"""Where no application is listed, `nyx check` never reads host.toml and answers that nothing is wrong with it, so an update says nothing of settings the new version refuses."""
import pathlib, sys, tempfile, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, ops, run


class HostWithNoApplication(unittest.TestCase):
    def test_a_refused_host_toml_is_said_where_no_application_is_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = run.Home(pathlib.Path(tmp) / "config", pathlib.Path(tmp) / "data")
            home.config.mkdir(); home.data.mkdir()
            script, host = pathlib.Path(nyx.__file__).resolve(), home.config / "host.toml"
            host.write_text('owner = "the-owner"\n')
            self.assertEqual(ops.refused_settings(home, script), [])   # settings that are right: nothing to say
            host.write_text('owner = "the-owner"\nheartbeat = "http://watch.example.com"\n')
            self.assertIsNone(home.host())   # this version does refuse the file, whole
            self.assertIn("host.toml: heartbeat must be the https address", "\n".join(ops.refused_settings(home, script)))


if __name__ == "__main__":
    unittest.main()
