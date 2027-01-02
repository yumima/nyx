# SPDX-License-Identifier: AGPL-3.0-only
"""After an update Nyx's folders hold what this version uses and nothing an earlier one left, and what is the owner's stays."""
import contextlib, os, pathlib, subprocess, sys, tempfile, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import desktop, ops, run, service, state


class Settled(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup); self.root = pathlib.Path(folder.name).resolve()
        self.home = run.Home(self.root / ".config/nyx", self.root / ".local/state/nyx"); self.home.config.mkdir(parents=True); self.home.data.mkdir(parents=True)
        for patch in (unittest.mock.patch.dict(os.environ, {"HOME": str(self.root), "XDG_CONFIG_HOME": ""}), unittest.mock.patch.object(ops, "MAC", False)): patch.start(); self.addCleanup(patch.stop)
        self.old = [self.home.config / "nyx.service", self.home.data / "now.json", self.root / ".local/share/nyx/hsts-storage.sqlite", self.root / ".local/share/nyx/databases/indexeddb/one", self.root / ".cache/nyx/WebKitCache/one"]
        self.kept = [self.home.config / "host.toml", self.home.config / "notes.md", self.home.data / "ledger.jsonl", self.home.data / "logs/app/job.log", self.home.data / "work/app/file", self.home.data / "something else", self.root / ".local/share/nyx/nyx.py", self.root / ".local/share/nyx/mine"]
        for path in (*self.old, *self.kept): path.parent.mkdir(parents=True, exist_ok=True); path.write_text("x")
    def there(self, paths): return [path.name for path in paths if path.exists()]
    def test_what_an_earlier_version_left_goes_and_everything_else_stays(self):
        state.State(self.home.data / "state.db").say("a", "b"); state.mark_of(self.home.data, "loop", "/a/copy/that/is/gone").write_text("")
        said = ops.settled(self.home); self.assertEqual(self.there(self.old), []); self.assertEqual(self.there(self.kept), [path.name for path in self.kept])
        self.assertEqual(len(said), len(self.old)); self.assertTrue(all(line.startswith("removed, as this version") for line in said)); self.assertEqual(list(self.home.data.glob("loop.*")), []); self.assertTrue((self.home.data / "state.db").is_file()); self.assertEqual(ops.settled(self.home), [])
    def test_an_older_record_is_moved_with_every_row_and_what_is_damaged_is_said(self):
        path = self.home.data / "state.db"; self.home.ledger.unlink(); self.assertEqual((ops.settled(self.home) and [], ops.migrated(self.home)), ([], ([], True)))
        now = state.State(path); now.add_item("a1", "app", "job", "item", {"title": "kept"}, []); now.db.execute("alter table runs drop column came"); now.db.execute("drop table turns"); now.db.close()
        (self.home.config / "host.toml").write_text('owner = "me"\n')
        said, ok = ops.migrated(self.home); self.assertTrue(ok, said); copy = self.home.data / ops.BEFORE; self.assertTrue(copy.is_file()); self.assertEqual(copy.stat().st_mode & 0o077, 0); self.assertIn(str(copy), said[-2]); self.assertTrue(ops.MADE["data"].fullmatch(copy.name))
        fresh = run.Home(self.root / "c", self.root / "d"); self.assertEqual(ops.recover(fresh, copy), []); back = state.State(fresh.data / "state.db"); self.assertEqual(back.item("a1")["content"], {"title": "kept"}); back.db.close()
        self.assertIn("with all it held: 1 items, 0 lessons", said[-1])
        with contextlib.closing(state.sqlite3.connect(path)) as db: self.assertEqual(db.execute("select count(*) from turns").fetchone(), (0,)); self.assertIn("came", [row[1] for row in db.execute("pragma table_info(runs)")]); self.assertIn("kept", db.execute("select content from items").fetchone()[0])
        st = state.State(path); st.add_item("b2", "app", "job", "item", {"title": "later"}, []); st.db.close()
        with contextlib.closing(state.marked(self.home.data, "loop", "/another")): self.assertIn("close it first", ops.recover(self.home, copy)[0])
        self.assertIn("already holds a record", ops.recover(self.home, self.root / "elsewhere.tar.gz")[0]); self.assertEqual(ops.recover(self.home, copy), [])   # the way back that is told, over the record that is there
        st = state.State(path); self.assertIsNone(st.item("b2")); self.assertIsNotNone(st.item("a1")); st.db.close(); aside, = self.home.data.glob("before-recover.*"); self.assertTrue((aside / "state.db").is_file()); self.assertTrue(ops.MADE["data"].fullmatch(aside.name)); self.assertEqual(list(aside.glob("new.*")), [])
        path.write_bytes(b"damaged" * 99)   # the case it is there for
        with unittest.mock.patch.object(ops.shutil, "copy2", side_effect=OSError("the disk is full")): self.assertIn("tries again", ops.recover(self.home, copy)[0])
        self.assertEqual(ops.recover(self.home, copy), []); st = state.State(path); self.assertIsNotNone(st.item("a1")); st.db.close()
        self.home.ledger.write_text("not a ledger\n"); said, ok = ops.migrated(self.home); self.assertFalse(ok); self.assertIn("no copy of your record could be made", said[-1])
        path.write_bytes(b"no database at all" * 100); said, ok = ops.migrated(self.home); self.assertFalse(ok); self.assertIn("left as it is", said[-1]); self.assertTrue(path.read_bytes().startswith(b"no database"))
    def test_nothing_is_touched_while_another_program_of_nyx_works_there(self):
        for what in ("loop", "open"):
            with contextlib.closing(state.marked(self.home.data, what, "/another/copy")): self.assertEqual(ops.settled(self.home), []); self.assertEqual(self.there(self.old), [path.name for path in self.old])
        with unittest.mock.patch.object(desktop, "opened", return_value=True): self.assertEqual(ops.settled(self.home), []); self.assertIn("when it is next started", ops.migrated(self.home)[0][0])
        self.assertEqual(self.there(self.old), [path.name for path in self.old])
    def test_another_home_and_a_service_that_is_linked_keep_theirs(self):
        other = run.Home(self.root / "other/config", self.root / "other/data"); other.data.mkdir(parents=True); ops.settled(other); self.assertEqual(self.there(self.old), [path.name for path in self.old])
        ops.loop_file().parent.mkdir(parents=True); ops.loop_file().symlink_to(self.home.config / "nyx.service"); ops.settled(self.home); self.assertTrue(self.old[0].exists()); self.assertEqual(self.there(self.old[1:]), [])
    def test_a_mark_that_was_taken_away_before_it_was_held_is_made_again(self):
        path, real, first = state.mark_of(self.home.data, "loop", "/a/copy"), state.fcntl.flock, []
        def flock(handle, how):
            if not first: first.append(1); path.unlink()
            return real(handle, how)
        with unittest.mock.patch.object(state.fcntl, "flock", flock), contextlib.closing(state.marked(self.home.data, "loop", "/a/copy")): pass
        with contextlib.closing(state.marked(self.home.data, "loop", "/a/copy")): state.unmarked(self.home.data); self.assertTrue(state.marks(self.home.data, "loop")); self.assertTrue(path.exists())
    def test_nyx_itself_is_not_listed_as_an_application_unless_it_has_settings(self):
        here = self.root / "program"; here.mkdir(); git = lambda *args: subprocess.run(["git", "-C", str(here), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)
        git("init", "-q", "-b", "main"); (here / ".nyx").mkdir(); (here / ".nyx/app.toml").write_text("x"); git("add", "-A"); git("commit", "-qm", "with"); apps = self.home.config / "apps"; listed = f"# mine\n/an/application\n{here}\n"
        apps.write_text(listed); self.assertEqual(ops.unlisted(self.home, here), []); self.assertEqual(apps.read_text(), listed)
        git("rm", "-rq", ".nyx"); git("commit", "-qm", "without"); apart = listed.replace(f"{here}\n", f"{here} settings=/private\n"); apps.write_text(apart); self.assertEqual(ops.unlisted(self.home, here), []); self.assertEqual(apps.read_text(), apart)
        git("branch", "theirs"); git("reset", "-q", "--hard", "HEAD~1"); git("checkout", "-q", "theirs"); apps.write_text(listed); self.assertEqual(ops.unlisted(self.home, here), [])   # their own Nyx, whose main branch holds settings
        git("remote", "add", "origin", "https://github.com/hanlexon/nyx"); st = state.State(self.home.data / "state.db"); [st.add_item(f"{app}1", app, "builder", "item", {"title": "waits"}, []) for app in ("nyx", "shop")]; [st.set_item(f"{app}1", run.WAITING, "for you") for app in ("nyx", "shop")]; self.home.ledger.unlink(); both = lambda: ops.unlisted(self.home, here) + ops.let_go(self.home, here); said = both(); self.assertIn("is Nyx itself", said[0]); self.assertEqual(apps.read_text(), "# mine\n/an/application\n"); self.assertEqual(len(said), 1)   # one listed can't be read, so whether another is called so is not known
        apps.write_text(""); self.assertIn("1 item(s) that waited", both()[0]); self.assertEqual(both(), [])   # tried again at the next start; self.assertEqual([st.item(id)["status"] for id in ("nyx1", "shop1")], [run.LET_GO, run.WAITING]); st.db.close()
        self.assertEqual([one["name"] for one in service.projects(self.home)], ["shop"]); self.assertEqual(ops.ledger.verify(self.home.ledger), [])
    def test_a_list_that_cannot_be_read_keeps_nothing_from_starting(self):
        (self.home.config / "apps").write_bytes(b"\xff\xfe not text\n"); self.assertEqual(len(ops.settled(self.home)), len(self.old)); (self.home.config / "apps").write_text("~nobody-of-this-name/shop\n"); ops.settled(self.home); ops.marked(self.home, "loop").close()
    def test_the_windows_browser_is_given_a_place_that_is_not_the_programs(self):
        self.assertIn('base_data_directory=str(folder / "data")', pathlib.Path(desktop.__file__).read_text())


if __name__ == "__main__":
    unittest.main()
