# SPDX-License-Identifier: AGPL-3.0-only
"""Every rule of the guard, shown refusing."""
import pathlib, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import guard


def config(mode="auto", reads=("code",), writes=("pull-request", "report", "queue", "reply"), visibility="public", authority=("the-owner",)):
    return {
        "visibility": visibility, "authority": list(authority),
        "feedback": {"has_personal_data": True},
        "review": {"refused_paths": ["infra/**"], "owner_paths": ["**/migrations/**"]},
        "jobs": {"fix": {"enabled": True, "reads": list(reads), "writes": list(writes), "mode": mode, "purpose": "x"}},
    }


CALM = {"stop": None, "open_pull_requests": 0, "coding_tasks_a_day": 0, "demoted": {}}


def pr(**changes):
    return {"job": "fix", "kind": "pull-request", "id": "a1", "branch": "nyx/fix-1", "paths": ["src/app.py"], "undoable": True, **changes}


class Guard(unittest.TestCase):
    def refused(self, action, cfg=None, **situation):
        decision = guard.decide(action, cfg or config(), {**CALM, **situation})
        self.assertFalse(decision.allowed, decision.reason)
        return decision.reason

    def test_a_plain_pull_request_is_allowed(self):
        self.assertEqual(guard.decide(pr(), config(), CALM), guard.Decision(True, "allowed"))

    def test_a_stop_stops_everything(self): self.assertIn("stopped", self.refused(pr(), stop="STOP exists"))
    def test_an_unknown_stop_is_a_stop(self):
        self.assertIn("stopped", guard.decide(pr(), config(), {k: v for k, v in CALM.items() if k != "stop"}).reason)

    def test_no_job_may_merge_approve_or_release(self):
        for power in ("merge", "approve", "release"):
            self.assertIn("no job may", self.refused(pr(kind=power), config(writes=(power,))))
    def test_an_unknown_action_is_refused(self): self.assertIn("no job may", self.refused(pr(kind="delete-repo")))
    def test_an_action_without_id_is_refused(self): self.assertIn("needs an id", self.refused(pr(id="")))
    def test_a_job_may_only_do_what_it_lists(self): self.assertIn("doesn't list", self.refused(pr(), config(writes=("report",))))
    def test_a_disabled_or_unknown_job_is_refused(self):
        cfg = config(); cfg["jobs"]["fix"]["enabled"] = False
        self.assertIn("not enabled", self.refused(pr(), cfg))
        self.assertIn("not enabled", self.refused(pr(job="other")))

    def test_shadow_does_nothing(self): self.assertIn("shadow", self.refused(pr(), config(mode="shadow")))
    def test_shadow_may_still_report(self): self.assertTrue(guard.decide(pr(kind="report"), config(mode="shadow"), CALM).allowed)
    def test_draft_never_sends(self): self.assertIn("as a draft", self.refused(pr(kind="reply"), config(mode="draft")))
    def test_a_reply_waits_for_the_authority_in_every_mode(self):
        for mode in ("approve", "auto"):
            self.assertIn("waits for a yes", self.refused(pr(kind="reply"), config(mode=mode)))
            self.assertTrue(guard.decide(pr(kind="reply", approved_by="the-owner"), config(mode=mode), CALM).allowed)
    def test_strangers_text_needs_a_confirmed_item_in_every_mode(self):
        for mode in ("draft", "approve", "auto"):
            cfg = config(mode=mode, reads=("queue", "code"))
            self.assertIn("strangers' text", self.refused(pr(), cfg), mode)
            self.assertIn("strangers' text", self.refused(pr(approved_by="someone-else"), cfg), mode)
            self.assertTrue(guard.decide(pr(approved_by="the-owner"), cfg, CALM).allowed, mode)
    def test_an_authority_written_as_text_is_not_a_list(self):
        cfg = config(mode="approve", reads=("queue", "code")); cfg["authority"] = "the-owner"
        self.assertIn("strangers' text", self.refused(pr(approved_by="owner"), cfg))
    def test_what_stays_inside_needs_no_yes(self):
        cfg = config(mode="draft", reads=("feedback",), writes=("queue", "content-draft"))
        for kind in ("queue", "content-draft"):
            self.assertTrue(guard.decide(pr(kind=kind), cfg, CALM).allowed, kind)
    def test_a_demotion_never_adds_freedom(self):
        """Whatever a stricter mode allows, every looser mode allows too."""
        actions = [pr(kind=k, approved_by=who) for k in ("report", "queue", "content-draft", "pull-request", "reply", "post") for who in (None, "the-owner")]
        for reads in (("code",), ("queue", "code")):
            for action in actions:
                allowed = [guard.decide(action, config(mode=m, reads=reads, writes=("report", "queue", "content-draft", "pull-request", "reply", "post")), CALM).allowed for m in guard.RANK]
                self.assertEqual(allowed, sorted(allowed), (reads, action["kind"], action["approved_by"]))

    def test_a_demotion_on_this_computer_wins(self): self.assertIn("shadow", self.refused(pr(), demoted={"fix": "shadow"}))
    def test_an_app_cannot_promote_past_a_demotion(self):
        self.assertIn("as a draft", self.refused(pr(kind="reply", approved_by="the-owner"), config(mode="auto"), demoted={"fix": "draft"}))
    def test_an_unreadable_demotion_is_refused(self): self.assertIn("unknown mode", self.refused(pr(), demoted={"fix": "boss"}))

    def test_only_nyx_branches(self):
        for branch in ("main", "", "feature/nyx/x"):
            self.assertIn("nyx/*", self.refused(pr(branch=branch)))
    def test_a_pull_request_that_changes_nyx_has_no_effect(self):
        for path in (".nyx/app.toml", "./.nyx/cases/x.toml", "src/../.nyx/app.toml", ".NYX/app.toml"):
            self.assertIn("guarded paths", self.refused(pr(paths=["src/app.py", path])), path)
    def test_ci_and_the_apps_refused_paths_are_guarded(self):
        for path in (".github/workflows/ci.yml", "infra/main.tf", ".gitmodules", "src/.gitattributes"):
            self.assertIn("guarded paths", self.refused(pr(paths=[path])))
    def test_paths_that_leave_or_hide_are_refused(self):
        for path in ("/etc/passwd", "../other/x", "a\\..\\b", "", None):
            self.assertIn("leaves the repository", self.refused(pr(paths=[path])), path)
    def test_a_pull_request_must_name_its_paths(self): self.assertIn("which paths", self.refused(pr(paths=[])))

    def test_limits(self):
        self.assertIn("open pull requests: 2 of 2", self.refused(pr(), open_pull_requests=2))
        self.assertIn("coding tasks a day: 5 of 5", self.refused(pr(), coding_tasks_a_day=5))
    def test_an_unknown_count_is_not_zero(self):
        self.assertIn("is unknown", self.refused(pr(), open_pull_requests=None))
        self.assertIn("is unknown", self.refused(pr(), coding_tasks_a_day=True))

    def test_changed_tests_go_to_the_authority(self):
        for path in ("tests/test_app.py", "src/app.test.ts", "db/migrations/001.sql", "package.json", "web/package-lock.json", "requirements-dev.txt"):
            decision = guard.decide(pr(paths=[path]), config(), CALM)
            self.assertTrue(decision.allowed and decision.to_authority, path)


class Stop(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.file = pathlib.Path(self.dir.name) / "STOP"
    def tearDown(self): self.dir.cleanup()

    def test_nothing_stops_a_calm_computer(self): self.assertIsNone(guard.stop_reason("app", self.file, lambda app: []))
    def test_the_file_stops_everything(self):
        self.file.touch()
        self.assertIn("exists", guard.stop_reason(None, self.file))
        self.assertIn("exists", guard.stop_reason("app", self.file, lambda app: []))
    def test_a_stop_issue_stops_that_app(self): self.assertIn("nyx:stop", guard.stop_reason("app", self.file, lambda app: [1]))
    def test_a_stop_that_cant_be_checked_is_a_stop(self):
        self.assertIn("can't check", guard.stop_reason("app", self.file))
        def offline(app): raise OSError("no network")
        self.assertIn("can't check", guard.stop_reason("app", self.file, offline))


if __name__ == "__main__":
    unittest.main()
