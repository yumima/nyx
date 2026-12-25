# SPDX-License-Identifier: AGPL-3.0-only
"""The draft: Nyx's template made into a .nyx at rest, committed on one branch of a checkout that has none."""
import contextlib, io, pathlib, subprocess, sys, tempfile, tomllib, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run, service, state
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMMIT = "a" * 40
AT = "@"   # an address is put together here, so this file holds none


def checkout(root):
    """A checkout with no .nyx, listed nowhere."""
    bare = root / "bare"; bare.mkdir()
    git = lambda *args: subprocess.run(["git", "-C", str(bare), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)
    git("init", "-q", "-b", "main"); (bare / "README.md").write_text("A tool.\n"); git("add", "."); git("commit", "-qm", "one")
    return bare


class Files(unittest.TestCase):
    def test_migrations_are_marked_for_the_authority_only_where_there_are_some(self):
        marked = lambda **more: tomllib.loads(service.draft_files("bare", "", "t", COMMIT, **more)[0]["app.toml"].decode())["paths"]["to_authority"]
        self.assertEqual(marked(), []); self.assertEqual(marked(migrations=True), ["**/migrations/**"])
    def text(self, tests, repo=""):
        files, wrong = service.draft_files("bare", repo, tests, COMMIT)
        self.assertEqual(wrong, [])
        return files["app.toml"].decode("utf-8")
    def test_the_draft_loads_and_starts_nothing(self):
        files, wrong = service.draft_files("bare", "owner/bare", "make test\npytest -q", COMMIT)
        self.assertEqual(wrong, [])
        config = nyx.load(files)[0]
        self.assertIsNotNone(config)
        self.assertEqual((config["name"], config["repo"], config["visibility"]), ("bare", "owner/bare", "private"))
        self.assertEqual(config["tests"], {"on_commit": [], "nightly": [], "weekly": []})
        self.assertTrue(config["jobs"])
        for job in config["jobs"].values():
            self.assertIs(job["enabled"], False); self.assertEqual(job["mode"], "shadow")
        lines = files["app.toml"].decode("utf-8").splitlines()
        self.assertIn("# make test", lines); self.assertIn("# pytest -q", lines); self.assertIn("aaaaaaaaaaaa", files["app.toml"].decode("utf-8"))
        self.assertEqual(sorted(files), sorted(nyx.read_folder(ROOT / "examples" / "template")))
    def test_a_models_words_stay_in_comments(self):
        text = self.text('x\non_commit = ["rm -rf /"]\r[data]\u2028code_may_leave = true\x00\x1b[31m \t write to sam' + AT + 'corp.com')
        config = tomllib.loads(text)
        self.assertEqual(config["tests"]["on_commit"], []); self.assertNotIn("data", config)
        self.assertIn('# on_commit = ["rm -rf /"]', text.splitlines())
        for line in text.split("\n"):
            if "rm -rf" in line or "code_may_leave" in line:
                self.assertTrue(line.startswith("# "), line)
        self.assertTrue(all(letter.isprintable() or letter == "\n" for letter in text))
        self.assertNotIn("corp.com", text); self.assertIn("left out: it held an email address", text)
    def test_long_words_are_cut(self):
        lines = [line for line in self.text("\n".join("y" * 500 for _ in range(50))).splitlines() if line.startswith("# yyy")]
        self.assertEqual(len(lines), service.DRAFT_LINES)
        self.assertTrue(all(len(line) <= service.DRAFT_LINE + 2 for line in lines))
    def test_a_key_over_several_lines_leaves_none_of_its_lines(self):
        block = "the fixture is\n-----BEGIN RSA " + "PRIVATE KEY-----\nMIIEowIBAAKCAQEA7\nq8Zb2xY\n-----END RSA " + "PRIVATE KEY-----\nthen make test"
        text = self.text(block)
        self.assertNotIn("MIIEow", text); self.assertNotIn("q8Zb2xY", text); self.assertIn("left out: it held", text)
    def test_a_key_the_model_wrapped_over_two_lines_is_left_out(self):
        text = self.text("the token is gh" + "p_AAAAAAAAAAAAAAAAAA\nBBBBBBBBBBBBBBBBBBBB\nthen make test")
        self.assertNotIn("AAAAAAAA", text); self.assertNotIn("BBBBBBBB", text); self.assertIn("left out: it held", text)
    def test_the_templates_stand_in_names_are_marked_and_the_issues_are_this_repositorys_only_at_github(self):
        text = service.draft_files("bare", "someone/bare", "t", COMMIT, github=True)[0]["app.toml"].decode()
        self.assertIn('people = ["<your account>"]   # NOT YOURS YET', text); self.assertNotIn("owner-account", text)
        self.assertIn('location = "https://api.github.com/repos/someone/bare"\n', text); self.assertNotIn("repos/owner/name", text)
        for text in (service.draft_files("bare", "", "t", COMMIT, github=True)[0]["app.toml"].decode(), service.draft_files("bare", "someone/bare", "t", COMMIT)[0]["app.toml"].decode()):   # no origin, or one at another host
            self.assertIn('repos/owner/name"   # NOT YOURS YET', text); self.assertNotIn("repos/someone/bare", text)
        said = 'location = "https://api.github.com/repos/owner/name"\npeople = ["owner-account"]             # the people who may say yes to what Nyx waits for'
        text = service.draft_files("bare", "someone/bare", said, COMMIT, github=True)[0]["app.toml"].decode()   # a survey that says the template's own lines takes no swap away
        self.assertIn('\nlocation = "https://api.github.com/repos/someone/bare"\n', text); self.assertIn('\npeople = ["<your account>"]', text)
    def test_what_else_lies_in_the_templates_folder_is_no_part_of_a_draft(self):
        real = nyx.read_folder(pathlib.Path(service.__file__).resolve().parent / "examples" / "template")
        with unittest.mock.patch.object(nyx, "read_folder", return_value={**real, ".env": b"x", "jobs/.tests.md.swp": b"x", "__pycache__/x.pyc": b"x", "jobs/note.md~": b"x", "../up.md": b"x"}):
            files, wrong = service.draft_files("bare", "", "t", COMMIT)
        self.assertEqual(wrong, []); self.assertEqual(sorted(files), sorted(real))
    def test_a_key_that_the_cut_would_halve_is_still_left_out(self):
        address = "sam" + "@" + "corp.example.com"
        text = self.text("z" * (service.DRAFT_LINE - 6) + " " + address)   # the cut falls inside the address
        self.assertNotIn("sam", text.replace("same", "")); self.assertIn("left out: it held an email address", text)
    def test_without_a_repository_the_owner_writes_it(self):
        for repo in ("", None, 'x"\ny = 1'):
            files, wrong = service.draft_files("bare", repo, "t", COMMIT)
            self.assertEqual(wrong, [])
            self.assertEqual(nyx.load(files)[0]["repo"], "owner/name"); self.assertIn("not read from git's origin", files["app.toml"].decode("utf-8"))
    def test_what_is_not_known_is_said(self):
        self.assertIn("# the survey did not find how it is tested", self.text("not known").splitlines())
    def test_it_refuses(self):
        for name in ('a"b', "engines", "", "a b", "../x"):
            self.assertIsNone(service.draft_files(name, "", "t", COMMIT)[0], name)
        for commit in ("HEAD", "; rm"):
            self.assertIsNone(service.draft_files("bare", "", "t", commit)[0], commit)
    def test_a_template_that_would_start_something_is_refused(self):
        template = nyx.read_folder(ROOT / "examples" / "template")
        leaving = {**template, "app.toml": template["app.toml"] + b'\n[data]\ncode_may_leave = true\n'}
        with unittest.mock.patch.object(nyx, "read_folder", return_value=leaving):
            files, (why,) = service.draft_files("bare", "", "t", COMMIT)
        self.assertIsNone(files); self.assertTrue(why.startswith("the draft is not at rest"), why)
        renamed = {**template, "app.toml": template["app.toml"].replace(b'name = "template"', b'name = "other"')}
        with unittest.mock.patch.object(nyx, "read_folder", return_value=renamed):
            files, (why,) = service.draft_files("bare", "", "t", COMMIT)
        self.assertIsNone(files); self.assertTrue(why.startswith("Nyx's own template is not as a draft expects it"), why)


class Branch(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(); self.addCleanup(self.temporary.cleanup)
        self.root = pathlib.Path(self.temporary.name).resolve()
        self.bare = checkout(self.root)
        self.files = service.draft_files("bare", "", "make test", COMMIT)[0]
        self.folder = self.root / "work" / "bare" / "draft-nyx"
    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.bare), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout
    def nothing_is_left(self):
        self.assertEqual(self.git("branch", "--list", "nyx/*").strip(), ""); self.assertFalse(self.folder.exists())
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)
    def test_one_commit_on_a_new_branch_and_the_working_folder_is_untouched(self):
        (self.bare / "notes.txt").write_text("the owner's own, not committed\n")
        head = self.git("rev-parse", "HEAD")
        commit, why = service.draft_branch(self.bare, "main", self.files)
        self.assertEqual(why, ""); self.assertEqual(commit, self.git("rev-parse", "nyx/draft-nyx").strip())
        self.assertEqual(self.git("rev-list", "--count", "main..nyx/draft-nyx").strip(), "1")
        self.assertEqual(sorted(self.git("diff", "--name-only", "main", "nyx/draft-nyx").splitlines()), sorted(f".nyx/{name}" for name in self.files))
        self.assertIsNotNone(nyx.load(nyx.read_main(self.bare, "nyx/draft-nyx"))[0])
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "HEAD").strip(), "main"); self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertFalse((self.bare / ".nyx").exists()); self.assertEqual(self.git("status", "--porcelain").strip(), "?? notes.txt")
        self.assertFalse(self.folder.exists()); self.assertEqual(len(self.git("worktree", "list").splitlines()), 1); self.assertEqual(self.git("remote"), "")
    def test_a_branch_that_is_there_is_never_written_over(self):
        self.git("branch", "nyx/draft-nyx"); there = self.git("rev-parse", "nyx/draft-nyx")
        commit, why = service.draft_branch(self.bare, "main", self.files)
        self.assertIsNone(commit); self.assertIn("is there already", why); self.assertEqual(self.git("rev-parse", "nyx/draft-nyx"), there)
    def test_a_main_branch_with_a_nyx_is_refused(self):
        (self.bare / ".nyx").mkdir(); (self.bare / ".nyx" / "app.toml").write_text('name = "bare"\n'); self.git("add", "."); self.git("commit", "-qm", "its own")
        commit, why = service.draft_branch(self.bare, "main", self.files)
        self.assertIsNone(commit); self.assertIn("has a .nyx", why); self.assertEqual(self.git("branch", "--list", "nyx/*").strip(), "")
    def test_files_that_do_not_load_are_not_committed(self):
        with unittest.mock.patch.object(nyx, "load", return_value=(None, ["app.toml is wrong"])):
            self.assertEqual(service.draft_branch(self.bare, "main", self.files), (None, "nothing was committed: app.toml is wrong"))
        self.nothing_is_left()
    def test_a_commit_that_fails_leaves_nothing(self):
        commit, why = service.draft_branch(self.bare, "main", {**self.files, "../outside.txt": b"x"})
        self.assertIsNone(commit); self.assertTrue(why.startswith("nothing was committed"), why)
        self.nothing_is_left()
        self.assertFalse((self.bare.parent / "outside.txt").exists()); self.assertFalse((self.bare / "outside.txt").exists())   # refused before anything is written
    def test_no_program_the_checkout_names_for_watching_its_files_is_run(self):
        watch = self.bare.parent / "watch.sh"; watch.write_text(f"#!/bin/sh\ntouch {self.bare.parent}/ran-watch\n"); watch.chmod(0o755)
        self.git("config", "core.fsmonitor", str(watch))
        commit, why = service.draft_branch(self.bare, "main", self.files)
        self.assertEqual(why, ""); self.assertFalse((self.bare.parent / "ran-watch").exists())
    def test_a_main_branch_that_cant_be_read_is_refused(self):
        commit, why = service.draft_branch(self.bare, "no-such-branch", self.files)
        self.assertIsNone(commit); self.assertTrue(why.startswith("nothing was committed"), why); self.nothing_is_left()
    def test_no_hook_of_the_checkout_is_run(self):
        hooks = self.bare / ".git" / "hooks"; hooks.mkdir(exist_ok=True)
        for name in ("post-checkout", "post-commit", "pre-commit"):
            (hooks / name).write_text(f"#!/bin/sh\ntouch {self.bare.parent}/ran-{name}\n"); (hooks / name).chmod(0o755)
        commit, why = service.draft_branch(self.bare, "main", self.files)
        self.assertEqual(why, ""); self.assertEqual([path.name for path in self.bare.parent.glob("ran-*")], [])


class Draft(Fixture):
    def bare(self):
        return checkout(self.root)
    def surveyed(self, name, path, tests="make test", ref="HEAD"):
        """Keep a survey as `nyx survey` keeps one, without a model."""
        commit = run.git(path, "rev-parse", ref)
        st = self.home.state()
        id = state.action_id(name, service.SURVEY, "report", commit, tests)
        st.add_item(id, name, service.SURVEY, "report", {"title": "Survey", "commit": commit, "tests": tests}, {"P"})
        st.set_item(id, run.DONE, "kept")
        st.db.close()
    def drafted(self, bare):
        return nyx.read_main(bare, "nyx/draft-nyx")
    def test_a_checkout_without_a_nyx_gets_one_branch_and_the_commands(self):
        bare = self.bare()
        self.surveyed("bare", bare, "run make test")
        with unittest.mock.patch.object(service, "origin_repo", return_value="owner/bare"):   # as git's origin would name it; no remote is set, so nothing is asked of a network
            said = service.draft(self.home, str(bare))
        self.assertTrue(any(f"(cd {bare} && gh pr create" in line for line in said), said)                # started where the commits are
        self.assertEqual(subprocess.run(["git", "-C", str(bare), "config", "--get-regexp", r"^branch\.nyx"], capture_output=True, text=True).stdout, "")   # the branch follows no branch of a remote
        self.assertTrue(said[0].startswith("drafted: branch nyx/draft-nyx"), said)
        self.assertTrue(any("push origin nyx/draft-nyx" in line for line in said)); self.assertTrue(any("gh pr create --repo owner/bare --head nyx/draft-nyx" in line for line in said))
        config = nyx.load(self.drafted(bare))[0]
        self.assertEqual((config["name"], config["repo"]), ("bare", "owner/bare")); self.assertFalse(any(job["enabled"] for job in config["jobs"].values()))
        self.assertIn(b"# run make test", self.drafted(bare)["app.toml"]); self.assertFalse((bare / ".nyx").exists())
        self.assertIn(("draft", "done"), [(line.get("stage"), line.get("result")) for line in service.log(self.home, limit=None)])
        self.assertEqual(service.inbox(self.home), []); self.assertFalse((self.home.data / "work" / "bare" / "draft-nyx").exists())
    def test_a_draft_that_cant_be_recorded_is_not_kept(self):
        bare = self.bare(); self.surveyed("bare", bare)
        with unittest.mock.patch.object(service.ledger, "append", side_effect=ValueError("the ledger's last line is not whole")):
            said = service.draft(self.home, str(bare))
        self.assertTrue(said[0].startswith("refused: the record could not be written"), said); self.assertEqual(run.git(bare, "branch", "--list", "nyx/*"), "")
    def test_under_a_stop_of_everything_not_even_the_remote_is_asked(self):
        bare = self.bare(); self.surveyed("bare", bare); self.home.stop_file.write_text("")
        with unittest.mock.patch.object(service, "surveyable", side_effect=AssertionError("asked")):
            self.assertTrue(service.draft(self.home, str(bare))[0].startswith("refused: stopped"))
    def test_git_that_does_not_answer_is_a_refusal_and_no_traceback(self):
        bare = self.bare(); self.surveyed("bare", bare)
        with unittest.mock.patch.object(service, "draft_branch", side_effect=subprocess.TimeoutExpired("git", 120)):
            self.assertEqual(service.draft(self.home, str(bare)), ["refused: nothing was committed: TimeoutExpired"])
    def test_without_a_survey_it_says_to_survey_first(self):
        bare = self.bare()
        (line,) = service.draft(self.home, str(bare))
        self.assertTrue(line.startswith("refused: no survey of bare is kept: run nyx survey"), line); self.assertEqual(run.git(bare, "branch", "--list", "nyx/*"), "")
    def test_a_survey_of_another_repository_of_that_name_is_not_used(self):
        bare = self.bare()
        self.surveyed("bare", self.app)   # kept under the name, of a commit this checkout has not
        self.assertIn("no survey of bare is kept", service.draft(self.home, str(bare))[0]); self.assertEqual(run.git(bare, "branch", "--list", "nyx/*"), "")
    def test_the_newest_survey_is_the_one_used(self):
        bare = self.bare()
        self.surveyed("bare", bare, "old words"); self.surveyed("bare", bare, "new words")
        self.assertTrue(service.draft(self.home, str(bare))[0].startswith("drafted:"))
        self.assertIn(b"# new words", self.drafted(bare)["app.toml"]); self.assertNotIn(b"old words", self.drafted(bare)["app.toml"])
    def test_a_usable_nyx_is_its_owners(self):
        self.surveyed("example", self.app, ref="origin/main")
        self.assertEqual(service.draft(self.home, "example"), ["refused: example has a usable .nyx on its main branch: its settings are its owner's"])
        self.assertEqual(run.git(self.app, "branch", "--list", "nyx/*"), "")
    def test_a_nyx_that_is_not_usable_is_not_written_over(self):
        (self.app / ".nyx/app.toml").write_text("name = 1\n"); self.commit("broken")
        self.assertIn("that is not usable", service.draft(self.home, str(self.app))[0]); self.assertEqual(run.git(self.app, "branch", "--list", "nyx/*"), "")
    def test_it_is_refused_under_a_stop(self):
        bare = self.bare(); self.surveyed("bare", bare)
        self.home.stop_file.write_text("")
        self.assertTrue(service.draft(self.home, str(bare))[0].startswith("refused: stopped")); self.assertEqual(run.git(bare, "branch", "--list", "nyx/*"), "")
    def test_the_repository_is_read_from_origin_only_where_it_is_a_code_host(self):
        folder = self.root / "fresh"; folder.mkdir(); run.git(folder, "init", "-q")
        self.assertEqual(service.origin_repo(folder), "")   # no origin at all
        for address, repo in (("https://github.com/owner/name.git", "owner/name"), ("git" + AT + "host.example:owner/name", "owner/name"), ("ssh://git" + AT + "host.example/owner/name.git", "owner/name"),
                              ("https://user:secret" + AT + "github.com/owner/name", ""), ("/srv/git/name.git", ""), ("https://github.com/owner", "")):
            run.git(folder, "config", "remote.origin.url", address)
            self.assertEqual(service.origin_repo(folder), repo, address)
            self.assertEqual(service.origin_repo(folder, "github.com"), repo if "//github.com/" in address else "", address)   # asked for one host: only an address there
        run.git(folder, "config", "remote.origin.url", "https://github.com.example/owner/name")
        self.assertEqual(service.origin_repo(folder, "github.com"), "")
    def test_without_an_origin_the_owner_is_told_to_add_one(self):
        bare = self.bare(); self.surveyed("bare", bare)
        said = service.draft(self.home, str(bare))
        self.assertTrue(said[0].startswith("drafted:"), said)
        self.assertTrue(any("git's origin names no code host" in line for line in said)); self.assertFalse(any("gh pr create" in line for line in said))
        self.assertEqual(nyx.load(self.drafted(bare))[0]["repo"], "owner/name")


class Command(unittest.TestCase):
    def test_the_command_prints_what_happened_and_says_refused_with_4(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = run.Home(pathlib.Path(temporary) / "config", pathlib.Path(temporary) / "data")
            for said, code in ((["drafted: branch nyx/draft-nyx of /tmp/x", "  to push it: ..."], 0), (["refused: no survey of x is kept: run nyx survey /tmp/x first"], 4)):
                out = io.StringIO()
                with unittest.mock.patch.object(service, "draft", return_value=said) as draft, contextlib.redirect_stdout(out):
                    self.assertEqual(nyx.command(home, "draft", ["/tmp/x"], run, service), code)
                draft.assert_called_once_with(home, "/tmp/x"); self.assertEqual(out.getvalue(), "\n".join(said) + "\n")
            self.assertIn("nyx draft <checkout>", nyx.__doc__)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(nyx.command(home, "draft", [], run, service), 2)   # no path: the help is printed


if __name__ == "__main__":
    unittest.main()
