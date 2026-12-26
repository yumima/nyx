# SPDX-License-Identifier: AGPL-3.0-only
"""What an application no longer listed left behind: the owner of this computer lets it go, nobody else does, and nothing outside is touched."""
import contextlib, io, os, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run, service
import test_path
from test_needs import Kept, PULL

DOES = "Nyx forgets it here; its branch and anything open at the code host stay as they are"


class LetGo(Kept):
    def list(self, *paths): (self.home.config / "apps").write_text("".join(f"{path}\n" for path in paths))
    def noes(self): return [line for line in service.log(self.home, limit=None) if line.get("stage") == "no"]
    def refused(self, id, who):
        """This no is refused and changes nothing: the reason."""
        before = service.item(self.home, id); said = service.reject(self.home, id, who)
        self.assertEqual(said["result"], "refused", said); self.assertEqual(service.item(self.home, id), before); self.assertEqual(self.noes(), [])
        return said["reason"]

    def test_the_button_lets_it_go_and_touches_neither_its_branch_nor_the_code_host(self):
        item = self.pull("1", ref=PULL); commit = run.git(self.app, "rev-parse", "nyx/fix-1"); self.list()
        found = self.need(item); self.assertEqual((found["yours"], self.labels(found)), (True, ["In a terminal", "Let it go"])); self.assertEqual(found["options"][1]["does"], DOES)
        body = self.ask("GET", "/?view=needs")[1]
        for text in ('aria-label="Let it go: change 1"', 'action="/reject"'): self.assertIn(text, body)
        with unittest.mock.patch.object(service.codehost, "withdraw") as withdraw, unittest.mock.patch.object(run, "drop_branch") as drop:
            status, _, where, _ = self.ask("POST", "/reject", {"token": self.token(), "id": "1", "letting": "yes"})
        self.assertEqual(status, 303); withdraw.assert_not_called(); drop.assert_not_called()
        self.assertEqual(run.git(self.app, "rev-parse", "nyx/fix-1"), commit)
        body = self.ask("GET", where)[1]
        for text in ('class="came good"', "Let go.", "Nothing needs you"): self.assertIn(text, body)
        self.assertNotIn("Was this right?", body)
        item = service.item(self.home, "1"); self.assertEqual((item["status"], item["ref"]), ("let go", PULL))
        (line,) = self.noes(); self.assertEqual((line["result"], line["by"]), ("let go", "the-owner"))
    def test_the_command_lets_go_of_each_open_state_and_it_says_nothing_about_the_job(self):
        for id, status in (("e1", run.WAITING), ("e2", run.HELD), ("e3", run.YOURS)): self.keep(id, "outbox", {"text": "Hello " + id}, status)
        self.list()
        for id in ("e1", "e2", "e3"):
            with contextlib.redirect_stdout(io.StringIO()), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}): self.assertEqual(nyx.main(["reject", id]), 0)
            self.assertEqual(service.item(self.home, id)["status"], "let go")
        self.assertEqual(service.needs(self.home), []); self.assertEqual(self.sent(), [])
        record = service.records(self.home)["example", "post"]; self.assertEqual({name: record[name] for name in ("right", "wrong", "open", "unjudged")}, {"right": 0, "wrong": 0, "open": 0, "unjudged": 3})
        self.list(self.app); self.assertEqual(service.inbox(self.home), [])   # listed again, what was let go stays closed
        said = service.reject(self.home, "e1", "the-owner"); self.assertEqual(said["result"], "refused"); self.assertIn("no waiting item", said["reason"])
    def test_only_the_owner_of_this_computer_lets_go(self):
        self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING); self.list()
        for who in ("a-stranger", "", None): self.assertIn("is not the owner of this computer", self.refused("e1", who))
        (self.home.config / "host.toml").write_text(test_path.HOST.replace('"the-owner"', '"someone-else"'))
        self.assertIn("is not the owner of this computer", self.refused("e1", "the-owner"))   # the application's settings name them, and it is not listed
        self.assertEqual(service.reject(self.home, "e1", "someone-else")["result"], "let go")
    def test_a_button_of_an_old_page_closes_nothing_once_it_is_listed_again(self):
        self.pull("1", ref=PULL)
        with unittest.mock.patch.object(service.codehost, "withdraw") as withdraw, unittest.mock.patch.object(run, "drop_branch") as drop:
            self.ask("POST", "/reject", {"token": self.token(), "id": "1", "letting": "yes"})
        withdraw.assert_not_called(); drop.assert_not_called(); self.assertEqual(service.item(self.home, "1")["status"], "held"); self.assertEqual(self.noes(), [])
    def test_an_effect_that_was_cut_short_is_let_go_at_once_and_never_sent_again(self):
        self.keep("e1", "outbox", {"text": "Hello"}, run.HELD); self.list()
        def start(st):
            with self.assertRaises(KeyboardInterrupt): st.once("e1", "example", "post", "outbox", unittest.mock.Mock(side_effect=KeyboardInterrupt))
        self.record(start); said = service.reject(self.home, "e1", "the-owner"); self.assertEqual(said["result"], "let go")
        self.assertIn("can't be told whether it is outside", service.item(self.home, "e1")["reason"]); self.assertEqual(service.inbox(self.home), []); self.assertTrue(self.record(lambda st: st.started("e1")))   # the day's limit goes on counting it
    def test_with_no_owner_named_nobody_lets_go(self):
        item = self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING); (self.home.config / "host.toml").unlink(); self.list()
        self.assertEqual(self.labels(self.need(item)), ["In a terminal"]); self.refused("e1", "the-owner")
    def test_nothing_is_let_go_while_a_listed_application_cant_be_read(self):
        item = self.keep("e1", "outbox", {"text": "Hello"}, run.WAITING)
        (self.app / ".nyx/app.toml").write_text("not toml ["); self.commit("settings that can't be used")
        self.assertNotIn("Let it go", self.labels(self.need_as(item))); self.refused("e1", "the-owner")
        other = self.root / "another-folder"; self.app.rename(other); self.list(other)   # it stands under its folder's name now, and may be the one the item is of
        self.assertEqual(list(run.applications(self.home)), ["another-folder"])
        found = self.need_as(item); self.assertEqual(self.labels(found), ["In a terminal"]); self.assertIn("nyx check", found["options"][0]["does"])
        self.assertIn("may be it", self.refused("e1", "the-owner"))
    def test_what_came_after_it_is_skipped_and_what_it_stood_for_is_over(self):
        self.keep("i1", "item", {"title": "one"}, run.WAITING, job="notes"); self.keep("i2", "item", {"title": "two", "after": "one"}, run.DONE, job="notes")
        self.record(lambda st: (st.step("r", "input", lambda: ["shown"]), st.step("r", "made/i1", lambda: True), st.step("r", "made/i2", lambda: True), st.found("example", "notes", "k", "i1", "r")))
        self.list(); self.assertEqual(service.reject(self.home, "i1", "the-owner")["result"], "let go")
        word, _, why = self.record(lambda st: run.held_back(st, "example", st.item("i2"))); self.assertEqual((word, why), ("waits", "it was let go, so nothing is built for it here"))
        self.assertIsNone(self.record(lambda st: st.standing("example", "notes", "k")))


if __name__ == "__main__":
    unittest.main()
