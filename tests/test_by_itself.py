# SPDX-License-Identifier: AGPL-3.0-only
"""What an account may post without a yes: within bounds the owner set, each of which is shown refusing."""
import pathlib, sys, time, tomllib, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, guard, nyx, opening, run, service, ui
import test_guard, test_opening


AT = "https://api.x.com/@us"


class Bounds(unittest.TestCase):
    """The guard's rule, asked directly."""
    def ask(self, bounds=None, reads=("code",), said="The export keeps the order of the columns.", answers="", output=None, fields=("text",), jobs=None, elsewhere=False, **now):
        config = test_guard.config(mode="alone", makes=("report", "social"), reads=reads); config["outputs"]["social"] = {"connector": "x", "location": AT, "max_a_day": 20, "alone": True, "secret": "x"} | (output or {}); config["secrets"] = {"x": "posts"}; config["authority"]["people"] = ["ana", "ben"]
        config["sources"]["feedback"] = {"connector": "x", "location": AT, "secret": "x", "personal_data": True} if not elsewhere else config["sources"]["feedback"]
        config["jobs"].update({name: {**config["jobs"]["fix"], **one} for name, one in (jobs or {}).items()})
        calm = {**test_guard.CALM, "marks": [], "earned": 20, "effects_today": {"social": 0}, "minute": 600, "down": False, "touched": False, "posts": ["189"], "shown": "post 189 by sam\n\nDoes it run on my phone?", "own": ["https://shop.example", "https://host.example/me/shop"], "autopost": {"social": {"at": AT} | (bounds or {})}}
        return guard.decide({"job": "fix", "kind": "social", "id": "a1", "words": said, "answers": answers, "fields": fields}, config, {**calm, **now})
    def refused(self, words, *args, **more):
        found = self.ask(*args, **more); self.assertFalse(found.allowed, more); self.assertEqual(found.waits, "yes", found.reason); self.assertIn(words, found.reason)
    def test_within_the_bounds_it_posts(self):
        self.assertTrue(self.ask().allowed); self.assertTrue(self.ask({"after": 5, "a_day": 9, "hours": "22:00-11:00"}, earned=5, effects_today={"social": 8}).allowed)
        for words in ("See https://shop.example/new.", "(shop.example)", "https://host.example/me/shop?a=1", "Version 2.0 is out... enjoy! 10:30, 3/4 done", "Caf\u00e9 \u2600\ufe0f"): self.assertTrue(self.ask(said=words).allowed, words)
    def test_each_bound_refuses(self):
        self.refused("19 of", {}, earned=19); self.refused("4 of", {"after": 5}, earned=4); self.refused("record is unknown", {}, earned=None)
        self.refused("3 times today", {}, effects_today={"social": 3}); self.refused("from 08:00 to 09:00", {"hours": "08:00-09:00"}); self.refused("from 08:00", {"hours": "08:00-20:00"}, minute=None)
        self.refused("is down", {}, down=True); self.refused("unknown", {}, down=None); self.refused("can't be read", {}, said=None); self.refused("can't be taken back", {}, output={"connector": "tiktok", "location": "https://open.tiktokapis.com/@us"})
        self.refused("disclosure", {}, output={"disclosure": "Drafted with AI, approved by a person."}); self.refused("doesn't say alone", {}, output={"alone": False}); self.refused("waits for a yes", {}, output={"approvals": 2})
        self.refused("another account", {}, output={"location": "https://api.x.com/@them"}); self.refused("another account", {"at": "https://api.x.com/@them"})
    def test_the_owners_off_holds_whatever_else_is_set(self):
        self.refused("wait for them", {"off": True}); self.refused("wait for them", {"off": True}, alone=True); self.refused("can't be read", autopost={"social": {"after": 1}}, alone=True); self.refused("hasn't let", autopost={})
    def test_what_a_person_answers_waits(self):
        for words in ("You get a refund.", "We were HACKED", "Our lawyers say so", "A money-back promise", "your credit-card", "self harm", "He sued us", "re\u200bfund", "re\ufe0ffund", "re\u034ffund"): self.assertFalse(self.ask(said=words).allowed, words)
        for never, words in (("Acme", "Better than acme"), ("don't", "We don\u2019t do that"), ("Q&A", "A Q&A today"), ("C++", "In C++ now"), ("v2.0", "v2.0 is here"), ("$", "Only $5"), ("Dr. Smith", "says Dr. Smith")): self.refused("a person answers", {"never": [never]}, said=words)
        self.assertTrue(self.ask({"never": ["C++", "price"]}, said="A calm day").allowed)
    def test_no_way_of_writing_an_address_or_a_name_passes(self):
        for link in ("https://evil.example/x", "HTTPS://EVIL.EXAMPLE", "www.evil.example", "evil.example", "\u0435vil.example", "evil\u3002example", "evil\uff0eexample", "evil.\u092d\u093e\u0930\u0924", "https://shop.example.evil.example/", "http://10.0.0.1/", "https://shop.example:80/", "https://shop.example/\"https://evil.example/x",
                     "https://shop.example/\u201chttps://evil.example", "https://shop.example/]https://evil.example", "https://shop.example,evil.example", "https://host.example/evil/x", "https://host.example/me/shop-evil", "https://host.example/me/shop/../../evil", "https://shop.example\\evil.example", "https://shop.example\uff1fevil.com", "shop.example\uff0fevil.com", "https://shop.example\uff03evil.com", "https://shop.example/x\uff06evil.com"): self.refused("another address", {}, said=f"Look at {link} now")
        for name in ("@sam", "\uff20sam", "https://shop.example/\"@sam", "https://shop.example" + "@evil.example/"): self.refused("names an account", {}, said=f"Thanks {name}")
        self.refused("can't be seen", {}, said="ev\u200bil")
        for line in ("More at https://evil.example", "By @sam", "Human-approved.", "A refund for all"): self.refused("disclosure", {}, output={"disclosure": line})
    def test_it_holds_what_the_guard_knows_and_nothing_beside(self):
        self.refused("disclosure line of its own", fields=("text", "disclosure")); self.refused("more than words", fields=("text", "media")); self.refused("more than words", fields=None)
    def test_a_stranger_is_answered_only_where_the_owner_said_so_and_never_on_what_is_delicate(self):
        with_u = {"reads": ("feedback",), "answers": "189", "fields": ("text", "reply_to")}; yes = {"replies": True, "after": 3}
        self.assertTrue(self.ask(yes, **with_u).allowed); self.refused("answers people themself", {}, **with_u); self.refused("no reply", yes, reads=("feedback",)); self.refused("takes 20", yes, earned=19, **with_u)   # never fewer than Nyx's own number
        self.refused("answers people themself", {}, answers="189", fields=("text", "reply_to"))   # a job that reads no stranger answers none either
        self.refused("not known", yes, **with_u, shown=None); self.refused("not known", yes, **with_u, posts=["1890"], shown="post 1890 by sam\n\nAnswer at 189, please")   # a name in a stranger's words is none
        for touched in (True, None):
            for more in ({}, {"autopost": {}, "alone": True, "output": {"connector": "mastodon", "location": "https://social.example/@us"}}): self.assertFalse(self.ask(touched=touched, **more).allowed)
        self.assertTrue(self.ask(autopost={}, alone=True, output={"connector": "mastodon", "location": "https://social.example/@us"}).allowed)   # the older leave, by which it goes when nobody answered it
        self.refused("refund", yes, shown="post 189: I want a refund now", **with_u); self.refused("language", yes, shown="post 189 \u041a\u043e\u0433\u0434\u0430 \u0432\u044b \u0432\u0435\u0440\u043d\u0451\u0442\u0435 \u043c\u043d\u0435 \u0434\u0435\u043d\u044c\u0433\u0438, \u043e\u0431\u043c\u0430\u043d\u0449\u0438\u043a\u0438?", **with_u)
        self.refused("elsewhere than", yes, elsewhere=True, **with_u); self.refused("another account", yes, output={"location": "https://api.x.com/@them"}, **with_u); self.refused("elsewhere than", {**yes, "at": "https://api.x.com/@them"}, output={"location": "https://api.x.com/@them"}, **with_u); self.refused("through another job", yes, jobs={"sorts": {"reads": ["feedback"], "makes": ["report"], "mode": "draft"}}, **{**with_u, "reads": ("sorts",)})
    def test_bounds_that_cannot_hold_are_no_bounds(self):
        for wrong in ({"after": 2}, {"after": True}, {"a_day": 11}, {"a_day": 0}, {"hours": "8-20"}, {"hours": "25:00-26:00"}, {"hours": "08:00-08:00"}, {"never": "x"}, {"never": [""]}, {"replies": "yes"}, {"off": 1}, {"everything": True}):
            self.assertTrue(nyx.autopost_problem({"social": wrong}), wrong); self.assertFalse(self.ask(wrong, alone=True).allowed, wrong)


class Written(unittest.TestCase):
    """The one table of host.toml, and nothing else of it."""
    HOST = '# mine\nowner = "ana"\n\n[applications.a.autopost.x] # my note\n# keep this\nafter = 5\n\n# my own engine: key renewed in May\n[engines.e]\nkind = "coding"\n'
    def test_every_other_line_and_comment_stays(self):
        made = connect.tabled(self.HOST, tomllib.loads(self.HOST), "a", "autopost", "x", {"off": True}); self.assertEqual(made, self.HOST.replace("# my note\n# keep this\nafter = 5\n", "# my note\noff = true\n# keep this\n"))
        gone = connect.tabled(made, tomllib.loads(made), "a", "autopost", "x", None); self.assertIn("# my own engine: key renewed in May\n[engines.e]", gone); self.assertIn("# keep this", gone); self.assertNotIn("applications", gone)
        bare = 'owner = "ana"\n'; self.assertEqual(tomllib.loads(connect.tabled(bare, tomllib.loads(bare), "a", "autopost", "x", {"after": 5}))["applications"], {"a": {"autopost": {"x": {"after": 5}}}})
        inline = 'owner = "ana"\n[applications.a]\nautopost = {x = {after = 5}}\n'; self.assertRaises(connect.Refused, connect.tabled, inline, tomllib.loads(inline), "a", "autopost", "x", {"off": True})


class Switch(test_opening.Opening):
    """The owner's press, from the page to the two places it is written in."""
    def setUp(self):
        super().setUp(); self.open(); self.owner = service.owner(self.home); self.called = self.account(); self.where = "https://social.example/@shop"
        with self.named(): opening.posting(self.home, "shop", self.owner)
        self.before = self.host.read_text()
    def config(self): return run.applications(self.home)["shop"].config
    def let(self): return self.home.host()["applications"]["shop"].get("autopost")
    def test_only_the_owner_lets_it_and_the_press_takes_it_back_whole(self):
        for who in ("", nyx.CHIEF, "sam"): self.assertEqual(opening.by_itself(self.home, "shop", self.called, {}, who)["result"], run.REFUSED)
        for output, bounds in (("none", {}), (self.called, {"after": 1})): self.assertEqual(opening.by_itself(self.home, "shop", output, bounds, self.owner)["result"], run.REFUSED)
        self.assertEqual(self.host.read_text(), self.before)
        with self.named():
            self.assertEqual(opening.by_itself(self.home, "shop", self.called, {"after": 5}, self.owner)["result"], run.DONE); self.assertEqual(self.let(), {self.called: {"at": self.where, "after": 5}})
            self.assertTrue(self.config()["outputs"][self.called]["alone"]); self.assertEqual(self.config()["outputs"][self.called]["disclosure"], "Written with AI."); self.assertEqual({one["mode"] for one in self.config()["jobs"].values() if self.called in one["makes"]}, {"alone"})
            self.assertEqual(opening.by_itself(self.home, "shop", self.called, None, self.owner)["result"], run.DONE)
        self.assertEqual(self.config()["outputs"][self.called]["disclosure"], "Drafted with AI, approved by a person."); self.assertEqual(self.let(), {self.called: {"off": True}}); self.assertFalse(self.config()["outputs"][self.called].get("alone")); self.assertEqual({one["mode"] for one in self.config()["jobs"].values() if self.called in one["makes"]}, {"approve"})
    def test_taking_it_back_needs_nothing_of_the_applications_settings(self):
        with self.named(): opening.by_itself(self.home, "shop", self.called, {}, self.owner)
        (self.home.config / "projects" / "shop" / "mine.txt").write_text("not committed")
        self.assertEqual(opening.by_itself(self.home, "shop", self.called, None, self.owner)["result"], run.DONE); self.assertEqual(self.let(), {self.called: {"off": True}})
    def test_a_press_that_fails_half_way_lets_nothing(self):
        (self.home.config / "projects" / "shop" / "mine.txt").write_text("not committed")
        self.assertEqual(opening.by_itself(self.home, "shop", self.called, {}, self.owner)["result"], run.REFUSED); self.assertIsNone(self.let()); self.assertFalse(self.config()["outputs"][self.called].get("alone"))
        (self.home.config / "projects" / "shop" / "mine.txt").unlink()
        with unittest.mock.patch.object(connect, "renewed", side_effect=OSError("disk full")): self.assertEqual(opening.by_itself(self.home, "shop", self.called, {}, self.owner)["result"], run.REFUSED)
        self.assertFalse(self.config()["outputs"][self.called].get("alone"))
    def test_one_approved_for_later_never_goes_before_its_time(self):
        st = self.home.state(); job = next(name for name, one in self.config()["jobs"].items() if self.called in one["makes"]); st.add_item("a1", "shop", job, self.called, {"text": "Out now"}, ()); st.set_item("a1", run.HELD, "")
        st.approve("a1", run.agreed(self.config(), st.item("a1")), self.owner, later=time.time() + 9000); st.db.close(); self.assertIn("1 you had approved", opening.by_itself(self.home, "shop", self.called, {}, self.owner)["reason"])
        st = self.home.state(); action, now = run.question(self.home, st, run.applications(self.home)["shop"], st.item("a1")); st.db.close(); self.assertIs(now["touched"], True); self.assertFalse(run.guard.decide(action, self.config(), {**now, "earned": 99}).allowed)
    def test_new_bounds_that_could_not_be_finished_let_nothing_go(self):
        opening.by_itself(self.home, "shop", self.called, {"after": 100}, self.owner); real = run.state.State.unsay
        def broken(st, about):
            if about.startswith("waits/"): raise OSError("no room")
            return real(st, about)
        with unittest.mock.patch.object(run.state.State, "unsay", broken): self.assertIn("every post", opening.by_itself(self.home, "shop", self.called, {"after": 3}, self.owner)["reason"])
        st = self.home.state(); self.assertEqual(run.autopost(self.home, st, "shop"), {self.called: {"off": True}}); st.db.close()
        with unittest.mock.patch.object(connect, "renewed", side_effect=OSError("no room")): opening.by_itself(self.home, "shop", self.called, {"after": 3}, self.owner)
        st = self.home.state(); self.assertEqual(run.autopost(self.home, st, "shop"), {self.called: {"off": True}}); st.db.close()   # it waited before, and waits still
        self.assertEqual(opening.by_itself(self.home, "shop", self.called, {"after": 7}, self.owner)["result"], run.DONE)
        with unittest.mock.patch.object(connect, "renewed", side_effect=OSError("no room")): opening.by_itself(self.home, "shop", self.called, {"after": 3}, self.owner)
        st = self.home.state(); self.assertEqual(run.autopost(self.home, st, "shop")[self.called].get("after"), 7); st.db.close()   # as it was
    def test_a_table_written_by_hand_does_not_keep_the_leave(self):
        opening.by_itself(self.home, "shop", self.called, {}, self.owner); text = self.host.read_text(); self.host.write_text(text.replace("[applications.shop.autopost.", "[ applications.shop.autopost."))
        self.assertEqual(opening.by_itself(self.home, "shop", self.called, None, self.owner)["result"], run.DONE); st = self.home.state(); self.assertEqual(run.autopost(self.home, st, "shop"), {self.called: {"off": True}}); st.db.close(); self.assertIn("every post waits", ui.launch(self.home, "k", "shop"))
        self.host.write_text(text); self.assertEqual(opening.by_itself(self.home, "shop", self.called, {}, self.owner)["result"], run.DONE); st = self.home.state(); self.assertNotIn("off", run.autopost(self.home, st, "shop")[self.called]); st.db.close()
    def test_another_output_of_the_same_job_is_not_let_go_with_it(self):
        place = self.home.config / "projects" / "shop"; text = (place / ".nyx/app.toml").read_text(); job = "marketing"
        text = opening.in_job(text, job, "makes", [self.called, "notes"]) + '\n[outputs.notes]\nconnector = "file"\nlocation = "notes.jsonl"\nmax_a_day = 5\nalone = true\n'; (place / ".nyx/app.toml").write_text(text); self.at(place, "commit", "-qam", "notes"); self.assertIsNotNone(self.config())
        self.host.write_text(connect.setting(self.host.read_text(), tomllib.loads(self.host.read_text()), "shop", "alone", "open")); result = opening.by_itself(self.home, "shop", self.called, {}, self.owner); self.assertEqual(result["result"], run.REFUSED); self.assertIn("notes", result["reason"]); self.assertIsNone(self.let())
    def test_what_the_guard_is_told_is_what_is_sent_and_whether_it_is_up_is_not_guessed(self):
        st = self.home.state(); config = self.config(); job = next(name for name, one in config["jobs"].items() if self.called in one["makes"])
        try:
            st.add_item("a1", "shop", job, self.called, {"text": "Hello", "link": "https://x.example", "disclosure": "more"}, ()); action, now = run.question(self.home, st, run.applications(self.home)["shop"], st.item("a1"))
            self.assertEqual((action["words"], action["fields"]), ("Hello\nhttps://x.example", ["disclosure", "link", "text"])); self.assertIs(now["down"], False)
            self.assertIsNone(run.fallen(st, config, ["https://shop.example"])); config["monitor"]["urls"] = ["https://shop.example"]; self.assertIsNone(run.fallen(st, config))
            for ago, ok, down in ((3000, True, None), (900, True, False), (600, None, None), (300, True, False), (1, False, None)): st.tried("shop", "https://shop.example", time.time() - ago, ok); self.assertIs(run.fallen(st, config), down, ago)
            st.tried("shop", "https://shop.example", time.time(), True); self.assertIs(run.fallen(st, config, ["https://shop.example/home"]), False); self.assertIsNone(run.fallen(st, config, ["https://two.example"]))
        finally: st.db.close()
    def test_the_page_shows_how_far_it_is_and_takes_the_bounds(self):
        self.assertIn("every post waits for your yes", ui.launch(self.home, "k", "shop")); form = {"app": "shop", "output": self.called, "on": "yes", "after": "4", "a_day": "2", "hours": "08:00 - 20:00", "never": "Acme, price"}
        self.assertEqual(self.ask("POST", "/by-itself", form)[0], 403); self.assertIsNone(self.let())
        with self.named(): self.assertIn("It+posts+by+itself", self.ask("POST", "/by-itself", {**form, "token": self.token()})[2])
        self.assertEqual(self.let(), {self.called: {"at": self.where, "after": 4, "a_day": 2, "hours": "08:00-20:00", "never": ["Acme", "price"], "replies": False}}); self.assertIn("0 of 4 approved", ui.launch(self.home, "k", "shop"))
        with self.named(): self.assertIn("Not+changed", self.ask("POST", "/by-itself", {**form, "a_day": "99", "token": self.token()})[2])
        self.assertEqual(self.let()[self.called]["a_day"], 2)


for name in dir(test_opening.Opening):   # its stand-ins are wanted here, not its tests
    if name.startswith("test_"): setattr(Switch, name, None)


if __name__ == "__main__": unittest.main()
