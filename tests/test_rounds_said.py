# SPDX-License-Identifier: AGPL-3.0-only
"""What a reviewer asked for, what was revised and how many revisions are left is said wherever a pull request is shown; the report has the numbers alone."""
import contextlib, io, json, pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run, service, session, state, ui
import test_codehost

Fixture = type("Fixture", (test_codehost.Fixture,), {name: value for name, value in vars(test_codehost.CodeHost).items() if not name.startswith("test_") and name not in ("__dict__", "__weakref__")})   # its code host and its set-up, without its tests
WORDS = "chief:\nSay <script>why</script>\nand \x1b[31mwhen."
LINE = "Say <script>why</script> and [31mwhen."   # the same on one line, with nothing a terminal would act on


class RoundsSaid(Fixture):
    def setUp(self):
        super().setUp(); self.pull = self.proposal()["id"]; self.first = self.now()["content"]["commit"]
    def now(self): return service.item(self.home, self.pull)
    def record(self, do):
        st = self.home.state()
        try: do(st)
        finally: st.db.close()
    def ask(self, base, words=WORDS): self.record(lambda st: st.round_asked(self.pull, base, "chief", words))
    def push(self, base): self.record(lambda st: st.round_pushed(self.pull, base))
    def hand(self, base, why): self.record(lambda st: st.round_handed(self.pull, base, why))
    def counts(self):
        rounds = self.now()["rounds"]
        return len(rounds["asked"]), rounds["made"], rounds["left"], rounds["handed"]

    def test_the_counts_follow_each_round_and_the_fingerprint_stays_the_contents(self):
        self.assertNotIn("rounds", self.now()); self.assertEqual(service.rounds_told(self.now()), [])
        self.ask(self.first); self.assertEqual(self.counts(), (1, 0, 2, "")); found = self.now(); self.assertEqual(found["fingerprint"], state.digest(found["content"]))
        (waiting,) = [one for one in service.inbox(self.home) if one["id"] == self.pull]; self.assertEqual((waiting["rounds"], waiting["fingerprint"]), (found["rounds"], found["fingerprint"]))
        self.push(self.first); self.ask("b" * 40); self.assertEqual(self.counts(), (2, 1, 1, ""))
        self.hand("b" * 40, "a revision came to nothing"); self.assertEqual(self.counts(), (2, 1, 0, "a revision came to nothing"))
        self.assertEqual(service.rounds_told(self.now()), [f"chief asked for changes: {LINE} (revised)", f"chief asked for changes: {LINE}", "Revisions made: 1; left: 0.", "Handed back: a revision came to nothing."])
    def test_one_handed_back_that_nobody_asked_changes_of_says_why(self):
        self.hand(self.first, "its branch holds a commit Nyx did not make"); self.assertEqual(self.counts(), (0, 0, 0, "its branch holds a commit Nyx did not make"))
        self.assertIn("changes asked for 0 time(s), 0 revision(s) made, 0 left; handed back: its branch holds a commit Nyx did not make", "\n".join(service.report_lines(self.home)))
    def test_every_view_of_the_item_holds_the_words_and_the_page_escapes_them(self):
        self.ask(self.first); self.push(self.first); told = service.rounds_told(self.now()); out, card = io.StringIO(), []
        self.assertEqual(told, [f"chief asked for changes: {LINE} (revised)", "Revisions made: 1; left: 1."])
        with contextlib.redirect_stdout(out): nyx.show(self.home, self.now())
        session.card(self.home, self.now(), card.append)
        for line in told: self.assertIn(f"  {line}\n", out.getvalue()); self.assertIn(f"  {line}", card)
        page = ui.whole(self.home, "t", self.now()); self.assertIn("<h3>Changes asked for</h3>", page); self.assertIn("Say &lt;script&gt;why&lt;/script&gt; and [31mwhen.", page); self.assertNotIn("<script>", page)
        need = service.need(self.home, self.now(), run.applications(self.home)); self.assertIn(f"chief asked for changes: “{LINE}”. Revisions made: 1; left: 1.", need["note"]); self.assertIn(need["note"], service.answer_lines(need))
    def test_the_inbox_holds_the_beginning_of_long_words(self):
        self.ask(self.first, "chief:\n" + "x" * 500); note = service.need(self.home, self.now(), run.applications(self.home))["note"]; self.assertIn("“" + "x" * 200 + "”", note); self.assertIn("left: 2.", note)
    def test_the_report_has_the_numbers_and_never_the_words(self):
        self.assertEqual(service.report(self.home)["revisions"], []); self.ask(self.first); self.push(self.first); self.ask("b" * 40)
        self.assertEqual(service.report(self.home)["revisions"], [{"id": self.pull, "app": "example", "job": "fix", "asked": 2, "made": 1, "left": 1, "handed": ""}])
        lines = service.report_lines(self.home); self.assertIn(f"example · fix · {self.pull[:8]}: changes asked for 2 time(s), 1 revision(s) made, 1 left", lines)
        for said in ("\n".join(lines), json.dumps(service.report(self.home)["revisions"])): self.assertNotIn("script", said)
    def test_where_reviews_are_not_read_that_is_said_and_a_plain_remote_has_none(self):
        self.ask(self.first); self.grant('proposals = "open"\nreview_rule = "waived"\n')
        self.assertEqual(service.rounds_told(self.now()), ["Changes asked for there are not read: the review rule is waived for this application in host.toml."]); self.assertEqual(service.report(self.home)["revisions"], [])
        self.settings('connector = "github"\nsecret = "host_token"', 'connector = "git"'); self.assertEqual(service.rounds_told(self.now()), [])


if __name__ == "__main__":
    unittest.main()
