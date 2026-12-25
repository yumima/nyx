# SPDX-License-Identifier: AGPL-3.0-only
"""An effect its network took and has not finished: its name is kept, it is asked after, and it is never sent twice."""
import datetime, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, run, service
import test_path

APP = test_path.APP.replace('connector = "file"\nlocation = "outbox.jsonl"\nmax_a_day = 2', 'connector = "mastodon"\nlocation = "https://social.example/@me"\nmax_a_day = 1')
WHY = "the photo could not be fetched"


class Taken(unittest.TestCase):
    def setUp(self):
        self.path = test_path.Path(); self.path.setUp(); self.addCleanup(self.path.tearDown)
        self.home = self.path.home
        (self.path.app / ".nyx/app.toml").write_text(APP); self.path.commit("a network")
        self.now = datetime.datetime.combine(datetime.date.today(), datetime.time(12)).timestamp()   # noon, so that no test crosses into another day
        self.asked, self.answers = [], []
        for owner, name, stand in ((connectors, "call", self.call), (connectors, "not_ready", lambda where, table: ""), (run.time, "time", lambda: self.now)):
            patch = unittest.mock.patch.object(owner, name, stand); patch.start(); self.addCleanup(patch.stop)
        self.item = self.path.waiting()
        self.answers.append({"taken": "p-1"})
        self.said = self.path.yes(self.item)

    def call(self, where, table, request):
        self.asked.append((request["do"], request.get("taken"))); self.last = request
        one = self.answers.pop(0)
        if isinstance(one, Exception): raise one
        return one
    def after(self, seconds, *answers):
        """The item once the clock moved on and a cycle ran, with what the network answers then."""
        self.now += seconds; self.answers += answers
        run.cycle(self.home, test_path.ENGINES)
        self.assertEqual(self.answers, [])   # each answer was asked for
        return service.item(self.home, self.item["id"])
    def need(self):
        (one,) = service.needs(self.home)
        return one["need"]
    def acts(self): return [line["result"] for line in service.timeline(self.home, self.item["id"]) if line["stage"] == "act"]

    def test_it_is_held_and_asked_after_by_its_name_until_it_is_there(self):
        self.assertEqual(self.said, {"result": "held", "reason": run.TAKEN})
        need = self.need(); self.assertFalse(need["yours"]); self.assertIn("social.example took this", need["ask"])
        self.assertEqual(self.after(run.SETTLES - 1)["status"], "held"); self.assertEqual(self.asked, [("act", None)])
        self.assertEqual(self.after(1, {"taken": "p-1"})["reason"], run.TAKEN); self.assertEqual(self.asked[1:], [("find", "p-1")])
        st = self.home.state(); self.assertEqual(st.started_since("outbox", self.now - 3600), 1); st.db.close()   # the day's one is used up, by this very effect
        done = self.after(run.SETTLES, {"found": True, "ref": "there"})
        self.assertEqual((done["status"], done["ref"]), ("done", "there"))
        self.after(run.AGAIN)
        self.assertEqual(self.asked, [("act", None), ("find", "p-1"), ("find", "p-1")]); self.assertEqual(self.acts(), ["held", "done"])

    def test_one_that_cant_be_asked_after_now_stays_held_and_one_that_failed_is_refused(self):
        held = self.after(run.SETTLES, TimeoutError())
        self.assertEqual(held["status"], "held"); self.assertIn("can't be asked now", held["reason"])
        self.after(run.AGAIN - 1); self.assertEqual(len(self.asked), 2)
        held = self.after(1, {"done": False, "why": "the network answered 429", "later": True})
        self.assertEqual(held["status"], "held"); self.assertIn("the network answered 429", held["reason"])
        self.after(run.AGAIN - 1); self.assertEqual(len(self.asked), 3)
        refused = self.after(1, {"done": False, "why": WHY})
        self.assertEqual(refused["status"], "refused"); self.assertIn(WHY, refused["reason"])
        self.after(run.AGAIN); self.assertEqual([do for do, _ in self.asked], ["act", "find", "find", "find"])

    def test_an_answer_that_doesnt_fit_is_unknown_and_nothing_is_asked_afterwards(self):
        for answer in ({}, {"found": False}, {"taken": "p-2"}):
            self.answers.append(answer)
            with self.assertRaises(ValueError): connectors.look(None, {"connector": "mastodon"}, "a1", {}, 1.0, "p-1")
        self.assertEqual(self.after(run.SETTLES, {"found": False})["status"], "unknown")
        count = len(self.asked)
        self.after(run.AGAIN); self.assertEqual(len(self.asked), count)

    def test_a_stop_holds_the_asking_back_and_a_no_ends_it(self):
        service.stop(self.home, "the-owner")
        self.assertEqual(self.after(run.SETTLES)["status"], "held")
        st = self.home.state()
        self.assertEqual(run.carry(self.home, st, run.applications(self.home)["example"], st.item(self.item["id"])), ("held", run.TAKEN)); st.db.close()
        self.assertEqual(self.asked, [("act", None)])
        need = self.need(); self.assertFalse(need["yours"]); self.assertIn("once you let it run again", need["ask"])
        no = service.reject(self.home, self.item["id"], "the-owner")
        self.assertEqual(no["result"], "unknown"); self.assertIn("no longer asks", no["reason"])
        service.resume(self.home, "the-owner")
        self.assertEqual(self.after(run.AGAIN)["status"], "unknown"); self.assertEqual(self.asked, [("act", None)])

    def test_one_that_failed_ends_the_row_a_job_earned_and_is_never_sent_again_when_nyx_is_cut_off(self):
        self.now += run.SETTLES; self.answers.append({"done": False, "why": WHY})
        with unittest.mock.patch.object(run, "record", side_effect=OSError("the disk is full")):
            st = self.home.state()
            with self.assertRaises(OSError): run.carry(self.home, st, run.applications(self.home)["example"], st.item(self.item["id"]))
        self.assertEqual((st.item(self.item["id"])["status"], st.started(self.item["id"]), st.said_of(f"later/{self.item['id']}")), ("refused", None, "0")); st.db.close()   # `earned` ends its row at such a note
        self.after(run.AGAIN); self.assertEqual([do for do, _ in self.asked], ["act", "find"])
    def test_a_connector_that_is_broken_is_unknown_and_one_that_cant_be_reached_is_asked_again(self):
        for error, raised in ((connectors.Ended("KeyError: 'id'"), ValueError), (connectors.Ended("urllib.error.URLError: x"), connectors.NotLooked), (connectors.NotReady("no key"), connectors.NotLooked), (ValueError("no JSON"), ValueError)):
            self.answers.append(error)
            with self.assertRaises(raised, msg=error): connectors.look(None, {"connector": "mastodon"}, "a1", {}, 1.0, "p-1")
        self.assertEqual(self.after(run.SETTLES, connectors.Ended("KeyError: 'id'"))["status"], "unknown")
    def test_another_place_since_is_never_asked_about_it(self):
        (self.path.app / ".nyx/app.toml").write_text(APP.replace("@me", "@other")); self.path.commit("another account")
        gone = self.after(run.SETTLES); self.assertEqual(gone["status"], "unknown"); self.assertIn("settings changed", gone["reason"]); self.assertEqual(self.asked, [("act", None)])
    def test_it_is_asked_with_what_was_sent_and_when_and_counts_on_that_day(self):
        sent = self.now; self.after(86000, {"found": True, "ref": "there"})
        self.assertEqual(self.last["since"], sent)
        st = self.home.state(); self.assertEqual((st.started_since("outbox", sent), st.started_since("outbox", sent + 1)), (1, 0)); st.db.close()
        took = {"taken": "p-1", "way": {"disclosure": "Written with AI"}}
        self.assertEqual(run.put_to({"text": "x"}, took["way"]), {"text": "x", "disclosure": "Written with AI"})
    def test_one_never_told_of_is_unknown_after_a_day(self):
        self.assertEqual(self.after(run.SETTLED - 1, {"taken": "p-1"})["status"], "held")
        late = self.after(run.SETTLES, {"taken": "p-1"}); self.assertEqual(late["status"], "unknown"); self.assertIn("within 24 hours", late["reason"])
    def test_one_done_alone_says_so_once_it_is_there(self):
        st = self.home.state(); st.taken(self.item["id"], {**st.taken_as(self.item["id"]), "alone": True}); st.db.close()
        self.assertEqual(self.after(run.SETTLES, {"found": True, "ref": "there"})["reason"], run.BY_ITSELF)
        self.assertEqual([line.get("by") for line in service.timeline(self.home, self.item["id"]) if line["stage"] == "act"][-1], "nyx, alone")
    def test_after_a_crash_before_its_name_was_kept_the_network_still_tells_it(self):
        (self.path.app / ".nyx/app.toml").write_text(APP.replace("max_a_day = 1", "max_a_day = 2")); self.path.commit("two a day")   # with one, it is looked for the next day
        st = self.home.state(); st.db.execute("update actions set result = null where id = ?", (self.item["id"],)); self.assertIsNone(st.taken_as(self.item["id"])); st.db.close()
        self.assertEqual(self.after(run.AGAIN, {"taken": "p-1"})["reason"], run.TAKEN)
        self.assertEqual(self.after(run.SETTLES, {"found": True, "ref": "there"})["status"], "done"); self.assertEqual(self.asked, [("act", None), ("find", None), ("find", "p-1")])

    def test_it_is_held_even_when_nyx_is_cut_off_before_it_is_recorded(self):
        st = self.home.state(); st.not_started(self.item["id"]); st.set_item(self.item["id"], "waiting", "a yes")
        self.answers.append({"taken": "p-9"})
        with unittest.mock.patch.object(run, "record", side_effect=lambda *a, **k: (_ for _ in ()).throw(OSError("the disk is full")) if k.get("stage") == "act" else None), self.assertRaises(OSError):
            run.carry(self.home, st, run.applications(self.home)["example"], st.item(self.item["id"]))
        self.assertEqual((st.item(self.item["id"])["status"], st.taken_as(self.item["id"])["taken"]), ("held", "p-9")); st.db.close()
        self.assertEqual(self.after(run.SETTLES, {"found": True, "ref": "there"})["status"], "done"); self.assertEqual(self.asked[-1], ("find", "p-9"))

    def test_only_a_plain_name_alone_is_taken_for_one(self):
        self.assertEqual(connectors.mark_in({"taken": "p-1"}), "p-1")
        for mark in ("", "a b", "a" * 201, 5, None):
            self.assertIsNone(connectors.mark_in({"taken": mark}), mark)
        for beside in ("done", "found"):
            self.assertIsNone(connectors.mark_in({"taken": "p-1", beside: False}))


if __name__ == "__main__":
    unittest.main()
