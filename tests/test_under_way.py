# SPDX-License-Identifier: AGPL-3.0-only
"""A pull request says which commit was tested and which one it was built on, and what else is under way in its files; it is said and holds nothing back."""
import contextlib, hashlib, io, pathlib, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, codehost, guard, nyx, drawing, run, service, session, ui
import test_codehost
from test_flow import analyst, coder

Fixture = type("Fixture", (test_codehost.Fixture,), {name: value for name, value in vars(test_codehost.CodeHost).items() if not name.startswith("test_") and name not in ("__dict__", "__weakref__")})   # its code host and its set-up, without its tests
FIRST, SECOND = (f"https://code.example/owner/example/pull/{number}" for number in (1, 2))


def another(app, job, brief, inputs):
    """In a model's place: the same failure in other words, so a second item, and a second pull request for the same file."""
    return [{"kind": "item", "content": {"summary": "fixed.txt is still missing", "command": "test -f fixed.txt"}}] if job == "finder" else []


def says(app, job, brief, inputs, folder):
    """A coding engine that does the task, and adds a line for each revision it is asked for."""
    if "A reviewer of the application asked for changes" not in brief: return coder(app, job, brief, inputs, folder)
    with (pathlib.Path(folder) / "fixed.txt").open("a") as file: file.write("and why\n")
    return "said why"


class UnderWay(Fixture):
    def record(self, do):
        st = self.home.state()
        try: return do(st)
        finally: st.db.close()
    def now(self, id): return service.item(self.home, id, shares=True)
    def told(self, id): return self.now(id).get("shares_told", [])
    def sharing(self, id):
        found = self.record(lambda st: run.sharing(st, run.applications(self.home)["example"], st.item(id)))
        with drawing.of(self.home) as drawn:   # a page that is being drawn asks for all of them at once, and says the same
            st = drawn.state(); self.assertEqual(run.sharing(st, run.applications(drawn)["example"], st.item(id), drawn), found)
        return found
    def second(self):
        """A second pull request that changes the same file as the one there is: its item."""
        before = {one["id"] for one in self.state_items()}
        self.again({"plain": another, "coder": coder}); (item,) = [one for one in self.state_items() if one["kind"] == "pull-request" and one["id"] not in before]
        return item
    def commit_of(self, *files):
        """A commit in the checkout, on the main branch as it is, that changes these files."""
        self.git("checkout", "-q", "--detach", "origin/main")
        for file in files: (self.app / file).write_text("changed\n")
        self.git("add", "-A"); self.git("commit", "-qm", "a change"); commit = run.git(self.app, "rev-parse", "HEAD"); self.git("checkout", "-q", "main")
        return commit
    def kept(self, name, commit, app="example", status="held", ref=None, **more):
        """A proposed pull request in Nyx's record: its id."""
        id = hashlib.sha256(name.encode()).hexdigest()
        def keep(st): st.add_item(id, app, "fix", "pull-request", {"title": name, "branch": f"nyx/fix-{name}", "commit": commit, **more}, ()); st.set_item(id, status, "", ref)
        self.record(keep)
        return id

    def test_the_text_names_the_commit_that_was_tested_and_the_one_it_was_built_on(self):
        main = run.git(self.app, "rev-parse", "origin/main"); content, body = self.proposal()["content"], self.host.pulls[0]["body"]
        self.assertIn(f"\n\nThe tests were run on commit {content['tested'][:12]}. The change was built on commit {content['base'][:12]} of the main branch.\n\nProposed by Nyx", body)
        self.assertEqual((content["tested"], content["base"]), (content["commit"], main)); self.assertNotIn("Also under way", body)
        (self.app / "newer.txt").write_text("x\n"); self.commit("the main branch goes on"); self.assertNotEqual(run.git(self.app, "rev-parse", "origin/main"), main)
        self.assertEqual(run.git(self.app, "merge-base", "origin/main", content["commit"]), content["base"])
    def test_where_no_tests_may_run_none_are_said_to_have_run_on_a_commit(self):
        run.cycle(self.home, {"plain": analyst}); host = self.home.config / "host.toml"; host.write_text(host.read_text().replace('tests = "open"\n', ""))
        run.cycle(self.home, {"plain": analyst, "coder": coder}); (pull,) = self.host.pulls; (item,) = [one for one in self.state_items() if one["kind"] == "pull-request"]
        self.assertEqual(item["content"]["tested"], ""); self.assertNotIn("The tests were run on commit", pull["body"]); self.assertIn(f"\n\nThe change was built on commit {item['content']['base'][:12]} of the main branch.", pull["body"])
        self.assertEqual(codehost.built_on({"tests": "2 passed", "commit": "a" * 40}), "")
        self.assertEqual(codehost.built_on({"tested": "a" * 40, "base": ""}), f"\n\nThe tests were run on commit {'a' * 12}.")
    def test_where_no_test_ran_none_are_said_to_have_run_on_a_commit(self):
        listed = 'on_commit = ["test -f fixed.txt", "echo all good"]'
        for name, old, new, said in (("none is listed", listed, "on_commit = []", "No command is listed, so nothing ran."),
                                     ("none could run", listed, 'on_commit = ["no-such-program-here"]', "1 skipped: could not run."),
                                     ("the application was not made ready", "prepare = []", 'prepare = ["exit 3"]', "2 skipped: could not run")):
            with self.subTest(name):
                self.tearDown(); self.doCleanups(); self.setUp()
                run.cycle(self.home, {"plain": analyst}); self.settings(old, new)   # the item was made while the tests still ran: without it there is nothing to change
                run.cycle(self.home, {"plain": analyst, "coder": coder}); (pull,) = self.host.pulls; (item,) = [one for one in self.state_items() if one["kind"] == "pull-request"]
                self.assertIn(said, pull["body"]); self.assertEqual(item["content"]["tested"], ""); self.assertNotIn("The tests were run on commit", pull["body"])
                self.assertIn(f"\n\nThe change was built on commit {item['content']['base'][:12]} of the main branch.", pull["body"])
    def test_where_one_command_ran_and_another_could_not_the_commit_is_named(self):
        self.settings('"echo all good"', '"no-such-program-here"'); content = self.proposal()["content"]
        self.assertIn("1 skipped: could not run.", content["tests"]); self.assertEqual(content["tested"], content["commit"])
    def test_a_revision_on_which_no_test_ran_names_no_commit_for_them(self):
        first = self.proposal(); asked = first["content"]["commit"]; self.settings("prepare = []", 'prepare = ["exit 3"]')
        def review(home, application, item, host): return {"head": item["content"]["commit"], "asked": [{"by": "chief", "text": "Say why.", "ids": [1]}] if item["content"]["commit"] == asked else []}
        with unittest.mock.patch.object(codehost, "review", review): self.flow(says)
        content = self.now(first["id"])["content"]; (said,) = self.host.said
        self.assertNotEqual(content["commit"], asked); self.assertEqual(content["tested"], ""); self.assertNotIn("The tests were run on commit", said)
        self.assertIn(f"\n\nThe change was built on commit {content['base'][:12]} of the main branch.", said)
    def test_a_revision_names_its_own_commit(self):
        first = self.proposal(); branch, asked = first["content"]["branch"], first["content"]["commit"]
        def review(home, application, item, host):
            head = subprocess.run(["git", "-C", str(self.bare), "rev-parse", branch], check=True, capture_output=True, text=True).stdout.strip()
            return {"head": head, "asked": [{"by": "chief", "text": "Say why.", "ids": [1]}] if head == asked else []}
        with unittest.mock.patch.object(codehost, "review", review): self.flow(says)
        content = self.now(first["id"])["content"]; (said,) = self.host.said
        self.assertNotEqual(content["commit"], asked); self.assertEqual((content["tested"], content["base"]), (content["commit"], first["content"]["base"]))
        self.assertIn(f"The tests were run on commit {content['commit'][:12]}. The change was built on commit {content['base'][:12]} of the main branch.\n\n<!-- nyx:", said); self.assertNotIn(asked[:12], said); self.assertNotIn("Also under way", said)
    def test_two_that_change_the_same_file_are_named_to_each_other(self):
        one, two = self.kept("one", self.commit_of("a.md", "b.py", "c.py")), self.kept("two", self.commit_of("a.md", "b.py", "d.py"), ref=SECOND)
        self.assertEqual(self.sharing(one), [{"id": two, "ref": SECOND, "status": "held", "paths": ["a.md", "b.py"]}]); self.assertEqual(self.sharing(two), [{"id": one, "ref": "", "status": "held", "paths": ["a.md", "b.py"]}])
        self.assertEqual(self.told(one), [f'Also under way: {SECOND}. It changes these files too: "a.md", "b.py".']); self.assertEqual(self.told(two), [f'Also under way: item {one[:8]}, not opened yet. It changes these files too: "a.md", "b.py".'])
        self.record(lambda st: st.set_item(one, "unknown", "")); self.assertEqual(self.told(two), [f'Also under way: item {one[:8]}. It changes these files too: "a.md", "b.py".'])   # whether it was opened can't be told
    def test_documents_alone_are_not_named(self):
        for number, name in enumerate(("a.md", "A.MD")):
            with self.subTest(name):
                one, _ = self.kept(f"one{number}", self.commit_of(name, f"{number}b.py")), self.kept(f"two{number}", self.commit_of(name, f"{number}c.py")); self.assertEqual(self.sharing(one), [])
    def test_only_open_ones_of_the_same_application_are_named_and_by_what_git_says(self):
        commit = self.commit_of("b.py"); one = self.kept("one", commit)
        self.kept("elsewhere", commit, app="other"); self.kept("merged", commit, status="done"); self.kept("turned-down", commit, status="rejected")
        closed = self.kept("closed", commit); self.record(lambda st: st.say(f"closed/{closed}", SECOND)); self.assertEqual(self.sharing(one), [])
        self.assertEqual(self.sharing(closed), [])
        self.kept("false", self.commit_of("c.py"), paths=["b.py"]); self.assertEqual(self.sharing(one), [])
        hidden = self.kept("hidden", self.commit_of("b.py", "e.py"), paths=["e.py"]); self.assertEqual([(found["id"], found["paths"]) for found in self.sharing(one)], [(hidden, ["b.py"])])
        self.record(lambda st: st.set_item(one, "done", "")); self.assertEqual(self.sharing(one), [])
    def test_a_commit_that_cant_be_read_is_said_to_be_unknown(self):
        one = self.kept("one", self.commit_of("b.py"))
        for number, commit in enumerate(("f" * 40, "--output=x", None)):
            with self.subTest(commit):
                lost = self.kept(f"lost{number}", commit); (found,) = self.sharing(one); self.assertEqual((found["id"], found["paths"]), (lost, None)); self.assertIsNone(self.sharing(lost)[0]["paths"])
                self.assertEqual(self.told(one), [f"Also under way: item {lost[:8]}, not opened yet. Whether it changes the same files can't be told."]); self.record(lambda st: st.set_item(lost, "done", ""))
    def test_the_second_ones_text_names_the_first_and_the_firsts_text_stays(self):
        first = self.proposal(); text = self.host.pulls[0]["body"]; self.assertNotIn("shares", first); second = self.second(); self.assertEqual(second["ref"], SECOND)
        self.assertIn(f'of the main branch.\n\nAlso under way: {FIRST}. It changes these files too: `fixed.txt`.\n\nProposed by Nyx', self.host.pulls[1]["body"])
        self.assertEqual(self.host.made("PATCH"), []); self.assertEqual(self.host.pulls[0]["body"], text)
        found = self.now(first["id"]); self.assertEqual(found["shares"], [{"id": second["id"], "ref": SECOND, "status": "held", "paths": ["fixed.txt"]}]); (line,) = found["shares_told"]; self.assertIn(SECOND, line)
        out, card = io.StringIO(), []
        with contextlib.redirect_stdout(out): nyx.show(self.home, found)
        session.card(self.home, found, card.append)
        self.assertIn(f"  {line}\n", out.getvalue()); self.assertIn(f"  {line}", card); self.assertIn(f"<p>{ui.e(line)}</p>", ui.whole(self.home, "t", found))
        answer = api.answer(self.home, f"/items/{first['id']}", {})["item"]; self.assertEqual((answer["shares"], answer["shares_told"]), (found["shares"], [line]))
        self.host.pulls[1]["state"] = "closed"; run.cycle(self.home, {"plain": another, "coder": coder})
        self.assertEqual(self.now(second["id"])["status"], "rejected"); self.assertNotIn("shares", self.now(first["id"])); self.assertNotIn("shares_told", self.now(first["id"]))
    def test_a_path_is_written_so_that_a_code_host_reads_no_mark_and_no_name_in_it(self):
        self.assertEqual([run.as_code(path) for path in ("pkg/__init__.py", "@types/node.ts", "a`b.py", "a\nb")], ["`pkg/__init__.py`", "`@types/node.ts`", "`` a`b.py ``", "`a?b`"])
        found = [{"id": "x" * 20, "ref": SECOND, "status": "held", "paths": ["pkg/__init__.py"]}]
        self.assertIn("too: `pkg/__init__.py`.", run.sharing_words(found, run.as_code)[0]); self.assertIn('too: "pkg/__init__.py".', run.sharing_words(found)[0])
    def test_git_is_asked_once_for_a_change_and_only_for_a_view_that_shows_it(self):
        run.touches.cache_clear(); one = self.kept("one", self.commit_of("b.py")); real, asked = subprocess.run, []
        for number in range(6): self.kept(f"more{number}", self.commit_of("b.py", f"{number}.py"))
        def ran(args, *more, **how): asked.append("diff" in args and "--name-only" in args); return real(args, *more, **how)
        with unittest.mock.patch.object(subprocess, "run", ran):
            service.item(self.home, one); self.assertEqual(sum(asked), 0)
            self.assertEqual(len(self.told(one)), 6); self.assertEqual(sum(asked), 7); self.told(one); self.assertEqual(sum(asked), 7)
    def test_a_git_that_does_not_answer_is_said_to_be_unknown(self):
        run.touches.cache_clear(); one, _ = self.kept("one", self.commit_of("b.py")), self.kept("two", self.commit_of("b.py", "c.py")); real = subprocess.run
        def ran(args, *more, **how):
            if "diff" in args and "--name-only" in args: self.assertEqual(how["timeout"], run.SLOW); raise subprocess.TimeoutExpired(args, run.SLOW)
            return real(args, *more, **how)
        with unittest.mock.patch.object(subprocess, "run", ran): self.assertIn("can't be told", self.told(one)[0])
        self.assertIn('"b.py"', self.told(one)[0])   # not kept: the next look asks again
    def test_ten_are_named_and_then_how_many_more(self):
        commit = self.commit_of("b.py"); one = self.kept("one", commit)
        for number in range(12): self.kept(f"more{number}", commit)
        told = self.told(one); self.assertEqual(len(told), 11); self.assertTrue(all(line.startswith("Also under way: ") for line in told[:10])); self.assertEqual(told[10], "2 more are not listed here."); self.assertEqual(len(self.now(one)["shares"]), 12)
    def test_a_name_that_holds_an_email_address_is_not_written_out(self):
        name = "someone" + "@" + "customer.example"; commit = self.commit_of(name); one, _ = self.kept("one", commit), self.kept("two", commit)
        (line,) = self.told(one); self.assertTrue(line.endswith(f"It changes these files too: {run.listed([name])}.")); self.assertNotIn(name, line)
    def test_an_answer_that_was_lost_opens_no_second_one_and_the_text_stays(self):
        first, ask = self.proposal(), codehost.ask
        def lost(table, token, method, path, body=None):
            found = ask(table, token, method, path, body)
            return (500, None) if method == "POST" else found
        with unittest.mock.patch.object(codehost, "ask", lost): second = self.second()
        self.assertEqual(second["status"], "unknown"); text = self.host.pulls[1]["body"]; self.assertIn(f"Also under way: {FIRST}.", text); self.assertIn(f"Also under way: item {second['id'][:8]}. ", self.told(first["id"])[0])
        run.cycle(self.home, {"plain": another, "coder": coder}); found = self.now(second["id"]); self.assertEqual((found["status"], found["ref"]), ("held", SECOND))
        self.assertEqual(len(self.host.pulls), 2); self.assertEqual(len(self.host.made("POST")), 2); self.assertEqual(self.host.made("PATCH"), []); self.assertEqual(self.host.pulls[1]["body"], text)
    def test_under_a_stop_nothing_is_opened_and_the_view_says_it_all_the_same(self):
        commit = self.commit_of("b.py"); one, two = self.kept("one", commit), self.kept("two", commit); (self.home.config / "STOP").touch()
        run.cycle(self.home, {"plain": analyst, "coder": coder}); self.assertEqual(self.host.made("POST"), []); self.assertEqual(self.there(), []); self.assertIn(f"item {two[:8]}, not opened yet", self.told(one)[0])
    def test_with_settings_that_cant_be_read_the_item_is_shown_without_it(self):
        commit = self.commit_of("b.py"); one = self.kept("one", commit); self.kept("two", commit); self.assertTrue(self.told(one))
        (self.app / ".nyx/app.toml").write_text("name = [\n"); self.commit("broken settings")
        found = self.now(one); self.assertEqual(found["id"], one); self.assertNotIn("shares", found); self.assertNotIn("shares_told", found)
    def test_it_changes_neither_the_state_nor_what_the_guard_says(self):
        id = self.proposal()["id"]
        def decided(st):
            application = run.applications(self.home)["example"]; action, now = run.question(self.home, st, application, st.item(id))
            return guard.decide(action, application.config, now), st.item(id)
        before = self.record(decided); self.assertTrue(before[0].allowed); self.kept("two", self.commit_of("fixed.txt")); self.assertEqual(len(self.sharing(id)), 1); self.assertEqual(self.record(decided), before)


if __name__ == "__main__":
    unittest.main()
