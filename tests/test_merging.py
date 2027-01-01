# SPDX-License-Identifier: AGPL-3.0-only
"""The owner's own merge: one press puts exactly the change they were shown into the main branch, and everything else is refused with nothing changed."""
import pathlib, re, sys, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import guard, merging, run, service, suggest
import test_needs

ROOT = pathlib.Path(__file__).resolve().parents[1]


class Merging(test_needs.Kept):
    def setUp(self):
        super().setUp(); self.makers(); self.alone(); self.git("config", "user.name", "someone"); self.git("config", "user.email", "someone@example.com"); self.main = run.main_name(self.home, self.there())
    def alone(self):
        """No remote, and nothing that says there is one: the main branch is this folder's own."""
        for ref in run.git(self.app, "for-each-ref", "--format=%(refname)", "refs/remotes").split(): self.git("update-ref", "--no-deref", "-d", ref)
    def commit(self, message):
        self.git("add", "-A"); self.git("commit", "-qm", message, "--allow-empty")
    def there(self): return run.applications(self.home)["example"]
    def at(self, ref="HEAD"): return run.git(self.app, "rev-parse", ref)
    def change(self, id="1", files=(("new.txt", "new\n"),), **more):
        """A change as the builder leaves it: a commit of Nyx's on a branch of its own, and the item that waits for the owner."""
        back = self.at(); self.git("checkout", "-q", "-b", f"nyx/fix-{id}")
        for name, text in files: (self.app / name).parent.mkdir(parents=True, exist_ok=True); (self.app / name).write_text(text)
        self.git("add", "-A"); self.git("-c", "user.name=Nyx", "-c", "user.email=nyx@localhost", "commit", "-q", "--no-verify", "-m", "nyx: fix"); commit = self.at(); self.git("checkout", "-q", self.main)
        self.assertEqual(self.at(), back)
        return self.keep(id, "pull-request", {"title": f"fix: change {id}", "branch": f"nyx/fix-{id}", "commit": commit, "base": back, **more}, run.HELD, job="fix")
    def merge(self, item, who="the-owner", fingerprint=None): return service.merge(self.home, item["id"], fingerprint or item["fingerprint"], who)
    def refused(self, item, words, **how):
        """It is refused with these words, and the main branch, the files and the item are as they were."""
        before, files = self.at(self.main), run.git(self.app, "status", "--porcelain"); result = self.merge(item, **how)
        self.assertEqual(result["result"], run.REFUSED, result); self.assertIn(words, result["reason"])
        self.assertEqual((self.at(self.main), run.git(self.app, "status", "--porcelain"), service.item(self.home, item["id"])["status"]), (before, files, item["status"]))
        self.assertFalse((self.home.data / "work/example/merge").exists())
    def remote(self):
        """The project with a remote, as a clone has it."""
        far = pathlib.Path(self.app).parent / "far.git"; run.git(self.app, "init", "-q", "--bare", "--initial-branch", self.main, str(far)); self.git("remote", "add", "origin", str(far)); self.git("push", "-q", "-u", "origin", self.main); self.git("remote", "set-head", "origin", self.main)
        self.assertTrue(self.there().ref.startswith("origin/")); return far
    def tests_run(self, way="open"):
        path = self.home.config / "host.toml"; text = path.read_text(); path.write_text(re.sub(r'(?m)^tests = .*\n', "", text).replace("[applications.example]", f'[applications.example]\ntests = "{way}"') if "[applications.example]" in text else text + f'\n[applications.example]\ntests = "{way}"\n')
    def hook(self, name, text, folder=".git/hooks"):
        path = self.app / folder / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text("#!/bin/sh\n" + text); path.chmod(0o755)

    def test_a_press_puts_the_change_in_as_one_commit_of_the_owners(self):
        item, before = self.change(), self.at(); found = self.need(item)
        self.assertEqual((found["ask"], self.labels(found)), ("Merge this change?", ["Merge", "Reject"])); self.assertIn("one commit under your name", found["options"][0]["does"]); self.assertNotIn("pushed", found["options"][0]["does"])
        self.assertEqual(self.merge(item)["result"], run.DONE)
        self.assertEqual(run.git(self.app, "log", "-1", "--format=%an|%ae|%cn|%s|%P"), f"someone|someone@example.com|someone|change 1|{before}"); self.assertEqual((self.app / "new.txt").read_text(), "new\n")
        self.assertEqual(run.git(self.app, "branch", "--list", "nyx/*"), ""); self.assertEqual(service.item(self.home, "1")["status"], run.DONE)
        self.assertEqual([line["by"] for line in service.log(self.home, limit=None) if line["stage"] == "merge"], ["the-owner"])
        self.assertEqual(self.merge(item)["result"], run.REFUSED)   # pressed twice: once is all
    def theirs(self, **more):
        """A change made from what a stranger wrote: it waits for a yes before all else."""
        content = self.change(**more)["content"]; self.record(lambda st: (st.add_item("s1", "example", "fix", "pull-request", content, ("U",)), st.set_item("s1", run.WAITING, "a yes"))); return service.item(self.home, "s1")
    def test_one_press_says_yes_to_what_a_stranger_asked_for_and_merges_it(self):
        item = self.theirs(); self.assertEqual(self.labels(self.need(item)), ["Merge", "Reject"]); self.assertEqual(self.merge(item)["result"], run.DONE); self.assertTrue((self.app / "new.txt").exists())
        self.assertEqual([(line["stage"], line["by"]) for line in service.log(self.home, limit=None) if line["stage"] in ("yes", "merge")], [("yes", "the-owner"), ("merge", "the-owner")])
    def test_nobody_else_and_nothing_else_than_was_shown_is_merged_with_a_yes(self):
        item = self.theirs()
        for how in ({"who": "sam"}, {"who": ""}, {"who": "nyx"}, {"fingerprint": "0" * 16}):
            before = self.at(); self.assertEqual(self.merge(item, **how)["result"], run.REFUSED, how); self.assertEqual((self.at(), service.item(self.home, "s1")["status"]), (before, run.WAITING))
        self.assertEqual([line for line in service.log(self.home, limit=None) if line["stage"] == "yes"], [])
    def test_what_cannot_be_merged_now_says_so_and_offers_no_merge(self):
        item = self.theirs(); service.stop(self.home, "the-owner"); self.assertIn("Nyx is stopped", self.merge(item)["reason"]); self.home.stop_file.unlink()
        for after, labels, words in ((guard.Decision(False, "2 of 2 are open", waits="later"), ["Approve", "Reject"], "2 of 2 are open"), (guard.Decision(False, "it changes the rules"), ["Reject"], "it changes the rules")):
            with unittest.mock.patch.object(service, "ruling", return_value=after): found = self.need(item); self.assertEqual(self.labels(found), labels); self.assertIn(words, found["ask"] + found["options"][0]["does"]); self.assertEqual(self.merge(item)["result"], run.REFUSED)
        self.assertEqual(service.item(self.home, "s1")["status"], run.WAITING)
    def test_with_a_remote_it_is_pushed_and_the_folder_follows(self):
        far, item = self.remote(), self.change(); self.assertIn("pushed to the project's remote", self.need(item)["options"][0]["does"])
        self.assertEqual(self.merge(item)["result"], run.DONE); self.assertEqual(run.git(far, "rev-parse", self.main), self.at()); self.assertTrue((self.app / "new.txt").exists())
    def test_what_reached_the_remote_meanwhile_is_kept_and_said(self):
        far, item = self.remote(), self.change(); other = pathlib.Path(self.app).parent / "other"; run.git(self.app, "clone", "-q", str(far), str(other)); (other / "theirs.txt").write_text("x"); run.git(other, "add", "-A"); run.git(other, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "theirs"); run.git(other, "push", "-q", "origin", self.main)
        result = self.merge(item); self.assertEqual(result["result"], run.DONE); self.assertIn("was not tested together", result["reason"])
        for name in ("theirs.txt", "new.txt"): self.assertTrue((self.app / name).exists())
    def test_work_that_is_not_committed_is_never_touched(self):
        self.remote(); item = self.change(files=(("README.md", "theirs\n"),)); (self.app / "README.md").write_text("mine, not committed\n")
        result = self.merge(item); self.assertEqual(result["result"], run.DONE); self.assertIn("your folder is not at it yet", result["reason"]); self.assertEqual((self.app / "README.md").read_text(), "mine, not committed\n")
    def test_without_a_remote_what_is_in_the_way_refuses_it(self):
        item = self.change(files=(("README.md", "theirs\n"),)); (self.app / "README.md").write_text("mine, not committed\n"); self.refused(item, "could not bring")
    def test_only_the_owner_and_only_what_was_shown(self):
        item = self.change(); self.refused(item, "not the owner", who="a-stranger"); self.refused(item, "not the owner", who=""); self.refused(item, "not the one you were shown", fingerprint="0" * 64)
        
        with unittest.mock.patch.object(merging.codehost, "tip", lambda application, branch: self.main): self.refused(item, "not at the commit you were shown")
    def test_nothing_is_merged_while_nyx_is_stopped(self):
        item = self.change(); service.stop(self.home, "the-owner"); self.refused(item, "stopped")
    def test_what_is_no_change_that_waits_for_the_merge_is_refused(self):
        self.refused(self.keep("i1", "item", {"title": "a plan"}, run.WAITING), "only a change"); self.refused(self.keep("p1", "pull-request", {"title": "x"}, run.WAITING, job="fix"), "only a change")
        commit = self.change()["content"]["commit"]; self.refused(self.keep("p2", "pull-request", {"title": "x", "branch": "theirs", "commit": commit}, run.HELD, job="fix"), "does not wait for your merge")
    def test_a_change_that_no_longer_fits_is_refused(self):
        item = self.change(files=(("README.md", "theirs\n"),)); (self.app / "README.md").write_text("mine\n"); self.commit("mine"); self.refused(item, "no longer fits")
    def test_commits_of_the_owners_that_are_not_pushed_are_never_passed_over(self):
        self.remote(); item = self.change(); (self.app / "mine.txt").write_text("x"); self.commit("mine"); self.refused(item, "push them first")
    def test_a_remote_that_refuses_changes_nothing_here(self):
        far, item = self.remote(), self.change(); self.hook("pre-receive", "echo no >&2; exit 1\n", folder=far / "hooks"); self.refused(item, "did not take it")
    def test_the_projects_own_checks_of_a_commit_hold(self):
        self.tests_run(); item = self.change()
        self.hook("pre-commit", 'test "$GIT_AUTHOR_EMAIL" = someone@example.com || exit 1\ngit diff --cached --name-only | grep -q secret.txt && { echo "it holds a secret"; exit 1; }\nexit 0\n'); self.hook("commit-msg", 'grep -q "^change" "$1" || { echo "no such words"; exit 1; }\n')
        self.refused(self.change("2", files=(("secret.txt", "x"),)), "it holds a secret"); service.reject(self.home, "2", "the-owner"); self.refused(self.change("3", title="fix: another"), "no such words"); self.assertEqual(self.merge(item)["result"], run.DONE)
    def test_a_check_that_changes_the_files_refuses_it(self):
        self.tests_run(); item = self.change(); self.hook("pre-commit", "echo more >> new.txt\n"); self.refused(item, "changed its files")
    def test_where_no_button_can_do_it_the_command_stays_and_says_why(self):
        def left(item, words): found = self.need_as(item); self.assertEqual(self.labels(found), ["In a terminal", "Reject"]); self.assertIn(words, found["note"]); self.refused(item, "does not wait for your merge")
        item = self.change(); self.hook("pre-commit", "exit 0\n"); left(item, "does not let its programs run")
        self.tests_run(); self.assertEqual(self.labels(self.need(item)), ["Merge", "Reject"])
        self.hook("pre-push", "exit 0\n"); left(item, "pre-push"); (self.app / ".git/hooks/pre-push").unlink()
        self.git("config", "commit.gpgsign", "true"); left(item, "signed"); self.git("config", "--unset", "commit.gpgsign")
        self.hook("pre-commit", "exit 0\n", folder=".hooks"); self.commit("hooks"); self.git("config", "core.hooksPath", ".hooks"); left(self.change("2", files=((".hooks/pre-commit", "#!/bin/sh\nexit 0 # its own\n"),)), "the project's own git hooks")
    def test_no_job_and_no_schedule_can_come_here(self):
        """A person's merge has three doors, the page's button, `nyx merge` and the session; the chief's has one, `service.by_chief`, called by `decide` alone."""
        self.assertEqual({path.name for path in ROOT.glob("*.py") if "service.by_chief(" in path.read_text()}, {"decide.py"})
        found = {path.name for path in ROOT.glob("*.py") if re.search(r"\bservice\.merge\(|\bmerging\.(carried|brought)\(", path.read_text())}
        self.assertEqual(found, {"ui.py", "nyx.py", "session.py", "service.py"}); self.assertEqual((ROOT / "service.py").read_text().count("merging.carried("), 1)
        for path in ROOT.glob("*.py"):
            if path.name not in ("service.py", "merging.py"): self.assertNotRegex(path.read_text(), r"(?m)^\s*(import merging|from merging)")
    def test_an_address_is_never_told(self):
        failed = type("Found", (), {"stderr": "fatal: unable to access 'https://me:secret" + "@host.example/x.git/': no"}); self.assertNotIn("secret", merging.why(failed)); self.assertIn("unable to access", merging.why(failed))


class OnThePage(Merging):
    def test_the_button_stands_there_and_says_what_came_of_it(self):
        item = self.change(); _, body, _, _ = self.ask("GET", "/?only=example&item=1"); self.assertIn('action="/merge"', body); self.assertIn("Merge: it goes into", body); self.assertNotIn("merge --no-edit", body)
        form = {"id": "1", "fingerprint": item["fingerprint"]}; self.assertEqual(self.ask("POST", "/merge", form)[0], 403); self.assertEqual(service.item(self.home, "1")["status"], run.HELD)   # not without the page's token
        status, _, where, _ = self.ask("POST", "/merge", {**form, "token": self.token()}); self.assertEqual(status, 303); self.assertIn("did=merge", where)
        body = self.ask("GET", where)[1]; self.assertIn("Merged.", body); self.assertTrue((self.app / "new.txt").exists())
    def test_a_refusal_says_that_it_was_not_merged(self):
        item = self.change(files=(("README.md", "theirs\n"),)); (self.app / "README.md").write_text("mine\n"); self.commit("mine")
        body = self.ask("GET", self.ask("POST", "/merge", {"token": self.token(), "id": "1", "fingerprint": item["fingerprint"]})[2])[1]; self.assertIn("It was not merged.", body); self.assertIn("no longer fits", body)
    def test_a_suggested_merge_comes_to_a_yes(self): self.assertEqual(suggest.word_of("pull-request", service.MERGE, ""), "yes")


for _name in [name for name in dir(Merging) if name.startswith("test_")]:
    setattr(OnThePage, _name, None)   # once is enough

if __name__ == "__main__":
    unittest.main()
