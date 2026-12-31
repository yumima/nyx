# SPDX-License-Identifier: AGPL-3.0-only
"""What the page and the inbox say of a job and its work is what the record holds."""
import json, pathlib, sys, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service, suggest, ui
import test_needs, test_path, test_withdraw
from test_one_application import Two

Base = type("Base", (test_withdraw.Base,), {name: value for name, value in vars(test_withdraw.Withdraw).items() if not name.startswith("test_")})


def idle(app, job, brief, inputs, folder): return "nothing to do"


class AskedAgainThenHeldBack(Base):
    def test_one_asked_for_again_is_taken_up_also_when_what_its_run_made_is_forgotten_after_the_asking(self):
        first, second = self.planned(two=True); self.build(); (pull,) = self.pulls()
        st = self.home.state(); self.addCleanup(st.db.close)
        st.set_item(pull["id"], run.DONE, "merged")   # what the second comes after is in the main branch
        self.build(idle)   # so the second is taken up, and no change comes of it
        self.assertEqual([one["id"] for one in service.needs(self.home) if one.get("nothing")], [second])
        self.assertEqual(service.again(self.home, second, "the-owner"), {"result": "done", "reason": "build takes it up at its next run"})
        st.forget(9e12)   # the 90 days of the run that made both end between the asking and the job's next run
        self.build()
        self.assertEqual([one["content"]["for"] for one in self.pulls()], [first, second], "the plan asked for again was not taken up at the job's next run")


class AskedWhileItsJobRuns(Two):
    def test_an_asking_made_after_the_run_began_is_waiting_and_not_working(self):
        self.settings(lambda text: text.replace('reads = ["code"]', 'reads = ["code", "owner"]'))   # the second application's jobs take what the owner asks
        states = lambda: {one["text"]: one["state"] for one in service.asks(self.home, app="another")}
        self.assertEqual(service.ask(self.home, "another", "notes", "the first", "the-owner")["result"], "asked")
        self.assertEqual(states(), {"the first": "waiting"})
        with run.noted(self.home, "another", "notes"):   # the job is at work from here on, as a cycle notes it
            self.assertEqual(states(), {"the first": "working"})
            self.assertEqual(service.ask(self.home, "another", "notes", "the second", "the-owner")["result"], "asked")
            self.assertEqual(states(), {"the first": "working", "the second": "waiting"})
    def test_one_the_run_read_all_the_same_is_working_until_it_ends(self):
        self.settings(lambda text: text.replace('reads = ["code"]', 'reads = ["code", "owner"]')); seen = {}; real = run.sense
        states = lambda: {one["text"]: one["state"] for one in service.asks(self.home, app="another")}
        def sense(application, home, job, *given, **named):   # asked after the run began, and before it read what was asked
            if application.config["name"] == "another" and job == "notes": service.ask(home, "another", "notes", "just in time", "the-owner")
            return real(application, home, job, *given, **named)
        def engine(app, job, instructions, inputs):
            if (app, job) == ("another", "notes") and not seen:   # the first of its turns is the asking's
                service.ask(self.home, app, job, "too late", "the-owner"); seen.update(states())
            return []
        with unittest.mock.patch.object(run, "sense", sense): run.cycle(self.home, {"plain": engine}, app="another")
        self.assertEqual(seen, {"just in time": "working", "too late": "waiting"})
        self.assertEqual(states()["too late"], "waiting")


GUARDED = "It touches the guard, the limits or .nyx, or what else guards the application."


class GuardNamedWithoutSpaces(test_needs.Kept):
    def beside(self, id, spec):
        item = self.keep(id, "item", {"title": f"plan {id}", "files": ["a.py"], "spec": spec}, run.WAITING, job="notes")
        application = run.applications(self.home)["example"]
        return self.record(lambda st: suggest.careful(self.home, st, application, item))

    def test_a_guarded_path_is_noted_whatever_letters_stand_around_it(self):
        self.assertEqual(self.beside("p1", "Then change guard.py too."), [GUARDED])   # with spaces around it, it is noted
        self.assertEqual(self.beside("p2", "Then change a.py too."), [])
        for id, spec in (("p3", "然后修改guard.py的规则。"), ("p4", "然后修改.nyx/app.toml的设置。")):
            with self.subTest(spec=spec):
                self.assertEqual(self.beside(id, spec), [GUARDED])


class MergeCountsForAnotherQuestion(test_needs.Kept):
    def test_a_merge_is_no_answer_to_what_was_asked_before_the_change_was_open(self):
        (self.home.config / "host.toml").write_text(test_path.HOST + '[engines.wise]\nkind = "model"\nruns = "local"\nstrong = true\n')
        self.settings(more='[code_host]\nconnector = "github"\n'); self.pull("1")
        commit = run.git(self.app, "rev-parse", "nyx/fix-1")
        self.record(lambda st: st.db.execute("update items set content = json_set(content, '$.commit', ?) where id = '1'", (commit,)))

        # it can't be opened until a setting is written, and to that question a no is suggested
        item = service.item(self.home, "1"); before = self.need_as(item)
        self.assertIn("can't be opened at the code host until", before["ask"]); self.assertEqual(self.labels(before), ["In host.toml", "Reject"])
        words = json.dumps({"answer": "2", "why": "It can't be opened.", "wrong_if": "the setting is written", "missing": ""})
        row = suggest.make(self.home, item, run.applications(self.home), {"wise": types.SimpleNamespace(ask=lambda system, turns: words)})
        self.assertEqual((row["came"], row["label"]), ("suggested", "Reject"))

        # it is opened: the question is another one now, and nothing was suggested for it
        self.record(lambda st: st.set_item("1", run.HELD, "open for the authority", test_needs.PULL))
        item = service.item(self.home, "1"); after = self.need_as(item)
        self.assertIn("Review this change and merge it at", after["ask"])
        self.assertIsNone(self.record(lambda st: st.suggestion("1", suggest.mark(st, item, after))))

        # the owner merges it
        self.git("merge", "-q", "--ff-only", "nyx/fix-1"); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.assertEqual(self.record(lambda st: run.carry(self.home, st, run.applications(self.home)["example"], st.item("1"))[0]), run.DONE)
        self.assertEqual(self.record(suggest.agreement), {}, "the merge was counted as the owner's answer to another question")


Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests


class Agents(Fixture):
    def test_a_run_that_an_error_ended_broke_off_and_is_never_called_failed(self):
        (self.home.config / "host.toml").write_text('owner = "the-owner"\n[engines.plain]\nkind = "model"\nruns = "local"\nurl = "http://127.0.0.1:11435"\nmodel = "m"\n')
        def broken(app, job, *a): raise TimeoutError("no answer")
        happened = run.cycle(self.home, {"plain": broken})   # the engine fails: no run does its work
        self.assertTrue(all(what.startswith("skipped") for _, _, what in happened), happened)
        self.assertIn("skipped", service.log(self.home, limit=None)[-1]["result"])   # the ledger itself says skipped
        shown = {one["job"]: one["state"] for one in service.agents(self.home)}
        self.assertNotEqual(shown["notes"], "failed"); self.assertNotEqual(shown["post"], "failed")
        self.assertEqual((shown["notes"], shown["post"]), ("broke off", "broke off"))


class System(Fixture):
    def test_a_nyx_that_never_ran_a_cycle_shows_never_and_not_a_date(self):
        self.assertEqual(service.topology(self.home, 1234)["nyx"]["last"], 0)   # no run yet: 0 stands for none, not for a moment
        self.assertIn("never", ui.system(service.topology(self.home, 1234)))
        self.assertNotIn("1970", ui.system(service.topology(self.home, 1234)))


class WaitingChangeToldAsHeldAfterItsMerge(test_needs.Kept):
    def before_its_merge(self):
        """The question and the labels of its answers, as `run.answered` asks for them when a change was merged."""
        apps = run.applications(self.home)
        found = self.record(lambda st: service.answerable(self.home, st, st.item("1"), apps, {"before its merge": True}))
        return found["ask"], self.labels(found)

    def test_a_change_that_waited_for_a_yes_is_told_of_as_it_stood(self):
        self.pull("1", run.WAITING)   # no code host is named, and it has no yes yet
        commit = run.git(self.app, "rev-parse", "nyx/fix-1")
        self.record(lambda st: st.db.execute("update items set content = json_set(content, '$.commit', ?) where id = '1'", (commit,)))
        stood = self.before_its_merge()
        self.assertEqual(stood, ("Go on with this change? No code host is named for it.", ["Approve", "Reject"]))

        # the owner merges it by hand, and nothing else changes: its item still waits
        self.git("merge", "-q", "--ff-only", "nyx/fix-1"); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.assertTrue(run.merged(run.applications(self.home)["example"], commit))
        self.assertEqual(self.record(lambda st: st.item("1")["status"]), run.WAITING)
        self.assertEqual(self.before_its_merge(), stood, "a merged change is told of with another question than the one that stood before its merge")


if __name__ == "__main__":
    unittest.main()
