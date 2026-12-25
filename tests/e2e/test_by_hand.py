# SPDX-License-Identifier: AGPL-3.0-only
"""An output a person carries out, end to end: drafted, shown, a no and a yes, handed over once, and closed by the person's word alone."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

PLACE, POST = "https://post.example.com/new", "https://post.example.com/1"
TEXT, LINE = "The price is on the first page now.", "Drafted with AI, approved by a person."
SETTINGS = f'''[outputs.forum]
connector = "by-hand"
location = "{PLACE}"
max_a_day = 2
disclosure = "{LINE}"
[jobs.forum-posts]
enabled = true
purpose = "write a post about a change"
reads = ["code"]
makes = ["forum"]
mode = "approve"
schedule = "on_commit"
'''


class ByHand(world.World):
    def connected(self):
        self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text() + SETTINGS); (self.app / ".nyx/jobs/forum-posts.md").write_text("Write one post.\n")
        (self.app / ".nyx/cases/forum-posts.toml").write_text('[[case]]\ninput = "A new price."\nmakes = 1\n'); self.merge(); self.assertIn("shop: ok", self.nyx("check"))
        self.assertIn("it needs no key", self.nyx("connect", "app", "shop", code=None))
    def made(self, title):
        """The one waiting post of this title, drafted by the model from a commit of its own."""
        (self.app / "note.txt").write_text(title); self.merge(); self.grok.says = lambda words: {"proposals": [{"kind": "forum", "content": {"title": title, "text": TEXT}}]}
        self.nyx("run", "shop", "forum-posts"); (one,) = [one for one in self.items("forum") if one["content"]["title"] == title]; return one["id"][:8]
    def test_a_post_is_handed_over_once_after_a_yes_and_closed_by_the_persons_word(self):
        self.connected(); id = self.made("First"); shown = self.nyx("show", id); self.assertIn(TEXT, shown); self.assertIn(LINE, shown)
        self.nyx("approve", id, typed=["n"], code=3); self.assertNotIn("post it at:", self.nyx("inbox", code=None))   # a no to the question hands nothing over
        self.assertIn("yours to post", self.nyx("approve", id, typed=["y"], code=3)); said = self.nyx("inbox", code=None); self.assertIn(f"post it at: {PLACE}", said); self.assertIn(f"{TEXT}\n\n{LINE}", said)
        self.nyx("run", "--once"); self.assertEqual([one["status"] for one in self.items("forum")], ["yours to post"])   # only the person closes it
        self.nyx("posted", id, POST); self.assertEqual(self.items("forum"), []); self.nyx("posted", id, POST, code=4)
        self.assertIn("by hand", self.nyx("undo", id, code=4)); self.assertIn(POST, self.nyx("report")); self.assertIn("verified", self.nyx("status"))
    def test_what_was_not_posted_says_why_and_a_rejected_post_is_never_handed_over(self):
        self.connected(); id = self.made("Second"); self.nyx("approve", id, typed=["y"], code=3); self.nyx("posted", id, "--not", "the", "site", "was", "down")
        self.assertEqual(self.items("forum"), []); self.assertIn("the site was down", self.nyx("show", id))
        id = self.made("Third"); self.nyx("reject", id); self.nyx("run", "--once"); self.assertEqual(self.items("forum"), []); self.assertNotIn("post it at:", self.nyx("inbox", code=None))


if __name__ == "__main__":
    unittest.main()
