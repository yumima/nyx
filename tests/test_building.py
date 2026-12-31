# SPDX-License-Identifier: AGPL-3.0-only
"""Builds share this computer: another starts beside one that runs only where there is room, and one that waits loses nothing."""
import contextlib, os, pathlib, subprocess, sys, threading, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run, service, state, ui
import test_decide

HOLDS = "import pathlib, sys, time; sys.path.insert(0, sys.argv[1]); import state\nwith state.building(pathlib.Path(sys.argv[2]), 'other'): print('in', flush=True); time.sleep(60)"


class Building(test_decide.Decide):
    def setUp(self):
        super().setUp(); self.places = self.home.data / "building"; self.room = True
        self.enterContext(unittest.mock.patch.object(state, "roomy", lambda: self.room)); self.enterContext(unittest.mock.patch.object(state, "SETTLES", 0))
    def begins(self, most=8): return state.build_begins(self.places, most)
    def until(self, true):
        end = time.monotonic() + 20
        while not true():
            self.assertLess(time.monotonic(), end); time.sleep(0.02)
    def app_now(self): return run.applications(self.home)["example"]
    def tests(self, **how):
        """The application's tests in a thread of their own: (the thread, what they came to)."""
        came, app = [], self.app_now(); thread = threading.Thread(target=lambda: came.append(run.tested(self.home, app, {"id": "t", "tests": "on_commit"}, **how)), daemon=True); thread.start(); self.addCleanup(thread.join, 20); return thread, came
    def runs(self): self.ran = self.root / "ran"; self.settings("on_commit = []", f'on_commit = ["touch {self.ran}"]'); self.commit("a test")

    def test_the_first_begins_whatever_the_room_and_another_only_with_room(self):
        self.room = False; first = self.begins(); self.assertIsNotNone(first); self.assertIsNone(self.begins())
        self.room = True; second = self.begins(); self.assertIsNotNone(second); second.close(); first.close()
        self.room = False; again = self.begins(); self.assertIsNotNone(again); again.close()
    def test_never_more_than_the_owner_allows(self):
        held = [self.begins(2), self.begins(2)]; self.assertNotIn(None, held); self.assertIsNone(self.begins(2)); self.assertIsNone(self.begins(1)); held.append(self.begins(3)); self.assertIsNotNone(held[-1])
        for one in held: one.close()
    def test_never_more_than_nyx_allows(self):
        held = [self.begins(99) for _ in range(nyx.BUILDS_AT_ONCE)]; self.assertNotIn(None, held); self.assertIsNone(self.begins(99))
        for one in held: one.close()
    def test_another_waits_until_what_the_last_takes_can_show(self):
        with unittest.mock.patch.object(state, "SETTLES", 60):
            first = self.begins(); self.assertIsNone(self.begins()); then = time.time() - 61; os.utime(self.places / "door", (then, then)); second = self.begins(); self.assertIsNotNone(second); first.close(); second.close()
    def test_a_program_that_died_leaves_its_place(self):
        self.room = False
        with subprocess.Popen([sys.executable, "-c", HOLDS, str(pathlib.Path(state.__file__).parent), str(self.places)], stdout=subprocess.PIPE) as other:
            other.stdout.readline(); self.assertIsNone(self.begins()); other.kill(); other.wait(); mine = self.begins(); self.assertIsNotNone(mine); mine.close()
    def test_tests_wait_say_so_and_then_run(self):
        self.runs(); self.room = False; first = self.begins(); thread, came = self.tests(); self.until(lambda: service.no_room(self.home, "example")); self.assertFalse(self.ran.exists()); self.assertEqual(service.no_room(self.home, "another"), "")
        first.close(); thread.join(20); self.assertTrue(self.ran.exists()); self.assertTrue(came[0]["whole"]); self.assertEqual((came[0]["failed"], service.no_room(self.home, "example")), (0, ""))
    def test_the_record_is_free_while_they_wait(self):
        self.runs(); self.room = False; first = self.begins(); app, came = self.app_now(), []
        def work():
            with state.lock(self.home.data): came.append(run.tested(self.home, app, {"id": "t", "tests": "on_commit"}))
        thread = threading.Thread(target=work, daemon=True); thread.start(); self.until(lambda: service.no_room(self.home, "example"))
        with state.lock(self.home.data): pass
        first.close(); thread.join(20); self.assertTrue(came[0]["whole"])
    def test_stopped_while_they_wait_they_start_nothing_until_nyx_may_run_again(self):
        self.runs(); self.room = False; first = self.begins(); thread, came = self.tests(); self.until(lambda: service.no_room(self.home, "example")); service.stop(self.home, "the-owner"); first.close(); time.sleep(1.5)
        self.assertFalse(self.ran.exists()); other = self.begins(); self.assertIsNotNone(other); other.close()   # and others go ahead
        service.resume(self.home, "the-owner"); thread.join(20); self.assertTrue(came[0]["whole"]); self.assertTrue(self.ran.exists())
    def test_what_is_pressed_is_given_up_when_stopped_and_is_no_pass(self):
        self.runs(); self.room = False; first = self.begins(); thread, came = self.tests(gives_up=True); self.until(lambda: service.no_room(self.home, "example")); service.stop(self.home, "the-owner"); thread.join(20); first.close()
        self.assertFalse(self.ran.exists()); self.assertEqual((came[0]["whole"], came[0]["each"]), (False, ["skipped"])); self.assertIn("stopped while they waited", came[0]["not_run"])
    def test_a_note_of_one_who_died_says_nothing(self):
        self.places.mkdir(parents=True); (self.places / "waits.1.1").write_text('"example"'); self.assertEqual(service.no_room(self.home, "example"), "")
    def test_the_window_and_the_status_say_that_it_waits(self):
        self.runs(); self.room = False; first = self.begins(); words = "a build waits for room on this computer"
        shown = lambda: [str(next(one for one in service.projects(self.home) if one["name"] == "example")["room"]), ui.listing(service.projects(self.home))]
        self.assertEqual(shown()[0], ""); self.assertNotIn(words, shown()[1]); thread, _ = self.tests(); self.until(lambda: service.no_room(self.home, "example"))
        self.assertEqual(shown()[0], words); self.assertIn(words, shown()[1]); first.close(); thread.join(20)
    def test_the_owners_number_reaches_the_tests(self):
        self.runs(); path = self.home.config / "host.toml"; text = path.read_text(); path.write_text("builds_at_once = 1\n" + text); seen = []; real = state.building
        with unittest.mock.patch.object(state, "building", lambda folder, app, most, held: seen.append(most) or real(folder, app, most, held)):
            self.tests()[0].join(20); path.write_text(text); self.tests()[0].join(20)
        self.assertEqual(seen, [1, nyx.BUILDS_AT_ONCE])


class Room(unittest.TestCase):
    def has(self, load, memory):
        with unittest.mock.patch.object(os, "getloadavg", lambda: (load, 0, 0)), unittest.mock.patch.object(os, "cpu_count", lambda: 16), unittest.mock.patch.object(state, "free_memory", lambda: memory): return state.roomy()
    def test_room_is_free_processors_and_free_memory_and_unknown_is_none(self):
        self.assertEqual([self.has(2, 0.8), self.has(12, 0.8), self.has(2, 0.2), self.has(2, None)], [True, False, False, False])
        with unittest.mock.patch.object(os, "getloadavg", side_effect=OSError): self.assertFalse(state.roomy())
    def test_what_this_computer_says_is_a_share_or_not_known(self):
        found = state.free_memory(); self.assertTrue(found is None or 0 < found <= 1)
        with unittest.mock.patch.object(pathlib.Path, "read_text", side_effect=OSError): self.assertIsNone(state.free_memory())
    def test_a_number_out_of_bounds_is_refused(self):
        for wrong in (0, 9, True, "2", 1.5, -1): self.assertIn("1 to 8", nyx.host_problems({"owner": "me", "builds_at_once": wrong})[0])
        for right in (1, 8): self.assertEqual(nyx.host_problems({"owner": "me", "builds_at_once": right}), [])


if __name__ == "__main__":
    unittest.main()
