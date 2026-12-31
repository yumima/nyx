# SPDX-License-Identifier: AGPL-3.0-only
"""An opening that fails before it wrote anything into host.toml takes away the [applications.<name>] table that was there from an earlier time, which `opened` is to leave as it stands: it undoes what it never did."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import opening
import test_opening


class EarlierTable(test_opening.Opening):
    def test_a_failed_opening_leaves_the_table_that_was_there_before_it(self):
        opening.granted(self.home, "shop", ["sh test.sh"], "", False)   # of an earlier time, when a project of this name was open
        before = self.host.read_text(); self.assertIn("[applications.shop]", before)
        opening.place(self.home, "shop").parent.write_text("")   # a file where the folder of the settings is to be: the first step fails, before host.toml is touched
        done = self.open()
        self.assertEqual((done["app"], done["lines"]), ("", ["nothing was opened: FileExistsError"]))
        self.assertEqual(self.host.read_text(), before)


for name in [name for name in dir(test_opening.Opening) if name.startswith("test_")]:
    setattr(EarlierTable, name, None)   # its set-up, without its tests


if __name__ == "__main__":
    unittest.main()
