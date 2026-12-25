# SPDX-License-Identifier: AGPL-3.0-only
"""A systemd unit is known for the Nyx it runs, whatever that Nyx's folder is called: a space, a quote, a % or a $ in its name."""
import pathlib, sys, tempfile, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import ops


class UnitWithASpace(unittest.TestCase):
    def test_a_unit_is_known_for_the_nyx_it_runs_whatever_its_folder_is_called(self):
        with tempfile.TemporaryDirectory() as folder:
            top = pathlib.Path(folder).resolve(); unit = top / "nyx.service"
            unit.write_text(f'[Service]\nExecStart="/opt/a$b/python3" "{top}/my \\"50%%\\" $$tools/nyx.py" run\n')   # as systemd wants it written: %% is one %, $$ one $
            self.assertIs(ops.starts(unit, top / 'my "50%" $tools/nyx.py'), True); self.assertIs(ops.starts(unit, "/opt/other/nyx.py"), False)


if __name__ == "__main__":
    unittest.main()
