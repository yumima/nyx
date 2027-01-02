# SPDX-License-Identifier: AGPL-3.0-only
"""What a job earned towards acting alone counts for the engine and model it was earned with, and for no other."""
import pathlib, shutil, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run, service
import test_path

ALONE = test_path.APP.replace('mode = "approve"', 'mode = "alone"').replace("max_a_day = 2", "max_a_day = 9\nalone = true").replace("Drafted with AI, approved by a person.", "Drafted with AI.")
HOST = '''owner = "the-owner"
[engines.plain]
kind = "model"
runs = "local"
model = "a"
[engines.other]
kind = "model"
runs = "local"
model = "b"
[applications.example]
alone = "open"
'''
PLAIN, OTHER = ("plain", "a"), ("other", "b")
Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class EarnedByEngine(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        (self.app / ".nyx/app.toml").write_text(ALONE); self.commit("alone")
        (self.home.config / "host.toml").write_text(HOST)
        self.changes = 0
        for name, number in (("ALONE_AFTER", 2), ("ALONE_A_DAY", 9)):
            patch = unittest.mock.patch.object(nyx, name, number); patch.start(); self.addCleanup(patch.stop)
    def change(self):
        self.changes += 1; (self.app / "note.txt").write_text(str(self.changes)); self.commit(f"change {self.changes}")
    def record(self, ask):
        st = self.home.state()
        try: return ask(st)
        finally: st.db.close()
    def cycle(self, engine):
        """One cycle in which this engine alone is there: the effect the job made in it."""
        before = {one["id"] for one in self.record(lambda st: st.items())}
        run.cycle(self.home, {engine: test_path.engine})
        (made,) = [one for one in self.record(lambda st: st.items()) if one["id"] not in before and one["kind"] == "outbox"]
        return service.item(self.home, made["id"])
    def made(self, engine):
        self.change()
        return self.cycle(engine)
    def approved(self, engine, times=2):
        """Effects of this engine that waited and got their yes, unchanged."""
        found = []
        for _ in range(times):
            found.append(self.made(engine)); self.waits(found[-1]); self.assertEqual(self.yes(found[-1])["result"], "done")
        return found
    def waits(self, item, earned=None):
        self.assertEqual(item["status"], "waiting", item["reason"])
        if earned is not None:
            self.assertIn(f"{earned} of the job's latest effects in a row", item["reason"])
    def alone(self, item): self.assertEqual((item["status"], item["reason"]), ("done", run.BY_ITSELF))
    def earned(self, maker):
        config = run.applications(self.home)["example"].config
        return self.record(lambda st: run.earned(st, config, "post", maker))

    def test_another_engine_waits_for_a_yes_and_the_first_ones_row_stands(self):
        self.approved("plain"); self.alone(self.made("plain"))
        item = self.made("other"); self.waits(item, 0)
        self.assertEqual([one["mode"] for one in service.jobs(self.home) if one["job"] == "post"], ["alone"])   # nothing is demoted
        self.assertEqual(self.record(lambda st: st.demoted("example")), {})
        self.assertEqual(service.reject(self.home, item["id"], "the-owner")["result"], "rejected")
        self.alone(self.made("plain"))   # the no was to the other one's work
    def test_another_model_of_the_same_engine_waits_and_the_first_goes_on_where_it_was(self):
        self.approved("plain")
        (self.home.config / "host.toml").write_text(HOST.replace('model = "a"', 'model = "c"')); self.waits(self.made("plain"), 0)
        (self.home.config / "host.toml").write_text(HOST); self.alone(self.made("plain"))
    def test_each_engine_earns_and_loses_its_own(self):
        plain = self.approved("plain"); self.approved("other"); self.alone(self.made("other"))
        self.assertEqual(service.undo(self.home, plain[-1]["id"], "the-owner")["result"], "undone")
        self.waits(self.made("plain"), 0)
        self.assertEqual((self.earned(PLAIN), self.earned(OTHER)), (0, 2)); self.alone(self.made("other"))
    def test_effects_whose_engine_is_not_known_count_for_none(self):
        self.approved("plain"); self.alone(self.made("plain"))
        with unittest.mock.patch.object(nyx, "ALONE_AFTER", 3): self.approved("plain", 1)   # a third yes
        self.assertEqual(self.earned(PLAIN), 3)
        self.record(lambda st: st.db.execute("delete from makers"))   # as items made before their engine was kept
        self.waits(self.made("plain"), 0); self.assertIsNone(self.earned(None))
    def test_an_engine_whose_model_is_not_named_acts_alone_on_nothing(self):
        (self.home.config / "host.toml").write_text(HOST.replace('model = "a"\n', "")); self.approved("plain", 3)   # another model may answer by the same name tomorrow
        self.waits(self.made("plain")); self.assertIsNone(self.earned(("plain", "")))
    def not_taken(self, status, later):
        self.approved("plain"); self.approved("other"); self.assertEqual((self.earned(PLAIN), self.earned(OTHER)), (2, 2)); last = self.made("plain"); self.alone(last)
        self.record(lambda st: (st.set_item(last["id"], status, "no answer"), later and (st.say(f"later/{last['id']}", "refused"), st.never_done(last["id"]))))   # what the network refused keeps no finished action
        self.assertEqual((self.earned(PLAIN), self.earned(OTHER)), (0, 0)); self.waits(self.made("other"), 0)
    def test_a_post_that_may_have_been_sent_ends_every_engines_row(self): self.not_taken("unknown", False)
    def test_a_post_the_network_refused_ends_every_engines_row(self): self.not_taken("held", True)
    def test_a_persons_no_to_what_the_network_refused_mends_no_row(self): self.not_taken("rejected", True)
    def test_letting_go_of_what_the_network_refused_mends_no_row(self): self.not_taken("let go", True)
    def test_a_wrong_one_whose_engine_is_not_known_ends_every_row(self):
        old = self.made("plain"); self.yes(old)
        with unittest.mock.patch.object(nyx, "ALONE_AFTER", 9): self.approved("plain"); self.approved("other")
        self.record(lambda st: st.db.execute("delete from makers where id = ?", (old["id"],))); self.assertEqual((self.earned(PLAIN), self.earned(OTHER)), (2, 2))
        self.assertEqual(service.undo(self.home, old["id"], "the-owner")["result"], "undone"); self.assertEqual((self.earned(PLAIN), self.earned(OTHER)), (0, 0))
    def test_a_job_that_never_acts_alone_does_the_same_with_either_engine(self):
        (self.app / ".nyx/app.toml").write_text(ALONE.replace('mode = "alone"', 'mode = "approve"')); self.commit("approve")
        self.approved("plain"); self.change()
        kept, found = self.root / "kept", []
        shutil.copytree(self.home.data, kept)
        for engine in ("plain", "other"):   # the same record and the same commit for both
            shutil.rmtree(self.home.data); shutil.copytree(kept, self.home.data)
            item = self.cycle(engine); self.waits(item); self.assertEqual(item["made_with"]["engine"], engine)
            found.append({name: item[name] for name in ("id", "content", "status", "reason")})
        self.assertEqual(found[0], found[1])


if __name__ == "__main__":
    unittest.main()
