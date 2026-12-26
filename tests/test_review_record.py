# SPDX-License-Identifier: AGPL-3.0-only
"""An agent's record says, beside right and wrong, how many merged changes went in as proposed and how much review added; what can't be told is not known, never 0."""
import contextlib, io, json, os, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, nyx, run, service, session, ui
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests
JOB, ONE, TWO = ("example", "post"), ("plain", "a"), ("other", "b")
FIRST = "1 of 3 merged went in as proposed; in the median 20% of the merged lines were added at review; beside them 1 could not be compared"
SECOND = "how much review changed is not known: none of 1 merged could be compared"
BOTH = FIRST.replace("them 1", "them 2")
FIRST_SHARE, SECOND_SHARE = ({"merged": 4, "compared": 3, "as_proposed": 1, "added": 0.2, "revised": 0, "pending": 0}, {"merged": 1, "compared": 0, "as_proposed": 0, "added": None, "revised": 0, "pending": 0})
ALL = FIRST_SHARE | {"merged": 5}
UNKNOWN = (None, None, None, "it was rebased")


class ReviewRecord(Fixture):
    def record(self, do):
        st = self.home.state()
        try: return do(st)
        finally: st.db.close()
    def pull(self, id, maker, row=None, status=run.DONE, reason="merged at the code host"):
        def keep(st):
            st.add_item(id, *JOB, "pull-request", {"title": id}, ()); st.set_item(id, status, reason); st.made_with(id, *maker)
            if row: st.merge_kept(id, *row)
        self.record(keep)
    def fill(self):
        for id, row in (("a1", (10, 10, 0)), ("a2", (10, 8, 2)), ("a3", (10, 5, 15)), ("a4", UNKNOWN)): self.pull(id, ONE, row)
        self.pull("b1", TWO, UNKNOWN)
        self.pull("c1", ONE, (10, 10, 0), run.REJECTED, "closed"); self.pull("c2", ONE, (10, 10, 0), run.DONE, run.TAKEN_OVER)   # rows neither would have: counted, they would change every number
    def command(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): self.assertEqual(nyx.main(list(args)), 0)
        return out.getvalue()
    def dashboard(self):
        said, lines = [], ["/dashboard"]
        def ask(prompt):
            if not lines: raise EOFError
            return lines.pop(0)
        session.run(self.home, ask, said.append, lambda app, job: [])
        return "\n".join(said)

    def test_each_engine_has_its_own_numbers_and_what_is_rejected_or_taken_over_counts_in_none(self):
        self.fill(); found = {one["engine"]: one["review"] for one in service.by_engine(self.home)[JOB]}
        self.assertEqual(found, {"plain": FIRST_SHARE, "other": SECOND_SHARE}); self.assertEqual(service.reviews(self.home), {JOB: ALL})
        self.assertEqual(service.reviews(self.home, "another"), {})
        self.assertEqual([service.review_words(found[name]) for name in ("plain", "other")], [FIRST, SECOND]); self.assertNotIn("0%", SECOND)
    def test_one_not_compared_yet_is_not_known_and_nothing_merged_says_nothing(self):
        self.pull("b1", TWO); self.assertEqual(service.reviews(self.home), {JOB: SECOND_SHARE | {"pending": 1}})
        self.assertEqual(service.review_words(service.reviews(self.home)[JOB]), "how much review changed is not known: of 1 merged, 1 not compared yet")
        self.assertEqual(service.review_words(service.review_share([], {})), "")
        self.pull("a1", ONE, (3, 3, 0)); self.pull("b2", TWO, (3, 3, 0)); self.record(lambda st: st.set_item("b1", run.REJECTED, "closed"))
        self.assertEqual(service.review_words(service.reviews(self.home)[JOB]), "2 of 2 merged went in as proposed; in the median 0% of the merged lines were added at review")
    def test_one_made_anew_after_changes_were_asked_for_is_counted_by_itself_and_for_no_engine(self):
        self.pull("a1", ONE, (10, 5, 5)); self.pull("a2", ONE, (10, 10, 0)); self.pull("a3", ONE)
        self.record(lambda st: (st.round_asked("a2", "1" * 40, "chief", "other words"), st.round_asked("a1", "1" * 40, "chief", "taken back later")))
        self.assertEqual(service.reviews(self.home)[JOB]["revised"], 0)   # asked for, and nothing made of it yet
        self.record(lambda st: (st.round_made("a2", "1" * 40, {"title": "a2", "commit": "2" * 40}), st.round_pushed("a2", "1" * 40)))
        share = {"merged": 3, "compared": 1, "as_proposed": 0, "added": 0.5, "revised": 1, "pending": 1}
        self.assertEqual(service.reviews(self.home), {JOB: share}); self.assertEqual([one["review"] for one in service.by_engine(self.home)[JOB]], [share])
        self.assertEqual(service.review_words(share), "0 of 1 merged went in as proposed; in the median 50% of the merged lines were added at review; beside them 1 revised after changes were asked for, 1 not compared yet")
        self.record(lambda st: (st.db.execute("update items set marks = 'T' where id = 'a2'"), st.db.execute("update rounds set revised = 0"), st.forget_items(9e12, (run.WAITING,))))   # its words are forgotten, and the numbers stay, also those of a round written before it was marked
        self.assertEqual(service.reviews(self.home), {JOB: share})
        self.record(lambda st: (st.set_item("a1", run.REJECTED, "closed"), st.set_item("a3", run.REJECTED, "closed")))
        self.assertEqual(service.review_words(service.reviews(self.home)[JOB]), "how much review changed is not known: of 1 merged, 1 revised after changes were asked for")
    def test_the_words_stand_in_the_report_the_status_the_dashboard_and_the_page(self):
        self.assertNotIn("review</small>", ui.crew(service.agents(self.home), [])); self.assertNotIn("merged", self.command("status") + self.dashboard())
        self.fill(); lines = service.report_lines(self.home)
        (job,), (one,), (two,) = ([line for line in lines if line.startswith(start)] for start in ("example · post: ", "  with plain (a): ", "  with other (b): "))
        self.assertTrue(job.endswith("; " + BOTH), job); self.assertTrue(one.endswith("; " + FIRST), one); self.assertTrue(two.endswith("; " + SECOND), two); self.assertNotIn("0%", two)
        for said in (self.command("status"), self.command("status", "example")): self.assertIn(f"\n  post: {BOTH}\n", said); self.assertNotIn("  notes: ", said)
        self.assertIn(f"\n      {BOTH}", self.dashboard())
        page = ui.crew(service.agents(self.home), []); self.assertEqual(page.count(f"<p><small>review</small> {BOTH}</p></a>"), 1); self.assertEqual(page.count("<small>review</small>"), 1)
    def test_an_application_that_is_not_usable_has_none(self):
        self.fill(); (self.app / ".nyx/app.toml").write_text("not settings"); self.commit("broken")
        self.assertEqual([one["review"] for one in service.status(self.home)["applications"].values()], [{}]); self.assertNotIn("merged", self.command("status"))
    def test_a_program_is_given_the_same_numbers_and_null_for_not_known(self):
        ask = lambda path: json.loads(json.dumps(api.named(api.answer(self.home, path, {})), default=str))
        reviewed = lambda: ({one["job"]: one["review"] for one in ask("/agents")}["post"], ask("/status")["applications"]["example"]["review"]["post"], ask("/report")["review"]["example · post"])
        self.pull("b1", TWO, UNKNOWN); self.assertEqual(reviewed(), (SECOND_SHARE,) * 3); self.assertIn('"added": null', json.dumps(ask("/status")))
        self.record(lambda st: st.db.execute("delete from items")); self.fill(); self.assertEqual(reviewed(), (ALL,) * 3)
        self.assertEqual({one["engine"]: one["review"] for one in ask("/report")["by_engine"]["example · post"]}, {"plain": FIRST_SHARE, "other": SECOND_SHARE})
        self.assertEqual({one["job"]: one["review"] for one in ask("/agents")}["notes"], {"merged": 0, "compared": 0, "as_proposed": 0, "added": None, "revised": 0, "pending": 0})
    def test_right_and_wrong_and_what_was_earned_are_the_same_without_it(self):
        self.fill(); self.pull("d1", ONE)
        self.record(lambda st: (st.add_item("e1", *JOB, "outbox", {"text": "x"}, ()), st.made_with("e1", *ONE), st.approve("e1", {"text": "x"}, "the-owner"), st.set_item("e1", run.DONE, "sent")))
        config = run.applications(self.home)["example"].config
        told = lambda: (service.records(self.home), self.record(lambda st: (run.earned(st, config, "post", ONE), run.turned_bad(st, *JOB))))
        kept = told(); self.assertEqual(kept[1][0], 1); self.assertEqual((kept[0][JOB]["right"], kept[0][JOB]["wrong"], kept[0][JOB]["refused"]), (7, 1, 1))
        self.record(lambda st: st.db.execute("delete from merges")); self.assertEqual(self.record(lambda st: st.merges()), {}); self.assertEqual(told(), kept)


if __name__ == "__main__":
    unittest.main()
