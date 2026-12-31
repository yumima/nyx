# SPDX-License-Identifier: AGPL-3.0-only
"""Setting up and updating say what is so: of a folder, a unit, a copy, host.toml and a program that did its work in silence."""
import contextlib, io, os, pathlib, subprocess, sys, tempfile, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import desktop, nyx, ops, run, state


class Added(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); root = pathlib.Path(self.dir.name)
        self.root = root
        (root / "notes.txt").write_text("not an application\n")
        self.home = run.Home(root / "config", root / "data")
        patch = unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}); patch.start(); self.addCleanup(patch.stop)
    def tearDown(self): self.dir.cleanup()

    def command(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): code = nyx.main(list(args))
        return code, out.getvalue()

    def test_nyx_add_of_a_file_says_what_is_wrong_with_it_and_lists_nothing(self):
        code, said = self.command("add", str(self.root / "notes.txt"))
        self.assertEqual(code, 1)
        self.assertIn("nothing was added", said)          # nothing is listed, as the command says
        self.assertFalse((self.home.config / "apps").exists())
        self.assertNotIn("is not a repository", said)     # it is not a repository at all: say what it is
        self.assertIn(str(self.root / "notes.txt"), said)


class HostWithNoApplication(unittest.TestCase):
    def test_a_refused_host_toml_is_said_where_no_application_is_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = run.Home(pathlib.Path(tmp) / "config", pathlib.Path(tmp) / "data")
            home.config.mkdir(); home.data.mkdir()
            script, host = pathlib.Path(nyx.__file__).resolve(), home.config / "host.toml"
            host.write_text('owner = "the-owner"\n')
            self.assertEqual(ops.refused_settings(home, script), [])   # settings that are right: nothing to say
            host.write_text('owner = "the-owner"\nheartbeat = "http://watch.example.com"\n')
            self.assertIsNone(home.host())   # this version does refuse the file, whole
            self.assertIn("host.toml: heartbeat must be the https address", "\n".join(ops.refused_settings(home, script)))


def deaf(words, **_):
    """A gsettings that ends well and says nothing on its error stream, and whose list never changes."""
    return subprocess.CompletedProcess(words, 0, stdout="['files.desktop']\n" if words[1] == "get" else "", stderr="")


class SilentSuccess(unittest.TestCase):
    def setUp(self):
        for one in (unittest.mock.patch.object(desktop, "MAC", False), unittest.mock.patch.object(desktop, "elsewhere", lambda: ""), unittest.mock.patch.object(desktop.subprocess, "run", deaf)):
            one.start(); self.addCleanup(one.stop)

    def test_a_list_that_did_not_change_is_said_to_be_that(self):
        self.assertEqual(desktop.in_dock(), ("not put in the dock: gsettings did not change its list", True))


class UnitWithASpace(unittest.TestCase):
    def test_a_unit_is_known_for_the_nyx_it_runs_whatever_its_folder_is_called(self):
        with tempfile.TemporaryDirectory() as folder:
            top = pathlib.Path(folder).resolve(); unit = top / "nyx.service"
            unit.write_text(f'[Service]\nExecStart="/opt/a$b/python3" "{top}/my \\"50%%\\" $$tools/nyx.py" run\n')   # as systemd wants it written: %% is one %, $$ one $
            self.assertIs(ops.starts(unit, top / 'my "50%" $tools/nyx.py'), True); self.assertIs(ops.starts(unit, "/opt/other/nyx.py"), False)


class UnknownStatus(unittest.TestCase):
    def test_a_copy_whose_changes_cant_be_asked_for_is_not_updated(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder).resolve()
            repo, far, home = root / "nyx-copy", root / "far", run.Home(root / "config", root / "data")
            (repo / "tests").mkdir(parents=True)
            def git(*args): return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout.strip()
            git("init", "-q", "-b", "main")
            (repo / "mine.txt").write_text("as published\n")
            (repo / "tests/test_x.py").write_text("import unittest\nclass T(unittest.TestCase):\n    def test_x(self): pass\n")
            git("add", "-A"); git("commit", "-qm", "one"); git("tag", "v0.1.0")
            (repo / "new.txt").write_text("new\n"); git("add", "-A"); git("commit", "-qm", "two"); git("tag", "v0.2.0")
            git("checkout", "-q", "--detach", "v0.1.0")
            subprocess.run(["git", "init", "-q", "--bare", str(far)], check=True, capture_output=True); git("remote", "add", "origin", str(far))
            before = git("rev-parse", "HEAD")
            (repo / "mine.txt").write_text("changed by the owner\n")   # a change of its own, in a file both versions have alike: git's checkout carries it along
            git("config", "status.showUntrackedFiles", "nonsense")     # git status ends with an error and prints nothing; every other command works
            with unittest.mock.patch.object(ops, "restarted", lambda home, script, windows=True: ([], True)):   # never the service of the account that runs this test
                what, ok = ops.update(repo, home, lambda line: None)
            self.assertEqual(git("rev-parse", "HEAD"), before, f"a copy with changes of its own was switched: {what}")
            self.assertFalse(ok, what)


class ColumnOfAnotherNyxEmptied(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.st = state.State(pathlib.Path(folder.name) / "state.db"); self.addCleanup(self.st.db.close)

    def test_a_row_written_again_keeps_what_another_nyx_put_in_its_own_column(self):
        self.st.ran("example", "post", 100.0)
        self.st.db.execute("alter table ran add column of_another text")
        self.st.db.execute("update ran set of_another = 'kept'")
        self.st.ran("example", "post", 200.0, ok=False)
        self.assertEqual(self.st.last_ran("example", "post"), (200.0, False))   # the write itself went through
        self.assertEqual(self.st.db.execute("select of_another from ran").fetchall(), [("kept",)], "writing the row again emptied the column of another Nyx")


if __name__ == "__main__":
    unittest.main()
