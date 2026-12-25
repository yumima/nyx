# SPDX-License-Identifier: AGPL-3.0-only
"""A Facebook Page, end to end: connected with its token, its comments and figures read, and a post and an answer sent once, each after its yes, and taken back."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

SETTINGS = '''[secrets]
page-key = "the Page's access token"
[sources.page]
connector = "facebook"
location = "https://graph.facebook.com/1000"
secret = "page-key"
[sources.page-figures]
connector = "facebook"
location = "https://graph.facebook.com/1000/figures"
secret = "page-key"
[jobs.page-reader]
enabled = true
purpose = "sort what people write under the Page's posts"
reads = ["page", "page-figures"]
makes = ["item"]
mode = "draft"
schedule = "hourly"
'''

WRITER = SETTINGS.partition("[jobs.")[0] + '''[outputs.page-post]
connector = "facebook"
location = "https://graph.facebook.com/1000"
secret = "page-key"
max_a_day = 3
disclosure = "Drafted with AI, approved by a person."
[jobs.page-writer]
enabled = true
purpose = "answer what people ask under the Page's posts, and say what is new"
reads = ["page"]
makes = ["page-post"]
mode = "approve"
schedule = "hourly"
'''
LINE = "\n\nDrafted with AI, approved by a person."


class Facebook(world.World):
    def writing(self):
        self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text() + WRITER); (self.app / ".nyx/jobs/page-writer.md").write_text("Answer each question.\n")
        (self.app / ".nyx/cases/page-writer.toml").write_text('[[case]]\ninput = "Does it work?"\nmakes = 1\n'); self.merge(); self.assertIn("shop: ok", self.nyx("check"))
        said = self.nyx("connect", "app", "shop", typed=[self.facebook.key], code=None); self.assertIn("source page: signs in as 1000", said); self.assertIn("output page-post: not connected", said); self.assertIn("lacks pages_manage_posts, pages_manage_engagement", said)
        self.facebook.scopes += ["pages_manage_posts", "pages_manage_engagement"]; self.assertIn("output page-post: signs in as 1000 (Example Page", self.nyx("connect", "app", "shop", code=None))
    def made(self, *contents):
        self.grok.says = lambda words: {"proposals": [{"kind": "page-post", "content": one} for one in contents]}
        self.nyx("run", "shop", "page-writer"); return {one["content"]["text"]: one["id"][:8] for one in self.items("page-post")}
    def sent(self): return [{name: value for name, value in one.items() if name != "at"} for one in self.facebook.posts.values()]
    def test_a_post_and_an_answer_are_sent_once_each_after_its_yes_and_taken_back(self):
        self.writing(); ids = self.made({"text": "Version 3 is out.", "link": "https://example.com/3"}, {"text": "Yes, it does.", "reply_to": "122_2"}); self.assertEqual(self.sent(), [])
        shown = self.nyx("show", ids["Version 3 is out."]); self.assertIn("https://example.com/3", shown); self.assertIn("Drafted with AI, approved by a person.", shown)
        self.nyx("approve", ids["Version 3 is out."], typed=["n"], code=3); self.assertEqual(self.sent(), [])
        post, answer = {"message": "Version 3 is out." + LINE, "link": "https://example.com/3", "to": "1000/feed"}, {"message": "Yes, it does." + LINE, "to": "122_2/comments"}
        self.nyx("approve", ids["Version 3 is out."], typed=["y"]); self.assertEqual(self.sent(), [post]); self.nyx("approve", ids["Yes, it does."], typed=["y"]); self.assertEqual(self.sent(), [post, answer])
        self.nyx("run", "--once"); self.assertEqual(self.sent(), [post, answer])
        for id in ids.values(): self.nyx("undo", id)
        self.assertEqual(self.sent(), []); self.assertEqual(self.facebook.deleted, ["1000_900", "122_901"]); self.assertIn("verified", self.nyx("status")); self.nowhere(self.facebook.key)
    def test_a_post_whose_answer_was_lost_is_never_sent_twice(self):
        self.writing(); (id,) = self.made({"text": "Version 3 is out."}).values(); self.facebook.cut = True
        self.nyx("approve", id, typed=["y"], code=None); self.nyx("run", "--once"); self.nyx("run", "--once"); self.assertEqual(len(self.sent()), 1)
    def test_a_page_is_connected_with_its_token_read_and_never_written_to(self):
        self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text() + SETTINGS); (self.app / ".nyx/jobs/page-reader.md").write_text("Make one item for each question.\n")
        (self.app / ".nyx/cases/page-reader.toml").write_text('[[case]]\ninput = "Does it work?"\nmakes = 1\n'); self.merge(); self.assertIn("shop: ok", self.nyx("check"))
        said = self.nyx("connect", "app", "shop", typed=["a-wrong-key"], code=None); self.assertIn("source page: not connected", said); self.assertIn("number 190", said); self.nowhere("a-wrong-key")
        self.nyx("key", "set", "shop", "page-key", typed=[self.facebook.key]); good = self.facebook.key
        scopes, self.facebook.scopes = self.facebook.scopes, ["pages_read_engagement"]; self.assertIn("the token lacks pages_read_user_content", self.nyx("connect", "app", "shop", code=None)); self.facebook.scopes = scopes
        said = self.nyx("connect", "app", "shop", code=None); self.assertIn("source page: signs in as 1000 (Example Page", said); self.assertNotIn(good, said)
        told = []; self.grok.says = lambda words: told.append(words) or {"proposals": [{"kind": "item", "content": {"title": "A question about offline use"}}]}
        self.nyx("run", "shop", "page-reader"); seen = "\n".join(told); self.assertIn("comment 122_2 on post 1000_122 by Sam", seen); self.assertIn("Does it run offline?", seen)
        self.assertNotIn("Thank you all.", seen); self.assertIn("12 followers", seen); self.assertIn("5 reactions, 2 comments, 1 shares", seen)   # not what the Page wrote itself
        told.clear(); self.nyx("run", "shop", "page-reader", code=None); self.assertEqual(told, [])   # nothing new, so no model is asked
        self.facebook.comments.append(self.facebook.comment("122_4", "8", "Kim", "Is there a dark mode?")); self.nyx("run", "shop", "page-reader"); seen = "\n".join(told); self.assertIn("Is there a dark mode?", seen); self.assertNotIn("Does it run offline?", seen)
        self.facebook.key = "revoked"; self.assertIn("source page can't be read: it refused the sign-in", self.nyx("run", "shop", "page-reader", code=None))
        self.assertEqual({(method, path) for method, path, _ in self.facebook.asked if method != "GET"}, {("POST", "/")})   # the check of the token alone, and no post or answer
        self.assertIn("verified", self.nyx("status")); self.nowhere(good)

    def test_a_page_is_connected_by_its_number_once_its_token_may_post(self):
        self.begin(); page, good = "https://graph.facebook.com/1000", self.facebook.key
        said = self.nyx("connect", "account", "shop", page, typed=[good], code=4); self.assertIn("lacks pages_manage_posts, pages_manage_engagement", said)   # a token that only reads is no connection
        self.assertEqual(self.git("branch", "--list", "nyx/*"), "")
        self.facebook.scopes += ["pages_manage_posts", "pages_manage_engagement"]
        said = self.nyx("connect", "account", "shop", page, typed=[good]); self.assertIn("it signs in as 1000 (Example Page", said); self.assertNotIn(good, said); self.nowhere(good)
        self.merge("nyx/account-facebook"); said = self.nyx("connect", "app", "shop", code=None)
        self.assertIn("output facebook: signs in as 1000", said); self.assertIn("source facebook-mentions: signs in as 1000", said)
        self.assertEqual({(method, path) for method, path, _ in self.facebook.asked if method != "GET"}, {("POST", "/")})   # nothing was posted


if __name__ == "__main__":
    unittest.main()
