# SPDX-License-Identifier: AGPL-3.0-only
"""A finished change that waits for a place among the open pull requests is opened once one of those was merged or closed, also while a cycle builds: once, by the guard, and never past the limit."""
import copy, html, os, pathlib, shutil, subprocess, sys, threading, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, codehost, ledger, run, service, session, state, ui
import test_again, test_codehost
from test_cut_short_anywhere import killed_at
from test_flow import coder

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_codehost.CodeHost).items() if not name.startswith("test_")} | {name: getattr(test_codehost.CodeHost, name) for name in dir(test_codehost.CodeHost) if name in ("commit", "git", "flow", "settings", "happened", "branches", "state_items", "tearDown")})


class PlaceFree(Fixture):
    def setUp(self):
        test_codehost.CodeHost.setUp(self); self.settings("[jobs.finder]", "[limits]\nopen_pull_requests = 1\n[jobs.finder]")
        self.flow(coder); (self.first,) = self.pulls(); self.second = self.another("a second failure"); self.assertEqual(self.reason(self.first).split(" at ")[0], "open for the authority"); self.assertEqual(self.reason(self.second), "open pull requests: 1 of 1")
    command = test_again.Again.command
    def pulls(self): return sorted((one for one in self.state_items() if one["kind"] == "pull-request"), key=lambda one: (one["made"], one["id"]))
    def another(self, words):
        known = {one["id"] for one in self.pulls()}; (self.app / "note.txt").write_text(words); self.commit("next"); self.git("checkout", "-q", "--detach", "origin/main")
        run.cycle(self.home, {"plain": lambda app, job, brief, inputs: [{"kind": "item", "content": {"summary": words}}] if job == "finder" else [], "coder": coder})
        (new,) = [one for one in self.pulls() if one["id"] not in known]; return new
    def now(self, one): return next(each for each in self.pulls() if each["id"] == one["id"])
    def reason(self, one): return self.now(one)["reason"]
    def waits(self, *those):
        for one in those: self.assertEqual((self.now(one)["status"], self.now(one)["ref"]), ("held", None)); self.assertTrue(self.reason(one).startswith("open pull requests: "), self.reason(one))
    def ended(self, how="merged"): self.host.pulls[0].update({"state": "closed"} | ({"merged_at": "2030-01-01T00:00:00Z"} if how == "merged" else {}))
    def open_there(self): return [one["head"] for one in self.host.pulls if one["state"] == "open"]
    def places(self): return run.places(self.home, "example")

    def test_it_is_opened_while_a_cycle_builds_once_the_first_was_merged_or_closed(self):
        for how, status in (("merged", run.DONE), ("closed", run.REJECTED)):
            with self.subTest(how):
                if how == "closed": self.tearDown(); self.doCleanups(); self.setUp()
                self.ended(how)
                with state.working(self.home.data, "example"): ((app, job, said),) = self.places()   # as a cycle that builds holds it
                self.assertEqual((app, job, self.now(self.first)["status"]), ("example", "fix", status)); self.assertIn("open for the authority at https://code.example/owner/example/pull/2", said)
                self.assertEqual(self.open_there(), [self.second["content"]["branch"]]); self.assertEqual(self.places(), []); self.assertEqual(len(self.host.made("POST")), 2)
    def test_while_the_first_is_open_or_the_code_host_gives_no_answer_it_waits(self):
        self.assertEqual(self.places(), []); self.waits(self.second)
        self.ended()
        with unittest.mock.patch.object(codehost, "pulls", return_value=None): self.assertEqual(self.places(), [])
        self.waits(self.second); self.assertEqual(self.now(self.first)["status"], "held"); self.assertEqual(len(self.host.made("POST")), 1)
    def test_a_place_taken_meanwhile_is_not_used_twice(self):
        self.ended(); real = codehost.standing
        def taken(home, application, item):
            stands, st = real(home, application, item), home.state()
            st.add_item("older", "example", "fix", "pull-request", {"branch": "nyx/fix-older"}, ()); st.set_item("older", run.HELD, "open", "https://code.example/pull/9"); st.db.execute("update items set made = 1 where id = 'older'"); st.db.close()
            return stands
        with unittest.mock.patch.object(codehost, "standing", taken): self.assertEqual(self.places(), [])
        self.assertEqual(self.now(self.first)["status"], run.DONE); self.waits(self.second); self.assertEqual(len(self.host.made("POST")), 1)
    def test_of_two_that_wait_the_older_has_the_one_place(self):
        third = self.another("a third failure"); self.ended(); self.assertEqual(len(self.places()), 1)
        self.assertIn("open for the authority", self.reason(self.second)); self.waits(third); self.assertEqual(self.places(), []); self.assertEqual(len(self.open_there()), 1)
    def test_with_none_that_waits_for_a_place_nothing_is_fetched_or_asked(self):
        never = lambda name, module: unittest.mock.patch.object(module, name, side_effect=AssertionError(name)); st = self.home.state()
        try:
            for reason, ref in (("no key is kept for it", None), ("open pull requests: 1 of 1", "https://code.example/pull/2")):
                st.set_item(self.second["id"], run.HELD, reason, ref)
                with never("main_ref", run), never("standing", codehost), never("ask", codehost): self.assertEqual(self.places(), [])
        finally: st.db.close()
    def test_under_a_stop_nothing_is_opened_also_where_it_comes_while_the_code_host_is_asked(self):
        self.ended(); service.stop(self.home, "the-owner"); self.host.asked.clear(); self.assertEqual(self.places(), []); self.assertEqual(self.host.asked, []); service.resume(self.home, "the-owner"); real = codehost.standing
        def halted(*given): self.home.stop_file.write_text(""); return real(*given)
        with unittest.mock.patch.object(codehost, "standing", halted): self.assertEqual(self.places(), [])
        self.waits(self.second); self.assertEqual(self.now(self.first)["status"], "held"); self.home.stop_file.unlink(); self.assertEqual(len(self.places()), 1)
    def test_with_settings_that_cant_be_read_and_a_main_branch_that_cant_be_fetched_nothing_is_opened(self):
        self.ended(); host = self.home.config / "host.toml"; kept = host.read_text(); host.write_text("owner = "); self.assertEqual(self.places(), []); host.write_text(kept)
        with unittest.mock.patch.object(run, "main_ref", lambda path, fetch, real=run.main_ref: (real(path, False)[0], not fetch)): self.assertEqual(self.places(), [])
        self.waits(self.second); self.assertEqual(self.now(self.first)["status"], "held"); path = self.app / ".nyx/app.toml"; kept = path.read_text(); path.write_text("name = "); self.commit("broken"); self.assertEqual(self.places(), []); self.waits(self.second)
        path.write_text(kept); self.commit("whole"); self.assertEqual(len(self.places()), 1)
    def test_the_cycle_and_two_looks_at_once_open_it_once_and_never_more_than_one(self):
        third, self.most = self.another("a third failure"), 0; self.ended(); real, failed, start = codehost.open, [], threading.Barrier(3)
        def opened(*given): came = real(*given); self.most = max(self.most, len(self.open_there())); return came
        def at_once(do):
            start.wait(30)
            try: do()
            except BaseException as error: failed.append(error)
        cycle = lambda: run.cycle(self.home, {"plain": lambda *given: [], "coder": coder})
        with unittest.mock.patch.object(codehost, "open", opened), unittest.mock.patch.object(state, "WAIT", 10):   # as long as a program really waits
            beside = [threading.Thread(target=at_once, args=(do,)) for do in (self.places, self.places, cycle)]
            for one in beside: one.start()
            for one in beside: one.join(120)
        self.assertEqual((failed, self.most, len(self.host.made("POST"))), ([], 1, 2)); self.assertEqual(self.open_there(), [self.second["content"]["branch"]]); self.waits(third)
    @unittest.skipUnless(hasattr(os, "fork"), "needs os.fork: a program is killed in the middle of its work")
    def test_killed_at_any_moment_it_is_opened_once_by_the_next_look(self):
        """Killed at each write, and before and after each word to the code host and each push; the record, the repositories and the code host are put back each time."""
        third = self.another("a third failure"); self.ended(); folders = {"data": self.home.data, "app": self.app, "bare": self.bare}; before = copy.deepcopy(self.host.pulls); seen, n = set(), 1
        for name, folder in folders.items(): shutil.copytree(folder, self.root / "kept" / name, symlinks=True)
        while killed_at(n, self.places, ((codehost, "ask"), (codehost, "push"), (codehost, "open"))):
            with self.subTest(point=n):
                seen.add((len(self.open_there()), self.now(self.second)["ref"] is not None)); self.assertLessEqual(len(self.open_there()), 1); self.places()
                self.assertIn("open for the authority", self.reason(self.second)); self.assertEqual(self.open_there(), [self.second["content"]["branch"]]); self.assertEqual(len(self.host.pulls), 2); self.waits(third); self.assertEqual(ledger.verify(self.home.ledger), [])
            for name, folder in folders.items(): shutil.rmtree(folder); shutil.copytree(self.root / "kept" / name, folder, symlinks=True)
            self.host.pulls[:] = copy.deepcopy(before); n += 1
        self.assertLessEqual({(0, False), (1, False)}, seen)   # before it was opened, and between that and the record of it
    def test_it_is_said_the_same_everywhere(self):
        self.ended(); self.places(); reason = self.reason(self.second); short = self.second["id"][:8]
        self.assertEqual(service.item(self.home, self.second["id"])["reason"], reason); self.assertIn(reason, [one["reason"] for one in service.inbox(self.home)])
        self.assertIn(reason, self.command("show", short)[1]); self.assertIn(html.escape(reason), ui.whole(self.home, "token", service.item(self.home, self.second["id"])))
        self.assertEqual(api.answer(self.home, f"/items/{self.second['id']}", {})["item"]["reason"], reason); said = []; session.Session(self.home, lambda *_: "", said.append, None).plain(["show", short], ""); self.assertIn(reason, "\n".join(said))
    def test_the_command_says_what_was_opened(self):
        self.ended(); code, said = self.command("run", "--places", "example"); self.assertEqual(code, 0); self.assertRegex(said, r"^example +fix +held: open for the authority at ")
        self.assertEqual(self.command("run", "--places", "example"), (0, "")); self.assertEqual(self.command("run", "--places", "nothing"), (0, ""))


if __name__ == "__main__":
    unittest.main()
