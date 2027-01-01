# SPDX-License-Identifier: AGPL-3.0-only
"""A change that a strong job reads before its pull request is proposed: what it is given, what it finds, and what is said of it."""
import copy, pathlib, subprocess, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, nyx, run, service
import test_flow

Fixture = type("Fixture", (test_flow.Fixture,), {name: value for name, value in vars(test_flow.Flow).items() if not name.startswith("test_")})
CRITIC = '''[jobs.critic]
enabled = true
purpose = "look for what goes wrong with a change"
reads = ["fix"]
makes = ["report"]
strong = true
mode = "draft"
schedule = "on_new"
'''
WISE = '[engines.wise]\nkind = "model"\nruns = "local"\nstrong = true\n'
FINDING = {"file": "fixed.txt", "line": 1, "wrong": "it forgets the penguins", "input": "an empty aquarium"}
WORDS = "MY OWN ACCOUNT"   # what the coder says of its change


def found(*findings):
    return [{"kind": "report", "content": {"findings": list(findings)}}]


class ReviewedBefore(Fixture):
    def setUp(self):
        super().setUp(); self.coded, self.given = [], []
        settings = self.app / ".nyx/app.toml"
        settings.write_text(settings.read_text().replace('reads = ["finder"]\nmakes = ["pull-request"]\n', 'reads = ["finder"]\nmakes = ["pull-request"]\nreviewed_by = "critic"\n') + CRITIC)
        (self.app / ".nyx/jobs/critic.md").write_text("look closely\n"); (self.app / ".nyx/cases/critic.toml").write_text("")
        self.host(test_flow.HOST + WISE); self.commit("a critic")
    def host(self, text): (self.home.config / "host.toml").write_text(text)
    def read(self, *args): return subprocess.run(["git", "-C", str(self.app), *args], check=True, capture_output=True, text=True).stdout.strip()
    def coder(self, second=None):
        """In a coding engine's place: it writes another line each time; `second` does its work from the first revision on."""
        def engine(app, job, brief, inputs, folder):
            self.coded.append((brief, inputs))
            if second and len(self.coded) > 1: return second(pathlib.Path(folder))
            (pathlib.Path(folder) / "fixed.txt").write_text(f"{len(self.coded)}\n"); return f"{WORDS} {len(self.coded)}"
        return engine
    def wise(self, *answers):
        """In a strong model's place: it keeps what it was given and answers by turn, the last answer again and again."""
        def engine(app, job, brief, inputs):
            self.assertEqual(job, "critic"); self.given.append((brief, inputs)); answer = answers[min(len(self.given), len(answers)) - 1]
            if isinstance(answer, Exception): raise answer
            return answer
        return engine
    def test_while_a_change_is_read_the_page_names_who_reads_it_and_since_when(self):
        import ui
        seen = []
        def reads(app, job, brief, inputs):
            fresh = run.Home(self.home.config, self.home.data); (one,) = [each for each in service.doing(fresh) if each["job"] == "fix"]
            seen.append((one["review"], one["review since"] >= one["since"], ui.under_way(fresh, ui.Piece("t", "working", (0, 1), "fix", "", "", {}, {"app": "example"})))); return found()
        self.proposed(reads); ((by, later, told),) = seen
        self.assertEqual((by, later), ("critic", True)); self.assertIn("<b>critic</b> is reading the change that fix made", told); self.assertNotIn("is building", told)
        with run.noted(self.home, "example", "fix"):
            with self.assertRaises(ValueError), run.noted_review(self.home, "example", "fix", "critic"): raise ValueError
            self.assertNotIn("review", service.at_it_now(self.home)[0])   # over, however it ended
    def proposed(self, wise, coder=None):
        """One cycle, and the one pull request it proposed."""
        happened = self.happened({"plain": test_flow.analyst, "coder": coder or self.coder(), "wise": wise})
        pulls = [one for one in self.state_items() if one["kind"] == "pull-request"]; self.assertEqual(len(pulls), 1, happened)
        return pulls[0]
    def commits(self, pull): return int(self.read("rev-list", "--count", f"origin/main..{pull['content']['branch']}"))

    def test_a_change_in_which_nothing_is_found_is_proposed_with_that_said_first(self):
        pull = self.proposed(self.wise(found()))
        self.assertTrue(pull["content"]["summary"].startswith("Reviewed by critic before it was opened: nothing found."), pull["content"]["summary"]); self.assertIn(WORDS, pull["content"]["summary"])
        self.assertEqual((len(self.coded), len(self.given), self.commits(pull), pull["status"]), (1, 1, 1, "held"))
        self.assertEqual(service.report(self.home)["counted"][("example", "critic")]["review done"], 1)

    def test_what_is_found_goes_back_to_the_coder_and_its_revision_is_one_further_commit(self):
        pull = self.proposed(self.wise(found(FINDING), found())); content = pull["content"]
        self.assertEqual((len(self.coded), len(self.given)), (2, 2)); self.assertNotIn("review", [one["id"] for one in self.coded[0][1]])
        (review,) = [one["text"] for one in self.coded[1][1] if one["id"] == "review"]
        for part in ("fixed.txt", "line 1", FINDING["wrong"], FINDING["input"]): self.assertIn(part, review)
        self.assertNotIn(FINDING["wrong"], self.coded[1][0])                                                  # data, never among the instructions
        self.assertEqual(self.commits(pull), 2); self.assertEqual(content["commit"], self.read("rev-parse", content["branch"])); self.assertEqual(self.read("show", f"{content['branch']}:fixed.txt"), "2")
        self.assertTrue(content["summary"].startswith("Reviewed by critic before it was opened: nothing found, after 1 revision(s).")); self.assertIn(f"Revised before it was opened: {WORDS} 2", content["summary"])
        self.assertIn("+2", self.given[1][1][2]["text"])                                                      # the second review is of the change as it is now
        st = self.home.state(); self.assertEqual((st.rounds(pull["id"]), st.starts_since("example", "coding", 0)), ([], 2)); st.db.close()   # the authority's own rounds are untouched

    def test_what_is_found_every_time_is_proposed_with_what_still_stands_and_kept_out_of_the_ledger(self):
        pull = self.proposed(self.wise(found(FINDING))); summary = pull["content"]["summary"]
        self.assertEqual((len(self.coded), len(self.given), self.commits(pull)), (1 + nyx.REVISIONS, nyx.REVISIONS + 1, 1 + nyx.REVISIONS))
        self.assertTrue(summary.startswith(f"critic reviewed this before it was opened, and 1 finding(s) still stand after {nyx.REVISIONS} revision(s), listed at the end.\n\n"), summary)
        self.assertTrue(summary.endswith(f"\n\nWhat critic found, which still stands:\n- fixed.txt, line 1: {FINDING['wrong']}; with: {FINDING['input']}"), summary)
        for number in range(1, nyx.REVISIONS + 2): self.assertIn(f"{WORDS} {number}", summary)
        ledger = self.home.ledger.read_text()
        for words in (FINDING["wrong"], FINDING["input"]): self.assertNotIn(words, ledger)
        self.assertEqual([line["count"] for line in service.log(self.home, limit=None) if line.get("stage") == "review"], [1] * (nyx.REVISIONS + 1))

    def test_the_reviewer_is_given_the_task_the_tests_and_the_change_and_not_the_coders_own_words(self):
        self.proposed(self.wise(found(FINDING), found()))
        for brief, inputs in self.given:
            self.assertEqual([one["id"] for one in inputs], ["task", "tests", "change"]); self.assertNotIn(WORDS, brief + str(inputs)); self.assertIn("look closely", brief)
        task, tests, change = (one["text"] for one in self.given[0][1])
        self.assertIn("fixed.txt is missing", task); self.assertIn("2 passed, 0 failed", tests); self.assertIn("all good", tests); self.assertIn("+++ b/fixed.txt", change); self.assertIn("+1", change)

    def test_a_change_that_could_not_be_reviewed_is_proposed_all_the_same_with_the_reason(self):
        full = test_flow.HOST + WISE
        def halts(app, job, brief, inputs, folder):
            self.home.stop_file.touch(); return test_flow.coder(app, job, brief, inputs, folder)
        for name, host, answer, coder, why, asked in (("no strong engine", test_flow.HOST, found(), None, "strong", 0), ("switched off", full, found(), None, "critic is switched off", 0),
                ("it fails", full, engines.Failed("it gave up"), None, "it gave up", 1), ("no such list", full, [{"kind": "report", "content": {"text": "fine"}}], None, "not in the form asked for", 1),
                ("a cap of 0", test_flow.HOST + WISE.replace('"local"', '"outside"\nmonthly_cap = 0'), found(), None, "0 of 0 spent this month", 0),
                ("the engine that made it", full + '[applications.example.engines]\ncritic = "coder"\n', found(), None, "engine 'coder' made the change", 0), ("a stop", full, found(), halts, "stopped: ", 0)):
            with self.subTest(name):
                self.tearDown(); self.setUp(); self.host(host)
                if name == "switched off": self.settings("[jobs.critic]\nenabled = true", "[jobs.critic]\nenabled = false")
                summary = self.proposed(self.wise(answer), coder)["content"]["summary"]
                self.assertTrue(summary.startswith("Not reviewed: "), summary); self.assertIn(why, summary.split("\n")[0]); self.assertEqual(len(self.given), asked)
                self.assertEqual(service.report(self.home)["counted"][("example", "critic")]["review skipped"], 1)

    def test_a_revision_that_comes_to_nothing_leaves_the_first_change_with_what_was_found(self):
        def breaks(folder): (folder / "broken.txt").write_text("x"); return "put right"
        def fails(folder): raise engines.Failed("out of steps")
        for second, why in ((breaks, "it breaks tests that pass without it"), (lambda folder: "nothing to do", "it changed no file"), (fails, "out of steps")):
            with self.subTest(why):
                self.tearDown(); self.setUp(); self.settings('"echo all good"', '"test ! -f broken.txt"')
                pull = self.proposed(self.wise(found(FINDING)), self.coder(second)); summary = pull["content"]["summary"]
                self.assertTrue(summary.startswith("critic reviewed this before it was opened, and 1 finding(s) still stand, listed at the end. It was not revised further: "), summary)
                self.assertIn(why, summary.split("\n")[0]); self.assertIn(FINDING["wrong"], summary); self.assertEqual((self.commits(pull), len(self.given)), (1, 1))
                self.assertEqual(self.read("show", f"{pull['content']['branch']}:fixed.txt"), "1"); self.assertEqual(pull["content"]["paths"], ["fixed.txt"])

    def test_no_revision_is_started_past_the_days_limit(self):
        self.settings("[jobs.finder]", "[limits]\ncoding_tasks_a_day = 1\n[jobs.finder]")
        summary = self.proposed(self.wise(found(FINDING)))["content"]["summary"]
        self.assertEqual(len(self.coded), 1); self.assertIn("coding tasks a day: 1 of 1", summary); self.assertIn(FINDING["wrong"], summary)
        st = self.home.state(); self.assertEqual(st.starts_since("example", "coding", 0), 1); st.db.close()

    def test_a_program_looks_at_the_change_in_a_copy_that_is_then_removed(self):
        where, diff = self.root / "where", self.root / "diff"
        script = r'''pwd > "$1"; base=$(printf %s "$0" | sed -n 's/.*git diff \([0-9a-f]\{40\}\) HEAD.*/\1/p'); git diff "$base" HEAD > "$2"; echo spoiled > fixed.txt; echo more > new.txt; echo '{"proposals": [{"kind": "report", "content": {"findings": []}}]}' '''
        program = engines.spoken({"kind": "model", "runs": "local", "command": ["sh", "-c", script, "{task}", str(where), str(diff)]}, self.home.data)
        self.host(test_flow.HOST + WISE + 'command = ["sh"]\nsealed = true\n')   # what the owner's settings say of it: a program, started in a room
        pull = self.proposed(program); branch, folder = pull["content"]["branch"], pathlib.Path(where.read_text().strip())
        self.assertTrue(pull["content"]["summary"].startswith("Reviewed by critic")); self.assertEqual(folder, (self.home.data / "work/example/look-critic").resolve())
        self.assertIn("+++ b/fixed.txt", diff.read_text()); self.assertIn("+1", diff.read_text())
        self.assertEqual(self.read("show", f"{branch}:fixed.txt"), "1"); self.assertEqual(self.read("diff", "--name-only", "origin/main", branch), "fixed.txt")   # nothing it wrote reached the branch
        self.assertNotIn("new.txt", self.read("ls-tree", "-r", "--name-only", "origin/main").split()); self.assertFalse((self.app / "new.txt").exists())
        self.assertFalse(folder.exists()); self.assertEqual(len(self.read("worktree", "list").splitlines()), 1)

    def test_a_program_is_handed_a_long_change_whole_and_one_too_long_is_said_to_be_seen_in_part(self):
        def much(lines, line):
            def engine(app, job, brief, inputs, folder): (pathlib.Path(folder) / "fixed.txt").write_text(line * lines + "the very end\n", encoding="utf-8"); return "wrote much"
            return engine
        plain, far = "a line of the change\n", "строка изменения\n"   # the second takes two bytes for a letter: what a command holds is counted in bytes
        for lines, line, more, whole in ((3000, plain, "", True), (6000, plain, "", False), (3000, plain, "room = 9000\n", False), (3000, plain, "room = 80000\n", True), (2000, far, "", True), (5000, far, "", False)):
            with self.subTest(lines=lines, line=line, more=more):
                self.tearDown(); self.setUp(); seen = self.root / "seen"
                program = engines.spoken({"kind": "model", "runs": "local", "command": ["sh", "-c", """printf %s "$0" > "$1"; echo '{"proposals": [{"kind": "report", "content": {"findings": []}}]}' """, "{task}", str(seen)], **({"room": int(more.split("=")[1])} if more else {})}, self.home.data)
                self.host(test_flow.HOST + WISE + 'command = ["sh"]\nsealed = true\n' + more)
                summary = self.proposed(program, much(lines, line))["content"]["summary"]
                self.assertEqual("the very end" in seen.read_text(encoding="utf-8"), whole); self.assertEqual(summary.startswith("Reviewed by critic before it was opened: nothing found."), whole, summary[:200])
                if not whole: self.assertTrue(summary.startswith("Reviewed only in part by critic"), summary[:200]); self.assertIn("could only look up the rest", summary)

    def test_a_model_is_shown_the_files_with_the_change_in_them(self):
        said, turns = ['{"read": [{"path": "fixed.txt", "from": 1, "to": 1}]}', '{"proposals": [{"kind": "report", "content": {"findings": []}}]}'], []
        def ask(system, given): turns.append(given[-1]["content"]); return said[len(turns) - 1]
        self.assertTrue(self.proposed(engines.asking(ask, engines.ROOM))["content"]["summary"].startswith("Reviewed by critic"))
        self.assertIn("The files of the change:\n", turns[0]); self.assertIn("1: 1", turns[1])

    def test_a_review_of_only_a_part_is_never_said_to_be_of_the_whole(self):
        def much(app, job, brief, inputs, folder): (pathlib.Path(folder) / "fixed.txt").write_text('"a quoted line"\n' * 3000); return "wrote much"
        turns = []
        def ask(system, given): turns.append(given[-1]["content"]); return '{"proposals": [{"kind": "report", "content": {"findings": []}}]}'
        summary = self.proposed(engines.asking(ask, engines.ROOM), much)["content"]["summary"]
        self.assertTrue(summary.startswith("Reviewed only in part by critic before it was opened, since it was shown the first "), summary); self.assertIn("nothing found in that part.", summary)
        self.assertIn("(cut here: the rest is longer than can be shown)", turns[0]); self.assertNotIn("too long to pass on", turns[0])   # what was cut is what Nyx cut, and says so
        self.assertEqual(service.report(self.home)["counted"][("example", "critic")]["review partly"], 1)

    def test_a_finding_that_quotes_a_key_takes_only_itself_out_at_the_code_host(self):
        import codehost
        pull = self.proposed(self.wise(found(FINDING | {"input": "a sign-up with bob" + "@shop.org"})))
        told = codehost.told_outside(self.home, run.applications(self.home)["example"], pull["content"])
        self.assertNotIn("bob@", told); self.assertIn("1 finding(s) still stand", told); self.assertIn(WORDS, told); self.assertIn("left out", told)

    def test_the_first_account_of_a_change_is_not_lost_behind_a_long_revision(self):
        def long(folder): (folder / "fixed.txt").write_text("again\n"); return "z" * 5000
        summary = self.proposed(self.wise(found(FINDING), found()), self.coder(long))["content"]["summary"]
        self.assertIn(f"{WORDS} 1", summary); self.assertIn("Revised before it was opened: (its end) zzz", summary)

    def test_the_reviewer_is_told_what_the_job_is_for_and_that_a_proof_is_meant_to_fail(self):
        self.proposed(self.wise(found())); (brief, _), = self.given
        purpose = run.applications(self.home)["example"].config["jobs"]["fix"]["purpose"]
        self.assertIn(f"made by the job fix, whose purpose is: {purpose}.", brief); self.assertNotIn(run.PROVES, brief)
        application, config = run.applications(self.home)["example"], None
        config = copy.deepcopy(application.config); config["jobs"]["fix"]["proof"] = True
        st = self.home.state(); self.addCleanup(st.db.close)
        commit = self.read("rev-parse", "origin/main")
        run.asked_to_review(self.home, st, run.dataclasses.replace(application, config=config), "fix", {"id": "x", "text": "a fault"}, {"commit": commit, "checked": "0 passed, 1 failed", "ran": ""}, {"wise": self.wise(found())}, self.home.host(), "coder")
        self.assertIn(run.PROVES, self.given[-1][0])

    def test_a_text_is_cut_by_what_it_takes_as_json(self):
        import json
        for text in ("", "plain", '"' * 50, "a\n" * 40, "é\\" * 30):
            for most in (-5, 0, 1, 7, 60, 500):
                for end in (False, True):
                    for bytes in (False, True):
                        part = run.within(text, most, end, bytes); written = json.dumps(part, ensure_ascii=False)
                        self.assertLessEqual(len(written.encode() if bytes else written) - 2, max(most, 0)); self.assertTrue(text.endswith(part) if end else text.startswith(part))
        self.assertEqual(run.within("a\nb", 4), "a\nb"); self.assertEqual(run.within("a\nb", 3), "a\n"); self.assertEqual(run.within("a\nb", 3, end=True), "\nb")

    def test_a_finding_about_no_one_line_is_taken(self):
        one = FINDING | {"line": 0}; self.assertEqual(run.findings_of(found(one)), [one]); self.assertEqual(run.found_words([one]), f"- fixed.txt: {FINDING['wrong']}; with: {FINDING['input']}")

    def test_settings_that_name_no_fit_reviewer_are_refused(self):
        sound = nyx.load(nyx.read_folder(self.app))[0]; self.assertEqual(nyx.shape(sound), [])
        def wrong(job, **values):
            config = copy.deepcopy(sound); config["jobs"][job].update(values)
            return [problem for problem in nyx.shape(config) if "reviewed_by" in problem]
        for job, values in (("finder", {"reviewed_by": "critic"}), ("fix", {"reviewed_by": "fix"}), ("fix", {"reviewed_by": "nobody"}), ("critic", {"strong": False}), ("critic", {"makes": ["item"]}),
                            ("critic", {"makes": ["report", "item"]}), ("critic", {"reads": ["fix", "code"]}), ("critic", {"reads": ["fix", "finder"]}), ("critic", {"reads": ["finder"]})):
            with self.subTest(job=job, **values): self.assertTrue(wrong(job, **values))
        self.assertEqual(wrong("critic", enabled=False), [])                                                  # one that is switched off is said where a change is not reviewed

    def test_a_reviewer_outside_this_computer_is_shown_no_code_that_may_not_leave(self):
        self.settings('visibility = "public"', 'visibility = "private"'); self.host(test_flow.HOST + WISE.replace('"local"', '"outside"\nmonthly_cap = 50'))
        summary = self.proposed(self.wise(found()))["content"]["summary"]
        self.assertEqual(self.given, []); self.assertTrue(summary.startswith("Not reviewed: ")); self.assertIn("doesn't let its code leave", summary)

    def test_an_answer_is_used_whole_or_not_at_all(self):
        self.assertEqual(run.findings_of(found()), []); self.assertEqual(run.findings_of(found(FINDING)), [FINDING])
        for answer in (None, [], {}, ["x"], found() * 2, [{"kind": "item", "content": {"findings": []}}], [{"kind": "report", "content": []}], [{"kind": "report", "content": {"findings": "none"}}], found("x"),
                       *(found(FINDING, FINDING | {field: value}) for field, value in (("line", -1), ("line", True), ("line", "1"), ("file", ""), ("wrong", "  "), ("input", None)))):
            with self.subTest(answer=answer): self.assertIsNone(run.findings_of(answer))
        (one,) = run.findings_of(found(FINDING | {"wrong": "two\nlines " + "x" * 1000})); self.assertTrue(one["wrong"].startswith("two lines x")); self.assertEqual(len(one["wrong"]), run.FOUND_LONG)
        many = run.findings_of(found(*[FINDING] * (run.FOUND + 3))); self.assertEqual((len(many), many[-1]), (run.FOUND + 1, {"more": 3})); self.assertTrue(run.found_words(many).endswith("\n- and 3 more"))


if __name__ == "__main__":
    unittest.main()
