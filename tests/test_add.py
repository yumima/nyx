# SPDX-License-Identifier: AGPL-3.0-only
"""An application is added straight from its repository. A bare repository on this computer stands in for the code host."""
import contextlib, io, os, pathlib, subprocess, sys, threading, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, nyx, ops, run
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class Hosted(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.bare = self.root / "host/owner/example.git"
        subprocess.run(["git", "clone", "--quiet", "--bare", str(self.app), str(self.bare)], check=True, capture_output=True)
        rewrite = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.{self.root}/host/.insteadOf", "GIT_CONFIG_VALUE_0": "https://github.com/"}
        patch = unittest.mock.patch.dict(os.environ, rewrite); patch.start(); self.addCleanup(patch.stop)
        self.new = run.Home(self.root / "new/config", self.root / "new/data")
        self.where = self.new.data / "checkouts" / "owner-example"
    def push(self, message):
        self.commit(message); self.git("push", "--quiet", str(self.bare), "HEAD:main")


class Named(Hosted):
    def test_a_second_checkout_of_a_listed_application_is_refused_and_the_first_goes_on_working(self):
        self.assertEqual(ops.add_repository(self.new, "owner/example")[0]["name"], "example"); listed = (self.new.config / "apps").read_text()
        config, wrong = ops.add(self.new, self.app); self.assertIsNone(config); self.assertIn(f"listed already, at {self.where}", wrong[0])
        self.assertEqual((self.new.config / "apps").read_text(), listed); self.assertEqual(run.applications(self.new)["example"].problems, [])
        self.assertEqual(ops.add(self.new, self.where)[0]["name"], "example")   # itself, once more: nothing new
    def test_its_own_checkout_listed_in_another_spelling_is_known_and_never_removed(self):
        ops.add_repository(self.new, "owner/example"); other = self.root / "elsewhere"; other.symlink_to(self.new.data); line = f"{other}/checkouts/owner-example\n"; (self.new.config / "apps").write_text(line)
        self.assertEqual(ops.add_repository(self.new, "owner/example")[0]["name"], "example"); self.assertEqual((self.new.config / "apps").read_text(), line)
        (self.where / ".nyx/app.toml").write_text("not settings"); self.git("rm", "-rq", ".nyx"); self.push("no settings any more")
        self.assertIsNone(ops.add_repository(self.new, "owner/example")[0]); self.assertTrue(self.where.is_dir())
    def test_in_a_terminal_git_stays_of_that_terminal(self):
        with unittest.mock.patch.object(engines, "started", side_effect=AssertionError): self.assertEqual(ops.clone(self.new, "owner/example"), (self.where, []))
    def test_a_folder_listed_that_can_no_longer_be_read_holds_up_no_other(self):
        self.new.config.mkdir(parents=True); (self.new.config / "apps").write_text(f"{self.root}/gone\n"); self.assertEqual(ops.add(self.new, self.app)[0]["name"], "example")
    def test_a_clone_ends_with_nyx_and_leaves_nothing(self):
        slow = self.root / "slow"; slow.mkdir(); (slow / "git").write_text('#!/bin/sh\nfor last; do :; done\nmkdir -p "$last"\nexec sleep 60\n'); (slow / "git").chmod(0o755)
        self.addCleanup(engines.OVER.clear); said = []
        with unittest.mock.patch.dict(os.environ, {"PATH": f"{slow}:{os.environ['PATH']}"}):
            work = threading.Thread(target=lambda: said.append(ops.clone(self.new, "owner/example"))); work.start()
            for _ in range(200):
                if self.where.is_dir(): break
                time.sleep(0.02)
            self.assertTrue(self.where.is_dir()); engines.over().cancel(); work.join(10)
        self.assertFalse(work.is_alive()); self.assertIsNone(said[0][0]); self.assertFalse(self.where.exists())


class Clone(Hosted):
    def test_clone_fetches_and_checks_out_a_repository(self):
        # First clone succeeds and produces the expected checkout folder with .nyx/app.toml.
        self.assertEqual(ops.clone(self.new, 'owner/example'), (self.where, []))
        self.assertTrue((self.where / '.nyx/app.toml').is_file())

        # After pushing a new commit and creating an untracked file in the checkout,
        # fetching via full https URL succeeds and both files are present.
        (self.app / 'later.txt').write_text('later')
        self.push('later')
        (self.where / 'left.txt').write_text('left')
        self.assertEqual(ops.clone(self.new, 'https://github.com/owner/example.git'), (self.where, []))
        self.assertTrue((self.where / 'later.txt').is_file())
        self.assertTrue((self.where / 'left.txt').is_file())

        # Cloning a missing repository fails with 'was not cloned' and leaves no folder.
        result = ops.clone(self.new, 'owner/missing')
        self.assertIsNone(result[0])
        self.assertIn('was not cloned', result[1][0])
        self.assertFalse((self.new.data / 'checkouts' / 'owner-missing').exists())

        # Cloning a different host into the same folder name fails with 'is not a clone of'.
        result = ops.clone(self.new, 'https://example.com/owner/example')
        self.assertIn('is not a clone of', result[1][0])
        self.assertTrue(self.where.exists())

        # When subprocess.run raises AssertionError (e.g. for invalid addresses), clone returns None.
        with unittest.mock.patch('subprocess.run', side_effect=AssertionError):
            self.assertIsNone(ops.clone(self.new, '--upload-pack=x/y')[0])
            self.assertIsNone(ops.clone(self.new, 'file:///tmp/owner/example')[0])


class Add(Hosted):
    def test_an_application_is_added_from_its_repository_and_listed_once(self):
        for _ in range(2):
            self.assertEqual(ops.add_repository(self.new, "owner/example")[0]["name"], "example")
        self.assertEqual((self.new.config / "apps").read_text(), f"{self.where.resolve()}\n")
        self.assertEqual(list(run.applications(self.new)), ["example"])

    def test_a_cloned_checkout_follows_the_main_branch_at_each_fetch(self):
        ops.add_repository(self.new, "owner/example")
        (self.app / "later.txt").write_text("later\n"); self.push("later")
        head = lambda folder: subprocess.run(["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        run.applications(self.new, fetch=True); self.assertNotEqual(head(self.where), head(self.app))   # reading the applications moves nothing, fetched or not
        run.cycle(self.new, {}); self.assertEqual(head(self.where), head(self.app)); self.assertTrue((self.where / "later.txt").is_file())   # a cycle, under the application's own lock: the tests run there are of the commit just fetched
        (self.where / ".git/index.lock").write_text(""); (self.app / "last.txt").write_text("last\n"); self.push("last")
        self.assertTrue(run.cycle(self.new, {})); self.assertEqual(list(run.applications(self.new)), ["example"]); self.assertIsNotNone(run.applications(self.new)["example"].config)   # a checkout that can't be moved stays, and its application is read as ever
        (self.where / ".git/index.lock").unlink()
        self.git("checkout", "--quiet", "-b", "the-owners-own"); (self.app / "more.txt").write_text("more\n"); self.commit("the owner's work"); mine = head(self.app)
        run.cycle(self.home, {}); self.assertEqual(head(self.app), mine)                                 # a folder of the owner's is never moved
    def test_nothing_is_listed_and_the_clone_is_removed_when_its_nyx_is_not_usable(self):
        (self.app / ".nyx/app.toml").write_text("not = 'usable'\n")
        self.push("broken")
        config, wrong = ops.add_repository(self.new, "owner/example")
        self.assertIsNone(config)
        self.assertTrue(wrong)
        self.assertFalse(self.where.exists())
        self.assertFalse((self.new.config / "apps").exists())

        self.assertIsNone(ops.add_repository(self.new, "owner/missing")[0])
        self.assertFalse((self.new.config / "apps").exists())

    def test_nyx_add_takes_a_repository_or_a_folder_and_the_help_and_readme_say_both(self):
        patch = unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.new.config), "NYX_DATA": str(self.new.data)}); patch.start(); self.addCleanup(patch.stop)   # put back afterwards, whatever they were
        def command(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out): code = nyx.main(list(args))
            return code, out.getvalue()
        self.assertEqual(command("add", "owner/example"), (0, f"  cloned from https://github.com/owner/example into {self.where}\nadded example\n"))
        self.assertEqual((self.new.config / "apps").read_text(), f"{self.where.resolve()}\n")
        code, said = command("add", "--upload-pack=x/y"); self.assertEqual(code, 1); self.assertIn("is not a repository", said); self.assertIn("nothing was added", said)
        code, said = command("add", str(self.app)); self.assertEqual(code, 1); self.assertIn(f"example is listed already, at {self.where}", said); self.assertNotIn("Next:", said)
        (self.new.config / "apps").write_text(""); self.assertEqual(command("add", str(self.app)), (0, "added example\n"))   # a folder
        root = pathlib.Path(nyx.__file__).resolve().parent
        for text in (nyx.__doc__, (root / "README.md").read_text(encoding="utf-8")):
            lines = [line for line in text.splitlines() if line.strip().startswith("nyx add ")]
            self.assertTrue(lines); self.assertIn("owner/name", lines[0]); self.assertIn("https address", lines[0])


class Address(unittest.TestCase):
    def test_only_owner_name_and_https_addresses_are_repositories(self):
        self.assertEqual(ops.repository("owner/example"), ("https://github.com/owner/example", "owner-example", ""))
        self.assertEqual(ops.repository("https://example.com/owner/example.git"), ("https://example.com/owner/example", "owner-example", ""))
        for wrong in ("-owner/example", "--upload-pack=x/y", "https://someone:word@example.com/owner/example",
                      "https://someone@example.com/owner/example", "file:///tmp/owner/example", "/tmp/owner/example",
                      "./owner/example", "../owner/example", "~/owner/example", "owner/..", "owner/.git",
                      "http://example.com/owner/example", "ssh://example.com/owner/example",
                      "example.com:owner/example", "https://example.com/owner", "owner/example\n", "owner", "", None):
            address, folder, why = ops.repository(wrong)
            self.assertEqual((address, folder), (None, None), wrong)
            self.assertIn("is not a repository", why)


if __name__ == "__main__":
    unittest.main()
