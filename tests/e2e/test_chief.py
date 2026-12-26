# SPDX-License-Identifier: AGPL-3.0-only
"""A pull request's way through the chief's review, end to end: Nyx opens it once at a stand-in for GitHub, the chief merges or closes it there, and Nyx reads what became of it."""
import pathlib, re, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import stands, world

SECRETS = '''[secrets]
github = "a token that pushes branches and opens pull requests"
'''
PLANNER = '''[jobs.planner]
enabled = true
purpose = "plan what the owner asks"
reads = ["owner"]
makes = ["item"]
same = ["title"]
mode = "draft"
schedule = "on_new"
'''
PULLS = "/repos/me/shop/pulls"


class Chief(world.World):
    def setUp(self):
        super().setUp(); self.github.bare, self.github.env = self.remote, self.env
        with (self.home / ".gitconfig").open("a") as config: config.write(f'[url "{self.top}/shop"]\ninsteadOf = https://github.com/me/shop\n')   # git's own push to the code host reaches the test's bare repository
    def ready(self, planner=False, reviewers=("chief",)):
        """The application names GitHub as its code host, with a key that is typed once, and a coding agent does the builder's work."""
        settings = self.app / ".nyx/app.toml"; text = settings.read_text().replace('connector = "git"', 'connector = "github"\nsecret = "github"')
        if reviewers: text = text.replace('people = ["me"]\n', 'people = ["me"]\nreviewers = [' + ", ".join(f'"{one}"' for one in reviewers) + ']\n')
        if planner:
            text = text.replace('reads = ["owner"]', 'reads = ["owner", "planner"]') + PLANNER; (self.app / ".nyx/jobs/planner.md").write_text("Plan what is asked.\n")
            (self.app / ".nyx/cases/planner.toml").write_text('[[case]]\ninput = "A new price."\nmakes = 1\n')
        settings.write_text(text + SECRETS); self.merge(); self.begin()
        if planner: self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\nproposals = "open"\n')   # no waiver: the code host itself says that a review is required
        self.assertIn("the sign-in reads and pushes to me/shop", self.nyx("connect", "app", "shop", typed=[self.github.key])); self.github.asked.clear()

    def does(self, key, method, path, body=None):
        """One request to the code host by whoever holds this key, beside those Nyx sends: it is not among what the stand-in was asked."""
        try: return self.github.answer(method, f"/repos/me/shop{path}", {}, {"Authorization": f"Bearer {key}"}, body)
        except stands.Refused as said:
            if said.code != 201: raise
            return said.answer
    def chief(self, does, number, words="Say in the test why the price is 12."):
        """What the chief does with a pull request, with a sign-in of its own: merges it, closes it, or asks for changes. A merge returns the main branch's new commit."""
        if does == "merge": self.does(self.github.chief, "POST", f"/pulls/{number}/reviews", {"event": "APPROVE"}); return self.does(self.github.chief, "PUT", f"/pulls/{number}/merge", {"sha": self.github.tip(self.pull(number)["head"]["ref"])})["sha"]
        if does == "close": return self.does(self.github.chief, "PATCH", f"/pulls/{number}", {"state": "closed"})
        if does == "ask for changes": return self.does(self.github.chief, "POST", f"/pulls/{number}/reviews", {"event": "REQUEST_CHANGES", "body": words})
        raise ValueError(does)
    def pull(self, number): return self.does(self.github.chief, "GET", f"/pulls/{number}")
    def only(self):
        """The one pull request that was opened so far, and the item it was opened for, by the mark Nyx left in it."""
        self.assertEqual(len(self.github.pulls), 1, self.github.pulls); pull = self.github.pulls[0]; return pull, re.search(r"<!-- nyx:(\w+) -->", pull["body"])[1][:8]
    def main(self): return self.github.tip("main")
    def opened(self, times, revised=0):
        """All that Nyx ever sent to the code host beside its questions: this many pull requests opened, and so no merge, no approval and nothing closed."""
        self.assertEqual([(method, path) for method, path, _ in self.github.asked if method != "GET"], [("POST", PULLS)] * times + [("POST", f"{PULLS.removesuffix('pulls')}issues/8/comments")] * revised)   # a revision says once what it changed
    def refused(self, code, words, *asked):
        with self.assertRaises(stands.Refused) as said: self.does(*asked)
        self.assertEqual(said.exception.code, code); self.assertIn(words, str(said.exception.answer))

    def test_an_asked_change_is_opened_once_and_when_the_chief_merges_it_the_item_and_the_record_say_so(self):
        self.ready(); before = self.main(); self.nyx("ask", "shop", "builder", "Make the price 12."); pull, id = self.only()
        for _ in range(3): self.nyx("run", "--once")
        self.assertEqual(self.only(), (pull, id)); self.opened(1); self.assertEqual(self.main(), before)
        (item,) = self.items("pull-request"); self.assertEqual((item["id"][:8], item["ref"], item["content"]["branch"], item["content"]["commit"]), (id, pull["html_url"], pull["head"]["ref"], pull["head"]["sha"])); self.assertIn("review and merge are theirs", item["reason"])
        merged = self.chief("merge", pull["number"]); self.assertEqual(self.main(), merged); self.assertEqual(self.github.git("show", "main:price.txt"), "12")
        for _ in range(2): self.nyx("run", "--once")
        shown = self.nyx("show", id); self.assertIn("pull-request · done", shown); self.assertIn("its change is in the main branch", shown); self.assertEqual(self.items("pull-request"), [])
        self.assertIn("builder: 1 right", self.nyx("report")); self.assertIn("verified", self.nyx("status"))
        self.opened(1); self.assertEqual(self.main(), merged); self.nowhere(self.github.key)

    def test_a_task_that_builds_on_another_is_built_once_that_one_is_merged_and_on_a_main_branch_that_holds_it(self):
        self.ready(planner=True)
        self.grok.says = lambda words: {"proposals": [{"kind": "item", "content": {"title": "Make the price 12."}}, {"kind": "item", "content": {"title": "Add ok.txt beside it.", "after": "Make the price 12."}}]}
        self.nyx("ask", "shop", "planner", "Plan a new price, and what follows from it.")
        for _ in range(3): self.nyx("run", "--once")
        first, _ = self.only(); branch = first["head"]["ref"]; self.assertEqual(self.github.git("show", f"{branch}:price.txt"), "12")
        self.assertEqual(self.git("branch", "--list", "nyx/*", "--format=%(refname:short)"), branch); self.assertEqual(self.github.git("branch", "--list", "nyx/*", "--format=%(refname:short)"), branch)   # nothing was built for the second
        merged = self.chief("merge", first["number"]); self.nyx("run", "--once"); self.assertEqual(len(self.github.pulls), 2, self.github.pulls)
        second = self.github.pulls[1]; branch = second["head"]["ref"]; self.assertNotEqual(branch, first["head"]["ref"]); self.assertEqual(self.github.git("merge-base", merged, branch), merged)
        self.assertEqual((self.github.git("show", f"{branch}:price.txt"), self.github.git("show", f"{branch}:ok.txt")), ("12", "ok")); self.assertEqual(self.github.git("diff", "--name-only", merged, branch), "ok.txt")
        self.opened(2); self.assertEqual(self.main(), merged)

    def test_a_pull_request_the_chief_closes_is_declined_and_nothing_is_opened_again_for_it(self):
        self.ready(); before = self.main(); self.nyx("ask", "shop", "builder", "Make the price 12."); pull, id = self.only(); self.chief("close", pull["number"])
        for _ in range(3): self.nyx("run", "--once")
        shown = self.nyx("show", id); self.assertIn("pull-request · rejected", shown); self.assertIn("closed at the code host without a merge", shown); self.assertEqual(self.items("pull-request"), [])
        self.assertIn("builder: 1 wrong", self.nyx("report")); self.only(); self.opened(1); self.assertEqual(self.pull(pull["number"])["state"], "closed"); self.assertEqual(self.main(), before)

    def test_one_the_owner_rejects_is_closed_by_nyx_with_its_branch_and_main_stays_as_it_was(self):
        self.ready(); before = self.main(); self.nyx("ask", "shop", "builder", "Make the price 12."); pull, id = self.only(); branch = pull["head"]["ref"]; self.nyx("reject", id)
        self.assertEqual([(method, path, body) for method, path, body in self.github.asked if method not in ("GET", "POST")], [("PATCH", f"{PULLS}/{pull['number']}", {"state": "closed"}), ("DELETE", f"/repos/me/shop/git/refs/heads/{branch}", None)])
        self.assertEqual((self.pull(pull["number"])["state"], self.github.tip(branch), self.main()), ("closed", "", before)); self.assertIn("pull-request · rejected", self.nyx("show", id))
        self.nyx("run", "--once"); self.only(); self.assertEqual(self.items("pull-request"), [])

    def test_when_the_answer_to_opening_is_lost_the_pull_request_is_found_by_its_branch_and_no_second_one_is_opened(self):
        self.ready(); self.github.lose = True; self.nyx("ask", "shop", "builder", "Make the price 12."); pull, id = self.only()
        shown = self.nyx("show", id); self.assertIn("pull-request · unknown", shown); self.assertIn("it can't be told whether it was opened", shown); self.assertNotIn(pull["html_url"], shown)
        self.nyx("run", "--once"); (item,) = self.items("pull-request"); self.assertEqual((item["id"][:8], item["status"], item["ref"]), (id, "held", pull["html_url"]))
        self.nyx("run", "--once"); self.only(); self.opened(1)

    def test_a_strangers_review_does_nothing(self):
        self.ready(reviewers=()); self.nyx("ask", "shop", "builder", "Make the price 12."); pull, id = self.only(); number, head = pull["number"], pull["head"]["sha"]
        self.chief("ask for changes", number); self.does(self.github.chief, "POST", f"/issues/{number}/comments", {"body": "Make the price 13."})
        for _ in range(2): self.nyx("run", "--once")
        self.assertEqual(self.pull(number)["head"]["sha"], head); self.opened(1)
        self.assertIn("review and merge are theirs", self.nyx("show", id)); self.assertNotIn("changes asked", self.nyx("report"))

    def test_changes_a_named_reviewer_asks_for_are_noted_once(self):
        self.ready(); self.nyx("ask", "shop", "builder", "Make the price 12."); pull, _ = self.only(); self.chief("ask for changes", pull["number"])
        for _ in range(2): self.nyx("run", "--once")
        self.assertIn("1 act changes asked", self.nyx("report"))

    def revises(self):
        """The coding agent also does what a reviewer asks for: a line more in a file of its own, each time."""
        text = world.AGENT.replace('if "ok.txt" in task:', 'if "asked for changes" in task:\n    with open("asked.txt", "a") as asked: asked.write("asked\\n")\nelif "ok.txt" in task:', 1); self.assertNotEqual(text, world.AGENT)
        (self.home / ".local/bin/claude").write_text(text)

    def test_changes_the_chief_asks_for_are_one_further_commit_on_the_same_pull_request(self):
        self.ready(); self.revises(); self.nyx("ask", "shop", "builder", "Make the price 12."); pull, id = self.only(); number, branch, first = pull["number"], pull["head"]["ref"], pull["head"]["sha"]
        self.chief("ask for changes", number); self.nyx("run", "--once"); head = self.pull(number)["head"]["sha"]
        self.assertNotEqual(head, first); self.assertEqual(self.github.git("rev-parse", f"{head}~1"), first); self.assertEqual(self.github.git("show", f"{branch}:asked.txt"), "asked"); self.only(); self.opened(1, 1); self.assertIn("1 of 2", self.nyx("show", id))
        self.chief("merge", number); self.nyx("run", "--once"); self.assertIn("builder: 1 right", self.nyx("report")); self.opened(1, 1)

    def test_what_was_asked_and_what_is_left_is_said_wherever_the_item_is_shown(self):
        words = "Say in the test why the price is 12."
        self.ready(); self.revises(); self.nyx("ask", "shop", "builder", "Make the price 12."); pull, id = self.only(); self.chief("ask for changes", pull["number"], words); self.nyx("run", "--once")
        shown = self.nyx("show", id); self.assertIn(words, shown); self.assertIn("Revisions made: 1; left: 1.", shown); self.assertIn(words, self.nyx("inbox"))
        (item,) = self.items("pull-request"); _, ask = self.page(); status, text = ask("GET", f"/?item={item['id']}"); self.assertEqual(status, 200); self.assertIn("Changes asked for", text); self.assertIn(words, text)
        report = self.nyx("report"); self.assertIn("1 revision(s) made, 1 left", report); self.assertNotIn(words, report)

    def test_a_third_request_for_changes_is_handed_back(self):
        self.ready(); self.revises(); self.nyx("ask", "shop", "builder", "Make the price 12."); pull, id = self.only(); number, heads = pull["number"], [pull["head"]["sha"]]
        for _ in range(3): self.chief("ask for changes", number); self.nyx("run", "--once"); heads.append(self.pull(number)["head"]["sha"])
        self.assertEqual((len(set(heads)), heads[2]), (3, heads[3])); self.assertEqual(self.github.git("rev-list", "--count", f"{heads[0]}..{heads[3]}"), "2")
        for said in (self.nyx("show", id), self.nyx("inbox")): self.assertIn("hands", said); self.assertIn("after 2 revisions", said)
        self.only(); self.opened(1, 2)

    def test_a_branch_the_chief_pushed_to_is_theirs(self):
        self.ready(); self.revises(); self.nyx("ask", "shop", "builder", "Make the price 12."); pull, id = self.only(); number, branch, first = pull["number"], pull["head"]["ref"], pull["head"]["sha"]
        own = self.github.git("commit-tree", f"{first}^{{tree}}", "-p", first, "-m", "the chief's own"); self.github.git("update-ref", f"refs/heads/{branch}", own, first); self.chief("ask for changes", number)
        for _ in range(2): self.nyx("run", "--once")
        self.assertEqual(self.pull(number)["head"]["sha"], own); self.assertIn("a commit Nyx did not make", self.nyx("show", id)); self.opened(1)

    def test_where_the_review_rule_is_waived_a_request_for_changes_moves_nothing(self):
        self.ready(); self.revises(); host = self.config / "host.toml"; host.write_text(host.read_text().replace('proposals = "open"\n', 'proposals = "open"\nreview_rule = "waived"\n')); self.assertEqual(self.settings()["applications"]["shop"]["review_rule"], "waived")
        self.nyx("ask", "shop", "builder", "Make the price 12."); pull, id = self.only(); number, head = pull["number"], pull["head"]["sha"]; self.chief("ask for changes", number)
        for _ in range(2): self.nyx("run", "--once")
        self.assertEqual(self.pull(number)["head"]["sha"], head); self.assertIn("review and merge are theirs", self.nyx("show", id)); self.opened(1)

    def test_the_stand_in_refuses_what_github_refuses(self):
        self.ready(); before = self.main(); self.nyx("ask", "shop", "builder", "Make the price 12."); pull, _ = self.only(); number, branch, nyx, chief = pull["number"], pull["head"]["ref"], self.github.key, self.github.chief
        self.refused(401, "Bad credentials", "a-wrong-key", "GET", ""); self.refused(404, "Not Found", chief, "GET", "/pulls/999")
        self.refused(422, "already exists", nyx, "POST", "/pulls", {"title": "again", "head": branch, "base": "main"}); self.refused(422, "'field': 'head'", nyx, "POST", "/pulls", {"title": "none", "head": "nyx/none", "base": "main"})
        self.refused(422, "Can not approve your own", nyx, "POST", f"/pulls/{number}/reviews", {"event": "APPROVE"}); merge = ("PUT", f"/pulls/{number}/merge", {})
        self.refused(405, "approving review is required", chief, *merge); self.chief("ask for changes", number); self.refused(405, "Changes were requested", chief, *merge); self.assertEqual(self.main(), before)
        self.does(chief, "POST", f"/issues/{number}/comments", {"body": "Looked at."}); self.assertEqual([(one["user"]["login"], one["body"]) for one in self.does(nyx, "GET", f"/issues/{number}/comments")], [("chief", "Looked at.")])
        self.chief("merge", number); self.refused(405, "not mergeable", chief, *merge); self.refused(422, "'field': 'state'", chief, "PATCH", f"/pulls/{number}", {"state": "open"})


if __name__ == "__main__":
    unittest.main()
