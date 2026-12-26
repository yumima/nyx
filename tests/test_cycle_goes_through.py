# SPDX-License-Identifier: AGPL-3.0-only
"""A cycle comes to its end whatever another Nyx left in the record, and one that can't is said to the owner until it does."""
import contextlib, io, os, pathlib, re, sqlite3, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import monitor, nyx, run, service, state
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
    def test_a_column_that_must_be_filled_fails_the_write_and_loses_nothing_unsaid(self):
        self.record(lambda st: st.db.executescript("drop table seen; create table seen (app text not null, job text not null, input text not null, at real not null, of_another text not null, primary key (app, job, input))"))
        with self.assertRaises(sqlite3.IntegrityError): self.record(lambda st: st.saw("example", "post", ["one"]))
    def test_every_write_names_its_columns_and_none_is_passed_over_or_empties_another(self):
        self.assertEqual(re.findall(r"insert (?:or \w+ )?into \w+ values|insert or (?:ignore|replace)", pathlib.Path(state.__file__).read_text()), [])
    def test_a_cycle_that_fails_is_said_once_and_until_one_goes_through(self):
        def fails(*given, **more): raise sqlite3.OperationalError("table runs has 9 columns: a customer's words")
        with unittest.mock.patch.object(run, "attended", fails):
            for _ in range(2): code, said = self.due(); self.assertEqual(code, 1); self.assertIn("this cycle failed: OperationalError", said)
        (one,) = self.found(); self.assertFalse(one["need"]["yours"]); self.assertRegex(one["need"]["ask"], r"could not finish its work on example: OperationalError at run\.py:\d+\."); self.assertIn("Jobs may have had no turn", one["need"]["ask"])
        self.assertNotIn("customer", str(one)); self.assertNotIn("customer", self.home.ledger.read_text()); self.assertEqual(sum(line.get("item") == one["id"] for line in service.log(self.home)), 1)
        self.assertIn("could not finish its work on example", self.ask("GET", "/?item=" + one["id"])[1])
        with unittest.mock.patch.object(run, "attended", side_effect=KeyError): self.due()   # another error in its place is said as it is
        (other,) = self.found(); self.assertIn("example: KeyError", other["need"]["ask"]); self.assertEqual(service.item(self.home, one["id"])["status"], "done")
        service.stop(self.home, "the-owner", "example"); self.due(); self.assertEqual(len(self.found()), 1); service.resume(self.home, "the-owner", "example")   # one that tried nothing went through nothing
        self.assertEqual(run.cycle(self.home, {})[0][0], "example"); self.assertEqual(self.found(), []); self.assertEqual(service.item(self.home, other["id"])["status"], "done")   # a cycle by hand tells as well
    def test_an_error_before_the_application_is_reached_is_said_too_and_one_of_a_study_is_no_failed_cycle(self):
        for name in ("applications", "stopped"):
            with unittest.mock.patch.object(run, name, side_effect=KeyError): code, said = self.due()
            self.assertEqual(code, 1); self.assertEqual(len(self.found()), 1, name)
        self.due(); self.assertEqual(self.found(), [])
        with unittest.mock.patch.object(service, "studies", side_effect=KeyError): code, said = self.due()
        self.assertEqual((code, self.found()), (0, [])); self.assertIn("the study of what was called wrong failed: KeyError", said); self.assertEqual([line["result"] for line in service.log(self.home) if line.get("stage") == "study"], ["failed"])
    def test_what_failed_of_an_application_that_is_gone_is_closed(self):
        with unittest.mock.patch.object(run, "attended", side_effect=KeyError): self.due()
        self.assertEqual(len(self.found()), 1); (self.home.config / "apps").write_text(""); monitor.watch(self.home); self.assertEqual(self.found(), [])
    def test_a_record_that_can_not_be_written_is_no_second_failure(self):
        def fails(*given, **more): raise RuntimeError
        with unittest.mock.patch.object(run, "attended", fails), unittest.mock.patch.object(run, "broke", fails): code, said = self.due()
        self.assertEqual(code, 1); self.assertIn("this cycle failed: RuntimeError", said)


if __name__ == "__main__":
    unittest.main()
