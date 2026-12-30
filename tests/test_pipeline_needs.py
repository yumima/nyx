# SPDX-License-Identifier: AGPL-3.0-only
"""The Pipeline's list begins with what needs the owner, by the rule the cards and the count go by, and never by an item's status."""
import html, pathlib, re, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import goal, service, ui
from test_one_application import Two


class PipelineNeeds(Two):
    def setUp(self):
        Two.setUp(self)
        st = self.home.state()
        st.add_item("change1", "another", "post", "pull-request", {"title": "A change to merge"}, []); st.set_item("change1", "held", "it waits for a merge", "https://code.example.com/pull/1"); st.db.close()
    def shown(self, view, only="another"): return ui.page(self.home, "t", view=view, only=only)
    def groups(self, body):
        """Each group of the list, in order: [(its heading, [(an item's id, its small line)])]."""
        parts = re.split(r"<h3>(.*?)</h3>", re.search(r"<main><nav>(.*?)</nav>", body, re.S)[1])
        return [(name, [(id, html.unescape(line)) for id, line in re.findall(r'<a [^>]*item=([^"&]+)">.*?<small>(.*?)</small></a>', held, re.S)]) for name, held in zip(parts[1::2], parts[2::2])]
    def agree(self):
        """The list, the cards and the service name the same items as the owner's, in one order; returns their ids."""
        body, cards = self.shown("pipeline"), self.shown("needs"); (name, listed), *rest = self.groups(body)
        found = service.needs(self.home, "another"); due = [one for one in found if one["need"]["yours"]]
        self.assertEqual(name, "Needs you" if due else "Nothing needs you"); self.assertEqual([id for id, _ in listed], [one["id"] for one in due])
        self.assertEqual(len(listed), cards.count('class="wanted"')); self.assertEqual([id for id, _ in listed], re.findall(r'item=([^"&]+)" aria-label="Details: ', cards))
        for (_, line), one in zip(listed, due): self.assertTrue(line.startswith(one["need"]["ask"] + " · another · "), line)
        for old in ("Held", "Waits for your yes", "Nothing waits for your yes", "Yours to post"): self.assertNotIn(old, [name, *(name for name, _ in rest)])
        return [one["id"] for one in due]

    def test_the_first_group_holds_what_the_cards_show_in_their_order(self):
        due = self.agree(); self.assertIn("change1", due); self.assertEqual(len(due), 2)
        self.assertIn('name="token" value="t"', self.shown("pipeline").split("<article>")[1])   # the first of them is opened, with its answers
        service.stop(self.home, "the-owner"); self.agree()
    def test_what_was_rejected_is_gone_from_both_also_when_it_is_said_twice(self):
        id = next(id for id in self.agree() if id != "change1")
        for _ in range(2): service.reject(self.home, id, "the-owner"); self.assertEqual(self.agree(), ["change1"])
    def test_they_agree_where_the_settings_cant_be_read(self):
        self.settings(lambda text: "not settings"); self.assertIn("change1", self.agree())
    def test_what_goes_on_by_itself_stands_after_it_and_is_not_the_owners(self):
        real, alone = service.answerable, {"change1"}
        def answerable(home, st, item, *rest): return real(home, st, item, *rest) | ({"yours": False, "ask": "Nothing to do <yet>."} if item["id"] in alone else {})
        with unittest.mock.patch.object(service, "answerable", answerable):
            due = self.agree(); self.assertNotIn("change1", due); self.assertEqual(len(due), 1)
            name, held = self.groups(self.shown("pipeline"))[1]; self.assertEqual((name, [id for id, _ in held]), ("Goes on by itself", ["change1"])); self.assertTrue(held[0][1].startswith("Nothing to do <yet>. · "))
            alone |= set(due); self.assertEqual(self.agree(), []); body = self.shown("pipeline")   # nothing is the owner's: both sides say so, though something goes on
            self.assertIn("Nothing needs you.</p>", body.split("<article>")[1]); self.assertEqual(self.groups(body)[1][0], "Goes on by itself")
    def test_nothing_needs_you_is_not_said_while_a_goal_or_another_application_does(self):
        for id in self.agree(): service.reject(self.home, id, "the-owner")
        st = self.home.state(); st.set_item("change1", "rejected", ""); st.db.close()
        self.assertEqual(self.agree(), []); self.assertIn("Nothing needs you.</p>", self.shown("pipeline"))
        with unittest.mock.patch.object(goal, "open_ones", lambda st, app=None: [("example", "asked1")]): self.assertIn("Nothing needs you.</p>", self.shown("pipeline"))   # another's goal is not this one's
        with unittest.mock.patch.object(goal, "open_ones", lambda st, app=None: [("another", "asked1")]), unittest.mock.patch.object(ui, "needing", lambda *a: ""): body = self.shown("pipeline")
        self.assertNotIn("Nothing needs you", body); self.assertEqual(self.groups(body)[0], ("Needs you", [])); self.assertEqual(body.count(">See what needs you</a>"), 2)
        body = ui.page(self.home, "t", view="pipeline", box=("another", "job/post")); self.assertNotIn("Nothing needs you", body)   # none is chosen, and example has one that waits
    def test_what_is_of_an_application_no_longer_listed_stays_under_its_own_heading(self):
        (self.home.config / "apps").write_text(f"{self.app}\n")
        for only in ("", "another"):
            body = self.shown("pipeline", only); gone = dict(self.groups(body))["Of applications no longer listed"]; self.assertIn("change1", [id for id, _ in gone]); self.assertNotIn("Nothing needs you", body)


if __name__ == "__main__":
    unittest.main()
