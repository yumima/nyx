# SPDX-License-Identifier: AGPL-3.0-only
"""Posts and replies that wait are selected and answered together, and each meets every check it meets alone: nothing is approved that was not shown in full, and what was not done is named."""
import html, pathlib, re, sys, threading, time, unittest, unittest.mock, urllib.parse
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import campaign, run, service, state, ui
import test_page_reads_once
from browser import Browser

Fixture = type("Fixture", (test_page_reads_once.Kept,), {name: value for name, value in vars(test_page_reads_once.Now).items() if not name.startswith("test_")})


class Many(Fixture):
    def setUp(self):
        Fixture.setUp(self); self.change("max_a_day = 2", "max_a_day = 20")
        for n in (1, 2, 3): self.post(f"p{n}", f"words of post {n}")
    def post(self, id, text, app="example", **more):
        def keep(st): st.add_item(id, app, "post", "outbox", {"text": text, **more}, ()); st.set_item(id, run.WAITING, "")
        self.record(keep)
    def drawn(self, only="example"): return self.ask("GET", f"/?view=needs&only={only}")[0]
    def ticks(self, body=None): return dict(re.findall(r'name="(tick\.[^"]+)" value="([^"]+)"', body or self.drawn()))
    def press(self, what, ticks, token=None):
        """The press and the page it leads to."""
        key = re.search(r'name="token" value="([^"]+)"', self.drawn())[1] if token is None else token
        conn = Browser(self.server, timeout=30); conn.request("POST", f"/{what}-ticked", urllib.parse.urlencode({"token": key, **ticks}), {"Content-Type": "application/x-www-form-urlencoded"})
        answer = conn.getresponse(); answer.read(); where = answer.getheader("Location"); conn.close(); self.code = answer.status
        return html.unescape(self.ask("GET", where)[0]).split('<div class="came')[1].split("</div>")[0] if where else ""
    def stands(self, *ids): return [service.item(self.home, id)["status"] for id in ids]
    def some(self, *ids): found = self.ticks(); return {f"tick.{id}": found[f"tick.{id}"] for id in ids}
    def words(self): return sorted(one["content"]["text"].splitlines()[0] for one in self.sent())

    def test_each_post_has_a_tick_of_its_own_that_nobody_set_and_nothing_else_has(self):
        body = self.drawn(); self.assertEqual({service.item(self.home, name[5:])["kind"] for name in self.ticks(body)}, {"outbox"}); self.assertEqual(len(self.ticks(body)), 5); self.assertEqual([one for one in re.findall(r"<input[^>]*>", body) if " checked" in one], [])   # no plan, no change
        self.assertIn('data-says="Approve selected"', body); self.assertNotIn("tick.another-post-0", body); self.assertIn("tick.another-post-0", self.drawn(""))
        for name in [name for name in self.ticks(body) if name != "tick.p3"]: service.reject(self.home, name[5:], "the-owner")
        self.assertEqual(self.ticks(), {}); self.assertNotIn('id="many"', self.drawn())   # one that waits alone is answered with its own buttons
    def test_what_is_ticked_goes_out_and_the_rest_waits(self):
        said = self.press("approve", self.some("p1", "p3")); self.assertIn("2 of 2 approved.", said); self.assertIn("item=p1", said); self.assertEqual(self.words(), ["words of post 1", "words of post 3"]); self.assertEqual(self.stands("p1", "p2", "p3"), [run.DONE, run.WAITING, run.DONE])
        self.assertIn("1 of 1 rejected.", self.press("reject", self.some("p2"))); self.assertEqual(self.stands("p2"), [run.REJECTED]); self.assertEqual(len(self.sent()), 2)
    def test_one_press_answers_twenty_eight(self):
        for n in range(4, 27): self.post(f"q{n:02}", f"words of post {n}")
        ticks = self.ticks(); self.assertEqual(len(ticks), 28); self.press("approve", ticks)
        (many,) = self.server.beside.many.values(); self.assertTrue(many.over.wait(60)); self.assertEqual([one for one in many.told if one["tone"] == "bad"], []); self.assertEqual(sorted(one["tone"] for one in many.told), ["good"] * 20 + ["soon"] * 8); self.assertEqual(len(self.sent()), 20)   # as many as a day may hold: the yes to the others is kept
    def test_what_was_not_shown_in_full_is_not_approved(self):
        seen = self.ticks()
        for name, key in (("no key", "x"), ("its fingerprint", service.item(self.home, "p1")["fingerprint"]), ("another's key", seen["tick.p2"]), ("the key of an earlier start", ui.selectable(self.home, "earlier", service.item(self.home, "p1"), run.applications(self.home))[0])):
            with self.subTest(name): self.assertIn("Left out.", self.press("approve", {"tick.p1": key}))
        self.assertIn("Left out.", self.press("approve", {"tick.example-plan-0": seen["tick.p1"]})); self.assertIn("An unknown item", self.press("approve", {"tick.": "x"}))
        self.assertEqual(self.sent(), []); self.assertEqual(self.stands("p1", "example-plan-0"), [run.WAITING] * 2)
    def test_one_that_changed_or_was_answered_elsewhere_is_named_and_the_others_go_on(self):
        ticks = self.some("p1", "p2", "p3"); self.record(lambda st: st.db.execute("update items set content = ? where id = 'p1'", ('{"text": "other words"}',))); service.reject(self.home, "p2", "the-owner")
        for what, done in (("approve", run.DONE), ("reject", run.WAITING)):
            said = self.press(what, ticks); self.assertIn("2 not: named first", said) if what == "approve" else self.assertIn("3 not", said)
            self.assertIn("It is not as it was shown", said); self.assertIn("it is rejected", said); self.assertEqual(self.stands("p1", "p2", "p3"), [run.WAITING, run.REJECTED, run.DONE])
        self.assertEqual(self.words(), ["words of post 3"]); self.assertLess(said.index("item=p1"), said.index("item=p2"))
    def test_another_line_under_the_words_or_another_account_is_another_thing(self):
        ticks = self.some("p1"); self.change("Drafted with AI", "Made with AI"); self.assertIn("It is not as it was shown", self.press("approve", ticks)); self.assertEqual(self.sent(), [])
    def test_one_that_has_a_time_waits_for_it_and_another_time_is_another_thing(self):
        now = time.time()
        with unittest.mock.patch.object(campaign, "due", return_value=now + 86400): ticks = self.some("p1", "p2")
        with unittest.mock.patch.object(campaign, "due", return_value=now + 3 * 86400): self.assertIn("It is not as it was shown", self.press("approve", ticks)); self.assertEqual(self.stands("p1", "p2"), [run.WAITING] * 2)
        self.server.beside.many.clear()
        with unittest.mock.patch.object(campaign, "due", return_value=now + 86400): self.assertIn("2 of 2 approved, 2 of them not over yet", self.press("approve", ticks))
        self.assertEqual(self.stands("p1", "p2"), [run.HELD] * 2); self.assertEqual(self.sent(), [])
    def test_the_limit_of_a_day_holds_back_what_is_over_it_and_says_so(self):
        self.change("max_a_day = 20", "max_a_day = 2"); said = self.press("approve", self.some("p1", "p2", "p3"))
        self.assertEqual(len(self.sent()), 2); self.assertEqual(sorted(self.stands("p1", "p2", "p3")), [run.DONE, run.DONE, run.HELD]); self.assertIn("1 of them not over yet", said); self.assertIn("2 of 2 were sent today", said)
    def test_what_changes_between_the_look_and_the_yes_is_held_against_the_key_under_the_lock(self):
        """The line under the words, or the time, becomes another after the key was compared: neither answer is given to what was not shown."""
        now = time.time()
        for answer in ("approve", "reject"):
            real = getattr(service, answer)
            def late(*given, **more):
                with unittest.mock.patch.object(campaign, "due", return_value=now + 86400): return real(*given, **more)
            with self.subTest(answer, what="time"), unittest.mock.patch.object(service, answer, late): said = self.press(answer, self.some("p1")); self.assertIn("It is not as you were shown it", said.replace("it is not", "It is not")); self.assertIn("0 of 1", said)
            def other(*given, **more): self.change(*(("Drafted with AI", "Made with AI") if answer == "approve" else ("Made with AI", "Drafted with AI"))); return real(*given, **more)
            with self.subTest(answer, what="line"), unittest.mock.patch.object(service, answer, other): self.assertIn("0 of 1", self.press(answer, self.some("p1")))
        self.assertEqual((self.sent(), self.stands("p1")), ([], [run.WAITING]))
    def test_only_what_was_told_so_is_counted_and_what_was_not_reached_is_named(self):
        ticks = [(name[5:], key) for name, key in self.some("p1", "p2", "p3").items()]; many = ui.Many("approve", ticks); real = many.one
        def one(*given):
            if given[3] == "p2": raise SystemExit
            return real(*given)
        token = re.search(r'name="token" value="([^"]+)"', self.drawn())[1]
        with unittest.mock.patch.object(many, "one", one), self.assertRaises(SystemExit): many.answer(self.home, token, "the-owner")
        said = ui.outcomes(many); self.assertIn("1 of 3 approved. 2 not: named first.", said); self.assertIn("words of post 2", said); self.assertIn("words of post 3", said); self.assertEqual(said.count("Not reached."), 2)
        no = ui.Many("reject", [("p3", self.ticks()["tick.p3"])])
        with unittest.mock.patch.object(service, "reject", return_value={"result": run.DONE, "reason": "it went out before"}): no.answer(self.home, token, "the-owner")
        self.assertIn("0 of 1 rejected", ui.outcomes(no))   # a no that came too late rejected nothing
    def test_once_nyx_is_ending_no_other_is_begun(self):
        real, ticks, begun, go = service.approve, self.some("p1", "p2", "p3"), threading.Event(), threading.Event()
        def slow(*given, **more): begun.set(); go.wait(20); return real(*given, **more)
        with unittest.mock.patch.object(service, "approve", slow):
            pressed = threading.Thread(target=self.press, args=("approve", ticks)); pressed.start(); self.assertTrue(begun.wait(20))
            ends = threading.Thread(target=self.server.beside.end); ends.start(); self.assertTrue(self.server.beside.ending.wait(20)); go.set(); ends.join(); pressed.join()
        self.assertEqual(self.words(), ["words of post 1"]); self.assertEqual(self.stands("p2", "p3"), [run.WAITING] * 2); (many,) = self.server.beside.many.values(); self.assertIn("Nyx was ending", ui.outcomes(many)); self.assertIn("1 of 3 approved", ui.outcomes(many))
    def test_who_may_not_say_yes_to_one_may_not_to_many(self):
        ticks = self.some("p1", "p2")
        with unittest.mock.patch.object(service, "owner", lambda home: "somebody"): said = self.press("approve", ticks)
        self.assertEqual(self.sent(), []); self.assertIn("0 of 2 approved", said); self.assertEqual(self.stands("p1", "p2"), [run.WAITING] * 2)
    def test_a_stop_in_the_middle_holds_what_comes_after_it(self):
        real, ticks = service.approve, self.some("p1", "p2", "p3")
        def approve(home, id, *given, **more):
            result = real(home, id, *given, **more)
            if id == "p1": service.stop(home, "the-owner")
            return result
        with unittest.mock.patch.object(service, "approve", approve): self.press("approve", ticks)
        self.assertEqual(self.words(), ["words of post 1"]); self.assertNotIn(run.DONE, self.stands("p2", "p3"))
    def test_cut_short_in_the_middle_each_is_answered_or_waits_and_none_is_sent_twice(self):
        ticks, real = list(self.some("p1", "p2", "p3").items()), service.approve; token = re.search(r'name="token" value="([^"]+)"', self.drawn())[1]; ticks = [(name[5:], key) for name, key in ticks]
        def approve(home, id, *given, **more):
            if id == "p2": raise SystemExit   # the program ends here
            return real(home, id, *given, **more)
        with unittest.mock.patch.object(service, "approve", approve), self.assertRaises(SystemExit): ui.Many("approve", ticks).answer(self.home, token, "the-owner")
        self.assertEqual(self.stands("p1", "p2", "p3"), [run.DONE, run.WAITING, run.WAITING])
        again = ui.Many("approve", ticks); again.answer(self.home, token, "the-owner"); self.assertEqual([one["tone"] for one in again.told], ["bad", "good", "good"]); self.assertEqual(self.words(), [f"words of post {n}" for n in (1, 2, 3)])
        self.assertIn("no longer kept", self.ask("GET", "/?view=needs&many=of-an-earlier-start")[0])
    def test_one_that_goes_wrong_is_named_and_the_others_go_on(self):
        real = service.approve; ticks = self.some("p1", "p2", "p3")
        def approve(home, id, *given, **more):
            if id == "p1": raise state.Busy
            if id == "p2": raise OSError("x")
            return real(home, id, *given, **more)
        with unittest.mock.patch.object(service, "approve", approve): said = self.press("approve", ticks)
        self.assertIn("The record is in use", said); self.assertIn("It is not known what came of it", said); self.assertEqual(self.words(), ["words of post 3"])
    def test_the_same_press_twice_is_one_press(self):
        ticks = self.some("p1", "p2"); first = self.press("approve", ticks); self.assertEqual(self.press("approve", ticks), first); self.assertEqual(len(self.sent()), 2)
    def test_the_same_boxes_are_answered_again_where_not_all_of_it_was_done(self):
        ticks = self.some("p1", "p2")
        with unittest.mock.patch.object(service, "approve", side_effect=state.Busy): self.assertIn("The record is in use", self.press("approve", ticks))
        self.assertIn("2 of 2 approved", self.press("approve", ticks)); self.assertEqual(len(self.sent()), 2)
        ticks = self.some("p3"); self.press("reject", ticks); self.record(lambda st: st.set_item("p3", run.WAITING, "")); self.press("reject", ticks); self.assertEqual(self.stands("p3"), [run.REJECTED])   # it waited again
    def test_without_the_pages_key_or_a_tick_nothing_is_done(self):
        for token in ("", "guess"): self.press("approve", self.some("p1"), token); self.assertEqual(self.code, 403)
        self.assertEqual(self.server.beside.many, {}); self.assertIn("Nothing was selected", self.press("approve", {})); self.assertEqual((self.sent(), self.stands("p1")), ([], [run.WAITING]))
    def test_a_no_to_other_words_than_those_shown_is_refused(self):
        self.assertEqual(service.reject(self.home, "p1", "the-owner", shown=["x"])["result"], run.REFUSED); self.assertEqual(self.stands("p1"), [run.WAITING])


if __name__ == "__main__":
    unittest.main()
