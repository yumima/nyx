# SPDX-License-Identifier: AGPL-3.0-only
"""A Facebook Page, end to end: connected with its token, its comments and figures read, and nothing written there."""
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


class Facebook(world.World):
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


if __name__ == "__main__":
    unittest.main()
