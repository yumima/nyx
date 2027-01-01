# SPDX-License-Identifier: AGPL-3.0-only
"""What people write to an account: the delicate is the owner's, one trouble is one report, and who wrote of it hears once it is live."""
import json, pathlib, subprocess, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, hearing, nyx, opening, run, service, state, suggest, ui
import test_opening

WROTE = [("status 11 by @ann", "The export does nothing on my phone"), ("status 12 by @ben", "Export is dead since Monday"), ("status 13 by @cy", "I want a refund or you hear from my lawyer")]


class Hearing(test_opening.Opening):
    def setUp(self):
        super().setUp(); self.open(market=True); self.owner = service.owner(self.home); self.called = self.account()
        with self.named(): opening.posting(self.home, "shop", self.owner)
        place = opening.place(self.home, "shop"); text = (place / ".nyx/app.toml").read_text()
        (place / ".nyx/app.toml").write_text(text + opening.job("feedback", "sort what users write", [f"{self.called}-mentions"], ["item"], more='same = ["title"]\n')); (place / ".nyx/jobs/feedback.md").write_text(opening.FEEDBACK); (place / ".nyx/cases/feedback.toml").write_text(opening.CASES["feedback"])
        self.at(place, "add", "-A"); self.at(place, "commit", "-qm", "feedback"); self.app = run.applications(self.home)["shop"]; self.assertIsNotNone(self.app.config, self.app)
        self.wrote = WROTE; self.st = self.home.state(); self.addCleanup(self.st.db.close); self.given = []
        reading = unittest.mock.patch.object(connectors, "reading", lambda where, source: ([{"id": f"{head.split()[1]}@1", "text": f"{head}\n\n{words}"} for head, words in self.wrote] if source["connector"] == "mastodon" else [], "")); reading.start(); self.addCleanup(reading.stop)
    def sensed(self, job="feedback"):
        with state.keeping(self.st): return run.sense(self.app, self.home, job, self.st)
    def made(self, job, given, shown, kind, content, status=None):
        """What one run made of one thing, as `run.work` keeps it."""
        step = state.action_id("shop", job, "run", [given]); self.st.step(step, "input", lambda: [shown]); self.st.step(step, "given", lambda: [given])
        run.propose(self.home, self.st, self.app, job, {"kind": kind, "content": content}, step); id = self.st.made_by(step)[-1]; self.st.set_item(id, status or run.DONE, ""); return id
    def merged(self, name, squash=False):
        """A change that reached the main branch: its own commit."""
        at = lambda *args: subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x", "-C", str(self.app.path), *args], check=True, capture_output=True, text=True).stdout.strip()
        main = at("rev-parse", "--abbrev-ref", "HEAD"); at("checkout", "-q", "-b", f"nyx/{name}"); (self.app.path / f"{name}.txt").write_text(name); at("add", "-A"); at("commit", "-qm", name); commit = at("rev-parse", "HEAD"); at("checkout", "-q", main)
        at("merge", "-q", *(["--squash"] if squash else ["--ff-only"]), f"nyx/{name}")
        if squash: at("commit", "-qm", f"{name} squashed")
        return commit
    def head(self): return subprocess.run(["git", "-C", str(self.app.path), "rev-parse", self.app.ref], check=True, capture_output=True, text=True).stdout.strip()
    def story(self, squash=False):
        """Two people write of one trouble, and it is planned and merged."""
        self.before = self.head()
        for one in self.sensed(): report = self.made("feedback", one["id"], one["text"], "item", {"title": "The export does nothing", "report": "x"})
        task = self.made("planner", f"feedback/{report}", "{}", "item", {"title": "Mend the export", "why": "x"}); pull = state.action_id("shop", "builder", "pull-request", task)
        self.st.add_item(pull, "shop", "builder", "pull-request", {"for": task, "branch": "nyx/x", "commit": self.merged("mend", squash)}, ("U",)); self.st.set_item(pull, run.DONE, "merged"); return report, task, pull
    def live(self, at=None, **more): self.st.say("deploys/shop", json.dumps([{"commit": self.head(), "at": at or time.time() + 1, "came": "live", "why": "", "by": self.owner, "words": "", "back": False, **more}]))
    def words(self): return [one for one in self.st.items(app="shop") if one["content"].get("text") == hearing.THANKS]
    def test_what_is_delicate_waits_for_the_owner_and_no_job_is_given_it(self):
        for job in ("feedback", f"{self.called}-replies"): self.assertEqual([one["id"].split("/")[1].split("@")[0] for one in self.sensed(job)], ["11", "12"])
        (one,) = self.st.items(run.WAITING, app="shop"); self.assertIn("refund", one["content"]["title"]); self.assertEqual(set(one["marks"]), {"U", "P"}); self.assertIn(one["id"], [each["id"] for each in service.needs(self.home)])
        (shown,) = [each for each in service.needs(self.home) if each["id"] == one["id"]]; self.assertEqual([each["label"] for each in shown["need"]["options"]], [service.MINE, service.HAND_ON])
        need_place = shown["need"]["place"]; self.assertTrue(need_place); page = ui.page(self.home, "k", chosen=one["id"]); self.assertIn("What @cy wrote", page); self.assertIn("hear from my lawyer", page); self.assertNotIn("Build this task?", page); self.assertNotIn("its engine wrote", page)
        self.assertEqual(service.reject(self.home, one["id"], self.owner)["result"], run.REJECTED); self.assertEqual((lambda told: (told["done"], told["place"]))(service.came(self.home, "reject", one["id"], "rejected")), ("It is yours to answer.", need_place)); self.assertEqual(len(self.sensed()), 2); self.assertEqual(len([each for each in self.st.items(app="shop") if hearing.kept(self.st, each)]), 1)
    def test_the_owner_may_hand_it_to_the_jobs_and_it_is_no_report_by_itself(self):
        self.sensed(); (one,) = self.st.items(run.WAITING, app="shop"); shown = service.shown(one); self.assertEqual(service.approve(self.home, one["id"], shown["fingerprint"], self.owner)["result"], run.DONE); self.assertEqual(self.st.item(one["id"])["status"], run.DONE); self.assertEqual(len(self.sensed()), 3); self.assertEqual(hearing.reports(self.st, self.app.config), [])
    def test_an_item_that_calls_itself_heard_is_judged_like_any_other(self):
        run.propose(self.home, self.st, self.app, f"{self.called}-replies", {"kind": "item", "content": {"title": "x", "heard": "mentions"}}); one = next(each for each in self.st.items(app="shop") if each["content"].get("title") == "x"); self.assertEqual(one["status"], run.REFUSED)
    def test_each_who_wrote_of_it_hears_once_it_is_live_and_only_after_a_yes(self):
        report, task, pull = self.story(); self.assertEqual(len([one for one in self.st.items(app="shop") if one["content"].get("title") == "The export does nothing"]), 1)
        self.assertEqual(hearing.look(self.home, "shop"), []); self.live(); self.assertEqual(len(hearing.look(self.home, "shop")), 2)
        self.assertEqual({(one["content"]["reply_to"], one["status"], one["kind"]) for one in self.words()}, {("11", run.WAITING, self.called), ("12", run.WAITING, self.called)}); self.assertEqual(hearing.look(self.home, "shop"), [])
        self.assertIn("The export does nothing on my phone", ui.page(self.home, "k", chosen=next(one["id"] for one in self.words() if one["content"]["reply_to"] == "11")))
        for one in self.words(): self.assertIs(run.question(self.home, self.st, self.app, one)[1]["touched"], True); self.assertEqual(run.carry(self.home, self.st, self.app, one)[0], run.WAITING)
        self.st.say("heard/shop", ""); self.assertEqual(hearing.look(self.home, "shop"), [])   # nobody hears twice
    def heard(self, *names):
        """Which of two posts about one trouble get a word once it is live, by who wrote them."""
        self.wrote = [(f"post {post} by {name}, https://social.example/i/{post}", f"The export does nothing ({post})") for post, name in zip(("11", "12"), names)]
        self.story(); self.live(); hearing.look(self.home, "shop"); return {one["content"]["reply_to"] for one in self.words()}
    def test_each_whose_name_the_network_did_not_give_hears_of_it(self): self.assertEqual(self.heard(hearing.UNNAMED, hearing.UNNAMED), {"11", "12"})   # two without a name are not one person
    def test_two_posts_under_one_name_get_one_word(self): self.assertEqual(self.heard("ann", "Ann"), {"11"})
    def test_the_connectors_write_that_word_where_no_name_is_given(self):
        for name in ("x", "facebook"): self.assertIn(f"'{hearing.UNNAMED}'", (pathlib.Path(hearing.__file__).parent / "network" / f"{name}.py").read_text())
    def test_nobody_hears_of_what_is_not_mended_or_not_live(self):
        report, task, pull = self.story()
        for what in ({"commit": self.before}, {"back": True}, {"came": "failed"}, {"came": "does not answer"}): self.live(**what); self.assertEqual(hearing.look(self.home, "shop"), [], what); self.st.say("heard/shop", "")
        other = self.made("planner", f"feedback/{report}#1", "{}", "item", {"title": "And the rest of it", "why": "x"}); self.live(); self.assertEqual(hearing.look(self.home, "shop"), [])
        self.st.set_item(other, run.REPLACED, ""); self.st.say("heard/shop", ""); self.assertEqual(len(hearing.look(self.home, "shop")), 2)   # another stands in its place
    def test_of_its_own_words_nyx_says_what_it_checked_and_asks_no_engine(self):
        self.story(); self.live(); hearing.look(self.home, "shop"); apps = run.applications(self.home); item = service.item(self.home, self.words()[0]["id"]); need = service.need(self.home, item, apps)
        self.assertEqual(need["note"], service.SURE); self.assertIsNone(suggest.of(self.home, item, apps, need)); self.assertTrue(suggest.left_to_you(item, need, apps["shop"]))
    def test_who_wished_for_something_is_not_told_that_it_was_mended(self):
        report, _, _ = self.story(); self.st.db.execute("update items set content = json_set(content, '$.kind', 'wish') where id = ?", (report,)); self.live(); self.assertEqual(len(hearing.look(self.home, "shop")), 2)
        self.assertEqual(len([one for one in self.st.items(app="shop") if one["content"].get("text") == hearing.GIVEN]), 2); self.assertEqual(self.words(), [])
    def test_a_squashed_change_is_found_and_later_ones_take_nothing_from_it(self):
        self.story(squash=True); self.merged("after"); self.live(); self.assertEqual(len(hearing.look(self.home, "shop")), 2)
    def test_a_yes_sends_nothing_while_what_mended_it_is_not_live(self):
        self.story(); self.live(); hearing.look(self.home, "shop"); one = self.words()[0]; mended = self.head(); self.live(commit=self.before, back=True)
        with unittest.mock.patch.object(connectors, "act") as sent: service.approve(self.home, one["id"], service.shown(one)["fingerprint"], self.owner); self.assertEqual(sent.call_count, 0)
        held = self.st.item(one["id"]); self.assertEqual(held["status"], run.HELD); self.assertIn("does not hold that", held["reason"])
        self.live(commit=mended); self.assertEqual(hearing.gone(self.home, self.st, self.app, one["id"]), "")
    def test_nyxs_own_words_count_for_no_job(self):
        self.story(); self.live(); hearing.look(self.home, "shop"); before = service.tally(self.st.items(), self.st.verdicts(), self.st.against(), self.st.own_words())
        for one in self.words(): service.reject(self.home, one["id"], self.owner)
        self.assertEqual(service.tally(self.st.items(), self.st.verdicts(), self.st.against(), self.st.own_words()), before); self.assertEqual(len(self.st.own_words()), 2)
    def test_who_writes_of_it_once_it_is_live_has_a_report_of_their_own_and_one_person_hears_once(self):
        report, _, _ = self.story(); self.made("feedback", f"{self.called}-mentions/15@1", "status 15 by @ann\n\nstill dead for me", "item", {"title": "The export does nothing", "report": "y"}); self.live(); self.assertEqual(len(hearing.look(self.home, "shop")), 2)
        self.assertEqual(hearing.standing(self.st, "shop", "feedback"), []); self.assertNotEqual(self.made("feedback", f"{self.called}-mentions/14@1", "status 14 by @di\n\nit is back", "item", {"title": "The export does nothing", "report": "y"}), report)
    def test_what_is_grave_is_told_from_a_fault_and_from_a_name(self):
        for words in ("I will take you to court", "I want to kill myself", "your staff sent me death threats", "A gust threw me off and I broke my wrist", "I was hurt by it", "broken left collarbone, thanks", "My wrist is broken", "broke both of my wrists", "burned my hand on it", "an electric shock from the plug"): self.assertTrue(hearing.heavy(f"status 1 by @x\n\n{words}"), words)
        for words in ("status 1 by Sue Miller\n\nThe export is dead", "comment 1 on post 2 by @legal_eagle\n\nmy password is not taken", "status 1 by @x\n\nkill the spinner", "status 1 by @x\n\nyou broke my build and the broken back button broke on hand over", "status 1 by @x\n\nbroken link in the footer", "status 1 by @x\n\nThe app is broken on ARM devices", "status 1 by @x\n\nbroke my back end and my knee tracking"): self.assertEqual(hearing.heavy(words), "", words)
    def test_what_led_to_nothing_is_shown_once_every_job_has_read_it(self):
        source = f"{self.called}-mentions"; self.story(); told = lambda: [text.partition("\n\n")[2] for text in hearing.unheard(self.st, self.app.config)]; before = told()
        ids, texts = [f"{source}/31", f"{source}/32"], ["status 31 by @cy\n\nIs there a shop near me?", "status 32 by @di\n\nBuy bikes here"]
        self.st.step("one", "input", lambda: texts); self.st.step("one", "given", lambda: ids); self.st.step("one", "made/an-answer", lambda: True); self.st.add_item("an-answer", "shop", f"{self.called}-replies", self.called, {"text": "Yes", "reply_to": "31"}, ("P", "U"))
        self.st.saw("shop", f"{self.called}-replies", ids); self.assertEqual(told(), before)   # another job has yet to read them
        self.st.saw("shop", "feedback", ids); self.assertEqual(told(), ["Buy bikes here", *before]); self.assertIn("Buy bikes here", ui.passed_over(self.home, self.app.config)); self.assertNotIn("near me", ui.passed_over(self.home, self.app.config))
    def test_the_way_to_a_post_leads_to_the_accounts_own_server_alone(self):
        for line, wanted in (("status 1 by a, https://s.example/@a/1, public", "https://s.example/@a/1"), ("status 1 by a, https://evil.example/@a/1", "https://s.example/@me"), ("status 1 by a\n\nhttps://s.example/x", "https://s.example/@me"), ("status 1 by https://s.example/login, https://s.example/@a/1", "https://s.example/@a/1")): self.assertEqual(hearing.post_of(line, "https://s.example/@me"), wanted)
        self.assertEqual(hearing.post_of("status 1 by a, https://s.example/@a/1", ""), "")
    def test_what_waits_for_the_owner_stays_theirs_whatever_the_settings_say(self):
        self.sensed(); self.assertTrue(hearing.owners(self.home, self.st, {**self.app.config, "outputs": {}}, f"{self.called}-mentions", {"id": "13@1", "text": "x"}))
    def test_each_post_is_sorted_by_itself_beside_the_titles_there_are(self):
        seen = []
        def engine(app, job, brief, inputs): seen.append([one["text"] for one in inputs]); return [{"kind": "item", "content": {"title": "The export does nothing", "report": "x", "kind": "fault"}}] if len(seen) < 9 else []
        host = {"owner": self.owner, "engines": {"hand": {"kind": "model", "runs": "local", "url": "http://127.0.0.1:9", "model": "m"}}, "applications": {"shop": {}}}
        with state.keeping(self.st): run.work(self.home, self.st, self.app, "feedback", {"hand": engine}, host)
        self.assertEqual([len(one) for one in seen], [1, 2]); self.assertIn("The export does nothing", seen[1][1]); self.assertEqual(len([one for one in self.st.items(app="shop") if one["content"].get("title") == "The export does nothing"]), 1)


for name in dir(test_opening.Opening):   # its stand-ins are wanted here, not its tests
    if name.startswith("test_"): setattr(Hearing, name, None)


if __name__ == "__main__": unittest.main()
