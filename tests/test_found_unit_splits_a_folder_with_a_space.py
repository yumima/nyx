# SPDX-License-Identifier: AGPL-3.0-only
"""The systemd unit names Nyx's own program without quotes, so a Nyx kept in a folder with a space in its name is never started by it."""
import pathlib, shlex, sys, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, ops


class UnitWithASpace(unittest.TestCase):
    def test_the_unit_starts_nyx_from_a_folder_with_a_space_in_its_name(self):
        home = types.SimpleNamespace(config=pathlib.Path("/srv/config"))
        script = "/srv/my tools/nyx/nyx.py"
        with unittest.mock.patch.object(ops, "MAC", False), unittest.mock.patch.object(nyx, "__file__", script), \
                unittest.mock.patch.object(sys, "executable", "/usr/bin/python3"):
            script = str(pathlib.Path(script).resolve())
            text = ops.service(home)[1]
        started = [line.partition("=")[2] for line in text.splitlines() if line.startswith("ExecStart=")]
        self.assertEqual(len(started), 1)
        # systemd splits the line at each space that isn't quoted, as a shell does
        self.assertEqual(shlex.split(started[0]), ["/usr/bin/python3", script, "run"])


if __name__ == "__main__":
    unittest.main()
