# SPDX-License-Identifier: AGPL-3.0-only
"""Removing Nyx: the plan that is said first, the typed word, what is refused, and what a step that failed leaves."""
import contextlib, hashlib, os, pathlib, plistlib, re, shutil, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import desktop, keys, nyx, ops, run, service
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
ROOT = pathlib.Path(__file__).resolve().parents[1]

FAKE = '''#!/bin/sh
echo "$(basename "$0") $*" >> "$FAKE_LOG"
case "$*" in
    *is-active*) if [ -e "$FAKE_ON" ]; then echo active; else echo inactive; exit 3; fi ;;
    print*) [ -e "$FAKE_ON" ] || { echo "Could not find service" >&2; exit 113; } ;;
    *" disable "*) rm -f "$HOME/.config/systemd/user/nyx.service" "$HOME/.config/systemd/user/default.target.wants/nyx.service" ;;
    *" stop "* | bootout*) [ -e "$FAKE_STUCK" ] || rm -f "$FAKE_ON" ;;
esac
'''


def picture(folder):
    """Every path under a folder with what it holds: two of them are equal only when nothing changed."""
    return {str(path.relative_to(folder)): os.readlink(path) if path.is_symlink() else hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "folder" for path in sorted(folder.rglob("*"))}


class Names(unittest.TestCase):
    def test_every_name_the_code_writes_in_its_data_folder_is_known_to_the_removal(self):
        """One that is not known is taken for the owner's, and a purge then refuses for good."""
        named = {name for path in (*ROOT.glob("*.py"), *ROOT.glob("network/*.py")) for name in re.findall(r'home\.data / "([^"]+)"', path.read_text())}
        self.assertTrue({"jobs", "goals", "deploys", "chief", "state.db"} <= named)
        self.assertEqual([name for name in sorted(named) if not ops.MADE["data"].fullmatch(name)], [])


class Uninstall(Fixture):
    def setUp(self):
        super().setUp()
        self.user, tools = self.root / "user", self.root / "tools"
        self.on, self.stuck, self.told = self.root / "on", self.root / "stuck", self.root / "told"
        self.program = self.user / ".local/share/nyx"; self.program.mkdir(parents=True); tools.mkdir(); self.told.write_text("")
        for name in ("systemctl", "launchctl", "xdg-user-dir", "gio", "gsettings", "defaults", "killall"): (tools / name).write_text(FAKE); (tools / name).chmod(0o755)
        for path in (*pathlib.Path(nyx.__file__).parent.glob("*.py"), pathlib.Path(nyx.__file__).with_name(".gitignore")): shutil.copy(path, self.program)
        self.at(self.program, "init", "-q", "-b", "main"); self.at(self.program, "remote", "add", "origin", "https://github.com/hanlexon/nyx"); self.at(self.program, "add", "-A"); self.at(self.program, "commit", "-qm", "v")
        self.at(self.program, "update-ref", "refs/remotes/origin/main", "HEAD")
        env = {"HOME": str(self.user), "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}", "FAKE_LOG": str(self.told), "FAKE_ON": str(self.on), "FAKE_STUCK": str(self.stuck), "NYX_HOME": "", "XDG_CONFIG_HOME": ""}
        for one in (unittest.mock.patch.dict(os.environ, env), *(unittest.mock.patch.object(module, "MAC", False) for module in (ops, desktop)), unittest.mock.patch.object(ops, "ENDS", 0), unittest.mock.patch.object(desktop, "account_home", lambda: self.user),
                    *(unittest.mock.patch.object(module, "__file__", str(self.program / f"{module.__name__}.py")) for module in (ops, desktop, nyx))):
            one.start(); self.addCleanup(one.stop)
    def at(self, folder, *args): return subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout
    def installed(self):
        """Everything Nyx puts on this account: the command, the entry, the service, a record and a key."""
        run.cycle(self.home, test_path.ENGINES); ops.command(); desktop.install()
        unit, script = self.home.config / ("io.github.yumima.nyx.plist" if ops.MAC else "nyx.service"), self.program / "nyx.py"
        text = plistlib.dumps({"Label": ops.AGENT, "ProgramArguments": [sys.executable, str(script), "run"]}).decode() if ops.MAC else test_path.UNIT.format(python=sys.executable, nyx=script)
        unit.write_text(text)
        loop = ops.loop_file(); loop.parent.mkdir(parents=True)
        if ops.MAC: loop.write_text(text)
        else:
            (loop.parent / "default.target.wants").mkdir(); loop.symlink_to(unit); (loop.parent / "default.target.wants/nyx.service").symlink_to(unit)
        self.on.write_text("")
        if not keys.MAC: self.key()
    def key(self, text="held"):
        path = keys.place(self.home, "example", "post"); path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text)
        return path
    def leave(self, *flags, typed=None):
        said, asks = [], []
        def ask(words): asks.append(words); return typed
        code = ops.uninstall(self.home, purge="purge" in flags, yes="yes" in flags, ask=None if typed is None else ask, say=said.append)
        self.asks = asks
        return code, "\n".join(said)
    def refuses(self, why, *flags):
        before = picture(self.root); code, said = self.leave(*(flags or ("purge", "yes")))
        self.assertEqual(code, 4, said); self.assertIn(why, said); self.assertIn("nothing was removed", said)
        self.told.write_text(""); after = picture(self.root); before["told"] = after["told"]; self.assertEqual(before, after)
    def files_left(self): return [path for path in self.user.rglob("*") if path.is_symlink() or path.is_file()]
    def elsewhere(self):
        """The service of this account runs another Nyx."""
        loop = ops.loop_file(); loop.unlink(); loop.write_text(test_path.UNIT.format(python="/usr/bin/python3", nyx="/opt/other/nyx.py"))
        return loop

    def test_the_typed_word_removes_what_makes_it_run_and_leaves_settings_record_and_application(self):
        self.installed()
        kept = lambda: [picture(folder) for folder in (self.home.config, self.home.data, self.app)]
        before = kept(); self.assertIn("nyx.service", before[0]); del before[0]["nyx.service"]
        code, said = self.leave(typed="uninstall")
        self.assertEqual(code, 0, said); self.assertEqual(len(self.asks), 1); self.assertEqual(kept(), before)
        self.assertEqual(self.files_left(), []); self.assertFalse(self.program.exists())
        told = self.told.read_text(); self.assertLess(told.index(" stop "), told.index(" disable ")); self.assertLess(told.index(" disable "), told.index("daemon-reload"))
    def test_a_purge_removes_keys_record_and_settings_too_and_no_application(self):
        self.installed(); self.git("branch", "nyx/builder-1")
        clone = self.home.data / "checkouts/owner-other"; self.at(self.root, "clone", "-q", str(self.app), str(clone)); self.at(clone, "branch", "nyx/builder-2")
        shut = self.home.data / "work/shut"; shut.mkdir(parents=True); shut.chmod(0)
        before = picture(self.app)
        with unittest.mock.patch.object(keys, "drop", wraps=keys.drop) as drop: code, said = self.leave("purge", typed="purge")
        self.assertEqual(code, 0, said)
        for folder in (self.home.config, self.home.data, self.program): self.assertFalse(folder.exists(), folder)
        self.assertEqual(self.files_left(), []); self.assertEqual(picture(self.app), before)
        if not keys.MAC: drop.assert_called_once_with(self.home, "example", "post", sure=True)
        for words in ("the record: 2 items; the ledger verifies", "to keep a copy first: nyx backup <file>", f"1 nyx/* branch(es) in {self.app}", f"1 nyx/* branch(es) in Nyx's own clone {clone}"): self.assertIn(words, said)
    def test_a_purge_ends_only_the_working_copies_that_lay_in_the_record(self):
        self.installed(); inside, own = self.home.data / "work/one", self.root / "own"
        for place in (inside, own): self.git("worktree", "add", "-q", "--detach", str(place))
        shutil.rmtree(own)   # the owner's, on a disk that is not there now
        code, said = self.leave("purge", "yes"); self.assertEqual(code, 0, said)
        listed = [line for line in self.at(self.app, "worktree", "list", "--porcelain").splitlines() if line.startswith("worktree ")]
        self.assertEqual(listed, [f"worktree {self.app}", f"worktree {own}"])
    def test_any_other_word_and_no_terminal_remove_nothing(self):
        self.installed()
        def everything(): found = picture(self.root); del found["told"]; return found
        before = everything()
        for flags, typed in ((), "no"), ((), "y"), ((), "purge"), ((), None), (("purge",), "uninstall"), (("purge",), ""), (("purge",), None):
            with self.subTest(flags=flags, typed=typed):
                code, said = self.leave(*flags, typed=typed)
                self.assertEqual(code, 4, said); self.assertIn("nothing was removed", said); self.assertEqual(everything(), before); self.assertNotIn(" stop ", self.told.read_text())
    def test_a_command_an_entry_and_a_service_of_another_are_left(self):
        self.installed(); command, entry, loop = self.user / ".local/bin/nyx", self.user / ".local/share/applications/nyx.desktop", self.elsewhere()
        command.write_text("#!/bin/sh\necho another\n"); entry.write_text("[Desktop Entry]\nExec=/usr/bin/python3 /opt/other/nyx.py desktop\n")
        before = [path.read_text() for path in (command, entry, loop)]
        code, said = self.leave("yes"); self.assertEqual(code, 0, said)
        self.assertEqual([path.read_text() for path in (command, entry, loop)], before); self.assertNotIn(" stop ", self.told.read_text())
    def test_a_programs_folder_that_is_not_the_installers_alone_stays_and_it_is_said_why(self):
        self.installed(); own, listed = self.program / "own.txt", self.home.config / "apps"
        def stays(why):
            code, said = self.leave("yes"); self.assertEqual(code, 0, said); self.assertIn(f"the program's folder {self.program}: {why}", said); self.assertTrue((self.program / "nyx.py").exists())
        own.write_text("mine"); stays("it has changes or files of its own"); own.unlink()
        self.at(self.program, "commit", "-qm", "mine", "--allow-empty"); stays("it has commits that are on no remote"); self.at(self.program, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.at(self.program, "checkout", "-q", "--detach"); self.at(self.program, "commit", "-qm", "mine", "--allow-empty"); self.at(self.program, "tag", "vacation"); self.at(self.program, "checkout", "-q", "main")
        for _ in range(2): stays("it has commits that are on no remote")   # asked again, it is said again
        self.at(self.program, "tag", "-d", "vacation")
        real = ops.asked
        with unittest.mock.patch.object(ops, "asked", lambda *words, **more: (None, "", "git: TimeoutExpired") if "for-each-ref" in words and "refs/tags" in words else real(*words, **more)): stays("it has commits that are on no remote")   # tags that can't be read are not taken for none
        apps = listed.read_text(); listed.write_text(f"{apps}{self.program}\n"); stays("it is an application here"); listed.write_text(apps)
        self.at(self.program, "remote", "set-url", "origin", "https://github.com/owner/other"); stays("it is not a clone of Nyx's repository"); self.at(self.program, "remote", "set-url", "origin", "https://github.com/hanlexon/nyx")
        with unittest.mock.patch.dict(os.environ, {"NYX_HOME": str(self.root / "elsewhere")}): stays("it is not the installer's folder")
        code, said = self.leave("yes"); self.assertEqual(code, 0, said); self.assertFalse(self.program.exists())   # with none of these it goes
    def test_a_folder_that_must_not_be_deleted_refuses_the_whole_purge(self):
        self.installed(); home, photos = self.home, self.root / "photos"; photos.mkdir(); (photos / "photo").write_text("a picture")
        links = {"data": self.root / "data-link", "config": self.root / "config-link"}
        links["data"].symlink_to(home.data); links["config"].symlink_to(home.config)
        for which in ("data", "config"):
            for folder, why in ((links[which], "is a link to another folder"), (self.user, "is your home folder or one above it"), (self.root, "is your home folder or one above it"),
                                (self.program.parent, "holds the program that is running"), (photos, "holds what Nyx did not make (photo)"), *([(self.app, "lie one in the other")] if which == "data" else [])):
                with self.subTest(which=which, folder=folder.name):
                    self.home = run.Home(home.config, folder) if which == "data" else run.Home(folder, home.data)
                    self.refuses(f"refused: {folder} {why}" if why != "lie one in the other" else why)
    def test_a_job_at_work_an_open_window_and_another_nyx_stand_in_the_way(self):
        self.installed()
        with unittest.mock.patch.object(desktop, "opened", return_value=True): self.refuses("a window of Nyx is open", "yes")
        with unittest.mock.patch.object(service, "doing", return_value=[{"app": "example", "job": "notes", "since": 0.0}]):
            self.refuses("a job is at work (example · notes)")
            code, said = self.leave("purge", typed="purge")
        self.assertEqual(code, 1, said); self.assertIn("not removed: data: a job is at work (example · notes)", said); self.assertIn("not removed: program", said)
        for path in (self.home.ledger, self.home.data / "state.db", self.home.config / "host.toml", self.program / "nyx.py"): self.assertTrue(path.exists(), path)
    def test_nothing_is_deleted_under_a_cycle_or_a_loop_started_by_hand(self):
        import state
        self.installed(); before = [picture(folder) for folder in (self.home.config / "apps", self.home.data, self.program)]
        with state.working(self.home.data, "example"):
            self.refuses("a cycle is at work")
            code, said = self.leave("yes"); self.assertEqual(code, 1, said); self.assertIn("not removed: program: a cycle is at work", said); self.assertTrue((self.program / "nyx.py").exists())
        during = []
        def once(seconds): during.append(ops.runs(self.home, "loop")); during.append(self.leave("purge", "yes")); raise KeyboardInterrupt
        with contextlib.suppress(KeyboardInterrupt): ops.loop(self.home, lambda line: None, start=lambda name, *words: unittest.mock.Mock(), sleep=once)
        code, said = during[1]; self.assertEqual((during[0], code), (True, 1), said)
        for name, why in (("data", "a loop or a cycle of Nyx still runs"), ("config", "it is kept"), ("program", "it is kept")): self.assertIn(f"not removed: {name}: {why}", said)
        for path in (self.home.ledger, self.home.config / "host.toml", self.program / "nyx.py"): self.assertTrue(path.exists(), path)
        self.assertFalse(ops.runs(self.home, "loop")); code, said = self.leave("purge", "yes"); self.assertEqual(code, 0, said)
    def test_a_service_that_cant_be_asked_for_keeps_the_record(self):
        for state in ("unknown", "starting"):
            with self.subTest(state=state):
                self.installed() if state == "unknown" else None
                with unittest.mock.patch.object(ops, "loop_state", return_value=state): code, said = self.leave("purge", "yes")
                self.assertEqual(code, 1, said); self.assertIn("not removed: data: the service may still run", said); self.assertTrue(ops.loop_file().is_symlink())   # a second run still knows it
                for path in (self.home.ledger, self.home.config / "host.toml", self.program / "nyx.py"): self.assertTrue(path.exists(), path)
    def test_a_page_or_a_session_in_a_terminal_refuses_it(self):
        self.installed(); mark = ops.marked(self.home, "open"); self.refuses("a page, a session or another command of Nyx runs", "yes"); mark.close()
        code, said = self.leave("purge", "yes"); self.assertEqual(code, 0, said)
    def test_what_began_while_the_word_was_typed_is_seen(self):
        self.installed(); real = ops.loop_state
        def late():   # as the service ends, a job it began has just made a working copy and a key was set
            if not (self.home.data / "work/late").exists(): self.git("worktree", "add", "-q", "--detach", str(self.home.data / "work/late"))
            return real()
        with unittest.mock.patch.object(ops, "loop_state", late): code, said = self.leave("purge", "yes")
        self.assertEqual(code, 0, said); self.assertNotIn("work/late", self.at(self.app, "worktree", "list"))
    def test_what_nyx_did_not_make_and_appeared_meanwhile_keeps_the_record(self):
        self.installed(); real = ops.loop_state
        def strange(): (self.home.data / "holiday").mkdir(exist_ok=True); return real()
        with unittest.mock.patch.object(ops, "loop_state", strange): code, said = self.leave("purge", "yes")
        self.assertEqual(code, 1, said); self.assertTrue(self.home.ledger.exists()); self.assertIn("holds what Nyx did not make (holiday)", said)
    def test_a_cycle_that_begins_before_the_record_is_locked_keeps_it(self):
        import state
        self.installed(); real, began = state.lock, []
        @contextlib.contextmanager
        def lock(folder, **more):
            with real(folder, **more):
                if not began: began.append(state.working(self.home.data, "example")); began[0].__enter__()
                yield
        with unittest.mock.patch.object(state, "lock", lock): code, said = self.leave("purge", "yes")
        began[0].__exit__(None, None, None)
        self.assertEqual(code, 1, said); self.assertTrue(self.home.ledger.exists()); self.assertIn("a cycle is at work", said)
    def test_a_service_written_in_a_way_that_is_not_known_refuses_it(self):
        self.installed(); loop = ops.loop_file(); loop.unlink(); loop.write_text(f"[Service]\nExecStart=/bin/sh -c 'python3 {self.program}/nyx.py run >> log'\n")
        self.refuses("doesn't say which Nyx it runs", "yes")
    def test_the_program_goes_while_another_nyx_works_on_the_same_home(self):
        self.installed(); self.elsewhere(); mark = ops.marked(self.home, "loop"); code, said = self.leave("yes"); mark.close()
        self.assertEqual(code, 1, said); self.assertIn("not removed: program: a loop or a cycle of Nyx still runs", said)   # one of this very copy
        import state
        mark = state.marked(self.home.data, "loop", "/opt/other")
        code, said = self.leave("yes"); mark.close(); self.assertEqual(code, 0, said); self.assertFalse(self.program.exists()); self.assertTrue(self.home.ledger.exists())
    def test_the_owners_work_in_a_clone_nyx_made_is_named_as_lost(self):
        self.installed(); clone = self.home.data / "checkouts/owner-other"; self.at(self.root, "clone", "-q", str(self.app), str(clone))
        self.assertEqual(ops.unpushed(clone), "")
        self.at(clone, "checkout", "-q", "-b", "my-fix"); self.at(clone, "commit", "-qm", "x", "--allow-empty"); (clone / "own.txt").write_text("mine")
        code, said = self.leave("purge", typed="no"); self.assertEqual(code, 4); self.assertIn(f"work of your own in Nyx's own clone {clone}: changes that are not committed and 1 commit(s) that are on no remote", said)
        (self.home.config / "holiday").mkdir(); code, said = self.leave("yes"); self.assertEqual(code, 0, said); self.assertNotIn("rm -r", said)
        for words in ("look at them first: ", "holds what Nyx did not make (holiday)", "1 commit(s) that are on no remote"): self.assertIn(words, said)
    def test_a_working_copy_the_owner_made_from_a_clone_of_nyx_refuses_a_purge(self):
        self.installed(); clone, fix = self.home.data / "checkouts/owner-other", self.root / "fix"; self.at(self.root, "clone", "-q", str(self.app), str(clone))
        self.at(clone, "worktree", "add", "-q", "-b", "nyx/work", str(self.home.data / "work/one")); self.at(clone, "worktree", "add", "-q", "-b", "fix", str(fix)); self.refuses(f"{fix} is a working copy made from Nyx's own clone")
        self.at(clone, "worktree", "remove", str(fix)); code, said = self.leave("purge", "yes"); self.assertEqual(code, 0, said)
    def test_a_cycle_is_seen_from_its_first_moment(self):
        seen = []
        with unittest.mock.patch.object(run, "applications", side_effect=lambda *a, **k: seen.append(ops.runs(self.home, "loop")) or {}): run.cycle(self.home, {})
        self.assertEqual((seen[0], ops.runs(self.home, "loop")), (True, False))
    def test_the_icons_mark_is_kept_in_the_installers_folder_alone_and_ends_with_the_icon(self):
        self.installed(); mark = lambda: ops.asked("git", "-C", self.program, "config", "--get", "nyx.icon")[1].strip()
        ops.icon_placed(True); self.assertEqual(mark(), "")   # a copy of the owner's own
        self.at(self.program, "config", "nyx.installer", "yes"); ops.icon_placed(True); self.assertEqual(mark(), "yes")
        beside = self.root / "beside"; self.at(self.program, "worktree", "add", "-q", "--detach", str(beside))   # as an update tests a version: its settings are the installed copy's own
        with unittest.mock.patch.object(ops, "__file__", str(beside / "ops.py")): ops.icon_placed(False)
        self.assertEqual(mark(), "yes"); self.at(self.program, "worktree", "remove", "--force", str(beside))
        (self.program / "own.txt").write_text("mine"); self.leave("yes"); self.assertTrue(self.program.exists()); self.assertEqual(mark(), "")   # the folder stays, and the icon is gone
    def test_the_programs_folder_is_known_by_the_installers_mark_and_a_copy_that_is_gone_is_no_hindrance(self):
        self.installed(); gone = self.root / "gone"; self.at(self.program, "worktree", "add", "-q", "--detach", str(gone)); shutil.rmtree(gone)   # as an update that was interrupted leaves it
        self.at(self.program, "config", "status.showUntrackedFiles", "no"); own = self.program / "own.txt"; own.write_text("mine")
        with unittest.mock.patch.dict(os.environ, {"NYX_HOME": str(self.root / "elsewhere")}):
            code, said = self.leave("yes"); self.assertIn("it is not the installer's folder", said)
            self.at(self.program, "config", "nyx.installer", "yes"); code, said = self.leave("yes"); self.assertIn("files of its own", said); own.unlink()
            code, said = self.leave("yes"); self.assertEqual(code, 0, said); self.assertFalse(self.program.exists())
        self.assertIn("config nyx.installer yes", (ROOT / "site/install.sh").read_text(encoding="utf-8"))
    def test_the_usual_home_is_named_when_its_service_is_ended_from_another(self):
        self.installed(); usual = self.user / ".local/state/nyx"; usual.mkdir(parents=True)
        with unittest.mock.patch.object(ops, "busy", lambda home: "a job is at work (shop · fix)" if home.data == usual else ""): self.refuses("a job is at work (shop · fix)")
        code, said = self.leave("yes"); self.assertEqual(code, 0, said); self.assertIn(f"{usual}: the service that is ended works on it", said); self.assertTrue(usual.is_dir())
    def test_a_version_that_an_update_fetched_is_no_commit_of_its_own(self):
        self.installed(); self.at(self.program, "commit", "-qm", "newer", "--allow-empty"); self.at(self.program, "tag", "v9.9.9"); self.at(self.program, "checkout", "-q", "--detach", "v9.9.9")
        code, said = self.leave("yes"); self.assertEqual(code, 0, said); self.assertFalse(self.program.exists())
    def test_the_command_of_another_copy_of_nyx_stays(self):
        self.installed(); command = self.user / ".local/bin/nyx"; command.write_text(command.read_text().replace(str(self.program), "/opt/other"))
        code, said = self.leave("yes"); self.assertEqual(code, 0, said); self.assertTrue(command.exists()); self.assertIn("it does not start this Nyx", said)
    def test_a_home_no_cycle_worked_on_yet_is_purged_and_a_strange_file_among_the_keys_is_no_hindrance(self):
        shutil.rmtree(self.home.data, ignore_errors=True); (self.home.data / "checkouts").mkdir(parents=True); (self.home.data / "api.token").write_text("x"); self.key().with_name("post copy.cred").write_text("x")
        code, said = self.leave("purge", "yes"); self.assertEqual(code, 0, said); self.assertFalse(self.home.data.exists()); self.assertFalse(self.home.config.exists())
    def test_what_nyx_did_not_make_refuses_the_purge_and_all_it_made_is_known(self):
        self.installed()
        for folder in (self.home.config, self.home.data):
            for left in ("answer.x1", "trial.x1") if folder == self.home.data else (".host.x1", "notes.md.new"): self.assertTrue(ops.MADE[folder.name].fullmatch(left), left)   # what a program that was killed leaves
            own = folder / "holiday"; own.mkdir(); self.refuses(f"{folder} holds what Nyx did not make (holiday)"); own.rmdir()
    def test_a_working_copy_that_stays_listed_is_ended_by_a_second_run(self):
        self.installed(); self.git("worktree", "add", "-q", "--detach", str(self.home.data / "work/one")); real = ops.asked
        def fails(*words, **more): return (1, "", "no") if "remove" in words else real(*words, **more)
        with unittest.mock.patch.object(ops, "asked", fails): code, said = self.leave("purge", "yes")
        self.assertEqual(code, 1, said); self.assertTrue((self.home.config / "apps").exists()); self.assertIn("work/one", self.at(self.app, "worktree", "list"))
        code, said = self.leave("purge", "yes"); self.assertEqual(code, 0, said); self.assertNotIn("work/one", self.at(self.app, "worktree", "list")); self.assertFalse(self.home.config.exists())
    def test_a_service_of_another_nyx_refuses_a_purge(self):
        self.installed(); self.elsewhere(); self.refuses("runs another Nyx")
    def test_a_service_that_does_not_stop_keeps_the_record_and_the_program_and_a_second_run_finishes(self):
        self.installed(); self.stuck.write_text("")
        code, said = self.leave("purge", "yes")
        self.assertEqual(code, 1, said); self.assertIn("not removed: service", said); self.assertFalse((self.user / ".local/bin/nyx").exists())
        for path in (self.home.ledger, self.home.config / "host.toml", self.program / "nyx.py"): self.assertTrue(path.exists(), path)
        self.stuck.unlink(); code, said = self.leave("purge", "yes"); self.assertEqual(code, 0, said)
        for folder in (self.home.config, self.home.data, self.program): self.assertFalse(folder.exists(), folder)
        self.assertEqual(self.files_left(), [])
    def test_a_key_that_is_not_dropped_keeps_the_file_that_names_it_and_a_second_run_finishes(self):
        self.installed(); held = self.key()
        with unittest.mock.patch.object(keys, "drop", side_effect=keys.Unavailable("no answer")): code, said = self.leave("purge", "yes")
        self.assertEqual(code, 1, said); self.assertIn("not removed: keys", said); self.assertTrue(held.exists()); self.assertFalse(self.home.data.exists())
        code, said = self.leave("purge", "yes"); self.assertEqual(code, 0, said); self.assertFalse(self.home.config.exists()); self.assertFalse(self.program.exists())
    def test_a_key_is_dropped_for_sure_only_when_the_keychain_holds_it_no_more(self):
        held, none, dead = self.key("a" * 32 + " 1"), keys.Unavailable("security failed"), keys.Unavailable("security failed"); none.code = 44   # not found; the other did not answer
        with unittest.mock.patch.object(keys, "MAC", True):
            with unittest.mock.patch.object(keys, "keychain", return_value=b""), self.assertRaises(keys.Unavailable): keys.drop(self.home, "example", "post", sure=True)
            with unittest.mock.patch.object(keys, "keychain", side_effect=dead), self.assertRaises(keys.Unavailable): keys.drop(self.home, "example", "post", sure=True)
            self.assertTrue(held.exists())
            with unittest.mock.patch.object(keys, "keychain", side_effect=none): self.assertTrue(keys.drop(self.home, "example", "post", sure=True))
        self.assertFalse(held.exists())
    def test_on_macos_the_agent_and_the_application_are_removed(self):
        with contextlib.ExitStack() as held:
            for module in (ops, desktop): held.enter_context(unittest.mock.patch.object(module, "MAC", True))
            self.installed(); app, loop = self.user / "Applications/Nyx.app", ops.loop_file(); self.assertTrue(app.is_dir()); self.assertTrue(loop.is_file())
            code, said = self.leave("yes")
        self.assertEqual(code, 0, said); self.assertFalse(loop.exists()); self.assertFalse(app.exists()); self.assertIn("launchctl bootout gui/", self.told.read_text())
    @unittest.skipIf(sys.platform == "darwin", "the program itself would ask this account's own launchd")
    def test_the_live_sessions_service_is_not_stopped_from_another_home(self):
        self.installed(); self.told.write_text("")
        with unittest.mock.patch.object(desktop, "account_home", lambda: self.root): code, said = self.leave("yes")
        self.assertNotEqual(code, 0); self.assertIn("the service is left alone: ", said); self.assertTrue(self.on.exists()); self.assertTrue(ops.loop_file().is_symlink())
        self.assertFalse([line for line in self.told.read_text().splitlines() if any(word in line for word in (" stop ", " disable ", " restart ", "bootout"))])
    def test_the_command_itself_removes_the_folder_it_runs_from(self):
        self.installed(); (self.root / "account").mkdir()
        (self.root / "account/sitecustomize.py").write_text("import os, pwd, types\npwd.getpwuid = lambda number: types.SimpleNamespace(pw_dir=os.environ['HOME'])\n")   # the home here is the account's own
        done = subprocess.run([str(self.user / ".local/bin/nyx"), "uninstall", "--purge", "--yes"], cwd=self.program, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120,
                              env={**os.environ, "NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data), "PYTHONPATH": str(self.root / "account")})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr); self.assertFalse(self.program.exists()); self.assertFalse(self.home.data.exists())
    def test_it_is_named_where_the_update_is(self):
        for text in (nyx.__doc__, *((ROOT / name).read_text(encoding="utf-8") for name in ("README.md", "docs/DESIGN.md"))):
            self.assertIn("nyx update", text); self.assertIn("nyx uninstall", text)
        self.assertIn('say "To remove it: nyx uninstall"\n', (ROOT / "site/install.sh").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
