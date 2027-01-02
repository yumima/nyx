# SPDX-License-Identifier: AGPL-3.0-only
"""Where the tests fail at a goal's check, the chief is given the end of what the failing commands said, and nobody else is: it is not kept, and the planner gets the chief's words or the totals."""
import json, pathlib, sys, time, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import goal, run
import test_goal

SAYS = """#!/bin/sh
echo "FAIL: test_search_is_fast"
echo "key AKIA""ABCDEFGHIJKLMNOP"
echo "from someone""@""corp.test"
exit 1
"""   # the key and the address are in pieces, so that this file holds none


class Failing(test_goal.Goal):
    def listed(self, *commands, says=SAYS):
        """An application whose tests are these commands, and a goal of it that is to be checked by running them."""
        (self.app / "says.sh").write_text(says); path = self.app / ".nyx/app.toml"; before = path.read_text(); self.assertIn("on_commit = []", before); path.write_text(before.replace("on_commit = []", f"on_commit = {json.dumps(commands)}"))
        run.git(self.app, "add", "-A"); run.git(self.app, "commit", "-qm", "tests"); self.asked(); self.merged(tested="0" * 40)
    def given(self): return {one["id"]: one["text"] for one in self.judge.asked[-1][1]}
    def newest(self): return self.record(lambda st: st.asks(app="example")[0]["text"])

    def test_the_chief_is_given_what_the_failing_command_said_and_names_the_test(self):
        self.listed("sh says.sh", "seq 1 5000"); self.judge.says = test_goal.HOLDS | {"next": "Mend test_search_is_fast."}
        self.assertIn("is planned", self.check()[0]); given = self.given(); self.assertIn("Totals: 1 passed, 1 failed", given["measured"])
        self.assertIn("FAIL: test_search_is_fast", given["failing"]); self.assertLessEqual(len(given["failing"]), run.TAIL)
        for left_out in ("4999", "AKIA", "corp.test"): self.assertNotIn(left_out, given["failing"])
        self.assertIn("name each test that failed, in which file", self.judge.asked[-1][0])
        self.assertIn("Mend test_search_is_fast.", self.newest()); self.assertNotIn("FAIL:", self.newest()); self.assertEqual(set(self.kept()["tests"]), {"came", "words"})
    def test_where_the_chief_names_nothing_the_planner_gets_the_totals_and_not_the_output(self):
        self.listed("sh says.sh"); self.check(); self.assertEqual(self.kept()["came"], goal.SHORT)
        self.assertIn("The project's tests fail with all of it merged: Totals: 0 passed, 1 failed", self.newest()); self.assertNotIn("test_search_is_fast", self.newest())
    def test_tests_that_could_not_run_give_the_chief_no_output(self):
        self.listed("true", "no-such-program-here"); self.check(); self.assertNotIn("failing", self.given()); self.assertEqual(self.kept()["came"], goal.UNTOLD)
    def test_no_line_of_a_private_key_is_given(self):
        begins, ends, body = "-----BEGIN RSA PRIV""ATE KEY-----", "-----END RSA PRIV""ATE KEY-----", "MIIEbody1\nbody2"
        for words, left in ((f"FAIL: a\n{begins}\n{body}\n{ends}\nafter", ("FAIL: a", "after")), (f"FAIL: a\n{begins}\n{body}", ("FAIL: a",)), (f"{body}\n{ends}\nafter", ("after",)),
                            (f"x = '{begins}\\n{body}\\n{ends}'\nafter", ("after",)), (f"{begins}\n{body}\n{ends}\nbetween\n{begins}\n{body}\n{ends}\nafter", ("between", "after")),
                            (f"FAIL: a\n{begins}\n{body}\n{ends}{begins}\n{body}\n{ends}\nafter", ("FAIL: a", "after")),
                            (f"FAIL: a\n{begins}\n{body}\n-----END RSA PRI{begins}\n{body}", ("FAIL: a",)),
                            (f"FAIL: a\n{begins}\n{body}\n-----END CERTIFICATE-----{begins}\n{body}", ("FAIL: a",))):
            with self.subTest(words):
                kept = goal.unkeyed(f"$ sh t\nresult: failed\n{goal.SAID}{words}"); self.assertNotIn("body", kept); self.assertIn("$ sh t\nresult: failed", kept)
                for one in left: self.assertIn(one, kept)
        self.assertEqual(goal.unkeyed("$ x\nplain words"), "$ x\nplain words")
        self.listed("sh says.sh", says="#!/bin/sh\necho 'FAIL: test_a'\necho '-----BEGIN PRIV''ATE KEY-----'\necho MIIEbody\necho '-----END PRIV''ATE KEY-----'\nexit 1\n"); self.check()
        given = self.given()["failing"]; self.assertIn("FAIL: test_a", given); self.assertNotIn("MIIEbody", given)
    def test_a_key_that_the_cut_of_a_long_output_goes_through_is_left_out_whole(self):
        self.listed("sh says.sh", says=f'#!/bin/sh\necho "key AKIA""ABCDEFGHIJKLMNOP"\nprintf "%0{run.TAIL - 11}d\\n" 0\nexit 1\n'); self.check()   # the last TAIL characters begin within the key
        self.assertNotIn("MNOP", self.given()["failing"]); self.assertIn("000", self.given()["failing"])
    def test_a_whole_key_before_the_cut_leaves_the_end_of_the_output(self):
        begins, ends = "-----BEGIN RSA PRIV""ATE KEY-----", "-----END RSA PRIV""ATE KEY-----"
        for lines in (10, 200):   # with 10 the last TAIL characters begin within the key, with 200 in the log after it
            with self.subTest(lines):
                kept = goal.unkeyed(f"$ sh t\nresult: failed\n{goal.SAID}" + "\n".join([begins, *["MIIEbody" * 8] * 100, ends, *["a line of the log that says nothing"] * lines, "FAIL: test_a"]))
                self.assertNotIn("MIIEbody", kept); self.assertTrue(kept.startswith("$ sh t\nresult: failed")); self.assertTrue(kept.endswith("FAIL: test_a")); self.assertLessEqual(len(kept), run.TAIL + 200)

    def test_where_a_second_key_begins_before_the_first_ends_nothing_after_it_is_given(self):
        begins, ends = "-----BEGIN RSA PRIV""ATE KEY-----", "-----END RSA PRIV""ATE KEY-----"; whole, head = f"{begins}\nbody0\n{ends}", f"$ sh t\nresult: failed\n{goal.SAID}"
        for words, left in ((f"start\n{begins}\nbody1\n{begins}\nbody2\n{ends}\nbody3\nFAIL: test_a", "start"), (f"start\n{begins}\nbody1{begins}\nbody2\n{ends}\nbody3\n{ends}\nFAIL: test_a", "start"),
                            (f"start\n{whole}\nbetween\n{begins}\nbody1\n{begins}\nbody2\n{ends}\nbody3", "start\n\nbetween"),
                            (f"start\n{whole}\nbetween\n{whole}\nbetween\n{whole}\nFAIL: test_a", "start\n\nbetween\n\nbetween\n\nFAIL: test_a")):
            with self.subTest(words): self.assertEqual(goal.unkeyed(head + words), head + left)
        key = "echo '-----BEGIN PRIV''ATE KEY-----'\necho MIIEbody\n"
        self.listed("sh says.sh", says=f"#!/bin/sh\necho 'FAIL: test_a'\n{key}{key}echo '-----END PRIV''ATE KEY-----'\necho MIIErest\nexit 1\n"); self.check()
        given = self.given()["failing"]; self.assertIn("FAIL: test_a", given); self.assertNotIn("MIIE", given)
    def test_keys_are_taken_out_of_a_very_long_output_in_a_moment(self):
        begins, ends, log = "-----BEGIN RSA PRIV""ATE KEY-----", "-----END RSA PRIV""ATE KEY-----", "a line of the log that says nothing\n" * 50000
        for name, words in (("one never ends", f"{begins}\n{log}"), ("a second begins late", f"{begins}\n{log}{begins}\n{log}"), ("many begin", f"{begins}\nbody\n" * 20000), ("many are whole", f"{begins}\nbody\n{ends}\nlog\n" * 20000)):
            with self.subTest(name):
                began = time.monotonic(); kept = goal.unkeyed(f"$ sh t\nresult: failed\n{goal.SAID}{words}"); self.assertLess(time.monotonic() - began, 5); self.assertNotIn("body", kept)


for name in [name for name in dir(Failing) if name.startswith("test") and name not in vars(Failing)]: setattr(Failing, name, None)   # those of the class it stands on run there
if __name__ == "__main__": unittest.main()
