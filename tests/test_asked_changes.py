# SPDX-License-Identifier: AGPL-3.0-only
"""The changes a named reviewer asks for on an open pull request are read at the code host and kept; nobody else's words are."""
import pathlib, sys, tempfile, time, types, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import codehost, run, state

HEAD, EARLIER = "a" * 40, "b" * 40
REF = "https://code.example/owner/example/pull/2"
PULL = "/repos/owner/example/pulls/2"


def said(state="CHANGES_REQUESTED", by="chief", commit=HEAD, id=1, body="Say why."):
    return {"id": id, "user": {"login": by}, "state": state, "body": body, "commit_id": commit}


class CodeHost(unittest.TestCase):
    """One open pull request of Nyx's at a code host whose answers each test gives."""
    def setUp(self):
        self.asked = []
        self.config = {"name": "example", "repo": "owner/example", "code_host": {"connector": "github"}, "authority": {"people": ["me", "nyx"], "reviewers": ["chief"]}}
        self.host = {}
        self.pull = {"state": "open", "head": {"sha": HEAD}, "body": "A change.\n\n<!-- nyx:a1 -->", "user": {"login": "nyx"}}
        self.item = {"kind": "pull-request", "id": "a1", "app": "example", "job": "builder", "status": run.HELD, "reason": "as it was", "ref": REF, "content": {"commit": HEAD}}

    def patched(self, there, remarks=(200, []), **answers):
        """The code host with these reviews; `answers` puts another answer in the place of the pull request's or the reviews'."""
        def ask(table, token, method, path, body=None):
            self.asked.append((method, path))
            parts = urllib.parse.urlsplit(path)
            if parts.path == PULL:
                return answers.get("pull", (200, self.pull))
            if parts.path == f"{PULL}/reviews":
                page = int(urllib.parse.parse_qs(parts.query)["page"][0])
                return answers.get("reviews", (200, there[(page - 1) * 100:page * 100]))
            if parts.path == f"{PULL}/comments":
                page = int(urllib.parse.parse_qs(parts.query)["page"][0])
                return remarks if remarks[1] is None else (remarks[0], remarks[1][(page - 1) * 100:page * 100])
            raise AssertionError(f"asked for {path}")
        return unittest.mock.patch.multiple(codehost, ask=ask, token_of=lambda home, config: "token")


class Asked(CodeHost):
    def review(self, *reviews, **answers):
        with self.patched(list(reviews), **answers):
            return codehost.review(types.SimpleNamespace(host=lambda: self.host), types.SimpleNamespace(config=self.config), self.item, self.host)

    def nobody(self, *reviews):
        self.assertEqual(self.review(*reviews), {"head": HEAD, "asked": []})

    def test_a_named_reviewers_words_are_returned_with_their_remarks_on_lines(self):
        remarks = 200, [{"path": "price.py", "line": 3, "body": "Why 12?", "pull_request_review_id": 1}, {"path": "old.py", "line": None, "original_line": 7, "body": "Gone?", "pull_request_review_id": 1},
                        {"path": "whole.py", "line": None, "body": "All of it.", "pull_request_review_id": 1}, {"path": "price.py", "line": 4, "body": "A stranger's.", "pull_request_review_id": 9}]
        self.assertEqual(self.review(said(), remarks=remarks), {"head": HEAD, "asked": [{"by": "chief", "text": "Say why.\nprice.py, line 3: Why 12?\nold.py, line 7: Gone?\nwhole.py: All of it.", "ids": [1]}]})
        self.assertIn(("GET", f"{PULL}/comments?per_page=100&page=1"), self.asked)

    def test_the_capitals_of_a_login_do_not_matter(self):
        self.assertEqual(self.review(said(by="Chief"))["asked"], [{"by": "Chief", "text": "Say why.", "ids": [1]}])

    def test_nobody_else_and_nothing_older_counts(self):
        self.nobody()
        self.nobody(said(by="stranger"))
        self.nobody(said(by="nyx"))   # named, and the account the pull request was opened with
        self.nobody(said(commit=EARLIER))
        self.nobody(said("COMMENTED"))
        self.nobody(said("DISMISSED"))
        self.nobody(said(), said("APPROVED", id=2))
        self.nobody({**said(), "user": None}, "no review")

    def test_every_request_a_reviewer_still_stands_by_is_kept(self):
        self.assertEqual(self.review(said(), said(id=2, body="Also rename it."))["asked"], [{"by": "chief", "text": "Say why.\nAlso rename it.", "ids": [1, 2]}])
        self.assertEqual(self.review(said(), said("DISMISSED", id=2))["asked"], [{"by": "chief", "text": "Say why.", "ids": [1]}])
        self.assertEqual(self.review(said(), said("APPROVED", id=2), said(id=3, body="One more."))["asked"], [{"by": "chief", "text": "One more.", "ids": [3]}])
        many = 200, [{"path": "a.py", "line": n, "body": "x", "pull_request_review_id": 1} for n in range(130)]
        self.assertEqual(self.review(said(), remarks=many)["asked"][0]["text"].count("a.py"), 130)

    def test_a_comment_after_a_request_leaves_it_standing(self):
        self.assertEqual([one["by"] for one in self.review(said(), said("COMMENTED", id=2))["asked"]], ["chief"])

    def test_remarks_that_are_not_there_are_said_and_an_unclear_answer_is_none(self):
        self.assertEqual(self.review(said(), remarks=(404, None))["asked"][0]["text"], "Say why.\n(its remarks on single lines could not be read)")
        self.assertIsNone(self.review(said(), remarks=(500, None)))

    def test_a_long_review_is_cut_and_says_so(self):
        text = self.review(said(body="x" * (codehost.LONGEST_ASKED + 1)))["asked"][0]["text"]
        self.assertEqual(text, "x" * codehost.LONGEST_ASKED + "\n(cut here: the review is longer)")
        self.assertTrue(self.review(said(body="x" * (codehost.LONGEST_ASKED + 1)), said(id=2, body="Also rename it."))["asked"][0]["text"].endswith("longer)\nAlso rename it."))   # the newest is never what is cut away

    def test_every_page_is_read_and_too_many_are_none(self):
        others = [said(by="stranger")] * 100
        self.assertEqual(len(self.review(*others, said())["asked"]), 1)
        self.assertIsNone(self.review(*others * 10))

    def test_what_can_not_be_told_is_none(self):
        for status in (0, 500):
            self.assertIsNone(self.review(said(), pull=(status, None)))
            self.assertIsNone(self.review(said(), reviews=(status, None)))
        for change in ({"body": "A person's own."}, {"state": "closed"}, {"head": None}):
            self.assertIsNone(self.review(said(), pull=(200, {**self.pull, **change})), change)

    def test_nothing_is_asked_where_there_are_no_reviews_or_the_rule_is_waived(self):
        self.host = {"applications": {"example": {"review_rule": "waived"}}}
        self.assertIsNone(self.review(said()))
        self.host, self.config["code_host"] = {}, {"connector": "git"}
        self.assertIsNone(self.review(said()))
        self.assertEqual(self.asked, [])


class Kept(CodeHost):
    """The same, as Nyx's record keeps it."""
    def setUp(self):
        super().setUp()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.st = state.State(pathlib.Path(temporary.name) / "state.db")
        self.addCleanup(self.st.db.close)

    def test_one_commit_has_one_row_and_its_words_are_emptied_with_the_item(self):
        self.st.add_item("a1", "example", "builder", "pull-request", {"title": "a change"}, {"P"})
        self.st.round_asked("a1", HEAD, "chief", "chief:\nSay why.")
        self.st.round_asked("a1", HEAD, "chief", "chief:\nSay it in the test.")
        (one,) = self.st.rounds("a1")
        self.assertEqual((one["base"], one["who"], one["asked"], one["stands"]), (HEAD, "chief", "chief:\nSay it in the test.", "asked"))
        self.st.set_item("a1", run.DONE, "merged")
        self.assertEqual(self.st.forget_items(time.time() + 60, (run.HELD,)), 1)
        self.assertEqual([one["asked"] for one in self.st.rounds("a1")], [""])

    def test_a_request_is_said_once_without_its_words_and_taken_back_with_it(self):
        self.st.add_item("a1", "example", "builder", "pull-request", {"commit": HEAD}, ())
        self.st.set_item("a1", run.HELD, "as it was", REF)
        home, application, lines = types.SimpleNamespace(host=lambda: self.host), types.SimpleNamespace(config=self.config), []
        def look(*reviews):
            with self.patched(list(reviews)), unittest.mock.patch.object(run, "record", lambda home, **entry: lines.append(entry)):
                return run.reviewed(home, self.st, application, self.st.item("a1"))
        self.assertEqual(look(), (run.HELD, "as it was"))
        for _ in range(2):
            self.assertEqual(look(said()), (run.HELD, f"open for the authority at {REF}: chief asked for changes"))
        self.assertEqual([(line["stage"], line["result"], line["by"], line["ref"]) for line in lines], [("act", "changes asked", "chief", REF)])
        self.assertNotIn("Say why.", str(lines) + self.st.item("a1")["reason"])
        self.assertEqual([one["asked"] for one in self.st.rounds("a1")], ["chief:\nSay why."])
        self.assertEqual(look(said(), said("APPROVED", id=2)), (run.HELD, f"open for the authority at {REF}: review and merge are theirs"))
        self.assertEqual(self.st.rounds("a1"), [])
        look(said()); self.pull["head"] = {"sha": EARLIER}   # the reviewer put it right in a commit of their own: it is theirs from then on
        for _ in range(2):
            self.assertEqual(look(said()), (run.HELD, f"open for the authority at {REF}: its branch holds a commit Nyx did not make, so Nyx hands it back; what becomes of it is theirs"))
        self.assertEqual((self.st.rounds("a1")[-1]["base"], self.st.rounds("a1")[-1]["stands"]), (EARLIER, "handed")); self.assertEqual([line["result"] for line in lines].count("handed back"), 1)
        self.pull["head"] = {"sha": HEAD}; self.st.say("no/a1", "me"); self.st.set_item("a1", run.HELD, "me said no, but it is still open there")
        self.assertEqual(look(said()), (run.HELD, "me said no, but it is still open there"))   # a no that was not heard yet is not talked over


if __name__ == "__main__":
    unittest.main()
