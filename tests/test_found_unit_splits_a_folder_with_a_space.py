# SPDX-License-Identifier: AGPL-3.0-only
"""The systemd unit names Nyx's own program without quotes, so a Nyx kept in a folder with a space in its name is never started by it."""
import pathlib, shlex, sys, tempfile, types, unittest, unittest.mock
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

    def test_the_unit_that_was_written_is_known_again_whatever_its_folder_is_called(self):
        with tempfile.TemporaryDirectory() as folder:
            script = pathlib.Path(folder).resolve() / 'my "50%" $tools/nyx.py'
            with unittest.mock.patch.object(ops, "MAC", False), unittest.mock.patch.object(nyx, "__file__", str(script)), unittest.mock.patch.object(sys, "executable", "/opt/a$b/python3"):
                path, text, _ = ops.service(types.SimpleNamespace(config=pathlib.Path(folder)))
            path.write_text(text); self.assertIn('50%%', text); self.assertIn('$$tools', text); self.assertIn('ExecStart="/opt/a$b/python3" ', text)   # systemd takes a program's own path as it is
            self.assertIs(ops.starts(path, script), True); self.assertIs(ops.starts(path, "/opt/other/nyx.py"), False)


if __name__ == "__main__":
    unittest.main()
