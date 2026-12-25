# SPDX-License-Identifier: AGPL-3.0-only
"""A task may name the files it means to change: what goes beyond them is handed back once, and what stays is said first."""
import contextlib, io, os, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, nyx, run, service
import test_flow

SAID = "I only did what was asked"


class Planned(test_flow.Fixture):
    settings, happened, asking, state_items = (vars(test_flow.Flow)[name] for name in ("settings", "happened", "asking", "state_items"))
    def setUp(self):
        test_flow.Flow.setUp(self)
        self.briefs, self.given = [], []
    def build(self, content, *tries):
        """The pull request made for one item with this content, or None: the coder's nth call writes the files of tries[n], and removes one whose text is empty."""
        self.asking(); self.settings('"test -f fixed.txt", ', ""); self.settings('reads = ["owner"]\nmakes = ["pull-request"]', 'reads = ["owner", "plan"]\nmakes = ["pull-request"]')
        self.assertEqual(service.ask(self.home, "example", "plan", "plan it", "the-owner")["result"], "asked")
        def plans(app, job, brief, inputs): return [{"kind": "item", "content": content}] if job == "plan" else []
        def builds(app, job, brief, inputs, folder):
            files = tries[len(self.briefs)] if len(self.briefs) < len(tries) else {}
            self.briefs.append(brief); self.given.append(inputs)
            if isinstance(files, Exception): raise files
            for name, text in files.items():
                path = pathlib.Path(folder) / name
                if text: path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text)
                else: path.unlink()
            return SAID
        for _ in range(2): self.happened({"plain": plans, "coder": builds})   # the planner's cycle, then the builder's
        return next((one for one in self.state_items() if one["kind"] == "pull-request"), None)

    def test_what_goes_beyond_the_named_files_is_handed_back_once_and_what_stays_is_said_first(self):
        made = self.build({"title": "a change", "files": ["a.txt", "src/*"]}, {"a.txt": "x\n", "src/b.txt": "x\n", "c.txt": "x\n", "tests/test_a.txt": "x\n"}, {})
        self.assertEqual(len(self.briefs), 2)
        self.assertIn("it changed files its task doesn't name: \"c.txt\".", self.briefs[1]); self.assertIn("Take back", self.briefs[1])
        self.assertEqual(len(self.given[1]), 1)   # its tests passed, so nothing of what they said is handed back
        self.assertTrue(made["content"]["summary"].startswith("Changed beyond the files its task names: \"c.txt\".\n\nI only did"), made["content"]["summary"])
        self.assertIn("c.txt", made["content"]["paths"])
    def test_a_second_try_that_takes_it_back_leaves_nothing_to_say(self):
        made = self.build({"title": "a change", "files": ["a.txt"]}, {"a.txt": "x\n", "c.txt": "x\n"}, {"c.txt": ""})
        self.assertEqual(len(self.briefs), 2)
        self.assertEqual((made["content"]["paths"], made["content"]["summary"]), (["a.txt"], SAID))
    def test_a_second_try_that_does_worse_does_not_cost_the_first(self):
        for worse, why in (({"tests.txt": "", "a.txt": "worse\n"}, "it breaks tests"), (engines.Failed("timed out"), "did not finish: timed out"), ({"a.txt": "", "c.txt": ""}, "took the whole change back")):
            with self.subTest(why=why):
                (self.app / "tests.txt").write_text("fine\n"); self.commit("what the tests need")
                self.settings('"test -f fixed.txt"', '"test -f tests.txt"')
                made = self.build({"title": "a change", "files": ["a.txt"]}, {"a.txt": "x\n", "c.txt": "x\n"}, worse)
                self.assertEqual(len(self.briefs), 2); self.assertIsNotNone(made)
                self.assertEqual(made["content"]["paths"], ["a.txt", "c.txt"])
                self.assertIn("+x", service.change(self.home, made)); self.assertNotIn("worse", service.change(self.home, made))
                self.assertTrue(made["content"]["summary"].startswith("Changed beyond the files its task names: \"c.txt\"."))
                (line,) = [line for line in service.log(self.home, limit=None) if line.get("result") == "kept the first try"]
                self.assertIn(why, line["reason"])
            self.tearDown(); self.setUp()
    def test_an_item_that_comes_after_one_refused_for_its_files_is_refused_too(self):
        self.asking(); self.settings('reads = ["owner"]\nmakes = ["pull-request"]', 'reads = ["owner", "plan"]\nmakes = ["pull-request"]')
        service.ask(self.home, "example", "plan", "plan it", "the-owner")
        items = [{"kind": "item", "content": {"title": "A", "files": "a.txt"}}, {"kind": "item", "content": {"title": "B", "after": "A"}}, {"kind": "item", "content": {"title": "C"}}]
        self.happened({"plain": lambda app, job, brief, inputs: items if job == "plan" else [], "coder": lambda *a: SAID})
        self.assertEqual([one["content"]["title"] for one in self.state_items() if one["job"] == "plan"], ["C"])
        self.assertEqual(sorted(line["reason"] for line in service.log(self.home, limit=None) if line.get("job") == "plan" and line.get("result") == "refused"), sorted([run.NO_FILES, run.UNORDERED]))
    def test_a_bracket_in_a_folders_name_is_a_letter_of_it(self):
        self.assertEqual(run.strayed(["app/[id]/page.js", "app/i/page.js"], [], ["app/[id]/*"]), ["app/i/page.js"])
    def test_an_item_without_files_is_compared_with_nothing(self):
        made = self.build({"title": "a change"}, {"c.txt": "x\n"})
        self.assertEqual((len(self.briefs), made["content"]["summary"]), (1, SAID))
        self.assertEqual(run.strayed(["app/[id]/a.txt", "tests/test_old.py", "tests/test_new.py", "b"], ["tests/test_new.py", "b"], ["app/[id]/a.txt"]), ["tests/test_old.py", "b"])   # a test that was there is not an added one
    def test_files_that_are_no_list_of_plain_paths_are_refused_where_the_item_is_made(self):
        for wrong in ("a.txt", [], None, [1], [""], ["/etc/passwd"], ["../a"], ["a/../b"], ["./a"], ["a/"], ["a\\b"], ["a\nb"], [" a"], ["."], {"a": 1}):
            self.assertIs(run.plain_files(wrong), False, wrong)
        for right in (["a.txt"], ["src/**", "docs/*.md", "app/[id]/page.js"]):
            self.assertIs(run.plain_files(right), True, right)
        self.assertIsNone(self.build({"title": "a change", "files": "a.txt"}, {"a.txt": "x\n"}))
        self.assertEqual(self.briefs, []); self.assertEqual([one for one in self.state_items() if one["job"] == "plan"], [])
        (line,) = [line for line in service.log(self.home, limit=None) if line.get("job") == "plan" and line.get("result") == "refused"]
        self.assertEqual(line["reason"], run.NO_FILES)
    def test_an_edit_is_held_to_the_same_rule(self):
        (self.home.config / "host.toml").write_text(test_flow.HOST + 'plans = "ask"\n')
        self.assertIsNone(self.build({"title": "a change", "files": ["a.txt"]}))
        (item,) = [one for one in self.state_items() if one["job"] == "plan"]
        self.assertEqual(service.edit(self.home, item["id"], {"title": "a change", "files": "b.txt"}, "the-owner"), {"result": "refused", "reason": run.NO_FILES})
        self.assertEqual(service.edit(self.home, item["id"], {"title": "a change", "files": ["b.txt"]}, "the-owner")["result"], "waiting")
        for typed, files in (('["a.txt", "docs/*"]', ["a.txt", "docs/*"]), ("a.txt", ["a.txt", "docs/*"]), ('"a.txt"', ["a.txt", "docs/*"])):   # as the owner types it
            with unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), unittest.mock.patch("getpass.getuser", return_value="the-owner"), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
                nyx.main(["edit", item["id"], "files", typed])
            self.assertEqual(service.item(self.home, item["id"])["content"]["files"], files, out.getvalue())


if __name__ == "__main__":
    unittest.main()
