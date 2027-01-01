# SPDX-License-Identifier: AGPL-3.0-only
"""A waiting plan takes a third answer: a person's own words, with which its job is asked again; what comes back takes the plan's place."""
import contextlib, http.client, io, json, os, pathlib, re, sys, threading, time, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, nyx, run, service, session, state, suggest, ui
import test_flow, test_withdraw

Base = type("Base", (test_withdraw.Base,), {name: value for name, value in vars(test_withdraw.Withdraw).items() if not name.startswith("test_")})
HOST = test_flow.HOST + 'plans = "ask"\n'
WORDS = "Put it into the folder docs, all in capitals."
THIRD = "Do it this way instead"


def plan(title="add fixed.txt", **more): return {"kind": "item", "content": {"title": title, **more}}


class Instead(Base):
    def setUp(self):
        Base.setUp(self); (self.home.config / "host.toml").write_text(HOST)
        self.heard, self.answer = [], [plan(spec="in docs")]
    def planner(self, app, job, brief, inputs): self.heard.append((brief, inputs)); return self.answer
    def look(self, engine=None): return run.cycle(self.home, {"plain": engine or self.planner}, only=("example", "plan"))
    def instead(self, id, words=WORDS, who="the-owner", **more): return service.instead(self.home, id, words, who, **more)
    def need(self, id): return next(one for one in service.needs(self.home) if one["id"] == id)["need"]
    def labels(self, id): return [one["label"] for one in self.need(id)["options"]]
    def row(self, id): return service.item(self.home, id)["instead"]
    def plans(self, *statuses): return [one for one in self.state_items() if one["job"] == "plan" and (not statuses or one["status"] in statuses)]
    def record(self, ask):
        st = self.home.state()
        try: return ask(st)
        finally: st.db.close()
    def silent(self): self.assertNotIn(WORDS, self.home.ledger.read_text(encoding="utf-8")); self.assertNotIn("capitals", self.home.ledger.read_text(encoding="utf-8"))
    def command(self, *words):
        out = io.StringIO()
        with unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), unittest.mock.patch.object(engines, "available", lambda *told: {"plain": self.planner}), contextlib.redirect_stdout(out):
            code = nyx.main(list(words))
        return code, out.getvalue()

    def test_it_is_the_last_answer_and_only_where_the_job_can_be_asked_again(self):
        (first,) = self.planned(); self.assertEqual(self.labels(first), ["Approve", "Reject", THIRD])
        self.assertEqual([one["label"] for one in suggest.choices(self.need(first)).values()], ["Approve", "Reject"])   # the words are the person's: no engine suggests them
        self.record(lambda st: st.forget(9e12)); self.assertEqual(self.labels(first), ["Approve", "Reject"])
        said = self.instead(first); self.assertEqual(said["result"], "refused"); self.assertIn("no longer kept", said["reason"])

    def test_the_job_is_asked_with_the_plan_and_the_words_and_what_comes_back_waits_in_its_place(self):
        (first,) = self.planned(); self.assertEqual(self.instead(first)["result"], "asked")
        need = self.need(first); self.assertFalse(need["yours"]); self.assertIn("plan is asked again by itself", need["ask"]); self.assertEqual(self.status(first), "waiting")
        self.look(); ((brief, (given,)),) = self.heard
        self.assertIn(WORDS, brief); self.assertIn("exactly one item", brief)
        for words in ('{"title": "add fixed.txt"}', "add the file", WORDS): self.assertIn(words, given["text"])
        self.assertNotIn("the-owner", json.dumps(given))
        (new,) = self.plans("waiting"); self.assertEqual(new["content"], {"title": "add fixed.txt", "spec": "in docs"}); self.assertEqual(self.status(first), "replaced")
        self.assertEqual((self.row(first)["stands"], self.row(first)["new"]), ("replaced", new["id"]))
        (asking,) = service.asks(self.home); self.assertEqual({one["id"] for one in asking["items"]}, {first, new["id"]})
        self.build(); self.assertEqual(self.pulls(), [])   # nothing is built from the words, nor without a yes
        self.assertEqual(self.record(lambda st: run.outcome(st.item(first), {})), "unjudged")
        said = self.instead(first, "Once more."); self.assertEqual(said["result"], "refused"); self.assertIn(new["id"][:8], said["reason"])
        self.assertEqual(self.say_yes(new["id"]), "done"); self.build(); self.assertEqual([one["content"]["for"] for one in self.pulls()], [new["id"]])

    def test_the_new_one_can_be_asked_for_another_way_too(self):
        (first,) = self.planned(); self.instead(first); self.look(); (second,) = self.plans("waiting")
        self.answer = [plan()]; self.instead(second["id"], "As it was at first."); self.look()
        (third,) = self.plans("waiting"); self.assertNotIn(third["id"], (first, second["id"])); self.assertEqual(third["content"], {"title": "add fixed.txt"}); self.assertIn("add the file", self.heard[-1][1][0]["text"])

    def test_the_new_one_keeps_the_title_that_another_comes_after_and_no_after_of_its_own(self):
        first, second = self.planned(two=True); self.answer = [plan("a file in docs", spec="in docs", after="nothing there")]
        self.instead(first); self.look(); (new,) = [one for one in self.plans("waiting") if one["id"] != second]
        self.assertEqual(new["content"], {"title": "add fixed.txt", "spec": "in docs"})

    def test_a_task_after_the_replaced_plan_is_built_once_the_new_one_is_merged(self):
        first, second = self.planned(two=True); self.answer = [plan("a file in docs", spec="in docs")]
        self.instead(first); self.look(); (new,) = [one["id"] for one in self.plans("waiting") if one["id"] != second]
        self.assertEqual([self.say_yes(one) for one in (new, second)], ["done", "done"])
        held = lambda: self.record(lambda st: run.held_back(st, "example", st.item(second)))
        word, before, _ = held(); self.assertEqual((word, before["id"]), ("waits", new))
        self.build(); (pull,) = self.pulls(); self.assertEqual(pull["content"]["for"], new); self.assertEqual(held()[0], "waits")
        self.git("merge", "-q", "--no-edit", pull["content"]["branch"]); self.git("update-ref", "refs/remotes/origin/main", "HEAD"); run.cycle(self.home, {})
        self.assertEqual(held()[0], "")
        self.assertFalse([line for line in service.log(self.home, limit=None) if line.get("item") == second and line.get("result") == "skipped"])

    def test_a_task_after_the_plan_goes_on_waiting_for_the_old_one_where_the_new_one_cannot_wait(self):
        first, second = self.planned(two=True)
        spec = next(words for words in map(str, range(100000)) if state.action_id("example", "plan", "item", plan(spec=words)["content"]) < first)   # it would be found before the old one, were it among what that run made
        self.answer = [plan(spec=spec)]; service.demote(self.home, "example", "plan", "shadow", "", "the-owner"); self.instead(first); self.look()
        (dead,) = self.plans("draft"); self.assertEqual(dead["content"], {"title": "add fixed.txt", "spec": spec}); self.assertLess(dead["id"], first)
        self.assertEqual((self.status(first), self.row(first)["stands"]), ("waiting", "nothing")); self.assertIn("in shadow", self.need(first)["note"])
        self.assertEqual(set(self.record(lambda st: st.made_by(st.run_of(first)))), {first, second})
        service.restore(self.home, "example", "plan", "the-owner"); self.assertEqual([self.say_yes(one) for one in (first, second)], ["done", "done"])
        held = lambda: self.record(lambda st: run.held_back(st, "example", st.item(second)))
        word, before, _ = held(); self.assertEqual((word, before["id"]), ("waits", first))
        self.build(); (pull,) = self.pulls(); self.assertEqual(pull["content"]["for"], first); self.assertEqual(held()[0], "waits")
        self.git("merge", "-q", "--no-edit", pull["content"]["branch"]); self.git("update-ref", "refs/remotes/origin/main", "HEAD"); run.cycle(self.home, {})
        self.assertEqual(held()[0], "")

    def test_the_second_of_two_keeps_what_it_comes_after(self):
        first, second = self.planned(two=True); self.answer = [plan("use it well")]; self.instead(second); self.look()
        (new,) = [one for one in self.plans("waiting") if one["id"] != first]; self.assertEqual(new["content"], {"title": "use it well", "after": "add fixed.txt"})
        self.assertEqual(self.record(lambda st: run.held_back(st, "example", new)[1]["id"]), first)

    def test_what_is_no_single_usable_plan_leaves_the_old_one_and_says_why(self):
        first, second = self.planned(two=True)
        for answer, why in (([], "no plan came back"), ([plan(spec="a"), plan("b")], "2 came back"), ([plan(files="/etc/passwd")], run.NO_FILES), ([plan()], "the same plan came back"), (engines.CUT, "cut off")):
            with self.subTest(why):
                def cut(*told): raise engines.CutOff(engines.CUT)
                self.answer = answer; self.assertEqual(self.instead(first)["result"], "asked"); self.look(cut if answer == engines.CUT else None)
                need = self.need(first); self.assertTrue(need["yours"]); self.assertEqual(need["ask"], "Build this task?"); self.assertIn(why, need["note"]); self.assertIn(THIRD, self.labels(first))
                self.assertEqual({one["id"] for one in self.plans()}, {first, second}); self.assertEqual(self.row(first)["stands"], "nothing")
        self.answer = [plan("then use it", spec="other")]; self.instead(second, "Merge it with the first."); self.answer = [plan("add fixed.txt", spec="both")]; self.look()
        self.assertIn("same title", self.need(second)["note"]); self.assertEqual({one["id"] for one in self.plans("waiting")}, {first, second}); self.silent()

    def test_where_the_job_cannot_be_asked_the_words_are_kept_and_it_is_said(self):
        (first,) = self.planned()
        def fails(*told): raise engines.Failed(f"the model ended with 1: I was told {WORDS}")
        self.instead(first); self.look(fails); need = self.need(first)
        self.assertTrue(need["yours"]); self.assertIn("can't be asked now: the model ended with 1", need["ask"]); self.assertEqual(self.labels(first), ["Approve", "Reject", THIRD]); self.silent()
        run.cycle(self.home, {}, only=("example", "plan")); self.assertIn("no model engine is set up", self.need(first)["ask"])
        self.settings('[jobs.plan]\nenabled = true', '[jobs.plan]\nenabled = false'); self.assertIn("it is switched off", self.need(first)["ask"])
        self.assertIn("once it is switched on", self.instead(first, "Other words.")["reason"]); self.instead(first)
        self.settings('[jobs.plan]\nenabled = false', '[jobs.plan]\nenabled = true'); service.stop(self.home, "the-owner")
        self.assertIn("once you let Nyx run again", self.need(first)["ask"]); self.assertIn("once you let Nyx run again", self.instead(first)["reason"])
        self.look(); self.assertEqual(self.heard, []); self.assertEqual(self.status(first), "waiting")
        service.resume(self.home, "the-owner"); self.look(); self.assertEqual(self.status(first), "replaced"); self.assertEqual(len(self.plans("waiting")), 1)

    def test_only_a_person_the_application_names_is_heard_and_only_in_some_words_for_what_they_saw(self):
        (first,) = self.planned(); kept = self.home.ledger.read_text(encoding="utf-8")
        for said, why in ((self.instead(first, who="a-stranger"), "not among the people"), (self.instead(first, who=None), "not among the people"), (self.instead(first, fingerprint="another"), "not the one you were shown"),
                          (self.instead(first, "  \n"), "in some words"), (self.instead(first, "x" * (service.ASKED + 1)), "characters at most"), (self.instead("nowhere"), "no single item")):
            self.assertEqual(said["result"], "refused"); self.assertIn(why, said["reason"])
        self.assertIsNone(self.record(lambda st: st.instead(first))); self.assertEqual(self.home.ledger.read_text(encoding="utf-8"), kept)
        path = self.app / ".nyx/app.toml"; path.write_text("name = "); self.commit("broken")
        said = self.instead(first); self.assertEqual(said["result"], "refused"); self.assertIn("not usable", said["reason"]); self.assertIsNone(self.record(lambda st: st.instead(first)))

    def test_the_same_words_are_asked_once_and_other_words_take_their_place(self):
        (first,) = self.planned(); self.instead(first, "Some other way."); self.assertEqual(self.instead(first, " Some other way.\r\n")["result"], "asked already")
        self.assertEqual(len(self.lines(first, "instead")), 1); self.assertEqual(self.instead(first)["result"], "asked"); self.look(); self.look()
        self.assertEqual(len(self.heard), 1); self.assertIn(WORDS, self.heard[0][0]); self.assertNotIn("Some other way.", self.heard[0][0]); self.assertEqual(len(self.plans("waiting")), 1)

    def test_a_program_that_dies_after_the_answer_leaves_one_new_plan(self):
        (first,) = self.planned(); self.instead(first)
        with unittest.mock.patch.object(run, "propose", side_effect=RuntimeError): self.look()
        self.assertEqual([one["id"] for one in self.plans()], [first]); self.assertIn("RuntimeError", self.need(first)["ask"])
        carry = run.carry
        def dies(*told): carry(*told); raise RuntimeError
        with unittest.mock.patch.object(run, "carry", dies): self.look()   # and in the middle of it: nothing of it is kept
        self.assertEqual([one["id"] for one in self.plans()], [first])
        self.look(); self.look(); self.assertEqual(len(self.heard), 1); self.assertEqual(len(self.plans("waiting")), 1); self.assertEqual(len(self.plans()), 2)

    def test_an_answer_or_an_edit_while_the_engine_works_drops_what_comes_back(self):
        for answers, status in ((self.say_yes, "done"), (lambda id: self.no(id), "rejected")):
            with self.subTest(status):
                first = self.planned()[-1] if status == "done" else self.again(); before = len(self.plans())
                def meanwhile(*told): answers(first); return [plan(spec=status)]
                self.instead(first); self.look(meanwhile); self.assertEqual(self.status(first), status); self.assertEqual(len(self.plans()), before)
                self.heard.clear(); self.look(); self.assertEqual(self.heard, [])
        first = self.again("a third thing")
        def edited(*told): service.edit(self.home, first, {"title": "a third thing", "spec": "mine"}, "the-owner"); return [plan("a third thing", spec="late")]
        self.instead(first); self.look(edited); self.assertEqual(self.status(first), "waiting"); self.answer = [plan("a third thing", spec="both")]; self.look(); self.assertIn('"mine"', self.heard[-1][1][0]["text"]); self.assertEqual(self.status(first), "replaced")
    def again(self, title="another thing"):
        """One more plan that waits, of an asking of its own."""
        service.ask(self.home, "example", "plan", title, "the-owner"); self.look(lambda *told: [plan(title)])
        return next(one["id"] for one in self.plans("waiting") if one["content"]["title"] == title)

    def test_the_plan_as_it_was_before_an_edit_is_said_by_the_same_plan_and_never_replaces_itself(self):
        self.settings('same = ["title"]\n', ""); (first,) = self.planned(); self.assertEqual(service.edit(self.home, first, {"title": "another"}, "the-owner")["result"], "waiting"); self.instead(first, "Put it back as it was.")
        self.answer = [plan()]; self.look(); self.assertEqual(self.status(first), "waiting"); (one,) = self.plans("waiting"); self.assertEqual(one["content"], {"title": "add fixed.txt"}); self.assertIn("as it was first made", self.need(first)["note"])

    def test_an_engine_outside_is_not_given_what_a_plan_was_made_from_on_this_computer(self):
        (first,) = self.planned(); self.instead(first)
        with unittest.mock.patch.object(run, "near", lambda host, engine: False): self.look()
        self.assertEqual(self.heard, []); need = self.need(first); self.assertTrue(need["yours"]); self.assertIn("may not be given what this plan was made from", need["ask"])
        item = self.record(lambda st: st.item(first)); config = {"data": {"business_data_may_leave": False}}; host = {"engines": {"far": {"runs": "outside"}, "plain": {"runs": "local"}}}
        for maker, marks, may in (("far", "", True), ("far", "P", False), ("plain", "", False), (None, "", False)):
            st = unittest.mock.Mock(makers=lambda: {first: (maker, "")} if maker else {})
            self.assertEqual(run.may_have(st, config, {**item, "marks": marks}, host, "far"), may, (maker, marks))
        self.look(); self.assertEqual(len(self.heard), 1)

    def test_a_plan_of_the_code_and_an_asking_alone_is_given_back_by_the_rule_for_the_code(self):
        host, st = {"engines": {"far": {"runs": "outside"}, "plain": {"runs": "local"}}}, self.home.state(); self.addCleanup(st.db.close)
        st.add_item("p", "example", "plan", "item", {"title": "t"}, ("P",)); st.made_with("p", "far", ""); item, code, both = st.item("p"), {"data": {"code_may_leave": True}}, {"data": {"code_may_leave": True, "business_data_may_leave": True}}
        may = lambda config, engine="far": run.may_have(st, config, item, host, engine); self.assertFalse(may(code))   # what it was made from is not known
        for reads, given in ((["files", "owner"], True), (["owner"], True), (["files", "letters"], False), ([], False), ("owner", False)):
            st.note("p", "reads", reads); self.assertEqual((may(code), may({"data": {}}), may({"data": {"code_may_leave": False}}), may(both)), (given, False, False, True), reads)
        st.add_item("near", "example", "plan", "item", {"title": "t"}, ("P",)); st.made_with("near", "plain", ""); st.note("near", "reads", ["owner"]); self.assertFalse(run.may_have(st, code, st.item("near"), host, "far"))   # one of this computer's can have repeated what never left

    def test_what_a_plan_was_made_from_is_kept_and_goes_on_to_the_one_in_its_place(self):
        (first,) = self.planned(); reads = lambda id: self.record(lambda st: st.noted(id, "reads")); own = reads(first); self.assertTrue(own); self.assertTrue(set(own) <= set(run.nyx.OWN_READINGS), own)
        self.record(lambda st: st.note(first, "reads", [*own, "letters"])); self.instead(first); self.answer = [plan("another title")]; self.look(); (new,) = self.plans("waiting"); self.assertIn("letters", reads(new["id"]))   # though its job reads none now
        self.record(lambda st: st.db.execute("delete from steps where run = ? and name = 'reads'", (new["id"],))); self.instead(new["id"]); self.answer = [plan("a third")]; self.look(); (third,) = self.plans("waiting"); self.assertNotEqual(third["id"], new["id"]); self.assertIsNone(reads(third["id"]))   # not known stays not known

    def test_what_the_old_one_was_found_for_is_found_again_as_the_new_one(self):
        (first,) = self.planned(); self.assertEqual(self.instead(first)["result"], "asked"); self.answer = [plan("another title")]; self.look(); (new,) = self.plans("waiting")
        def again(st):
            began = time.time(); key = run.same({"same": ["title"]}, {"title": "add fixed.txt"}); standing = st.standing("example", "plan", key); st.found("example", "plan", key, standing[0], "a later run")
            return standing[0], st.close_unseen("example", "plan", began), st.seen_times(new["id"])[2], st.close_unseen("example", "plan", time.time() + 1)
        self.assertEqual(self.record(again), (new["id"], [], None, [new["id"]]))

    def test_words_that_were_not_asked_yet_do_not_wait_for_the_schedule_and_those_that_failed_do(self):
        (first,) = self.planned()
        with unittest.mock.patch.object(run, "due", lambda *told: False):
            run.cycle(self.home, {"plain": self.planner}, due_only=True); self.assertEqual(self.heard, []); self.instead(first)
            def fails(*told): self.heard.append(told); raise engines.Failed("no")
            run.cycle(self.home, {"plain": fails}, due_only=True); self.assertEqual(len(self.heard), 1); self.assertTrue(self.need(first)["yours"])
            run.cycle(self.home, {"plain": fails}, due_only=True); self.assertEqual(len(self.heard), 1)

    def test_a_job_that_makes_changes_by_now_gives_the_plan_back_to_its_owner(self):
        (first,) = self.planned(); self.instead(first)
        with unittest.mock.patch.object(service, "not_instead", lambda *told: "plan makes changes itself"): need = self.need(first); self.assertTrue(need["yours"]); self.assertIn("makes changes itself", need["ask"])

    def test_words_that_are_declined_each_time_keep_no_other_plan_waiting(self):
        first, second = self.planned(two=True, after=False); self.instead(first); self.instead(second, "In one line."); broken = True
        def engine(app, job, brief, inputs):
            if broken or WORDS in brief: raise engines.Failed("it declined")
            return [plan("then use it", spec="one line")]
        self.look(engine); self.assertEqual([self.row(one)["stands"] for one in (first, second)], ["asked", "asked"]); broken = False
        self.look(engine); self.assertEqual([self.row(one)["stands"] for one in (first, second)], ["asked", "replaced"])

    def test_a_plan_whose_new_one_cannot_wait_stands_for_all_it_was_found_for(self):
        (first,) = self.planned(); self.record(lambda st: st.found("example", "plan", "another key", first, "a run")); before = sorted(self.record(lambda st: st.stands_for(first))); self.assertEqual(len(before), 2)
        self.instead(first)
        def refuses(home, st, application, item): st.set_item(item["id"], run.DRAFT, "only shown"); return run.DRAFT, "only shown"
        with unittest.mock.patch.object(run, "carry", refuses): self.look()
        self.assertEqual(self.row(first)["stands"], "nothing"); self.assertEqual(sorted(self.record(lambda st: st.stands_for(first))), before)

    def test_the_page_of_the_plan_says_too_that_its_job_is_off_or_a_stop_is_on(self):
        (first,) = self.planned(); self.instead(first); told = lambda: service.instead_told(service.item(self.home, first))[1]; self.assertIn("is asked again by itself", told())
        service.stop(self.home, "the-owner"); self.assertIn("could not be asked yet: a stop is on.", told()); service.resume(self.home, "the-owner")
        self.settings('[jobs.plan]\nenabled = true', '[jobs.plan]\nenabled = false'); self.assertIn("could not be asked yet: it is switched off.", told())

    def test_words_an_engine_declines_keep_no_other_work_waiting(self):
        (first,) = self.planned(); self.instead(first); self.assertEqual(service.ask(self.home, "example", "plan", "Another thing.", "the-owner")["result"], "asked"); done = []
        def declines(app, job, brief, inputs):
            if WORDS in brief: raise engines.Failed("it declined")
            done.append(brief); return [plan("another thing")]
        self.look(declines); self.assertEqual(len(done), 1); self.assertIn("another thing", [one["content"]["title"] for one in self.plans("waiting")]); self.assertIn("it declined", self.need(first)["ask"]); self.silent()

    def test_the_new_one_waits_also_where_plans_no_longer_do(self):
        (first,) = self.planned(); self.instead(first); (self.home.config / "host.toml").write_text(test_flow.HOST); self.look()
        (new,) = self.plans("waiting"); self.cycle(); self.assertEqual(self.built, []); self.assertEqual(self.say_yes(new["id"]), "done")

    def test_the_words_are_no_lesson_no_verdict_and_in_no_line_of_the_ledger(self):
        (first,) = self.planned(); self.instead(first); self.look(); self.silent()
        self.assertEqual(self.record(lambda st: (st.lessons(), st.verdicts())), ([], {}))
        self.assertEqual([(line.get("by"), line.get("result")) for line in self.lines(first, "instead")], [("the-owner", None), (None, "replaced")])

    def test_words_are_forgotten_with_the_plan_they_are_about(self):
        (first,) = self.planned(); self.instead(first); self.look()
        self.record(lambda st: (st.db.execute("update items set marks = 'P'"), st.forget_items(9e12, ("waiting",)))); self.assertEqual(self.row(first)["words"], "")

    def test_the_page_takes_it_with_its_own_key_alone_and_says_what_comes_next(self):
        (first,) = self.planned(); server = ui.server(self.home, 0); port = server.server_address[1]
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown); threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        def ask(method, path, **form):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10); conn.request(method, path, urllib.parse.urlencode(form) if form else None, {"Cookie": f"nyx-{port}={server.door}", "Content-Type": "application/x-www-form-urlencoded"})
            answer = conn.getresponse(); body = answer.read().decode(); conn.close(); return answer.status, body, answer.getheader("Location") or ""
        for address in ("/?view=needs", f"/?item={first}"): self.assertIn('action="/instead"', ask("GET", address)[1])
        token, shown = re.search(r'name="token" value="([^"]+)"', ask("GET", "/?view=needs")[1]).group(1), service.item(self.home, first)["fingerprint"]
        self.assertEqual(ask("POST", "/instead", id=first, fingerprint=shown, text=WORDS)[0], 403); self.assertIsNone(self.record(lambda st: st.instead(first)))
        self.assertIn('class="came bad"', ask("GET", ask("POST", "/instead", token=token, id=first, text=WORDS)[2])[1]); self.assertIsNone(self.record(lambda st: st.instead(first)))   # nor for a content it doesn't name
        with unittest.mock.patch.object(engines, "available", lambda *told: {"plain": self.planner}):
            status, _, where = ask("POST", "/instead", token=token, id=first, fingerprint=shown, text=WORDS); self.assertEqual(status, 303); until = time.monotonic() + 20
            while self.status(first) != "replaced" and time.monotonic() < until: time.sleep(0.05)
        body = ask("GET", where)[1]
        for words in ('class="came good"', "Your words are kept.", "plan is asked again at once"): self.assertIn(words, body)
        (new,) = self.plans("waiting"); page = self.page(first); self.assertIn(WORDS, page); self.assertIn(f"Item {new['id'][:8]} took its place.", page)

    def test_the_session_and_the_terminal_take_it_and_say_the_same(self):
        (first,) = self.planned(); said, lines = [], [f"/instead 1 {WORDS}", "/quit"]
        session.run(self.home, lambda prompt: lines.pop(0), said.append, lambda app, job: [what for _, _, what in self.look()])
        (new,) = self.plans("waiting"); self.assertIn(f"  Item {new['id'][:8]} took its place.", said); self.assertIn(WORDS, self.heard[-1][0])
        self.answer = [plan(spec="shorter")]; code, told = self.command("instead", new["id"][:8], "Make", "it", "shorter."); self.assertEqual(code, 0, told); self.assertTrue(told.startswith("asked: plan is asked again at once"), told)
        (last,) = self.plans("waiting"); self.assertIn(f"Item {last['id'][:8]} took its place.", told); self.assertIn("Make it shorter.", self.heard[-1][0])
        told = self.command("show", new["id"][:8])[1]
        for words in ("replaced", "the-owner asked for it another way: Make it shorter.", f"Item {last['id'][:8]} took its place."): self.assertIn(words, told)
        self.assertEqual(self.command("instead", new["id"][:8], "again")[0], 4)
        self.answer = []; self.command("instead", last["id"][:8], "Another", "way."); code, told = self.command("inbox", "--json"); self.assertEqual(code, 0)
        self.assertIn(THIRD, told); self.assertIn("no plan came back", told); lines, said = [f'nyx instead {last["id"][:8]} "--short, please"', "/quit"], []
        session.run(self.home, lambda prompt: lines.pop(0), said.append, lambda app, job: []); self.assertEqual(self.row(last["id"])["words"], "--short, please")
        with unittest.mock.patch.object(run, "cycle", side_effect=state.Busy): code, told = self.command("instead", last["id"][:8], "Longer."); self.assertEqual(code, 3); self.assertIn("kept: ", told)

    def test_the_same_words_again_start_the_job_where_it_failed_on_them_or_never_began(self):
        self.planned(); mended = self.planner
        def waits(): (one,) = self.plans("waiting"); return one["id"]
        def fails(*told): raise engines.Failed("the model ended with 1")
        def failed():
            """The plan that waits, once its job failed on the words; its engine is mended by then."""
            self.answer, self.planner = [plan(spec=f"way {len(self.heard)}")], fails; self.assertEqual(self.command("instead", waits()[:8], WORDS)[0], 0)
            self.assertIn("the model ended with 1", self.row(waits())["why"]); self.planner = mended; return waits()
        def replaced(old, times): self.assertEqual((self.status(old), len(self.heard)), ("replaced", times)); self.assertEqual(len([line for line in self.lines(old, "instead") if line.get("by")]), 1)   # one asking, however often it is said
        old = failed(); code, told = self.command("instead", old[:8], WORDS); self.assertEqual(code, 0)   # in the terminal
        self.assertTrue(told.startswith("asked already: plan is asked again at once"), told); self.assertIn(f"Item {waits()[:8]} took its place.", told); replaced(old, 1)
        old, said, lines = failed(), [], [f"/instead 1 {WORDS}", "/quit"]   # in the session
        session.run(self.home, lambda prompt: lines.pop(0), said.append, lambda app, job: [what for _, _, what in self.look()])
        self.assertIn(f"  Item {waits()[:8]} took its place.", said); replaced(old, 2)
        old = waits(); self.answer = [plan(spec="longer")]   # kept while a cycle was at work, and never begun
        with unittest.mock.patch.object(run, "cycle", side_effect=state.Busy): self.assertEqual(self.command("instead", old[:8], WORDS)[0], 3)
        self.command("instead", old[:8], WORDS); replaced(old, 3)
        old = failed(); server = ui.server(self.home, 0); port = server.server_address[1]   # and on the page
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown); threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        def ask(method, path, **form):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10); conn.request(method, path, urllib.parse.urlencode(form) if form else None, {"Cookie": f"nyx-{port}={server.door}", "Content-Type": "application/x-www-form-urlencoded"})
            answer = conn.getresponse(); body = answer.read().decode(); conn.close(); return answer.status, body
        token = re.search(r'name="token" value="([^"]+)"', ask("GET", "/?view=needs")[1]).group(1)
        with unittest.mock.patch.object(engines, "available", lambda *told: {"plain": self.planner}):
            self.assertEqual(ask("POST", "/instead", token=token, id=old, fingerprint=service.item(self.home, old)["fingerprint"], text=WORDS)[0], 303); until = time.monotonic() + 20
            while self.status(old) != "replaced" and time.monotonic() < until: time.sleep(0.05)
        replaced(old, 4)


if __name__ == "__main__":
    unittest.main()
