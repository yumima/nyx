# SPDX-License-Identifier: AGPL-3.0-only
"""A job in mode alone carries out an effect with no yes asked; the stop, the daily limit and a demotion come first for every action, but decide() lets it through while a stop is on."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import guard

EFFECTS = ("report", "item", "draft", "issue", "pull-request", "social")   # social is an effect this application declares


def config(mode="alone", connector="mastodon", alone=True):
    return {
        "name": "example", "about": "an example", "repo": "owner/name", "visibility": "public",
        "authority": {"people": ["the-owner"]},
        "build": {"prepare": [], "blocked_hosts": []}, "tests": {"on_commit": [], "nightly": [], "weekly": []},
        "monitor": {"urls": []},
        "sources": {"code": {"connector": "folder", "location": "src", "personal_data": False}},
        "outputs": {"social": {"connector": connector, "location": "the account", "max_a_day": 3,
                               "approvals": 1, "alone": alone}},
        "paths": {"refused": ["infra/**"], "to_authority": ["**/migrations/**"]},
        "jobs": {"fix": {"enabled": True, "reads": ["code"], "makes": list(EFFECTS), "mode": mode,
                          "purpose": "x", "schedule": "nightly"}},
    }


# Everything a job in mode alone needs to act without a yes: the application asks for it, the owner lets it,
# one person, a connector that can take the effect back, nothing of a stranger's, 20 effects approved as made, none today.
EARNED = {"stop": None, "demoted": {}, "approved_by": [], "marks": [], "effects_today": {"social": 0},
          "open_pull_requests": 0, "issues_a_day": 0, "coding_tasks_a_day": 0,
          "spent_this_month": {"cloud": 0}, "earned": guard.nyx.ALONE_AFTER, "alone": True}


class Alone(unittest.TestCase):
    def action(self, kind="social"):
        return {"job": "fix", "kind": kind, "id": "a1", "branch": "nyx/fix-1", "paths": ["src/app.py"]}

    def test_a_stop_comes_first_for_every_action(self):
        """docs/DESIGN.md: acting alone is bounded, and the stop comes first as for every action; guard.stop_reason says a stop that can't be checked is a stop."""
        # The job has earned acting alone: with no stop on, the guard carries this effect out with no yes asked.
        self.assertTrue(guard.decide(self.action(), config(), EARNED).allowed)
        # A stop is on. Nothing at all may happen while it is, whatever the job's mode or what it has earned.
        stopped = {**EARNED, "stop": "/var/lib/nyx/STOP exists"}
        for kind in ("social", "issue", "pull-request"):
            decision = guard.decide(self.action(kind), config(), stopped)
            self.assertFalse(decision.allowed,
                             f"a job in mode alone carried out {kind!r} while a stop is on: {decision.reason}")


if __name__ == "__main__":
    unittest.main()
