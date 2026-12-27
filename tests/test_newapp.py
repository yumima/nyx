# SPDX-License-Identifier: AGPL-3.0-only
"""A new application begun from its owner's words: one commit in a folder that held nothing, every job off, and the way to its first merge."""
import contextlib, io, itertools, os, pathlib, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import ledger, newapp, nyx, ops, run, service
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests
WORDS = 'a page that shows today\'s "date", with a \\ and a \U0001F4C5'
AT = "@"   # an address is put together here, so this file holds none


class New(Fixture):
    def setUp(self):
        Fixture.setUp(self); self.dates = self.root / "dates"
    def made(self, words=WORDS, answers=None, target=None):
        typed = iter(answers or ())
        return newapp.made(self.home, str(target or self.dates), words, (lambda question: next(typed)) if answers else None)
    def in_dates(self, *args):
        return subprocess.run(["git", "-C", str(self.dates), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout.strip()
    def listed(self): return (self.home.config / "apps").read_text()
    def lines(self): return [line for line in service.log(self.home, limit=None) if line.get("stage") == "new"]
    def nothing(self, said, words, folder=None):
        """Refused, for this reason, and nothing was left, listed or recorded."""
        self.assertTrue(said[0].startswith("refused: "), said); self.assertEqual(len(said), 1); self.assertIn(words, said[0])
        self.assertFalse(os.path.lexists(folder or self.dates)); self.assertEqual(self.listed(), f"{self.app}\n"); self.assertEqual(self.lines(), [])
        self.assertEqual(list(self.root.rglob(".nyx-new.*")), [])

    def test_one_commit_with_the_words_and_every_job_at_rest(self):
        said = self.made(answers=("", "a phone", "?", "")); self.assertTrue(said[0].startswith(f"made: {self.dates}"), said); self.assertFalse(any("NOT LISTED" in line for line in said))
        self.assertEqual(self.in_dates("rev-list", "--count", "--all"), "1"); self.assertEqual(self.in_dates("symbolic-ref", "HEAD"), "refs/heads/main")
        self.assertEqual((self.in_dates("remote"), self.in_dates("status", "--porcelain")), ("", "")); (self.root / "any").mkdir(); self.assertEqual(self.dates.stat().st_mode, (self.root / "any").stat().st_mode)
        app = run.applications(self.home)["dates"]; self.assertEqual(app.problems, []); config = app.config
        self.assertEqual((config["about"], config["authority"]["people"], config["visibility"]), (WORDS, ["the-owner"], "private"))
        self.assertFalse(any(job["enabled"] for job in config["jobs"].values())); self.assertLessEqual({"planner", "builder"}, set(config["jobs"]))
        self.assertEqual(config["tests"], {"on_commit": [], "nightly": [], "weekly": []})
        decided, left = app.files["notes.md"].decode().split("## Not decided"); self.assertIn(WORDS, decided)
        self.assertIn("- What it runs on: a phone", decided); self.assertIn("- Who uses it: its owner alone", decided); self.assertIn("- Where it runs. Suggested:", left); self.assertEqual(left.count("Suggested:"), 1)
        (line,) = self.lines(); self.assertEqual((line["app"], line["result"], line["ref"], line["by"]), ("dates", "done", self.in_dates("rev-parse", "HEAD"), "the-owner"))
        self.assertEqual(ledger.verify(self.home.ledger), [])
        again = self.made(); self.assertIn("nyx add", again[0]); self.assertTrue(again[0].startswith("refused: ")); self.assertEqual(len(self.lines()), 1)   # done twice: the first stands as it was
    def test_without_anyone_to_ask_nothing_is_decided(self):
        self.made(); decided, left = (self.dates / ".nyx/notes.md").read_text().split("## Not decided")
        self.assertIn("- nothing yet", decided); self.assertEqual(left.count("Suggested:"), 4)
    def test_the_steps_offer_no_public_repository(self):
        said = "\n".join(self.made()); self.assertIn("gh repo create dates --private", said); self.assertNotIn("--public", said)
        places = [said.index(words) for words in ("enabled = true", "nyx connect", "nyx ask dates planner", "nyx desktop", "merge <branch>", "sh test.sh", "gh repo create", "nyx ready dates")]; self.assertEqual(places, sorted(places))
    def test_words_that_look_like_a_setting_stay_words(self):
        words = "a list where enabled = true and to_authority = [] are shown"; self.made(words)
        config = run.applications(self.home)["dates"].config; self.assertEqual(config["about"], words); self.assertFalse(any(job["enabled"] for job in config["jobs"].values()))
    def test_an_empty_folder_is_taken(self):
        self.dates.mkdir(); self.assertTrue(self.made()[0].startswith("made: ")); self.assertIn("dates", run.applications(self.home))

    def test_an_empty_folder_keeps_who_may_read_it(self):
        self.dates.mkdir(mode=0o700); self.assertTrue(self.made()[0].startswith("made: ")); self.assertEqual(self.dates.stat().st_mode & 0o777, 0o700)
        aside = self.root / "aside"; self.dates.rename(aside); self.dates.mkdir(mode=0o700)
        with unittest.mock.patch.object(run, "record", side_effect=OSError()): self.made()
        self.assertEqual((list(self.dates.iterdir()), self.dates.stat().st_mode & 0o777), ([], 0o700))
    def test_an_empty_folder_keeps_its_group(self):
        self.dates.mkdir(); others = [one for one in os.getgroups() if one != self.dates.stat().st_gid]
        if not others: self.skipTest("this account is in one group alone")
        try: os.chown(self.dates, -1, others[0])
        except OSError as error: self.skipTest(f"no folder can be given to another group here: {error}")   # in a room
        self.dates.chmod(0o2770); self.made(); now = self.dates.stat(); self.assertEqual((now.st_gid, now.st_mode & 0o7777), (others[0], 0o2770))
    def test_a_ledger_that_cannot_be_read_either_leaves_nothing(self):
        with unittest.mock.patch.object(run, "record", side_effect=OSError()), unittest.mock.patch.object(service, "log", side_effect=OSError()): said = self.made()
        self.nothing(said, "nothing was made")
    def test_the_folder_one_stands_in_is_taken_by_its_own_name(self):
        self.dates.mkdir(); self.addCleanup(os.chdir, os.getcwd()); os.chdir(self.dates); said = self.made(target=".")
        self.assertTrue(said[0].startswith(f"made: {self.dates.resolve()}"), said); self.assertTrue(any(f"cd {self.dates.resolve()}" in line and "still stands" in line for line in said)); self.assertIn("dates", run.applications(self.home))
        self.assertTrue(os.path.samefile(os.curdir, self.dates))
    def test_no_variable_of_the_terminal_steers_the_repository(self):
        (self.root / "objects").mkdir()
        with unittest.mock.patch.dict(os.environ, {"GIT_OBJECT_DIRECTORY": str(self.root / "objects"), "GIT_AUTHOR_NAME": "Sam", "GIT_COMMITTER_NAME": "Sam", "GIT_DIR": str(self.app / ".git")}): self.assertTrue(self.made()[0].startswith("made: "))
        self.assertEqual(self.in_dates("log", "-1", "--format=%an %cn"), "Nyx Nyx"); self.assertEqual(self.in_dates("fsck"), ""); self.assertEqual(list((self.root / "objects").iterdir()), [])
    def test_an_answer_is_never_cut(self):
        asked, typed = [], iter(("on a computer at home " * 12 + "but never at work", "at home, never at work", "", "", ""))
        def ask(question): asked.append(question); return next(typed)
        newapp.made(self.home, str(self.dates), WORDS, ask); self.assertIn("only its first 200 characters fit", asked[1])
        self.assertIn("- Who uses it: at home, never at work\n", (self.dates / ".nyx/notes.md").read_text())
    def test_one_that_has_its_line_stays_whatever_comes_right_after(self):
        real = run.record
        def record(*given, **named): real(*given, **named); raise KeyboardInterrupt
        with unittest.mock.patch.object(run, "record", side_effect=record): said = self.made()
        self.assertTrue(said[0].startswith("made: "), said); self.assertEqual(len(self.lines()), 1); self.assertEqual(self.lines()[0]["ref"], self.in_dates("rev-parse", "HEAD"))

    def test_what_it_refuses_leaves_nothing(self):
        self.nothing(self.made(""), "in some words"); self.nothing(self.made(" \n\x00 "), "in some words"); self.nothing(self.made("x" * 2001), "2000 characters")
        self.nothing(self.made("write to sam" + AT + "corp.com"), "an email address")
        self.nothing(self.made(answers=("", "", "ask sam" + AT + "corp.com", "")), "an email address")
        self.nothing(self.made(target=self.root / "to day"), "can't be an application's name", self.root / "to day")
        self.nothing(self.made(target=self.app / "dates"), "lies in a git repository", self.app / "dates")
        self.nothing(self.made(target=self.root / "nowhere" / "dates"), "is not a folder", self.root / "nowhere")
        (self.root / "other").mkdir(); self.nothing(self.made(target=self.root / "other" / "example"), "listed already", self.root / "other" / "example")
    def test_words_too_long_in_bytes_are_refused_before_a_question_and_told_how_many_fit(self):
        def ask(question): self.fail("nothing is asked")
        for letter, many in (("\u5b57", 1300), ("\u0436", 1990), ("\U0001F4C5", 1000)):
            said = newapp.made(self.home, str(self.dates), letter * many, ask); self.nothing(said, "characters too long"); self.assertNotIn("notes.md", said[0])
            fit = int(said[0].split("the first ")[1].split()[0]); self.assertIn(f"is {many - fit} characters too long", said[0])
            self.nothing(self.made(letter * (fit + 1)), "is 1 characters too long")
        self.assertTrue(self.made(letter * fit)[0].startswith("made: "))   # and that many do fit
    def test_an_answer_with_no_room_is_asked_for_again_and_the_others_are_kept(self):
        words, asked, typed = "\u5b57" * 1200, [], iter(("me", "\u7b54" * 100, "\u7b54" * 5, "", "?"))
        def ask(question): asked.append(question); return next(typed)
        self.assertTrue(newapp.made(self.home, str(self.dates), words, ask)[0].startswith("made: ")); self.assertEqual(len(asked), 5)
        self.assertTrue(asked[2].startswith("Too long for the notes")); self.assertIn("What does it run on?", asked[2])
        text = (self.dates / ".nyx/notes.md").read_text(encoding="utf-8"); self.assertIn("- Who uses it: me\n", text); self.assertIn("- What it runs on: " + "\u7b54" * 5 + "\n", text)
    def test_at_the_last_byte_enter_and_the_question_mark_always_fit(self):
        words = "\u5b57" * 1300; words = words[:newapp.fitting(words, newapp.beyond(words, {}))]; words += "x" * -newapp.beyond(words, {}); self.assertEqual(newapp.beyond(words, {}), 0)
        for typed in itertools.product(("", "?"), repeat=4):
            left = iter(typed); answers = newapp.answered(lambda question: next(left), words)
            self.assertLessEqual(len(newapp.notes(words, answers).encode("utf-8")), nyx.APP_NOTES); self.assertIsNone(next(left, None))
    def test_a_folder_that_holds_something_or_a_link_is_left_as_it_is(self):
        self.dates.mkdir(); (self.dates / "mine.txt").write_text("mine"); (said,) = self.made(); self.assertIn("nyx add", said)
        self.assertEqual([one.name for one in self.dates.iterdir()], ["mine.txt"])
        (self.root / "empty").mkdir(); (self.root / "link").symlink_to(self.root / "empty"); (said,) = self.made(target=self.root / "link"); self.assertTrue(said.startswith("refused: "))
        self.assertTrue((self.root / "link").is_symlink()); self.assertEqual(self.listed(), f"{self.app}\n")
    def test_a_stop_refuses_it_also_one_put_on_while_it_asks(self):
        def ask(question): self.home.stop_file.write_text(""); return ""
        self.nothing(newapp.made(self.home, str(self.dates), WORDS, ask), "stopped")
        self.nothing(self.made(), "stopped")
    def test_without_an_owner_it_says_how_to_name_one(self):
        for text in ("", "owner = 3\n"): (self.home.config / "host.toml").write_text(text); self.nothing(self.made(), "nyx init <account>")
    def failing(self, word, error):
        """subprocess.run as it is, but for git's `word`, which fails."""
        real = subprocess.run
        def ran(args, *more, **how):
            if word in args: raise error
            return real(args, *more, **how)
        return unittest.mock.patch.object(subprocess, "run", side_effect=ran)
    def test_a_commit_that_fails_leaves_nothing(self):
        for error in (subprocess.CalledProcessError(1, "git"), subprocess.TimeoutExpired("git", 120), OSError()):
            with self.failing("commit", error): said = self.made()
            self.nothing(said, "nothing was made")
        with self.failing("commit", KeyboardInterrupt()), self.assertRaises(KeyboardInterrupt): self.made()
        self.assertFalse(self.dates.exists()); self.assertEqual(list(self.root.glob(".nyx-new.*")), [])
    def test_one_that_cant_be_recorded_is_taken_away_again(self):
        with unittest.mock.patch.object(run, "record", side_effect=OSError()): self.nothing(self.made(), "nothing was made")
        self.dates.mkdir()
        with unittest.mock.patch.object(run, "record", side_effect=OSError()): self.assertTrue(self.made()[0].startswith("refused: "))
        self.assertEqual(list(self.dates.iterdir()), [])   # the empty folder that was there is there
    def test_one_that_cant_be_listed_is_said_to_be_made(self):
        for how in ({"side_effect": KeyboardInterrupt()}, {"return_value": (None, ["it can't be"])}):
            with unittest.mock.patch.object(ops, "add", **how): said = self.made()
            self.assertTrue(said[0].startswith("made: ")); self.assertTrue(any("NOT LISTED" in line and f"nyx add {self.dates}" in line for line in said), said)
            self.assertEqual(self.listed(), f"{self.app}\n"); self.dates.rename(self.root / f"aside-{len(self.lines())}")

    def test_at_rest_a_cycle_does_nothing(self):
        self.made(); self.assertEqual(run.cycle(self.home, test_path.ENGINES, app="dates"), [])
    def test_from_the_words_to_a_skeleton_the_owner_merged(self):
        self.made(answers=("", "", "?", ""))
        settings = self.dates / ".nyx/app.toml"; text = settings.read_text()
        for job in ("planner", "builder"): text = text.replace(f"[jobs.{job}]\nenabled = false", f"[jobs.{job}]\nenabled = true")
        settings.write_text(text); self.in_dates("commit", "-qam", "switched on"); main = self.in_dates("rev-parse", "main")
        (self.home.config / "host.toml").write_text(test_path.HOST + 'strong = true\n[engines.hand]\nkind = "coding"\nruns = "local"\ncommand = ["true"]\n'); told, tasks = [], []
        def plans(app, job, brief, inputs):
            told.append(brief); first = {"title": "the skeleton", "spec": "write test.sh", "test": "test.sh", "files": ["test.sh"], "risks": "none seen"}
            return [{"kind": "item", "content": first}, {"kind": "item", "content": {**first, "title": "the date", "spec": "show it", "after": "the skeleton"}}]
        def builds(app, job, brief, inputs, folder): tasks.append(inputs[0]); (pathlib.Path(folder) / "test.sh").write_text("true\n"); return "wrote it"
        cycle = lambda: run.cycle(self.home, {"plain": plans, "hand": builds}, app="dates")
        def pulls():
            st = self.home.state()
            try: return [one for one in st.items(app="dates") if one["kind"] == "pull-request"]
            finally: st.db.close()
        self.assertEqual(service.ask(self.home, "dates", "planner", "the first tasks", "the-owner")["result"], "asked"); cycle(); cycle()
        self.assertTrue(told); self.assertIn(WORDS, told[0]); self.assertIn("walking skeleton", told[0])
        (change,) = pulls(); branch = change["content"]["branch"]; self.assertTrue(branch.startswith("nyx/builder-"), branch); self.assertEqual(len(tasks), 1)   # the second waits for the first
        self.assertEqual(self.in_dates("rev-parse", "main"), main)   # Nyx merges nothing
        self.in_dates("merge", "-q", "--no-edit", branch); cycle()
        (done,) = [one for one in pulls() if one["id"] == change["id"]]; self.assertEqual((done["status"], done["reason"]), (run.DONE, "its change is in the main branch"))


class Command(Fixture):
    def test_the_command_says_what_happened_and_a_question_left_makes_nothing(self):
        def command(*rest):
            out = io.StringIO()
            with contextlib.redirect_stdout(out): code = nyx.command(self.home, "new", list(rest), run, service)
            return code, out.getvalue()
        with unittest.mock.patch.object(newapp, "made", return_value=["made: x", "Next:"]) as made:
            self.assertEqual(command("x", "a", "page"), (0, "made: x\nNext:\n")); self.assertEqual(made.call_args.args[1:3], ("x", "a page"))
        with unittest.mock.patch.object(newapp, "made", return_value=["refused: no"]): self.assertEqual(command("x", "a page"), (nyx.CODES["refused"], "refused: no\n"))
        for left in (KeyboardInterrupt, EOFError):
            with unittest.mock.patch.object(sys, "stdin") as stdin, unittest.mock.patch("builtins.input", side_effect=left):
                stdin.isatty.return_value = True; code, said = command(str(self.root / "dates"), "a page")
            self.assertEqual(code, nyx.CODES["refused"]); self.assertIn("left as it was; nothing was made", said); self.assertFalse((self.root / "dates").exists())
        self.assertIn("nyx new <folder>", nyx.__doc__)


if __name__ == "__main__":
    unittest.main()
