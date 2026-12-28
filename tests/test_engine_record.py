# SPDX-License-Identifier: AGPL-3.0-only
"""Each item keeps the engine and model that made it, from Nyx's own choice, and the report counts a job's work by them."""
import contextlib, io, pathlib, sqlite3, sys, unittest, unittest.mock, urllib.error
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, connectors, engines, nyx, run, service
import test_flow, test_path

without_tests = lambda one: {name: value for name, value in vars(one).items() if not name.startswith("test_")}
Fixture = type("Fixture", (unittest.TestCase,), without_tests(test_path.Path))
FlowFixture = type("FlowFixture", (test_flow.Fixture,), without_tests(test_flow.Flow))
HOST = 'owner = "the-owner"\n' + "".join(f'[engines.{name}]\nkind = "model"\nruns = "local"\nmodel = "{model}"\n' for name, model in (("plain", "a"), ("other", "b")))
PLAIN, OTHER, FEW = ("plain", "a"), ("other", "b"), "; fewer than 5 judged, too few to say how it does"


def shown(home, id):
    out = io.StringIO()
    with contextlib.redirect_stdout(out): nyx.show(home, service.item(home, id))
    return out.getvalue()


class Record(Fixture):
    def setUp(self):
        Fixture.setUp(self); (self.home.config / "host.toml").write_text(HOST)
    def change(self, text): (self.app / "note.txt").write_text(text); self.commit(f"change {text}")
    def cycle(self, name, engine=test_path.engine): return run.cycle(self.home, {name: engine})
    def items(self, job="post"):
        st = self.home.state()
        try: return [item for item in st.items() if item["job"] == job]
        finally: st.db.close()
    def makers(self):
        st = self.home.state()
        try: return st.makers()
        finally: st.db.close()
    def engines(self, job="post"): return {one["engine"]: one for one in service.report(self.home)["by_engine"].get(("example", job), [])}
    def two(self):
        """One post made by each engine: (the one from plain, the one from other)."""
        self.cycle("plain"); (first,) = self.items(); self.change("more"); self.cycle("other")
        return first, next(item for item in self.items() if item["id"] != first["id"])
    def judged(self):
        first, second = self.two()
        self.assertEqual(self.yes(service.item(self.home, first["id"]))["result"], "done"); self.assertEqual(service.reject(self.home, second["id"], "the-owner")["result"], "rejected")
        return first, second

    def test_each_item_keeps_its_maker_and_one_found_again_keeps_its_first(self):
        first, second = self.two(); (note,) = self.items("notes")
        self.assertEqual(self.makers(), {first["id"]: PLAIN, second["id"]: OTHER, note["id"]: PLAIN})   # the note says the same of both commits: it is one item
        self.assertEqual(service.item(self.home, first["id"])["made_with"], {"engine": "plain", "model": "a"}); self.assertEqual(service.item(self.home, second["id"])["made_with"], {"engine": "other", "model": "b"})
        self.assertIn("  made with plain (a)\n", shown(self.home, first["id"])); self.assertIn("  made with other (b)\n", shown(self.home, second["id"]))
    def test_the_report_counts_right_and_wrong_for_each_engine(self):
        self.judged(); found = self.engines()
        self.assertEqual({name: (one["model"], one["record"]["right"], one["record"]["wrong"], one["asked"]) for name, one in found.items()}, {"plain": ("a", 1, 0, 1), "other": ("b", 0, 1, 1)})
        said = "\n".join(service.report_lines(self.home))
        self.assertIn(f"example · post: 1 right, 1 wrong{FEW}\n", said); self.assertIn(f"  with plain (a): 1 right{FEW}", said); self.assertIn(f"  with other (b): 1 wrong{FEW}", said)
        self.assertIn(("example", "post"), api.answer(self.home, "/report", {})["by_engine"])
        self.assertEqual(service.by_engine(self.home, "another"), {})
    def test_a_run_that_made_nothing_counts_for_its_engine_and_one_without_an_engine_for_none(self):
        nothing = lambda app, job, instructions, inputs: []
        self.assertIn(("example", "post", "made nothing"), self.cycle("plain", nothing)); self.change("more")
        self.assertTrue(all(what.startswith("skipped: ") for app, job, what in run.cycle(self.home, {})))
        (one,) = self.engines().values(); self.assertEqual((one["engine"], one["asked"], one["nothing"], one["failed"]), ("plain", 1, 1, 0))
        said = "\n".join(service.report_lines(self.home)); self.assertIn("example · post: nothing judged yet\n  with plain (a): nothing judged yet; asked 1 time of late, of which 1 came to nothing", said)
    def test_what_an_answer_says_of_its_engine_changes_nothing(self):
        self.cycle("plain", lambda app, job, instructions, inputs: [{"kind": "outbox", "content": {"text": "x", "engine": "best"}, "engine": "best"}] if job == "post" else [])
        (item,) = self.items(); self.assertEqual(self.makers(), {item["id"]: PLAIN})
    def test_after_a_crash_a_saved_answer_goes_with_the_engine_that_gave_it(self):
        with unittest.mock.patch.object(run, "propose", side_effect=RuntimeError): self.cycle("plain")
        self.assertEqual((self.items(), self.makers()), ([], {})); asked = []
        self.cycle("other", lambda *given: asked.append(given) or [])
        (item,) = self.items(); self.assertEqual(asked, []); self.assertEqual(self.makers()[item["id"]], PLAIN)
    def test_when_one_engine_fails_the_one_that_answers_is_the_maker(self):
        def fails(*given): raise TimeoutError
        self.cycle("plain", fails); self.cycle("other")
        (item,) = self.items(); self.assertEqual(self.makers()[item["id"]], OTHER)
        found = self.engines(); self.assertEqual((found["plain"]["failed"], found["plain"]["nothing"], found["other"]["failed"]), (1, 0, 0))   # whether a run that failed made nothing is not known
    def test_an_item_whose_maker_is_not_known_counts_for_no_engine(self):
        first, second = self.judged(); line = lambda: next(one for one in service.report_lines(self.home) if one.startswith("example · post: ") and "judged" in one); before = line()
        st = self.home.state(); st.db.execute("delete from makers"); st.db.close()
        listed = service.report(self.home)["by_engine"][("example", "post")]; self.assertEqual([one["engine"] for one in listed], ["other", "plain", None])
        self.assertEqual([(one["record"]["right"], one["record"]["wrong"]) for one in listed], [(0, 0), (0, 0), (1, 1)]); self.assertEqual((listed[-1]["model"], listed[-1]["asked"]), (None, 0))
        self.assertEqual(line(), before); self.assertIn(f"  with an engine that is not known: 1 right, 1 wrong{FEW}", service.report_lines(self.home))
        self.assertIsNone(service.item(self.home, first["id"])["made_with"]); self.assertIn("  made with an engine that is not known\n", shown(self.home, first["id"]))
    def test_a_record_from_before_opens_and_its_runs_count_for_no_engine(self):
        self.home.state().db.close(); (path,) = self.home.data.glob("*.db")
        old = sqlite3.connect(path); old.execute("drop table runs")
        old.execute("create table runs (app text not null, job text not null, at real not null, ok integer not null, took real, mark text, idle integer)")
        old.execute("insert into runs values ('example', 'post', 1, 1, 2.5, 'm', 1)"); old.commit(); old.close()
        st = self.home.state(); self.assertEqual(st.last_runs("example", "post"), [{"at": 1.0, "ok": True, "came": "worked", "took": 2.5}]); self.assertEqual(st.turns(), {})
        st.db.execute("insert into runs (app, job, at, ok, took, mark, idle) values ('example', 'post', 2, 1, 2.5, 'm', 0)"); st.db.close()   # a window of an earlier Nyx, still open, goes on writing its runs
        self.assertEqual(service.by_engine(self.home), {})
        self.cycle("plain"); self.assertEqual(self.engines()["plain"]["asked"], 1)
    def test_a_programs_model_is_the_one_its_command_names_and_nothing_else_of_it_is_kept(self):
        key = "ghp_" + "a1B2" * 9
        host = {"engines": {"c": {"kind": "coding", "model": "left over", "command": ["env", f"SOME_KEY={key}", "claude", "-p", "{task}", "--model", "x"]}, "one": {"kind": "coding", "command": ["agent", "--model=y"]},
                            "none": {"kind": "coding", "model": "left over", "command": ["python3", "-m", "agent"]}, "last": {"kind": "coding", "command": ["agent", "--model"]}, "key": {"kind": "coding", "command": ["agent", "--model", key]},
                            "m": {"kind": "model", "model": "a"}, "bare": {"kind": "model"}}}
        self.assertEqual({name: run.maker_of(host, name)[1] for name in host["engines"]}, {"c": "x", "one": "y", "none": "", "last": "", "key": "", "m": "a", "bare": ""})
    def test_an_engine_that_was_not_asked_counts_nothing_and_one_that_only_fails_is_said(self):
        with unittest.mock.patch.object(run, "sense", side_effect=connectors.NotReady("a source can't be read")): self.cycle("plain")
        self.assertEqual(self.engines(), {})   # it was chosen, and never asked
        def full(*given): raise connectors.NotReady("asked 2 of 2 times this month")
        self.cycle("plain", full); self.assertEqual(self.engines(), {})
        def stopped(*given): raise engines.NotAsked("this computer doesn't hold the engine's key")
        self.cycle("plain", stopped); self.assertEqual(self.engines(), {})
        def fails(*given): raise TimeoutError
        self.cycle("plain", fails); self.assertIn("  with plain (a): nothing judged yet; asked 1 time of late, of which 1 failed", service.report_lines(self.home))
    def test_one_that_was_asked_before_its_cap_or_this_computer_stopped_it_did_fail(self):
        for error, noted, counts in ((connectors.NotReady("at its cap"), 0, False), (connectors.NotReady("at its cap"), 1, True), (engines.NotAsked("no key"), 1, False), (engines.NotAsked("no key"), 2, True), (OSError(), 0, True)):
            self.assertEqual(run.was_asked(error, noted), counts, (error, noted))
    def test_a_program_that_never_started_was_not_asked_and_one_stopped_in_a_conversation_was(self):
        folder = self.home.data / "room"; folder.mkdir(parents=True)
        with self.assertRaises(engines.NotAsked): engines.coding({"command": ["/no/such/program", "{task}"]})("a", "j", "b", [], folder)
        with self.assertRaises(engines.NotAsked): engines.coding({"command": ["true", "{task}"]})("a", "j", "b", [], folder / "gone" / "deeper")
        once, long, said = engines.spoken({"command": ["true"]}, folder).once, [{"role": "user", "content": "x" * (engines.LONGEST_ASKING + 1)}], [{"role": "assistant", "content": "show me"}]
        with self.assertRaises(engines.NotAsked): once("s", long)
        with self.assertRaises(engines.Failed) as caught: once("s", said + long)
        self.assertNotIsInstance(caught.exception, engines.NotAsked)
    def test_what_can_not_be_used_came_to_nothing(self):
        self.cycle("plain", lambda *given: [{"kind": "outbox", "content": "no table"}, {"kind": "what it likes", "content": {"text": "x"}}])
        self.assertEqual(self.items(), []); (one,) = self.engines().values(); self.assertEqual((one["asked"], one["nothing"], one["failed"]), (1, 1, 0))
    def test_a_saved_answer_is_no_asking_of_the_engine_chosen_next(self):
        with unittest.mock.patch.object(run, "propose", side_effect=RuntimeError): self.cycle("plain")
        self.cycle("other"); found = self.engines(); self.assertEqual(found["plain"]["asked"], 1); self.assertEqual(found.get("other", {"asked": 0})["asked"], 0)
    def test_one_asked_often_pushes_out_no_other(self):
        st = self.home.state(); st.turn("example", "post", "plain", "a", "made")
        for _ in range(60): st.turn("example", "post", "other", "b", "nothing")
        self.assertEqual(st.turns(), {("example", "post", "plain", "a"): (1, 0, 0), ("example", "post", "other", "b"): (50, 50, 0)}); st.db.close()


class Coding(FlowFixture):
    def test_a_proposed_change_has_the_coding_engine_as_its_maker(self):
        self.happened({"plain": test_flow.analyst, "coder": test_flow.coder})
        (item,) = [one for one in self.state_items() if one["kind"] == "pull-request"]
        self.assertEqual(service.item(self.home, item["id"])["made_with"], {"engine": "coder", "model": ""}); self.assertIn("  made with coder\n", shown(self.home, item["id"]))
        self.assertEqual(service.by_engine(self.home)[(item["app"], item["job"])][0]["asked"], 1)
        def gone(*given): raise urllib.error.URLError("no route")
        self.happened({"plain": test_flow.analyst, "coder": gone}); st = self.home.state()
        try: self.assertEqual({key[2]: counts for key, counts in st.turns().items()}["coder"][0], 1)   # nothing new to do: it was not asked
        finally: st.db.close()
        (found,) = [one for one in self.state_items() if one["job"] == "finder" and one["kind"] == "item"]
        self.assertIn("  made with plain\n", shown(self.home, found["id"]))   # its table names no model
    def test_a_model_that_does_not_answer_a_coding_job_failed(self):
        def gone(*given): raise urllib.error.URLError("no route")
        self.happened({"plain": test_flow.analyst, "coder": gone}); st = self.home.state()
        try: self.assertEqual({key[2]: counts for key, counts in st.turns().items()}["coder"], (1, 0, 1))
        finally: st.db.close()


if __name__ == "__main__":
    unittest.main()
