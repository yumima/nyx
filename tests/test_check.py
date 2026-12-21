# SPDX-License-Identifier: AGPL-3.0-only
import pathlib, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import nyx

ROOT = pathlib.Path(__file__).resolve().parents[1]

TEMPLATE = (ROOT / "examples/template/.nyx/app.toml").read_text(encoding="utf-8")


class Check(unittest.TestCase):
    def found(self, text):
        with tempfile.TemporaryDirectory() as d:
            folder = pathlib.Path(d) / ".nyx"; folder.mkdir()
            (folder / "app.toml").write_text(text, encoding="utf-8")
            return nyx.problems(folder.parent, need_checkout=False)

    def change(self, old, new):
        self.assertEqual(TEMPLATE.count(old), 1)
        return " ".join(self.found(TEMPLATE.replace(old, new)))

    def test_the_template_is_valid(self): self.assertEqual(self.found(TEMPLATE), [])
    def test_a_misspelt_guard_is_refused(self): self.assertIn("unknown setting: review.owner_path", self.change("owner_paths =", "owner_path ="))
    def test_an_app_cannot_add_its_own_limits(self): self.assertIn("unknown setting: review.may_merge", self.change("max_files = 5", "max_files = 5\nmay_merge = true"))
    def test_an_empty_guard_is_refused(self): self.assertIn("can't be empty", self.change('refused_paths = [".github/**"]', "refused_paths = []"))
    def job(self, reads, writes, mode, visibility="private"):
        text = TEMPLATE.replace('visibility = "private"', f'visibility = "{visibility}"')
        text = text[:text.index("[jobs.tests]")]
        return " ".join(self.found(text + f'[jobs.x]\nenabled = true\npurpose = "x"\nreads = {reads}\nwrites = {writes}\nmode = "{mode}"\n'))

    def test_all_three_risks_need_a_person(self): self.assertIn("a person must approve", self.job('["feedback"]', '["reply"]', "auto"))
    def test_all_three_risks_with_a_yes_are_allowed(self): self.assertEqual(self.job('["feedback"]', '["reply"]', "approve"), "")
    def test_an_issue_is_still_strangers_text(self): self.assertIn("a person must approve", self.job('["queue", "code"]', '["pull-request"]', "auto"))
    def test_two_risks_may_run_alone(self): self.assertEqual(self.job('["queue", "code"]', '["pull-request"]', "auto", "public"), "")
    def test_no_job_can_merge_or_release(self):
        for power in ("merge", "release"): self.assertIn("can't write", self.job('["code"]', f'["{power}"]', "approve"))
    def test_shadowing_changes_nothing(self): self.assertIn("mode is shadow", self.job('["social"]', '["reply"]', "shadow"))
    def test_a_key_in_the_folder_is_refused(self): self.assertIn("contains a key", " ".join(self.found(TEMPLATE + "\n# AKIA" + "A" * 16)))
    def test_broken_toml_is_reported(self): self.assertIn("can't be read", " ".join(self.found("name = ")))


if __name__ == "__main__":
    unittest.main()
