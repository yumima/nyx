# SPDX-License-Identifier: AGPL-3.0-only
"""The main branch went on while a change waited: what still fits is tested together and goes on by itself, what conflicts or breaks is built again, and the owner is never offered a merge that would be refused."""
import json, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import decide, merging, run, service, state
import test_decide

LINES = [f"{one}\n" for one in range(40)]
CHECK = "echo ran >> \"$COUNT\"\nif grep -q first long.txt && grep -q last long.txt; then exit 1; fi\n"   # each alone passes, the two together don't


class Fits(test_decide.Decide):
    def setUp(self):
        super().setUp(); self.count = self.root / "count"; (self.app / "long.txt").write_text("".join(LINES)); (self.app / "check.sh").write_text("exit 0\n"); self.settings("on_commit = []", 'on_commit = ["sh check.sh"]'); self.commit("a long file")
    def met(self, id="1", theirs="last\n", mine="first\n", at=0):
        """A change of the last line and, since, one of the same file on the main branch."""
        item = self.good(id, files=(("long.txt", "".join([*LINES[:-1], theirs])),)); lines = list(LINES); lines[at] = mine; (self.app / "long.txt").write_text("".join(lines)); self.commit("the same file"); return item
    def check(self, text): (self.app / "check.sh").write_text(text.replace("$COUNT", str(self.count))); self.commit("a check")
    def runs(self): return len(self.count.read_text().splitlines()) if self.count.exists() else 0
    def lines(self): return [(line["stage"], line.get("result")) for line in service.log(self.home, limit=None) if line.get("item") == "1"]
    def task(self):
        """The task the change was built from, as the record holds it once it was taken up."""
        self.record(lambda st: (st.add_item("t", "example", "plan", "item", {"title": "a task"}, ("P",)), st.set_item("t", run.DONE, ""), st.edit_item("1", st.item("1")["content"] | {"for": "t"}), st.saw("example", "fix", ["plan/t"])))
    def reads_plans(self):
        path = self.app / ".nyx/app.toml"; before, fix, after = path.read_text().partition("[jobs.fix]"); head, reads, rest = after.partition("reads = ["); self.assertTrue(reads)
        if '"plan"' not in rest.split("]")[0]: path.write_text(before + fix + head + reads + '"plan", ' + rest); self.commit("reads plans")

    def test_two_that_fit_are_tested_together_and_the_chief_goes_on(self):
        self.check(CHECK.replace("exit 1", "exit 0")); self.met(); before = self.at(); self.look(); self.assertEqual(self.status("1"), run.DONE); self.assertEqual(self.runs(), 1); self.assertEqual(self.at("HEAD^"), before)
        text = (self.app / "long.txt").read_text(); self.assertIn("first", text); self.assertIn("last", text); self.assertIn(("test", merging.PASSED), self.lines()); self.assertFalse((self.home.data / "work/example/together").exists())
    def test_one_that_shares_no_file_is_not_tested_again(self):
        self.check(CHECK); self.good(); (self.app / "other.txt").write_text("x"); self.commit("another file"); self.look(); self.assertEqual((self.status("1"), self.runs()), (run.DONE, 0))
    def test_two_that_break_together_are_never_merged_and_are_built_again(self):
        self.reads_plans(); self.check(CHECK); self.met(); self.task(); before = self.at(); said = " ".join(self.look()); self.assertIn("built again", said); self.assertEqual((self.at(), self.status("1")), (before, run.REJECTED)); self.assertEqual(self.runs(), 3)   # with it, without it, and with it once more
        self.assertIn("breaks tests that pass without it", service.item(self.home, "1")["reason"]); self.assertFalse(self.record(lambda st: st.last_seen("example", "fix", "plan/t")))
    def test_nothing_that_needs_no_tests_waits_behind_them(self):
        self.met(); self.good("2"); seen = []; real = merging.together
        def slow(*given): seen.append(self.status("2")); return real(*given)
        with unittest.mock.patch.object(merging, "together", slow): self.look()
        self.assertEqual((seen, self.status("1")), ([run.DONE], run.DONE))
    def test_one_unlucky_run_throws_nothing_away(self):
        flag = self.root / "once"; self.check(f"if grep -q first long.txt && grep -q last long.txt && [ ! -e {flag} ]; then touch {flag}; exit 1; fi\n"); self.met(); self.look(); self.assertEqual(self.status("1"), run.DONE)
    def test_what_can_not_be_told_is_the_owners_and_nothing_is_merged(self):
        for check, words in (("exit 1\n", "not tested together"),):   # it fails without the change too
            self.check(check); self.met(); before = self.at(); self.look(); found = self.need_as(service.item(self.home, "1")); self.assertTrue(found["yours"]); self.assertIn(words, found["note"]); self.assertEqual((self.at(), self.status("1")), (before, run.HELD))
    def test_a_main_branch_that_moves_while_they_are_tested_is_tested_with_again(self):
        self.met(); real = merging.together
        def slow(*given):
            came = real(*given); text = (self.app / "long.txt").read_text().replace("20\n", "twenty\n"); (self.app / "long.txt").write_text(text); self.commit("meanwhile"); return came
        with unittest.mock.patch.object(merging, "together", slow): self.look()
        self.assertEqual(self.status("1"), run.HELD); self.assertFalse(self.need_as(service.item(self.home, "1"))["yours"]); self.look(); self.assertEqual(self.status("1"), run.DONE); self.assertIn("twenty", (self.app / "long.txt").read_text())
    def test_a_stop_and_a_no_given_while_they_are_tested_hold(self):
        self.met(); real, before = merging.together, self.at()
        def stopped(*given): came = real(*given); service.stop(self.home, "the-owner"); return came
        with unittest.mock.patch.object(merging, "together", stopped): self.look()
        self.assertEqual((self.at(), self.status("1")), (before, run.HELD)); service.resume(self.home, "the-owner")
        (self.app / "long.txt").write_text((self.app / "long.txt").read_text().replace("20\n", "twenty\n")); self.commit("more"); before = self.at()
        def refused(*given): came = real(*given); service.reject(self.home, "1", "the-owner"); return came
        with unittest.mock.patch.object(merging, "together", refused): self.look()
        self.assertEqual((self.at(), self.status("1")), (before, run.REJECTED))
    def test_it_says_so_while_they_are_tested_and_one_that_broke_off_is_tested_anew(self):
        self.met(); told = []
        def broke(*given): told.append(self.need_as(service.item(self.home, "1"))); raise KeyboardInterrupt
        with unittest.mock.patch.object(merging, "together", broke), self.assertRaises(KeyboardInterrupt): self.look()
        self.assertIn("tested together", told[0]["ask"]); self.assertFalse(told[0]["yours"]); self.look(); self.assertEqual(self.status("1"), run.DONE)
    def test_one_at_a_time_tests_them(self):
        item = self.met()
        with state.working(self.home.data / "together", "example"): self.assertEqual(service.tested_together(self.home, item), service.TESTING)

    def test_a_conflict_is_built_again_by_itself_where_a_chief_decides(self):
        self.reads_plans(); self.met(at=-1); self.task(); before = self.at(); said = " ".join(self.look()); self.assertIn("is built again: it conflicts", said); self.assertEqual((self.at(), self.status("1"), self.wise.asked), (before, run.REJECTED, [])); self.assertEqual(run.git(self.app, "branch", "--list", "nyx/*"), "")
    def test_the_owner_alone_is_offered_to_have_it_built_again_and_no_merge(self):
        self.host_is(""); self.reads_plans(); self.met(at=-1); self.task(); self.assertEqual(self.labels(self.need(service.item(self.home, "1"))), ["Merge", "Reject"]); self.look(); item = service.item(self.home, "1"); found = self.need(item)
        self.assertEqual(self.labels(found), [service.AGAIN, "Reject"]); self.assertIn("conflicts with what is in", found["ask"]); self.assertEqual(self.merge(item)["result"], run.REFUSED)
        self.assertEqual(service.again(self.home, "1", "the-owner")["result"], run.DONE); self.assertEqual(self.status("1"), run.REJECTED); self.assertFalse(self.record(lambda st: st.last_seen("example", "fix", "plan/t")))
    def test_a_press_that_met_a_conflict_leaves_what_helps_in_its_place(self):
        self.host_is(""); self.reads_plans(); item = self.met(at=-1); self.task(); item = service.item(self.home, "1"); self.assertIn("no longer fits", self.merge(item)["reason"]); self.assertEqual(self.labels(self.need(service.item(self.home, "1"))), [service.AGAIN, "Reject"])
    def test_one_that_fits_again_is_offered_again(self):
        self.host_is(""); self.met(at=-1); self.look(); self.assertNotIn("Merge", self.labels(self.need(service.item(self.home, "1")))); (self.app / "long.txt").write_text("".join(LINES)); self.commit("as before"); self.look(); self.assertIn("Merge", self.labels(self.need(service.item(self.home, "1"))))
    def test_strangers_words_and_a_task_sent_back_too_often_are_not_built_again_by_themselves(self):
        self.reads_plans(); self.met(at=-1); self.task(); self.record(lambda st: st.say("sent back/t", str(decide.BACK))); self.look(); self.assertEqual(self.status("1"), run.HELD); self.assertEqual(self.labels(self.need(service.item(self.home, "1"))), ["Reject"])
        self.record(lambda st: (st.unsay("sent back/t"), st.db.execute("update items set marks = ? where id = '1'", (json.dumps(["U"]),)), st.db.commit())); self.look(); self.assertEqual(self.status("1"), run.HELD)
    def test_work_someone_added_to_the_branch_is_never_removed(self):
        self.reads_plans(); self.met(at=-1); self.task(); self.git("checkout", "-q", "nyx/fix-1"); (self.app / "mine.txt").write_text("mine"); self.commit("mine"); mine = self.at(); self.git("checkout", "-q", self.main); self.look()
        self.assertEqual((self.status("1"), self.at("nyx/fix-1")), (run.HELD, mine))


for name in [name for name in dir(test_decide.Decide) if name.startswith("test_")]:
    setattr(Fits, name, None)   # its set-up, without its tests


if __name__ == "__main__":
    unittest.main()
