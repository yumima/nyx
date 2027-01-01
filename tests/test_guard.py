# SPDX-License-Identifier: AGPL-3.0-only
"""Every rule of the guard, shown refusing."""
import pathlib, subprocess, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import guard

EVERYTHING = ("report", "item", "draft", "issue", "pull-request", "social")   # social is an effect this application declares
STRANGERS = ("feedback", "code")


def config(mode="draft", reads=("code",), makes=EVERYTHING, visibility="public", people=("the-owner",)):
    return {
        "name": "example", "about": "an example", "repo": "owner/name", "visibility": visibility, "authority": {"people": list(people)},
        "build": {"prepare": [], "blocked_hosts": []}, "tests": {"on_commit": [], "nightly": [], "weekly": []}, "monitor": {"urls": []},
        "sources": {"feedback": {"connector": "github-issues", "location": "https://api.github.com/repos/owner/name"}},
        "outputs": {"social": {"connector": "./connectors/social.py", "location": "the account", "max_a_day": 3}},
        "paths": {"refused": ["infra/**"], "to_authority": ["**/migrations/**"]},
        "jobs": {"fix": {"enabled": True, "reads": list(reads), "makes": list(makes), "mode": mode, "purpose": "x", "schedule": "nightly"}},
    }


CALM = {"stop": None, "open_pull_requests": 0, "coding_tasks_a_day": 0, "issues_a_day": 0, "demoted": {}, "approved_by": [], "marks": [],
        "effects_today": {"social": 0}, "spent_this_month": {"cloud": 0}}
HOST = {"owner": "the-owner", "engines": {"local": {"kind": "model", "runs": "local"}, "cloud": {"kind": "coding", "runs": "outside", "monthly_cap": 20}}}


def pr(**changes):
    return {"job": "fix", "kind": "pull-request", "id": "a1", "branch": "nyx/fix-1", "paths": ["src/app.py"], **changes}


class Guard(unittest.TestCase):
    def decide(self, action, cfg=None, **situation):
        """approved_by in a test's action stands for this computer's record of who said yes; the guard never reads it from the action."""
        who = action.get("approved_by")
        action = {k: v for k, v in action.items() if k != "approved_by"}
        return guard.decide(action, cfg or config(), {**CALM, "approved_by": [who] if who else [], **situation})
    def refused(self, action, cfg=None, **situation):
        decision = self.decide(action, cfg, **situation)
        self.assertFalse(decision.allowed, decision.reason)
        return decision.reason
    def allowed(self, action, cfg=None, **situation): return self.decide(action, cfg, **situation).allowed

    def test_a_plan_waits_for_a_yes_only_where_the_owner_asks_for_it(self):
        cfg = config(reads=("owner",))
        self.assertIn("a plan waits for a yes before it is built", self.refused(pr(kind="item"), cfg, plans="ask"))
        self.assertEqual(self.decide(pr(kind="item"), cfg, plans="ask").waits, "yes")
        self.assertTrue(self.allowed(pr(kind="item", approved_by="the-owner"), cfg, plans="ask"))
        self.assertTrue(self.allowed(pr(kind="item"), cfg))                                   # no setting, nothing changes
        self.assertTrue(self.allowed(pr(kind="item"), config(reads=("code",)), plans="ask"))   # not a plan
        self.assertTrue(self.allowed(pr(kind="report"), cfg, plans="ask"))
        self.assertFalse(self.allowed(pr(kind="item", approved_by="a-stranger"), cfg, plans="ask"))
        for other in ("build", "open", True, 1, None):   # any other word asks for nothing; it never loosens
            self.assertTrue(self.allowed(pr(kind="item"), cfg, plans=other), other)
    def test_a_yes_written_into_the_action_counts_for_nothing(self):
        cfg = config(mode="approve")
        self.assertIn("waits for a yes", guard.decide(pr(kind="social", approved_by="the-owner"), cfg, CALM).reason)
    def test_an_output_can_need_two_people(self):
        cfg = config(mode="approve", people=("the-owner", "a-partner")); cfg["outputs"]["social"]["approvals"] = 2
        self.assertIn("two people", self.refused(pr(kind="social", approved_by="the-owner"), cfg))
        self.assertIn("two people", self.refused(pr(kind="social"), cfg, approved_by=["the-owner", "the-owner", "a-stranger"]))
        self.assertTrue(self.allowed(pr(kind="social"), cfg, approved_by=["the-owner", "a-partner"]))
        cfg["outputs"]["social"]["approvals"] = 0
        self.assertIn("not usable", self.refused(pr(kind="social", approved_by="the-owner"), cfg))
    def test_an_item_keeps_the_marks_of_what_it_was_made_from(self):
        """A coder reads only code, but the item it fixes began as a stranger's text."""
        for marks in (["U"], ["U", "P"], None, "U", ["X"]):
            self.assertIn("strangers' text", self.refused(pr(), marks=marks), marks)
        self.assertTrue(self.allowed(pr(), marks=["P"]))
        self.assertTrue(self.allowed(pr(approved_by="the-owner"), marks=["U"]))
    def test_a_job_can_be_refused_more_paths_and_a_proof_adds_tests_only(self):
        cfg = config(); cfg["jobs"]["fix"]["refused"] = ["tests/**"]
        self.assertIn("changes guarded paths: tests/test_app.py", self.refused(pr(paths=["src/app.py", "tests/test_app.py"]), cfg))
        self.assertTrue(self.allowed(pr(), cfg))
        cfg = config(makes=["pull-request"]); cfg["jobs"]["fix"]["proof"] = True; cfg["tests"]["on_commit"] = ["make test"]
        self.assertIn("a proof adds tests and nothing else: src/app.py", self.refused(pr(paths=["tests/test_new.py", "src/app.py"]), cfg))
        self.assertIn("infra", self.refused(pr(paths=["infra/tests/test_new.py"]), cfg))                    # the application's own refusals still hold
        self.assertTrue(self.allowed(pr(paths=["tests/test_new.py"]), cfg))
    def test_issues_have_a_daily_limit(self):
        self.assertIn("issues a day: 10 of 10", self.refused(pr(kind="issue"), issues_a_day=10))
        self.assertIn("is unknown", self.refused(pr(kind="issue"), issues_a_day=None))
    def test_an_application_can_lower_a_limit_never_raise_it(self):
        cfg = config(); cfg["limits"] = {"open_pull_requests": 1}
        self.assertIn("open pull requests: 1 of 1", self.refused(pr(), cfg, open_pull_requests=1))
        for raised in (50, "many", True):
            cfg["limits"] = {"open_pull_requests": raised}
            self.assertIn("not usable", self.refused(pr(), cfg), raised)
    def test_an_unknown_record_of_demotions_is_refused(self):
        self.assertIn("unreadable", guard.decide(pr(), config(), {k: v for k, v in CALM.items() if k != "demoted"}).reason)
    def test_a_pull_request_goes_only_to_the_applications_repositories(self):
        self.assertIn("not one of", self.refused(pr(repo="someone/else")))
        cfg = config(); cfg["repos"] = ["owner/mobile"]
        self.assertTrue(self.allowed(pr(repo="owner/mobile"), cfg))
    def test_what_checks_the_next_change_is_guarded(self):
        for path in ("CODEOWNERS", "docs/CODEOWNERS", "AGENTS.md", "web/CLAUDE.md", ".claude/settings.json", ".husky/pre-commit",
                     ".circleci/config.yml", "Jenkinsfile", "ios/bitrise.yml", ".nyx", ".github", ".pre-commit-config.yaml"):
            self.assertIn("guarded paths", self.refused(pr(paths=[path])), path)
    def test_a_changed_build_goes_to_the_authority(self):
        for path in ("Makefile", "conftest.py", "web/jest.config.js", "pytest.ini", "Dockerfile", "ios/fastlane/Fastfile", "ios/Podfile", "app/pubspec.yaml"):
            decision = guard.decide(pr(paths=[path]), config(), CALM)
            self.assertTrue(decision.allowed and decision.to_authority, path)
    def test_a_renamed_file_shows_under_both_names(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*args): subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)
            git("init", "-q", "-b", "main"); (pathlib.Path(d) / ".github").mkdir(); (pathlib.Path(d) / ".github/ci.yml").write_text("on: push\n" * 20)
            git("add", "-A"); git("commit", "-qm", "one"); git("checkout", "-qb", "nyx/x"); git("mv", ".github/ci.yml", "old.yml"); git("commit", "-qm", "two")
            paths = guard.changed_paths(d, "main", "nyx/x")
            self.assertEqual(sorted(paths), [".github/ci.yml", "old.yml"])
            self.assertIn("guarded paths", self.refused(pr(paths=paths)))

    def test_a_plain_pull_request_is_allowed(self):
        self.assertEqual(guard.decide(pr(), config(), CALM), guard.Decision(True, "allowed"))

    def test_a_stop_stops_everything(self): self.assertIn("stopped", self.refused(pr(), stop="STOP exists"))
    def test_an_unknown_stop_is_a_stop(self):
        self.assertIn("stopped", guard.decide(pr(), config(), {k: v for k, v in CALM.items() if k != "stop"}).reason)

    def test_no_job_may_merge_approve_or_release(self):
        for power in ("merge", "approve", "release"):
            cfg = config(mode="approve", makes=(power,)); cfg["outputs"][power] = cfg["outputs"]["social"]
            self.assertIn("not usable", self.refused(pr(kind=power, approved_by="the-owner"), cfg))
            self.assertIn("no job may", self.refused(pr(kind=power, approved_by="the-owner")))
    def test_an_action_nobody_declared_is_refused(self):
        self.assertIn("no job may", self.refused(pr(kind="delete-repo")))
        self.assertIn("no job may", self.refused(pr(kind=None)))
    def test_an_action_without_id_is_refused(self): self.assertIn("needs an id", self.refused(pr(id="")))
    def test_a_job_may_only_make_what_it_lists(self): self.assertIn("doesn't list", self.refused(pr(), config(makes=("report",))))
    def test_a_disabled_or_unknown_job_is_refused(self):
        cfg = config(); cfg["jobs"]["fix"]["enabled"] = False
        self.assertIn("not enabled", self.refused(pr(), cfg))
        self.assertIn("not enabled", self.refused(pr(job="other")))

    def test_shadow_does_nothing(self): self.assertIn("shadow", self.refused(pr(), config(mode="shadow")))
    def test_shadow_may_still_report(self): self.assertTrue(self.allowed(pr(kind="report"), config(mode="shadow")))
    def test_draft_never_carries_out_an_effect(self):
        self.assertIn("as a draft", self.refused(pr(kind="social", approved_by="the-owner"), config(mode="draft")))
    def test_an_effect_waits_for_a_person(self):
        cfg = config(mode="approve")
        self.assertIn("waits for a yes", self.refused(pr(kind="social"), cfg))
        self.assertIn("waits for a yes", self.refused(pr(kind="social", approved_by="someone-else"), cfg))
        self.assertTrue(self.allowed(pr(kind="social", approved_by="the-owner"), cfg))
    def test_a_job_acts_alone_only_where_it_earned_it_was_asked_to_and_was_let_and_never_on_a_strangers_text(self):
        def cfg(mode="alone", reads=("code",), **output):
            made = config(mode, reads=reads, people=("the-owner", "a-second"))
            made["outputs"]["social"] = {"connector": "mastodon", "location": "https://social.example/@us", "max_a_day": 10, "alone": True} | output
            return made
        effect, earned = {"job": "fix", "kind": "social", "id": "a1"}, {"earned": guard.nyx.ALONE_AFTER, "alone": True, "touched": False}
        decision = self.decide(effect, cfg(), **earned)
        self.assertTrue(decision.allowed); self.assertIn("alone: 20 in a row", decision.reason)
        self.assertIn("waits for a yes", self.refused(effect, cfg("approve"), **earned))                       # the mode before it asks every time
        self.assertIn("doesn't say alone = true", self.refused(effect, cfg(alone=False), **earned))
        self.assertIn("hasn't let", self.refused(effect, cfg(), earned=20)); self.assertIn("hasn't let", self.refused(effect, cfg(), earned=20, alone="open"))
        self.assertIn("needs two people", self.refused(effect, cfg(approvals=2), **earned))
        for other in ({"connector": "mail", "location": "smtps://mail.example"}, {"connector": "./connectors/social.py"}): self.assertIn("can't be taken back", self.refused(effect, cfg(**other), **earned))
        self.assertIn("stranger's text", self.refused(effect, cfg(reads=("feedback",)), **earned)); self.assertIn("stranger's text", self.refused(effect, cfg(), marks=["U"], **earned))
        self.assertIn("19 of the job's latest", self.refused(effect, cfg(), earned=19, alone=True, touched=False))
        for unknown in (None, "20", True, -1): self.assertIn("record is unknown", self.refused(effect, cfg(), earned=unknown, alone=True, touched=False))
        self.assertIn("3 times a day at most", self.refused(effect, cfg(), effects_today={"social": 3}, **earned))
        self.assertIn("unknown number", self.refused(effect, cfg(), effects_today={}, **earned))
        for reason in (self.refused(effect, cfg(alone=False), **earned), self.refused(effect, cfg(), earned=0, alone=True, touched=False)):
            self.assertEqual(guard.decide(effect, cfg(alone=False), {**CALM, **earned}).waits, "yes"); self.assertIn("waits for a yes", reason)   # it waits for a person, as before
        self.assertIn("stopped", self.refused(effect, cfg(), stop="the owner said so", **earned))               # the stop comes first
        self.assertIn("in shadow", self.refused(effect, cfg(), demoted={"fix": "shadow"}, **earned))
        self.assertNotIn("alone", self.refused(effect, cfg("approve"), demoted={"fix": "alone"}, **earned))       # this computer's record tightens, never loosens
        self.assertTrue(self.decide(effect | {"approved_by": "the-owner"}, cfg(), earned=0).allowed)             # and a yes still carries it out
    def test_no_agent_changes_the_settings_of_its_application_or_what_they_refuse(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        own = guard.nyx.load(guard.nyx.read_folder(root / "examples/template"))[0]; own["jobs"]["builder"] = {"enabled": True, "purpose": "build", "reads": ["owner"], "makes": ["pull-request"], "mode": "draft", "schedule": "on_new"}; own["paths"]["refused"] = ["guard.py", "limits.py", "cases.py"]
        for path in ("guard.py", "limits.py", "cases.py", ".nyx/app.toml", ".nyx/cases/builder.toml"):
            decision = guard.decide({"job": "builder", "kind": "pull-request", "id": "a1", "branch": "nyx/builder-1", "paths": ["run.py", path]}, own, CALM | {"effects_today": {}})
            self.assertFalse(decision.allowed, path); self.assertIn(path, decision.reason)
        self.assertEqual({name for name in ("NEVER", "MODES", "EFFECTS_A_DAY", "ALARMS_A_DAY", "LIMITS", "ALONE_AFTER", "ALONE_A_DAY", "ALONE_CONNECTORS", "OWNER_NOTES", "APP_NOTES") if name not in (root / "limits.py").read_text()}, set())   # they are kept where no agent reaches
        self.assertTrue(guard.decide({"job": "builder", "kind": "pull-request", "id": "a1", "branch": "nyx/builder-1", "paths": ["run.py"]}, own, CALM | {"effects_today": {}}).allowed)
    def test_an_alarm_of_the_monitor_needs_no_yes_and_nothing_else_goes_that_way(self):
        def cfg(most=20, **more):
            made = config(mode="alone", makes=("report", "social")); made["outputs"]["alarm"] = {"connector": "mail", "location": "smtps://mail.example.com", "secret": "mail", "max_a_day": most, **more}; made["monitor"]["alarm"] = "alarm"; made["secrets"] = {"mail": "sends"}; return made
        mine = "the-owner@example.com"; letter, today = {"job": guard.nyx.MONITOR, "kind": "alarm", "id": "a1", "to": mine}, lambda count: {"effects_today": {"social": 0, "alarm": count}, "alarms_today": count, "alarm_to": mine}
        for to in ("a-customer@example.com", "", None, mine + ",a-customer@example.com", mine.upper()): self.assertIn("goes elsewhere", self.refused(letter | {"to": to}, cfg(), **today(0)), to)
        for to in ("", mine):   # what the application asks for alone lets nothing out
            self.assertIn("names no address", self.refused(letter | {"to": to}, cfg(), **today(0) | {"alarm_to": ""}))
            for unknown in (None, 1, [mine]): self.assertIn("is unknown", self.refused(letter | {"to": to}, cfg(), **today(0) | {"alarm_to": unknown}), unknown); self.assertEqual(self.decide(letter | {"to": to}, cfg(), **today(0) | {"alarm_to": unknown}).waits, "later")   # settings that can't be read now lose no letter
        for count in (4, 9, None, True): self.assertIn("of 4 today", self.refused(letter, cfg(), **today(0) | {"alarms_today": count}), count)   # through another output, whose own count begins at 0
        for marks in (["U"], ["P"], None): self.assertIn("made from what was read", self.refused(letter, cfg(), **today(0) | {"marks": marks}), marks)
        self.assertEqual(guard.nyx.shape(cfg()), []); decision = self.decide(letter, cfg(), **today(3)); self.assertTrue(decision.allowed, decision.reason); self.assertIn("Nyx's own", decision.reason)
        self.assertIn("stopped", self.refused(letter, cfg(), stop="the owner said so", **today(0)))
        for most, count in ((20, 4), (20, 99), (2, 2)): self.assertEqual(self.decide(letter, cfg(most), **today(count)).waits, "later"); self.assertIn(f"{count} of {4 if count == 4 else most} today", self.refused(letter, cfg(most), **today(count)))   # an application can lower it, never raise it
        for unknown in (None, True, -1, "0"): self.assertFalse(self.allowed(letter, cfg(), **today(unknown)), unknown)
        self.assertIn("an unknown number of 20", self.refused(letter, cfg(), effects_today={"social": 0}, alarms_today=0, alarm_to=mine))
        self.assertIn("needs an id", self.refused(letter | {"id": ""}, cfg(), **today(0)))
        self.assertIn("is not enabled", self.refused(letter | {"kind": "social"}, cfg(), **today(0)))   # another output
        for kind in ("issue", "pull-request", "item"): self.assertIn("is not enabled", self.refused(letter | {"kind": kind}, cfg(), **today(0)), kind)
        for job in ("fix", "nobody", "Nyx monitor", "nyx monitor ", ""): self.assertFalse(self.allowed(letter | {"job": job}, cfg(), **today(0)), job)   # any job's name
        without = cfg(); del without["monitor"]["alarm"]; keyless = cfg(); del keyless["outputs"]["alarm"]["secret"]; self.assertIn("is not enabled", self.refused(letter, without, **today(0)))
        named, makes, other = cfg(), cfg(), cfg(); named["jobs"][guard.nyx.MONITOR] = named["jobs"]["fix"]; makes["jobs"]["fix"]["makes"] = ["alarm"]; other["monitor"]["alarm"] = "social"
        for wrong, why in ((named, "this name is Nyx's own"), (makes, "kept for alarms"), (other, "connector mail"), (keyless, "without a key"), (cfg(approvals=2), "nobody's yes"), (cfg(disclosure="x"), "nobody's yes"), (cfg(alone=True), "nobody's yes")):
            self.assertIn("not usable", self.refused(letter, wrong, **today(0))); self.assertIn(why, " ".join(guard.nyx.shape(wrong)))
    def test_an_effect_has_a_daily_limit(self):
        send, cfg = pr(kind="social", approved_by="the-owner"), config(mode="approve")
        self.assertIn("3 of 3 today", self.refused(send, cfg, effects_today={"social": 3}))
        cfg["outputs"]["social"]["max_a_day"] = 500   # an application can't raise Nyx's own limit
        self.assertIn("not usable", self.refused(send, cfg, effects_today={"social": 20}))
    def test_an_unknown_count_of_effects_is_not_zero(self):
        send, cfg = pr(kind="social", approved_by="the-owner"), config(mode="approve")
        for today in (None, {}, {"social": None}, {"social": True}, {"social": -1}):
            self.assertIn("is unknown", self.refused(send, cfg, effects_today=today), today)
        del cfg["outputs"]["social"]["max_a_day"]
        self.assertIn("not usable", self.refused(send, cfg))
    def test_strangers_text_needs_a_confirmed_item_before_any_proposal(self):
        for mode in ("draft", "approve"):
            for kind in ("pull-request", "issue"):
                cfg = config(mode=mode, reads=STRANGERS)
                self.assertIn("strangers' text", self.refused(pr(kind=kind), cfg), (mode, kind))
                self.assertIn("strangers' text", self.refused(pr(kind=kind, approved_by="someone-else"), cfg), (mode, kind))
                self.assertTrue(self.allowed(pr(kind=kind, approved_by="the-owner"), cfg), (mode, kind))
    def test_people_written_as_text_are_not_a_list(self):
        cfg = config(reads=STRANGERS); cfg["authority"]["people"] = "the-owner"
        self.assertIn("not usable", self.refused(pr(approved_by="the-owner"), cfg))
    def test_what_stays_inside_needs_no_yes(self):
        for kind in ("item", "draft", "report"):
            self.assertTrue(self.allowed(pr(kind=kind), config(reads=STRANGERS)), kind)
    def test_a_demotion_never_adds_freedom(self):
        """Whatever a stricter mode allows, every looser mode allows too, for any kind of action."""
        for reads in (("code",), STRANGERS):
            for kind in EVERYTHING:
                for who in (None, "the-owner"):
                    allowed = [self.allowed(pr(kind=kind, approved_by=who), config(mode=mode, reads=reads)) for mode in guard.RANK]
                    self.assertEqual(allowed, sorted(allowed), (reads, kind, who))

    def test_a_demotion_on_this_computer_wins(self): self.assertIn("shadow", self.refused(pr(), demoted={"fix": "shadow"}))
    def test_an_app_cannot_promote_past_a_demotion(self):
        self.assertIn("as a draft", self.refused(pr(kind="social", approved_by="the-owner"), config(mode="approve"), demoted={"fix": "draft"}))
    def test_an_unreadable_demotion_is_refused(self): self.assertIn("unknown mode", self.refused(pr(), demoted={"fix": "boss"}))

    def test_only_nyx_branches(self):
        for branch in ("main", "", "feature/nyx/x", "nyx/x:refs/heads/main", "nyx/../main", "nyx/", "nyx/X y", None):
            self.assertIn("nyx/*", self.refused(pr(branch=branch)))
    def test_a_pull_request_that_changes_nyx_has_no_effect(self):
        for path in (".nyx/app.toml", "./.nyx/cases/x.toml", "src/../.nyx/app.toml", ".NYX/app.toml", ".nyx/notes.md"):
            self.assertIn("guarded paths", self.refused(pr(paths=["src/app.py", path])), path)
        self.assertIn("changes guarded paths: .nyx/notes.md", self.refused(pr(paths=[".nyx/notes.md"])))   # no job writes an application's notes
    def test_ci_and_the_apps_refused_paths_are_guarded(self):
        for path in (".github/workflows/ci.yml", "infra/main.tf", ".gitmodules", "src/.gitattributes"):
            self.assertIn("guarded paths", self.refused(pr(paths=[path])))
    def test_paths_that_leave_or_hide_are_refused(self):
        for path in ("/etc/passwd", "../other/x", "a\\..\\b", "", None):
            self.assertIn("leaves the repository", self.refused(pr(paths=[path])), path)
    def test_a_pull_request_must_name_its_paths(self): self.assertIn("which paths", self.refused(pr(paths=[])))
    def test_unreadable_guarded_paths_are_refused(self):
        cfg = config(); del cfg["paths"]["refused"]
        self.assertIn("not usable", self.refused(pr(), cfg))
    def test_settings_of_the_wrong_kind_are_refused_before_any_rule(self):
        for breakage in ({"jobs": "all"}, {"visibility": 1}, {"authority": {"people": [7]}}, {"paths": {"refused": [5], "to_authority": []}}, {"outputs": {"social": "x"}}):
            self.assertIn("not usable", self.refused(pr(), {**config(), **breakage}), breakage)
        self.assertIn("not usable", guard.decide(pr(), None, CALM).reason)
    def test_an_action_or_a_situation_of_the_wrong_kind_is_refused(self):
        self.assertIn("stopped", guard.decide(pr(), config(), None).reason)
        self.assertIn("stopped", guard.decide(pr(), config(), {**CALM, "stop": 0}).reason)
        for action in (None, [], "pull-request", {"kind": ["pull-request"], "job": "fix", "id": "a1"}):
            self.assertFalse(guard.decide(action, config(), CALM).allowed, action)
        self.assertIn("which paths", self.refused(pr(paths="src/app.py")))
        self.assertIn("nyx/*", self.refused(pr(branch=["nyx/x"])))
        self.assertIn("not one of the application's repositories", self.refused(pr(repo=["other/repo"])))
    def test_a_refusal_says_whether_it_waits(self):
        cfg = config(mode="approve")
        self.assertEqual(self.decide(pr(kind="social"), cfg).waits, "yes")
        self.assertEqual(self.decide(pr(kind="social", approved_by="the-owner"), cfg, effects_today={"social": 3}).waits, "later")
        self.assertEqual(self.decide(pr(), stop="STOP exists").waits, "later")
        self.assertEqual(self.decide(pr(paths=[".nyx/app.toml"])).waits, "")

    def test_limits(self):
        self.assertIn("open pull requests: 2 of 2", self.refused(pr(), open_pull_requests=2))
        cfg = config(); cfg["limits"] = {"coding_tasks_a_day": 5}
        self.assertIn("coding tasks a day: 5 of 5", self.refused(pr(), cfg, coding_tasks_a_day=5))
        self.assertTrue(self.allowed(pr(), coding_tasks_a_day=500))                                    # no number of Nyx's: without the application's own, the day has no limit
        cfg["limits"] = {"open_pull_requests": 9}; self.assertIn("never raise it", self.refused(pr(), cfg, open_pull_requests=0))   # and Nyx's own can't be raised
    def test_an_unknown_count_is_not_zero(self):
        self.assertIn("is unknown", self.refused(pr(), open_pull_requests=None))
        cfg = config(); cfg["limits"] = {"coding_tasks_a_day": 5}
        self.assertIn("is unknown", self.refused(pr(), cfg, coding_tasks_a_day=True))

    def test_changed_tests_and_dependencies_go_to_the_authority(self):
        for path in ("tests/test_app.py", "src/app.test.ts", "db/migrations/001.sql", "package.json", "web/package-lock.json", "requirements-dev.txt"):
            decision = guard.decide(pr(paths=[path]), config(), CALM)
            self.assertTrue(decision.allowed and decision.to_authority, path)


class Engine(unittest.TestCase):
    def test_an_item_made_from_business_data_stays_here(self):
        for marks in (["U"], ["P"], None):
            self.assertIn("carries business data", self.refused("cloud", visibility="public", marks=marks), marks)
        self.assertTrue(self.decide("cloud", visibility="public", data={"business_data_may_leave": True}, marks=["U"]).allowed)
    def test_a_cost_that_is_not_a_real_amount_is_unknown(self):
        for spent in (float("nan"), float("inf"), -1e9):
            self.assertIn("is unknown", self.refused("cloud", visibility="public", spent_this_month={"cloud": spent}), spent)

    def decide(self, name, reads=("code",), visibility="private", data=None, allow=None, host=HOST, **situation):
        cfg = config(reads=reads, visibility=visibility)
        if data is not None: cfg["data"] = data
        if allow is not None: cfg["engines"] = allow
        return guard.engine(name, "fix", cfg, host, {**CALM, **situation})
    def refused(self, *args, **more):
        decision = self.decide(*args, **more)
        self.assertFalse(decision.allowed, decision.reason)
        return decision.reason

    def test_the_summary_issue_is_written_only_where_the_application_asks_and_no_stop_is_on(self):
        asks = config() | {"code_host": {"connector": "github", "summary": True}}
        self.assertTrue(guard.summary(asks, {"stop": None}).allowed)
        self.assertIn("asks for no summary", guard.summary(config(), {"stop": None}).reason)
        self.assertIn("asks for no summary", guard.summary(config() | {"code_host": {"connector": "github"}}, {"stop": None}).reason)
        self.assertIn("stopped", guard.summary(asks, {"stop": "STOP exists"}).reason); self.assertIn("stopped", guard.summary(asks, {}).reason)   # a stop that can't be checked is a stop
        self.assertIn("not usable", guard.summary(asks | {"visibility": "open"}, {"stop": None}).reason)
    def test_a_local_engine_may_read_anything(self): self.assertTrue(self.decide("local", reads=STRANGERS).allowed)
    def test_an_engine_nobody_set_up_is_refused(self):
        self.assertIn("not set up", self.refused("other"))
        self.assertIn("not usable", self.refused("local", host={}))
        self.assertIn("not set up", self.refused("local", host={"owner": "the-owner"}))
    def test_an_application_can_narrow_the_engines(self):
        self.assertIn("doesn't allow", self.refused("local", allow={"coding": ["another"]}))
        self.assertIn("doesn't allow", self.refused("local", allow={"model": ["local"]}))   # the job changes files, so the list that counts is the one for coding, for a model too
        self.assertTrue(self.decide("local", allow={"coding": ["local"]}).allowed)
    def test_a_job_for_a_strong_engine_is_done_by_no_other(self):
        cfg, host = config(), {"owner": "the-owner", "engines": {"local": {"kind": "model", "runs": "local"}, "chief": {"kind": "model", "runs": "local", "strong": True}}}
        cfg["jobs"]["fix"]["strong"] = True
        self.assertIn("has not called engine 'local' strong", guard.engine("local", "fix", cfg, host, CALM).reason)
        self.assertTrue(guard.engine("chief", "fix", cfg, host, CALM).allowed)
        cfg["jobs"]["fix"]["strong"] = "yes"   # a mark of the wrong kind is no mark: the settings are refused whole
        self.assertIn("not usable", guard.engine("chief", "fix", cfg, host, CALM).reason)
    def test_an_application_cannot_add_an_engine(self): self.assertIn("not set up", self.refused("other", allow={"coding": ["other"]}))
    def test_nothing_leaves_this_computer_unless_the_application_says_so(self):
        self.assertIn("its code leave", self.refused("cloud"))
        self.assertIn("not usable", self.refused("cloud", data={"code_may_leave": "yes"}))
        self.assertIn("its business data leave", self.refused("cloud", reads=STRANGERS, data={"code_may_leave": True}))
        self.assertTrue(self.decide("cloud", data={"code_may_leave": True}).allowed)
        self.assertTrue(self.decide("cloud", reads=STRANGERS, data={"code_may_leave": True, "business_data_may_leave": True}).allowed)
    def test_public_code_may_leave(self): self.assertTrue(self.decide("cloud", visibility="public").allowed)
    def test_what_another_job_made_leaves_under_the_rule_for_what_that_job_read(self):
        def decide(reads_of_the_other, visibility="private", data=None, ring=False):
            cfg = config(reads=("other",), visibility=visibility) | ({"data": data} if data is not None else {})
            cfg["jobs"]["other"] = {**cfg["jobs"]["fix"], "reads": ["fix"] if ring else list(reads_of_the_other), "makes": ["item"]}
            return guard.engine("cloud", "fix", cfg, HOST, CALM)
        self.assertTrue(decide(("tests",), visibility="public").allowed)                      # made from public code alone
        self.assertTrue(decide(("tests",), data={"code_may_leave": True}).allowed)
        self.assertIn("its code leave", decide(("tests",)).reason)
        self.assertIn("its business data leave", decide(("feedback",), visibility="public").reason)   # made from what strangers wrote: it stays, though the code is public
        self.assertIn("its business data leave", decide(("tests", "feedback"), data={"code_may_leave": True}).reason)
        self.assertTrue(decide(("feedback",), data={"code_may_leave": True, "business_data_may_leave": True}).allowed)
        self.assertIn("in a ring", decide((), visibility="public", ring=True).reason)        # a reading that can't be told is not sent
    def test_an_engine_that_doesnt_say_where_it_runs_counts_as_outside(self):
        host = {"owner": "the-owner", "engines": {"odd": {"kind": "model"}}}
        self.assertIn("not usable", self.refused("odd", host=host))
    def test_an_outside_engine_stops_at_the_owners_cap(self):
        self.assertIn("20 of 20 spent", self.refused("cloud", visibility="public", spent_this_month={"cloud": 20}))
        free = {"owner": "the-owner", "engines": {"cloud": {"kind": "coding", "runs": "outside"}}}   # no cap given means a cap of 0
        self.assertIn("0 of 0 spent", self.refused("cloud", visibility="public", host=free))
    def test_an_unknown_cost_is_not_zero(self):
        for spent in (None, {}, {"cloud": None}, {"cloud": True}):
            self.assertIn("is unknown", self.refused("cloud", visibility="public", spent_this_month=spent), spent)


class Stop(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.file = pathlib.Path(self.dir.name) / "STOP"
    def tearDown(self): self.dir.cleanup()

    def test_nothing_stops_a_calm_computer(self): self.assertIsNone(guard.stop_reason("app", self.file, lambda app: []))
    def test_the_file_stops_everything(self):
        self.file.touch()
        self.assertIn("exists", guard.stop_reason(None, self.file))
        self.assertIn("exists", guard.stop_reason("app", self.file, lambda app: []))
    def test_a_file_of_its_own_stops_one_application_and_no_other(self):
        own = pathlib.Path(self.dir.name) / "stopped" / "app"; own.parent.mkdir(); own.touch()
        self.assertIn("stopped/app exists", guard.stop_reason("app", self.file, lambda app: [], own))
        self.assertIsNone(guard.stop_reason("other", self.file, lambda app: [], own.parent / "other")); self.assertIsNone(guard.stop_reason(None, self.file, None, own))
        self.file.touch(); self.assertIn("STOP exists", guard.stop_reason("app", self.file, lambda app: [], own))   # the stop of everything is said first
        self.file.unlink(); own.unlink(); own.parent.rmdir(); own.parent.write_text("")   # a file that can't be checked is a stop
        self.assertIn("can't check", guard.stop_reason("app", self.file, lambda app: [], own))
        self.assertIn("can't check", guard.stop_reason(None, own))   # and so is the stop of everything, where its folder can't be read
    def test_a_stop_issue_stops_that_app(self): self.assertIn("nyx:stop", guard.stop_reason("app", self.file, lambda app: [1]))
    def test_a_stop_that_cant_be_checked_is_a_stop(self):
        self.assertIn("can't check", guard.stop_reason("app", self.file))
        def offline(app): raise OSError("no network")
        self.assertIn("can't check", guard.stop_reason("app", self.file, offline))


if __name__ == "__main__":
    unittest.main()
