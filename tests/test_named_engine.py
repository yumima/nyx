# SPDX-License-Identifier: AGPL-3.0-only
"""The owner names the engine of one job in host.toml: that engine does it and no other, or the job is skipped and says why."""
import contextlib, io, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, engines, nyx, run, service
import test_path

HOST = '''owner = "the-owner"
[engines.plain]
kind = "model"
runs = "local"
model = "one"
[engines.other]
kind = "model"
runs = "local"
model = "two"
[engines.prog]
kind = "coding"
runs = "local"
command = ["true"]
'''
FAR = '[engines.far]\nkind = "model"\nruns = "outside"\nmonthly_cap = 2\n'
Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class NamedEngine(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.asked = []   # (engine, job), as they were asked
        self.name()
    def name(self, more="", **named):
        """host.toml, with these engines named for these jobs of the application."""
        table = "".join(f'{job} = "{engine}"\n' for job, engine in named.items())
        (self.home.config / "host.toml").write_text(HOST + more + (f"[applications.example.engines]\n{table}" if named else ""))
    def settings(self, text):
        (self.app / ".nyx/app.toml").write_text(text); self.commit("settings")
    def strong(self): self.settings(test_path.APP.replace("[jobs.post]\n", "[jobs.post]\nstrong = true\n"))
    def narrowed(self): self.settings(test_path.APP + '[engines]\nmodel = ["plain"]\n')
    def engine(self, name):
        def asked(app, job, instructions, inputs):
            self.asked.append((name, job))
            return test_path.engine(app, job, instructions, inputs)
        return asked
    def cycle(self, *names):
        """One cycle with these engines ready: job -> what happened."""
        self.asked.clear()
        return {job: what for app, job, what in run.cycle(self.home, {name: self.engine(name) for name in names})}
    def refused(self):
        """What nyx check finds refused, after its code was looked at."""
        found = nyx.checked([str(self.app)], self.home); (app,) = found["applications"]
        self.assertTrue(app["usable"], app["problems"]); self.assertEqual(nyx.check_code(found), 1 if app["refused"] else 0)
        return app["refused"]

    def test_the_named_engine_does_that_job_and_the_first_does_the_others(self):
        self.name(post="other")
        self.assertEqual(self.cycle("plain", "other"), {"notes": "done", "post": "waiting"})
        used = {line["job"]: line["engine"] for line in service.log(self.home, limit=None) if line.get("stage") == "sense"}
        self.assertEqual(used, {"notes": "plain", "post": "other"}); self.assertEqual(set(self.asked), {("plain", "notes"), ("other", "post")})
    def test_one_that_cant_be_started_skips_the_job_and_no_other_is_tried(self):
        self.name(post="other")
        what = self.cycle("plain")["post"]
        self.assertTrue(what.startswith("skipped: "), what); self.assertIn("can't be started on this computer", what)
        self.assertEqual(service.inbox(self.home), []); self.assertNotIn(("plain", "post"), self.asked)
    def test_one_of_the_wrong_kind_or_not_listed_skips_that_job_alone(self):
        for number, (name, why) in enumerate((("prog", "is a coding engine, and this job changes no files"), ("gone", "is not set up on this computer"))):
            with self.subTest(name):
                (self.app / "note.txt").write_text(str(number)); self.commit(name); self.name(post=name)   # something new for notes to read
                what = self.cycle("plain", "other", "prog")["post"]
                self.assertTrue(what.startswith("skipped: "), what); self.assertIn(why, what)
                self.assertEqual({job for _, job in self.asked}, {"notes"})
    def test_a_job_for_a_strong_engine_refuses_a_named_one_that_is_not(self):
        self.strong(); self.name(post="other")
        what = self.cycle("plain", "other")["post"]
        self.assertTrue(what.startswith("skipped: "), what); self.assertIn("has not called engine", what)
    def test_a_name_never_widens_what_the_application_allows(self):
        self.narrowed(); self.name(post="other")
        what = self.cycle("plain", "other")["post"]
        self.assertTrue(what.startswith("skipped: "), what); self.assertIn("doesn't allow engine", what)
        self.assertNotIn("post", {job for _, job in self.asked})
    def test_one_at_its_cap_is_not_replaced_by_another(self):
        self.name(FAR, post="far")
        ready, config, host, st = {name: self.engine(name) for name in ("plain", "far")}, run.applications(self.home)["example"].config, self.home.host(), self.home.state()
        try:
            self.assertEqual(run.choose(ready, "post", config, host, st)[1], "far")
            for _ in range(2): st.start("example", "asked far")
            st.db.commit()
            engine, why = run.choose(ready, "post", config, host, st)
        finally:
            st.db.close()
        self.assertIsNone(engine); self.assertIn("spent this month", why)

    def test_check_says_beforehand_what_the_settings_refuse(self):
        self.assertEqual(self.refused(), [])   # nothing is named
        self.name(post="other"); self.assertEqual(self.refused(), [])
        for name, why in (("prog", "is a coding engine, and this job changes no files"), ("gone", "is not set up on this computer")):
            self.name(post=name); (line,) = self.refused()
            self.assertTrue(line.startswith(f"jobs.post: engine '{name}', named for it in host.toml, is refused: "), line); self.assertIn(why, line)
        said = io.StringIO()
        with contextlib.redirect_stdout(said): self.assertEqual(nyx.check([str(self.app)], self.home), 1)
        self.assertIn("example: usable, but an engine named for a job is refused\n  - jobs.post: ", said.getvalue())
        self.name(nobody="plain"); (line,) = self.refused(); self.assertIn("the application has no job 'nobody'", line)
        self.name(FAR.replace("= 2", "= 0"), post="far"); (line,) = self.refused(); self.assertIn("0 of 0 spent this month", line)
        self.name(post="other")
        self.strong(); (line,) = self.refused(); self.assertIn("has not called engine", line)
        self.narrowed(); (line,) = self.refused(); self.assertIn("doesn't allow engine", line)
    def host_said(self):
        """What nyx check says of host.toml itself, and that it then fails."""
        found = nyx.checked([str(self.app)], self.home); self.assertEqual(nyx.check_code(found), 1 if found["host"] else 0)
        said = io.StringIO()
        with contextlib.redirect_stdout(said): nyx.check([str(self.app)], self.home)
        self.assertEqual(said.getvalue().count("host.toml: "), len(found["host"])); return found["host"]
    def test_check_says_what_is_wrong_with_the_file_itself(self):
        self.name(post="other"); self.assertEqual(self.host_said(), [])
        self.name(post=""); self.assertEqual(self.host_said(), ["applications.example.engines must be a table of job = the engine that does it"])
        (self.home.config / "host.toml").write_text(HOST + '[applications.my-folder.engines]\npost = "other"\n')
        (line,) = self.host_said(); self.assertIn("applications.my-folder.engines is for no application here", line); self.assertIn("these are example", line)
        (self.home.config / "host.toml").write_text("owner = "); (line,) = self.host_said(); self.assertIn("can't be read", line)
        (self.home.config / "host.toml").write_bytes("# caf\u00e9".encode("latin-1")); (line,) = self.host_said(); self.assertIn("can't be read", line)
        (self.home.config / "host.toml").unlink(); self.assertEqual(self.host_said(), [])
    def test_while_the_file_can_not_be_used_no_job_has_its_turn_and_what_is_hidden_stays_so(self):
        self.addCleanup(engines.seal.keep_out, []); path = self.home.config / "host.toml"; hidden = str(self.home.config / "hidden")
        path.write_text(f'hidden = "{hidden}"\n' + HOST); self.assertIsNotNone(self.home.host()); kept = list(engines.seal.KEPT_OUT); self.assertIn(hidden, kept)
        for wrong in (b"owner = ", "# caf\u00e9".encode("latin-1"), HOST.encode() + b'[applications.example.engines]\npost = ""\n'):
            with self.subTest(wrong[-20:]):
                path.write_bytes(wrong); (one,) = run.cycle(self.home, {"plain": self.engine("plain")}); self.assertTrue(one[2].startswith("skipped: host.toml "), one)
                engines.available(self.home.host(), self.home); service.graph(self.home); self.assertEqual(engines.seal.KEPT_OUT, kept); self.assertEqual(self.asked, [])
                st = self.home.state(); self.assertIsNone(st.last_ran("example", "post")[0]); st.db.close()
        path.write_text('[engines.far]\nkind = "model"\nruns = "local"\nmodel = "m"\nurl = "http://me:" "'.replace('" "', "opensesame") + '@192.0.2.5:80"\n'); (one,) = run.cycle(self.home, {}); self.assertIn("nyx check says why", one[2])
        said = io.StringIO()
        with contextlib.redirect_stdout(said): nyx.check([str(self.app)], self.home)
        self.assertIn("host.toml: engines.far: ", said.getvalue()); self.assertNotIn("opensesame", said.getvalue() + str(one) + self.home.ledger.read_text())
        self.name(); self.assertEqual(self.cycle("plain")["post"], "waiting")   # mended, everything due is done
    def test_an_address_that_can_not_be_read_is_one_that_leaves_this_computer(self):
        for sign_in in ("p[ss", "open\u2100"):
            url = f"http://me:{sign_in}@127.0.0.1:80"; self.assertFalse(engines.is_local(url))
            line = " ".join(nyx.host_problems({"engines": {"far": {"kind": "model", "runs": "local", "model": "m", "url": url}}})); self.assertNotIn(sign_in, line); self.assertIn("needs an address on this computer", line)
    def test_the_applications_own_cap_of_none_is_said_beforehand(self):
        self.name(FAR + "[applications.example]\nmonthly_cap = 0\n", post="far"); (line,) = self.refused(); self.assertIn("its own monthly_cap is 0", line)
        self.name("[applications.example]\nmonthly_cap = 0\n", post="other"); self.assertEqual(self.refused(), [])   # one on this computer has no cap
    def test_every_view_shows_an_engine_outside_this_computer_as_a_cycle_chooses_it(self):
        self.name(FAR, post="far")
        with unittest.mock.patch.object(engines, "available", lambda host, home: {name: self.engine(name) for name in ("plain", "far")}):
            (one,) = service.graph(self.home); post = next(node for node in one["nodes"] if node["name"] == "post"); self.assertEqual((post["engine"], post["problem"]), ("far", ""))
            self.assertIn("no fault that returns", service.study(self.home, "example", "post")[0]); self.assertEqual(self.asked, [])   # what the study of a job done outside asks is in tests/test_study_returns.py
    def test_an_engine_that_gets_no_job_is_told_that_others_are_named_for_them(self):
        self.name(notes="other", post="other")
        with unittest.mock.patch.object(engines, "available", lambda host, home: {name: self.engine(name) for name in ("plain", "other")}):
            self.assertEqual(connect.given(self.home, "plain"), ["  example: it is given no job: host.toml names 'other' for notes, 'other' for post"])
    def test_only_a_table_of_words_is_taken(self):
        host = lambda engines: {"owner": "the-owner", "applications": {"example": {"engines": engines}}}
        for wrong in ("x", {"post": 1}, {"post": ""}):
            self.assertEqual(nyx.host_problems(host(wrong)), ["applications.example.engines must be a table of job = the engine that does it"])
        self.assertEqual(nyx.host_problems(host({"post": "other"})), [])


if __name__ == "__main__":
    unittest.main()
