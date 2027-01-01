# SPDX-License-Identifier: AGPL-3.0-only
"""Who makes a change and who decides: each commit, the merge and the page name the engines from Nyx's own record, and a job's card and its box say whose word what is open waits for."""
import pathlib, re, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run, service, ui
import test_decide, test_revised_change

NAMED = "Co-Authored-By: hearth (qwen4) <hearth@localhost>"


class Names(unittest.TestCase):
    def test_an_engine_is_told_with_its_model_and_never_with_a_path_or_a_line_of_its_own(self):
        for given, said in ((("hearth", "qwen4:35b"), "hearth (qwen4:35b)"), (("claude", ""), "claude"), (("far", "org/model"), "far (org/model)"), (("near", "/srv/models/m.gguf"), "near (m.gguf)"), (("near", "~/models/m.gguf"), "near (m.gguf)"),
                            (("near", "C:\\models\\m.gguf"), "near (m.gguf)"), (("near", "m\nSigned-off-by: x <y>"), "near (m Signed-off-by: x y)")): self.assertEqual(run.called(*given), said)
    def test_a_commit_names_each_engine_once_and_no_other(self):
        self.assertEqual(run.signed([("hearth", "qwen4"), ("hearth", "qwen4"), ("Big One", "")]), NAMED + "\nCo-Authored-By: Big One <big-one@localhost>"); self.assertEqual((run.signed([]), run.signed([("", "")])), ("", ""))


class Commits(test_revised_change.Revised):
    def by(self, commit): return run.git(self.app, "log", "-1", "--format=%an|%(trailers:key=Co-Authored-By,valueonly)", commit).strip()
    def test_the_commit_of_a_change_and_of_its_revision_name_the_engine(self):
        item = self.earlier(); self.assertEqual(self.by(item["content"]["commit"]), "Nyx|coder <coder@localhost>")
        made = self.revised(item, test_revised_change.writes("more.txt")); self.assertEqual(self.by(made["commit"]), "Nyx|coder <coder@localhost>")
        self.assertEqual([one["with"] for one in service.commits(self.home)][:1], [""])   # the main branch has none of it yet


class Shown(test_decide.Decide):
    def by(self, id, *makers):
        def note(st):
            st.made_with(id, *makers[0])
            for engine, model in makers[1:]: st.asking_ended(st.asking_began("example", "fix", engine, model, f"task {id}"), 1.0); st.askings_for("example", "fix", f"task {id}", id)
        self.record(note)
    def test_the_merge_names_all_that_made_it_and_the_page_shows_them_over_the_change(self):
        item = self.change(); self.by("1", ("hearth", "qwen4"), ("claude", "")); found = service.item(self.home, "1"); self.assertEqual(found["makers"], ["hearth (qwen4)", "claude"])
        aside = ui.page(self.home, "t", chosen="1").split('<aside aria-label="The change"')[1]; self.assertIn("Made by <b>hearth (qwen4)</b>, revised by <b>claude</b> · fix", aside)
        self.assertEqual(self.merge(item)["result"], run.DONE); said = run.git(self.app, "log", "-1", "--format=%an|%(trailers:key=Co-Authored-By,valueonly,separator=%x2C)")
        self.assertEqual(said, "someone|hearth (qwen4) <hearth@localhost>,claude <claude@localhost>"); self.assertEqual(service.commits(self.home)[0]["with"], "hearth (qwen4), claude")
    def test_a_change_of_no_known_engine_says_so(self):
        self.change(); self.assertIn("Made by <b>an engine that is not known</b>", ui.page(self.home, "t", chosen="1")); self.assertEqual(run.signed([]), "")
    def box(self, job="plan"): return ui.page(self.home, "t", view="pipeline", box=("example", f"job/{job}"))
    def test_what_is_open_says_who_decides_it_and_gold_is_the_owners_alone(self):
        self.plan(); body = self.box(); self.assertIn('<span class="tag">1 with the chief</span>', body); self.assertNotIn("tag open", body); self.assertIn("The chief decides (wise)", body); self.assertIn("The chief decides this", body)
        self.wise.says = "unsure"; self.look(); body = self.box(); self.assertIn('<span class="tag open">1 needs you</span>', body); shown = body.split("<h3>Open now</h3>")[1].split("<h3>")[0]
        for words in ("You decide", "plan p1", "which colour you want", "<b>Approve</b>", "<b>Reject</b>", "/?item=p1"): self.assertIn(words, shown)
        self.assertIn('<h3>Open now</h3><p class="meta">Nothing.</p>', self.box("fix"))
    def cards(self):
        """The Agents page of the application, as its picture and its cards."""
        return ui.page(self.home, "t", view="agents", only="example").split("<h3>Agents</h3>")
    def test_both_cards_of_a_job_say_the_same_number_in_the_same_words(self):
        self.plan()
        for part in self.cards(): self.assertIn('<span class="tag">1 with the chief</span>', part); self.assertNotIn("tag open", part)
        self.wise.says = "unsure"; self.look(); picture, cards = self.cards(); self.assertNotIn(" open</span>", cards)
        for part in (picture, cards): self.assertIn('<span class="tag open">1 needs you</span>', part)
        def waits(part): return sorted(set(re.findall(r'<span class="tag(?: open)?">(\d+ (?:needs? you|with the chief|waiting|open))</span>', part)))   # the picture is drawn twice, for a wide window and a narrow one
        self.record(lambda st: (st.add_item("d1", "example", "plan", "item", {"title": "only shown"}, ("P",)), st.set_item("d1", run.DRAFT, "")))   # a draft is counted on neither
        service.stop(self.home, "the-owner"); self.assertEqual([waits(part) for part in self.cards()], [["1 needs you"]] * 2)
        body = self.box(); self.assertIn(", 1 needs you</dd>", body); self.assertIn("<small>needs you · item", body)   # its box says it of the record and of the plan
        for _ in range(2):   # the second no finds it closed
            service.reject(self.home, "p1", "the-owner"); self.assertEqual([waits(part) for part in self.cards()], [[], []])
    def test_a_plan_that_can_not_be_handed_back_is_the_owners_and_never_said_to_go_on(self):
        self.wise.says = "no"; item = self.made(); self.look(); self.assertFalse(self.need_as(item)["yours"])
        self.record(lambda st: st.instead_stands("p1", "asked", f"engine 'wise' runs outside this computer, and {run.NOT_GIVEN}")); found = self.need_as(item)
        self.assertTrue(found["yours"]); self.assertIn("plan can't be asked", found["note"]); self.assertNotIn("Nothing to do", found["ask"])
        self.record(lambda st: st.instead_stands("p1", "asked", "the engine rests")); self.assertFalse(self.need_as(item)["yours"])   # what passes by itself stays the chief's


for name in dir(test_revised_change.Revised):   # their set-up, without their tests
    if name.startswith("test_"): setattr(Commits, name, None)
for name in dir(test_decide.Decide):
    if name.startswith("test_"): setattr(Shown, name, None)


if __name__ == "__main__":
    unittest.main()
