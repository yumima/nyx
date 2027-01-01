# SPDX-License-Identifier: AGPL-3.0-only
"""One job, end to end: a cycle, the guard, the inbox, a person's yes, the effect, the ledger."""
import contextlib, io, json, os, pathlib, shutil, subprocess, sys, tempfile, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import hashlib
import connectors, keys, ledger, nyx, run, seal, service, state
from test_seal import creds_work as keys_work

state.WAIT = 0   # in these tests whoever holds a lock is the test itself: nothing is gained by waiting for it

APP = '''name = "example"
repo = "owner/example"
visibility = "public"
about = "an example"
[authority]
people = ["the-owner"]
[build]
prepare = []
blocked_hosts = []
[tests]
on_commit = []
nightly = []
weekly = []
[monitor]
urls = []
[paths]
refused = []
to_authority = []
[outputs.outbox]
connector = "file"
location = "outbox.jsonl"
max_a_day = 2
disclosure = "Drafted with AI, approved by a person."
[jobs.notes]
enabled = true
purpose = "note what changed"
reads = ["code"]
makes = ["item"]
mode = "draft"
schedule = "nightly"
[jobs.post]
enabled = true
purpose = "announce what changed"
reads = ["code"]
makes = ["outbox"]
mode = "approve"
schedule = "weekly"
'''


def engine(app, job, instructions, inputs):
    """A plain function in the engine's place: it answers the same for the same commit."""
    if job == "notes":
        return [{"kind": "item", "content": {"summary": "one commit on main"}}]
    return [{"kind": "outbox", "content": {"text": f"New in {inputs[0]['commit'][:7]}"}}]


ENGINES = {"plain": engine}
UNIT = "[Service]\nExecStart=\"{python}\" \"{nyx}\" run\n\n[Install]\nWantedBy=default.target\n"
HOST = 'owner = "the-owner"\n[engines.plain]\nkind = "model"\nruns = "local"\n'
NAMED = HOST + 'model = "a"\n'   # what a job earned counts only where the engine's model is named


class Path(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); root = pathlib.Path(self.dir.name).resolve()   # where it really is: a temporary folder may be reached through a link
        self.root, self.app = root, root / "example"
        self.home = run.Home(root / "config", root / "data"); self.outbox = self.home.files("example") / "outbox.jsonl"
        self.home.config.mkdir(); (self.home.config / "apps").write_text(f"{self.app}\n"); (self.home.config / "host.toml").write_text(HOST)
        nyx_folder = self.app / ".nyx"
        for sub in ("jobs", "cases"): (nyx_folder / sub).mkdir(parents=True)
        (nyx_folder / "app.toml").write_text(APP)
        for job in ("notes", "post"):
            (nyx_folder / "jobs" / f"{job}.md").write_text("what to do\n"); (nyx_folder / "cases" / f"{job}.toml").write_text("")
        self.git("init", "-q", "-b", "main"); self.commit("first")
    def tearDown(self): self.dir.cleanup()

    def git(self, *args): subprocess.run(["git", "-C", str(self.app), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)
    def commit(self, message):
        """Commit everything and move origin/main there, as a merged pull request would."""
        self.git("add", "-A"); self.git("commit", "-qm", message, "--allow-empty"); self.git("update-ref", "refs/remotes/origin/main", "HEAD")
    def sent(self): return [json.loads(line) for line in self.outbox.read_text().splitlines()] if self.outbox.exists() else []
    def waiting(self):
        run.cycle(self.home, ENGINES)
        return service.inbox(self.home)[0]
    def yes(self, item, who="the-owner", fingerprint=None): return service.approve(self.home, item["id"], fingerprint or item["fingerprint"], who)

    def test_a_job_that_earned_it_carries_out_alone_and_one_taken_back_ends_that(self):
        (self.home.config / "host.toml").write_text(NAMED)
        alone = APP.replace('mode = "approve"', 'mode = "alone"').replace("max_a_day = 2", "max_a_day = 5\nalone = true").replace("Drafted with AI, approved by a person.", "Drafted with AI.")
        (self.app / ".nyx/app.toml").write_text(alone); self.commit("alone")
        def change(n): (self.app / "note.txt").write_text(str(n)); self.commit(f"change {n}"); run.cycle(self.home, ENGINES)
        def earned():
            st = self.home.state()
            try: return run.earned(st, run.applications(self.home)["example"].config, "post", ("plain", "a"))
            finally: st.db.close()
        with unittest.mock.patch.object(nyx, "ALONE_AFTER", 2):
            item = self.waiting(); self.assertIn("not alone, because the owner of this computer hasn't let", item["reason"]); self.assertEqual(earned(), 0)
            (self.home.config / "host.toml").write_text(NAMED + '[applications.example]\nalone = "open"\n')
            self.assertEqual(self.yes(item)["result"], "done"); self.assertEqual(earned(), 1)
            change(1); second = service.inbox(self.home)[0]
            self.assertEqual(service.edit(self.home, second["id"], {"text": "other words"}, "the-owner")["result"], "waiting")
            self.yes(service.item(self.home, second["id"])); self.assertEqual(earned(), 0)                       # changed before its yes: the row begins again
            for n in (2, 3): change(n); self.assertEqual(self.yes(service.inbox(self.home)[0])["result"], "done")
            self.assertEqual((earned(), len(self.sent())), (2, 4))
            (self.home.config / "host.toml").write_text(NAMED + '[applications.example]\nalone = "open"\n')
        with unittest.mock.patch.object(nyx, "ALONE_AFTER", 2), unittest.mock.patch.object(nyx, "ALONE_A_DAY", 5):
            change(4); self.assertEqual(service.inbox(self.home), []); self.assertEqual(len(self.sent()), 5)       # earned: carried out with no yes asked
            last = [line for line in service.log(self.home, limit=None) if line.get("stage") == "act"][-1]
            self.assertEqual((last["result"], last["by"]), ("done", "nyx, alone")); self.assertEqual(earned(), 2)  # said so in the ledger, and not counted as approved
            self.assertEqual(service.undo(self.home, last["item"], "the-owner")["result"], "undone"); self.assertEqual(earned(), 0)
            change(5); self.assertIn("0 of the job's latest effects in a row", service.inbox(self.home)[0]["reason"])   # taken back: it waits for a yes again
    def test_a_network_that_refuses_ends_acting_alone_so_nothing_is_tried_past_the_limits(self):
        (self.home.config / "host.toml").write_text(NAMED)
        (self.app / ".nyx/app.toml").write_text(APP.replace('mode = "approve"', 'mode = "alone"').replace("max_a_day = 2", "max_a_day = 5\nalone = true").replace("Drafted with AI, approved by a person.", "Drafted with AI.")); self.commit("alone")
        def change(n): (self.app / "note.txt").write_text(str(n)); self.commit(f"change {n}"); run.cycle(self.home, ENGINES)
        with unittest.mock.patch.object(nyx, "ALONE_AFTER", 1):
            self.assertEqual(self.yes(self.waiting())["result"], "done")
            (self.home.config / "host.toml").write_text(NAMED + '[applications.example]\nalone = "open"\n')
            for refusal in (connectors.NotNow, connectors.NotSent):
                with unittest.mock.patch.object(connectors, "act", side_effect=refusal("the network answered 403")) as act:
                    for n in (1, 2, 3): change(f"{refusal.__name__} {n}")
                    self.assertEqual(act.call_count, 1)   # the first was tried; from then on each waits for a yes
                self.assertTrue(all("waits for a yes" in one["reason"] for one in service.inbox(self.home)))
                for one in service.inbox(self.home): self.assertEqual(self.yes(one)["result"] in ("done", "held"), True)
                st = self.home.state(); st.db.execute("delete from actions"); st.db.execute("delete from said where about like 'later/%'"); st.db.close()   # another day, and the row earned anew
    def test_a_yes_for_a_time_is_carried_out_by_the_first_cycle_after_it_and_the_stop_still_counts_then(self):
        item, now = self.waiting(), time.time()
        for wrong in (now - 60, now + 61 * 86400, "soon", True, 0):   # 0 is no time either: a yes for at once names none
            self.assertIn("ahead of now", service.approve(self.home, item["id"], item["fingerprint"], "the-owner", wrong)["reason"])
        answer = service.approve(self.home, item["id"], item["fingerprint"], "the-owner", now + 3600)
        self.assertEqual(answer["result"], "held"); self.assertIn("approved for ", answer["reason"]); self.assertEqual(self.sent(), [])
        run.cycle(self.home, ENGINES); self.assertEqual(self.sent(), [])                                   # not yet
        self.assertIn("a yes changes nothing", self.yes(item)["reason"]); self.assertEqual(self.sent(), [])   # and no second yes brings it forward
        st = self.home.state(); st.approve("other", {"a": 1}, "the-owner"); self.assertEqual(st.not_before("other", {"a": 1}), 0)
        st.approve("other", {"a": 1}, "the-owner", now + 99); self.assertEqual(st.not_before("other", {"a": 1}), now + 99); st.db.close()   # a yes said again with a time takes that time
        with unittest.mock.patch("time.time", return_value=now + 3601):
            service.stop(self.home, "the-owner"); run.cycle(self.home, ENGINES); self.assertEqual(self.sent(), [])   # its time has come, and the stop is on
            service.resume(self.home, "the-owner"); run.cycle(self.home, ENGINES)
        self.assertEqual(len(self.sent()), 1); self.assertEqual(service.item(self.home, item["id"])["status"], "done")
        (yes,) = [line for line in service.log(self.home, limit=None) if line.get("stage") == "yes"]; self.assertTrue(yes["reason"].startswith("for 2"))
    def test_a_cycle_makes_an_item_and_a_yes_carries_out_the_effect_once(self):
        self.assertEqual(run.cycle(self.home, ENGINES), [("example", "notes", "done"), ("example", "post", "waiting")])
        (item,) = service.inbox(self.home)
        self.assertEqual((item["kind"], item["status"]), ("outbox", "waiting")); self.assertEqual(self.sent(), [])
        self.assertEqual(self.yes(item)["result"], "done")
        self.assertEqual(self.yes(item)["result"], "refused")   # it no longer waits
        self.assertEqual(run.cycle(self.home, ENGINES), [("example", "notes", "nothing new"), ("example", "post", "nothing new")])
        (line,) = self.sent()
        self.assertEqual(line["id"], item["id"])
        self.assertEqual(line["content"], {**item["content"], "disclosure": "Drafted with AI, approved by a person."})
        self.assertEqual(service.inbox(self.home), [])
        self.assertEqual(ledger.verify(self.home.ledger), [])
        self.assertEqual([line["stage"] for line in service.timeline(self.home, item["id"])], ["guard", "yes", "guard", "act"])

    def test_the_same_persons_second_yes_is_not_recorded_again(self):
        (self.app / ".nyx/app.toml").write_text(APP.replace('people = ["the-owner"]', 'people = ["the-owner", "a-second"]').replace("max_a_day = 2", "max_a_day = 2\napprovals = 2", 1)); self.commit("two people")
        item = self.waiting()
        self.assertEqual(self.yes(item)["result"], "waiting"); self.assertEqual(self.yes(item)["result"], "waiting")   # asked again, the guard answers again; the yes is not recorded twice
        self.assertEqual([line["stage"] for line in service.timeline(self.home, item["id"])].count("yes"), 1); self.assertEqual(self.sent(), [])
        self.assertEqual(self.yes(item, who="a-second")["result"], "done"); self.assertEqual(len(self.sent()), 1)
    def test_a_yes_on_other_content_is_refused(self):
        item = self.waiting()
        self.assertIn("not the one you were shown", self.yes(item, fingerprint=state.digest({"text": "something else"}))["reason"])
        self.assertEqual(self.sent(), [])
    def test_a_yes_from_someone_the_application_doesnt_name_is_refused(self):
        item = self.waiting()
        for who in ("a-stranger", "", None):
            self.assertIn("not among the people", self.yes(item, who=who)["reason"])
        self.assertEqual(self.sent(), [])
    def test_a_stop_holds_it_and_resume_lets_it_through(self):
        item = self.waiting()
        service.stop(self.home, "the-owner")
        self.assertEqual(self.yes(item)["result"], "held"); self.assertEqual(self.sent(), [])
        service.resume(self.home, "the-owner"); run.cycle(self.home, ENGINES)
        self.assertEqual(len(self.sent()), 1)
    def test_a_crash_while_acting_leaves_it_unknown_and_it_is_never_repeated(self):
        item, act, find = self.waiting(), connectors.act, connectors.find
        def crash(where, output, id, content): raise OSError("the disk is full")
        connectors.act, connectors.find = crash, lambda where, output, id: None   # and looking afterwards can't tell
        try:
            self.assertEqual(self.yes(item)["result"], "unknown")
            connectors.act = act
            run.cycle(self.home, ENGINES)
        finally:
            connectors.act, connectors.find = act, find
        self.assertEqual(self.sent(), []); self.assertEqual(service.item(self.home, item["id"])["status"], "unknown")
    def test_an_output_stops_at_its_daily_limit(self):
        results = []
        for n in range(3):
            results.append(self.yes(self.waiting())["result"])
            (self.app / "note.txt").write_text(str(n)); self.commit(f"change {n}")
        self.assertEqual(results, ["done", "done", "held"]); self.assertEqual(len(self.sent()), 2)
    def test_a_rejected_item_does_nothing(self):
        item = self.waiting()
        self.assertEqual(service.reject(self.home, item["id"], "the-owner")["result"], "rejected")
        self.assertEqual(self.yes(item)["result"], "refused"); self.assertEqual(self.sent(), [])

    def test_only_the_main_branch_counts(self):
        """A change to .nyx that is not on main, committed elsewhere or not at all, has no effect."""
        looser = APP.replace('people = ["the-owner"]', 'people = ["the-owner", "a-stranger"]')
        (self.app / ".nyx/app.toml").write_text(looser)                      # not committed
        item = self.waiting()
        self.assertIn("not among the people", self.yes(item, who="a-stranger")["reason"])
        self.git("checkout", "-qb", "nyx/looser"); self.git("add", "-A"); self.git("commit", "-qm", "looser")   # committed, on another branch
        self.assertIn("not among the people", self.yes(item, who="a-stranger")["reason"])
        self.assertEqual(self.sent(), [])
    def test_an_unusable_application_is_skipped_and_said_so(self):
        (self.app / ".nyx/app.toml").write_text(APP + "\n[release]\ncommand = \"make release\"\n"); self.commit("broken")
        ((app, job, what),) = run.cycle(self.home, ENGINES)
        self.assertIn("skipped: unknown setting: release", what); self.assertEqual(service.inbox(self.home), [])
        self.assertFalse(service.status(self.home)["applications"]["example"]["usable"])
    def test_without_an_engine_every_job_is_skipped_not_passed(self):
        self.assertEqual({what for app, job, what in run.cycle(self.home)}, {"skipped: no model engine is set up"})
    def test_what_an_engine_returns_is_only_a_proposal(self):
        def rogue(app, job, instructions, inputs):
            return [{"kind": "merge", "content": {}}, {"kind": "outbox", "content": {"text": "x"}, "approved_by": "the-owner"}, "nonsense", {"kind": "item"}]
        happened = dict((job, what) for app, job, what in run.cycle(self.home, {"plain": rogue}))
        self.assertEqual(happened["post"], "dropped, waiting, dropped, dropped"); self.assertEqual(self.sent(), [])
        self.assertNotIn("merge", self.home.ledger.read_text())   # what an engine wrote as a kind is never recorded

    def test_an_engine_is_used_only_where_the_owner_and_the_guard_allow(self):
        called = []
        def outside(app, job, instructions, inputs): called.append(job); return []
        (self.app / ".nyx/app.toml").write_text(APP.replace('visibility = "public"', 'visibility = "private"')); self.commit("private")
        (self.home.config / "host.toml").write_text('owner = "the-owner"\n[engines.cloud]\nkind = "model"\nruns = "outside"\nmonthly_cap = 5\n')
        happened = run.cycle(self.home, {"cloud": outside, "unlisted": outside})
        self.assertTrue(all("its code leave" in what for app, job, what in happened), happened); self.assertEqual(called, [])
    def test_an_engine_outside_this_computer_is_asked_no_more_often_in_a_month_than_the_owner_allows(self):
        called = []
        def outside(app, job, instructions, inputs): called.append(job); return []
        (self.home.config / "host.toml").write_text('owner = "the-owner"\n[engines.cloud]\nkind = "model"\nruns = "outside"\nmonthly_cap = 2\n')
        self.assertEqual(run.cycle(self.home, {"cloud": outside})[0][2], "made nothing"); self.assertEqual(len(called), 2)   # public code may be read by it: two jobs, two askings
        st = self.home.state(); self.assertEqual(st.asked_since("cloud", run.month()), 2)
        (self.app / "note.txt").write_text("more"); self.commit("more")
        happened = run.cycle(self.home, {"cloud": outside})
        self.assertTrue(all("2 of 2" in what for app, job, what in happened), happened); self.assertEqual(len(called), 2)   # at the cap it is not started
        application = run.applications(self.home)["example"]
        self.assertIsNone(run.choose({"cloud": outside}, "notes", application.config, self.home.host())[0])                # and where the count can't be known, it is refused
        asking = run.counted(st, "example", "other", outside, 1); asking("a", "j", "b", [])
        with self.assertRaises(Exception): asking("a", "j", "b", [])                                                         # the count is checked at every asking, not once a run
        st.db.close()
    def test_an_application_is_held_to_its_own_cap_on_an_outside_engine_and_another_is_not(self):
        called = []
        def outside(app, job, instructions, inputs): called.append(job); return []
        (self.home.config / "host.toml").write_text('owner = "the-owner"\n[engines.cloud]\nkind = "model"\nruns = "outside"\nmonthly_cap = 50\n[applications.example]\nmonthly_cap = 1\n')
        st = self.home.state()
        for _ in range(3): st.start("other", "asked cloud")
        st.db.commit(); st.db.close()
        self.assertEqual(run.cycle(self.home, {"cloud": outside}), [("example", "notes", "made nothing"), ("example", "post", "skipped: application 'example': asked engine 'cloud' 1 of 1 times this month, its own monthly_cap")])
        self.assertEqual(called, ["notes"])
        st, application = self.home.state(), run.applications(self.home)["example"]
        self.assertEqual((st.asked_since("cloud", 0), st.asked_since("cloud", 0, "example"), st.asked_since("cloud", 0, "other")), (4, 1, 3))
        engine, why = run.choose({"cloud": outside}, "notes", application.config, self.home.host(), st, "example"); self.assertIsNone(engine); self.assertIn("its own monthly_cap", why)
        self.assertIsNotNone(run.choose({"cloud": outside}, "notes", application.config, self.home.host(), st, "other")[0])   # another application is still served
        asking = run.counted(st, "example", "far", outside, 1, 5); asking("a", "j", "b", [])   # the lower cap ends the asking, and says which it was
        with self.assertRaises(connectors.NotReady) as refused: asking("a", "j", "b", [])
        self.assertIn("asked 1 of 1 times this month", str(refused.exception)); self.assertNotIn("its own", str(refused.exception))
        mine = run.counted(st, "example", "near", outside, 9, 1); mine("a", "j", "b", [])
        with self.assertRaises(connectors.NotReady) as refused: mine("a", "j", "b", [])
        self.assertIn("its own monthly_cap", str(refused.exception)); st.db.close()
    def test_nothing_is_read_and_no_engine_starts_while_a_stop_is_on(self):
        called = []
        service.stop(self.home, "the-owner")
        self.assertEqual(run.cycle(self.home, {"plain": lambda *a: called.append(a) or []}), [("example", "", "skipped: stopped")]); self.assertEqual(called, [])
    def test_one_failing_engine_doesnt_end_the_cycle(self):
        def failing(app, job, instructions, inputs):
            if job == "notes": raise TimeoutError("no answer")
            return engine(app, job, instructions, inputs)
        self.assertEqual(run.cycle(self.home, {"plain": failing}), [("example", "notes", "skipped: TimeoutError"), ("example", "post", "waiting")])
        self.assertEqual(run.cycle(self.home, ENGINES)[0], ("example", "notes", "done"))   # and it is tried again
    def test_a_crash_between_proposals_loses_none(self):
        def two(app, job, instructions, inputs): return [{"kind": "outbox", "content": {"text": "one"}}, {"kind": "outbox", "content": {"text": "two"}}] if job == "post" else []
        carry, calls = run.carry, []
        def crash_on_second(*args):
            calls.append(1)
            if len(calls) == 2: raise KeyboardInterrupt
            return carry(*args)
        run.carry = crash_on_second
        try:
            with self.assertRaises(KeyboardInterrupt): run.cycle(self.home, {"plain": two})
        finally:
            run.carry = carry
        run.cycle(self.home, {"plain": lambda *a: self.fail("the saved answer is used, the engine is not asked again")})
        self.assertEqual(sorted(item["content"]["text"] for item in service.inbox(self.home)), ["one", "two"])
    def test_two_applications_with_one_name_are_both_unusable(self):
        subprocess.run(["git", "clone", "-q", str(self.app), str(self.root / "copy")], check=True, capture_output=True)
        (self.home.config / "apps").write_text(f"{self.app}\n{self.root / 'copy'}\n")
        happened = run.cycle(self.home, ENGINES)
        self.assertEqual(len(happened), 2); self.assertTrue(all("are named 'example'" in what for app, job, what in happened), happened)
    def test_a_local_connector_stays_inside_the_applications_folder(self):
        for location in ("/etc/passwd", "~/.ssh", "../other/x", "a/../../x", "", "a b"):
            found = nyx.load({"app.toml": APP.replace('location = "outbox.jsonl"', f'location = "{location}"').encode(), "jobs/notes.md": b"x", "jobs/post.md": b"x", "cases/notes.toml": b"", "cases/post.toml": b""})[1]
            self.assertIn("location must be a plain path", " ".join(found), location)
        (self.root / "elsewhere").mkdir(); self.home.files("example").mkdir(parents=True); (self.home.files("example") / "link").symlink_to(self.root / "elsewhere")
        with self.assertRaises(ValueError): connectors.act(connectors.Where(self.home, "example", {}), {"connector": "file", "location": "link/x.jsonl"}, "a1", {})
    def own_connector(self, program, secret=True):
        (self.app / ".nyx/connectors").mkdir(exist_ok=True); (self.app / ".nyx/connectors/post.py").write_text(program)
        (self.app / ".nyx/app.toml").write_text(APP.replace('connector = "file"', 'connector = "./connectors/post.py"' + ('\nsecret = "post_key"' if secret else ""))
                                                .replace("[authority]", '[secrets]\npost_key = "the key for posting"\n[authority]'))
        self.commit("own connector")
    @unittest.skipUnless(seal.available() and keys_work(), "needs a way to seal and a key store")
    def test_an_applications_own_connector_runs_sealed_with_its_one_key(self):
        self.own_connector('import hashlib, json, os, sys\nask = json.load(sys.stdin)\n'   # sealed, it lists nothing of the home folder: not there on one system, refused on the other
                           'def listed(path):\n    try: os.listdir(path); return True\n    except OSError: return False\n'
                           'print(json.dumps({"done": True, "ref": "post/" + hashlib.sha256(os.environ["NYX_SECRET"].encode()).hexdigest()[:8] + "/" + str(listed(%r))}))' % str(pathlib.Path.home()))
        item = self.waiting()
        held = self.yes(item)
        self.assertEqual(held["result"], "held"); self.assertIn("nyx key set example post_key", held["reason"])   # no key: nothing was started
        keys.put(self.home, "example", "post_key", "v4lue"); run.cycle(self.home, ENGINES)
        done = service.item(self.home, item["id"])
        self.assertEqual((done["status"], done["ref"]), ("done", "post/" + hashlib.sha256(b"v4lue").hexdigest()[:8] + "/False"))
        self.assertNotIn("v4lue", self.home.ledger.read_text())
    @unittest.skipUnless(seal.available(), "needs bubblewrap")
    def test_an_effect_its_connector_finds_unfit_before_sending_is_refused_with_the_reason_and_not_left_unknown(self):
        self.own_connector('import json, sys\nprint(json.dumps({"done": False, "why": "a post there is at most 300 characters"}))', secret=False)
        item = self.waiting(); answer = self.yes(item)
        self.assertEqual(answer["result"], "refused"); self.assertIn("sent nothing: a post there is at most 300 characters", answer["reason"])
        st = self.home.state(); self.assertEqual((st.unknown(), st.started(item["id"])), ([], None)); st.db.close()   # nothing is noted as started
    def test_an_effect_the_network_does_not_take_now_keeps_its_yes_and_is_tried_again(self):
        item, asked, act = self.waiting(), [], connectors.act
        answers = [connectors.NotNow("the network answered 429"), connectors.NotNow("the network answered 429"), {"ref": "there", "undo": None}]
        def network(where, output, id, content):
            asked.append(id); one = answers.pop(0)
            if isinstance(one, Exception): raise one
            return one
        def cycle_after(seconds):
            with unittest.mock.patch.object(run.time, "time", lambda now=time.time() + seconds: now): run.cycle(self.home, ENGINES)
            return service.item(self.home, item["id"])
        connectors.act = network
        try:
            answer = self.yes(item)
            self.assertEqual(answer["result"], "held"); self.assertIn("nothing was sent: the network answered 429; it is tried again", answer["reason"])
            self.assertEqual(cycle_after(60)["status"], "held"); self.assertEqual(len(asked), 1)   # not each minute
            self.assertEqual(cycle_after(run.AGAIN + 1)["status"], "held"); self.assertEqual(len(asked), 2)
            self.assertEqual([line["result"] for line in service.timeline(self.home, item["id"]) if line["stage"] == "act"], ["held"])   # said once
            self.assertEqual(cycle_after(2 * run.AGAIN + 2)["status"], "done"); self.assertEqual(asked, [item["id"]] * 3)
        finally:
            connectors.act = act
    @unittest.skipUnless(seal.available(), "needs bubblewrap")
    def test_an_own_connector_that_answers_anything_else_leaves_it_unknown(self):
        for program in ("print('{\"done\": \"yes\"}')", "raise SystemExit(1)"):   # two: the third would meet the daily limit
            self.own_connector(program, secret=False)
            self.assertEqual(self.yes(self.waiting())["result"], "unknown", program)
            (self.app / "note.txt").write_text(program); self.commit("next")
    def test_without_a_way_to_seal_an_own_connector_is_held_and_never_run_open(self):
        self.own_connector("open('/tmp/nyx-ran-open', 'w')", secret=False)
        which = seal.shutil.which; seal.shutil.which = lambda name: None
        try: answer = self.yes(self.waiting())
        finally: seal.shutil.which = which
        self.assertEqual(answer["result"], "held"); self.assertIn(seal.MISSING, answer["reason"])
    def test_a_job_that_makes_pull_requests_is_given_no_model_that_cant_be_asked_in_turns(self):
        (self.app / ".nyx/app.toml").write_text(APP.replace('makes = ["item"]', 'makes = ["item", "pull-request"]')); self.commit("prs")
        self.assertIn(("example", "notes", "skipped: no coding engine or model is set up"), run.cycle(self.home, ENGINES))
    def test_what_a_draft_job_would_send_is_kept_where_the_owner_sees_it(self):
        (self.app / ".nyx/app.toml").write_text(APP.replace('mode = "approve"', 'mode = "draft"')); self.commit("draft")
        run.cycle(self.home, ENGINES)
        (draft,) = service.drafts(self.home)
        self.assertEqual(draft["kind"], "outbox"); self.assertEqual(service.inbox(self.home), []); self.assertEqual(self.sent(), [])
        self.assertEqual(self.yes(draft)["result"], "refused")
    def test_no_content_moves_an_item_up_the_inbox(self):
        run.cycle(self.home, {"plain": lambda app, job, *a: [{"kind": "outbox", "content": {"text": "x", "owner_only": True, "rank": 1}}] if job == "post" else []})
        self.assertEqual(service.inbox(self.home)[0]["rank"], 4)
    def test_only_the_people_an_application_names_can_reject(self):
        item = self.waiting()
        for who in ("a-stranger", "", None):
            self.assertEqual(service.reject(self.home, item["id"], who)["result"], "refused")
        self.assertEqual(len(service.inbox(self.home)), 1)
    def test_an_effect_that_may_have_happened_counts_against_the_limit(self):
        act, find = connectors.act, connectors.find
        def crash(where, output, id, content): raise OSError
        connectors.act, connectors.find = crash, lambda where, output, id: None
        try:
            for n in range(2):
                self.assertEqual(self.yes(self.waiting())["result"], "unknown")
                (self.app / "note.txt").write_text(str(n)); self.commit(f"change {n}")
        finally:
            connectors.act, connectors.find = act, find
        self.assertEqual(self.yes(self.waiting())["result"], "held")
    def test_a_job_is_handed_only_what_is_new(self):
        feedback = APP + '[sources.feedback]\nconnector = "folder"\nlocation = "feedback"\n[jobs.sort]\nenabled = true\npurpose = "sort"\nreads = ["feedback"]\nmakes = ["item"]\nmode = "draft"\nschedule = "on_new"\n'
        (self.app / ".nyx/app.toml").write_text(feedback); (self.app / ".nyx/jobs/sort.md").write_text("x"); (self.app / ".nyx/cases/sort.toml").write_text(""); self.commit("feedback")
        given, folder = [], self.home.files("example") / "feedback"; folder.mkdir(parents=True)
        engines = {"plain": lambda app, job, instructions, inputs: given.append([one["text"] for one in inputs]) if job == "sort" else None}
        run.cycle(self.home, engines); self.assertEqual(given, [])            # an empty folder: the engine is not asked
        (folder / "1.txt").write_text("first"); run.cycle(self.home, engines)
        (folder / "2.txt").write_text("second"); run.cycle(self.home, engines); run.cycle(self.home, engines)
        self.assertEqual(given, [["first"], ["second"]])
    def test_the_main_branch_is_fetched_before_it_is_read(self):
        """Settings merged at the code host count at the next cycle, with nobody fetching by hand."""
        origin = self.root / "origin.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(self.app), str(origin)], check=True, capture_output=True)
        self.git("remote", "add", "origin", str(origin)); self.git("fetch", "-q", "origin")
        self.assertEqual(service.status(self.home)["applications"]["example"]["jobs"], {"notes": "draft", "post": "approve"})
        (self.app / ".nyx/app.toml").write_text(APP.replace('mode = "approve"', 'mode = "shadow"')); self.git("add", "-A"); self.git("commit", "-qm", "tighter")
        self.git("push", "-q", "origin", "HEAD:main"); self.git("update-ref", "refs/remotes/origin/main", "HEAD~1")   # merged there, not yet fetched here
        self.assertEqual(service.status(self.home)["applications"]["example"]["jobs"]["post"], "approve")   # a query doesn't fetch; a cycle does
        run.cycle(self.home, ENGINES)
        self.assertEqual(service.status(self.home)["applications"]["example"]["jobs"]["post"], "shadow")

    def test_a_stop_of_one_application_halts_it_alone(self):
        other = self.root / "second"; shutil.copytree(self.app, other)
        (other / ".nyx/app.toml").write_text(APP.replace('name = "example"', 'name = "second"'))
        for words in (["add", "-A"], ["commit", "-qm", "second"], ["update-ref", "refs/remotes/origin/main", "HEAD"]): subprocess.run(["git", "-C", str(other), "-c", "user.name=t", "-c", "user.email=t@example.com", *words], check=True, capture_output=True)
        (self.home.config / "apps").write_text(f"{self.app}\n{other}\n")
        def command(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): code = nyx.main(list(args))
            return code, out.getvalue()
        self.assertEqual(service.stop(self.home, "the-owner", "example")["result"], "stopped"); self.assertFalse(self.home.stop_file.exists())
        self.assertEqual(run.cycle(self.home, ENGINES), [("example", "", "skipped: stopped"), ("second", "notes", "done"), ("second", "post", "waiting")])
        self.assertIn("stopped/example exists", run.stopped(self.home, "example")); self.assertIsNone(run.stopped(self.home, "second")); self.assertIsNone(run.stopped(self.home))
        now = service.status(self.home); self.assertIsNone(now["stop"]); self.assertEqual(list(now["alone"]), ["example"])
        code, said = command("status"); self.assertEqual(code, 0); self.assertEqual(said.splitlines()[0], "stop        off")
        (line,) = [line for line in said.splitlines() if line.startswith("example")]; self.assertIn("STOPPED", line); self.assertIn("nyx resume example", line)
        for wrong in ("nobody", "../x", ".", ""):   # a name no application here has writes nothing
            self.assertEqual(service.stop(self.home, "the-owner", wrong)["result"], "refused")
        self.home.stop_file.touch()
        for wrong in ("../STOP", "exmaple", ""):   # what is not halted alone is not said as let run, and nothing else is removed
            answer = service.resume(self.home, "the-owner", wrong); self.assertEqual(answer["result"], "refused"); self.assertIn("halted alone: example", answer["reason"])
        self.assertTrue(self.home.stop_file.exists()); self.home.stop_file.unlink()
        self.assertEqual(sorted(one.name for one in (self.home.config / "stopped").iterdir()), ["example"]); self.assertFalse((self.home.config / "x").exists())
        self.assertEqual({self.home.stop_of(name).parent for name in ("a/b", "..", ".", "a.b")}, {self.home.config / "stopped"}); self.assertEqual(len({self.home.stop_of(name) for name in ("a/b", "a", "a%2Fb", "..", ".")}), 5)   # any name is one file of that folder, and no two share one
        kept = (self.app / ".nyx/app.toml").read_text(); (self.app / ".nyx/app.toml").write_text("not settings"); self.commit("broken")
        self.assertIn("not usable", service.stop(self.home, "the-owner", "example")["reason"])   # named by its folder for now: a stop under that name would not hold it later
        (self.app / ".nyx/app.toml").write_text(kept); self.commit("mended")
        self.assertIn("still halted alone: example", service.resume(self.home, "the-owner")["reason"])   # the stop of everything lifted, the application's own is not
        self.assertEqual(run.cycle(self.home, ENGINES)[0], ("example", "", "skipped: stopped"))
        self.home.stop_file.touch(); self.assertIn("everything is still halted", service.resume(self.home, "the-owner", "example")["reason"]); self.home.stop_file.unlink()
        (self.app / "note.txt").write_text("more\n"); self.commit("more")
        self.assertNotIn(("example", "", "skipped: stopped"), run.cycle(self.home, ENGINES)); self.assertNotIn("STOPPED", command("status")[1])
        (self.home.config / "stopped").rmdir(); (self.home.config / "stopped").write_text("")   # a stop that can't be checked is a stop, and is shown as one
        self.assertIn("can't check", service.status(self.home)["alone"]["second"]); self.assertIn("STOPPED: can't check", command("status")[1]); self.assertEqual(list(service.topology(self.home)["nyx"]["alone"]), ["example", "second"])
        (self.home.config / "stopped").unlink()
        self.assertEqual(command("stop", "example")[0], 0); self.assertTrue(self.home.stop_of("example").exists()); self.assertEqual(command("stop", "nobody")[0], 4)
        self.assertEqual(command("resume", "example")[0], 0); self.assertFalse(self.home.stop_of("example").exists()); self.assertEqual(command("stop", "a", "b")[0], 2)
    def test_the_plain_commands(self):
        def nyx_command(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out): code = nyx.main(list(args))
            return code, out.getvalue()
        item = self.waiting()
        os.environ["NYX_CONFIG"], os.environ["NYX_DATA"] = str(self.home.config), str(self.home.data)
        try:
            self.assertIn("post approve", nyx_command("status")[1]); self.assertIn(item["id"][:8], nyx_command("inbox")[1])
            self.assertIn(item["fingerprint"][:16], nyx_command("show", item["id"][:8])[1])
            self.assertEqual(nyx_command("approve", item["id"][:8])[0], 4)                     # no terminal, and no content named
            self.assertEqual(nyx_command("approve", item["id"][:8], "--content", "0" * 64)[0], 4)
            self.assertEqual(nyx_command("approve", "--all")[0], 4)
            self.assertEqual(nyx_command("stop")[0], 0)
            self.assertEqual(nyx_command("approve", item["id"][:8], "--content", item["fingerprint"])[0], 3)   # held by the stop
            self.assertEqual(nyx_command("resume")[0], 0)
            with state.lock(self.home.data):
                self.assertEqual(nyx_command("reject", item["id"][:8])[0], 3)                  # a cycle is running: held, not a traceback
            self.assertEqual(nyx_command("run", "--once")[0], 0)                                # no engine: the held item is still tried
            self.assertEqual(len(self.sent()), 1)
            self.assertIn("act", nyx_command("log")[1])
        finally:
            del os.environ["NYX_CONFIG"], os.environ["NYX_DATA"]


if __name__ == "__main__":
    unittest.main()
