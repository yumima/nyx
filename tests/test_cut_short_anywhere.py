# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx killed at each write while it carries out one approved post: it is sent at most once, and the next cycles, a person's no and the ledger come to say what is so."""
import contextlib, os, pathlib, shutil, signal, sys, time, traceback, unittest, unittest.mock, warnings
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, ledger, run, service, state
from test_may_have_been_sent import Fixture

PLACE, WRITES = "https://post.example.com/new", ("insert", "update", "delete", "begin", "commit")


class Watched:
    """A connection that tells before each write; everything else is passed on."""
    def __init__(self, db, point): self.db, self.point = db, point
    def __getattr__(self, name): return getattr(self.db, name)
    def execute(self, words, *given):
        if words.strip().lower().startswith(WRITES): self.point()
        return self.db.execute(words, *given)


def watched(n, acts):
    """In the child alone: from here on this program is killed at its n-th point: each write to the record and to the ledger, and before and after each of `acts`, (a module, the name of what acts outside in it)."""
    left = [n]
    def point():
        left[0] -= 1
        if left[0] == 0: os.kill(os.getpid(), signal.SIGKILL)
    opened, append = state.State.__init__, ledger.append
    def init(self, path): opened(self, path); self.db = Watched(self.db, point)
    def added(*given): point(); return append(*given)
    def watching(act):
        def acted(*given, **named):
            point(); result = act(*given, **named); point()
            return result
        return acted
    state.State.__init__, ledger.append = init, added
    for module, name in acts: setattr(module, name, watching(getattr(module, name)))


def killed_at(n, do, acts=((connectors, "act"),)):
    """Do it in a program of its own that is killed at its n-th point: True when it was, False when it ended before that."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)   # the fixture's page has a thread, and the child uses none of it
        child = os.fork()
    if child == 0:
        code = 1
        try:
            watched(n, acts); do(); code = 0
        except BaseException:
            traceback.print_exc(); sys.stderr.flush()
        finally:
            os._exit(code)
    _, ended = os.waitpid(child, 0)
    if os.WIFSIGNALED(ended) and os.WTERMSIG(ended) == signal.SIGKILL: return True
    if os.WIFEXITED(ended) and os.WEXITSTATUS(ended) == 0: return False
    raise AssertionError(f"what was to be killed at point {n} ended otherwise: {ended}")


@unittest.skipUnless(hasattr(os, "fork"), "needs os.fork: a program is killed in the middle of its work")
class CutShortAnywhere(Fixture):
    def setUp(self):
        Fixture.setUp(self); self.item = self.waiting(); self.id = self.item["id"]
        self.kept = self.root / "kept"; shutil.copytree(self.home.data, self.kept)
    def put_back(self): shutil.rmtree(self.home.data); shutil.copytree(self.kept, self.home.data)
    def at_each(self, check):
        """Kill the yes at its first point, its second and so on, and check what is so after each, every time from the same record."""
        n = 1
        while killed_at(n, lambda: self.yes(self.item)):
            with self.subTest(point=n): check()
            self.put_back(); n += 1
        self.put_back(); self.assertGreater(n, 5)
    def later(self, *seconds):
        for ahead in seconds:
            with unittest.mock.patch.object(time, "time", lambda now=time.time() + ahead: now): run.cycle(self.home, {"plain": lambda *given: []}, due_only=True)
    def settings(self, old, new):
        path = self.app / ".nyx/app.toml"; text = path.read_text(); self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1)); self.commit("other settings")
    def asked(self, what):
        st = self.home.state()
        try: return what(st)
        finally: st.db.close()
    def finished(self): return self.asked(lambda st: st.result(self.id)) is not None
    def has_yes(self): return self.id in self.asked(lambda st: st.approved())
    def now(self): return service.item(self.home, self.id)
    def no(self): return service.reject(self.home, self.id, "the-owner")
    def lines(self, stage, result): return sum(line.get("stage") == stage and line.get("result") == result for line in service.timeline(self.home, self.id))
    def true_now(self):
        """What the item says is what happened. Returns its state."""
        status, sent = self.now()["status"], len(self.sent())
        self.assertLessEqual(sent, 1)
        if status == run.DONE: self.assertEqual((sent, self.lines("act", run.DONE)), (1, 1))
        elif status != run.UNKNOWN: self.assertEqual((status, sent, self.has_yes()), (run.WAITING, 0, False))
        self.assertEqual(ledger.verify(self.home.ledger), [])
        return status

    def test_the_next_cycles_send_it_once_and_say_so(self):
        ends = set()
        def check(): self.later(0, 1200, 90000); ends.add(self.true_now())
        self.at_each(check); self.assertLessEqual({run.DONE, run.WAITING}, ends)
    def test_a_no_before_the_next_cycle_never_says_that_nothing_happens_to_what_went_out(self):
        seen = set()
        def check():
            sent, finished, started = len(self.sent()), self.finished(), self.asked(lambda st: st.started(self.id)) is not None
            said = self.no()
            if sent: self.assertNotIn("nothing happens", said["reason"])
            if finished:
                seen.add("finished"); self.assertEqual(said["result"], run.REFUSED); self.assertEqual(self.now()["status"], run.DONE)
                self.assertIn("went out already", said["reason"]); self.assertIn(f"nyx undo {self.id[:8]}", said["reason"])
            if started:   # answered as ever: it can't be told, and it is never sent again
                seen.add("started"); self.assertEqual((said["result"], self.now()["status"]), (run.UNKNOWN, run.UNKNOWN)); self.assertIn("never sent again", said["reason"])
            self.later(90000); self.assertEqual(len(self.sent()), sent)
            if finished: self.assertEqual(service.undo(self.home, self.id, "the-owner")["result"], run.UNDONE)
        self.at_each(check); self.assertEqual(seen, {"finished", "started"})
    def test_one_that_used_up_the_days_limit_is_settled_with_nothing_asked_or_sent(self):
        self.settings("max_a_day = 2", "max_a_day = 1"); seen = []
        def check():
            if not self.finished(): return
            seen.append(True)
            with contextlib.ExitStack() as held:
                asked = [held.enter_context(unittest.mock.patch.object(connectors, name, side_effect=AssertionError(name))) for name in ("act", "find", "look", "call")]
                self.later(0); self.assertFalse(any(one.called for one in asked))
            self.assertEqual(self.now()["status"], run.DONE); self.true_now()
        self.at_each(check); self.assertTrue(seen)
    def test_a_stop_holds_what_was_cut_short_until_it_is_lifted(self):
        def check():
            sent = len(self.sent()); self.home.stop_file.write_text("")
            try: self.later(0); self.assertEqual(len(self.sent()), sent)
            finally: self.home.stop_file.unlink()
            self.later(90000); self.true_now()
        self.at_each(check)
    def test_one_to_be_posted_by_hand_is_handed_over_once(self):
        self.settings('connector = "file"\nlocation = "outbox.jsonl"', f'connector = "by-hand"\nlocation = "{PLACE}"'); seen = []
        def handed():
            self.later(0); now = self.now()
            if not self.has_yes(): self.assertEqual(now["status"], run.WAITING); return
            self.assertEqual((now["status"], self.lines("by-hand", run.YOURS)), (run.YOURS, 1)); self.assertIn(PLACE, now["reason"])
            self.assertEqual(ledger.verify(self.home.ledger), [])
        def refused():
            if not self.finished(): return
            seen.append(True); said = self.no(); self.assertEqual(said["result"], run.REFUSED); self.assertIn("--not", said["reason"]); handed()
        self.at_each(handed); self.at_each(refused); self.assertTrue(seen)
    def test_a_no_to_one_of_an_application_no_longer_listed_says_that_it_went_out(self):
        listed, seen = self.home.config / "apps", []; text = listed.read_text()
        def check():
            if not self.finished(): return
            seen.append(True); listed.write_text("")
            try: said = self.no()
            finally: listed.write_text(text)
            self.assertEqual((said["result"], self.now()["status"]), (run.REFUSED, run.DONE)); self.assertIn("Nyx can't take it back", said["reason"]); self.true_now()
        self.at_each(check); self.assertTrue(seen)
    def sent_and_not_said(self):
        """From here on `put_back` gives the record of a yes that was killed once the action was finished in it, and before the ledger and the item said so."""
        n = 1
        while killed_at(n, lambda: self.yes(self.item)) and not self.finished(): self.put_back(); n += 1
        self.assertTrue(self.finished()); self.assertEqual((self.now()["status"], self.lines("act", run.DONE), self.lines("by-hand", run.YOURS)), (run.WAITING, 0, 0))
        shutil.rmtree(self.kept); shutil.copytree(self.home.data, self.kept)
    def test_one_cut_short_again_while_it_is_settled_still_gets_its_one_line(self):
        by_hand = ('connector = "file"\nlocation = "outbox.jsonl"', f'connector = "by-hand"\nlocation = "{PLACE}"')
        for stage, state_of_it in (("act", run.DONE), ("by-hand", run.YOURS)):
            if stage == "by-hand":
                self.put_back(); shutil.rmtree(self.home.data); shutil.copytree(self.root / "first", self.home.data); shutil.rmtree(self.kept); shutil.copytree(self.home.data, self.kept); (self.app / "outbox.jsonl").unlink(missing_ok=True); self.settings(*by_hand)
            else: shutil.copytree(self.kept, self.root / "first")
            self.sent_and_not_said(); sent = len(self.sent())
            for name, settle in (("the next cycle", lambda: self.later(0)), ("a person's no", self.no)):
                n, seen = 1, set()
                while killed_at(n, settle):
                    with self.subTest(stage=stage, settled_by=name, point=n):
                        seen.add((self.lines(stage, state_of_it), self.now()["status"])); self.later(0)
                        self.assertEqual((self.now()["status"], self.lines(stage, state_of_it), len(self.sent())), (state_of_it, 1, sent)); self.assertEqual(ledger.verify(self.home.ledger), [])
                    self.put_back(); n += 1
                self.put_back(); self.assertLessEqual({(0, run.WAITING), (1, run.WAITING)}, seen)   # once before the ledger's line and once after it
    def test_what_a_removed_application_left_to_be_posted_by_hand_is_let_go_and_what_went_out_is_not(self):
        self.settings('connector = "file"\nlocation = "outbox.jsonl"', f'connector = "by-hand"\nlocation = "{PLACE}"'); self.sent_and_not_said(); (self.home.config / "apps").write_text("")
        with unittest.mock.patch.object(service, "owner", lambda home: "the-owner"): said = service.reject(self.home, self.id, "the-owner", letting=True)
        self.assertEqual((said["result"], self.now()["status"]), (run.LET_GO, run.LET_GO))
    def test_what_a_removed_application_sent_is_not_let_go(self):
        self.sent_and_not_said(); (self.home.config / "apps").write_text("")
        with unittest.mock.patch.object(service, "owner", lambda home: "the-owner"): said = service.reject(self.home, self.id, "the-owner", letting=True)
        self.assertEqual((said["result"], self.now()["status"], len(self.sent())), (run.REFUSED, run.DONE, 1)); self.assertIn("went out", said["reason"])
    def test_one_whose_yes_does_not_count_stays_waiting(self):
        def stays(): self.later(0, 1200, 90000); self.assertEqual((self.now()["status"], self.sent()), (run.WAITING, [])); self.put_back()
        with self.subTest("no yes"): stays()
        with self.subTest("a yes to other content"):
            self.asked(lambda st: st.approve(self.id, {"text": "something else"}, "the-owner", 0)); self.assertTrue(self.has_yes()); stays()
        with self.subTest("one yes of two"):
            self.settings('people = ["the-owner"]', 'people = ["the-owner", "a-second"]'); self.settings("max_a_day = 2", "max_a_day = 2\napprovals = 2")
            self.assertEqual(self.yes(self.item)["result"], run.WAITING); self.assertTrue(self.has_yes()); stays()


if __name__ == "__main__":
    unittest.main()
