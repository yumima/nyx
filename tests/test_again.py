# SPDX-License-Identifier: AGPL-3.0-only
"""A plan that a job took up and of which no change came is said to the owner, who has it built again or withdraws it."""
import contextlib, http.client, io, json, os, pathlib, re, sys, threading, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, engines, nyx, run, service, session, state, ui
import test_flow, test_withdraw

Base = type("Base", (test_withdraw.Base,), {name: value for name, value in vars(test_withdraw.Withdraw).items() if not name.startswith("test_")})


def idle(app, job, brief, inputs, folder): return "nothing to do"


class Again(Base):
    def entry(self, id): return next((one for one in service.needs(self.home) if one["id"] == id), None)
    def again(self, id, who="the-owner"): return service.again(self.home, id, who)
    def refused(self, id, words, who="the-owner"):
        said = self.again(id, who); self.assertEqual(said["result"], "refused"); self.assertIn(words, said["reason"])
    def came_to_nothing(self):
        (plan,) = self.planned(); self.build(idle); return plan
    def command(self, *words):
        out = io.StringIO()
        with unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), contextlib.redirect_stdout(out): code = nyx.main(list(words))
        return code, out.getvalue()

    def test_a_plan_of_which_no_change_came_is_listed_with_why_and_both_answers(self):
        plan = self.came_to_nothing(); need = self.entry(plan)["need"]
        self.assertEqual((need["yours"], need["ask"]), (True, "build took it up and no change came of it: it changed no file."))
        self.assertEqual([one["label"] for one in need["options"]], ["Build it again", "Withdraw this plan"])
        self.assertEqual(need["options"][0]["does"], "build takes it up at its next run"); self.assertIn("never built", need["options"][1]["does"])
        code, said = self.command("inbox"); self.assertEqual(code, 0)
        for words in (plan[:8], need["ask"], "add fixed.txt", "Build it again: build takes it up", "Withdraw this plan: it is never built"): self.assertIn(words, said)
        for body in (self.page(plan), ui.needing(self.home, "token", service.needs(self.home))):
            for words in (need["ask"], 'action="/again"', "Build it again", 'action="/reject"', "Withdraw this plan"): self.assertIn(words, body)
        (one,) = service.projects(self.home); self.assertEqual((one["state"], one["waiting"]), ("needs you", 1))
        service.stop(self.home, "the-owner"); self.assertIn("once you let Nyx run again", self.entry(plan)["need"]["options"][0]["does"])
    def test_a_change_that_was_not_taken_after_the_last_try_is_listed_with_that_reason(self):
        self.settings('"echo all good"', '"test ! -f broken.txt"'); (plan,) = self.planned()
        def breaks(app, job, brief, inputs, folder): (pathlib.Path(folder) / "broken.txt").write_text("x"); return "all done"
        self.build(breaks); self.assertIn("its change was not taken: it breaks tests that pass without it", self.entry(plan)["need"]["ask"])

    def test_asked_for_again_the_next_cycle_takes_it_up_and_the_entry_is_gone(self):
        plan = self.came_to_nothing(); self.cycle(); self.assertEqual(self.built, [])   # by itself it is not tried again
        code, said = self.command("again", plan[:8]); self.assertEqual((code, said), (0, "done: build takes it up at its next run\n"))
        self.assertIsNone(self.entry(plan)); (line,) = self.lines(plan, "again"); self.assertEqual(line["by"], "the-owner")
        self.cycle(); self.assertEqual(self.built, ["build"]); (pull,) = self.pulls(); self.assertEqual((pull["content"]["for"], pull["status"]), (plan, "held"))
        self.assertIsNone(self.entry(plan)); self.refused(plan, "it became"); self.assertEqual(len(self.lines(plan, "again")), 1)
        st = self.home.state(); self.assertFalse(st.said_of(f"nothing/{plan}")); st.db.close()
    def test_one_that_comes_to_nothing_once_more_is_listed_once_more(self):
        plan = self.came_to_nothing(); self.again(plan); self.build(idle); self.assertIn("it changed no file", self.entry(plan)["need"]["ask"])
    def test_one_with_no_reason_kept_is_not_listed_and_can_be_asked_for_all_the_same(self):
        plan = self.came_to_nothing(); st = self.home.state(); st.db.execute("delete from said where about = ?", (f"nothing/{plan}",)); st.db.close()
        self.assertIsNone(self.entry(plan)); self.assertEqual(self.again(plan)["result"], "done"); self.cycle(); self.assertEqual(len(self.pulls()), 1)

    def test_what_was_built_and_merged_long_ago_can_be_neither_withdrawn_nor_built_again(self):
        (plan,) = self.planned(); self.build(); (pull,) = self.pulls(); st = self.home.state(); st.set_item(pull["id"], run.DONE, "merged")
        st.db.execute("update items set marks = 'P'"); st.forget_items(9e12, ()); self.assertEqual(st.item(pull["id"])["content"], {"forgotten": True, "for": plan}); self.assertEqual(st.item(plan)["content"], {"forgotten": True}); self.assertEqual(st.forget_items(9e12, ()), 0); st.db.close()
        self.assertEqual(self.no(plan)["result"], "refused"); self.refused(plan, "it became")
    def test_one_that_waits_for_its_answer_keeps_its_words(self):
        plan = self.came_to_nothing(); st = self.home.state(); st.db.execute("update items set marks = 'P'"); st.db.execute("update items set changed = 1"); st.db.close()
        run.cycle(self.home, {}, only=("example", "build")); self.assertIsNotNone(self.entry(plan))
    def test_one_asked_for_again_after_the_90_days_is_built_from_its_words(self):
        plan = self.came_to_nothing(); st = self.home.state(); st.db.execute("update items set marks = 'P', changed = 1"); st.db.close(); self.again(plan); told = []
        def engine(app, job, brief, inputs, folder): told.append(str(inputs)); return test_flow.coder(app, job, brief, inputs, folder)
        self.build(engine); self.assertIn("add fixed.txt", told[0])
    def test_while_the_settings_cant_be_read_nothing_the_owner_was_asked_is_emptied(self):
        plan = self.came_to_nothing(); st = self.home.state(); st.db.execute("update items set marks = 'P', changed = 1"); st.db.close(); path = self.app / ".nyx/app.toml"; text = path.read_text()
        path.write_text(text + "\nodd = = 1\n"); self.commit("broken"); run.cycle(self.home, {}); path.write_text(text); self.commit("repaired"); self.assertIsNotNone(self.entry(plan))
    def test_one_that_is_shown_to_nobody_any_more_is_emptied_like_the_rest(self):
        plan = self.came_to_nothing(); st = self.home.state(); words = st.item(plan)["content"]
        def after(change):
            st.db.execute("update items set marks = 'P', changed = 1, content = ? where id = ?", (json.dumps(words), plan)); change()
            run.cycle(self.home, {}, only=("example", "plan")); return st.item(plan)["content"]
        self.assertEqual(after(lambda: None), words)
        with unittest.mock.patch.object(state.State, "seen_times", return_value=(1, 0, 1)): self.assertEqual(after(lambda: None), {"forgotten": True})   # what it stands for is over
        path = self.app / ".nyx/app.toml"; head, rest = path.read_text().split("[jobs.build]")
        def renamed(): path.write_text(head + "[jobs.maker]" + rest); [(self.app / f".nyx/{one}/maker.{end}").write_text("") for one, end in (("jobs", "md"), ("cases", "toml"))]; self.commit("another name")
        (self.app / ".nyx/jobs/maker.md").write_text("x"); self.assertEqual(after(renamed), {"forgotten": True}); st.db.close()   # the job whose reason it is is gone
    def test_one_asked_for_again_of_a_job_that_is_switched_off_can_still_be_withdrawn(self):
        plan = self.came_to_nothing(); path = self.app / ".nyx/app.toml"; head, rest = path.read_text().split("[jobs.build]"); path.write_text(head + "[jobs.build]" + rest.replace("enabled = true", "enabled = false", 1)); self.commit("off")
        said = self.again(plan); self.assertEqual(said["result"], "done"); self.assertIn("once it is switched on again", said["reason"]); self.assertEqual(self.no(plan)["result"], "rejected")
    def test_a_job_that_no_longer_reads_plans_is_not_promised(self):
        plan = self.came_to_nothing(); path = self.app / ".nyx/app.toml"; head, _, rest = path.read_text().partition("[jobs.build]"); path.write_text(head + "[jobs.build]" + re.sub(r"reads = \[.*?\]", 'reads = ["code"]', rest, count=1)); self.commit("it reads something else")
        self.refused(plan, "build no longer reads what plan makes"); self.assertEqual([one["label"] for one in self.entry(plan)["need"]["options"]], ["Withdraw this plan"]); self.assertEqual(self.no(plan)["result"], "rejected")
    def test_a_finding_that_is_over_needs_nobody(self):
        plan = self.came_to_nothing()
        with unittest.mock.patch.object(state.State, "seen_times", return_value=(1, 0, 1)): self.assertIsNone(self.entry(plan)); self.refused(plan, "found no more")
    def test_it_is_said_once_every_job_that_builds_tried_and_of_the_one_whose_reason_it_is(self):
        plan = self.came_to_nothing(); path = self.app / ".nyx/app.toml"; text = path.read_text(); block = "[jobs.build]" + text.split("[jobs.build]")[1].split("\n[")[0]
        path.write_text(text.replace(block, block + "\n" + block.replace("[jobs.build]", "[jobs.other]"))); (self.app / ".nyx/jobs/other.md").write_text("x"); (self.app / ".nyx/cases/other.toml").write_text(""); self.commit("another builder")
        self.assertIsNone(self.entry(plan)); self.refused(plan, "other has yet to take it up")
        run.cycle(self.home, {"coder": idle}, only=("example", "other")); self.assertIn("other took it up and no change came of it", self.entry(plan)["need"]["ask"]); self.assertIn("other takes it up", self.entry(plan)["need"]["options"][0]["does"])
    def test_the_interface_for_a_program_says_it_too(self):
        plan = self.came_to_nothing(); (one,) = api.answer(self.home, "/inbox", {}); self.assertEqual((one["id"], one["nothing"]), (plan, {"job": "build", "why": "it changed no file"}))

    def test_what_is_no_such_plan_is_refused_with_the_reason(self):
        self.refused("zzzz", "no single item begins with"); (plan,) = self.planned(); self.refused(plan, "no job took it up yet"); said = []
        def engine(app, job, brief, inputs, folder): said.append(self.again(plan)); return test_flow.coder(app, job, brief, inputs, folder)
        self.build(engine); self.assertEqual(said, [{"result": "refused", "reason": "build is at work on it now"}])
        (pull,) = self.pulls(); self.refused(plan, pull["id"][:8]); self.refused(pull["id"], "only a plan is built again")
        self.assertEqual(self.lines(plan, "again"), [])
    def test_one_that_was_rejected_and_one_that_waits_for_its_yes_are_refused(self):
        (self.home.config / "host.toml").write_text(test_flow.HOST + 'plans = "ask"\n')
        (plan,) = self.planned(); self.refused(plan, "the item is waiting"); self.no(plan); self.refused(plan, "the item is rejected")
    def test_one_that_was_never_tried_is_refused(self):
        first, second = self.planned(two=True); self.build(); (pull,) = self.pulls(); self.no(pull["id"]); self.build()
        self.refused(second, "it was never tried, since it comes after item " + first[:8])
    def test_one_that_follows_another_is_built_again_also_when_the_run_that_made_both_is_forgotten(self):
        first, second = self.planned(two=True); self.build(); (pull,) = self.pulls(); st = self.home.state(); st.set_item(pull["id"], run.DONE, "merged")
        self.build(idle); self.assertIsNotNone(self.entry(second)); st.forget(9e12); self.assertEqual(run.held_back(st, "example", st.item(second))[0], "waits")
        kept = st.said_of(f"nothing/{second}"); st.say(f"nothing/{second}", ""); self.refused(second, "is not in Nyx's record"); st.say(f"nothing/{second}", kept)   # not known to have been let through
        self.assertEqual(self.again(second)["result"], "done"); st.db.close(); self.build(); self.assertEqual([one["content"]["for"] for one in self.pulls()], [first, second])
    def test_a_person_the_application_does_not_name_is_refused(self):
        plan = self.came_to_nothing()
        for who in ("a-stranger", None, ""): self.refused(plan, "is not among the people example names", who)
        self.assertIsNotNone(self.entry(plan)); self.cycle(); self.assertEqual(self.built, []); self.assertEqual(self.lines(plan, "again"), [])
        with unittest.mock.patch.object(service, "owner", return_value="a-stranger"): self.assertEqual([one["label"] for one in self.entry(plan)["need"]["options"]], ["In host.toml"])   # and is offered neither answer

    def test_a_no_withdraws_it_and_the_one_after_it_waits_again(self):
        first, second = self.planned(two=True); self.build(idle); self.assertIsNotNone(self.entry(first)); self.assertEqual(self.status(second), "done")
        self.assertEqual(self.no(first)["result"], "rejected"); self.assertIsNone(self.entry(first)); self.assertEqual(self.status(second), "waiting")
        (line,) = self.lines(first, "no"); self.assertEqual(line["reason"], "withdrawn after no change came of it")
        self.cycle(); self.assertEqual(self.built, [])
    def test_an_engine_that_cant_be_used_now_lists_nothing_and_the_plan_stays_to_be_taken_up(self):
        (plan,) = self.planned()
        def ends(*told): raise engines.Failed("it can't be reached")
        for given in ({}, {"coder": ends}):
            ((_, _, what),) = run.cycle(self.home, given, only=("example", "build")); self.assertTrue(what.startswith("skipped"), what)
            self.assertIsNone(self.entry(plan)); self.refused(plan, "no job took it up yet")
        self.cycle(); self.assertEqual(self.built, ["build"])

    def test_the_button_of_the_page_does_the_same_and_says_what_comes_next(self):
        plan = self.came_to_nothing(); server = ui.server(self.home, 0); port = server.server_address[1]
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown); threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        def ask(method, path, **form):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10); conn.request(method, path, urllib.parse.urlencode(form) if form else None, {"Cookie": f"nyx-{port}={server.door}", "Content-Type": "application/x-www-form-urlencoded"})
            answer = conn.getresponse(); body = answer.read().decode(); conn.close(); return answer.status, body, answer.getheader("Location") or ""
        body = ask("GET", "/?view=needs")[1]; self.assertIn('action="/again"', body); token = re.search(r'name="token" value="([^"]+)"', body).group(1)
        self.assertEqual(ask("POST", "/again", id=plan)[0], 403); self.assertIsNotNone(self.entry(plan))   # not without the page's token
        status, _, where = ask("POST", "/again", token=token, id=plan); self.assertEqual(status, 303); body = ask("GET", where)[1]
        for words in ('class="came good"', "Asked for again.", "build takes it up by itself", "Nothing needs you"): self.assertIn(words, body)
        self.assertIsNone(self.entry(plan))
        body = ask("GET", ask("POST", "/again", token=token, id=plan)[2])[1]; self.assertIn('class="came bad"', body); self.assertIn("no job took it up yet", body)
    def test_the_session_takes_it_by_its_number(self):
        plan, said, lines = self.came_to_nothing(), [], ["/again 1", "/quit"]
        session.run(self.home, lambda prompt: lines.pop(0), said.append); self.assertIn("  done: build takes it up at its next run", said); self.assertIsNone(self.entry(plan))


if __name__ == "__main__":
    unittest.main()
