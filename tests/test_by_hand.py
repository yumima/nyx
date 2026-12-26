# SPDX-License-Identifier: AGPL-3.0-only
"""An output a person carries out: Nyx hands the finished text over, sends nothing, and only the person's answer closes it."""
import contextlib, io, os, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, connectors, ledger, nyx, run, service
import test_path, test_ui

LINE = "Drafted with AI, approved by a person."   # the disclosure line of the fixture's output
PLACE = "https://post.example.com/new?from=web"
TABLE = {"connector": "by-hand", "location": PLACE, "max_a_day": 2}
Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in {**vars(test_path.Path), **vars(test_ui.Page)}.items() if not name.startswith("test_")})


class ByHand(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        path = self.app / ".nyx/app.toml"; old = 'connector = "file"\nlocation = "outbox.jsonl"'; text = path.read_text(); self.assertIn(old, text)
        path.write_text(text.replace(old, f'connector = "by-hand"\nlocation = "{PLACE}"')); self.commit("by hand")
    def made(self, title="New", text="It is out"):
        """One waiting item, made from a commit of its own."""
        (self.app / "note.txt").write_text(title); self.commit(title)
        content = {"title": title, "text": text, "tags": ["one", "two"]}
        run.cycle(self.home, {"plain": lambda app, job, *a: [{"kind": "outbox", "content": content}] if job == "post" else []})
        return next(one for one in service.inbox(self.home) if one["content"]["title"] == title)
    def handed(self, **content):
        item = self.made(**content); self.assertEqual(self.yes(item)["result"], "yours to post")
        return item["id"]
    def now(self, id): return service.item(self.home, id)
    def command(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}):
            code = nyx.main(list(args))
        return code, out.getvalue()

    def test_a_yes_hands_it_over_and_nothing_is_called(self):
        with unittest.mock.patch.object(connectors, "act", side_effect=AssertionError) as act, unittest.mock.patch.object(connectors, "call", side_effect=AssertionError) as call:
            id = self.handed(); run.cycle(self.home, {"plain": lambda *a: []})
            self.assertFalse(act.called or call.called)
        self.assertEqual(self.now(id)["status"], "yours to post")
        self.assertEqual([line["stage"] for line in service.timeline(self.home, id)], ["guard", "yes", "guard", "by-hand"])   # handed over once, never acted on
    def test_the_inbox_prints_the_address_and_the_words_to_copy(self):
        self.handed(text="It is\x1b[2J out\nnow"); code, said = self.command("inbox"); self.assertEqual(code, 0)
        self.assertIn(f"  post it at: {PLACE}\n  title:\nNew\n\n  text:\nIt is[2J out\nnow\n\n{LINE}\n\n  tags:\none\ntwo\n\n", said); self.assertNotIn("\x1b", said)
    def test_a_second_yes_and_a_no_are_refused(self):
        item = self.made(); self.yes(item)
        self.assertIn("yours to post", self.yes(item)["reason"])
        no = service.reject(self.home, item["id"], "the-owner"); self.assertEqual(no["result"], "refused"); self.assertIn("--not", no["reason"])
        self.assertEqual(self.now(item["id"])["status"], "yours to post")
    def test_the_persons_answer_closes_it_with_or_without_an_address(self):
        id, where = self.handed(), "https://post.example.com/1"
        self.assertEqual(self.command("posted", id[:8], where)[0], 0)
        self.assertEqual((self.now(id)["status"], self.now(id)["ref"]), ("done", where))
        last = service.timeline(self.home, id)[-1]; self.assertEqual([last[name] for name in ("stage", "result", "by", "ref")], ["by-hand", "posted", "the-owner", where])
        self.assertEqual(ledger.verify(self.home.ledger), []); self.assertEqual(self.command("posted", id[:8])[0], 4)   # it was answered
        other = self.handed(title="Another"); self.assertEqual(self.command("posted", other[:8])[0], 0); self.assertEqual(self.now(other)["status"], "done")
        said = "\n".join(service.report_lines(self.home)); self.assertIn(where + ":", said); self.assertIn("no address given:", said)
    def test_an_address_that_is_none_or_holds_too_much_is_refused(self):
        id = self.handed()
        for address in ("http://post.example.com/1", "https://me:pw" + "@post.example.com/1", "javascript:1", "https://post.example.com/" + "x" * 200, "https://post.example.com/?to=sam" + "@corp.com"):
            said = service.posted(self.home, id, address, "the-owner"); self.assertEqual(said["result"], "refused", address); self.assertIn("without an address", said["reason"])
            self.assertEqual(self.now(id)["status"], "yours to post")
    def test_only_a_person_the_application_names_answers(self):
        id = self.handed()
        for who in ("a-stranger", "", None):
            self.assertIn("not among the people", service.posted(self.home, id, "", who)["reason"]); self.assertIn("not among the people", service.not_posted(self.home, id, "no time", who)["reason"])
        self.assertEqual(self.now(id)["status"], "yours to post")
    def test_what_was_not_posted_says_why_and_counts_as_neither_right_nor_wrong(self):
        id = self.handed()
        self.assertEqual(self.command("posted", id[:8], "--not")[0], 2); self.assertEqual(service.not_posted(self.home, id, "  ", "the-owner")["result"], "refused")
        self.assertEqual(self.command("posted", id[:8], "--not", "the", "site", "was", "down")[0], 0)
        self.assertEqual(self.now(id)["status"], "not posted"); self.assertIn("the site was down", self.now(id)["reason"]); self.assertNotIn("the site was down", self.home.ledger.read_text())
        record = service.records(self.home)[("example", "post")]; self.assertEqual((record["right"], record["wrong"], record["unjudged"]), (0, 0, 1))
    def test_the_daily_limit_counts_each_hand_over_whatever_the_answer(self):
        items = [self.made(title=title) for title in ("One", "Two", "Three")]
        self.assertEqual([self.yes(item)["result"] for item in items], ["yours to post", "yours to post", "held"])
        service.not_posted(self.home, items[0]["id"], "no time", "the-owner"); run.cycle(self.home, {"plain": lambda *a: []})
        self.assertEqual(self.now(items[2]["id"])["status"], "held")
    def test_settings_that_make_no_sense_for_a_person_are_refused(self):
        text = (self.app / ".nyx/app.toml").read_text()
        wrong = lambda text: " ".join(nyx.load({"app.toml": text.encode(), "jobs/notes.md": b"x", "jobs/post.md": b"x", "cases/notes.toml": b"", "cases/post.toml": b""})[1])
        self.assertEqual(wrong(text), "")
        self.assertIn("never alone", wrong(text.replace("max_a_day = 2", "max_a_day = 2\nalone = true")))
        self.assertIn("needs no key", wrong(text.replace("max_a_day = 2", 'max_a_day = 2\nsecret = "k"').replace("[authority]", '[secrets]\nk = "a key"\n[authority]')))
        for location in ("http://post.example.com/new", "https://me:pw" + "@post.example.com/new", "out/posts.jsonl"):
            self.assertIn("must be the plain https address", wrong(text.replace(PLACE, location)), location)
    def test_no_request_reaches_a_connector(self):
        where = connectors.Where(self.home, "example", {})
        with self.assertRaises(connectors.NotReady): connectors.act(where, TABLE, "a1", {"text": "x"})
        with self.assertRaises(connectors.NotReady): connectors.undo(where, TABLE, {})
    def test_what_a_person_posted_is_not_undone_by_nyx(self):
        id = self.handed(); service.posted(self.home, id, "", "the-owner")
        said = service.undo(self.home, id, "the-owner"); self.assertEqual(said["result"], "refused"); self.assertIn("by hand", said["reason"]); self.assertEqual(self.now(id)["status"], "done")
    def test_connecting_says_that_it_needs_no_key(self):
        said = []; self.assertEqual(connect.application(self.home, "example", say=said.append), 0); self.assertIn("it needs no key", "\n".join(said))
        lines = connect.state_of(self.home); self.assertTrue(any(line.startswith("by hand    example") and PLACE in line for line in lines), lines)
        self.assertTrue(any(line.startswith("account    example") for line in lines), lines)   # it is no account at a network
    def test_it_earns_nothing_towards_acting_alone(self):
        id = self.handed(); service.posted(self.home, id, "", "the-owner"); st = self.home.state()
        try:
            config = run.applications(self.home)["example"].config; self.assertEqual(run.earned(st, config, "post", ("plain", "a")), 0)
            config["outputs"]["outbox"] |= {"connector": "mastodon"}; self.assertEqual(run.earned(st, config, "post", ("plain", "a")), 0)   # nor once the same output posts by itself
        finally: st.db.close()
    def test_the_words_handed_over_are_the_ones_the_yes_was_given_to(self):
        for own in ("Its own line.", "", None):
            output = {**TABLE, **({} if own is None else {"disclosure": own})}; apps = {"example": unittest.mock.Mock(config={"outputs": {"outbox": output}})}
            for content in ({"text": " It is out "}, {"text": "It is out", "disclosure": "Drafted with AI"}):
                item = {"app": "example", "kind": "outbox", "status": "yours to post", "content": content}
                fields, shown = dict(service.handed(apps["example"].config, item)["fields"]), service.sending(self.home, item, apps)
                self.assertEqual(fields["text"], shown["words"], (own, content)); self.assertEqual(set(fields) - {"text"}, set(shown["rest"]))
    def test_a_hand_over_that_was_cut_short_is_done_again(self):
        item = self.made(); st = self.home.state()
        try:
            st.approve(item["id"], run.agreed(run.applications(self.home)["example"].config, item), "the-owner")
            with self.assertRaises(KeyboardInterrupt): st.once(item["id"], "example", "post", "outbox", unittest.mock.Mock(side_effect=KeyboardInterrupt))
            self.assertEqual(run.carry(self.home, st, run.applications(self.home)["example"], st.item(item["id"]))[0], "yours to post")
        finally: st.db.close()
    def test_the_page_says_whose_it_is_and_offers_no_yes_or_no(self):
        item = self.made(); need = service.need(self.home, item, run.applications(self.home)); self.assertIn("handed to you to post at once", need["options"][0]["does"])   # said before the yes: Nyx sends nothing
        self.yes(item); body = self.ask("GET", f"/?item={item['id']}")[1]
        for text in ("Post this yourself at post.example.com, then say so.", f"nyx posted {item['id'][:8]} [address]"): self.assertIn(text, body)
        for text in ('action="/approve"', 'action="/reject"'): self.assertNotIn(text, body)
        told = service.came(self.home, "approve", item["id"], "yours to post: x"); self.assertEqual(told["tone"], "soon"); self.assertIn("yours to post", told["done"])


if __name__ == "__main__":
    unittest.main()
