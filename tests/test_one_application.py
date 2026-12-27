# SPDX-License-Identifier: AGPL-3.0-only
"""The owner looks at one application by itself: a query and its command take an application's name."""
import contextlib, io, os, pathlib, shutil, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run, service
import test_path
from test_path import ENGINES

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests


class Two(Fixture):
    """Two applications, example and another, each with one waiting item (job post) and one done (job notes)."""
    def setUp(self):
        Fixture.setUp(self)
        self.other = self.root / "another"; shutil.copytree(self.app, self.other)
        self.settings(lambda text: text.replace('name = "example"', 'name = "another"'))
        (self.home.config / "apps").write_text(f"{self.app}\n{self.other}\n")
        run.cycle(self.home, ENGINES)
    def settings(self, change):
        """Change the second application's settings on its main branch."""
        path = self.other / ".nyx/app.toml"; path.write_text(change(path.read_text()))
        for told in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "settings"], ["update-ref", "refs/remotes/origin/main", "HEAD"]):
            subprocess.run(["git", "-C", str(self.other), *told], check=True, capture_output=True)
    def command(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}):
            code = nyx.main(list(args))
        return code, out.getvalue()
    def below(self, body):
        """What a page shows under its header and under the row of tabs, which ends with the menu of the applications."""
        rest = body.split("</header>")[1]; return rest.split("</section>", 1)[1] if rest.startswith('<section class="hood') else rest


class One(Two):
    def test_status_of_one_application_counts_and_lists_that_one_alone(self):
        self.assertEqual(service.status(self.home)["items"]["waiting"], 2); self.assertEqual(sorted(service.status(self.home)["applications"]), ["another", "example"])
        one = service.status(self.home, "another")
        self.assertEqual((one["items"]["waiting"], one["items"]["done"], list(one["applications"])), (1, 1, ["another"]))
        with self.assertRaises(service.Unlisted) as refused: service.status(self.home, "nothing")
        self.assertIn("example", str(refused.exception)); self.assertIn("another", str(refused.exception))
        code, said = self.command("status", "another"); self.assertEqual(code, 0); self.assertIn("1 waiting", said); self.assertIn("another", said); self.assertNotIn("example", said)
        code, said = self.command("status", "nothing"); self.assertEqual(code, 4); self.assertIn("example", said); self.assertIn("another", said); self.assertNotIn("items", said)   # nothing is shown as empty
        self.assertIn("example", self.command("status")[1]); self.assertEqual(self.command("status", "another", "more")[0], 2)
        (self.home.config / "apps").write_text(f"{self.app}\n")   # one taken off the list is still looked at, while the record holds something of it
        gone = service.status(self.home, "another"); self.assertEqual((gone["items"]["waiting"], gone["applications"]), (1, {})); self.assertEqual(len(service.inbox(self.home, "another")), 1); self.assertEqual(self.command("log", "another")[0], 0)
        (self.app / ".nyx/app.toml").write_text("not settings"); self.commit("broken")   # and so is one whose settings can't be read now, by the name its items carry
        self.assertEqual(service.status(self.home, "example")["items"]["waiting"], 1)
        with self.assertRaises(service.Unlisted): service.status(self.home, "nothing")
        (self.home.config / "apps").write_text(f"{self.app}\n{self.other}\n")
        service.stop(self.home, "the-owner", "another")   # a stop of another application is not this one's
        self.assertEqual(service.status(self.home, "example")["alone"], {}); self.assertEqual(list(service.status(self.home, "another")["alone"]), ["another"])
    def test_the_inbox_of_one_application_holds_what_waits_for_it_alone(self):
        change = lambda text: text.replace('mode = "approve"', 'mode = "draft"')
        self.settings(change); path = self.app / ".nyx/app.toml"; path.write_text(change(path.read_text())); self.commit("settings")
        run.cycle(self.home, ENGINES)   # now each has one waiting item and one draft
        self.assertEqual([item["app"] for item in service.inbox(self.home, "another")], ["another"]); self.assertEqual(len(service.inbox(self.home)), 2)
        self.assertEqual([item["app"] for item in service.drafts(self.home, "another")], ["another"]); self.assertEqual(len(service.drafts(self.home)), 2)
        for query in (service.inbox, service.drafts):
            with self.assertRaises(service.Unlisted): query(self.home, "nothing")
        code, said = self.command("inbox", "another"); self.assertEqual(code, 0); self.assertNotIn("example", said); self.assertEqual(said.count("another ·"), 2); self.assertIn("kept as drafts", said)
        code, said = self.command("inbox", "nothing"); self.assertEqual(code, 4); self.assertIn("example", said)
        self.assertEqual(self.command("inbox")[1].count(" · post · "), 4); self.assertEqual(self.command("inbox", "another", "more")[0], 2)
    def test_the_report_of_one_application_counts_that_one_alone(self):
        told = service.report(self.home, 7, "another")
        self.assertEqual({app for app, job in told["counted"]}, {"another"}); self.assertEqual(told["waiting"], 1); self.assertEqual(service.report(self.home)["waiting"], 2)
        with self.assertRaises(service.Unlisted): service.report(self.home, 7, "nothing")
        self.assertEqual({line.get("app") for line in service.log(self.home, limit=None, app="another")}, {"another"})
        code, said = self.command("report", "another"); self.assertEqual(code, 0); self.assertNotIn("example", said)
        for words in ("another, the last 7 days", "Waiting for you: 1.", "another · notes: 1 not judged"): self.assertIn(words, said)
        self.assertIn("the last 3 days", self.command("report", "another", "3")[1])
        said = self.command("report", "3")[1]; self.assertIn("Nyx, the last 3 days", said); self.assertIn("example", said)
        self.settings(lambda text: text.replace('name = "another"', 'name = "2048"'))   # an application named in digits is its name, not a number of days
        self.assertIn("2048, the last 7 days", self.command("report", "2048")[1]); self.assertIn("2048, the last 3 days", self.command("report", "2048", "3")[1])
        self.settings(lambda text: text.replace('name = "2048"', 'name = "another"'))
        self.assertEqual([self.command("report", *words)[0] for words in (["nothing"], ["another", "0"], ["another", "x"], ["0"])], [4, 2, 2, 2])
        (self.home.config / "host.toml").write_text((self.home.config / "host.toml").read_text() + '[engines.far]\nkind = "model"\nruns = "outside"\nmonthly_cap = 9\n[applications.another]\nmonthly_cap = 5\n[applications.example]\nmonthly_cap = 4\n')
        said = self.command("report", "another")[1]; self.assertIn("another: asked far 0 of 5 times this month, its own cap", said); self.assertNotIn("example", said); self.assertNotIn("of 9 times", said)   # of an engine's lines, only its own count
    def test_the_log_of_one_application_holds_its_lines_alone_and_an_unlisted_name_is_refused(self):
        service.stop(self.home, "the-owner")   # so the ledger also holds a line of no application
        self.assertEqual([line["app"] for line in service.log(self.home, limit=1, app="another")], ["another"])   # the newest line is the stop's, and it is not counted in
        with self.assertRaises(service.Unlisted): service.log(self.home, app="nothing")
        code, said = self.command("log", "another"); self.assertEqual(code, 0); self.assertIn("another", said); self.assertNotIn("example", said)
        self.assertEqual(self.command("log", "another", "--refused"), (0, "")); self.assertEqual(self.command("log", "--refused")[0], 0)
        self.assertEqual(self.command("log", "nothing")[0], 4); self.assertEqual(self.command("log", "--refused", "another")[0], 2); self.assertIn("example", self.command("log")[1])


if __name__ == "__main__":
    unittest.main()
