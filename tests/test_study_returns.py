# SPDX-License-Identifier: AGPL-3.0-only
"""A study names the faults that came back in three or more changes of a job, from what people said and all that reviews found, and proposes one lesson against the first; only a model on this computer reads them."""
import contextlib, html, io, json, os, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, cases, engines, nyx, run, service, session, ui
import test_flow
import test_reviewed_before
from test_reviewed_before import CRITIC, FINDING, WISE, found

Fixture = type("Fixture", (test_reviewed_before.Fixture,), {name: value for name, value in vars(test_reviewed_before.ReviewedBefore).items() if not name.startswith("test_") and name != "setUp"})
LESSON = "Ask for an empty tank in the tests."
FAR = '[engines.far]\nkind = "model"\nruns = "outside"\nmonthly_cap = 50\n'
DATA = "\n[data]\ncode_may_leave = true\nbusiness_data_may_leave = true\n"


def kinds(**named): return [{"kind": "item", "content": {"kinds": [{"name": name.replace("_", " "), "changes": changes} for name, changes in named.items()]}}]


class Studied(Fixture):
    """An application whose job `fix` is read by `critic`, with changes put on record and a made-up model that reads them."""
    def setUp(self):
        super().setUp(); self.coded, self.given, self.asked = [], [], []; settings = self.app / ".nyx/app.toml"
        settings.write_text(settings.read_text().replace('reads = ["finder"]\nmakes = ["pull-request"]\n', 'reads = ["finder"]\nmakes = ["pull-request"]\nreviewed_by = "critic"\n') + CRITIC); (self.app / ".nyx/jobs/critic.md").write_text("look closely\n"); (self.app / ".nyx/cases/critic.toml").write_text(""); self.host(test_flow.HOST + WISE); self.commit("a critic")
    def change(self, id, why="", verdict="wrong", lines=None, marks="", job="fix", held=False):
        st = self.home.state(); st.add_item(id, "example", job, "pull-request", {"title": f"about {id}"}, marks); st.set_item(id, run.DONE, "merged")
        if lines is not None: st.note(id, "found", lines); st.note(id, "read", {"whole": True, "held": held})
        if why: st.judge(id, verdict, "the-owner", why)
        st.db.close()
    def four(self, job="fix"):
        """Four changes: two with a person's reason, two with what a review found in them."""
        self.change("a-change", "forgets the penguins", job=job); self.change("b-change", "no penguins again", job=job); self.change("c-change", lines=["- x.py: no penguins; with: an empty tank"], job=job); self.change("d-change", lines=["- y.py: too slow; with: many", "- y.py: penguins; with: none"], job=job)
    def model(self, *answers):
        """In the place of the model that reads: it keeps what it is asked and answers by turn; one that is an error is raised, one that can be called is."""
        def engine(app, job, brief, inputs):
            self.asked.append((brief, inputs)); answer = answers[min(len(self.asked), len(answers)) - 1]
            answer = answer() if callable(answer) else answer
            if isinstance(answer, Exception): raise answer
            return answer
        return engine
    def study(self, *answers, job="fix", others=None, **more): self.asked.clear(); return service.study(self.home, "example", job, {"plain": self.model(*answers), **(others or {})}, **more)
    def lessons(self): return [one for one in service.lessons(self.home) if one["verdict"] == "advice"]
    def noted(self, id, name):
        st = self.home.state()
        try: return st.noted(id, name)
        finally: st.db.close()
    def box(self, job="fix"): return service.detail(self.home, "example", f"job/{job}")
    TOLD = [{"kind": "item", "content": {"text": LESSON}}]
    THREE = kinds(forgets_the_penguins=["a-change", "b-change", "c-change"])
    def page(self): return html.unescape(ui.boxed(self.box()))
    def views(self):
        """What each place that lists lessons shows: the terminal, the session, the job's page, the API."""
        out, said = io.StringIO(), []; session.Session(self.home, None, said.append, lambda app, job: []).line("/lessons")
        with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): nyx.main(["lessons"])
        return [out.getvalue(), "\n".join(said), self.page(), json.dumps(api.answer(self.home, "/lessons", {}), ensure_ascii=False)]


class Returns(Studied):
    def test_what_every_review_of_a_change_found_is_kept_with_it_also_what_was_mended(self):
        line = f"- fixed.txt, line 1: {FINDING['wrong']}; with: {FINDING['input']}"
        for answers, kept, whole in (((found(FINDING), found()), [line], True), ((found(),), [], True), ((found(FINDING),), [line] * (nyx.REVISIONS + 1), True), ((engines.Failed("it gave up"),), None, None), ((found(FINDING), engines.Failed("it gave up")), [line], False), ((found(*[FINDING] * (run.FOUND + 1)), found()), [line] * run.FOUND, False)):
            with self.subTest(kept=kept, asked=len(answers)):
                self.setUp(); pull = self.proposed(self.wise(*answers)); self.assertEqual(self.noted(pull["id"], "found"), kept); self.assertEqual(self.noted(pull["id"], "read"), None if kept is None else {"whole": whole, "held": False}); self.assertNotIn(FINDING["wrong"], self.home.ledger.read_text())
    def test_a_review_that_was_shown_a_part_is_kept_as_one_of_a_part(self):
        reader = self.wise(found()); reader.room = 800; pull = self.proposed(reader); self.assertIn("Reviewed only in part", pull["content"]["summary"]); self.assertEqual((self.noted(pull["id"], "found"), self.noted(pull["id"], "read")), ([], {"whole": False, "held": False}))
    def test_it_is_kept_with_the_findings_whether_their_reviewer_was_told_what_stays_here(self):
        near, far, private, free = test_flow.HOST + WISE, test_flow.HOST + WISE.replace('runs = "local"', 'runs = "outside"\nmonthly_cap = 50'), "the owner's own words\n", "nothing is told"
        for name, host, notes, marks, held in ((free, near, "", None, False), ("notes", near, private, None, True), ("notes, and it runs outside", far, private, None, False), ("a lesson that may leave", near, "", "", False), ("a lesson that stays", near, "", "U", True)):
            with self.subTest(name):
                self.setUp(); self.settings("[jobs.critic]", DATA + "[jobs.critic]"); self.host(host); self.home.notes_file.write_text(notes) if notes else None
                if marks is not None: st = self.home.state(); st.add_item("judged", "example", "critic", "item", {"title": "x"}, marks); st.set_item("judged", run.REJECTED, "judged"); st.lesson_proposed("judged", "example", "critic", "wrong", "say why", "the-owner", run.instructed(run.applications(self.home)["example"], "critic")); st.lesson_decided("judged", "told", "the-owner"); st.db.close()
                pull = self.proposed(self.wise(found(FINDING), found())); self.assertEqual(self.noted(pull["id"], "read"), {"whole": True, "held": held})
    def test_a_reviewer_is_told_what_stays_here_only_where_its_findings_can_not_leave(self):
        near, held, words = test_flow.HOST + WISE, "the owner's own words", "never what strangers wrote"
        outside = lambda name, kind, more="": f'[engines.{name}]\nkind = "{kind}"\nruns = "outside"\nmonthly_cap = 50\n{more}'
        grant = lambda host, lines: host.replace("[applications.example]\n", f"[applications.example]\n{lines}\n"); named = 'engines = {fix = "coder"}'
        coder, strong, hub = outside("far", "coding", 'command = ["true"]\n'), outside("master", "model", "strong = true\n"), '[code_host]\nconnector = "{}"\n'
        key, near = '[code_host]\nconnector = "github"\nsecret = "hub"\n[secrets]\nhub = "signs in"\n', near; local = 'web = "http://127.0.0.1:9"\napi = "http://127.0.0.1:9"'
        for name, host, settings, told in (("all of it is here", near, "", True), ("the maker outside", near.replace('[engines.coder]\nkind = "coding"\nruns = "local"', '[engines.coder]\nkind = "coding"\nruns = "outside"\nmonthly_cap = 50'), "", False),
                                           ("one behind it outside", grant(near, f'{named}\nspare = {{fix = "far"}}') + coder, "", False), ("none is named, and one outside is listed", near + coder, "", False), ("one outside is listed, and another named", grant(near, named) + coder, "", True),
                                           ("a strong one outside that suggests", grant(near, named) + strong, "", False), ("a chief here", grant(near, f'{named}\nchief = "wise"') + strong, "", True), ("a chief outside", grant(near, f'{named}\nchief = "master"') + strong, "", False),
                                           ("a chief outside that is only asked", grant(near, f'{named}\nchief = "far"\napproval = "owner"') + coder, "", False),
                                           ("a code host", near, hub.format("github"), False), ("a plain remote", near, hub.format("git"), False), ("a code host here", grant(near, local), key, True), ("one here without a key, which gh asks elsewhere", grant(near, local), hub.format("github"), False), ("only half of it here", grant(near, local.splitlines()[0]), key, False)):
            with self.subTest(name):
                self.setUp(); self.settings("[jobs.critic]", DATA + settings + "[jobs.critic]"); self.host(host); self.home.notes_file.write_text(held + "\n"); application, st = run.applications(self.home)["example"], self.home.state(); self.addCleanup(st.db.close); self.assertEqual((application.problems, self.home.host() is None), ([], False))
                for source, marks, text in (("free", "", "say why"), ("stays", "U", words)): st.add_item(source, "example", "critic", "item", {"title": "x"}, marks); st.lesson_proposed(source, "example", "critic", "wrong", text, "the-owner", run.instructed(application, "critic")); st.lesson_decided(source, "told", "the-owner")
                findings, _, why, kept = run.asked_to_review(self.home, st, application, "fix", {"id": "t", "text": "a task"}, {"commit": run.git(application.path, "rev-parse", application.ref), "checked": "", "ran": ""}, {"wise": self.wise(found())}, self.home.host(), "coder")
                self.assertEqual((findings, why, kept), ([], "", {"whole": True, "held": told})); brief = self.given[0][0]; self.assertEqual((held in brief, words in brief, "say why" in brief), (told, told, True))
                (line,) = [line for line in service.log(self.home, limit=None) if line.get("stage") == "review"]; self.assertEqual((line["result"], line.get("reason", "")), ("done", "" if told else "not told the owner's notes and 1 lesson(s) that stay here: its findings can leave this computer"))
        self.setUp(); self.host(near); application, listed = run.applications(self.home)["example"], self.home.host(); self.assertEqual([run.findings_stay(listed, application, "fix", maker) for maker in ("coder", None, "one nobody listed")], [True, True, False]); self.assertEqual([run.findings_stay(host, application, "fix") for host in (None, {}, {"engines": {}})], [False] * 3)   # what can't be told is not taken to stay
    def asks(self, host=None, chosen="coder", job="fix", room=None, application=None, **outcome):
        """One review of the main branch's own commit: (what came of it, what the reviewer was told)."""
        application, st, reader = application or run.applications(self.home)["example"], self.home.state(), self.wise(found()); self.given = []
        if room: reader.room = room
        try: came = run.asked_to_review(self.home, st, application, job, {"id": "t", "text": outcome.pop("text", "a task")}, {"commit": run.git(application.path, "rev-parse", application.ref), "checked": "", "ran": "", **outcome}, {"wise": reader}, host or self.home.host(), chosen)
        finally: st.db.close()
        return came, self.given[0][0]
    def held(self, source="stays", job="critic", text="HELD LESSON", marks="U"):
        st = self.home.state(); st.add_item(source, "example", job, "item", {"title": "x"}, marks); st.set_item(source, run.REJECTED, "judged"); st.lesson_proposed(source, "example", job, "wrong", text, "the-owner", run.instructed(run.applications(self.home)["example"], job)); st.lesson_decided(source, "told", "the-owner"); st.db.close()
    FAR = '[engines.far]\nkind = "coding"\nruns = "outside"\nmonthly_cap = 50\ncommand = ["true"]\n'
    def named(self, more="", far=""): return (test_flow.HOST + WISE).replace("[applications.example]\n", f"[applications.example]\nengines = {{fix = \"coder\"{more}}}\n{far}") + (self.FAR if more or far else "")
    def test_both_the_settings_it_began_with_and_those_of_now_must_keep_the_findings_here(self):
        behind = 'spare = {fix = "far"}\n'
        for name, began, now, app, told in (("neither leaves", "", "", "", True), ("one put behind since", "", behind, "", False), ("one taken away since", behind, "", "", False), ("a code host named since", "", "", '[code_host]\nconnector = "github"\n', False)):
            with self.subTest(name):
                self.setUp(); self.settings("[jobs.critic]", DATA + "[jobs.critic]"); self.home.notes_file.write_text("OWN NOTE\n"); self.host(self.named(far=began)); host, application = self.home.host(), run.applications(self.home)["example"]
                self.host(self.named(far=now)); self.settings("[jobs.critic]", app + "[jobs.critic]") if app else None; self.assertEqual("OWN NOTE" in self.asks(host, application=application)[1], told)
    def test_a_review_whose_task_or_test_output_was_cut_is_not_whole(self):
        for name, given, whole in (("all of it", {}, True), ("the task", {"text": "x" * 9000}, False), ("what the tests said", {"checked": "x" * 9000}, False), ("their output", {"ran": "x" * 9000}, False), ("no room for their output", {"checked": "x" * 800, "ran": "x" * 800}, False)):
            with self.subTest(name): (_, _, why, read), _ = self.asks(room=9000, **given); self.assertEqual((why, read["whole"]), ("", whole))
    def test_of_two_jobs_whose_changes_it_reads_the_one_whose_findings_leave_is_named(self):
        path = self.app / ".nyx/app.toml"; whole = path.read_text(); at = whole.index("[jobs.fix]"); end = whole.find("\n[", at + 5)
        path.write_text(whole.replace('reads = ["fix"]', 'reads = ["fix", "mender"]') + "\n" + whole[at:end if end > 0 else None].replace("[jobs.fix]", "[jobs.mender]") + "\n"); (self.app / ".nyx/jobs/mender.md").write_text("mend\n"); (self.app / ".nyx/cases/mender.toml").write_text("")
        self.settings("[jobs.critic]", DATA + "[jobs.critic]"); self.host(self.named(', mender = "far"')); self.assertEqual(run.applications(self.home)["example"].problems, []); self.held()
        self.assertEqual([("HELD LESSON" in self.asks(job=job, chosen=by)[1]) for job, by in (("fix", "coder"), ("mender", "far"))], [True, False])
        ready = unittest.mock.patch.object(engines, "available", lambda host, home=None: {name: self.coder() for name in host["engines"]}); ready.start(); self.addCleanup(ready.stop)
        words = "what this job finds in a change of mender can leave this computer, so no engine is told this lesson to read one of mender"; (one,) = service.lessons(self.home); self.assertEqual((one["open"], one["reaches"]), (["mender"], ["wise"])); self.assertIn(words, one["reach"])
        for view in (*self.views()[:2], html.unescape(ui.boxed(self.box("critic"))), self.views()[3], service.lesson(self.home, "stays", "tell", "the-owner")["reason"]): self.assertIn(words, view)
        self.host(self.named(', mender = "far"').replace('{fix = "coder"', '{fix = "far"')); (one,) = service.lessons(self.home); self.assertEqual((one["open"], one["reaches"]), (["fix", "mender"], []))
    def test_a_critic_is_graded_and_compared_with_what_it_is_told_at_work(self):
        (self.app / ".nyx/cases/critic.toml").write_text("".join(f'[[case]]\ninput = "change {n}"\ncontains = ["short"]\n\n' for n in range(8))); self.settings("[jobs.critic]", DATA + "[jobs.critic]"); self.home.notes_file.write_text("OWN NOTE\n"); self.held(); self.held("free", text="FREE LESSON", marks=""); briefs = []
        def reads(app, job, brief, inputs): briefs.append(brief); return [{"kind": "report", "content": {"text": "short"}}]
        def command(*words):
            out = io.StringIO(); briefs.clear()
            with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), unittest.mock.patch.object(engines, "available", lambda host, home=None: {"wise": reads}): nyx.main([words[0], str(self.app), *words[1:]])
            return out.getvalue(), {(name in brief) for brief in briefs for name in ("OWN NOTE", "HELD LESSON")}, {"FREE LESSON" in brief for brief in briefs}
        (self.root / "other.md").write_text("look anew\n")
        for far, stays in (("", True), ('spare = {fix = "far"}\n', False)):
            with self.subTest(stays=stays):
                self.host(self.named(far=far))
                for words in (("cases",), ("compare", "critic", str(self.root / "other.md"))): self.assertEqual(command(*words)[1:], ({stays}, {True}), words)
                for words in (("cases", "--lesson", "stays"), ("compare", "critic", "--lesson", "stays")): said, told, _ = command(*words); self.assertEqual((bool(told), f"skipped" in said and f"{run.NEVER_TOLD}: it was learned from something made of strangers' words" in said), (stays, not stays), said)
                self.assertEqual(command("cases", "--lesson", "free")[1], {stays})
                st, application = self.home.state(), run.applications(self.home)["example"]; before = run.marked(self.home, st, application, "critic"); self.home.notes_file.write_text("OWN NOTE\nanother\n"); self.assertEqual(run.marked(self.home, st, application, "critic") != before, stays); st.db.close(); self.home.notes_file.write_text("OWN NOTE\n")   # the version of a job goes by what it is told
                asked = []
                def compare(config, files, job, engine, instructions, taught, make=None): asked.append("".join(taught)); return {"result": "not better", "reason": "the same"}
                for n in range(3): self.change(f"{n}-{stays}-change", "bad", job="critic", marks="U")
                with unittest.mock.patch.object(cases, "compare", compare): said = "\n".join(self.study(kinds(penguins=[f"{n}-{stays}-change"[:8] for n in range(3)]), [{"kind": "item", "content": {"text": f"Look twice {stays}."}}], job="critic", others={"wise": reads}))
                self.assertEqual(({name in text for text in asked for name in ("OWN NOTE",)}, any("HELD LESSON" in text for text in asked), any("Look twice" in text for text in asked), len(asked)), ({stays}, stays, stays, 3 if stays else 1), said)
                self.assertEqual((f"not tested: {run.NEVER_TOLD}: " in said, f"1 lesson(s) that stay here were not held against the job without them: {run.NEVER_TOLD}" in said), (not stays, not stays), said)
    def test_a_lesson_from_findings_whose_reviewer_was_told_what_stays_here_stays_too(self):
        for name, held, why in (("told none", False, ""), ("told some", True, "it was learned from findings whose reviewer was told the owner's notes, or a lesson that stays here"), ("not known", None, "whether the reviewers it was learned from were told something that stays here is not known")):
            with self.subTest(name):
                self.setUp(); self.four(); self.change("e-change", lines=["- z.py: slow; with: many"], held=held); self.study(self.THREE, self.TOLD); (one,) = self.lessons(); self.assertEqual(one["stays"], why)   # not of its fault, and shown all the same
        st = self.home.state(); st.db.execute("delete from steps where name = 'read'"); st.db.close(); self.assertEqual(self.lessons()[0]["stays"], why)
        with self.subTest("a change from before this was kept"): self.setUp(); self.four(); st = self.home.state(); st.db.execute("delete from steps where name = 'read'"); st.db.close(); self.study(self.THREE, self.TOLD); self.assertEqual(self.lessons()[0]["stays"], why)
        with self.subTest("people's own reasons need no reviewer"): self.setUp(); [self.change(id, "forgets the penguins") for id in ("a-change", "b-change", "c-change")]; self.study(self.THREE, self.TOLD); self.assertEqual(self.lessons()[0]["stays"], "")
        with self.subTest("the findings are kept no longer"): self.setUp(); self.four(); self.study(self.THREE, self.TOLD); st = self.home.state(); st.db.execute("delete from steps where name in ('from', 'held')"); st.db.close(); self.assertEqual(self.lessons()[0]["stays"], "what it was learned from is not known")
    def test_a_kind_is_named_only_with_three_changes_that_were_shown_and_the_most_frequent_gets_the_lesson(self):
        self.four(); answer = kinds(zoo=["a-change", "b-change", "c-change"], few=["a-change", "b-change"], strange=["a-change", "b-change", "never-shown"], same=["a-change"] * 3, penguins=["a-change", "b-change", "c-change", "d-change", "d-change"], **{"ask me@" + "example.org": ["a-change", "b-change", "c-change"], "x" * 121: ["a-change", "b-change", "c-change"]})
        answer[0]["content"]["kinds"] += ["no table", {"name": 7, "changes": []}, {"name": "zoo", "changes": ["a-change", "b-change", "c-change", "d-change"]}, {"name": "odd", "changes": [[], {}, None]}]
        said = self.study(answer, self.TOLD); self.assertEqual(said[:2], ["came back in 4 changes: penguins (a-change, b-change, c-change, d-change)", "came back in 3 changes: zoo (a-change, b-change, c-change)"]); self.assertIn(f": {LESSON}", said[2]); self.assertEqual(len(said), 4)
        self.assertEqual([one["id"] for one in self.asked[0][1]], ["instructions", "d-change", "c-change", "b-change", "a-change"]); self.assertEqual({one["text"] for one in self.asked[0][1][1:3]}, {"- x.py: no penguins; with: an empty tank", "- y.py: too slow; with: many\n- y.py: penguins; with: none"}); self.assertEqual(self.asked[1][1][1], {"id": "fault", "text": "penguins"})
        (one,) = self.lessons(); self.assertEqual((one["state"], one["tested"]), ("proposed", "")); self.assertEqual(self.noted(one["source"], "fault"), {"kind": "penguins", "changes": ["a-change", "b-change", "c-change", "d-change"]}); self.assertEqual(self.noted(one["source"], "from"), ["d-change", "c-change", "b-change", "a-change"])
    def test_without_a_fault_that_returns_nothing_is_proposed(self):
        self.change("a-change", "bad"); self.change("b-change", "bad"); self.change("empty", lines=[]); self.assertEqual(self.study(self.THREE), ["no fault that returns: 2 of its changes have a reason or a finding, and it takes 3"]); self.assertEqual(self.asked, []); self.assertIsNone(self.box()["returns"])
        for id in ("c-change", "d-change"): self.change(id, "well done", "right")
        for answer in ([], [{"kind": "item", "content": {"text": "x"}}], "words", None, [{"kind": "item", "content": {"kinds": "all"}}]): self.assertEqual(self.study(answer), ["no lesson proposed: the answer was not in the form asked for"], answer)
        self.assertEqual(self.study(kinds()), ["no fault came back in 3 or more of the 4 changes looked at"]); self.assertEqual(len(self.asked), 1); self.assertEqual(self.lessons(), []); self.assertIn("No fault came back in 3 or more of them.", self.page())
    def test_what_a_lesson_may_not_be_is_refused(self):
        self.four()
        for text, why in (("x" * 401, "longer than 400 letters"), ("write to someone@" + "example.org", "holds an email address"), ("", "found nothing general")): self.assertIn(why, self.study(self.THREE, [{"kind": "item", "content": {"text": text}}])[-1]); self.assertEqual(self.lessons(), [])
        self.study(self.THREE, self.TOLD); self.assertIn("the job has it already", self.study(self.THREE, self.TOLD)[-1]); self.assertEqual(len(self.lessons()), 1)
    def test_only_a_model_on_this_computer_reads_and_what_can_not_be_tried_says_so_and_is_never_told(self):
        self.settings("[jobs.critic]", DATA + "[jobs.critic]"); self.four(); never = lambda *any, **more: self.fail("an engine outside was asked")
        hosts = {"a coding task": test_flow.HOST, "outside this computer": test_flow.HOST.replace('[engines.coder]\nkind = "coding"\nruns = "local"', '[engines.coder]\nkind = "coding"\nruns = "outside"\nmonthly_cap = 50')}
        for why, host in hosts.items():
            with self.subTest(why):
                self.host(host + FAR); st = self.home.state(); st.db.execute("delete from lessons"); st.db.close()
                with unittest.mock.patch.object(cases, "compare", never): said = self.study(self.THREE, self.TOLD, others={"far": never, "coder": never})
                self.assertEqual(len(self.asked), 2); self.assertIn("not tested: ", said[-1]); self.assertIn(why, said[-1]); self.assertEqual("nyx compare" in said[-1], why == "a coding task"); self.assertIn("it is not told without a clear win", said[-1])
                (one,) = self.lessons(); refused = service.lesson(self.home, one["source"], "tell", "the-owner"); self.assertEqual(refused["result"], run.REFUSED); self.assertIn("not tested", refused["reason"])
        self.host('owner = "the-owner"\n' + FAR); (said,) = service.study(self.home, "example", "fix", {"far": never}); self.assertTrue(said.startswith("skipped: ")); self.assertIn("a study is read by a model on this computer alone", said)
    def test_told_lessons_of_a_job_that_can_not_be_tried_are_said_not_to_be_held_against_it(self):
        self.four(); self.change("e-change"); application, st = run.applications(self.home)["example"], self.home.state(); st.lesson_proposed("e-change", "example", "fix", "wrong", "say why", "the-owner", run.instructed(application, "fix")); st.lesson_decided("e-change", "told", "the-owner"); st.db.close()
        with unittest.mock.patch.object(cases, "compare", side_effect=AssertionError): self.assertIn("the lessons it is told were not held against the job without them: each try", self.study(kinds(), others={"coder": self.fail})[-1])
    def test_a_stop_ends_it_before_the_next_asking_and_keeps_what_was_found(self):
        self.four(); said = self.study(lambda: service.stop(self.home, "the-owner") and self.THREE, self.TOLD)
        self.assertEqual(len(self.asked), 1); self.assertTrue(said[0].startswith("came back in 3")); self.assertTrue(said[-1].startswith("stopped: ")); self.assertEqual(self.lessons(), []); self.assertEqual(len(self.box()["returns"]["kinds"]), 1)
        self.assertTrue(self.study(self.THREE)[0].startswith("skipped: ")); self.assertEqual(self.asked, [])
    def test_a_model_that_fails_is_said_and_what_was_found_is_kept(self):
        self.four(); self.assertEqual(self.study(engines.Failed("it gave up")), ["no lesson proposed: the engine gave no answer (Failed)"]); self.assertIsNone(self.box()["returns"])
        said = self.study(self.THREE, engines.Failed("it gave up")); self.assertEqual(said[1:], ["no lesson proposed: the engine gave no answer (Failed)"]); self.assertEqual(self.lessons(), []); self.assertEqual(len(self.box()["returns"]["kinds"]), 1)
    def test_unasked_it_looks_once_a_week_and_only_where_something_is_new(self):
        self.assertEqual(self.study(kinds(), unasked=True), []); self.four(); self.assertEqual(len(self.study(kinds(), unasked=True)), 1); self.change("e-change", lines=[]); self.assertEqual(self.study(kinds(), unasked=True), [])   # within the week
        old = lambda what: (st := self.home.state()).db.execute(what, (time.time() - 8 * 86400,)) and st.db.close()
        old("update started set at = ?"); self.assertEqual(len(self.study(kinds(), unasked=True)), 1)   # a review came after it, one that found nothing
        old("update started set at = ?"); old("update items set made = ? - 9"); old("update verdicts set at = ? - 9"); self.assertEqual(self.study(kinds(), unasked=True), [])
        st = self.home.state(); st.judge("a-change", "wrong", "the-owner", "again"); st.db.close(); self.assertEqual(len(self.study(kinds(), unasked=True)), 1)
    def test_it_is_shown_no_more_than_it_has_room_for(self):
        for n in range(45): self.change(f"n{n:02}-item", "x" * 3000)
        reader = self.model(kinds()); reader.room = 9000; service.study(self.home, "example", "fix", {"plain": reader}); (brief, inputs), = self.asked
        self.assertGreaterEqual(len(inputs), 1 + service.RETURNS); self.assertLess(len(brief) + len(json.dumps(inputs)), 9000); self.study(kinds(), others={}); self.assertEqual(self.box()["returns"]["of"], len(self.asked[0][1]) - 1)
        reader = self.model(kinds()); reader.room = 900000; self.asked.clear(); service.study(self.home, "example", "fix", {"plain": reader}); self.assertEqual(len(self.asked[0][1]), 1 + service.STUDIED)
    def test_a_lesson_from_what_strangers_wrote_stays_here(self):
        self.four(); self.change("e-change", "slow", marks="U"); self.study(self.THREE, self.TOLD); (one,) = self.lessons(); self.assertIn("strangers' words", one["stays"])   # not of its fault, and shown all the same
    def test_every_view_says_for_which_fault_it_was_proposed_and_the_page_lists_what_came_back(self):
        self.assertNotIn("Faults that came back", self.page()); self.four(); self.study(kinds(**{"<b>penguins": ["a-change", "b-change", "c-change"]}), self.TOLD)
        for view in self.views(): self.assertIn("for a fault that came back in 3 changes: <b>penguins (a-change, b-change, c-change)", view)
        raw = ui.boxed(self.box()); self.assertNotIn("<b>penguins", raw); self.assertIn("Faults that came back", raw); self.assertIn('<a href="/?item=a-change">', raw); self.assertIn("in 4 changes that people", raw)


if __name__ == "__main__":
    unittest.main()
