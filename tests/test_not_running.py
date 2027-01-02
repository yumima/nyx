# SPDX-License-Identifier: AGPL-3.0-only
"""Since when Nyx had not been running is said for a day at every interface, with why as far as it is known; what its owner ended is not."""
import json, pathlib, signal, sqlite3, sys, time, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, desktop, ops, service, session, ui
import test_again, test_background, test_ops


class NotRunning(test_ops.Fixture):
    command = test_again.Again.command
    def setUp(self): super().setUp(); self.home.state().db.close()
    def at(self, ahead): return unittest.mock.patch.object(time, "time", lambda now=time.time() + ahead: now)
    def loop(self, ahead=0, ends=KeyboardInterrupt):
        """The loop runs one round and ends so."""
        def sleep(seconds): raise ends
        with self.at(ahead), self.assertRaises(ends): ops.loop(self.home, lambda line: None, start=lambda *given: types.SimpleNamespace(poll=lambda: 0, wait=lambda timeout: 0), sleep=sleep)
    def killed(self, ahead):
        """It ran then, and was killed with no word of its end."""
        st = self.home.state(); st.say("alive", json.dumps(time.time() + ahead)); st.db.close()
    def said(self, about):
        st = self.home.state()
        try: return st.said_of(about)
        finally: st.db.close()
    def words(self, ahead=0):
        st = self.home.state()
        try:
            with self.at(ahead): one = service.not_running(st)
            return one and service.not_running_words(one)
        finally: st.db.close()

    def test_killed_it_says_from_when_to_when_and_that_why_is_not_known_everywhere(self):
        self.killed(-7200); self.loop(); at = lambda ago: time.strftime("%b %d %H:%M", time.localtime(json.loads(self.said("away"))[ago])); words = self.words()
        self.assertEqual(words, f"Nyx was not running from {at(0)} to {at(1)}: why it ended is not known"); self.assertAlmostEqual(json.loads(self.said("away"))[1] - json.loads(self.said("away"))[0], 7200, delta=60)
        self.assertIn(words, self.command("status")[1]); self.assertIn(f'<span class="stopped">{words}</span>', ui.brand(service.status(self.home), [])); lines = []
        session.overview(self.home, lines.append); self.assertIn("  " + words, lines); lines.clear(); session.Session(self.home, lambda *_: "", lines.append, None).plain(["status"], ""); self.assertIn("  " + words, lines)
        told = api.answer(self.home, "/status", {}); told = told.get("status", told); self.assertEqual(told["not_running"]["why"], ""); self.assertGreater(told["not_running"]["until"], told["not_running"]["since"])
    def test_told_to_end_from_outside_it_says_so(self):
        self.killed(-7200)
        with self.at(-7100): ops.ended(self.home, "it was told to end from outside")
        self.loop(); self.assertRegex(self.words(), "^Nyx was not running from .*: it was told to end from outside$")
    def test_ended_by_a_signal_or_an_error_why_is_not_known(self):
        self.loop(-7200, SystemExit); self.assertEqual(json.loads(self.said("loop ended"))[1], ""); self.loop(); self.assertIn("why it ended is not known", self.words())
    def test_after_ctrl_c_there_are_no_words_and_earlier_ones_go(self):
        self.killed(-9000); self.loop(-7200); self.assertIsNotNone(self.words()); self.loop(); self.assertIsNone(self.words()); self.assertIsNone(self.said("away"))
    def test_an_end_from_before_it_last_ran_does_not_count(self):
        with self.at(-9000): ops.ended(self.home, "owner")
        self.killed(-7200); self.loop(); self.assertIn("why it ended is not known", self.words())
    def test_a_first_start_and_a_short_gap_say_nothing(self):
        self.loop(); self.assertIsNone(self.words()); self.killed(-170); self.loop(); self.assertIsNone(self.words())
    def test_a_clock_that_was_ahead_gives_not_known_for_how_long_and_never_no_words(self):
        self.killed(7200); self.loop(); self.assertRegex(self.words(), "^Nyx was not running before .*, for how long is not known: why it ended is not known$"); self.assertIsNone(service.status(self.home)["not_running"]["since"]); self.assertIn(self.words(), self.command("status")[1])
        self.killed(7200)   # and set back by a little, which happens at any time, it is no gap
        self.loop(); st = self.home.state(); st.unsay("away"); st.unsay("loop ended"); st.db.close(); self.killed(1); self.loop(); self.assertIsNone(self.words()); self.killed(170); self.loop(); self.assertIsNone(self.words()); self.killed(7200)
        with self.at(7300): ops.ended(self.home, "owner")
        self.loop(); self.assertIsNone(self.words())
    def test_a_computer_that_slept_while_the_loop_lived_on_says_so_and_ordinary_minutes_do_not(self):
        now = [time.time()]; slept = iter((60, 7200, 60))
        def sleep(seconds):
            if (more := next(slept, None)) is None: raise KeyboardInterrupt
            now[0] += more
        with unittest.mock.patch.object(time, "time", lambda: now[0]), self.assertRaises(KeyboardInterrupt): ops.loop(self.home, lambda line: None, start=lambda *given: types.SimpleNamespace(poll=lambda: 0, wait=lambda timeout: 0), sleep=sleep)
        since, until, why = json.loads(self.said("slept")); self.assertEqual((round(until - since), why), (7200, ops.SLEPT)); self.assertIsNone(self.said("away"))
    def test_sleep_is_told_under_the_details_and_never_in_the_place_of_an_end(self):
        self.killed(-9000); self.loop(-7200); st = self.home.state(); st.say("alive", json.dumps(time.time() - 3600)); st.db.close(); ops.alive(self.home); now, lines = service.status(self.home), []
        self.assertEqual(now["not_running"]["why"], ""); slept = service.not_running_words(now["slept"]); self.assertIn(ops.SLEPT, slept)
        for view, there in (("", False), ("needs", False), ("system", True)): page = ui.page(self.home, "token", view=view); self.assertEqual(slept in page, there, view); self.assertIn(self.words(), page)
        said = self.command("status")[1]; self.assertIn(slept, said); self.assertIn(self.words(), said); session.overview(self.home, lines.append); self.assertNotIn(ops.SLEPT, "\n".join(lines)); self.assertEqual(service.status(self.home)["slept"], api.answer(self.home, "/status", {}).get("status", api.answer(self.home, "/status", {}))["slept"])
    def test_what_the_loop_does_not_know_takes_no_place_of_what_its_window_said_before(self):
        ops.alive(self.home); ops.ended(self.home, "owner"); ops.ended(self.home, ""); self.assertEqual(json.loads(self.said("loop ended"))[1], "owner"); time.sleep(0.01); ops.alive(self.home); ops.ended(self.home, ""); self.assertEqual(json.loads(self.said("loop ended"))[1], "")
    def test_the_word_on_one_loop_is_not_of_another_that_ended_after_it(self):
        self.killed(-7250)
        with self.at(-7200): ops.ended(self.home, "owner", [1, 2])
        with self.at(-7190): ops.ended(self.home, "")
        self.loop(); self.assertIn("why it ended is not known", self.words())
    def test_a_program_of_one_loop_is_not_ended_by_the_owner_of_another(self):
        import os, run
        st = self.home.state(); self.addCleanup(st.db.close)
        for whose, by in (([os.getpid()], "owner"), ([run.STARTED_BY], "owner"), ([1, 2], "signal"), ([], "signal")):
            with self.subTest(whose): since = time.time(); ops.ended(self.home, "owner", whose); self.assertEqual(run.told_to_end(st, SystemExit(143), since), by)
    def test_the_words_are_gone_after_a_day(self):
        self.killed(-7200); self.loop(); self.assertIsNotNone(self.words(23 * 3600)); self.assertIsNone(self.words(24 * 3600 + 60))
    def test_a_record_that_cant_be_read_ends_no_loop_and_none_is_made(self):
        for about in ("alive", "loop ended", "away"):
            self.killed(-7200); st = self.home.state(); st.say(about, "{not"); st.db.close(); self.loop()
            st = self.home.state(); st.say("away", "[1]"); st.db.close(); self.assertIsNone(self.words())
        with unittest.mock.patch.object(type(self.home), "state", side_effect=sqlite3.DatabaseError("file is not a database")): ops.alive(self.home); ops.came_back(self.home); ops.ended(self.home, "")
        (self.home.data / "state.db").unlink(); ops.alive(self.home); ops.came_back(self.home); ops.ended(self.home, "owner"); self.assertFalse((self.home.data / "state.db").exists())
    def window(self, show):
        cycles = unittest.mock.Mock(pid=4); cycles.wait.side_effect = lambda *given, **named: time.sleep(0.05) or 0
        with unittest.mock.patch.object(desktop, "tied", lambda *given, **named: cycles): return desktop.run(self.home, show=show)
    def test_a_window_its_owner_closed_one_told_to_end_and_one_that_failed(self):
        self.window(lambda url, folder, shown: None); self.assertEqual(json.loads(self.said("loop ended"))[1], "owner")
        def told(url, folder, shown): shown.opened(lambda: None); signal.raise_signal(signal.SIGTERM)
        self.window(told); self.assertEqual(json.loads(self.said("loop ended"))[1], "it was told to end from outside"); ops.came_back(self.home); st = self.home.state(); st.unsay("loop ended"); st.db.close()
        def fails(url, folder, shown): raise RuntimeError
        with self.assertRaises(RuntimeError): self.window(fails)
        self.assertIsNone(self.said("loop ended")); self.assertEqual(desktop.run(self.home, loop=False, show=lambda url, folder, shown: None), 0); self.assertIsNone(self.said("loop ended"))   # without a loop of its own it knows of none


class SwitchedOff(test_background.Background):
    def test_switched_off_it_was_its_owner_who_ended_it(self):
        import run
        self.home = run.Home(self.top / "config", self.top / "data"); self.home.state().db.close(); self.on(); said = lambda: (st := self.home.state()).said_of("loop ended")
        self.assertIsNone(said()); self.off(); self.assertEqual(json.loads(said())[1], "owner")
    def test_one_that_did_not_run_when_it_was_switched_off_is_no_word_on_the_loop_that_ended_before(self):
        import run
        self.home = run.Home(self.top / "config", self.top / "data"); self.home.state().db.close(); self.on(); ops.ended(self.home, ""); self.up = False; self.off(); st = self.home.state(); self.addCleanup(st.db.close); self.assertEqual(json.loads(st.said_of("loop ended"))[1], "")


for name in [name for name in vars(test_background.Background) if name.startswith("test_")]: setattr(SwitchedOff, name, None)   # those run in their own file


if __name__ == "__main__":
    unittest.main()
