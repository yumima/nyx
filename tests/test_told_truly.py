# SPDX-License-Identifier: AGPL-3.0-only
"""A test run is told truly: a failure within a pipe, a command that was killed, one that is missing, and what a command leaves running."""
import json, os, pathlib, signal, subprocess, sys, threading, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, run, seal
import test_flow, test_path
from test_found_end_leaves_what_ignores_the_ask import runs

Fixture = type("Fixture", (unittest.TestCase,), {name: value for case in (test_path.Path, test_flow.Flow) for name, value in vars(case).items() if not name.startswith("test_")})
NYX = pathlib.Path(__file__).resolve().parents[1] / "nyx.py"


def gone(pid):
    """Is this sleep gone, now or within five seconds?"""
    until = time.time() + 5
    while runs(pid) and time.time() < until:
        time.sleep(0.01)
    return not runs(pid)


class ToldTruly(Fixture):
    def ran(self, *commands):
        lines, counts, each = [], {"passed": 0, "failed": 0, "didn't finish": 0, "skipped": 0}, []
        run.results(self.home, run.applications(self.home)["example"], commands, self.root, lines, counts, each)
        return each, "\n".join(lines)

    def test_a_pipe_passes_only_when_every_part_of_it_did(self):
        self.assertEqual(self.ran("false | cat", "sh -c 'kill -9 $$' | cat", "true | cat", "yes | head -1")[0], ["failed", "didn't finish", "passed", "didn't finish"])

    def test_a_killed_command_didnt_finish_and_one_that_cant_be_started_is_skipped(self):
        each, text = self.ran("exit 137", "exit 143", "kill -9 $$", "kill -15 $$", "exit 126", "no-such-program-here", "exit 1", "kill -ABRT $$", "exit 139")
        self.assertEqual(each, ["didn't finish"] * 4 + ["skipped"] * 2 + ["failed"] * 3)   # a crash of its own is a failure
        self.assertRegex(text, r"result: could not run \(exit 127\): .*no-such-program-here: command not found")

    def test_a_skipped_command_is_counted_as_skipped_and_the_run_is_not_whole(self):
        self.settings("test -f fixed.txt", "no-such-program-here")
        told = run.tested(self.home, run.applications(self.home)["example"], {"tests": "on_commit"})
        self.assertEqual(told["totals"], "Totals: 1 passed, 0 failed, 0 didn't finish. 1 skipped: could not run.")
        self.assertIs(told["whole"], False); self.assertEqual((told["failed"], told["each"]), (0, ["skipped", "passed"]))

    def test_a_prepare_command_that_could_not_run_or_was_killed_is_said_as_that(self):
        self.assertIn("could not run (exit 127)", run.serve({"prepare": ["no-such-program-here"]}, self.root)[1])
        self.assertIn("didn't finish", run.serve({"prepare": ["exit 137"]}, self.root)[1])

    def test_what_prepare_leaves_running_lives_until_the_tests_are_over_and_an_ended_pipe_is_no_reason_against_it(self):
        note = self.root / "left"; path = self.app / ".nyx/app.toml"; text = path.read_text(); self.assertIn("prepare = []", text)
        path.write_text(text.replace("prepare = []", f"prepare = [{json.dumps(f'sleep 60 > /dev/null 2>&1 & echo $! > {note}')}, \"yes | head -1\"]")); self.commit("prepare")
        self.settings("test -f fixed.txt", f"kill -0 $(cat {note})")
        told = run.tested(self.home, run.applications(self.home)["example"], {"tests": "on_commit"})
        self.assertEqual(told["each"][0], "passed", told["text"]); self.assertTrue(gone(int(note.read_text())))
    def test_what_is_worked_on_beside_the_main_thread_is_ended_too_and_nothing_new_starts(self):
        self.addCleanup(engines.OVER.clear); done, started = [], time.time()
        beside = threading.Thread(target=lambda: done.append(run.shell("sleep 60", self.root, 50))); beside.start()
        while not any(one.returncode is None for one in engines.STARTED) and time.time() < started + 5: time.sleep(0.01)
        engines.over().cancel(); beside.join(15); self.assertEqual([run.ending(code) for code, output in done], ["didn't finish"])
        with self.assertRaises(engines.Failed): run.shell("true", self.root, 5)
    def test_what_is_made_to_end_later_is_only_what_was_running_when_the_end_was_asked(self):
        self.addCleanup(engines.OVER.clear); deaf = engines.started(["bash", "-c", "trap '' TERM; echo; while :; do sleep 0.1; done"], stdout=subprocess.PIPE); self.addCleanup(deaf.stdout.close)
        deaf.stdout.readline(); last = engines.over(); last.cancel(); engines.OVER.clear()   # deaf to being asked, once it has said that it runs
        later = engines.started(["sleep", "60"]); self.addCleanup(later.wait); self.addCleanup(later.kill)
        self.assertIsNone(deaf.poll()); last.function(*last.args, **last.kwargs)
        self.assertEqual(deaf.wait(10), -signal.SIGKILL); time.sleep(0.2); self.assertIsNone(later.poll())
    def test_being_ended_while_ending_leaves_nothing_running(self):
        both = [subprocess.Popen(["sleep", "60"], start_new_session=True) for _ in range(2)]; real, first = run.end, []
        def broken(process):
            if not first: first.append(process); raise SystemExit(143)
            real(process)
        with unittest.mock.patch.object(run, "end", broken), self.assertRaises(SystemExit): run.end_all(*both)
        self.assertTrue(all(one.returncode is not None for one in both))
    def test_what_another_account_owns_is_no_error(self):
        process = subprocess.Popen(["true"], start_new_session=True); process.wait()
        with unittest.mock.patch.object(run.os, "killpg", side_effect=PermissionError): run.end(process)
    @unittest.skipUnless(seal.available(), "this computer can't seal a program")
    def test_a_sealed_command_that_was_killed_didnt_finish_either(self):
        folder = self.root / "room"; folder.mkdir()
        self.assertEqual([run.ending(run.shell(command, folder, 20, room=[])[0]) for command in ("kill -9 $$", "exit 3", "true")], ["didn't finish", "failed", "passed"])

    def test_a_program_left_behind_that_holds_the_output_is_not_waited_for_and_is_ended(self):
        started = time.time()
        with unittest.mock.patch.object(run, "HOLDING", 0.3): code, output = run.shell("sleep 60 & echo $!", self.root, 40)
        self.assertEqual(code, 0); self.assertLess(time.time() - started, 15); self.assertTrue(gone(int(output)))

    def test_a_program_left_behind_that_holds_nothing_is_ended_too(self):
        code, output = run.shell("sleep 60 > /dev/null 2>&1 & echo $!", self.root, 40)
        self.assertEqual(code, 0); self.assertTrue(gone(int(output)))

    def test_nyx_being_ended_and_asked_twice_still_ends_what_its_tests_started(self):
        note, child = self.root / "pid", None
        self.settings("test -f fixed.txt", f"trap '' TERM; sleep 60 & trap - TERM; echo $! > {note}; wait")   # the sleep doesn't listen to being asked; its shell does
        (self.home.config / "host.toml").write_text(test_flow.HOST.replace("[engines.plain]\n", '[engines.plain]\ncommand = ["true", "{task}"]\n'))
        program = subprocess.Popen([sys.executable, str(NYX), "run", "example", "finder"], env={**os.environ, "NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)},
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        try:
            until = time.time() + 20
            while not (note.exists() and note.read_text().strip()) and time.time() < until:
                time.sleep(0.01)
            self.assertTrue(note.exists(), "the test command never began")
            child = int(note.read_text())
            while not runs(child) and time.time() < until:   # just started: it is a moment before it is the sleep
                time.sleep(0.01)
            self.assertTrue(runs(child))                     # the test's own ground: there is something to end
            program.send_signal(signal.SIGTERM); time.sleep(0.5); program.send_signal(signal.SIGTERM)
            self.assertEqual(program.wait(timeout=30), 128 + signal.SIGTERM)
            self.assertTrue(gone(child), "Nyx ended, and what its test started is still running")
        finally:
            if program.poll() is None:
                program.kill(); program.wait()
            if child and runs(child):
                try:
                    os.killpg(os.getpgid(child), signal.SIGKILL)
                except ProcessLookupError:
                    pass


if __name__ == "__main__":
    unittest.main()
