# SPDX-License-Identifier: AGPL-3.0-only
"""When nothing comes of a coding task, its cause is kept and counted, and the engine's words stay out of the ledger."""
import pathlib, sys, time, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service, ui
import test_flow

BROKE = "its change was not taken: it breaks tests that pass without it"


class Nothing(test_flow.Fixture):
    settings, happened, asking = (vars(test_flow.Flow)[name] for name in ("settings", "happened", "asking"))
    def setUp(self):
        test_flow.Flow.setUp(self); self.asking()
        self.settings('["test -f fixed.txt", "echo all good"]', '["test ! -f broken.txt"]')
    def ask(self, words, engine):
        self.assertEqual(service.ask(self.home, "example", "build", words, "the-owner")["result"], "asked")
        self.assertEqual(self.happened({"plain": lambda *told: [], "coder": engine})["build"], "made nothing")

    def test_the_cause_is_what_nyx_measured_and_the_engines_words_are_kept_beside_the_ledger(self):
        def breaks(app, job, brief, inputs, folder): (pathlib.Path(folder) / "broken.txt").write_text("x"); return "I changed no file"
        self.ask("add one", breaks)
        self.ask("add two", lambda *told: "")
        self.ask("add three", lambda *told: "x" * 500 + "\x1b[31mthe <b>file</b> is not there\x1b[0m")
        self.assertEqual([line.get("reason") for line in service.log(self.home, limit=None) if line.get("result") == "made nothing"], [BROKE, "it changed no file", "it changed no file"])   # whatever the engine said
        box = service.detail(self.home, "example", "job/build")
        self.assertEqual(box["causes"], [["it changed no file", 2], [BROKE, 1]])
        self.assertEqual([one["said"] for one in box["nothing"]], ["(its end) " + ("x" * 500 + "the <b>file</b> is not there")[-400:], "", "I changed no file"])
        self.assertNotIn("is not there", self.home.ledger.read_text())
        shown = ui.boxed(box | {"problem": "", "state": "idle", "last": ""}).split("<h3>Why it made nothing</h3>")[1]
        self.assertIn(BROKE, shown); self.assertLess(shown.index("it changed no file"), shown.index(BROKE))
        self.assertIn("the &lt;b&gt;file&lt;/b&gt; is not there", shown); self.assertIn("the engine said nothing", shown)
        self.assertEqual(service.report(self.home)["nothing"], {("example", "build"): box["causes"]})
        self.assertIn("  made nothing: 2 it changed no file; 1 " + BROKE, service.report_lines(self.home))
        st = self.home.state()
        try: st.forget(time.time() + 1); self.assertEqual(st.nothings("example", "build"), [])
        finally: st.db.close()

    def test_a_line_without_a_cause_is_counted_as_not_recorded(self):
        run.record(self.home, app="example", job="build", stage="decide", result="made nothing", item="")
        self.assertEqual(service.detail(self.home, "example", "job/build")["causes"], [["no cause was recorded", 1]])
        self.assertIn("  made nothing: 1 no cause was recorded", service.report_lines(self.home))


if __name__ == "__main__":
    unittest.main()
