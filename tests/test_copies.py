# SPDX-License-Identifier: AGPL-3.0-only
"""A copy of the main branch and what a change touches: read as git has it, whatever the names and bytes, and taken away without a trace."""
import contextlib, os, pathlib, stat, subprocess, sys, tempfile, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, guard, run, service


class ClearingACopyChangesRightsOutsideIt(unittest.TestCase):
    def setUp(self):
        top = tempfile.TemporaryDirectory()
        self.addCleanup(top.cleanup)
        root = pathlib.Path(top.name).resolve()
        self.repository, self.folder, self.outside = root / "app", root / "work" / "look-plan", root / "owners"
        self.repository.mkdir()
        subprocess.run(["git", "-C", str(self.repository), "init"], check=True, capture_output=True)
        self.folder.mkdir(parents=True)   # a copy git no longer knows: it refuses, and the folder is removed by hand
        (self.folder / "kept.txt").write_text("on main\n")
        self.outside.mkdir()
        os.chmod(self.outside, 0o500)   # the owner's own folder, closed to writing

        def restore():   # so that the test's own folder can be removed, whatever the code did
            with contextlib.suppress(OSError):
                os.chmod(self.outside, 0o700)
        self.addCleanup(restore)

    def test_a_link_left_in_the_copy_does_not_change_the_rights_of_the_folder_it_names(self):
        os.symlink(self.outside, self.folder / "way-out")   # what a program started there can do: ln -s <folder> way-out
        run.cleared(self.repository, self.folder)
        self.assertFalse(os.path.lexists(self.folder), "the copy of the main branch was not removed")
        self.assertTrue(self.outside.is_dir(), "the folder outside the copy is gone")
        self.assertEqual(stat.S_IMODE(os.stat(self.outside).st_mode), 0o500,
                         "removing the copy changed the rights of a folder outside it, through a link left in the copy")


class CopyLeftUnreadableAtItsTop(unittest.TestCase):
    def setUp(self):
        if os.geteuid() == 0:
            self.skipTest("the administrator reads a folder whatever its rights are")
        top = tempfile.TemporaryDirectory()
        self.addCleanup(top.cleanup)
        root = pathlib.Path(top.name).resolve()
        self.repository, self.folder = root / "app", root / "work" / "look-plan"
        self.repository.mkdir()
        self.folder.parent.mkdir()

        def git(*args):
            subprocess.run(["git", "-C", str(self.repository), *args], check=True, capture_output=True)
        git("init")
        (self.repository / "kept.txt").write_text("on main\n")
        git("add", "-A")
        git("-c", "user.name=t", "-c", "user.email=t" + "@example.invalid", "commit", "-m", "one")
        git("worktree", "add", "--quiet", "--force", "--detach", str(self.folder), "HEAD")

        def restore():   # so that the test's own folder can be removed, whatever the code did
            with contextlib.suppress(OSError):
                os.chmod(self.folder, 0o700)
        self.addCleanup(restore)

    def test_a_copy_whose_top_folder_was_left_without_any_right_is_removed(self):
        self.assertTrue((self.folder / "kept.txt").exists())   # the copy is there, as the program found it
        os.chmod(self.folder, 0)   # what a program started there can do: chmod 0 .
        run.cleared(self.repository, self.folder)
        self.assertFalse(os.path.lexists(self.folder), "the copy of the main branch was not removed")


class CommitNotUtf8(unittest.TestCase):
    def test_a_commit_of_a_file_that_is_not_utf8_is_still_read(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*args):
                return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout.strip()
            git("init", "-q", "-b", "main")
            (pathlib.Path(d) / "code.py").write_text("one = 1\n")
            git("add", "-A"); git("commit", "--no-gpg-sign", "--no-verify", "-qm", "one")
            (pathlib.Path(d) / "names.txt").write_bytes(b"name = caf\xe9\n")   # Latin-1; without a NUL byte git shows it as text
            git("add", "-A"); git("commit", "--no-gpg-sign", "--no-verify", "-qm", "two")
            head = git("rev-parse", "HEAD")
            application = types.SimpleNamespace(path=pathlib.Path(d), ref="main", config={"name": "example"})
            never = types.SimpleNamespace(last_seen=lambda *asked: None)
            readers = {"service.commit": lambda: service.commit(None, "example", head)["text"],
                       "run.changed": lambda: run.changed(application, never, "reviewer", {"commit": head})[1]}
            with unittest.mock.patch.object(run, "applications", return_value={"example": application}):
                for name, read in readers.items():
                    with self.subTest(reader=name):
                        try:
                            text = read()
                        except UnicodeDecodeError as error:
                            self.fail(f"{name} can't read a commit whose file is not UTF-8: {error}")
                        self.assertIn("+name = caf", text)   # how the odd byte itself is shown is left open


class FileNameNotUtf8(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name).resolve()
        self.app = root / "app"
        (self.app / ".nyx").mkdir(parents=True)
        config = root / "config"
        config.mkdir()
        (config / "apps").write_text(f"{self.app}\n", encoding="utf-8")
        self.home = types.SimpleNamespace(config=config)

        def git(*args):
            subprocess.run(["git", "-C", str(self.app), *args], check=True, capture_output=True)
        git("init")
        (self.app / ".nyx" / "app.toml").write_bytes(b'name = "x"\n')
        try:
            with open(os.path.join(os.fsencode(self.app / ".nyx"), b"note-\xff.md"), "wb") as file:   # a name git keeps as these bytes
                file.write(b"a note\n")
        except OSError:
            self.skipTest("this computer's files take no name that is not UTF-8")
        git("add", "-A")
        git("-c", "user.name=t", "-c", "user.email=t" + "@example.invalid", "commit", "-m", "one")
        git("update-ref", "refs/remotes/origin/main", "HEAD")

    def test_the_application_is_read_or_refused_and_the_others_go_on(self):
        try:
            found = run.applications(self.home)
        except ValueError as error:
            self.fail(f"a file name under .nyx that is not UTF-8 stopped every application: {type(error).__name__}")
        self.assertEqual([app.path for app in found.values()], [self.app])


class HiddenSubmodule(unittest.TestCase):
    def test_a_submodule_the_change_asks_to_ignore_is_still_a_changed_path(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*args):
                return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout
            git("init", "-q", "-b", "main")
            (pathlib.Path(d) / "code.py").write_text("one = 1\n")
            git("add", "-A"); git("commit", "--no-gpg-sign", "--no-verify", "-qm", "one")
            linked = git("rev-parse", "HEAD").strip()   # any commit does: git keeps only its name
            git("checkout", "-qb", "nyx/x")
            (pathlib.Path(d) / ".gitmodules").write_text('[submodule "extra"]\n\tpath = .nyx/extra\n\turl = https://example.com/extra.git\n\tignore = all\n')
            git("add", ".gitmodules"); git("update-index", "--add", "--cacheinfo", f"160000,{linked},.nyx/extra")
            git("commit", "--no-gpg-sign", "--no-verify", "-qm", "two")
            self.assertEqual(git("ls-tree", "-r", "--name-only", "HEAD").split(), [".gitmodules", ".nyx/extra", "code.py"])   # the commit does hold it
            self.assertEqual(sorted(guard.changed_paths(d, "main", "nyx/x")), [".gitmodules", ".nyx/extra"])

    def test_one_the_main_branch_hides_and_one_the_computers_git_hides_are_refused_by_the_guard(self):
        for hidden_by in ("the main branch", "this computer's git"):
            with self.subTest(hidden_by=hidden_by), tempfile.TemporaryDirectory() as d:
                def git(*args):
                    return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout.strip()
                def link(commit):
                    git("update-index", "--add", "--cacheinfo", f"160000,{commit},.github/shared")
                    git("commit", "--no-gpg-sign", "--no-verify", "-qm", "a link")
                git("init", "-q", "-b", "main")
                (pathlib.Path(d) / "code.py").write_text("one = 1\n")
                git("add", "-A"); git("commit", "--no-gpg-sign", "--no-verify", "-qm", "one")
                if hidden_by == "the main branch":
                    (pathlib.Path(d) / ".gitmodules").write_text('[submodule "shared"]\n\tpath = .github/shared\n\turl = https://example.com/shared.git\n\tignore = all\n')
                    git("add", ".gitmodules"); link(git("rev-parse", "HEAD"))
                else:
                    git("config", "diff.ignoreSubmodules", "all")
                git("checkout", "-qb", "nyx/x")
                (pathlib.Path(d) / "code.py").write_text("one = 2\n")
                git("add", "code.py"); link(git("rev-parse", "HEAD"))
                paths = guard.changed_paths(d, "main", "nyx/x")
                self.assertEqual(sorted(paths), [".github/shared", "code.py"])
                action = guard.Action.read({"job": "fixer", "kind": "pull-request", "id": "1", "branch": "nyx/x", "paths": paths})
                decision = guard.pull_request(action, {"repo": "example/app", "paths": {"refused": [], "to_authority": []}}, None, {})
                self.assertFalse(decision.allowed)
                self.assertIn(".github/shared", decision.reason)
                # Whoever judges the change is shown the link too: at the page, and in what a job that reads code is given.
                application = types.SimpleNamespace(path=pathlib.Path(d), ref="main", config={"name": "example"})
                with unittest.mock.patch.object(run, "applications", return_value={"example": application}):
                    self.assertIn("+Subproject commit", service.change(None, {"app": "example", "kind": "pull-request", "content": {"branch": "nyx/x"}}))
                    self.assertIn("+Subproject commit", service.commit(None, "example", git("rev-parse", "nyx/x"))["text"])
                never = types.SimpleNamespace(last_seen=lambda *asked: None)
                self.assertIn("+Subproject commit", run.changed(application, never, "reviewer", {"commit": git("rev-parse", "nyx/x")})[1])


class StrayedIgnoresCase(unittest.TestCase):
    def test_a_file_named_in_other_capitals_is_not_the_one_the_task_names(self):
        changed = ["docs/Guide.md", "docs/guide.md", "other.txt"]   # git keeps the first two as two files
        self.assertEqual(run.strayed(changed, [], ["docs/guide.md"]), ["docs/Guide.md", "other.txt"],
                         "a file the task doesn't name was taken for the one it names")


class ServedCaseReason(unittest.TestCase):
    def test_a_served_application_is_told_why_its_cases_can_not_be_tried(self):
        config = {"name": "example", "jobs": {"fix": {}},
                  "build": {"prepare": [], "blocked_hosts": ["shop.example.com"], "serve": "make serve", "ready_url": "https://localhost:8443/health"}}
        application = types.SimpleNamespace(config=config, files={"cases/fix.toml": b'[[case]]\ninput = "x"\nmakes = 1\npasses = true\n'})
        for way in ("sealed", "open"):
            with self.subTest(tests=way):
                host = {"applications": {"example": {"tests": way}}}
                make, why = run.trying(None, application, "fix", None, host)   # it answers before it needs a home or an engine
                self.assertIsNone(make)
                self.assertEqual(why, run.live(host, config))                  # the true reason: neither setting helps


PLACE = "/srv/kept-here/shop"   # below nobody's home folder


class FolderOutsideHome(unittest.TestCase):
    def said(self, summary):
        """The text of the comment Nyx writes under the pull request of an application whose checkout is at PLACE."""
        home = types.SimpleNamespace(data=pathlib.Path("/srv/nyx-data"), config=pathlib.Path("/srv/nyx-config"))
        application = types.SimpleNamespace(path=pathlib.Path(PLACE), kept=None, config={"name": "shop", "repo": "o/shop"})
        item = {"id": "a1", "app": "shop", "job": "coder", "ref": "https://example.com/o/shop/pull/7",
                "content": {"commit": "c" * 40, "branch": "nyx/coder-1", "summary": summary, "tests": "passed"}}
        sent = []
        def ask(table, token, method, path, body=None):
            sent.append(body["body"])
            return 201, {}
        with unittest.mock.patch.object(codehost, "table_of", lambda *given: {"connector": "github"}), \
             unittest.mock.patch.object(codehost, "token_of", lambda *given: "the-key"), \
             unittest.mock.patch.object(codehost, "pages", lambda *given: (200, [])), \
             unittest.mock.patch.object(codehost, "ask", ask):
            self.assertTrue(codehost.comment(home, application, item))
        self.assertEqual(len(sent), 1)
        return sent[0]

    def test_where_the_application_is_kept_is_not_told_at_the_code_host(self):
        text = self.said(f"The total is rounded once now, in {PLACE}/total.py.")
        self.assertIn("The total is rounded once now", text)   # the words themselves are told
        self.assertNotIn(PLACE, text); self.assertIn("in shop/total.py.", text)
    def test_a_short_folder_spoils_no_other_path_and_a_home_folder_is_never_told(self):
        home, application = types.SimpleNamespace(data=pathlib.Path("/data"), config=pathlib.Path("/config")), types.SimpleNamespace(path=pathlib.Path("/app"), kept=None)
        told = lambda text: codehost.placeless(home, application, text)
        with unittest.mock.patch.object(pathlib.Path, "home", lambda: pathlib.Path("/people/ann")):
            self.assertEqual(told("src/app/main.py, ./app, https://example.com/app and /app/main.py"), "src/app/main.py, ./app, https://example.com/app and app/main.py")
            self.assertEqual(told("/people/ann/x, /people/ann-old/y and file:///people/ann_backup"), "~/x, ~-old/y and file://~_backup")
    def test_a_folder_is_not_told_whatever_stands_right_before_it(self):
        text = self.said(f"gcc -I{PLACE}/include; a\\n{PLACE}/x.py; \x1b[31m{PLACE}/y.py"); self.assertNotIn(PLACE, text); self.assertIn("-Ishop/include", text)
    def test_neither_are_nyx_s_own_folders(self):
        text = self.said(f"See /srv/nyx-data/work/shop/x.log, /srv/nyx-config/host.toml and {pathlib.Path.home()}/a. It is in {PLACE}.")
        self.assertIn("See <nyx>/work/shop/x.log, <nyx>/host.toml and ~/a. It is in shop.", text)


if __name__ == "__main__":
    unittest.main()
