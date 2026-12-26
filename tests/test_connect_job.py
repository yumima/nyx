# SPDX-License-Identifier: AGPL-3.0-only
"""One command names the engine of a job, and the status, the page and the interface say which engine each job uses."""
import contextlib, io, os, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import api, connect, nyx, service, ui
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
HOST = '''# the owner's own words, which stay
owner = "the-owner"   # me

[engines.plain]
kind = "model"
runs = "local"
url = "http://127.0.0.1:1"
model = "m"

[engines.other]
kind = "model"
runs = "local"
url = "http://127.0.0.1:2"
model = "n"

[engines.hand]
kind = "coding"
runs = "local"
command = ["sh", "{task}"]
'''
TABLE = "\n[applications.example.engines]\n"


class ConnectJob(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.host = self.home.config / "host.toml"; self.host.write_text(HOST)
    def refused(self, *args):
        before = self.host.read_text()
        with self.assertRaises(connect.Refused) as raised: connect.job(self.home, *args)
        self.assertEqual(self.host.read_text(), before)   # nothing was changed
        return str(raised.exception)
    def named(self): return self.home.host()["applications"]["example"]["engines"]
    def command(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): code = nyx.main(list(args))
        return code, out.getvalue()

    def test_a_name_is_taken_back_when_its_job_or_its_application_is_gone(self):
        self.host.write_text(HOST + TABLE + 'renamed = "other"\n\n[applications.gone.engines]\npost = "other"\n')
        connect.job(self.home, "example", "renamed"); connect.job(self.home, "gone", "post")
        self.assertNotIn("= \"other\"\n", self.host.read_text().replace(HOST, "")); self.assertFalse([line for line in nyx.host_wrong(self.home, [self.app]) if "engines" in line]); self.assertIn("has no job 'renamed'", self.refused("example", "renamed")); self.assertIn("no application named 'gone'", self.refused("gone", "post"))
    def test_a_job_is_named_in_a_table_of_its_own_and_every_other_line_stays(self):
        said = connect.job(self.home, "example", "post", "other")
        self.assertEqual(said, ["post of example is done by other, and by no other engine", "  example: notes → plain", "  example: post → other"])
        self.assertEqual(self.host.read_text(), HOST + TABLE + 'post = "other"\n')
        connect.job(self.home, "example", "notes", "other"); self.assertEqual(self.host.read_text(), HOST + TABLE + 'notes = "other"\npost = "other"\n')   # the same table
        connect.job(self.home, "example", "post", "plain"); self.assertEqual(self.host.read_text(), HOST + TABLE + 'notes = "other"\npost = "plain"\n')
        said = connect.job(self.home, "example", "post"); self.assertEqual(said[0], "post of example takes the first engine allowed, in the order of host.toml")
        self.assertEqual(self.host.read_text(), HOST + TABLE + 'notes = "other"\n'); self.assertEqual(self.named(), {"notes": "other"})
        connect.job(self.home, "example", "post"); self.assertEqual(self.host.read_text(), HOST + TABLE + 'notes = "other"\n')   # none was named: nothing changes
    def test_what_stands_around_the_table_stays(self):
        around = HOST + '\n[applications.example.engines]   # by name\n# posts are short\npost = "plain"\n\n[applications.example]\nmonthly_cap = 5   # enough\n'
        self.host.write_text(around)
        connect.job(self.home, "example", "post", "other"); self.assertEqual(self.host.read_text(), around.replace('post = "plain"', 'post = "other"'))
        connect.job(self.home, "example", "post"); self.assertEqual(self.host.read_text(), around.replace('post = "plain"\n', "")); self.assertEqual(self.named(), {})
    def test_a_name_that_is_no_plain_word_is_written_in_quotes(self):
        host = {"applications": {}}
        self.assertEqual((connect.toml_key("a-b_1"), connect.toml_key("a.b"), connect.toml_key("é")), ("a-b_1", '"a.b"', '"é"'))
        first = connect.naming("[applications]\n", host, "a.b#c", "x=y", "one"); self.assertEqual(first, '[applications]\n\n[applications."a.b#c".engines]\n"x=y" = "one"\n')
        self.assertEqual(connect.naming(first, {"applications": {"a.b#c": {"engines": {"x=y": "one"}}}}, "a.b#c", "x=y", "two"), first.replace('"one"', '"two"'))
    def test_what_nyx_check_would_refuse_is_refused_and_nothing_is_written(self):
        self.assertIn("is a coding engine, and this job changes no files", self.refused("example", "notes", "hand"))
        self.assertIn("engine 'nobody' is not set up on this computer", self.refused("example", "notes", "nobody"))
        self.assertIn("notes, post", self.refused("example", "nothing", "other"))   # the jobs it has
        self.assertIn("no application named 'nowhere'", self.refused("nowhere", "notes", "other"))
        self.assertIn("notes, post", self.refused("example", "nothing"))
        (self.app / ".nyx/app.toml").write_text("not settings"); self.commit("broken")
        self.assertIn("not usable", self.refused("example", "notes", "other"))
    def test_a_table_written_inline_is_left_to_the_owner(self):
        self.host.write_text(HOST + '\n[applications.example]\nengines = { post = "other" }\n'); before = self.host.read_text()
        for args in (("post", "plain"), ("notes", "plain"), ("post",)): self.assertIn("by hand", self.refused("example", *args))
        connect.job(self.home, "example", "post", "other"); self.assertEqual(self.host.read_text(), before)   # it says so already
    def test_the_command_names_a_job_and_takes_the_name_back(self):
        code, said = self.command("connect", "job", "example", "post", "other"); self.assertEqual(code, 0); self.assertIn("post of example is done by other", said); self.assertEqual(self.named(), {"post": "other"})
        self.assertIn("notes draft (plain, by the order) · post approve (other, named)", self.command("status")[1])
        before = self.host.read_text(); code, said = self.command("connect", "job", "example", "post", "nobody")
        self.assertEqual((code, self.host.read_text()), (4, before)); self.assertIn("Nothing was changed.", said)
        self.assertEqual(self.command("connect", "job", "example", "post", "--order")[0], 0); self.assertEqual(self.named(), {})
        self.assertIn("post approve (plain, by the order)", self.command("status")[1]); self.assertEqual(self.command("connect", "job", "example", "post")[0], 2)
    def test_the_status_the_page_and_the_interface_say_which_engine_and_whether_it_was_named(self):
        connect.job(self.home, "example", "post", "other")
        for found in (service.status(self.home), api.answer(self.home, "/status", {})):
            self.assertEqual(found["applications"]["example"]["engines"], {"notes": {"engine": "plain", "named": False, "problem": ""}, "post": {"engine": "other", "named": True, "problem": ""}})
            self.assertEqual(found["applications"]["example"]["jobs"], {"notes": "draft", "post": "approve"})
        self.assertEqual({one["job"]: (one["engine"], one["named"]) for one in service.agents(self.home)}, {"notes": ("plain", False), "post": ("other", True)})
        page = ui.page(self.home, "token", view="agents"); self.assertIn("other, named", page); self.assertIn("plain, by the order", page)
        self.assertIn("<dt>engine</dt><dd>other, named</dd>", ui.page(self.home, "token", box=("example", "job/post")))
        self.host.write_text(self.host.read_text().replace('post = "other"', 'post = "nobody"'))   # by hand: it has no engine, and the owner's name for it is why
        post = service.status(self.home)["applications"]["example"]["engines"]["post"]; self.assertEqual((post["engine"], post["named"]), ("", True)); self.assertIn("nobody", post["problem"])
        self.assertTrue(service.by_words(post).startswith("no engine: ")); self.assertIn("no engine: engine", ui.page(self.home, "token", view="agents"))
        (self.app / ".nyx/app.toml").write_text("not settings"); self.commit("broken"); self.assertEqual(service.status(self.home)["applications"]["example"]["engines"], {})
    def test_an_engine_outside_this_computer_is_shown_as_it_stands_in_its_month(self):
        self.host.write_text('owner = "the-owner"\n[engines.cloud]\nkind = "model"\nruns = "outside"\nurl = "https://model.example.com"\nmodel = "m"\nmonthly_cap = 2\n')
        shown = lambda: {(one["engine"], one["problem"]) for one in service.agents(self.home)}
        self.assertEqual(shown(), {("cloud", "")})
        st = self.home.state()
        for _ in range(2): st.start("example", "asked cloud")
        st.db.commit(); st.db.close()
        ((engine, problem),) = shown(); self.assertEqual(engine, ""); self.assertIn("2 of 2", problem)


if __name__ == "__main__":
    unittest.main()
