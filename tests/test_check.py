# SPDX-License-Identifier: AGPL-3.0-only
"""The plug-in check: what an application may declare, and what it can't."""
import pathlib, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import nyx

ROOT = pathlib.Path(__file__).resolve().parents[1]
TEMPLATE = (ROOT / "examples/template/.nyx/app.toml").read_text(encoding="utf-8")
SOCIAL = '[outputs.social]\nconnector = "./connectors/social.py"\nlocation = "the account"\nmax_a_day = 3\n'


def job(reads='["code"]', makes='["item"]', mode="shadow", schedule="nightly"):
    return f'[jobs.x]\nenabled = true\npurpose = "x"\nreads = {reads}\nmakes = {makes}\nmode = "{mode}"\nschedule = "{schedule}"\n'


class Check(unittest.TestCase):
    def test_the_applications_are_listed_where_the_owner_keeps_the_settings(self):
        import os, unittest.mock
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": d}):
            self.assertEqual(nyx.app_paths(), [])
            (pathlib.Path(d) / "apps").write_text("# a note\n/somewhere/an-app\n\n")
            self.assertEqual(nyx.app_paths(), [pathlib.Path("/somewhere/an-app")])   # and not the list of another place
    def found(self, text, files=("social.py",), jobs=("tests", "feedback", "marketing", "x"), cases=("x",)):
        with tempfile.TemporaryDirectory() as d:
            folder = pathlib.Path(d) / ".nyx"
            for sub in ("connectors", "jobs", "cases", "notes"): (folder / sub).mkdir(parents=True)
            (folder / "notes" / "charges.md").write_text("what is known\n")
            (folder / "app.toml").write_text(text, encoding="utf-8")
            for name in files: (folder / "connectors" / name).write_text("# a connector\n")
            for name in jobs: (folder / "jobs" / f"{name}.md").write_text("what to do\n")
            for name in cases: (folder / "cases" / f"{name}.toml").write_text("")
            return " ".join(nyx.problems(folder.parent, need_checkout=False))

    def change(self, old, new):
        self.assertEqual(TEMPLATE.count(old), 1, old)
        return self.found(TEMPLATE.replace(old, new))

    def test_the_template_is_valid(self): self.assertEqual(self.found(TEMPLATE), "")
    def test_a_job_may_carry_a_label_of_one_plain_word(self):
        labelled = lambda value: self.found(TEMPLATE + job().replace("enabled = true", f"enabled = true\nlabel = {value}"))
        self.assertEqual(labelled('"engineering"'), ""); self.assertEqual(labelled('"ops-2"'), "")
        for wrong in ('"Engineering"', '"two words"', '""', '"a/b"', '"-a"', '"' + "a" * 33 + '"'):
            self.assertIn("jobs.x: label must be one plain word", labelled(wrong))
        self.assertIn("jobs.x.label must be a str", labelled("3"))
    def test_a_misspelt_guard_is_refused(self): self.assertIn("unknown setting: paths.to_authorty", self.change("to_authority =", "to_authorty ="))
    def test_an_app_cannot_add_its_own_powers(self): self.assertIn("unknown setting: paths.may_merge", self.change("refused = []", "refused = []\nmay_merge = true"))
    def test_an_unknown_section_is_refused(self): self.assertIn("unknown setting: release", self.found(TEMPLATE + '\n[release]\ncommand = "make release"\n'))
    def test_the_authority_needs_a_person(self): self.assertIn("at least one person", self.change('people = ["owner-account"]', "people = []"))
    def test_a_key_in_the_folder_is_refused(self): self.assertIn("contains a key", self.found(TEMPLATE + "\n# AKIA" + "A" * 16))
    def test_a_server_that_speaks_mcp_is_a_source_with_one_tool_to_call(self):
        mcp = '[sources.errors]\nconnector = "mcp"\nlocation = "https://errors.example.com/mcp"\n'
        self.assertEqual(self.found(TEMPLATE + mcp + 'tool = "list_errors"\narguments = { project = "example", limit = 5 }\n' + job(reads='["errors"]')), "")
        self.assertIn("needs a tool to call", self.found(TEMPLATE + mcp))
        self.assertIn("go with connector mcp", self.change('location = "https://api.github.com/repos/owner/name"', 'location = "https://api.github.com/repos/owner/name"\ntool = "delete_everything"'))
        self.assertIn("arguments must be plain values", self.found(TEMPLATE + mcp + 'tool = "list_errors"\narguments = { since = 2030-01-01 }\n'))
        self.assertIn("must be an address that begins with https://", self.found(TEMPLATE + mcp.replace("https://", "http://") + 'tool = "list_errors"\n'))
        self.assertIn("code_host.summary must be a bool", self.found(TEMPLATE + '[code_host]\nconnector = "github"\nsummary = "daily"\n'))
        self.assertIn("no other setting applies", self.found(TEMPLATE + '[code_host]\nconnector = "git"\nsummary = true\n'))   # a plain remote has no issues
    def test_a_server_that_speaks_mcp_is_an_output_with_one_tool_to_call(self):
        output = '[outputs.ticket]\nconnector = "mcp"\nlocation = "https://tickets.example.com/mcp"\nmax_a_day = 2\n'
        self.assertEqual(self.found(TEMPLATE + output + 'tool = "open_ticket"\narguments = { project = "example" }\n'), "")
        self.assertIn("outputs.ticket: tool, and arguments with it, go with connector mcp", self.found(TEMPLATE + output))
        self.assertIn("go with connector mcp", self.found(TEMPLATE + SOCIAL + 'tool = "open_ticket"\n'))
        self.assertIn("outputs.ticket.arguments must be plain values", self.found(TEMPLATE + output + 'tool = "open_ticket"\narguments = { since = 2030-01-01 }\n'))
        self.assertIn("puts no line under them", self.found(TEMPLATE + output + 'tool = "open_ticket"\ndisclosure = "Drafted with AI."\n'))
        self.assertIn("must be an address that begins with https://", self.found(TEMPLATE + output.replace("https://", "http://") + 'tool = "open_ticket"\n'))
    def test_a_list_holds_text_only(self):
        self.assertIn("jobs.x.reads must be a list of text", self.found(TEMPLATE + job(reads='[["code"]]')))
        self.assertIn("paths.refused must be a list of text", self.change("refused = []", "refused = [5]"))
    def test_a_guarded_path_stays_inside_the_repository(self):
        for pattern in ("/etc/*", "../other/**"):
            self.assertIn("must be a path inside the repository", self.change('to_authority = []', f'to_authority = ["{pattern}"]'))
    def test_an_application_can_only_lower_a_limit(self):
        self.assertEqual(self.found(TEMPLATE + "\n[limits]\nopen_pull_requests = 1\n"), "")
        self.assertIn("never raise it", self.found(TEMPLATE + "\n[limits]\nopen_pull_requests = 9\n"))
        self.assertIn("unknown setting: limits.merges", self.found(TEMPLATE + "\n[limits]\nmerges = 1\n"))
        self.assertFalse(self.found(TEMPLATE + "\n[limits]\ncoding_tasks_a_day = 40\n"))               # the application's own bound on work on this computer: any number
        self.assertIn("limits.coding_tasks_a_day must be 0 or more", self.found(TEMPLATE + "\n[limits]\ncoding_tasks_a_day = -1\n"))
        self.assertIn("never raise it", self.found(TEMPLATE + "\n[limits]\nopen_pull_requests = 9\n"))
    def test_two_approvals_need_two_people(self):
        self.assertIn("fewer than two people", self.found(TEMPLATE + SOCIAL + "approvals = 2\n"))
        self.assertIn("approvals must be 1 or 2", self.found(TEMPLATE + SOCIAL + "approvals = 3\n"))
        two = TEMPLATE.replace('people = ["owner-account"]', 'people = ["owner-account", "partner-account"]')
        self.assertEqual(self.found(two + SOCIAL + 'approvals = 2\ndisclosure = "Drafted with AI, approved by a person."\n'), "")
    def test_an_application_may_have_several_repositories(self):
        self.assertEqual(self.change('repo = "owner/name"', 'repo = "owner/name"\nrepos = ["owner/mobile"]'), "")
    def test_a_job_may_run_every_five_minutes(self): self.assertEqual(self.found(TEMPLATE + job(schedule="every_5_minutes")), "")
    def test_broken_toml_is_reported(self): self.assertIn("can't be read", self.found("name = "))
    def test_what_may_leave_is_yes_or_no(self): self.assertIn("data.code_may_leave must be a bool", self.found(TEMPLATE + '\n[data]\ncode_may_leave = "yes"\n'))

    def test_any_job_the_business_needs_is_allowed(self):
        self.assertEqual(self.found(TEMPLATE + SOCIAL + job('["code", "feedback"]', '["draft", "social"]', "approve", "weekly")), "")
    def test_a_job_reads_only_what_is_declared(self): self.assertIn("another job nor a [sources.billing]", self.found(TEMPLATE + job(reads='["billing"]')))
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
    def test_a_job_needs_its_instructions(self): self.assertIn(".nyx/jobs/feedback.md, are missing", self.found(TEMPLATE, jobs=("tests",)))
    def test_a_job_without_cases_stays_in_shadow(self):
        self.assertIn("so it can't leave shadow", self.found(TEMPLATE + job(mode="draft"), cases=()))
        self.assertEqual(self.found(TEMPLATE + job(mode="shadow"), cases=()), "")
    def test_a_job_may_wait_for_something_new(self): self.assertEqual(self.found(TEMPLATE.replace('# feedback_read = "a key that can only read the feedback"', 'feedback_read = "reads the issues"').replace('location = "https://api.github.com/repos/owner/name"', 'location = "https://api.github.com/repos/owner/name"\nsecret = "feedback_read"') + job(reads='["feedback"]', schedule="on_new")), "")
    def test_a_source_whose_network_counts_how_often_it_is_asked_is_read_hourly_at_most(self):
        for schedule in ("on_new", "every_5_minutes"):
            self.assertIn("jobs.x: feedback is read hourly at most, or with a key", self.found(TEMPLATE + job(reads='["feedback"]', schedule=schedule)))
        self.assertEqual(self.found(TEMPLATE + job(reads='["feedback"]', schedule="hourly")), "")
        sky = TEMPLATE.replace('# feedback_read = "a key that can only read the feedback"', 'feedback_read = "reads the issues"').replace('location = "https://api.github.com/repos/owner/name"', 'location = "https://api.github.com/repos/owner/name"\nsecret = "feedback_read"').replace('connector = "github-issues"\nlocation = "https://api.github.com/repos/owner/name"', 'connector = "bluesky"\nlocation = "https://bsky.social/@name.example.com"')
        self.assertIn("jobs.x: feedback is read hourly at most: its network", self.found(sky + job(reads='["feedback"]', schedule="on_new")))   # a key changes nothing there: each look signs in
        self.assertEqual(self.found(sky + job(reads='["feedback"]', schedule="hourly")), "")
    def test_an_output_has_a_daily_limit_no_higher_than_nyxs(self):
        self.assertIn("outputs.social.max_a_day must be a int", self.found(TEMPLATE + SOCIAL.replace("max_a_day = 3\n", "")))
        for most in (0, nyx.EFFECTS_A_DAY + 1):
            self.assertIn("max_a_day must be from 1 to", self.found(TEMPLATE + SOCIAL.replace("max_a_day = 3", f"max_a_day = {most}")))
    def test_an_unknown_schedule_is_refused(self): self.assertIn("schedule must be one of", self.found(TEMPLATE + job(schedule="always")))

    def test_a_connector_that_reaches_a_network_is_given_an_https_address(self):
        for location in ("owner/name", "http://api.github.com/repos/owner/name", "api.github.com/repos/owner/name"):
            self.assertIn("sources.feedback.location must be an address that begins with https://", self.change('location = "https://api.github.com/repos/owner/name"', f'location = "{location}"'), location)
        self.assertEqual(self.found(TEMPLATE.replace('connector = "github-issues"\nlocation = "https://api.github.com/repos/owner/name"', 'connector = "mastodon"\nlocation = "https://social.example.com/tags/selfhosted"')), "")
    def test_a_mailbox_is_read_and_written_from_over_the_mail_servers_own_protocols(self):
        mail = lambda location: TEMPLATE.replace('connector = "github-issues"\nlocation = "https://api.github.com/repos/owner/name"', f'connector = "mail"\nlocation = "{location}"')
        self.assertEqual(self.found(mail("imaps://imap.example.com/INBOX")), "")
        self.assertIn("begins with imaps://", self.found(mail("https://imap.example.com/INBOX")))
    def test_an_unknown_connector_is_refused(self): self.assertIn("Nyx has no connector 'zendesk'", self.change('connector = "github-issues"', 'connector = "zendesk"'))
    def test_an_apps_own_connector_must_be_in_its_folder(self):
        self.assertIn("not a file in .nyx/connectors", self.found(TEMPLATE + SOCIAL, files=()))
        self.assertIn("not a file in .nyx/connectors", self.found(TEMPLATE + SOCIAL.replace("./connectors/social.py", "./connectors/../app.toml")))
    def test_a_secret_must_be_named(self):
        self.assertIn("'social_post' is not named in [secrets]", self.found(TEMPLATE + SOCIAL + 'secret = "social_post"\n'))
        named = TEMPLATE.replace("[secrets]", '[secrets]\nsocial_post = "may post to the account"', 1)
        self.assertEqual(self.found(named + SOCIAL + 'secret = "social_post"\n'), "")


class Host(unittest.TestCase):
    def test_a_plain_host_is_fine(self):
        self.assertEqual(nyx.host_problems({"owner": "the-owner", "engines": {"hearth": {"kind": "model", "runs": "local"}, "cloud": {"kind": "coding", "runs": "outside", "monthly_cap": 20}}}), [])
        self.assertEqual(nyx.host_problems({"owner": "the-owner"}), [])
    def test_plans_may_only_be_asked_for(self):
        self.assertEqual(nyx.host_problems({"owner": "o", "applications": {"example": {"plans": "ask"}}}), [])
        for value in ("build", "open", True):
            self.assertIn('plans = "ask"', " ".join(nyx.host_problems({"owner": "o", "applications": {"example": {"plans": value}}})), value)
    def test_an_applications_own_cap_is_a_whole_number(self):
        self.assertEqual(nyx.host_problems({"owner": "o", "applications": {"example": {"monthly_cap": 3}}}), [])
        for wrong in (-1, "3", True, 1.5):
            self.assertIn("applications.example.monthly_cap", " ".join(nyx.host_problems({"owner": "o", "applications": {"example": {"monthly_cap": wrong}}})))
    def test_the_engines_that_may_be_told_lessons_are_a_list_of_names(self):
        for right in ([], ["far"], ["far", "not-listed"]): self.assertEqual(nyx.host_problems({"owner": "o", "applications": {"example": {"lessons": right}}}), [])
        for wrong in ("far", True, {"fix": "far"}, [""], [1], [["far"]], ["far", "far"]):
            self.assertEqual(nyx.host_problems({"owner": "o", "applications": {"example": {"lessons": wrong}}}), ["applications.example.lessons must be a list of engines outside this computer that may be told its lessons"], wrong)
    def test_a_host_names_its_owner(self):
        for host in ({}, {"owner": ""}, {"owner": ["the-owner"]}):
            self.assertIn("owner must name the owner's account", nyx.host_problems(host))
    def test_an_engine_must_say_what_it_is_and_where_it_runs(self):
        self.assertIn("engines.x.runs must be a str", nyx.host_problems({"engines": {"x": {"kind": "model"}}}))
        self.assertIn("engines.x.runs must be local or outside", nyx.host_problems({"engines": {"x": {"kind": "model", "runs": "nearby"}}}))
        self.assertIn("engines.x.kind must be one of model, coding", nyx.host_problems({"engines": {"x": {"kind": "boss", "runs": "local"}}}))
    def test_unknown_settings_are_refused(self):
        self.assertIn("unknown setting: engines.x.may_merge", nyx.host_problems({"engines": {"x": {"kind": "model", "runs": "local", "may_merge": True}}}))
        self.assertTrue(nyx.host_problems({"limits": {}}))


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
