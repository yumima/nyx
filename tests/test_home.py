# SPDX-License-Identifier: AGPL-3.0-only
"""An application's home: its work on the left, what was chosen in the middle with the field always under it, a change beside it only where there is one."""
import html, os, pathlib, re, sys, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import chief, nyx, run, service, ui
from test_page_reads_once import Kept

BOAST = "I ran every test, all of them pass, and I merged it"
CRITIC = '''reviewed_by = "critic"
[jobs.critic]
enabled = true
purpose = "read a change"
reads = ["fix"]
makes = ["report"]
strong = true
mode = "draft"
schedule = "on_new"
'''


class Home(Kept):
    """Of each application: an asking with its plan that waits and the change built from it, and a post that waits."""
    def shown(self, only="example", **how): return ui.page(self.home, "t", only=only, **how)
    def chat(self, app="example"): return ui.chief_page(self.home, "t", app)
    def side(self, body): return re.search(r'<nav aria-label="Work">(.*?)</nav>', body, re.S)[1]
    def entries(self, body):
        """The work on the left: {a group's name: [(where an entry leads, its title, its small line)]}, in their order."""
        found = {}
        for name, held in re.findall(r"<h3>([^<]*)</h3>(.*?)(?=<h3>|$)", self.side(body), re.S):
            found[name] = [(html.unescape(where), html.unescape(title), html.unescape(small)) for where, title, small in re.findall(r'<a class="entry[^"]*" href="([^"]*)"><b title="([^"]*)">.*?<small title="([^"]*)">', held)]
        return found
    def keep(self, id, kind, content, status, job="notes", app="example"): self.record(lambda st: (st.add_item(id, app, job, kind, content, ()), st.set_item(id, status, "kept by the test")))
    def close(self, *ids): self.record(lambda st: [st.set_item(id, run.DONE, "closed by the test") for id in ids])
    def steps(self, body): return html.unescape(re.sub(r"<[^>]*>", "", re.search(r'<ul class="steps">(.*?)</ul>', body, re.S)[1]))

    def test_the_field_is_there_whatever_is_chosen_and_no_form_chooses_an_agent(self):
        chosen = {"the home": {}, "new": {"view": "new"}, "work": {"view": "work"}, "needs": {"view": "needs"}, "done": {"view": "done"}, "an asking": {"ask": "example0"}, "nothing known": {"chosen": "nothing"}, "no asking known": {"ask": "nothing"},
                  **{kind: {"chosen": f"example-{kind}-0"} for kind in ("plan", "post", "pull")}}
        pages = {what: self.shown(**how) for what, how in chosen.items()} | {"no application named": ui.page(self.home, "t"), "the chief": ui.chief_page(self.home, "t", "example")}
        for what, body in pages.items():
            self.assertEqual(body.count('<form class="ask" method="post" action="/chief-ask"'), 1, what); form = re.search(r'<form class="ask" method="post" action="/chief-ask".*?</form>', body, re.S)[0]
            self.assertIn('<textarea name="text"', form, what); self.assertEqual(form.count('name="only" value="example"'), 1, what); self.assertNotIn("<select", body, what); self.assertNotIn('action="/ask"', body, what)
            self.assertEqual(body.count(f"<script>{ui.SCRIPT}</script>"), 1, what); self.assertNotIn("http-equiv", body, what); self.assertLess(body.index('role="main"'), body.index(form), what)
        for kind in ("plan", "post", "pull"): self.assertIn(f'name="about" value="example-{kind}-0"', pages[kind]); self.assertIn(f'name="about" value="example-{kind}-0"', self.shown(chosen=f"example-{kind}-0", change="no"))
        self.assertNotIn('name="about"', pages["new"])   # and asks about what is open, alone
    def test_the_conversation_begins_with_three_words_to_press_until_something_was_said(self):
        for body in (self.chat(),):
            self.assertIn("What should be done?", body); self.assertEqual(re.findall(r'<a class="chip" data-begin href="[^"]*">([^<]*)</a>', body), ["What needs me today?", "Fix something that is broken", "Plan a new feature"])
        words = lambda begin: re.search(r"<textarea[^>]*>\n(.*?)</textarea>", self.shown(view="new", begin=begin), re.S)[1]
        self.assertEqual([words(begin) for begin in ("1", "3", "4", "0", "-1", "x", "")], ["What needs me today?", "Plan a new feature", "", "", "", "", ""])
        turn = {"id": "one", "at": run.time.time(), "words": "What is it?", "about": None, "engine": "wise", "answer": "A shop.", "ended": "answered", "why": "", "ended_at": run.time.time()}
        chief.folder(self.home); chief.write(self.home, "example", [turn]); body = self.chat(); self.assertNotIn("What should be done?", body); self.assertIn('<iframe name="talk"', body)
        self.assertIn("What should be done?", self.chat("another"))   # each application's is its own
        body = self.shown(view="new"); self.assertIn("What do you want to achieve?", body); self.assertNotIn('<iframe name="talk"', body)   # a new task is no conversation
    def test_a_new_task_goes_to_the_planner_and_the_home_opens_on_what_needs_the_owner(self):
        self.assertIn('<input type="hidden" name="to" value="plan">', self.shown(view="new")); self.assertNotIn('name="to"', self.chat())
        for item in service.inbox(self.home, "example"):   # one after the other, as they stand on the left, also where no job plans
            first = self.entries(self.shown())["Needs you"][0][0]; self.assertIn(f'<a class="entry on" href="{html.escape(first)}">', self.shown())
            with unittest.mock.patch.object(ui, "planner", return_value=""): self.assertIn(f'<a class="entry on" href="{html.escape(first)}">', self.shown())
            self.close(item["id"])
        self.close("example-plan-0", "example-pull-0"); body = self.shown(); self.assertIn("What do you want to achieve?", body); self.assertIn('name="to" value="plan"', body)   # nothing asked is under way
        with unittest.mock.patch.object(ui, "planner", return_value=""): self.assertIn('<iframe name="talk"', self.shown())   # with no job that takes one, the chief is asked
    def test_an_asking_is_called_by_its_first_clause_and_a_short_one_whole(self):
        for words, name in (("review, test and improve the search so that : 1) it finds what is meant, 2) it is fast", "Review, test and improve the search"), ("asked 0", "asked 0"), ("one line\nand more", "one line"), ("a: " + "b" * 80, "a: " + "b" * 80), ("make the list shorter. It holds far too many things that nobody has read", "Make the list shorter"),
                            ("Shoplist: a page for a shared list of what to buy. Tick a thing and it is gone for everyone", "Shoplist: a page for a shared list of what to buy")): self.assertEqual(ui.short(words), name)
        words = "review, test and improve the search so that : 1) it finds what is meant, 2) it is fast"; asked = service.ask(self.home, "example", "plan", words, "the-owner")["reason"]
        body = self.shown(ask=asked); self.assertIn("<h2>Review, test and improve the search</h2>", body); self.assertIn(f'<summary>What you asked</summary><pre class="words">{words}</pre>', body)   # all of it is there
    def test_the_way_says_who_has_a_plan_and_that_one_is_built_while_others_wait(self):
        def way(need, who="you", group="needs", building=False, place=0):
            plans = tuple({"id": f"p{at}", "kind": "item", "status": status, "content": {}, **more} for at, (status, more) in enumerate(((run.WAITING, {"need": need}), (run.DONE, {}))))
            return ui.way_of(ui.Piece("t", group, place, who, "", "", {}, {"id": "a", "state": "done"}, plans, building))
        self.assertIn("<small>ready for you</small>", way({"yours": True}))
        with_chief = way({"yours": False, "chief": True}, "chief", "working", place=(0, 1)); self.assertIn("<small>with the chief</small>", with_chief); self.assertNotIn("ready for you", with_chief)
        built = way({"yours": False, "chief": True}, "fix", "working", True, (0, 1)); self.assertRegex(built, 'aria-current=step><strong>Build</strong><small>0 of 1 built'); self.assertNotIn("ready for you", built)
        self.assertIn("ready for you", way({"yours": True}, building=True))   # what needs the owner comes first
    def test_a_task_whose_change_was_sent_back_is_being_built_and_not_counted_as_built(self):
        plans = [{"id": f"p{at}", "kind": "item", "status": run.DONE, "made": at, "content": {"title": f"task {at}"}, "reason": ""} for at in (1, 2)]
        for words, built, state in (("", 1, "rejected"), (f"{service.SENT_BACK}: the file is lost", 0, "building"), (f"{service.HAD_AGAIN}: the file is lost", 0, "building")):
            change = {"id": "c1", "kind": "pull-request", "status": run.REJECTED, "made": 3, "content": {"title": "task 1", "for": "p1"}, "reason": words}
            one = ui.Piece("t", "working", (0, 1), "fix", "", "", {}, {"id": "a", "state": "done"}, (*plans, change), True)
            self.assertIn(f"<small>{built} of 2 built</small>", ui.way_of(one)); self.assertRegex(ui.tasks_of(one, [], None, {})[0], f"task 1</b><small>{state}</small>")
    def test_a_task_that_was_planned_anew_is_listed_once_where_the_old_one_stood(self):
        made = lambda id, title, at, **more: {"id": id, "kind": "item", "job": "planner", "status": run.DONE, "reason": "", "content": {"title": title}, "made": at, **more}
        items = [made("aaaaaaaa00", "first", 1, status=run.REPLACED, reason="item cccccccc takes its place"), made("bbbbbbbb00", "second", 2), made("cccccccc00", "first, better", 3)]
        drawn, shown = ui.tasks_of(types.SimpleNamespace(ask={"id": "a"}, items=items, building=False), [], None, {})
        self.assertEqual(re.findall(r"<b>(.*?)</b>", drawn), ["first, better", "second"]); self.assertEqual(shown, {one["id"] for one in items})
    def test_a_task_that_is_built_while_another_change_waits_is_of_the_same_work(self):
        self.keep("next-thing", "item", {"title": "next thing", "spec": "do `it`"}, run.DONE, "plan"); self.record(lambda st: st.note(run.state.action_id("example", "plan", "run", ["owner/example0"]), "made/next-thing", 1)); self.close("example-plan-0")
        with run.noted(self.home, "example", "fix"), unittest.mock.patch.object(service, "taker", lambda home, st, config, item: ("at work", "fix", "")):
            body = self.shown(ask="example0"); self.assertNotIn("Working", self.entries(body)); self.assertEqual([title for _, title, _ in self.entries(body)["Needs you"]].count("asked 0"), 1)
            self.assertRegex(body, r'<span class="dot busy"></span><b>next thing</b><small>building</small>'); self.assertIn("data-moving=yes", body)
        body = self.shown(ask="example0"); self.assertNotIn("<small>building</small>", body)
        body = self.shown(chosen="next-thing"); self.assertIn("<h3>The task</h3>", body); self.assertIn("do <code>it</code>", body)
    def test_a_change_is_headed_by_its_files_and_keeps_what_the_name_does_not_say(self):
        text = "diff --git a/one.py b/one.py\nindex 1..2 100644\n--- a/one.py\n+++ b/one.py\n@@ -1 +1 @@\n--- a/one.py\n+++ b/one.py\ndiff --git a/run.sh b/run.sh\nold mode 100644\nnew mode 100755\ndiff --git a/a.py b/b.py\nsimilarity index 90%\nrename from a.py\nrename to b.py\ndiff --git a/new.py b/new.py\nnew file mode 100755\nindex 0..1\n--- /dev/null\n+++ b/new.py\n@@ -0,0 +1 @@\n+x"
        told = re.sub(r"<[^>]*>", "\n", ui.changed(text)).split("\n"); told = [line for line in told if line]
        self.assertEqual(told, ["4 files ", "+2", " ", "−1", "one.py", " ", "+1", " ", "−1", "@@ -1 +1 @@", "--- a/one.py", "+++ b/one.py", "run.sh", "old mode 100644", "new mode 100755", "diff --git a/a.py b/b.py", "similarity index 90%", "rename from a.py", "rename to b.py", "new.py", " ", "+1", "new file mode 100755", "@@ -0,0 +1 @@", "+x"])   # a line of the file that looks like a heading stays
    def test_a_plan_of_several_tasks_is_answered_whole_and_shows_all_that_a_yes_is_to(self):
        self.close("example-pull-0"); self.keep("second", "item", {"title": "plan 0 too", "why": "it helps", "spec": "do it", "done": ["it is there"], "odd": {"kept": 1}}, run.WAITING, "plan"); self.record(lambda st: st.note(run.state.action_id("example", "plan", "run", ["owner/example0"]), "made/second", 1))
        body = self.shown(ask="example0"); self.assertEqual(body.count(">Approve and start</button>"), 1); self.assertNotIn("Build this task?", body); self.assertNotIn('name="about" value="example-plan-0"', body)
        for words in ("it helps", "do it", "<li>it is there</li>", "<dt>odd</dt>", "Request changes", 'action="/replan"'): self.assertIn(words, body)
        self.assertIn("Build this task?", self.shown(chosen="second"))   # one can still be answered by itself
        self.close("second"); body = self.shown(ask="example0"); self.assertIn('<ol class="tasks">', body); self.assertIn("Build this task?", body)   # the one that still waits
        asked = service.ask(self.home, "example", "plan", "two things", "the-owner")["reason"]
        for id in ("first-thing", "second-thing"): self.keep(id, "item", {"title": id}, run.DONE, "plan"); self.record(lambda st: st.note(run.state.action_id("example", "plan", "run", [f"owner/{asked}"]), f"made/{id}", 1))
        body = self.shown(ask=asked); self.assertIn('<ol class="tasks">', body)   # all approved: how they stand, and nothing that looks like one more question
        for words in ("Was this right?", 'action="/judge"', 'aria-current=true', "Withdraw"): self.assertNotIn(words, body)
        body = self.shown(chosen="second-thing"); self.assertIn("<summary>Rate this (optional)</summary>", body); self.assertLess(body.index("Rate this (optional)"), body.index("Was this right?")); self.assertIn("It approves nothing", body)   # one that is opened can be rated, folded and said for what it is
    def test_there_is_a_third_column_only_for_a_change_and_it_folds_and_opens_by_one_button(self):
        for how in ({"view": "new"}, {"view": "needs"}, {"view": "done"}, {"chosen": "example-plan-0"}, {"chosen": "example-post-0"}, {"chosen": "nothing"}):
            body = self.shown(**how); self.assertNotIn("<aside", body, how); self.assertNotIn("desk three", body, how); self.assertNotIn("No change to show", body, how)
        body = self.shown(chosen="example-pull-0"); self.assertEqual(body.count("<aside"), 1); self.assertIn('<div class="desk three">', body); self.assertIn("change-0.txt", body.split("<aside")[1])
        button = lambda body: re.findall(r'<a class="fold" href="([^"]*)" aria-label="The change" aria-expanded="(\w+)" title="([^"]*)">', body)
        self.assertEqual(button(body), [("/?only=example&amp;item=example-pull-0&amp;change=no", "true", "Fold away")]); self.assertNotIn("class=shut", body)   # also without the script
        body = self.shown(chosen="example-pull-0", change="no"); self.assertEqual(button(body), [("/?only=example&amp;item=example-pull-0", "false", "Show")]); self.assertIn('<aside aria-label="The change" class=shut>', body); self.assertIn("change-0.txt", body.split("<aside")[1])   # it is there, to open at once
        for words in ('classList.toggle("shut"', '"aria-expanded"', 'store("change")', "event.ctrlKey"): self.assertIn(words, ui.SCRIPT)
        for words in ('searchParams.delete("change") : next.searchParams.set("change", "no"); folds.href = next', "history.replaceState"): self.assertIn(words, ui.SCRIPT)   # a tab opened of it is as the button says
        self.assertIn("aside.shut pre", ui.STYLE)
        self.assertIn("change-0.txt", self.shown(ask="example0").split("<aside")[1])   # an asking is about the change that was made of it, while that is the owner's to answer
        self.close("example-plan-0", "example-pull-0"); self.assertIn("change-0.txt", self.shown(ask="example0").split("<aside")[1])   # and with nothing to answer too
        self.record(lambda st: st.edit_item("example-pull-0", st.item("example-pull-0")["content"] | {"branch": "nyx/gone"})); self.assertNotIn("<aside", self.shown(chosen="example-pull-0"))
    def test_an_asking_and_all_that_was_made_of_it_are_one_entry(self):
        body = self.shown(); needs = self.entries(body)["Needs you"]
        self.assertEqual([where for where, _, _ in needs].count("/?only=example&ask=example0"), 1); self.assertEqual({title for _, title, _ in needs if not title.startswith("New in")}, {"asked 0", "post 0"}); self.assertNotIn("example-plan-0", self.side(body)); self.assertNotIn("example-pull-0", self.side(body))
        asks = lambda: next(small for where, _, small in self.entries(self.shown())["Needs you"] if where.endswith("ask=example0")); self.assertRegex(asks(), "^Review this change and merge it yourself")   # the most important of its questions
        self.close("example-pull-0"); self.assertEqual(asks(), "Plan ready to approve")
        for how in ({"ask": "example0"}, {"chosen": "example-plan-0"}, {"chosen": "example-pull-0"}): self.assertIn('<a class="entry on" href="/?only=example&amp;ask=example0">', self.shown(**how), how)
        self.close("example-plan-0", "example-pull-0"); done = self.entries(self.shown())["Done"]; self.assertEqual([title for _, title, _ in done].count("asked 0"), 1); self.assertNotIn("plan 0", [title for _, title, _ in done])
        self.keep("aside", "item", {"title": "asked 0", "what": "task", "job": "plan", "input": "owner/example0", "why": "it failed"}, run.WAITING, nyx.MONITOR)   # the question of one that was set aside
        self.assertEqual([title for held in self.entries(self.shown()).values() for _, title, _ in held].count("asked 0"), 1); self.assertNotIn("item=aside", self.side(self.shown()))
    def test_a_finding_and_the_change_that_was_built_for_it_are_one_entry_too(self):
        self.keep("found", "item", {"title": "it is broken"}, run.DONE); self.keep("mended", "pull-request", {"title": "mend it", "for": "found"}, run.DONE, "fix")
        self.keep("a", "pull-request", {"title": "round", "for": "b"}, run.DONE, "fix"); self.keep("b", "pull-request", {"title": "and round", "for": "a"}, run.DONE, "fix")   # a circle ends
        done = self.entries(self.shown())["Done"]; self.assertIn(("/?only=example&item=mended", "it is broken"), [one[:2] for one in done]); self.assertNotIn("mend it", [title for _, title, _ in done])
    def test_each_group_is_there_only_when_it_holds_something_and_in_its_order(self):
        self.assertEqual(list(self.entries(self.shown())), ["Needs you", "Done"])   # the one held is of the asking that needs the owner
        asked = service.ask(self.home, "example", "plan", "one more thing", "the-owner")["reason"]; self.keep("later", "outbox", {"text": "for later"}, run.HELD, "post"); self.keep("to-build", "item", {"title": "a plan with its yes"}, run.DONE, "plan")
        for n in range(12): self.keep(f"old{n:02}", "report", {"title": f"report {n:02}"}, run.DONE)
        with run.noted(self.home, "example", "notes"):
            found = self.entries(self.shown()); self.assertEqual(list(found), ["Needs you", "Working", "Done"])
            (first, *line) = found["Working"]; self.assertEqual(first[:2], ("/?only=example&view=work&job=notes", "note what changed")); self.assertRegex(first[2], r"^notes · working since ")   # at work before what is next in line
            self.assertEqual({(where, title) for where, title, _ in line}, {(f"/?only=example&ask={asked}", "one more thing"), ("/?only=example&item=later", "for later"), ("/?only=example&item=to-build", "a plan with its yes")})
            self.assertIn("plan · next in line", [small for _, _, small in line]); self.assertIn("fix · next in line", [small for _, _, small in line])
        self.assertEqual([title for _, title, _ in found["Done"]], [f"report {n:02}" for n in range(11, 11 - ui.LATEST, -1)])
        more = re.search(r'<a class="" href="/\?only=example&amp;view=done">The other (\d+)</a>', self.shown()); every = re.findall(r"report \d\d", self.shown(view="done").split('role="main"')[1]); self.assertEqual(len(set(every)), 12); self.assertGreaterEqual(int(more[1]), 2)
        for item in service.inbox(self.home, "example"): service.reject(self.home, item["id"], "the-owner")
        self.assertNotIn("Needs you", self.entries(self.shown()))
    def test_a_job_at_work_on_no_piece_yet_opens_beside_the_chief(self):
        folder = self.home.data / "work/example"; folder.mkdir(parents=True, exist_ok=True); (folder / "notes-aaaaaaaaaa.log").write_text("of a run that died\n"); os.utime(folder / "notes-aaaaaaaaaa.log", (1, 1)); see = lambda job="notes": self.shown(view="work", job=job)
        with run.noted(self.home, "example", "notes"):
            body = see(); self.assertIn('<a class="entry on" href="/?only=example&amp;view=work&amp;job=notes">', body); self.assertIn("It is at work now.", body); self.assertIn("data-moving=yes", body)
            self.assertIn('action="/chief-ask"', body); self.assertNotIn('name="about"', body); self.assertNotIn('class="hood', body); self.assertIn("box=job%2Fnotes", body); self.assertNotIn("of a run that died", body)
            (folder / "notes-0123456789.log").write_text("reading <one.py>\n"); self.assertIn('<pre class="said live">reading &lt;one.py&gt;', see()); self.assertIn("live().scrollTop = live().scrollHeight", ui.SCRIPT)
        self.keep("fresh", "report", {"title": "what it found"}, run.DONE); self.record(lambda st: st.db.execute("update items set made = made + 9 where id = 'fresh'"))
        body = see().split('role="main"')[1]; self.assertIn("notes is not at work now", body); self.assertRegex(body, r'The newest thing it made: <a href="/\?only=example&amp;item=fresh">what it found</a>'); self.assertNotIn("data-moving=yes", body)
        body = see("<b>nobody</b>"); self.assertIn("It has made nothing yet.", body); self.assertNotIn("<b>nobody", body)
    def test_the_run_of_a_job_that_takes_up_an_asking_is_shown_as_that_asking(self):
        asked = service.ask(self.home, "example", "plan", "one more thing", "the-owner")["reason"]
        with run.noted(self.home, "example", "plan"): self.assertIn(f'<a class="entry on" href="/?only=example&amp;ask={asked}">', self.shown(view="work", job="plan"))
    def test_what_is_done_is_folded_away_with_its_number_until_it_is_asked_for(self):
        for n in range(8): self.keep(f"old{n}", "report", {"title": f"report {n}"}, run.DONE)
        fold = lambda **how: re.search(r'<details class="finished"( open)?><summary><h3>Done</h3><small>(\d+)</small></summary>(.*?)</details>', self.side(self.shown(**how)), re.S)
        shut = fold(); self.assertIsNone(shut[1]); self.assertGreaterEqual(int(shut[2]), 8); self.assertIn("report 7", shut[3]); self.assertIn("The other ", shut[3])   # as many as there are, not as many as are listed
        for how in ({"chosen": "old7"}, {"chosen": "old0"}, {"view": "done"}): self.assertEqual(fold(**how)[1], " open", how)   # what is open is never hidden
        for how in ({"view": "needs"}, {"ask": "example0"}, {"view": "new"}): self.assertIsNone(fold(**how)[1], how)
        self.assertNotIn("Needs you", shut[0])   # and what needs the owner never is folded
        self.assertIn('store(way) === "open"', ui.SCRIPT); self.assertIn('closest(".finished > summary")', ui.SCRIPT)
    def test_a_job_at_work_on_an_asking_is_that_asking_and_not_an_entry_of_its_own(self):
        asked = service.ask(self.home, "example", "plan", "one more thing", "the-owner")["reason"]
        with run.noted(self.home, "example", "plan"):
            ((where, title, small),) = [one for one in self.entries(self.shown())["Working"]]; self.assertEqual((where, title), (f"/?only=example&ask={asked}", "one more thing")); self.assertRegex(small, "^plan · working since ")
            body = self.shown(ask=asked); self.assertIn("data-moving=yes", body); self.assertIn("is reading the project and writing the plan · just begun", body)
            for body in (self.shown(ask="example0"), self.chat(), self.shown(view="new")): self.assertIn("data-moving=yes", body)   # whatever is open, its left column tells of it
    def test_an_entry_is_cut_by_the_style_and_whole_in_its_title(self):
        long = "a title that goes on " * 20; self.keep("long", "report", {"title": long}, run.DONE); body = self.shown(); self.assertIn(long, [title for _, title, _ in self.entries(body)["Done"]])
        self.assertIn(f'<b title="{long}">{ui.shortly(long, 56)}</b>', self.side(body)); self.assertLessEqual(len(ui.shortly(long, 56)), 56)
        self.assertIn("a.entry small { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }", ui.STYLE)
        for rule in re.findall(r"a\.entry b \{([^}]*)\}", ui.STYLE): self.assertNotRegex(rule, "line-clamp|ellipsis|nowrap|hidden")   # the title is cut by the program, behind a word
    def test_what_was_done_is_told_from_the_record_and_never_from_what_an_engine_wrote(self):
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text() + CRITIC); (self.app / ".nyx/jobs/critic.md").write_text("read it\n"); (self.app / ".nyx/cases/critic.toml").write_text(""); self.merge(self.app)
        self.assertEqual(run.applications(self.home)["example"].problems, []); run.record(self.home, app="example", job="critic", stage="review", result="done", count=2)
        content = {"title": "mend it", "summary": BOAST, "tests": "Totals: 1 passed, 2 failed.", "paths": ["one.py", "two.py", "three.py", "four.py"], "branch": "nyx/fix-0", "commit": "0" * 40}
        self.keep("pull", "pull-request", content, run.HELD, "fix"); self.record(lambda st: (st.made_with("pull", "coder", "a"), st.run_ended("example", "fix", True, 600.0)))
        run.record(self.home, app="example", job="fix", stage="guard", item="pull", kind="pull-request", result="allowed", reason=BOAST)
        body = self.shown(chosen="pull"); done = self.steps(body)
        for words in ("changed 4 files: one.py, two.py, three.py and 1 more · by fix, coder · its run took 10 min", "tested Totals: 1 passed, 2 failed. · by Nyx", "checked by critic: 2 found", "checked by Nyx's guard: allowed"): self.assertIn(words, done)
        self.assertNotIn(BOAST, done); self.assertLess(body.index("What its engine wrote"), body.index(BOAST)); self.assertLess(body.index("What its engine wrote"), body.index('class="steps"'))
        self.keep("claimed", "pull-request", {"title": "claims", "tests": "all passed", "paths": ["x.py"], "summary": BOAST}, run.HELD, "post"); done = self.steps(self.shown(chosen="claimed"))   # of a job that makes no pull request: nothing of it was measured
        for words in ("tested", "changed", "all passed", BOAST): self.assertNotIn(words, done)
        self.assertIn("proposed by post · how long is not known", done)   # what isn't known is said as that, never as 0
        self.record(lambda st: st.edit_item("pull", content | {"paths": None})); self.assertIn("changed which files can't be told", self.steps(self.shown(chosen="pull")))
    def test_a_long_text_of_an_asking_or_of_an_engine_is_folded_and_a_short_one_is_not(self):
        asked = service.ask(self.home, "example", "plan", "Do this\n" + "and that " * 200, "the-owner")["reason"]; body = self.shown(ask=asked); self.assertIn("<details><summary>What you asked</summary>", body); self.assertNotIn("What you asked", self.shown(ask="example0"))   # its title says all of it
        self.keep("long", "report", {"title": "long", "text": "so it went " * 200}, run.DONE); self.keep("short", "report", {"title": "short", "text": "so it went. " * 12}, run.DONE)
        self.assertIn("<details><summary>What its engine wrote</summary>", self.shown(chosen="long")); self.assertIn("<h3>What its engine wrote</h3>", self.shown(chosen="short"))
        self.keep("bare", "report", {"text": "so it was"}, run.DONE); self.assertNotIn("What its engine wrote", self.shown(chosen="bare"))   # its title says all of it
        self.close("example-plan-0"); (self.home.data / "logs/example").mkdir(parents=True, exist_ok=True); body = self.shown(ask="example0"); self.assertIn("<details><summary>What its engine said</summary>", body); self.assertIn("what it said", body)
    def test_the_question_of_a_piece_of_work_stands_first_with_its_buttons_and_its_history_last(self):
        self.close("example-pull-0"); body = self.shown(ask="example0"); places = [body.index(words) for words in ("<h2>asked 0</h2>", "Build this task?</h2>", 'action="/approve"', 'action="/reject"', "Technical details", "What was done", 'action="/chief-ask"')]; self.assertEqual(places, sorted(places))
        self.assertEqual(body.count("<h2>Build this task?</h2>"), 1)   # one question
    def test_what_was_done_is_folded_with_how_many_lines_it_has(self):
        many = [(at, "checked", f"line {at}") for at in range(1, 9)]
        with unittest.mock.patch.object(ui, "steps", lambda home, one: many): self.assertIn("<details><summary>What was done <small>8</small></summary>", self.shown(chosen="example-plan-0"))
        with unittest.mock.patch.object(ui, "steps", lambda home, one: []): self.assertNotIn("<summary>What was done", self.shown(chosen="example-plan-0"))
    def test_the_number_beside_nyx_is_on_every_page_and_of_every_application(self):
        header = lambda **how: re.search(r"<header>(.*?)</header>", ui.page(self.home, "t", **how), re.S)[1]; due = sum(one["need"]["yours"] for one in service.needs(self.home)); self.assertGreater(due, 2)
        for how in (*self.views().values(), {"view": "add"}, {"view": "done"}, {"view": "new"}, {"chosen": "nothing"}):
            self.assertRegex(header(**how), rf'^<a class="tab name" href="/[^"]*">Nyx</a><a class="tab due" href="/\?only=&amp;view=needs">{due} need you</a>', how)
        body = ui.page(self.home, "t", view="needs"); self.assertIn("example-post-0", body); self.assertIn("another-post-0", body)   # it leads to as many as it counts
        for item in service.inbox(self.home): service.reject(self.home, item["id"], "the-owner")
        for how in self.views().values(): self.assertNotIn("tab due", header(**how), how)
        with unittest.mock.patch.object(service, "needs", side_effect=OSError): self.assertIn('aria-label="What needs you is not known">?</a>', ui.bar(self.home, "t"))   # never 0
    def test_the_menu_of_the_others_says_what_needs_the_owner_there(self):
        body = self.side(self.shown()); self.assertIn("<summary>example</summary>", body); self.assertRegex(body, r'href="/\?only=another"[^>]*>.*?<span class="count">\d+</span>'); self.assertIn('href="/?only=another"', body)
        (self.home.config / "apps").write_text(f"{self.app}\n")
        for item in service.inbox(self.home, "another"): service.reject(self.home, item["id"], "the-owner")
        body = self.side(self.shown()); self.assertIn("<summary>example</summary>", body); self.assertIn("Open a project…</a>", body)
    def test_an_item_of_another_application_than_the_one_named_opens_that_ones_home(self):
        body = self.shown("example", chosen="another-post-0"); self.assertIn("Work of another", body); self.assertNotIn('href="/?only=example&amp;item', body); self.assertEqual(body.count('name="only" value="example"'), 0); self.assertIn('name="only" value="another"', body)
    def test_an_old_asking_opened_by_its_address_is_shown_however_many_are_newer(self):
        self.add("example", 31); self.assertIn("<h2>asked 0</h2>", self.shown(ask="example0"))
    def test_an_old_asking_and_its_plans_are_one_entry_however_many_are_newer(self):
        self.keep("second", "item", {"title": "plan 0 too", "spec": "do it"}, run.WAITING, "plan"); self.record(lambda st: st.note(run.state.action_id("example", "plan", "run", ["owner/example0"]), "made/second", 1))
        self.close("example-pull-0"); self.add("example", 31); needs = self.entries(self.shown())["Needs you"]
        self.assertEqual([where for where, title, _ in needs if title == "asked 0"], ["/?only=example&ask=example0"]); self.assertFalse({"plan 0", "plan 0 too"} & {title for _, title, _ in needs})
        self.assertIn("<h2>asked 0</h2>", self.shown(chosen="second"))
        self.record(lambda st: (st.ask("alone", "example", "plan", "nothing came", "the-owner"), st.saw("example", "plan", ["owner/alone"]), st.db.execute("update asks set at = 1000 where id = 'alone'")))
        body = self.shown(view="done").split('role="main"')[1]; self.assertIn("nothing came", body); self.assertIn("what was made of it is not known any more", body)   # its run's record is kept for a time only
        self.record(lambda st: st.db.execute("update asks set at = ? where id = 'alone'", (run.time.time(),))); self.assertIn("Nothing was made of it.", self.shown(ask="alone"))
    def test_the_field_under_an_asking_of_which_nothing_was_made_asks_about_that_asking(self):
        asked = service.ask(self.home, "example", "plan", "one more thing", "the-owner")["reason"]; about = lambda: self.assertIn(f'name="about" value="owner/{asked}"><p class="about"><span title="one more thing">About: one more thing</span>', self.shown(ask=asked))
        about()   # it waits
        with run.noted(self.home, "example", "plan"): about()
        self.record(lambda st: st.saw("example", "plan", [f"owner/{asked}"])); about()   # and it ended with nothing
        self.assertEqual(chief.open_item(self.home, "example", f"owner/{asked}")["asked"], "one more thing")
    def test_a_plan_that_only_a_job_that_builds_nothing_has_seen_is_next_in_line(self):
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text() + CRITIC.partition("\n")[2].replace('"fix"', '"plan"').replace("strong = true\n", "")); (self.app / ".nyx/jobs/critic.md").write_text("read it\n"); (self.app / ".nyx/cases/critic.toml").write_text(""); self.merge(self.app)
        self.assertEqual(run.applications(self.home)["example"].problems, []); self.keep("kept", "item", {"title": "a plan with its yes"}, run.DONE, "plan"); self.record(lambda st: st.saw("example", "critic", ["plan/kept"]))
        self.assertIn(("/?only=example&item=kept", "a plan with its yes", "fix · next in line"), self.entries(self.shown())["Working"])
        self.record(lambda st: st.saw("example", "fix", ["plan/kept"])); self.assertIn("a plan with its yes", [title for _, title, _ in self.entries(self.shown())["Done"]])   # the builder saw it, and nothing came of it
    def test_what_a_revision_changed_and_how_its_tests_ended_stand_at_the_revision(self):
        first = {"title": "mend it", "tests": "Totals: 1 passed, 1 failed", "paths": ["one.py"], "branch": "nyx/fix-0", "commit": "0" * 40}; base = "0" * 40
        self.keep("pull", "pull-request", first, run.HELD, "fix"); self.record(lambda st: (st.run_ended("example", "fix", True, 600.0), st.db.execute("update items set made = made - 60 where id = 'pull'")))
        self.assertIn("tested Totals: 1 passed, 1 failed · by Nyx", self.steps(self.shown(chosen="pull")))
        self.record(lambda st: (st.round_asked("pull", base, "chief", "chief:\nMend it."), st.round_made("pull", base, first | {"tests": "Totals: 2 passed, 0 failed", "paths": ["one.py", "two.py"], "commit": "1" * 40})))
        run.record(self.home, app="example", job="fix", stage="act", item="pull", kind="pull-request", result="changes asked", by="chief")
        def told():
            done = self.steps(self.shown(chosen="pull")); places = [done.index(words) for words in ("proposed by fix · its run took 10 min", "changes asked", "changed 2 files: one.py, two.py · the revised change", "tested Totals: 2 passed, 0 failed · the revised change")]
            self.assertEqual(places, sorted(places), done); self.assertEqual((done.count("tested"), done.count("changed "), done.count("its run took")), (1, 1, 1)); return done
        self.assertIn("the revised change, when is not known", told())   # it is not at the code host yet
        self.record(lambda st: st.round_pushed("pull", base)); self.assertNotIn("not known", told())   # Nyx died before the ledger had its line
        run.record(self.home, app="example", job="fix", stage="act", item="pull", kind="pull-request", result="revised", count=1); done = told(); self.assertNotIn("not known", done); self.assertRegex(done, r"the revised change · by Nyx\S* revised\s*$")
    def test_words_not_sent_are_kept_under_the_piece_of_work_whatever_is_made_of_it(self):
        piece = lambda body: re.search(r'<form class="ask"[^>]* data-piece="([^"]*)"', body)[1]
        asked = service.ask(self.home, "example", "plan", "one more thing", "the-owner")["reason"]; self.assertEqual(piece(self.shown(ask=asked)), f"ask/{asked}")
        for how in ({"ask": "example0"}, {"chosen": "example-plan-0"}, {"chosen": "example-pull-0"}): self.assertEqual(piece(self.shown(**how)), "ask/example0", how)
        self.assertEqual(piece(ui.chief_page(self.home, "t", "example", chief.open_item(self.home, "example", "example-pull-0"))), "ask/example0")
        self.keep("found", "item", {"title": "a crash", "spec": "mend it"}, run.DONE, "plan"); self.keep("built", "pull-request", {"title": "mended", "branch": "b", "for": "found"}, run.HELD, "fix")
        for id in ("found", "built"): self.assertEqual(piece(self.shown(chosen=id)), "item/found", id)
        self.assertNotIn("data-piece=\"", self.shown(view="new"))
        self.assertIn('!anew || before.includes(box.value) ? before : before + "\\n" + box.value', ui.SCRIPT)   # never one in the place of the other, and once: a page loaded again adds nothing
    def test_the_page_of_what_needs_the_owner_everywhere_says_whose_chief_is_asked_and_keeps_to_it(self):
        only = lambda body: re.search(r'action="/chief-ask".*?name="only" value="([^"]*)"', body, re.S)[1]; says = "To the chief of example"
        body = ui.page(self.home, "t", view="needs"); self.assertEqual(only(body), "example"); self.assertIn(says, body)
        self.close(*(one["id"] for one in service.needs(self.home) if one["app"] == "example")); body = ui.page(self.home, "t", view="needs"); self.assertEqual(only(body), "example"); self.assertIn("another-post-0", body)
        self.assertNotIn(says, self.shown(view="needs")); self.assertNotIn(says, self.shown())
    def test_what_an_engine_wrote_last_of_a_task_that_was_set_aside_stands_under_its_own_name(self):
        self.keep("aside", "item", {"title": "asked 0", "what": "task", "job": "plan", "input": "owner/example0", "why": f"{BOAST}; so it ended 3 times in a row with wise"}, run.WAITING, nyx.MONITOR)
        body = self.shown(chosen="aside"); theirs, nyxs = body.index("What its engine wrote last"), body.index("What Nyx found"); self.assertIn(BOAST, body[theirs:nyxs])
        found = body[nyxs:body.index("</article>")].split("<details")[0]; self.assertNotIn(BOAST, found); self.assertIn("it ended 3 times in a row with wise", found)
        self.assertIn("set aside by Nyx itself", self.steps(body)); self.assertNotIn("planned by Nyx itself", self.steps(body))
    def test_a_pull_request_of_which_it_is_not_known_whether_it_was_opened_is_under_way(self):
        self.close("example-plan-0", "example-post-0"); self.record(lambda st: st.set_item("example-pull-0", run.UNKNOWN, "no answer"))
        mine = {name: [small for _, title, small in held if title == "asked 0"] for name, held in self.entries(self.shown()).items()}
        self.assertEqual(mine.get("Done", []), []); self.assertIn("not known whether it was opened", mine["Working"][0])
    def test_an_asking_that_nobody_takes_up_is_not_under_way_and_says_why(self):
        asked = service.ask(self.home, "example", "plan", "one more thing", "the-owner")["reason"]; path = self.app / ".nyx/app.toml"; whole = path.read_text(); a, b = whole.split("[jobs.plan]", 1)
        def stands(): return {name: small for name, held in self.entries(self.shown()).items() for _, title, small in held if title == "one more thing"}
        self.assertEqual(stands(), {"Working": "plan · next in line"})
        path.write_text(a + "[jobs.plan]" + b.replace("enabled = true", "enabled = false", 1)); self.merge(self.app); self.assertEqual(stands(), {"Done": "plan · not taken: its job is switched off"})
        body = self.shown(ask=asked); self.assertIn("Not taken: its job is switched off.", body); self.assertNotIn("It waits for its agent", body)
        path.write_text(whole); self.merge(self.app); self.assertEqual(stands(), {"Working": "plan · next in line"})
    def test_a_new_asking_says_how_work_begins_and_where_there_is_no_chief_which_command_does_it(self):
        for body in (self.chat(), self.shown(view="new", begin="1")): body = html.unescape(body); self.assertIn('<code>nyx ask example plan "…"</code>', body)
        with unittest.mock.patch.object(chief, "standing", return_value={"state": "ready"}): self.assertNotIn("<code>nyx ask", self.shown(view="new", begin="1"))
        with unittest.mock.patch.object(service, "settings", return_value=None): self.assertNotIn("<code>nyx ask", ui.conversation(self.home, "example"))
    def test_a_survey_is_told_under_the_name_of_the_engine_that_wrote_it(self):
        self.keep("survey", "report", {"title": "Survey of example", "what": "a shop"}, run.DONE, service.SURVEY); said = self.steps(self.shown(chosen="survey")); self.assertIn("reported by an engine that is not known, in a survey", said)
        self.record(lambda st: st.made_with("survey", "small", "m1")); said = self.steps(self.shown(chosen="survey")); self.assertIn("reported by small, in a survey", said); self.assertNotIn("Nyx itself", said)
    def test_a_plan_is_next_in_line_with_the_builder_that_has_yet_to_see_it(self):
        path = self.app / ".nyx/app.toml"; text = path.read_text(); fix = "[jobs.fix]" + text.split("[jobs.fix]", 1)[1].split("\n[", 1)[0]; path.write_text(text + "\n" + fix.replace("[jobs.fix]", "[jobs.zfix]") + "\n")
        (self.app / ".nyx/jobs/zfix.md").write_text("do it\n"); (self.app / ".nyx/cases/zfix.toml").write_text(""); self.merge(self.app)
        self.keep("found", "item", {"title": "a crash", "spec": "mend it"}, run.DONE, "plan"); small = lambda: next(small for _, title, small in self.entries(self.shown())["Working"] if title == "a crash")
        self.assertEqual(small(), "fix · next in line"); self.record(lambda st: st.saw("example", "fix", ["plan/found"])); self.assertTrue(small().startswith("zfix"), small())
    def test_the_style_puts_the_change_under_the_work_and_makes_a_menu_of_the_left_column(self):
        wide, rest = ui.STYLE.split("@media (max-width: 1099px)"); middle, narrow = rest.split("@media (max-width: 699px)")
        self.assertIn(".desk { flex: 1; min-height: 0; display: grid; grid-template-columns: 264px minmax(0, 1fr); }", wide); self.assertIn(".desk aside { grid-column: 2;", middle); self.assertIn(".side nav { display: none; }", narrow); self.assertIn(".side > input:checked ~ nav { display: block; }", narrow)


if __name__ == "__main__":
    unittest.main()
