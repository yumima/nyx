# SPDX-License-Identifier: AGPL-3.0-only
"""The report says what was handed to a person to post and left open for 7 days, until they answer."""
import pathlib, shutil, subprocess, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service
import test_path

DAY = 86400
Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class ReportByHand(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        path, old = self.app / ".nyx/app.toml", 'connector = "file"\nlocation = "outbox.jsonl"'
        text = path.read_text(); self.assertIn(old, text)
        path.write_text(text.replace(old, 'connector = "by-hand"\nlocation = "https://post.example.com/new"')); self.commit("by hand")
    def handed(self):
        """The id of one item that has its yes and is a person's to post."""
        item = self.waiting(); self.assertEqual(self.yes(item)["result"], "yours to post")
        return item["id"]
    def after(self, seconds):
        """The clock, so much later."""
        return unittest.mock.patch("time.time", return_value=time.time() + seconds)

    def test_nothing_is_said_before_seven_days(self):
        self.handed()
        self.assertEqual(service.report(self.home)["unposted"], [])
        with self.after(6 * DAY): self.assertEqual(service.report(self.home)["unposted"], [])
    def test_after_seven_days_it_is_said_whatever_days_the_report_covers(self):
        id = self.handed()
        with self.after(7 * DAY + 5):
            for days in (7, 1):
                self.assertEqual(service.report(self.home, days)["unposted"], [{"id": id, "app": "example", "kind": "outbox", "days": 7}])
                (line,) = [line for line in service.report_lines(self.home, days) if "yours to post for 7 days" in line]
                self.assertTrue(line.startswith(f"example · outbox · {id[:8]}: ")); self.assertIn(f"nyx posted {id[:8]} [address]", line); self.assertIn(f'nyx posted {id[:8]} --not "<why>"', line)
        self.assertEqual(service.item(self.home, id)["status"], run.YOURS)   # said, and nothing else
    def test_one_that_was_posted_is_no_longer_said_and_is_counted(self):
        id = self.handed(); self.assertEqual(service.posted(self.home, id, "", "the-owner")["result"], "done")
        with self.after(8 * DAY): self.assertEqual(service.report(self.home)["unposted"], [])
        lines = service.report_lines(self.home)
        self.assertTrue(any(line.startswith("example · outbox · ") and "no address given" in line for line in lines), lines)
        self.assertTrue(any(line.startswith("example · post: ") and "1 by-hand posted" in line for line in lines), lines)
    def test_one_that_was_not_posted_is_no_longer_said_and_was_not_sent(self):
        id = self.handed(); self.assertEqual(service.not_posted(self.home, id, "no time", "the-owner")["result"], "not posted")
        with self.after(8 * DAY): self.assertEqual(service.report(self.home)["unposted"], [])
        self.assertEqual(service.report(self.home)["sent"], []); self.assertFalse(any("What was sent" in line for line in service.report_lines(self.home)))
    def test_with_an_applications_name_only_its_items_are_said(self):
        other = self.root / "second"; shutil.copytree(self.app, other)
        path = other / ".nyx/app.toml"; path.write_text(path.read_text().replace('name = "example"', 'name = "second"'))
        for words in (["add", "-A"], ["commit", "-qm", "second"], ["update-ref", "refs/remotes/origin/main", "HEAD"]):
            subprocess.run(["git", "-C", str(other), "-c", "user.name=t", "-c", "user.email=t@example.com", *words], check=True, capture_output=True)
        (self.home.config / "apps").write_text(f"{self.app}\n{other}\n")
        run.cycle(self.home, test_path.ENGINES)
        for item in service.inbox(self.home): self.assertEqual(self.yes(item)["result"], "yours to post")
        with self.after(8 * DAY):
            self.assertEqual({one["app"] for one in service.report(self.home)["unposted"]}, {"example", "second"})
            for name in ("example", "second"):
                self.assertEqual([one["app"] for one in service.report(self.home, app=name)["unposted"]], [name])
                self.assertEqual([line.split(" · ")[0] for line in service.report_lines(self.home, app=name) if "yours to post for" in line], [name])


if __name__ == "__main__":
    unittest.main()
