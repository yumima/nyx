# SPDX-License-Identifier: AGPL-3.0-only
"""While Nyx is running, what a person asks in a terminal, in the session or on the page is done beside the cycle that builds: once, whoever takes it up, and kept where it could not be done."""
import contextlib, io, os, pathlib, re, signal, sys, threading, time, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, engines, nyx, ops, run, service, session, state, ui
import test_asked_at_once
from browser import Browser


class Beside(test_asked_at_once.AtOnce):
    def setUp(self):
        super().setUp(); self.free = []; self.engine = self.planning
        held = unittest.mock.patch.object(engines, "available", lambda *_: {"plain": lambda *given: self.engine(*given)}); held.start(); self.addCleanup(held.stop)
        for name, value in {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}.items():   # once for all: the commands below run beside each other
            held = unittest.mock.patch.dict(os.environ, {name: value}); held.start(); self.addCleanup(held.stop)
        held = unittest.mock.patch.object(signal, "signal", lambda *_: None); held.start(); self.addCleanup(held.stop)   # some of them are run in a thread, which may set none
    def running(self): mark = state.marked(self.home.data, "loop", ops.program()); self.addCleanup(mark.close); return mark
    def planning(self, *given):
        """The planner's engine, which looks whether a builder could take up the application now."""
        try:
            with state.working(self.home.data, "example"): self.free.append(True)
        except state.Busy: self.free.append(False)
        return self.plan(*given)
    def typed(self, *words):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): code = nyx.main(list(words))
        return code, out.getvalue()
    def asks(self, words="a thing", job="plan"): return self.typed("ask", "example", job, words)
    def until(self, what):
        end = time.monotonic() + 30
        while not what(): self.assertLess(time.monotonic(), end); time.sleep(0.01)
    def fails(self, *given): self.asked.append(1); raise engines.Failed("the model answered 503")

    def test_where_nyx_is_running_the_builder_keeps_its_right_and_what_was_made_is_shown(self):
        self.running(); code, said = self.asks(); self.assertEqual((code, self.free), (0, [True])); (made,) = [one for one in self.state_items() if one["job"] == "plan"]; self.assertIn(f"{made['id'][:8]}  plan 1\n", said)
        with state.working(self.home.data, "example"): code, said = self.asks("another")   # held for the whole of it, as by a cycle that builds
        self.assertEqual((code, self.free), (0, [True, False])); self.assertIn("plan 2", said); self.assertEqual(self.states(), {"a thing": "done", "another": "done"})
    def test_where_nyx_is_not_running_a_cycle_of_the_job_does_it_as_ever(self):
        code, said = self.asks(); self.assertEqual((code, self.free), (0, [False])); self.assertEqual(said.splitlines(), [f"{'example':<16} {'plan':<14} done"])
        with state.working(self.home.data, "example"): code, said = self.asks("another")
        self.assertEqual((code, said), (3, "kept: a cycle is working on this application, and your asking is taken up next\n")); self.assertEqual(self.states()["another"], "waiting")
    def test_an_asking_that_makes_nothing_says_so(self):
        self.running(); self.engine = lambda *given: []; code, said = self.asks(); self.assertEqual((code, said.splitlines()[-1]), (0, "nothing was made of it"))
    def test_where_another_program_has_the_job_it_waits_for_that_one_and_asks_no_engine(self):
        self.running(); told, out = [], threading.Event()
        def other():
            with run.at_job(self.home, "example", "plan"):
                out.set(); self.until(lambda: self.states()); st = self.home.state(); (one,) = st.asks("example", "plan"); input, step = f"owner/{one['id']}", state.action_id("example", "plan", "run", [f"owner/{one['id']}"])
                with state.lock(self.home.data, patient=True): run.propose(self.home, st, run.applications(self.home)["example"], "plan", {"kind": "item", "content": {"title": "by the loop"}}, step); st.saw("example", "plan", [input])
                st.db.close(); time.sleep(0.1)
        def ask(): told.append(self.asks())
        with unittest.mock.patch.object(state, "WAIT", 10), unittest.mock.patch.object(run.asked_now, "__defaults__", (None, 0.01, None)), unittest.mock.patch.object(run, "main_ref", wraps=run.main_ref) as fetched:
            both = [threading.Thread(target=one) for one in (other, ask)]; both[0].start(); out.wait(10); both[1].start()
            for one in both: one.join(60)
        self.assertEqual(self.asked, []); ((code, said),) = told; self.assertEqual(code, 0); self.assertIn("by the loop", said); self.assertFalse([one for one in fetched.call_args_list if one.args[1]])   # and no remote was asked at each look
    def test_two_commands_and_the_loop_at_once_do_each_asking_once(self):
        self.running(); told, failed, over = [], [], threading.Event(); real = self.engine
        def slow(*given): time.sleep(0.05); return real(*given)
        def looks():
            while not over.is_set(): run.at_once(self.home, "example", {"plain": slow})
        def guarded(do):
            try: do()
            except BaseException as error: failed.append(error)
        self.engine = slow
        with unittest.mock.patch.object(state, "WAIT", 10), unittest.mock.patch.object(run.asked_now, "__defaults__", (None, 0.01, None)):
            out = io.StringIO(); loop = threading.Thread(target=guarded, args=(looks,)); loop.start()
            with contextlib.redirect_stdout(out):
                both = [threading.Thread(target=guarded, args=(lambda words=words: told.append(nyx.main(["ask", "example", "plan", words])),)) for words in ("one", "two")]
                for one in both: one.start()
                for one in both: one.join(60)
            over.set(); loop.join(60)
        self.assertEqual((failed, told), ([], [0, 0])); self.assertEqual(self.states(), {"one": "done", "two": "done"}); self.assertEqual(self.asked, [["owner"], ["owner"]])
        for title in ("plan 1", "plan 2"): self.assertIn(title, out.getvalue())
    def test_an_engine_that_fails_is_asked_once_and_the_asking_is_said_to_be_kept(self):
        self.running(); self.engine = self.fails; code, said = self.asks(); self.assertEqual((code, len(self.asked)), (3, 1)); self.assertIn("503", said); self.assertIn("kept: your asking is taken up at the job's next run", said); self.assertEqual(self.states(), {"a thing": "waiting"})
    def stands(self, id): row = service.item(self.home, id)["instead"]; return row["stands"] != "asked" or row["why"]
    def test_the_same_words_again_after_a_failure_are_tried_again_and_the_old_failure_is_not_shown_as_new(self):
        """In a terminal, in the session and on the page, while the loop runs."""
        with open(self.home.config / "host.toml", "a") as host: host.write('plans = "ask"\n')
        self.ask("a thing"); run.cycle(self.home, {"plain": self.plan}, only=("example", "plan")); self.running(); good = self.engine; words = "larger, please"
        plan = lambda: next(one for one in self.state_items() if one["job"] == "plan" and one["status"] == "waiting")
        def terminal(id): return self.typed("instead", id[:8], words)[1]
        def in_session(id): said = []; session.Session(self.home, lambda *_: "", said.append, None).other_way(service.item(self.home, id), words); return "\n".join(said)
        server = ui.server(self.home, 0); self.addCleanup(server.server_close); self.addCleanup(server.shutdown); threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        def request(method, path, **form):
            conn = Browser(server, timeout=10); conn.request(method, path, urllib.parse.urlencode(form) if form else None, {"Content-Type": "application/x-www-form-urlencoded"})
            answer = conn.getresponse(); body = answer.read().decode(); conn.close(); return body
        def page(id):
            before = len(self.asked); token = re.search(r'name="token" value="([^"]+)"', request("GET", "/?view=needs"))[1]; request("POST", "/instead", token=token, id=id, text=words, fingerprint=service.item(self.home, id)["fingerprint"])
            self.until(lambda: len(self.asked) > before); [one.join(60) for one in server.beside.started]; self.until(lambda: self.stands(id))   # the page's own thread to its end: what it still did would fall into the next asking
            return " ".join(service.instead_told(service.item(self.home, id)))
        for way in (terminal, in_session, page):
            with self.subTest(way.__name__):
                id = plan()["id"]; self.engine = self.fails; before = len(self.asked); self.assertIn("503", way(id)); self.assertEqual(len(self.asked), before + 1)
                self.engine = good; said = way(id); self.assertEqual(len(self.asked), before + 2); self.assertNotIn("503", said); self.assertNotEqual(plan()["id"], id)
    def test_asked_again_by_nobody_it_is_not_tried_again(self):
        self.ask("a thing"); self.engine = self.fails; self.running(); run.at_once(self.home, "example", engines.available()); run.at_once(self.home, "example", engines.available()); self.assertEqual(len(self.asked), 1)
    def test_ended_in_the_engine_the_asking_is_kept_and_done_by_the_next_look(self):
        self.running()
        def ends(*given): raise KeyboardInterrupt
        self.engine = ends
        with self.assertRaises(KeyboardInterrupt): self.asks()
        self.assertEqual(self.states(), {"a thing": "waiting"}); self.now(); self.assertEqual((self.states(), self.asked), ({"a thing": "done"}, [["owner"]]))
    def test_under_a_stop_no_engine_is_asked_also_where_it_comes_between_two_askings(self):
        self.running(); self.ask("first")
        def halts(*given): self.home.stop_file.write_text(""); return self.plan(*given)
        self.engine = halts; code, said = self.asks("second"); self.assertEqual((code, len(self.asked)), (3, 1)); self.assertIn("kept: ", said); self.home.stop_file.unlink(); self.assertEqual(sorted(self.states().values()), ["done", "waiting"])
        self.home.stop_file.write_text(""); code, said = self.asks("third"); self.home.stop_file.unlink(); self.assertEqual(len(self.asked), 1); self.assertEqual(self.states()["third"], "waiting")
    def test_where_nobody_can_take_it_up_it_ends(self):
        self.running(); host = self.home.config / "host.toml"; whole = host.read_text()
        def ends():
            done = []; one = threading.Thread(target=lambda: done.append(run.asked_now(self.home, "example", "plan", {"plain": self.plan}, look=0.01, beside=True)), daemon=True); one.start(); one.join(10); self.assertEqual(done, [[]])
        self.ask("a thing"); host.write_text("owner = "); ends(); host.write_text(whole)
        self.settings('[jobs.plan]\nenabled = true', '[jobs.plan]\nenabled = false'); ends(); self.settings('[jobs.plan]\nenabled = false', '[jobs.plan]\nenabled = true')
        path = self.app / ".nyx/app.toml"; kept = path.read_text(); path.write_text("name = "); self.commit("broken"); ends(); path.write_text(kept); self.commit("whole"); self.assertEqual(self.asked, []); self.now(); self.assertEqual(self.states(), {"a thing": "done"})
    def test_a_job_that_makes_pull_requests_is_asked_as_ever(self):
        self.settings('reads = ["plan"]\nmakes = ["pull-request"]', 'reads = ["plan", "owner"]\nmakes = ["pull-request"]'); self.running()
        with unittest.mock.patch.object(run, "cycle", side_effect=[[("example", "build", "held")], state.Busy()]) as cycled: self.assertEqual(self.asks(job="build"), (0, f"{'example':<16} {'build':<14} held\n")); self.assertEqual(cycled.call_args.kwargs, {"only": ("example", "build")}); self.assertEqual(self.asks("more", "build")[0], 3)
    def test_the_session_and_words_for_another_plan_go_beside_it_too(self):
        with open(self.home.config / "host.toml", "a") as host: host.write('plans = "ask"\n')
        self.running(); said = []; sitting = session.Session(self.home, lambda *_: "", said.append, None); agent = next(one for one in service.askable(self.home) if one["job"] == "plan")
        sitting.task(agent, "a thing"); self.assertEqual(self.free, [True]); self.assertIn("done", "\n".join(said)); waits = lambda: next(one["id"] for one in self.state_items() if one["job"] == "plan" and one["status"] == "waiting")
        sitting.waiting = [{"id": waits()}]; sitting.command("instead", ["1", "smaller,", "please"]); self.assertEqual(self.free, [True, True])
        code, shown = self.typed("instead", waits()[:8], "larger, please"); self.assertEqual((code, self.free), (0, [True] * 3)); self.assertIn("took its place", shown)
        with unittest.mock.patch.object(run, "cycle", return_value=[]) as cycled: sitting.command("run", ["example", "plan"]); cycled.assert_called_once()
    def test_an_asking_from_the_page_goes_beside_it_and_is_told_the_same_everywhere(self):
        self.running(); server = ui.server(self.home, 0); self.addCleanup(server.server_close); handler = server.RequestHandlerClass; page = handler.__new__(handler)
        self.ask("a thing"); page.take_up("example", "plan"); self.until(lambda: self.states() == {"a thing": "done"}); self.until(lambda: not service.doing(run.Home(self.home.config, self.home.data))); self.assertEqual(self.free, [True])
        self.assertEqual([one["state"] for one in api.answer(self.home, "/asks", {})], ["done"]); said = []; session.Session(self.home, lambda *_: "", said.append, None).command("asks", []); self.assertIn("done", said[0])
        (one,) = service.asks(self.home); self.assertIn("plan 1", self.page(one["items"][0]["id"]))


for name in [name for name in vars(test_asked_at_once.AtOnce) if name.startswith("test_")]: setattr(Beside, name, None)   # run where they are written

if __name__ == "__main__":
    unittest.main()
