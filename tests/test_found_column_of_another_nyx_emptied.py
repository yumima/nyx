# SPDX-License-Identifier: AGPL-3.0-only
"""What another Nyx kept in a column of its own is lost when this one writes to the same row again: the row is replaced whole, and not only the columns the write names."""
import pathlib, sys, tempfile, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1])]
import state


class ColumnOfAnotherNyxEmptied(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.st = state.State(pathlib.Path(folder.name) / "state.db"); self.addCleanup(self.st.db.close)

    def test_a_row_written_again_keeps_what_another_nyx_put_in_its_own_column(self):
        self.st.ran("example", "post", 100.0)
        self.st.db.execute("alter table ran add column of_another text")
        self.st.db.execute("update ran set of_another = 'kept'")
        self.st.ran("example", "post", 200.0, ok=False)
        self.assertEqual(self.st.last_ran("example", "post"), (200.0, False))   # the write itself went through
        self.assertEqual(self.st.db.execute("select of_another from ran").fetchall(), [("kept",)], "writing the row again emptied the column of another Nyx")


if __name__ == "__main__":
    unittest.main()
