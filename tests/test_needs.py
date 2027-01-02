# SPDX-License-Identifier: AGPL-3.0-only
"""What needs the owner: said once for the window, the terminal and the session, counted apart from what goes on by itself, and what came of each answer."""
import contextlib, io, os, pathlib, sys, time, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, connectors, nyx, run, service, session, state, ui
import test_ui

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in {**vars(test_ui.Fixture), **vars(test_ui.Page)}.items() if not name.startswith("test_")})   # its page and its set-up, without its tests
PULL = "https://code.example/owner/example/pull/1"
MASTODON = ('connector = "file"\nlocation = "outbox.jsonl"', 'connector = "mastodon"\nlocation = "https://social.example/@me"')


JOBS = "".join(f'[jobs.{name}]\nenabled = true\npurpose = "a job of the test"\nreads = ["code"]\nmakes = ["{kind}"]\nmode = "draft"\nschedule = "nightly"\n' for name, kind in (("fix", "pull-request"), ("triage", "issue")))


class Kept(Fixture):
    def makers(self):
        """Two jobs that may make what the owner merges or reads at the code host."""
        for name in ("fix", "triage"): (self.app / f".nyx/jobs/{name}.md").write_text("what to do\n"); (self.app / f".nyx/cases/{name}.toml").write_text("")
        if "[jobs.fix]" not in (self.app / ".nyx/app.toml").read_text(): self.settings(more=JOBS)
    def branch(self, name):
        new = run.git(self.app, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit-tree", run.git(self.app, "rev-parse", "HEAD~1^{tree}"), "-p", "HEAD", "-m", name); self.git("branch", "-f", name, new)
    def agreed(self, st, id): return run.agreed(run.applications(self.home)["example"].config, st.item(id))
    def yes(self, id): self.record(lambda st: st.approve(id, self.agreed(st, id), "the-owner")); return service.item(self.home, id)
    def record(self, do):
        st = self.home.state()
        try: return do(st)
        finally: st.db.close()
    def keep(self, id, kind, content, status, ref=None, job="post", reason="kept by the test"):
        self.record(lambda st: (st.add_item(id, "example", job, kind, content, ()), st.set_item(id, status, reason, ref)))
        return service.item(self.home, id)
    def pull(self, id, status=run.HELD, **more):
        self.makers(); (self.app / f"{id}.txt").write_text("x"); self.commit(id); self.branch(f"nyx/fix-{id}")
        return self.keep(id, "pull-request", {"title": f"change {id}", "branch": f"nyx/fix-{id}"}, status, job="fix", **more)
    def settings(self, old="", new="", more=""):
        path = self.app / ".nyx/app.toml"; text = path.read_text(); self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1) + more); self.commit("settings"); self.assertEqual(run.applications(self.home)["example"].problems, [])
    def need(self, item):
        found = service.need(self.home, item, run.applications(self.home))
        self.assertEqual(set(found), {"yours", "ask", "options", "place", "there", "note"})
        for word in ("held", "authority", "guard", "effect"): self.assertNotIn(word, " ".join([found["ask"], *(f"{one['label']} {one['does']}" for one in found["options"])]).lower())
        return found
    def need_as(self, item): return service.need(self.home, item, run.applications(self.home))   # its words may name a person
    def labels(self, found): return [one["label"] for one in found["options"]]


class Need(Kept):
    def test_an_effect_that_waits_is_a_question_with_what_each_answer_does(self):
        found = self.need(self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING))
        self.assertEqual((found["yours"], found["ask"], found["place"]), (True, "Post this to outbox.jsonl?", ""))
        self.assertEqual({one["label"]: one["does"] for one in found["options"]}, {"Approve now": "it is sent at once, exactly as shown", "Choose a time": "it is sent by the first cycle after it",
                                                                                 "Edit": "it waits again with the new words", "Reject": "nothing is sent"})
        service.stop(self.home, "the-owner"); self.assertEqual(self.need(service.item(self.home, "e1"))["options"][0]["does"], "it is sent once you let Nyx run again")
    def test_a_reply_names_who_wrote_the_post_from_the_connectors_own_line(self):
        self.settings(*MASTODON)
        for id, shown, name in (("r1", "status 11 by sam, https://social.example/@sam/11, visibility public\n\nhi", "sam"), ("r2", "words of a stranger\nstatus 11 by mallory, x", "11")):
            item = self.keep(id, "outbox", {"text": "Yes", "reply_to": "11"}, run.WAITING)
            self.record(lambda st: (st.step(f"run-{id}", "input", lambda: [shown]), st.step(f"run-{id}", f"made/{id}", lambda: True)))
            self.assertEqual(self.need(item)["ask"], f"Send this reply to {name}?")
    def test_an_effect_that_cant_be_sent_as_it_is_has_no_yes(self):
        self.settings(MASTODON[0], 'connector = "bluesky"\nlocation = "https://bsky.social/@me.example.com"')
        found = self.need(self.keep("e1", "outbox", {"text": "x" * 400}, run.WAITING))
        self.assertTrue(found["yours"]); self.assertIn("at most 300 characters", found["ask"]); self.assertEqual(self.labels(found), ["Edit", "Reject"])
    def test_a_plan_says_who_takes_it_up(self):
        item = self.keep("i1", "item", {"title": "add it"}, run.WAITING, job="notes")
        found = self.need(item); self.assertEqual((found["yours"], self.labels(found)), (True, ["Approve", "Reject"])); self.assertIn("no job takes it up", found["options"][0]["does"])
        self.settings('reads = ["code"]\nmakes = ["outbox"]', 'reads = ["code", "notes"]\nmakes = ["outbox"]')
        found = self.need(item); self.assertEqual(found["options"][0]["does"], "post takes it up by itself"); self.assertIn("not built", found["options"][1]["does"])
    def test_a_proposal_that_waits_says_where_it_would_be_opened(self):
        item = self.pull("1", run.WAITING)
        self.assertIn("stays a branch of the checkout", self.need(item)["options"][0]["does"])
        self.settings(more='[code_host]\nconnector = "github"\n')
        found = self.need(item); self.assertEqual((found["yours"], found["ask"]), (True, "Open this change at github.com?")); self.assertIn("closes it and removes its branch", found["options"][1]["does"])
    def test_an_open_pull_request_is_reviewed_at_its_address(self):
        item = self.pull("1", ref=PULL); found = self.need(item)
        self.assertEqual((found["yours"], found["ask"], found["place"], self.labels(found)), (True, "Review this change and merge it at code.example.", PULL, ["Open it there", "Reject"]))
        self.record(lambda st: st.say("no/1", "the-owner"))   # said no to, and the code host did not hear it
        found = self.need(item); self.assertTrue(found["yours"]); self.assertEqual(self.labels(found), ["Reject"]); self.assertIn("You said no", found["ask"])
    def test_a_branch_with_no_code_host_comes_with_the_command_that_merges_it(self):
        found = self.need(self.pull("1"))
        self.assertEqual((found["yours"], self.labels(found)), (True, ["In a terminal", "Reject"]))
        self.assertIn(f"git -C {self.app} merge --no-edit nyx/fix-1", found["options"][0]["does"])
    def test_a_pull_request_that_waits_for_a_place_needs_nothing_and_links_to_the_open_ones(self):
        self.settings(more="[limits]\nopen_pull_requests = 1\n")
        self.pull("1", ref=PULL); found = self.need(self.pull("2"))
        self.assertEqual((found["yours"], found["there"], self.labels(found)), (False, [PULL], ["Reject"]))
        self.assertEqual(found["ask"], "Nothing to do. It opens by itself when one of the open ones is merged or closed.")
    def test_a_place_that_never_comes_is_not_said_to_come_by_itself(self):
        self.settings(more="[limits]\nopen_pull_requests = 0\n")
        found = self.need(self.pull("1", reason="open pull requests: 0 of 0")); self.assertEqual((found["yours"], found["ask"]), (True, "open pull requests: 0 of 0"))
    def test_an_effect_with_its_yes_says_until_when_or_why(self):
        item, later = self.keep("e1", "outbox", {"text": "Hello"}, run.HELD), time.time() + 7200
        self.record(lambda st: st.approve("e1", self.agreed(st, "e1"), "the-owner", later))
        found = self.need(item); self.assertFalse(found["yours"]); self.assertEqual(found["ask"], f"It is sent by itself at {time.strftime('%Y-%m-%d %H:%M', time.localtime(later))}.")
        self.record(lambda st: st.approve("e1", self.agreed(st, "e1"), "the-owner"))
        self.assertEqual(self.need(item)["ask"], "Nothing to do. It is sent by itself at Nyx's next look.")
        self.record(lambda st: [st.once(id, "example", "post", "outbox", dict) for id in ("a1", "a2")])
        found = self.need(item); self.assertFalse(found["yours"]); self.assertIn("2 of 2 were sent today", found["ask"])
        service.stop(self.home, "the-owner", "example"); found = self.need(item); self.assertFalse(found["yours"]); self.assertIn("nyx resume example", found["ask"])
    def test_an_effect_the_network_turned_down_is_the_owners_with_its_reason(self):
        item = self.keep("e1", "outbox", {"text": "Hello"}, run.HELD, reason="the network answered 401"); self.yes("e1"); self.record(lambda st: st.say("later/e1", "1"))
        found = self.need(item); self.assertEqual((found["yours"], found["ask"]), (True, "the network answered 401"))
    def test_what_only_the_owner_can_give_comes_with_its_line(self):
        self.settings(MASTODON[0], MASTODON[1] + '\nsecret = "post_key"', '[secrets]\npost_key = "the key for posting"\n[code_host]\nconnector = "github"\n')
        self.keep("e1", "outbox", {"text": "Hello"}, run.HELD); found = self.need(self.yes("e1"))
        self.assertTrue(found["yours"]); self.assertEqual(found["options"][0], {"label": "In a terminal", "does": "nyx key set example post_key"})
        found = self.need(self.pull("1")); self.assertTrue(found["yours"]); self.assertEqual(found["options"][0], {"label": "In host.toml", "does": 'proposals = "open" under [applications.example]'})
    def test_the_monitors_own_closes_by_itself(self):
        found = self.need(self.keep("m1", "item", {"what": "down", "address": "https://shop.example.com"}, run.WAITING, job=nyx.MONITOR))
        self.assertEqual((found["yours"], found["options"]), (False, [])); self.assertIn("closes by itself when the address answers again", found["ask"])
    def test_what_fits_none_is_the_owners_and_nothing_is_guessed(self):
        self.makers(); found = self.need(self.keep("x1", "issue", {"title": "odd"}, run.HELD, job="triage", reason="something else stands in the way")); self.assertEqual((found["yours"], found["ask"]), (True, "something else stands in the way"))
        gone = service.need(self.home, service.item(self.home, "x1"), {}); self.assertTrue(gone["yours"]); self.assertIn("no longer listed", gone["ask"])


    def test_what_was_held_before_its_yes_is_never_said_to_go_out_by_itself(self):
        item = self.keep("e1", "outbox", {"text": "Hello"}, run.HELD, reason="stopped: by the-owner"); service.stop(self.home, "the-owner")
        found = self.need(item); self.assertFalse(found["yours"]); self.assertIn("Once you let Nyx run again with nyx resume, Nyx asks for your yes.", found["ask"])
        service.resume(self.home, "the-owner"); self.assertIn("next look Nyx asks for your yes", self.need(item)["ask"])
    def test_what_has_its_yes_is_said_to_be_kept_while_its_job_is_demoted(self):
        item = self.keep("e1", "outbox", {"text": "Hello"}, run.HELD); said = lambda: self.need(item)["ask"]
        service.demote(self.home, "example", "post", "draft", "by the test", "the-owner"); self.assertIn("it stays a draft", self.need_as(item)["ask"])   # no yes was given
        self.yes("e1"); found = self.need(item); self.assertEqual((found["yours"], self.labels(found)), (False, ["Reject"]))
        self.assertEqual(found["ask"], "Nothing to do yet. This is kept, and nothing is done with it, while post is in draft. nyx restore example post puts the job back.")
        service.restore(self.home, "example", "post", "the-owner"); self.assertEqual(said(), "Nothing to do. It is sent by itself at Nyx's next look.")
        self.settings('mode = "approve"', 'mode = "draft"'); self.assertTrue(said().endswith("while post is in draft. The job's mode is set in .nyx/app.toml."))
    def test_a_yes_that_would_send_nothing_is_not_asked_for_and_one_that_waits_for_something_says_for_what(self):
        item = self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING)
        with unittest.mock.patch.object(connectors, "not_ready", return_value="the key 'post_key' is not kept"): self.assertEqual(self.need(item)["options"][0]["does"], "your yes is kept, and it is sent once this is mended: the key 'post_key' is not kept")
        service.demote(self.home, "example", "post", "shadow", "by the test", "the-owner"); found = self.need(item)
        self.assertEqual((found["yours"], self.labels(found)), (True, ["Reject"])); self.assertIn("in shadow", found["ask"])
    def test_a_yes_to_a_proposal_promises_only_what_it_does(self):
        self.settings(more='[code_host]\nconnector = "github"\n'); item = self.pull("1", run.WAITING); does = lambda one: self.need(one)["options"][0]["does"]
        self.assertIn("once this is mended: the owner hasn't let Nyx push", does(item).replace("&#x27;", "'"))
        with unittest.mock.patch.object(run.codehost, "lacking", return_value=("", "")):
            self.assertEqual(does(item), "Nyx opens it at github.com, and you review and merge it there")
            service.stop(self.home, "the-owner"); self.assertTrue(does(item).endswith("once you let Nyx run again")); service.resume(self.home, "the-owner")
            self.settings('connector = "github"', 'connector = "git"'); self.assertIn("a plain git remote has no issues", does(self.keep("x1", "issue", {"title": "odd"}, run.WAITING, job="triage")))


    def test_a_change_that_is_merged_closes_by_itself(self):
        item = self.pull("1"); commit = run.git(self.app, "rev-parse", "nyx/fix-1"); self.record(lambda st: st.db.execute("update items set content = json_set(content, '$.commit', ?) where id = '1'", (commit,)))
        self.git("merge", "-q", "--ff-only", "nyx/fix-1"); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        found = self.need(service.item(self.home, "1")); self.assertEqual((found["yours"], found["options"]), (False, [])); self.assertIn("in the main branch", found["ask"])
    def test_what_a_change_touches_is_said_before_it_is_merged(self):
        self.assertEqual(self.need(self.pull("1", ref=PULL))["note"], "")
        item = self.pull("2", ref=PULL); self.git("checkout", "-q", "-b", "aside", "nyx/fix-2"); (self.app / "requirements.txt").write_text("x\n"); self.git("add", "-A"); self.git("commit", "-qm", "more"); self.git("branch", "-f", "nyx/fix-2", "HEAD"); self.git("checkout", "-q", "-")
        found = self.need(item); self.assertTrue(found["note"].startswith("Look closely: it changes tests, dependencies, the build")); self.assertIn("requirements.txt", found["note"])
        for body in (self.ask("GET", "/?view=needs")[1], self.ask("GET", "/?item=2")[1]): self.assertIn('<p class="closely">Look closely: it changes tests', body)
        self.assertTrue(service.answer_lines(found)[0].startswith("Look closely"))
        self.settings('purpose = "a job of the test"\nreads = ["code"]\nmakes = ["pull-request"]\nmode = "draft"', 'purpose = "a job of the test"\nreads = ["code"]\nmakes = ["pull-request"]\nmode = "shadow"'); self.assertIn("requirements.txt", self.need(item)["note"])
        self.git("branch", "-D", "nyx/fix-2"); self.assertIn("can't tell what it touches", self.need(item)["note"])
    def test_who_may_not_answer_is_offered_no_answer(self):
        item, pull = self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING), self.pull("1", ref=PULL)
        for me, words in (("someone-else", "named someone-else"), (None, "no owner of this computer is named")):
            with unittest.mock.patch.object(service, "owner", return_value=me):
                found = self.need_as(item); self.assertTrue(found["yours"]); self.assertIn("Only the-owner may answer this", found["ask"]); self.assertIn(words, found["ask"]); self.assertEqual(self.labels(found), ["In host.toml"])
                self.assertEqual(self.labels(self.need_as(pull)), ["Open it there"])
    def test_what_was_lacking_and_is_there_now_needs_nothing_more(self):
        self.settings(more='[code_host]\nconnector = "github"\n'); item = self.pull("1")
        st = self.home.state()
        try: run.carry(self.home, st, run.applications(self.home)["example"], item)
        finally: st.db.close()
        self.assertEqual(self.need(service.item(self.home, "1"))["options"][0]["label"], "In host.toml")
        with unittest.mock.patch.object(run.codehost, "lacking", return_value=("", "")): found = self.need(service.item(self.home, "1"))
        self.assertEqual((found["yours"], found["ask"]), (False, "Nothing to do. It is opened by itself at Nyx's next look."))
    def test_one_page_asks_the_key_store_and_the_code_host_once_for_all_items(self):
        self.settings(more='[code_host]\nconnector = "github"\n')
        for id in ("1", "2", "3"): self.pull(id)
        for id in ("e1", "e2", "e3"): self.keep(id, "outbox", {"text": "Hello " + id}, run.WAITING)
        with unittest.mock.patch.object(run.codehost, "lacking", return_value=("proposals", "x")) as host, unittest.mock.patch.object(connectors, "not_ready", return_value="") as sent:
            for where in ("/", "/?view=agents", "/?view=needs"): host.reset_mock(); sent.reset_mock(); self.ask("GET", where); self.assertEqual((host.call_count, sent.call_count), (1, 1), where)


class Shown(Kept):
    def three(self):
        """One that is the owner's, and two that go on by themselves."""
        self.keep("m1", "item", {"what": "down", "address": "https://shop.example.com"}, run.WAITING, job=nyx.MONITOR)
        self.keep("e2", "outbox", {"text": "Later words"}, run.HELD); self.record(lambda st: st.approve("e2", self.agreed(st, "e2"), "the-owner", time.time() + 7200))
        self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING)
    def answered(self, path, id, **more):
        """Press a button: (the address it leads to, the page there)."""
        item = service.item(self.home, id)
        status, _, where, _ = self.ask("POST", path, {"token": self.token(), "id": id, "fingerprint": item["fingerprint"], **more}); self.assertEqual(status, 303)
        self.assertTrue(where.startswith("/?view=needs&"), where); body = self.ask("GET", where)[1]; self.assertNotIn("approved:", body)
        return where, body

    def test_only_what_is_the_owners_is_counted_as_needing_them(self):
        self.three(); (one,) = service.projects(self.home); self.assertEqual((one["state"], one["waiting"], one["queued"]), ("needs you", 1, 2))
        body = self.ask("GET", "/?view=applications")[1]
        for text in ("1 needs you</a>", "2 go on by themselves", 'href="/?only=example&amp;view=needs"', '>1 needs you</a>'): self.assertIn(text, body)
        service.reject(self.home, "e1", "the-owner"); (one,) = service.projects(self.home); self.assertEqual((one["state"], one["waiting"], one["queued"]), ("idle", 0, 2)); self.assertNotIn("tab due", self.ask("GET", "/")[1])
    def test_the_report_counts_the_same_and_names_the_rest(self):
        self.three()
        for app in (None, "example"): self.assertIn("Waiting for you: 1; 2 go on by themselves.", service.report_lines(self.home, app=app)[0])
        told = api.answer(self.home, "/report", {}); self.assertEqual((told["waiting"], told["queued"], len(api.answer(self.home, "/inbox", {}))), (1, 2, 3))
        service.reject(self.home, "e1", "the-owner"); self.assertIn("Waiting for you: 0; 2 go on by themselves.", service.report_lines(self.home)[0])
    def test_with_nothing_that_goes_on_by_itself_the_report_names_none(self):
        self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING); self.assertTrue(service.report_lines(self.home)[0].endswith("Waiting for you: 1."))
    def test_the_view_has_a_card_for_each_and_the_rest_folded(self):
        self.three(); body = self.ask("GET", "/?view=needs")[1]
        for text in ("Post this to outbox.jsonl?", '<pre class="sent">Hello\n\nDrafted with AI, approved by a person.</pre>', 'aria-label="Approve now: Hello"', 'aria-label="Reject: Hello"', "Goes on by itself (2)", 'href="/?item=e1"'): self.assertIn(text, body)
        self.assertEqual(body.count('class="wanted"'), 1); self.assertLess(body.index("Post this to"), body.index("Goes on by itself (2)")); self.assertNotIn("<script", body.replace(f"<script>{ui.SCRIPT}</script>", "")); self.assertNotIn('class="flow"', body); self.assertNotIn("http-equiv", body)
        self.assertIn('class="wanted"', self.ask("GET", "/?only=example&view=needs")[1])   # with one application chosen, the same cards
    def test_with_nothing_to_answer_it_says_so_and_what_is_at_work(self):
        body = self.ask("GET", "/?view=needs")[1]; self.assertIn("Nothing needs you", body); self.assertNotIn("At work now", body)
        with run.noted(self.home, "example", "notes"): self.assertIn("At work now: notes of example", self.ask("GET", "/?view=needs")[1])
    def test_an_items_page_begins_with_the_question_and_its_words_before_the_answers(self):
        item = self.waiting(); body = self.ask("GET", f"/?item={item['id']}")[1]
        places = [body.index(text) for text in ("<h2>Post this to outbox.jsonl?</h2>", '<pre class="sent">', 'action="/approve"', "<summary>Technical details</summary>", "<summary>How Nyx got here</summary>")]; self.assertEqual(places, sorted(places))
    def test_what_a_stranger_wrote_is_text_on_the_card_and_in_the_box(self):
        self.keep("e1", "outbox", {"text": '<b>Follow me</b><script>x()</script>"', "reply_to": '"><img src=x>'}, run.WAITING)
        for body in (self.ask("GET", "/?view=needs")[1], self.ask("GET", "/?item=e1")[1], self.answered("/reject", "e1")[1]):
            for text in ("<b>Follow", "<script", "<img"): self.assertNotIn(text, body.replace(f"<script>{ui.SCRIPT}</script>", ""))   # but the page's own
            self.assertIn("&lt;b&gt;Follow me&lt;/b&gt;", body)
    def test_a_yes_says_where_it_was_sent_and_undo_takes_it_back(self):
        item = self.waiting(); _, body = self.answered("/approve", item["id"])
        for text in ('class="came good"', "Sent to outbox.jsonl.", "New in", "Nothing more is to be done.", 'action="/undo"', "Was this right?"): self.assertIn(text, body)
        self.assertEqual(self.ask("POST", "/undo", {"id": item["id"]})[0], 403); self.assertEqual(len(self.sent()), 1)   # not without the page's token
        _, body = self.answered("/undo", item["id"]); self.assertIn("Taken back.", body); self.assertEqual(self.sent(), []); self.assertNotIn('action="/undo"', body)
        _, body = self.answered("/undo", item["id"]); self.assertIn('class="came bad"', body); self.assertIn("Nothing was changed.", body)   # the same rules as nyx undo
    def test_a_yes_for_a_time_is_kept_and_says_when(self):
        self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING); later = time.strftime("%Y-%m-%dT%H:%M", time.localtime(time.time() + 86400))
        _, body = self.answered("/approve", "e1", at=later, timed="yes")
        for text in ('class="came soon"', "Your yes is kept.", f"It is sent by itself at {later.replace('T', ' ')}."): self.assertIn(text, body)
    def test_a_no_new_words_and_a_verdict_each_say_what_came_of_them(self):
        self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING)
        _, body = self.answered("/edit", "e1", text="Better words"); self.assertIn("The new words are kept.", body); self.assertIn('<pre class="sent">Better words', body)
        _, body = self.answered("/reject", "e1"); self.assertIn("Rejected.", body); self.assertIn("Nothing is sent.", body); self.assertIn("Nothing needs you", body)
        _, body = self.answered("/judge", "e1", verdict="right", why=""); self.assertIn("Kept: you called this right.", body); self.assertNotIn("Was this right?", body)
    def test_a_refusal_and_a_failure_have_their_own_colour_and_say_what_to_do(self):
        self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING)
        _, body = self.answered("/approve", "e1", fingerprint="0" * 64); self.assertIn('class="came bad"', body); self.assertIn("not the one you were shown", body); self.assertIn("look at it, then answer again", body)
        token = self.token()
        with state.lock(self.home.data): where = self.ask("POST", "/approve", {"token": token, "id": "e1", "fingerprint": service.item(self.home, "e1")["fingerprint"]})[2]
        body = self.ask("GET", where)[1]; self.assertIn("Nothing was changed.", body); self.assertIn("the record is in use", body)
        with unittest.mock.patch.object(connectors, "act", side_effect=OSError): _, body = self.answered("/approve", "e1")
        for text in ('class="came bad"', "It can&#x27;t be told whether it went through.", "Nyx does not try it again by itself"): self.assertIn(text, body)
    def test_a_yes_to_a_change_that_stays_a_branch_is_no_failure_and_an_unclear_code_host_is_left_to_nyx(self):
        self.pull("1", run.WAITING); _, body = self.answered("/approve", "1")
        for text in ('class="came good"', "Approved.", "merge --no-edit nyx/fix-1"): self.assertIn(text, body)
        self.keep("x1", "issue", {"title": "odd"}, run.WAITING, job="triage"); self.record(lambda st: st.set_item("x1", run.UNKNOWN, "it can't be told", None))
        said = service.came(self.home, "approve", "x1", "unknown: it can't be told"); self.assertEqual(said["tone"], "bad"); self.assertIn("looks at", said["next"]); self.assertNotIn("does not try", said["next"])
    def test_two_cards_stand_beside_each_other_where_there_is_room_and_one_stands_alone(self):
        needs = lambda: ui.needing(self.home, "t", service.needs(self.home))
        before = needs(); self.assertNotIn('class="cards"', before)
        self.keep("c1", "outbox", {"text": "a first post"}, run.WAITING); self.assertEqual(needs().count('class="cards"'), 0 if needs().count('<section class="wanted">') < 2 else 1)
        self.keep("c2", "outbox", {"text": "a second post"}, run.WAITING); body = needs(); held = body[body.index('<div class="cards">'):]
        order = [one["id"] for one in service.needs(self.home) if one["need"]["yours"]]; places = [held.index(f'/?item={id}') for id in order]; self.assertGreaterEqual(len(order), 2); self.assertEqual(places, sorted(places))
        self.assertRegex(ui.STYLE, r"@media \(min-width: 1280px\) \{ \.work article:has\(> \.cards\)"); self.assertRegex(ui.STYLE, r"@media \(min-width: 1100px\) \{ \.project \{ display: grid")
    def test_a_box_never_says_more_than_the_record(self):
        self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING)
        body = self.ask("GET", "/?" + urllib.parse.urlencode({"view": "needs", "did": "approve", "about": "e1", "said": "done: carried out"}))[1]; self.assertNotIn("Sent to", body); self.assertIn("Nothing was changed.", body)
    def test_the_terminal_and_the_session_say_the_same_with_the_owners_first(self):
        self.three(); out, said = io.StringIO(), []
        with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): self.assertEqual(nyx.main(["inbox"]), 0)
        self.assertEqual([item["id"] for item in session.overview(self.home, said.append)][0], "e1")
        for text in (out.getvalue(), "\n".join(said)):
            for words in ("Post this to outbox.jsonl?", "Approve now: it is sent at once, exactly as shown", "This closes by itself when the address answers again."): self.assertIn(words, text)
            self.assertLess(text.index("Post this to"), text.index("This closes by itself"))
        self.assertIn("1 waiting for you  ·  2 go on by themselves", said[0])


if __name__ == "__main__":
    unittest.main()
