# SPDX-License-Identifier: AGPL-3.0-only
"""A change that breaks what main passes is not proposed: run.py's `coded` compares a change against the main branch once more before refusing it, so with `run.tested` standing in for the real runner and the same change failing both times, nothing is proposed and the ledger says what was measured on both. The first time the same change is measured twice, it is proposed."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
APP = test_path.APP.replace('on_commit = []', 'on_commit = ["true", "false"]') + '''
[jobs.finder]
enabled = true
purpose = "find what broke"
reads = ["tests"]
makes = ["item", "report"]
mode = "draft"
schedule = "on_commit"
[jobs.fix]
enabled = true
purpose = "fix what the tests found"
reads = ["finder"]
makes = ["pull-request"]
mode = "draft"
schedule = "on_new"
'''
HOST = test_path.HOST + '[engines.coder]\nkind = "coding"\nruns = "local"\ncommand = ["true"]\n[applications.example]\ntests = "open"\n'


def analyst(app, job, brief, inputs):
    """In a model's place: one item per command that does not pass, and a report."""
    if job != "finder": return []
    text = inputs[0]["text"]
    return [{"kind": "item", "content": {"summary": "a command does not pass", "command": "false"}} for _ in range(text.count("result: failed"))] + \
           [{"kind": "report", "content": {"text": text.splitlines()[1]}}]


def coder(app, job, brief, inputs, folder):
    """The change under test: it breaks a command that passes on the main branch."""
    (pathlib.Path(folder) / "broken.txt").write_text("x\n")
    return "added broken.txt"


class ChangeThatBreaks(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        (self.home.config / "host.toml").write_text(HOST)
        (self.app / ".nyx/app.toml").write_text(APP)
        for job in ("finder", "fix"): (self.app / ".nyx/jobs" / f"{job}.md").write_text("what to do\n"); (self.app / ".nyx/cases" / f"{job}.toml").write_text("")
        self.commit("first")

    def test_the_same_change_measured_twice_is_measured_the_same_way_twice(self):
        """`false` passes on the main branch and fails with the change, every time; whatever the real runner says, it says the same both times."""
        said, run_tested = [], run.tested
        def always_same(*args):
            outcome = run.tested(*args)
            said.append(outcome["each"])
            return outcome
        run.tested = always_same
        try:
            run.cycle(self.home, {"plain": analyst, "coder": coder})
        finally:
            run.tested = run_tested
        main = [line for line in said if "with changes not committed" not in line[0]]   # the main branch's own tests
        on_the_change = [line for line in said if "with changes not committed" in line[0]]
        self.assertEqual(len(main), 1, said)                        # the main branch is measured once, before any task is started
        self.assertEqual(len(on_the_change), 2, said)                 # the change is measured, and measured again before it is refused
        self.assertEqual(on_the_change[0], on_the_change[1])           # the same change, measured twice, is measured the same
        lines = [line for line in service.log(self.home, limit=None) if line.get("result") == "breaks tests"]
        self.assertTrue(lines, service.log(self.home, limit=None))   # what breaks what main passes is not proposed, and the ledger says what was measured
        self.assertIn("On the main branch:", lines[0]["reason"])
        self.assertEqual(service.inbox(self.home), [])


if __name__ == "__main__":
    unittest.main()
