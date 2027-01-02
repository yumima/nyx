# SPDX-License-Identifier: AGPL-3.0-only
"""The six measures, held against a count by hand: each figure in both times, what can't be told, and that asking changes nothing."""
import contextlib, io, json, pathlib, subprocess, sys, time, tomllib, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, decide, engines, goal, measures, nyx, opening, run, service, state
import test_api, test_hearing
from test_one_application import Two

DAY = 86400
PRICED = '\n[engines.far]\nkind = "model"\nruns = "outside"\nmonthly_cap = 9\nurl = "https://example.invalid"\nmodel = "m"\nprice = [2.0, 10.0]\n'
Served = type("Served", (Two,), {name: value for name, value in vars(test_api.Asked).items() if not name.startswith("test_")})


class Dated:
    """A record whose lines and items were made on days counted back from now."""
    def began(self, now, *apps):
        self.now = now; self.home.ledger.unlink(missing_ok=True)
        for app in apps: self.line(70, app=app, stage="guard")
    def on(self, days): return unittest.mock.patch("time.time", return_value=self.now - days * DAY)
    def line(self, days, **entry):
        with self.on(days): run.record(self.home, **{"app": "example", "job": "post", **entry})
    def item(self, days, id, kind="item", status=run.DONE, content=None, marks=(), app="example", job="builder", reason=""):
        with self.on(days): self.st.add_item(id, app, job, kind, content or {}, marks); self.st.set_item(id, status, reason)
    def told(self, name, app=None, now=None):
        """One figure for both times: (count, of, of how many more it is not known) where it was counted, else its state."""
        one = measures.named(measures.found(self.home, app, now or self.now), name); self.assertIsNotNone(one, name)
        return tuple((each["count"], each["of"], each["unknown"]) if each["state"] == "counted" else each["state"] for each in (one["now"], one["before"]))
    def why(self, name, app=None): one = measures.named(measures.found(self.home, app, self.now), name); return one["now"]["why"], one["before"]["why"]


class Measured(Dated, Two):
    def setUp(self):
        Two.setUp(self); self.st = self.home.state(); self.addCleanup(lambda: self.st.db.close()); self.began(float(int(time.time())), "example", "another")

    def test_goals_are_counted_by_what_their_check_came_to(self):
        for id, app, days, came in (("a", "example", 5, goal.REACHED), ("b", "example", 6, goal.UNTOLD), ("c", "example", 40, goal.SHORT), ("d", "another", 7, goal.SHORT)):
            self.st.ask(id, app, "planner", "words", "the-owner"); self.st.say(f"goal/{id}", json.dumps({"came": came, "at": self.now - days * DAY}))
        self.assertEqual(self.told("product.reached"), ((1, 3, 0), (0, 1, 0))); self.assertEqual(self.told("product.short"), ((1, 3, 0), (1, 1, 0))); self.assertEqual(self.told("product.untold"), ((1, 3, 0), (0, 1, 0)))
        self.assertEqual(self.told("product.short", "another"), ((1, 1, 0), "nothing")); self.assertEqual(self.why("product.short", "another")[1], "no goal was checked in that time")
        self.assertEqual([one["ask"] for one in measures.named(measures.found(self.home, None, self.now), "product.reached")["now"]["from"]], ["a"])
        for id, kept in (("e", "{"), ("f", "[1]"), ("g", '{"came": "reached"}')): self.st.ask(id, "example", "planner", "words", "the-owner"); self.st.say(f"goal/{id}", kept)
        found = measures.found(self.home, None, self.now); self.assertIn("3 goal(s)", found["measures"][0]["notes"][0]); self.assertEqual(self.told("product.reached")[0], (1, 3, 0))

    def test_an_answer_is_its_givers_and_what_a_rule_left_to_the_owner_stands_apart(self):
        self.item(50, "a5", marks=("U",)); self.item(50, "a6")
        self.line(40, stage="yes", item="a20", kind="item", by="the-owner")
        answers = (("a1", "yes", "item", nyx.CHIEF, {}), ("a2", "yes", "item", "the-owner", {"rule": ""}), ("a3", "no", "pull-request", "the-owner", {"rule": "it changes what pays"}), ("a4", "yes", "outbox", "the-owner", {}), ("a5", "yes", "item", "the-owner", {}),
                   ("a6", "instead", "item", "the-owner", {}), ("a7", "yes", "item", nyx.CHIEF, {}), ("a7", "no", "item", "the-owner", {"rule": ""}), ("p1", "merge", "pull-request", "the-owner", {"rule": ""}))
        for id, stage, kind, by, more in answers: self.line(10, stage=stage, item=id, kind=kind, by=by, **more)
        self.line(9, stage="instead", item="a8", kind="item", result="nothing")   # how Nyx's own asking ended, and nobody's answer
        for id, more in (("p1", {"kind": "pull-request"}), ("p2", {"kind": "pull-request"}), ("o1", {"kind": "outbox", "by": "nyx, alone"}), ("o2", {"kind": "outbox"})): self.line(8, stage="act", item=id, result=run.DONE, **more)
        self.line(8, stage="act", item="p3", kind="pull-request", result=run.REJECTED)
        self.assertEqual(self.told("autonomy.chief"), ((1, 8, 0), (0, 1, 0))); self.assertEqual(self.told("autonomy.owner"), ((3, 7, 1), "unknown")); self.assertEqual(self.told("autonomy.rule"), ((3, 7, 1), "unknown"))
        self.assertEqual(self.told("autonomy.alone"), ((1, None, 0), (0, None, 0))); self.assertEqual(self.told("autonomy.elsewhere"), ((2, None, 0), (0, None, 0))); self.assertEqual(self.told("autonomy.chief", "another"), ("nothing", "nothing"))
        self.assertIn("was not kept", self.why("autonomy.owner")[1])

    def test_what_was_taken_back_or_can_not_be_told_is_counted_once_for_each(self):
        for stage, item, result in (("undo", "s1", run.UNDONE), ("undo", "s2", run.UNKNOWN), ("said", "s3", run.GONE), ("said", "s4", run.STILL_THERE), ("undo", "s5", run.UNKNOWN), ("undo", "s5", run.UNDONE), ("act", "s6", run.UNKNOWN), ("act", "s6", run.UNKNOWN)): self.line(5, stage=stage, item=item, kind="outbox", result=result)
        self.line(5, stage="act", item="s7", kind="pull-request", result=run.UNKNOWN)   # a proposal is no effect
        for result in ("draft", "off", "restored"): self.line(4, stage="demote", result=result)
        self.line(4, stage="demote", job="notes", result="restored")
        self.assertEqual(self.told("safety.back"), ((3, None, 1), (0, None, 0))); self.assertEqual(self.told("safety.unsure"), ((1, None, 0), (0, None, 0))); self.assertEqual(self.told("safety.freedom"), ((1, None, 0), (0, None, 0)))

    def test_a_time_ends_with_its_last_moment_and_begins_after_its_first(self):
        for days, item in ((60, "x"), (30, "y"), (0, "z")): self.line(days, stage="act", item=item, kind="outbox", result=run.UNKNOWN)
        found = measures.named(measures.found(self.home, None, self.now), "safety.unsure"); self.assertEqual([[one["item"] for one in found[each]["from"]] for each in ("now", "before")], [["z"], ["y"]])

    def change(self, days, id, plan, built=True, took=60, status=run.DONE, reason="merged", app="example"):
        with self.on(days):
            asking = self.st.asking_began(app, "builder", "far", "m", plan)
            if took is not None: self.st.asking_ended(asking, took)
            self.st.askings_for(app, "builder", plan, id, built)
        self.item(days, id, "pull-request", status, {"for": plan}, app=app, reason=reason)

    def test_a_merged_change_counts_with_its_earlier_tries_and_what_is_not_kept_of_one_is_said(self):
        self.change(12, "c0", "p1", status=run.REJECTED); self.change(10, "c1", "p1", took=120); self.change(9, "c2", "p2", built=False); self.change(8, "c3", "p3", took=None); self.change(7, "c4", "p4", reason=run.TAKEN_OVER)
        for item, stage, by in (("c0", "no", "the-owner"), ("p1", "yes", nyx.CHIEF), ("c1", "merge", "the-owner"), ("c2", "merge", nyx.CHIEF), ("c3", "merge", "")): self.line(6, stage=stage, item=item, kind="pull-request", by=by)
        self.assertEqual([self.told(f"economy.{name}") for name in ("merged", "asked", "worked", "answers")], [((3, None, 0), "nothing"), ((3, 2, 1), "nothing"), ((180, 1, 2), "nothing"), ((2, 2, 1), "nothing")])
        one = measures.named(measures.found(self.home, None, self.now), "economy.worked"); self.assertEqual(measures.words(one, one["now"]), "3 minutes for 1 merged change; of 2 more it is not known"); self.assertEqual([each["item"] for each in one["now"]["from"]], ["c1", "c2", "c3"])

    def test_how_much_came_to_each_is_said_from_five_on(self):
        for n in range(4): self.change(5, f"d{n}", f"q{n}", app="another")
        each = lambda: measures.named(measures.found(self.home, "another", self.now), "economy.asked")["now"]
        self.assertEqual((each()["count"], each()["each"]), (4, None)); self.change(5, "d4", "q4", app="another"); self.assertEqual((each()["count"], each()["each"]), (5, 1.0))

    def test_tokens_and_money_say_of_how_many_askings_they_are(self):
        path = self.home.config / "host.toml"; path.write_text(path.read_text() + PRICED)
        with self.on(5):
            for _ in range(3): self.st.start("example", "asked far")
            for _ in range(2): self.st.used("far", 1_000_000, 100_000)
            self.st.start("example", "asked other"); self.st.used("other", 10, 10)
        with self.on(40): self.st.start("example", "asked other"); self.st.used("other", 10, 10)
        self.assertEqual(self.told("economy.tokens"), ((2_200_020, 3, 1), (20, 1, 0))); self.assertEqual(self.told("economy.money"), ((6.0, 2, 2), "unknown")); self.assertIn("names no price", self.why("economy.money")[1])
        self.assertEqual(self.told("economy.tokens", "example"), ("unknown", "unknown")); self.assertIn("not for which application", self.why("economy.money", "example")[0]); self.assertEqual(self.told("economy.minutes"), ("unknown", "unknown"))
        self.st.db.execute("delete from used"); self.assertEqual(self.told("economy.tokens"), ("unknown", "unknown")); self.st.db.execute("delete from started"); self.assertEqual(self.told("economy.tokens"), ("nothing", "nothing"))

    def test_an_empty_record_is_unknown_everywhere_and_looking_makes_none(self):
        empty = run.Home(self.root / "none", self.root / "nothing"); found = measures.found(empty); self.assertIsNone(found["begins"])
        self.assertEqual({one[each]["state"] for one in measures.figures(found).values() for each in ("now", "before")}, {"unknown"}); self.assertFalse(empty.data.exists()); self.assertFalse(empty.config.exists()); self.assertIn("nothing is on record yet", "\n".join(measures.lines(found)))

    def test_a_record_that_begins_within_a_time_says_how_much_of_it_it_tells(self):
        self.home.ledger.unlink(); self.line(45, stage="guard"); self.assertEqual(self.told("safety.unsure"), ((0, None, 0), (0, None, 0))); said = "\n".join(measures.lines(measures.found(self.home, None, self.now))); self.assertIn("of the 30 before it tells of 15", said)
        self.home.ledger.unlink(); self.line(20, stage="guard"); self.assertEqual(self.told("safety.unsure"), ((0, None, 0), "unknown")); self.assertEqual(self.why("safety.unsure")[1], "the record begins later"); self.assertIn("of the last 30 days it tells of 20", "\n".join(measures.lines(measures.found(self.home, None, self.now))))

    def test_what_is_forgotten_after_its_days_changes_no_figure(self):
        self.item(95, "old", marks=("U",), content={"title": "words"}); self.change(5, "c1", "old")
        with self.on(95): self.st.step("a run", "given", lambda: ["x/1"])
        before = measures.found(self.home, None, self.now); self.assertEqual(self.st.forget_items(self.now - 90 * DAY, (run.WAITING,)), 1); self.assertEqual(self.st.forget(self.now - 90 * DAY), 1); self.assertEqual(measures.found(self.home, None, self.now), before)

    def test_a_line_that_can_not_be_read_is_said(self):
        with open(self.home.ledger, "ab") as handle: handle.write(b"not a line\n")
        found = measures.found(self.home, None, self.now); self.assertEqual(found["unread"], 1); self.assertTrue(found["ledger"]); said = "\n".join(measures.lines(found)); self.assertIn("figures may be too low", said); self.assertIn("BROKEN", said)

    def test_settings_that_can_not_be_used_are_a_note_and_no_zero(self):
        self.settings(lambda text: "not settings"); found = measures.found(self.home, None, self.now)
        for measure in (found["measures"][1], found["measures"][5]): self.assertIn("another", measure["notes"][0])
        self.assertIn("is not known", self.why("quality.reviews")[0]); self.assertEqual(self.told("business.wrote")[0], "unknown")

    def test_it_is_the_same_while_nyx_is_stopped_and_asking_writes_and_starts_nothing(self):
        before = measures.found(self.home, None, self.now); service.stop(self.home, "the-owner"); self.assertEqual(measures.found(self.home, None, self.now), before)
        held = self.home.ledger.read_bytes(), list(self.st.db.iterdump()); self.command("report", "--measures"); self.command("report", "--measures", "--json"); self.assertEqual((self.home.ledger.read_bytes(), list(self.st.db.iterdump())), held)
        def programs(ask):
            with unittest.mock.patch("subprocess.Popen", wraps=subprocess.Popen) as started: ask(self.home)
            return started.call_count
        self.assertLessEqual(programs(measures.found), programs(service.status))

    def test_the_terminal_shows_six_and_what_one_was_counted_from(self):
        self.line(5, stage="act", item="0123456789ab", kind="outbox", result=run.UNKNOWN); code, said = self.command("report", "--measures"); self.assertEqual(code, 0)
        for name in ("Right product", "Quality", "Autonomy", "Safety", "Economy", "Business"): self.assertIn(f"\n{name}. ", said)
        self.assertNotIn("%", said); self.assertIn("your minutes (economy.minutes): unknown: Nyx does not record your minutes", said); self.assertIn("unknown: no job here reviews changes", said)
        code, said = self.command("report", "--measures", "example", "--of", "safety.unsure"); self.assertEqual(code, 0); self.assertIn("nyx show 01234567", said); self.assertIn("example · post", said)
        code, said = self.command("report", "--measures", "--of", "safety.none"); self.assertEqual(code, 4); self.assertIn("  safety.unsure", said)
        code, said = self.command("report", "--measures", "another"); self.assertEqual(code, 0); self.assertNotIn("example", said)
        self.assertEqual([self.command("report", "--measures", *words)[0] for words in (["nothing"], ["--of"], ["another", "more"])], [4, 2, 2])
        found = json.loads(self.command("report", "--measures", "another", "--json")[1]); self.assertEqual((found["app"], len(found["measures"])), ("another", 6)); self.assertEqual(self.command("report", "--measures", "nothing", "--json")[0], 4)

    def test_a_yes_keeps_whether_a_rule_left_it_and_is_taken_where_that_can_not_be_told(self):
        mine, other = (service.inbox(self.home, app)[0] for app in ("example", "another"))
        self.assertEqual(service.approve(self.home, mine["id"], mine["fingerprint"], "the-owner")["result"], run.DONE)
        with unittest.mock.patch.object(decide, "barred", side_effect=OSError("no git")): self.assertEqual(service.approve(self.home, other["id"], other["fingerprint"], "the-owner")["result"], run.DONE)
        kept = {line["app"]: line for line in service.log(self.home, limit=None) if line.get("stage") == "yes"}; self.assertEqual(kept["example"]["rule"], "it takes effect outside, in your name"); self.assertNotIn("rule", kept["another"]); self.assertEqual(kept["another"]["by"], "the-owner")

    def test_a_case_shows_a_fault_or_a_sound_change_or_says_neither(self):
        (critic,) = tomllib.loads(opening.CASES["critic"])["case"]; self.assertEqual(measures.kind_of(critic), "fault")
        for case in ({"expect": {"findings": [[]]}}, {"makes": 0}, {"never": ["race"]}): self.assertEqual(measures.kind_of(case), "sound", case)
        for case in ({"input": "x"}, {"makes": 1}, {"contains": 3}): self.assertEqual(measures.kind_of(case), "", case)

    def test_one_failed_try_fails_a_case_and_no_answer_is_not_known(self):
        seen = {1: ("fault", [True, True]), 2: ("fault", [True, False]), 3: ("fault", [True, None]), 4: ("sound", [None, False]), 5: ("sound", [True]), 6: ("sound", [None]), 7: ("", [False])}
        self.assertEqual(measures.split(seen), {"faults": 2, "found": 1, "sound": 2, "blamed": 1, "faults_unknown": 1, "sound_unknown": 1})


class Broken(Dated, Served):
    def test_a_record_that_can_not_be_read_is_refused_everywhere(self):
        self.assertEqual(self.ask("/measures")[0], 200); self.assertEqual(self.ask("/measures?app=another")[1]["app"], "another"); self.assertEqual(self.ask("/measures?app=nothing")[0], 404)
        for path in self.home.data.glob("state.db*"): path.unlink()
        (self.home.data / "state.db").write_bytes(b"this is no database " * 400)
        code, said = self.command("report", "--measures"); self.assertEqual(code, 4); self.assertIn("refused: the record can't be read", said)
        code, said = self.command("report", "--measures", "--json"); self.assertEqual(code, 4); self.assertIn("can't be read", json.loads(said)["refused"])
        status, said = self.ask("/measures"); self.assertEqual(status, 500); self.assertIn("can't be read", said["refused"])


Heard = type("Heard", (Dated, test_hearing.Hearing), {})   # `Hearing` has every test of `Opening` taken out, and its own are taken out here
for name in dir(Heard):
    if name.startswith("test_"): setattr(Heard, name, None)


class Business(Heard):
    def deployed(self, after, commit, *results):
        for n, result in enumerate(results): self.line(-(after + n) / DAY, app="shop", job="", stage="deploy", ref=commit, result=result)
    def test_what_users_wrote_is_followed_to_what_is_live(self):
        report, _, _ = self.story(); self.began(time.time(), "shop"); later = self.now + 3600; told = lambda: [self.told(f"business.{name}", now=later)[0] for name in ("live", "went", "wrote", "ended")]
        self.assertEqual(told(), ["unknown", (0, None, 0), (3, None, 0), (0, 1, 2)])   # the third is kept for the owner, and led to nothing
        self.deployed(-1000, self.before, "running", "live"); self.assertEqual(told(), [(1, 1, 0), (1, None, 0), (3, None, 0), (0, 3, 0)])
        mended = self.head(); self.deployed(10, mended, "running"); self.assertEqual(told()[0], "unknown"); self.deployed(11, mended, "live"); self.assertEqual(told(), [(1, 1, 0), (2, None, 0), (3, None, 0), (2, 3, 0)])
        self.deployed(12, mended, "live"); self.assertEqual(told()[1], (2, None, 0))   # the same start, said twice
        source = f"{self.called}-mentions"; self.made("feedback", f"{source}/11@2", "status 11 by @ann\n\nit still does nothing", "item", {"title": "The export does nothing", "report": "x"}); self.assertEqual(told()[2], (3, None, 0))   # an edit is no other thing
        ids = [f"{source}/21@1", f"{source}/22@1"]; step = state.action_id("shop", "feedback", "run", ids); self.st.step(step, "input", lambda: ["one", "two"]); self.st.step(step, "given", lambda: ids)
        run.propose(self.home, self.st, self.app, "feedback", {"kind": "item", "content": {"title": "Another trouble", "report": "y"}}, step); self.assertEqual(told()[2:], [(5, None, 0), (2, 3, 2)])   # which of the two it was made for is not known
        self.deployed(20, self.before, "running", "live"); self.assertEqual(told(), [(1, 1, 0), (3, None, 0), (5, None, 0), (0, 3, 2)])
        self.deployed(30, mended, "running", "failed"); self.assertEqual(told()[0], "unknown"); self.assertEqual(told()[3], (0, 1, 4))
        self.deployed(40, mended, "running", "refused"); self.deployed(50, mended, "running", "live"); self.assertEqual((told()[0], told()[3]), ((1, 1, 0), (2, 3, 2)))
    def test_what_posts_brought_is_the_sum_of_those_a_network_told_of(self):
        self.began(time.time(), "shop"); self.assertEqual(self.told("business.brought"), ("unknown", "unknown")); self.assertEqual(self.told("business.users"), ("unknown", "unknown"))
        for days, id, job in ((5, "p1", "marketing"), (4, "p2", "marketing"), (3, "p3", nyx.MONITOR), (40, "p4", "marketing")): self.item(days, id, self.called, app="shop", job=job)
        self.st.bring("p1", {"likes": 4}, self.now); self.assertEqual(self.told("business.posts"), ((2, None, 0), (1, None, 0))); self.assertEqual(self.told("business.brought/likes"), ((4, 1, 1), "unknown"))

    CASES = '''[[case]]
input = "fault one"
makes = 1
contains = ["a.py"]
[[case]]
input = "fault two"
makes = 1
contains = ["a.py"]
[[case]]
input = "fault three"
makes = 1
contains = ["a.py"]
[[case]]
input = "sound one"
makes = 1
expect = {findings = [[]]}
'''
    def graded(self, *finds, dies=None, more=()):
        """`nyx cases` with a stand-in that reviews: it finds something in the changes named, and gives no answer to the third."""
        def critic(app, job, brief, inputs):
            text = inputs[-1]["text"]
            if job != "critic": return []
            if dies and dies[0] in text: raise dies[1]
            if "three" in text: raise ValueError("no usable answer")
            return [{"kind": "report", "content": {"findings": [{"file": "a.py", "line": 1, "wrong": "it is off", "input": "1"}] if any(one in text for one in finds) else []}}]
        out = io.StringIO()
        with unittest.mock.patch.object(engines, "available", lambda host, home=None, **_: {"thinker": critic}), contextlib.redirect_stdout(out): nyx.grade(self.home, [str(self.shop), *more])
        return out.getvalue()
    def test_a_kept_run_of_a_reviewers_cases_is_split_and_no_other_run_is(self):
        place = opening.place(self.home, "shop"); (place / ".nyx/cases/critic.toml").write_text(self.CASES); self.at(place, "add", "-A"); self.at(place, "commit", "-qm", "cases"); self.began(time.time(), "shop")
        told = lambda: [self.told(f"quality.shop/critic/{name}", now=time.time() + 5)[0] for name in ("found", "blamed")]; lines = lambda: [line for line in service.log(self.home, limit=None) if line.get("stage") == "cases"]
        self.assertEqual(told(), ["unknown", "unknown"])
        self.graded("fault one", "sound one"); (kept,) = lines(); self.assertEqual({name: kept[name] for name in measures.SPLIT}, {"faults": 2, "found": 1, "sound": 1, "blamed": 1, "faults_unknown": 1, "sound_unknown": 0}); self.assertEqual((kept["job"], kept["engine"]), ("critic", "thinker")); self.assertEqual(told(), [(1, 2, 1), (1, 1, 0)])
        self.graded("fault one", "fault two"); self.assertEqual(len(lines()), 2); self.assertEqual(told(), [(2, 2, 1), (0, 1, 0)])   # the last one counts
        with self.assertRaises(KeyboardInterrupt): self.graded(dies=("fault two", KeyboardInterrupt()))
        self.graded(dies=("fault two", connectors.NotReady("at its cap")))
        with unittest.mock.patch.object(nyx, "hidden_cases", lambda home, host, config, app, job, chosen: (self.CASES.encode(), "")): self.assertIn("on its hidden cases", self.graded("fault one", more=("--hidden",)))
        (place / ".nyx/cases/critic.toml").write_text(self.CASES + "# changed\n"); self.assertIn("not as the main branch has it", self.graded("fault one")); (place / ".nyx/cases/critic.toml").write_text(self.CASES)
        self.assertEqual(len(lines()), 2); self.assertEqual(told(), [(2, 2, 1), (0, 1, 0)])
        with open(self.home.ledger, "ab") as handle: handle.write(b'{"cut')
        said = self.graded("fault one"); self.assertIn("not kept for nyx report --measures", said); self.assertIn("cases of critic", said)   # and the grading goes on
        self.st.say("cases/shop/critic", json.dumps({"engine": "thinker", "at": time.time() + 3})); self.assertEqual(told(), ["unknown", "unknown"])   # a later run that did not keep them


if __name__ == "__main__": unittest.main()
