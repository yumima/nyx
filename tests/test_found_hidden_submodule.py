# SPDX-License-Identifier: AGPL-3.0-only
"""guard.changed_paths says it gives the paths a change touches, but it leaves out a submodule that the change's own
.gitmodules asks git to ignore: a change can put one on a guarded path and the guard never hears of that path."""
import pathlib, subprocess, sys, tempfile, types, unittest, unittest.mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import guard, run, service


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


if __name__ == "__main__":
    unittest.main()
