# SPDX-License-Identifier: AGPL-3.0-only
"""The owner's notes for every application, and an application's own notes."""
import contextlib, io, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run, service
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests
KEY = "AKIA" + "A" * 16   # written in two parts: tests/test_public.py refuses a file that holds what looks like a key
OWNERS, OWN = "The owner's notes for every application on this computer:", "The application's own notes, kept in its repository for every job of it:"


class Kept(Fixture):
    def command(self, *args):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = nyx.command(self.home, args[0], list(args[1:]), run, service)
        return code, said.getvalue()

    def test_a_note_is_kept_in_the_config_folder_listed_by_number_and_removed(self):
        notes = self.home.config / "notes.md"
        self.assertEqual(service.remember(self.home, "  answer in  plain words ", "the-owner"), {"result": "remembered", "reason": f"note 1 kept in {notes}"})
        self.assertEqual(service.remember(self.home, "never name a customer", "the-owner")["result"], "remembered")
        self.assertEqual(notes.read_text(), "answer in plain words\nnever name a customer\n")
        self.assertEqual(service.notes(self.home)["notes"], ["answer in plain words", "never name a customer"])
        self.assertEqual(run.git(self.app, "status", "--porcelain"), "")   # nothing of it is in the repository
        self.assertEqual(service.remember(self.home, "answer in plain words", "the-owner"), {"result": "refused", "reason": "it is kept already, as note 1"})
        self.assertEqual(service.forget(self.home, "1", "the-owner"), {"result": "forgot", "reason": "note 1 removed: answer in plain words"})
        for number in ("2", "0", "x", "", "-1", None):
            self.assertEqual(service.forget(self.home, number, "the-owner")["result"], "refused", number)
        self.assertEqual(notes.read_text(), "never name a customer\n")   # a number no note has removed none
        self.assertEqual(service.forget(self.home, "1", "the-owner")["result"], "forgot"); self.assertFalse(notes.exists())
        self.assertEqual(service.forget(self.home, "1", "the-owner"), {"result": "refused", "reason": "no note has the number '1': there are no notes"})
        lines = [line for line in service.log(self.home, limit=None) if line.get("stage") == "notes"]
        self.assertEqual([(line["result"], line["by"], line["count"]) for line in lines], [("remembered", "the-owner", 1), ("remembered", "the-owner", 2), ("forgot", "the-owner", 1), ("forgot", "the-owner", 0)])
        self.assertNotIn("plain words", str(lines)); self.assertNotIn("customer", str(lines))   # the ledger says that a note was kept, never its words

    def test_a_note_with_a_key_without_words_or_past_the_size_is_refused(self):
        notes = self.home.config / "notes.md"
        self.assertEqual(service.remember(self.home, f"the key is {KEY}", "the-owner"), {"result": "refused", "reason": "the note holds a key, and is not kept"})
        self.assertEqual(service.remember(self.home, "write to someone" + "@" + "mail.test", "the-owner"), {"result": "refused", "reason": "the note holds an email address, and is not kept"})
        self.assertEqual(service.remember(self.home, "  ", "the-owner"), {"result": "refused", "reason": "a note needs words"})
        self.assertEqual(service.remember(self.home, None, "the-owner")["result"], "refused")
        self.assertFalse(notes.exists())
        with unittest.mock.patch.object(nyx, "OWNER_NOTES", 30):
            self.assertEqual(service.remember(self.home, "x" * 29, "the-owner")["result"], "remembered")
            self.assertEqual(service.remember(self.home, "y", "the-owner"), {"result": "refused", "reason": "with it the notes would be 32 bytes, more than the 30 they may be: shorten it, or nyx forget <number> removes one"})
        self.assertEqual(service.notes(self.home)["notes"], ["x" * 29]); self.assertEqual(notes.read_text(), "x" * 29 + "\n")

    def test_notes_changed_by_hand_are_held_to_the_same_rules_where_they_are_read(self):
        notes = self.home.config / "notes.md"
        notes.write_text(f"one\nthe key is {KEY}\n")
        self.assertEqual(run.owner_notes(self.home), (["one", f"the key is {KEY}"], "note 2 holds a key: nyx forget 2 removes it"))
        self.assertEqual(service.remember(self.home, "more", "the-owner"), {"result": "refused", "reason": "note 2 holds a key: nyx forget 2 removes it"})
        self.assertEqual(service.forget(self.home, "2", "the-owner")["result"], "forgot")
        self.assertEqual(run.owner_notes(self.home), (["one"], ""))
        with unittest.mock.patch.object(nyx, "OWNER_NOTES", 3):
            self.assertEqual(run.owner_notes(self.home), (["one"], "the notes are 4 bytes, more than the 3 they may be: nyx forget <number> removes one"))
            self.assertEqual(service.remember(self.home, "m", "the-owner")["result"], "refused")
        notes.write_bytes(b"\xff\n")
        self.assertEqual(run.owner_notes(self.home), ([], f"{notes} can't be read"))
        self.assertEqual(service.forget(self.home, "1", "the-owner"), {"result": "refused", "reason": f"{notes} can't be read"})
        self.assertEqual(notes.read_bytes(), b"\xff\n")   # what can't be read is not written over

    def test_the_commands_say_what_happened_and_exit_with_its_code(self):
        notes = self.home.config / "notes.md"
        self.assertEqual(self.command("remember")[1].splitlines()[0], 'no notes: nyx remember "<words>" keeps one for every application on this computer')
        self.assertEqual(self.command("remember", "answer in", "plain words"), (0, f"remembered: note 1 kept in {notes}\n"))
        self.assertEqual(self.command("remember")[1].splitlines()[0], "  1  answer in plain words")
        self.assertEqual(self.command("remember")[1].splitlines(), ["  1  answer in plain words", "told to every job that plain does, but to none that reads a change whose findings can leave this computer"])
        self.assertEqual(self.command("remember", KEY)[0], 4)
        self.assertEqual(self.command("forget", "7")[0], 4)
        self.assertEqual(self.command("forget", "1"), (0, "forgot: note 1 removed: answer in plain words\n"))
        self.assertIn("nyx remember", nyx.__doc__); self.assertIn("nyx forget <number>", nyx.__doc__)


class Told(Fixture):
    def cycle(self, runs="local"):
        """One cycle with an engine that keeps what each job was told."""
        seen = {}
        def engine(app, job, instructions, inputs):
            seen[job] = instructions; return []
        (self.home.config / "host.toml").write_text(test_path.HOST.replace('runs = "local"', f'runs = "{runs}"' + ("\nmonthly_cap = 5" if runs == "outside" else "")))
        run.cycle(self.home, {"plain": engine})
        return seen

    def test_an_engine_on_this_computer_is_told_the_owners_notes_and_one_outside_is_not(self):
        service.remember(self.home, "answer in plain words", "the-owner")
        told = self.cycle()["notes"]
        self.assertIn(f"\n\n{OWNERS}\n- answer in plain words\n", told)
        self.assertLess(told.index("what to do"), told.index("The owner's notes"))
        (self.app / "x.txt").write_text("x"); self.commit("more")
        seen = self.cycle("outside")
        self.assertIn("what to do", seen["notes"])
        for job, words in seen.items():   # no job's engine outside this computer is told one
            self.assertNotIn("plain words", words, job); self.assertNotIn("The owner's notes", words, job)
        self.assertEqual(service.notes(self.home)["told"], ["told to no job: no engine here runs on this computer", "not told to plain: an engine outside this computer is told none of the owner's notes"])
        host = {"engines": {"here": {"runs": "local"}, "there": {"runs": "outside"}}}
        self.assertEqual([bool(run.remembered(self.home, host, name)) for name in ("here", "there", "unknown")], [True, False, False])
        self.assertEqual(run.remembered(self.home, None, "here"), "")

    def test_the_status_says_who_is_told_and_notes_that_hold_a_key_are_told_to_no_job(self):
        self.assertEqual(service.notes(self.home)["told"], [])
        service.remember(self.home, "answer in plain words", "the-owner")
        self.assertEqual(service.notes(self.home)["told"], ["told to every job that plain does, but to none that reads a change whose findings can leave this computer"])
        (self.home.config / "notes.md").write_text(f"the key is {KEY}\n")
        self.assertEqual(service.notes(self.home)["told"], ["told to no job: note 1 holds a key: nyx forget 1 removes it"])
        told = self.cycle()["notes"]
        self.assertNotIn("The owner's notes", told); self.assertNotIn(KEY, told)
        (self.home.config / "notes.md").write_text("one\n" + "x" * nyx.OWNER_NOTES + "\n")   # too long: none of them is told, the short one neither
        (self.app / "x.txt").write_text("x"); self.commit("more")
        told = self.cycle()["notes"]
        self.assertIn("what to do", told); self.assertNotIn("The owner's notes", told)
        (self.home.config / "host.toml").write_text("not toml [")
        self.assertEqual(service.notes(self.home)["told"][0][:len("told to no job: the notes are")], "told to no job: the notes are")
        (self.home.config / "notes.md").write_text("one\n")
        self.assertEqual(service.notes(self.home)["told"], ["told to no job: host.toml is missing or not usable"])

    def test_a_note_changes_the_mark_of_what_a_job_is_told(self):
        def mark():
            st = self.home.state()
            try: return run.marked(self.home, st, run.applications(self.home)["example"], "notes")
            finally: st.db.close()
        first = mark()
        service.remember(self.home, "answer in plain words", "the-owner")
        self.assertNotEqual(mark(), first)
        service.forget(self.home, "1", "the-owner")
        self.assertEqual(mark(), first)
        (self.app / ".nyx/notes.md").write_text("Prices are in euro.\n"); self.commit("notes")
        self.assertNotEqual(mark(), first)

    def test_where_no_engine_runs_on_this_computer_a_note_changes_no_jobs_mark(self):
        (self.home.config / "host.toml").write_text(test_path.HOST.replace('runs = "local"', 'runs = "outside"\nmonthly_cap = 5'))
        def mark():
            st = self.home.state()
            try: return run.marked(self.home, st, run.applications(self.home)["example"], "notes")
            finally: st.db.close()
        first = mark()
        service.remember(self.home, "answer in plain words", "the-owner")
        self.assertEqual(mark(), first)   # no job is told it, so no job is another job for it

    def test_notes_that_cant_be_read_are_said_and_never_shown_as_none(self):
        (self.home.config / "notes.md").write_bytes(b"caf\xe9\n")
        self.assertEqual(service.notes(self.home)["told"], [f"told to no job: {self.home.config / 'notes.md'} can't be read"])
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(nyx.command(self.home, "remember", [], run, service), 0)
        self.assertIn("told to no job", said.getvalue()); self.assertNotIn("no notes", said.getvalue())

    def test_a_coding_engine_is_never_started_with_no_room_for_its_work(self):
        import engines
        mark = self.root / "started"
        engine = engines.coding({"command": ["touch", str(mark)], "room": 3000})
        with self.assertRaises(engines.Failed) as refused:
            engine("example", "notes", "x" * 2500, [{"id": "1", "text": "y" * 900}], self.root)
        self.assertIn("leaves no room for its work in the 3,000", str(refused.exception)); self.assertFalse(mark.exists())

    def test_every_job_is_told_its_applications_notes_from_the_main_branch_before_the_owners(self):
        service.remember(self.home, "answer in plain words", "the-owner")
        (self.app / ".nyx/notes.md").write_text("Prices are in euro.\n"); self.commit("notes")
        (self.app / ".nyx/notes.md").write_text("Prices are in dollars.\n")   # in the working folder only: not what the main branch says
        told = self.cycle()["notes"]
        self.assertIn(f"\n\n{OWN}\nPrices are in euro.\n", told); self.assertNotIn("dollars", told)
        self.assertLess(told.index("what to do"), told.index("The application's own notes")); self.assertLess(told.index("The application's own notes"), told.index("The owner's notes"))
        self.git("checkout", "--", ".nyx/notes.md"); (self.app / "x.txt").write_text("x"); self.commit("more")
        self.assertIn("Prices are in euro.", self.cycle("outside")["notes"])   # part of the repository: an engine outside is told them
        self.assertEqual(run.own_notes({}), ""); self.assertEqual(run.own_notes({"notes.md": b" \n"}), "")

    def test_check_refuses_notes_that_are_too_long_or_hold_a_key(self):
        files = nyx.read_folder(self.app)
        with unittest.mock.patch.object(nyx, "APP_NOTES", 10):
            self.assertEqual(nyx.load({**files, "notes.md": b"x" * 10})[1], [])
            self.assertEqual(nyx.load({**files, "notes.md": b"x" * 11}), (None, ["notes.md: it is 11 bytes, more than the 10 an application's notes may be"]))
        self.assertEqual(nyx.load({**files, "notes.md": f"the key is {KEY}".encode()})[1], ["notes.md contains a key"])

    def test_a_job_is_graded_with_the_notes_it_runs_with(self):
        (self.app / ".nyx/notes.md").write_bytes(b"Prices are in euro.\n"); (self.app / ".nyx/cases/notes.toml").write_bytes(b'[[case]]\ninput = "a change"\nmakes = 0\n')
        service.remember(self.home, "answer in plain words", "the-owner")
        heard = []
        def engine(app, job, text, inputs): heard.append(text); return []
        with unittest.mock.patch.object(run.engines_module, "available", lambda host, home=None: {"plain": engine}), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(nyx.grade(self.home, [str(self.app)]), 0)
        self.assertIn("Prices are in euro.", heard[0]); self.assertIn("answer in plain words", heard[0])
        (self.home.config / "host.toml").write_text(test_path.HOST.replace('runs = "local"', 'runs = "outside"\nmonthly_cap = 5'))
        heard.clear()
        with unittest.mock.patch.object(run.engines_module, "available", lambda host, home=None: {"plain": engine}), contextlib.redirect_stdout(io.StringIO()):
            nyx.grade(self.home, [str(self.app)])
        self.assertIn("Prices are in euro.", heard[0]); self.assertNotIn("plain words", heard[0])   # graded by an engine outside: none of the owner's notes

    def test_a_checkout_that_is_no_listed_application_is_graded_with_the_owners_notes_too(self):
        (self.app / ".nyx/cases/notes.toml").write_bytes(b'[[case]]\ninput = "a change"\nmakes = 0\n')
        service.remember(self.home, "answer in plain words", "the-owner"); (self.home.config / "apps").write_text("")
        heard = []
        def engine(app, job, text, inputs): heard.append(text); return []
        with unittest.mock.patch.object(run.engines_module, "available", lambda host, home=None: {"plain": engine}), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(nyx.grade(self.home, [str(self.app)]), 0)
        self.assertIn("answer in plain words", heard[0])


class Said(Fixture):
    def test_the_design_says_where_notes_are_kept_who_is_told_and_that_no_job_proposes_them(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        design, roadmap = (root / "docs/DESIGN.md").read_text(encoding="utf-8"), (root / "docs/ROADMAP.md").read_text(encoding="utf-8")
        for words in ('nyx remember "<words>"', "nyx forget <number>", "~/.config/nyx/notes.md", OWNERS, OWN, "An engine outside it is told none of them", "A job that proposes notes is not built",
                      f"at most {nyx.APP_NOTES:,} bytes", f"at most {nyx.OWNER_NOTES:,} bytes"):
            self.assertIn(words, design)
        self.assertNotIn("| notes and a plan | |", design)
        self.assertIn("`nyx remember`, `nyx forget`", roadmap)
        service.remember(self.home, "answer in plain words", "the-owner")   # the lines the design quotes are the ones the code tells
        self.assertIn(OWN, run.own_notes({"notes.md": b"x"})); self.assertIn(OWNERS, run.remembered(self.home, self.home.host(), "plain"))


if __name__ == "__main__":
    unittest.main()
