# SPDX-License-Identifier: AGPL-3.0-only
"""An application's chief, asked by its owner: held to every rule of an engine, kept for the owner alone, and ended when it is stopped."""
import contextlib, io, json, os, pathlib, shutil, subprocess, sys, threading, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, chief, connect, engines, nyx, ops, run, seal, service
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
PROGRAM = '''import pathlib, subprocess, sys, time
here = pathlib.Path(__file__).parent
with open(here / "ran", "a") as ran: ran.write("x")
asked = sys.argv[1].rpartition("--- the owner asks ---")[2]
if "DIE" in asked: print("half a secret", flush=True); sys.exit(3)
if "MUTE" in asked: sys.exit(0)
if "LONG" in asked:
    child = subprocess.Popen(["sleep", "60"])
    (here / "child.new").write_text(str(child.pid)); (here / "child.new").rename(here / "child")
    time.sleep(60)
print("\\n".join(sys.argv[1:]))
'''


@contextlib.contextmanager
def open_room(command, *given, **named): yield command


class Terminal(io.StringIO):
    def isatty(self): return True


class Chief(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.program = self.root / "prog.py"; self.program.write_text(PROGRAM); self.host()
        for patched in (unittest.mock.patch.object(seal, "available", return_value=True), unittest.mock.patch.object(seal, "room", open_room)):
            patched.start(); self.addCleanup(patched.stop)
    def host(self, app='chief = "wise"\n', cap=50, more="", **without):
        """host.toml with the outside engine `wise`; a field given by name takes the place of its line, None leaves it out."""
        lines = {"kind": '"model"', "runs": '"outside"', "monthly_cap": str(cap), "strong": "true", "sealed": "true", "command": json.dumps([sys.executable, str(self.program), "{task}"]), "only_reads": '["--read"]'} | without
        (self.home.config / "host.toml").write_text(test_path.HOST + "[engines.wise]\n" + "".join(f"{name} = {value}\n" for name, value in lines.items() if value is not None) + f"[applications.example]\n{app}" + more)
    def ask(self, words, about=None, app="example"): return chief.begin(self.home, app, words, about).answer()
    def refused(self, words="What is it?", about=None):
        with self.assertRaises(chief.Refused) as error: chief.begin(self.home, "example", words, about)
        return error.exception
    def ran(self): return len((self.root / "ran").read_text()) if (self.root / "ran").exists() else 0
    def counted(self):
        st = self.home.state()
        try: return st.asked_since("wise", 0)
        finally: st.db.close()
    def lines(self): return [(line["app"], line["engine"], line["result"]) for line in service.log(self.home, limit=None) if line.get("stage") == "chief"]
    def settings(self, was, now): (self.app / ".nyx/app.toml").write_text(test_path.APP.replace(was, now)); self.commit("other settings")
    def under_way(self, words="LONG", app="example"):
        """An asking that is being answered in another thread: (the thread, what it returned, the number of the program's child)."""
        (self.root / "child").unlink(missing_ok=True)
        asking, got = chief.begin(self.home, app, words), []
        beside = threading.Thread(target=lambda: got.append(asking.answer()), daemon=True); beside.start()
        self.until((self.root / "child").exists)
        return beside, got, int((self.root / "child").read_text())
    def until(self, so, seconds=20):
        end = time.monotonic() + seconds
        while not so():
            self.assertLess(time.monotonic(), end); time.sleep(0.02)
    def gone(self, pid):
        """Has this process ended? One nobody waited for yet still has its number."""
        try: os.kill(pid, 0)
        except ProcessLookupError: return True
        with contextlib.suppress(OSError): return pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z"
        return not os.path.isdir("/proc/self")   # without /proc one that is left as a number can't be told apart
    def nyx(self, *words, stdin=None):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), unittest.mock.patch.object(sys, "stdin", stdin or Terminal()):
            code = nyx.chief_asked(self.home, words[0], list(words[1:]), service)
        return code, said.getvalue()

    def test_an_answer_is_kept_and_the_chief_is_told_only_what_it_should_be(self):
        about = {"id": "", "title": "a title", "branch": "nyx/one", "address": ""}
        self.settings("[build]", "[data]\nbusiness_data_may_leave = true\n[build]")
        turn = self.ask("  Is <b>this</b> right?\r\nSay so.  ", about)
        self.assertEqual((turn["ended"], turn["words"], turn["engine"]), ("answered", "Is <b>this</b> right?\nSay so.", "wise"))
        self.assertTrue(turn["answer"].endswith("--read")); self.assertIn("you only read", turn["answer"])
        self.assertIn("--- data: what is open beside the owner's words ---\n" + json.dumps(about), turn["answer"]); self.assertIn("--- the owner asks ---\nIs <b>this</b> right?\nSay so.", turn["answer"])
        self.assertEqual(chief.turns(self.home, "example"), [turn])
        again = self.ask("And now?")["answer"]
        self.assertIn("--- the owner asked ---\nIs <b>this</b>", again); self.assertIn("--- you answered ---\n", again); self.assertEqual(self.counted(), 2)
        self.settings("[build]", "[build]")   # what was said about an item whose data may no longer leave is not told again
        self.assertNotIn("Is <b>this</b>", self.ask("Once more?")["answer"])
    def test_what_is_open_is_told_only_of_an_item_of_this_application(self):
        item = self.waiting(); found = chief.open_item(self.home, "example", item["id"])
        self.assertEqual((found["id"], found["branch"], found["address"]), (item["id"], "", "")); self.assertIn("New in", found["title"])
        self.assertIsNone(chief.open_item(self.home, "other", item["id"])); self.assertIsNone(chief.open_item(self.home, "example", "nothing"))
    def test_an_asking_that_is_open_is_told_whole_and_one_that_is_not_in_the_record_is_refused(self):
        st = self.home.state(); st.ask("a1", "example", "notes", "Move the shop\nto a new address", "the-owner"); st.db.close()
        found = chief.open_item(self.home, "example", "owner/a1"); self.assertEqual((found["id"], found["title"], found["asked"], found["of"]), ("owner/a1", "Move the shop", "Move the shop\nto a new address", "notes"))
        turn = self.ask("Why does this take so long?", found); self.assertEqual(turn["ended"], "answered"); self.assertIn(json.dumps(found), turn["answer"])
        self.assertIsNone(chief.open_item(self.home, "example", "owner/a2")); self.assertIn("carries business data", self.refused(about={**found, "id": "owner/a2"}).why)   # unknown is the worst
        st = self.home.state(); st.db.execute("update asks set app = 'other'"); st.db.close()
        self.assertIsNone(chief.open_item(self.home, "example", "owner/a1")); self.assertIn("carries business data", self.refused(about=found).why)
    def test_each_thing_a_chief_lacks_is_said_with_what_mends_it(self):
        path = self.home.config / "host.toml"
        def says(why, mend):
            error = self.refused(); self.assertIn(why, error.why); self.assertIn(mend, error.mend)
            stands = chief.standing(self.home, "example"); self.assertEqual((stands["state"], stands["why"], stands["mend"]), ("not set up", error.why, error.mend))
        path.unlink(); says("is not there", "nyx init <account>")
        path.write_text("owner = 3\n"); says("can't be used", "nyx check")
        self.host(app=""); says("no chief is named", 'chief = "claude-code-strong" under [applications.example] in ')
        self.host(app='chief = "nobody"\n'); says("not listed", "nyx connect engine nobody")
        self.host(app='chief = "plain"\n'); says("a chief is an engine called strong that is a program", "claude-code-strong")
        self.host(strong=None); says("a chief is an engine called strong that is a program", "strong = true under [engines.wise]")
        self.host(sealed=None); says("only sealed", "sealed = true under [engines.wise]")
        self.host(only_reads=None); says("only reads", "only_reads = [the words that let it only read]")
        self.host(only_reads=None, command='["claude", "-p", "{task}"]'); says("only reads", "only_reads = " + json.dumps(connect.KNOWN["claude-code-strong"]["only_reads"]))
        self.host(command='["no-such-program-here", "{task}"]'); says("is not installed", "nyx connect engine wise")
        self.host()
        with unittest.mock.patch.object(seal, "available", return_value=False): says(seal.MISSING, "")
        self.assertEqual(chief.standing(self.home, "example")["state"], "ready"); self.assertEqual((self.ran(), self.counted()), (0, 0))
    def test_a_stop_a_cap_and_what_may_not_leave_refuse_it_and_nothing_is_counted(self):
        service.stop(self.home, "the-owner"); error = self.refused(); self.assertIn("stopped", error.why); self.assertEqual(error.mend, "nyx resume")
        self.assertEqual(chief.standing(self.home, "example")["state"], "stopped"); service.resume(self.home, "the-owner")
        service.stop(self.home, "the-owner", "example"); self.assertEqual(self.refused().mend, "nyx resume example"); service.resume(self.home, "the-owner", "example")
        self.host(cap=0); self.assertIn("0 of 0", self.refused().why); self.assertEqual(chief.standing(self.home, "example")["state"], "stopped")
        self.host(app='chief = "wise"\nmonthly_cap = 0\n'); self.assertIn("its own monthly_cap", self.refused().why); stands = chief.standing(self.home, "example"); self.assertEqual(stands["state"], "stopped"); self.assertIn("its own monthly_cap", stands["why"])
        self.host(); item = self.waiting()
        st = self.home.state(); st.db.execute("update items set marks = 'P' where id = ?", (item["id"],)); st.db.close()
        self.assertIn("carries business data", self.refused(about=chief.open_item(self.home, "example", item["id"])).why)
        self.settings('visibility = "public"', 'visibility = "private"'); self.assertIn("its code leave", self.refused().why)
        stands = chief.standing(self.home, "example"); self.assertEqual(stands["state"], "not set up"); self.assertIn("its code leave", stands["why"])
        for words in ("", " \n ", "x" * (chief.WORDS + 1)): self.assertIn("an asking is some words", self.refused(words).why)
        self.assertEqual((self.ran(), self.counted(), set(self.lines()), chief.turns(self.home, "example")), (0, 0, {("example", "", "not asked")}, []))   # each refusal has its line
    def test_one_that_does_not_answer_is_said_as_that_and_can_be_asked_again(self):
        died = self.ask("DIE now"); self.assertEqual((died["ended"], died["answer"]), ("died", "")); self.assertIn("half a secret", died["why"])
        self.assertEqual(self.ask("MUTE")["ended"], "nothing")
        with unittest.mock.patch.object(engines, "LONGEST_ANSWER", 1): self.assertEqual(self.ask("LONG")["ended"], "late")
        self.assertEqual([turn["words"] for turn in chief.turns(self.home, "example")], ["DIE now", "MUTE", "LONG"])
        code, said = self.nyx("example", "DIE again"); self.assertEqual(code, 1); self.assertIn(chief.ENDED["died"], said); self.assertIn("nyx chief example --again", said)
        self.program.write_text('print("well\\x1b[31m now")'); code, said = self.nyx("example", "--again")
        self.assertEqual((code, said), (0, "well[31m now\n")); self.assertEqual(chief.turns(self.home, "example")[-1]["words"], "DIE again")
        self.assertEqual(self.nyx("example", "--again")[0], 4)   # what was answered is not asked again
    def test_it_is_ready_only_where_an_asking_would_start(self):
        self.assertEqual(chief.standing(self.home, "example")["state"], "ready"); self.settings("[build]", "nonsense = 1\n[build]")
        stands = chief.standing(self.home, "example"); self.assertEqual((stands["state"], stands["why"]), ("not set up", self.refused().why)); self.assertIn("not usable", stands["why"])
    def test_it_reads_what_was_merged_a_moment_ago_and_says_where_it_could_not(self):
        with unittest.mock.patch.object(chief.run, "main_ref", wraps=chief.run.main_ref) as asked: turn = self.ask("Is it in?")
        self.assertIn(True, [call.args[1] for call in asked.call_args_list]); self.assertFalse(turn["stale"]); self.assertNotIn("last fetched", turn["answer"])
        real = chief.run.main_ref
        with unittest.mock.patch.object(chief.run, "main_ref", lambda path, fetch: (real(path, False)[0], not fetch)):
            self.assertIn("as it was last fetched", self.ask("Is it in?")["answer"]); self.assertIn("(its remote did not answer", self.nyx("example", "Is it in?")[1])
    def test_a_signal_that_reached_it_just_before_nyx_is_told_as_an_end_from_outside_and_not_as_its_failure(self):
        self.addCleanup(engines.OVER.clear); self.program.write_text("import os, signal; os.kill(os.getpid(), signal.SIGTERM)"); last = lambda: chief.turns(self.home, "example")[-1]["ended"]
        with unittest.mock.patch.object(engines, "GRACE", 0.01): self.ask("What is it?")
        self.assertEqual(last(), "died"); asking = chief.begin(self.home, "example", "And then?"); threading.Timer(1, engines.OVER.set).start()
        with self.assertRaises(SystemExit): asking.answer()
        self.assertEqual(last(), "stopped")
    def test_one_of_this_computer_waits_its_turn_and_a_stop_ends_the_wait(self):
        self.host(runs='"local"', monthly_cap=None); asking, got = chief.begin(self.home, "example", "What is it?"), []
        with chief.state.line(self.home.data):   # another engine is at work
            beside = threading.Thread(target=lambda: got.append(asking.answer()), daemon=True); beside.start(); time.sleep(0.6)
            self.assertTrue(beside.is_alive()); self.assertEqual(self.ran(), 0); self.assertTrue(chief.stop(self.home, "example")); beside.join(10)
            self.assertEqual((got[0]["ended"], self.ran()), ("stopped", 0))
            asking = chief.begin(self.home, "example", "And then?"); self.addCleanup(engines.OVER.clear); engines.OVER.set()   # Nyx itself is being ended
            self.assertEqual((asking.answer()["ended"], self.ran()), ("stopped", 0)); engines.OVER.clear()
            asking = chief.begin(self.home, "example", "And now?"); beside = threading.Thread(target=lambda: got.append(asking.answer()), daemon=True); beside.start(); time.sleep(0.3)
        beside.join(20); self.assertEqual((got[1]["ended"], self.ran()), ("answered", 1))
    def test_an_answer_that_cant_be_kept_is_told_all_the_same(self):
        asking, full = chief.begin(self.home, "example", "What is it?"), OSError(28, "no space")
        with unittest.mock.patch.object(chief, "write", side_effect=full), unittest.mock.patch.object(chief.run, "record", side_effect=full): turn = asking.answer()
        self.assertEqual(turn["ended"], "answered"); self.assertIn("--read", turn["answer"]); self.assertIn("could not be kept", turn["lost"]); self.assertIn("the ledger", turn["lost"]); self.assertFalse(chief.answering(self.home, "example"))
        real, calls = chief.write, []
        def second(*given):
            calls.append(1)
            if len(calls) > 1: raise full
            real(*given)
        with unittest.mock.patch.object(chief, "write", second): code, said = self.nyx("example", "And now?")
        self.assertEqual(code, 0); self.assertIn("--read", said); self.assertIn("could not be kept", said)
        with unittest.mock.patch.object(pathlib.Path, "chmod", side_effect=full): self.assertIn("can't be kept in", self.refused().why)
    def test_what_a_nyx_that_died_left_of_an_answer_is_removed(self):
        git = lambda *args: subprocess.run(["git", "-C", str(self.app), *args], check=True, capture_output=True, text=True).stdout
        copy = chief.copy_of(self.home, "example"); log = pathlib.Path(f"{copy}.log")
        for removes in (lambda: chief.forget_old(self.home, time.time()), lambda: chief.clear(self.home, "example")):
            self.ask("What is it?"); git("worktree", "add", "-q", "--detach", str(copy), "HEAD"); log.write_text("half a secret")
            with chief.state.working(chief.folder(self.home), "example"):   # one that is at work keeps its own
                chief.forget_old(self.home, time.time())
            self.assertTrue(copy.exists() and log.exists()); removes()
            self.assertFalse(copy.exists() or log.exists()); self.assertEqual(len(git("worktree", "list").splitlines()), 1)
    def test_the_owners_stop_ends_it_and_all_it_started(self):
        self.assertFalse(chief.stop(self.home, "example"))
        for stop in (lambda: self.assertTrue(chief.stop(self.home, "example")), lambda: service.stop(self.home, "the-owner")):
            beside, got, child = self.under_way(); began = time.monotonic()
            stands = chief.standing(self.home, "example"); self.assertEqual((stands["state"], stands["engine"]), ("answering", "wise")); self.assertTrue(stands["since"])
            stop(); beside.join(15); self.assertFalse(beside.is_alive()); self.assertLess(time.monotonic() - began, 12)
            self.assertEqual((got[0]["ended"], chief.turns(self.home, "example")[-1]["ended"]), ("stopped", "stopped")); self.until(lambda: self.gone(child))
        service.resume(self.home, "the-owner"); self.assertEqual(self.ask("And now?")["ended"], "answered")   # an old stop ends nothing
    def test_one_asking_at_a_time_for_each_application(self):
        other = self.root / "other"; shutil.copytree(self.app / ".nyx", other / ".nyx")
        (other / ".nyx/app.toml").write_text(test_path.APP.replace('name = "example"', 'name = "other"'))
        for words in (("init", "-q", "-b", "main"), ("add", "-A"), ("commit", "-qm", "first")):
            subprocess.run(["git", "-C", str(other), "-c", "user.name=t", "-c", "user.email=t@example.com", *words], check=True, capture_output=True)
        (self.home.config / "apps").write_text(f"{self.app}\n{other}\n"); self.host(more='[applications.other]\nchief = "wise"\n')
        beside, got, _ = self.under_way()
        self.assertIn("one asking at a time", self.refused().why)
        with self.assertRaises(chief.Refused): chief.clear(self.home, "example")
        self.assertEqual(self.ask("And you?", app="other")["ended"], "answered")
        chief.stop(self.home, "example"); beside.join(15); self.assertEqual(got[0]["ended"], "stopped")
    def test_the_ledger_says_that_it_was_asked_and_never_a_word_of_it(self):
        self.ask("DIE unspeakable"); self.ask("unspeakable")
        self.assertEqual(self.lines(), [("example", "wise", result) for result in ("started", "died", "started", "answered")])
        said = self.home.ledger.read_text() + "\n".join(service.report_lines(self.home, 7, None)) + "".join(json.dumps(api.named(api.answer(self.home, path.partition("?")[0], {})), default=str) for path in api.PATHS if "<" not in path)
        for word in ("unspeakable", "half a secret", "you only read"): self.assertNotIn(word, said)
    def test_only_this_account_reads_what_is_kept_and_no_copy_is_left(self):
        self.ask("What is it?"); there = self.home.data / "chief"
        self.assertEqual([chief.file_of(self.home, "example").stat().st_mode & 0o777, there.stat().st_mode & 0o777], [0o600, 0o700]); self.assertEqual(list((there / "copies").iterdir()), [])
        self.assertEqual([one.name for one in self.home.data.iterdir() if not ops.MADE["data"].fullmatch(one.name)], [])   # a purge knows every name
    def test_what_was_said_is_gone_after_90_days_and_when_it_is_cleared(self):
        self.ask("What is it?"); later, path = time.time() + 91 * 86400, chief.file_of(self.home, "example")
        self.assertEqual(chief.turns(self.home, "example", later), []); self.assertEqual(len(chief.turns(self.home, "example")), 1)
        run.cycle(self.home, {}); self.assertTrue(path.exists()); run.cycle(self.home, {}, now=later); self.assertFalse(path.exists())
        self.ask("What is it?"); chief.clear(self.home, "example"); self.assertEqual((path.exists(), chief.turns(self.home, "example")), (False, []))
        path.write_text("{"); self.assertEqual(self.refused().mend, "nyx chief example --clear"); run.cycle(self.home, {}, now=later); self.assertTrue(path.exists())   # one that can't be read is left to the owner
        self.assertEqual(self.nyx("example", "--clear")[0], 0); self.assertFalse(path.exists())
    def test_a_turn_nobody_ended_is_said_as_died(self):
        self.ask("What is it?"); left = chief.turns(self.home, "example"); chief.write(self.home, "example", [left[0] | {"ended": "", "answer": ""}])
        self.assertIn(chief.ENDED["died"], self.nyx("example")[1]); self.ask("And now?")
        self.assertEqual([turn["ended"] for turn in chief.turns(self.home, "example")], ["died", "answered"]); self.assertIn(("example", "wise", "died"), self.lines())
    def test_no_cycle_starts_it(self):
        run.cycle(self.home, engines.available(self.home.host(), self.home) | test_path.ENGINES)
        run.cycle(self.home, test_path.ENGINES, due_only=True, app="example"); self.assertEqual((self.ran(), self.lines()), (0, []))
    def test_only_the_owners_settings_name_a_chief(self):
        self.assertIn("unknown setting: chief", nyx.load({"app.toml": ('chief = "wise"\n' + test_path.APP).encode()})[1])
        host = lambda grant={}, **engine: nyx.host_problems({"owner": "me", "engines": {"wise": {"kind": "model", "runs": "outside", "command": ["wise"], **engine}}, "applications": {"example": grant}})
        self.assertEqual(host({"chief": "wise"}, only_reads=["--read"]), [])
        for wrong in ("", 3, ["wise"]): self.assertEqual(host({"chief": wrong}), ["applications.example.chief must be the name of an engine"])
        said = "engines.wise.only_reads must be a list of the words that let its program only read"
        for wrong in ([], [""], [3], "--read"): self.assertIn(said, host(only_reads=wrong))
        self.assertIn(said, nyx.host_problems({"owner": "me", "engines": {"far": {"kind": "model", "runs": "outside"}, "wise": {"kind": "model", "runs": "outside", "only_reads": ["--read"]}}}))
    def test_the_command_asks_in_a_terminal_only(self):
        for words in ("What is it?", "--again"):
            code, said = self.nyx("example", words, stdin=io.StringIO()); self.assertEqual(code, 4); self.assertIn("refused: the chief is asked at the page or in a terminal", said)
        self.assertEqual(self.ran(), 0); code, said = self.nyx("example", stdin=io.StringIO()); self.assertEqual(code, 0); self.assertIn("ready, wise", said)
        code, said = self.nyx("example", "What is it?"); self.assertEqual(code, 0); self.assertIn("--read", said); self.assertIn("you asked wise:\nWhat is it?", self.nyx("example")[1])
        self.host(app=""); code, said = self.nyx("example", "What is it?"); self.assertEqual(code, 4); self.assertIn('To mend it: chief = "claude-code-strong"', said)
        with self.assertRaises(service.Unlisted): self.nyx("nobody")
    def test_ctrl_c_stops_it_and_the_right_to_ask_is_free_again(self):
        real = engines.coding
        def coding(setting, longest=None):
            made = real(setting, longest); made.say = unittest.mock.Mock(side_effect=KeyboardInterrupt); return made
        with unittest.mock.patch.object(engines, "coding", coding): code, said = self.nyx("example", "What is it?")
        self.assertEqual((code, said.strip()), (1, "stopped")); self.assertEqual(chief.turns(self.home, "example")[-1]["ended"], "stopped"); self.assertFalse(chief.answering(self.home, "example"))


if __name__ == "__main__":
    unittest.main()
