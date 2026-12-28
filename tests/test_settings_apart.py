# SPDX-License-Identifier: AGPL-3.0-only
"""An application whose .nyx is kept in a git repository of its own: it is read there and nowhere else, and nothing that works on the application reaches it."""
import pathlib, shutil, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, drawing, nyx, ops, run, seal, service, suggest, ui
from test_one_application import Two


class Apart(Two):
    def setUp(self):
        Two.setUp(self); self.kept = self.root / "private folder"; self.kept.mkdir(); shutil.move(self.app / ".nyx", self.kept / ".nyx"); self.told(self.kept, "init", "-q", "-b", "main"); self.save(self.kept)
        self.told(self.app, "commit", "-qam", "nothing of Nyx here")
    def told(self, where, *args): return subprocess.run(["git", "-C", str(where), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout
    def save(self, where): self.told(where, "add", "-A"); self.told(where, "commit", "-qm", "as they are")
    def seen(self): return run.applications(self.home)["example"]
    def change(self, old, new): path = self.kept / ".nyx/app.toml"; text = path.read_text(); self.assertIn(old, text); path.write_text(text.replace(old, new))
    def test_it_is_read_from_the_main_branch_of_that_folder_alone(self):
        self.assertEqual(ops.add(self.home, self.app, self.kept)[0]["name"], "example"); found = self.seen(); self.assertEqual((found.problems, found.path, found.settled), ([], self.app.resolve(), (self.kept, "main")))
        self.assertEqual((self.home.config / "apps").read_text().count(str(self.app.resolve())), 1); self.assertIn("another", run.applications(self.home))   # its line is given it, and no other is touched
        self.change("note what changed", "only in the folder"); self.assertEqual(self.seen().config["jobs"]["notes"]["purpose"], "note what changed")
        self.told(self.kept, "checkout", "-qb", "try"); self.save(self.kept); self.assertEqual(self.seen().config["jobs"]["notes"]["purpose"], "note what changed")
        self.told(self.kept, "branch", "-f", "main", "try"); self.assertEqual(self.seen().config["jobs"]["notes"]["purpose"], "only in the folder")
        fetched = run.applications(self.home, fetch=True, only="example")["example"]; self.assertEqual(fetched.files, self.seen().files)
        with drawing.of(self.home) as once: self.assertEqual(once.applications()["example"].files, self.seen().files)   # and so does a page
        self.assertIn("only in the folder", ui.page(self.home, "t", only="example", box=("example", "job/notes")))
        self.assertEqual([one["usable"] for one in nyx.checked([str(self.app)], self.home)["applications"]], [True]); self.assertEqual(nyx.checked([str(self.app)], self.home)["next"], [])
    def test_settings_that_come_to_stand_in_the_application_itself_change_nothing(self):
        ops.add(self.home, self.app, self.kept); shutil.copytree(self.kept / ".nyx", self.app / ".nyx"); path = self.app / ".nyx/app.toml"; path.write_text(path.read_text().replace("note what changed", "written by an engine"))
        self.save(self.app); self.assertEqual(self.seen().config["jobs"]["notes"]["purpose"], "note what changed")
    def test_a_folder_that_an_engine_could_reach_or_that_is_no_repository_is_refused(self):
        before = (self.home.config / "apps").read_text()
        for folder, why in ((self.app, "outside"), (self.app / "inside", "outside"), (self.app.parent, "outside"), (self.root / "nothing", "not a git checkout")):
            config, wrong = ops.add(self.home, self.app, folder.resolve()); self.assertIsNone(config, folder); self.assertIn(why, wrong[0])
        bare = self.root / "bare"; bare.mkdir(); shutil.copytree(self.kept / ".nyx", bare / ".nyx"); self.told(bare, "init", "-q", "-b", "main"); self.told(bare, "commit", "-q", "--allow-empty", "-m", "x"); self.assertIn("not on its main branch", ops.add(self.home, self.app, bare)[1][0])
        plain = self.root / "plain"; plain.mkdir(); self.assertIn("not a git checkout", ops.add(self.home, plain, self.kept)[1][0])
        loose = self.root / "loose"; shutil.copytree(self.kept / ".nyx", loose / ".nyx"); self.assertIn("not a git repository", ops.add(self.home, self.app, loose)[1][0])
        for place in (self.root / "another/private", self.home.data / "private"):   # where another application's engines, or Nyx itself, write
            place.mkdir(parents=True); self.assertIn("outside", ops.add(self.home, self.app, place.resolve())[1][0])
        self.assertEqual((self.home.config / "apps").read_text(), before)
        ops.add(self.home, self.app, self.kept); self.assertIn("holds the settings of", ops.add(self.home, self.kept)[1][0])
    @unittest.skipUnless(seal.available(), "no seal on this computer")
    def test_no_room_shows_that_folder(self):
        ops.add(self.home, self.app, self.kept); self.addCleanup(seal.APART.clear); self.seen(); self.assertIn(str(self.kept), seal.APART)
        with seal.room(["ls", str(self.kept)], self.app, reads=[self.kept]) as words: done = subprocess.run(words, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertNotIn(".nyx", done.stdout); self.assertNotIn("app.toml", done.stdout)
        with seal.room(["cat", str(self.kept / ".nyx/app.toml")], self.app, reads=[self.kept]) as words: self.assertNotEqual(subprocess.run(words, capture_output=True, stdin=subprocess.DEVNULL).returncode, 0)
    def test_a_folder_that_is_gone_makes_the_application_unusable_and_never_falls_back(self):
        ops.add(self.home, self.app, self.kept); shutil.copytree(self.kept / ".nyx", self.app / ".nyx"); self.save(self.app); shutil.rmtree(self.kept)
        found = run.applications(self.home); self.assertNotIn("example", [one.config and one.config["name"] for one in found.values()]); self.assertIsNone(found[self.app.name].config); self.assertTrue(found[self.app.name].problems); self.assertEqual(found["another"].problems, [])
    def test_what_nyx_writes_of_settings_goes_to_that_folder_on_a_branch(self):
        ops.add(self.home, self.app, self.kept); found = self.seen(); commit, why = service.draft_branch(*found.settled, {"notes.md": b"known\n"}, "nyx/try", base=found.files); self.assertEqual(why, "")
        with unittest.mock.patch.object(service.ledger, "append", side_effect=OSError): self.assertIn("not kept", service.recorded_branch(self.home, found, {"notes.md": b"x\n"}, {}, "nyx/lost", base=found.files)[1]); self.assertNotIn("nyx/lost", self.told(self.kept, "branch"))
        self.assertEqual(codehost.placeless(self.home, found, f"see {self.kept}/.nyx/app.toml"), "see <settings>/.nyx/app.toml")
        self.assertIn("nyx/try", self.told(self.kept, "branch")); self.assertNotIn("nyx/try", self.told(self.app, "branch")); self.assertNotIn("notes.md", self.seen().files)
    def test_the_application_as_it_was_has_the_settings_of_that_time(self):
        ops.add(self.home, self.app, self.kept); at = int(self.told(self.kept, "log", "-1", "--format=%ct")); self.change("note what changed", "changed later")
        with unittest.mock.patch.dict("os.environ", {"GIT_COMMITTER_DATE": f"{at + 5000} +0000"}): self.save(self.kept)
        self.assertEqual(self.seen().config["jobs"]["notes"]["purpose"], "changed later"); then = suggest.as_it_was(self.seen(), at + 100); self.assertEqual(then.config["jobs"]["notes"]["purpose"], "note what changed"); self.assertIn(then.ref, self.told(self.app, "rev-list", "main"))


if __name__ == "__main__":
    unittest.main()
