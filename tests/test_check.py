# SPDX-License-Identifier: AGPL-3.0-only
"""The plug-in check: what an application may declare, and what it can't."""
import pathlib, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import nyx

ROOT = pathlib.Path(__file__).resolve().parents[1]
TEMPLATE = (ROOT / "examples/template/.nyx/app.toml").read_text(encoding="utf-8")
SOCIAL = '[outputs.social]\nconnector = "./connectors/social.py"\nlocation = "the account"\n'


def job(reads='["code"]', makes='["item"]', mode="shadow", schedule="nightly"):
    return f'[jobs.x]\nenabled = true\npurpose = "x"\nreads = {reads}\nmakes = {makes}\nmode = "{mode}"\nschedule = "{schedule}"\n'


class Check(unittest.TestCase):
    def found(self, text, files=("social.py",)):
        with tempfile.TemporaryDirectory() as d:
            folder = pathlib.Path(d) / ".nyx"; (folder / "connectors").mkdir(parents=True)
            (folder / "app.toml").write_text(text, encoding="utf-8")
            for name in files: (folder / "connectors" / name).write_text("# a connector\n")
            return " ".join(nyx.problems(folder.parent, need_checkout=False))

    def change(self, old, new):
        self.assertEqual(TEMPLATE.count(old), 1, old)
        return self.found(TEMPLATE.replace(old, new))

    def test_the_template_is_valid(self): self.assertEqual(self.found(TEMPLATE), "")
    def test_a_misspelt_guard_is_refused(self): self.assertIn("unknown setting: paths.to_authorty", self.change("to_authority =", "to_authorty ="))
    def test_an_app_cannot_add_its_own_powers(self): self.assertIn("unknown setting: paths.may_merge", self.change("refused = []", "refused = []\nmay_merge = true"))
    def test_an_unknown_section_is_refused(self): self.assertIn("unknown setting: release", self.found(TEMPLATE + '\n[release]\ncommand = "make release"\n'))
    def test_the_authority_needs_a_person(self): self.assertIn("at least one person", self.change('people = ["owner-account"]', "people = []"))
    def test_a_key_in_the_folder_is_refused(self): self.assertIn("contains a key", self.found(TEMPLATE + "\n# AKIA" + "A" * 16))
    def test_broken_toml_is_reported(self): self.assertIn("can't be read", self.found("name = "))
    def test_what_may_leave_is_yes_or_no(self): self.assertIn("data.code_may_leave must be a bool", self.found(TEMPLATE + '\n[data]\ncode_may_leave = "yes"\n'))

    def test_any_job_the_business_needs_is_allowed(self):
        self.assertEqual(self.found(TEMPLATE + SOCIAL + job('["code", "feedback"]', '["draft", "social"]', "approve", "weekly")), "")
    def test_a_job_reads_only_what_is_declared(self): self.assertIn("neither code nor a [sources.billing]", self.found(TEMPLATE + job(reads='["billing"]')))
    def test_a_job_makes_only_what_is_declared(self): self.assertIn("nor an [outputs.tweet]", self.found(TEMPLATE + job(makes='["tweet"]')))
    def test_a_job_must_make_something(self): self.assertIn("makes nothing", self.found(TEMPLATE + job(makes="[]")))
    def test_no_job_can_merge_approve_or_release(self):
        for power in nyx.NEVER:
            self.assertIn(f"nor an [outputs.{power}]", self.found(TEMPLATE + job(makes=f'["{power}"]')))
            self.assertIn(f"no job may {power}", self.found(TEMPLATE + SOCIAL.replace("outputs.social", f"outputs.{power}")))
    def test_an_output_cannot_take_one_of_nyxs_names(self):
        self.assertIn("this name is Nyx's own", self.found(TEMPLATE + SOCIAL.replace("outputs.social", "outputs.pull-request")))
    def test_there_is_no_mode_that_acts_alone(self): self.assertIn("mode must be one of", self.found(TEMPLATE + SOCIAL + job(makes='["social"]', mode="auto")))
    def test_a_job_that_only_proposes_stops_at_draft(self): self.assertIn("draft is as far as it goes", self.found(TEMPLATE + job(makes='["pull-request"]', mode="approve")))
    def test_an_unknown_schedule_is_refused(self): self.assertIn("schedule must be one of", self.found(TEMPLATE + job(schedule="always")))

    def test_an_unknown_connector_is_refused(self): self.assertIn("Nyx has no connector 'zendesk'", self.change('connector = "github-issues"', 'connector = "zendesk"'))
    def test_an_apps_own_connector_must_be_in_its_folder(self):
        self.assertIn("not a file in .nyx/connectors", self.found(TEMPLATE + SOCIAL, files=()))
        self.assertIn("not a file in .nyx/connectors", self.found(TEMPLATE + SOCIAL.replace("./connectors/social.py", "./connectors/../app.toml")))
    def test_a_secret_must_be_named(self):
        self.assertIn("'social_post' is not named in [secrets]", self.found(TEMPLATE + SOCIAL + 'secret = "social_post"\n'))
        named = TEMPLATE.replace("[secrets]", '[secrets]\nsocial_post = "may post to the account"', 1)
        self.assertEqual(self.found(named + SOCIAL + 'secret = "social_post"\n'), "")


class Risks(unittest.TestCase):
    def risks(self, reads, visibility="private", **source):
        config = {"visibility": visibility, "sources": {"feedback": {"connector": "github-issues", **source}, "crm": {"connector": "./connectors/crm.py", "personal_data": False}}}
        return nyx.risks({"reads": reads}, config)

    def test_private_code_is_private(self): self.assertEqual(self.risks(["code"]), {"P"})
    def test_public_code_brings_nothing(self): self.assertEqual(self.risks(["code"], "public"), set())
    def test_feedback_is_strangers_text_and_private_unless_said_otherwise(self):
        self.assertEqual(self.risks(["feedback"]), {"U", "P"})
        self.assertEqual(self.risks(["feedback"], personal_data=False), {"U"})
    def test_an_apps_own_connector_counts_as_both(self): self.assertEqual(self.risks(["crm"]), {"U", "P"})
    def test_anything_unknown_counts_as_both(self):
        self.assertEqual(self.risks(["nowhere"], "public"), {"U", "P"})
        self.assertEqual(nyx.risks({"reads": "code"}, {}), {"U", "P"})


if __name__ == "__main__":
    unittest.main()
