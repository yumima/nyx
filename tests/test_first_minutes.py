# SPDX-License-Identifier: AGPL-3.0-only
"""The way in, as an owner walks it with a folder that is a clone: no dead end, and each step names the next."""
import contextlib, io, os, pathlib, shutil, subprocess, sys, tempfile, unittest, unittest.mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import nyx, run
import test_draft

ROOT = pathlib.Path(nyx.__file__).resolve().parent


class FirstMinutes(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        root = pathlib.Path(temporary.name).resolve()
        patched = unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(root / "config"), "NYX_DATA": str(root / "data")}); patched.start(); self.addCleanup(patched.stop)
        self.config, self.bare = root / "config", test_draft.checkout(root)
        self.next = f"Next: nyx survey {self.bare}, then nyx draft {self.bare}, which writes one on a branch for you to merge"
        self.assertEqual(self.command("init", "me")[0], 0)
    def command(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out: code = nyx.main(list(args))
        return code, out.getvalue()
    def commit(self):
        for words in (("add", "-A"), ("commit", "-qm", "x")): subprocess.run(["git", "-C", str(self.bare), "-c", "user.name=t", "-c", "user.email=t@example.com", *words], check=True, capture_output=True)
    def model(self, runs, url):
        with open(self.config / "host.toml", "a") as host: host.write(f'\n[engines.{runs}]\nkind = "model"\nruns = "{runs}"\nurl = "{url}"\nmodel = "m"\n')
    def test_a_folder_with_no_plug_in_is_told_the_way_on(self):
        why = "there is no .nyx/app.toml on its main branch, as last fetched"
        for words, before, after in (("add", "", "NOT USABLE; nothing was added\n"), ("check", f"{self.bare.name}: NOT USABLE\n", "")):
            code, said = self.command(words, str(self.bare)); self.assertEqual(code, 1)
            self.assertTrue(said.startswith(f"{before}  - {why}\n{after}Next: cp -r {ROOT}/examples/template/.nyx {self.bare}/"), said)
        self.model("outside", "https://model.example/v1"); self.assertIn("Next: cp -r", self.command("add", str(self.bare))[1])   # one that may not survey it is no way on
        code, said = self.command("survey", str(self.bare)); self.assertEqual(code, 3); self.assertIn("nothing says that the application's code may leave", said)
        self.model("local", "http://127.0.0.1:1"); said = self.command("add", str(self.bare))[1]; self.assertTrue(said.endswith(f"{self.next}\n"), said); self.assertNotIn("cp -r", said)
        subprocess.run(["git", "-C", str(self.bare), "branch", "nyx/draft-nyx"], check=True)
        said = self.command("add", str(self.bare))[1]; self.assertIn("its draft is on the branch nyx/draft-nyx", said); self.assertNotIn("nyx survey", said)
    def test_a_repository_with_no_plug_in_and_a_main_branch_that_cant_be_read_say_so(self):
        import ops
        with unittest.mock.patch.object(ops, "add_repository", lambda home, text, kept: (None, nyx.problems(self.bare))):
            code, said = self.command("add", "owner/name")
        self.assertEqual(code, 1); self.assertIn("Next: git clone https://github.com/owner/name into a folder of your own, then nyx add", said)
        empty = self.bare.parent / "empty"; subprocess.run(["git", "init", "-q", "-b", "trunk", str(empty)], check=True)
        self.assertEqual(self.command("check", str(empty))[1], "empty: NOT USABLE\n  - there is no .nyx/app.toml in this folder, and its main branch can't be read\n")
    def test_one_that_is_there_and_wrong_is_told_what_is_wrong_and_not_to_draft(self):
        (self.bare / ".nyx").mkdir(); (self.bare / ".nyx/app.toml").write_text("name = \n"); self.commit()
        code, said = self.command("add", str(self.bare))
        self.assertEqual(code, 1); self.assertIn("line 1", said); self.assertNotIn("nyx survey", said); self.assertNotIn("Error", said)
        shutil.rmtree(self.bare / ".nyx")
        code, said = self.command("check", str(self.bare))
        self.assertEqual(code, 1); self.assertIn("is on its main branch and not in this folder", said); self.assertNotIn("nyx survey", said)
    def test_what_can_not_be_read_is_said_in_words(self):
        for files, words in (({}, nyx.NO_SETTINGS), ({"app.toml": b"a = 1\nb = \n"}, "line 2"), ({"app.toml": b'a = "\xff"'}, "byte 6 is not UTF-8")):
            config, wrong = nyx.load(files); self.assertIsNone(config); self.assertIn(words, wrong[0]); self.assertNotIn("Error", wrong[0])
    def test_a_word_that_is_neither_and_a_name_that_is_not_listed_say_what_to_write(self):
        code, said = self.command("add", "word"); self.assertEqual(code, 1)
        self.assertIn("there is no folder 'word' here, and it is not a repository: write owner/name or https://host/owner/name", said)
        for words in (("start", "x"), ("session", "x"), ("connect", "app", "x")):
            code, said = self.command(*words); self.assertEqual(code, 4, words); self.assertIn("nyx add <", said)
    def test_the_template_copied_and_filled_in_is_usable_in_a_small_application(self):
        shutil.copytree(ROOT / "examples/template/.nyx", self.bare / ".nyx"); settings = self.bare / ".nyx/app.toml"
        settings.write_text(settings.read_text().replace('name = "template"', f'name = "{self.bare.name}"').replace('repo = "owner/name"', 'repo = "me/bare"').replace("owner-account", "me")); self.commit()
        self.assertEqual(self.command("check", str(self.bare)), (0, f"{self.bare.name}: ok\n")); self.assertEqual(self.command("add", str(self.bare))[0], 0)
        self.assertIn(self.bare.name, run.applications(run.Home.default()))
    def test_the_guide_walks_in_the_order_an_owner_does(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8").partition("## Usage")[2]
        places = [text.index(f"\n{words} ") for words in ("nyx init", "nyx connect engine", "nyx add", "nyx survey", "nyx draft", "nyx connect app")]
        self.assertEqual(places, sorted(places)); self.assertTrue(places[4] < text.rindex("\nnyx add ~/code/my-app") < places[5])


if __name__ == "__main__":
    unittest.main()
