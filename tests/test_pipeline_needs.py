# SPDX-License-Identifier: AGPL-3.0-only
"""The Pipeline's list begins with what needs the owner: the same items as the cards of Needs you, in the same order, each with what is asked."""
import html, pathlib, re, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import service, ui
import test_one_application

Fixture = type("Fixture", (test_one_application.Fixture,), {name: value for name, value in vars(test_one_application.Two).items() if not name.startswith("test_")})
NEEDS, ALONE, NOTHING, GONE = "Needs you", "Goes on by itself", "Nothing needs you", "Of applications no longer listed"
SAID = '<p class="meta">Nothing needs you.</p>'


class PipelineNeeds(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        st = self.home.state()   # a change that waits for its merge
        st.add_item("pull1", "another", "post", "pull-request", {"title": "A change"}, []); st.set_item("pull1", "held", "opened", "https://code.example.com/pull/1"); st.db.close()
    def seen(self, view, only="another"): return ui.page(self.home, "t", view=view, only=only)
    def groups(self, only="another"):
        """The list of the Pipeline: [(heading, [(id, small line)])]."""
        left = self.seen("pipeline", only).partition("<nav>")[2].partition("</nav>")[0]
        return [(html.unescape(part.partition("</h3>")[0]), [(id, html.unescape(small)) for id, small in re.findall(r'<a [^>]*item=([^"&]+)">.*?<small>(.*?)</small>', part, re.S)]) for part in left.split("<h3>")[1:]]
    def agree(self):
        """The first group is what the cards show; returns its ids."""
        needs = service.needs(self.home, "another"); yours = [one for one in needs if one["need"]["yours"]]; others = [one for one in needs if not one["need"]["yours"]]
        groups = self.groups(); ids = [one["id"] for one in yours]; cards = self.seen("needs")
        self.assertEqual(groups[0][0], NEEDS if yours else NOTHING); self.assertEqual([id for id, _ in groups[0][1]], ids)
        self.assertEqual(cards.count('class="wanted"'), len(ids))
        self.assertEqual([re.search(r'item=([^"&]+)" aria-label="Details', card)[1] for card in cards.split('class="wanted"')[1:]], ids)
        self.assertEqual([id for id, _ in dict(groups).get(ALONE, [])], [one["id"] for one in others])
        for one, (_, small) in zip(yours + others, groups[0][1] + dict(groups).get(ALONE, [])): self.assertTrue(small.startswith(one["need"]["ask"] + " · another"), small)
        for old in ("Held", "Waits for your yes"): self.assertNotIn(old, dict(groups))
        return ids
    def turned(self, *ids):
        """`service.answerable`, by which these items go on by themselves."""
        real = service.answerable
        def told(home, st, item, apps, known): return real(home, st, item, apps, known) | ({"yours": False} if item["id"] in ids else {})
        return unittest.mock.patch.object(service, "answerable", told)

    def test_the_first_group_is_what_the_cards_show_and_a_change_to_merge_is_in_it(self):
        ids = self.agree(); self.assertIn("pull1", ids); self.assertEqual(len(ids), 2)
        self.assertIn("Review this change and merge it at code.example.com.", dict(self.groups()[0][1])["pull1"])
    def test_what_goes_on_by_itself_stands_after_it_and_is_not_counted(self):
        with self.turned("pull1"):
            ids = self.agree(); self.assertEqual(len(ids), 1); self.assertNotIn("pull1", ids)
            self.assertEqual([name for name, _ in self.groups()][:2], [NEEDS, ALONE]); self.assertNotIn(SAID, self.seen("pipeline"))
    def test_when_nothing_needs_the_owner_both_sides_say_so_and_what_is_open_keeps_its_forms(self):
        with self.turned(*self.agree()):
            self.assertEqual(self.agree(), []); body = self.seen("pipeline"); right = body.partition("<article>")[2]
            self.assertIn(SAID, right); self.assertIn('action="/reject"', right); self.assertIn('name="token" value="t"', right)
        st = self.home.state()
        for id in self.agree(): st.set_item(id, "rejected", "")
        st.db.close()
        self.assertEqual(self.agree(), []); self.assertIn(SAID, self.seen("pipeline").partition("<article>")[2])
    def test_under_a_stop_the_two_agree(self):
        service.stop(self.home, "the-owner"); self.assertIn("pull1", self.agree())
    def test_one_that_got_a_no_is_gone_from_both_also_when_it_is_said_twice(self):
        id = next(one for one in self.agree() if one != "pull1")
        for _ in range(2): service.reject(self.home, id, "the-owner"); self.assertEqual(self.agree(), ["pull1"])
    def test_with_settings_that_cant_be_read_the_two_agree(self):
        self.settings(lambda text: "not settings"); self.assertEqual(len(self.agree()), 2)
    def test_what_waits_for_one_no_longer_listed_stays_under_its_own_heading(self):
        ids = self.agree(); service.reject(self.home, service.inbox(self.home, "example")[0]["id"], "the-owner")
        (self.home.config / "apps").write_text(f"{self.app}\n")
        for only in ("another", ""):
            groups = dict(self.groups(only)); self.assertCountEqual([id for id, _ in groups[GONE]][:len(ids)], ids)   # before its drafts and what it made lately
            self.assertNotIn(NOTHING, groups); self.assertNotIn(SAID, self.seen("pipeline", only)); self.assertIn("What needs you is of an application no longer listed.", self.seen("pipeline", only))


if __name__ == "__main__":
    unittest.main()
