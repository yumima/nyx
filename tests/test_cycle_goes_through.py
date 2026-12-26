# SPDX-License-Identifier: AGPL-3.0-only
"""A cycle comes to its end whatever another Nyx left in the record, and one that can't is said to the owner until it does."""
import contextlib, io, os, pathlib, re, sqlite3, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run, service, state
import test_needs


class GoesThrough(test_needs.Kept):
    def due(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): return nyx.main(["run", "--due", "example"]), out.getvalue()
    def found(self): return [one for one in service.needs(self.home) if one["content"].get("what") == "cycle"]

    def test_a_record_with_columns_of_another_nyx_is_written_to_as_any(self):
        def more(st):
            for (table,) in st.db.execute("select name from sqlite_master where type = 'table'").fetchall(): st.db.execute(f"alter table {table} add column of_another text")
        self.record(more)
        self.record(lambda st: st.run_ended("example", "post", True, 1.0, "m", False)); self.assertEqual(len(self.record(lambda st: st.db.execute("select * from runs").fetchall())), 1)
        self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING); self.assertEqual(service.reject(self.home, "e1", "the-owner")["result"], "rejected")
        code, said = self.due(); self.assertEqual(code, 0, said); self.assertNotIn("failed", said)
    def test_every_write_names_its_columns(self):
        self.assertEqual(re.findall(r"insert (?:or \w+ )?into \w+ values", pathlib.Path(state.__file__).read_text()), [])
    def test_a_cycle_that_fails_is_said_once_and_until_one_goes_through(self):
        def fails(*given, **more): raise sqlite3.OperationalError("table runs has 9 columns: a customer's words")
        with unittest.mock.patch.object(run, "attended", fails):
            for _ in range(2): code, said = self.due(); self.assertEqual(code, 1); self.assertRegex(said, r"this cycle failed: OperationalError at run\.py:\d+")
        (one,) = self.found(); self.assertFalse(one["need"]["yours"]); self.assertRegex(one["need"]["ask"], r"could not finish its work on example: OperationalError at run\.py:\d+"); self.assertIn("Jobs may have had no turn", one["need"]["ask"])
        self.assertNotIn("customer", str(one)); self.assertNotIn("customer", self.home.ledger.read_text()); self.assertEqual(sum(line.get("item") == one["id"] for line in service.log(self.home)), 1)
        self.assertIn("could not finish its work on example", self.ask("GET", "/?item=" + one["id"])[1])
        code, said = self.due(); self.assertEqual(code, 0, said); self.assertEqual(self.found(), []); self.assertEqual(service.item(self.home, one["id"])["status"], "done")
    def test_a_record_that_can_not_be_written_is_no_second_failure(self):
        def fails(*given, **more): raise RuntimeError
        with unittest.mock.patch.object(run, "attended", fails), unittest.mock.patch.object(run, "broke", fails): code, said = self.due()
        self.assertEqual(code, 1); self.assertIn("this cycle failed: RuntimeError", said)


if __name__ == "__main__":
    unittest.main()
