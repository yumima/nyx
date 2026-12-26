# SPDX-License-Identifier: AGPL-3.0-only
"""Photos for TikTok, end to end: drafted, shown, a no and a yes, taken by TikTok once, asked after by the name it gave them, and closed once they are in the inbox of the owner's app."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world
import state, test_tiktok

Journey = type("Journey", (world.World,), {name: value for name, value in vars(test_tiktok.TikTok).items() if not name.startswith("test_")})   # the steps of the sign-in, without their tests

TEXT, PHOTO, LINE = "Export works on phones now.", "https://photos.example.com/export.jpg", "Drafted with AI, approved by a person."
SETTINGS = f'''[outputs.tiktok]
connector = "tiktok"
location = "{test_tiktok.HERE}"
secret = "tiktok-key"
max_a_day = 2
disclosure = "{LINE}"
[jobs.photo-posts]
enabled = true
purpose = "draft photos about a change"
reads = ["code"]
makes = ["tiktok"]
mode = "approve"
schedule = "on_commit"
'''


class Drafts(Journey):
    def test_photos_are_put_in_the_inbox_once_after_a_yes_and_followed_until_they_are_there(self):
        self.ready(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text() + SETTINGS); (self.app / ".nyx/jobs/photo-posts.md").write_text("Draft one post with a photo.\n")
        (self.app / ".nyx/cases/photo-posts.toml").write_text('[[case]]\ninput = "Export works on phones."\nmakes = 1\n'); self.merge(); self.assertIn("shop: ok", self.nyx("check"))
        self.sign_in(); self.assertIn("output tiktok: signs in as acme", self.nyx("connect", "app", "shop"))
        self.grok.says = lambda words: {"proposals": [{"kind": "tiktok", "content": {"title": "Export", "text": TEXT, "photos": [PHOTO]}}]}
        self.nyx("run", "shop", "photo-posts"); (one,) = self.items("tiktok"); id = one["id"][:8]; self.grok.says = lambda words: {"proposals": []}
        shown = self.nyx("show", id)
        for words in (TEXT, PHOTO, LINE): self.assertIn(words, shown)
        self.assertIn("Put this in your inbox in the TikTok app, as a draft you post yourself?", self.nyx("inbox"))
        self.nyx("approve", id, typed=["n"], code=3); self.assertEqual(self.tiktok.drafts, [])   # a no to the question sends nothing
        self.nyx("approve", id, typed=["y"], code=3); (sent,) = self.tiktok.drafts
        self.assertEqual((sent["post_info"], sent["source_info"]["photo_images"]), ({"title": "Export", "description": f"{TEXT}\n\n{LINE}"}, [PHOTO]))
        self.assertIn("open.tiktokapis.com took this", self.nyx("inbox"))
        self.look_now(one["id"]); self.nyx("run", "--once"); self.assertEqual([item["status"] for item in self.items("tiktok")], ["held"])   # still on its way there
        self.tiktok.became = "SEND_TO_USER_INBOX"; self.look_now(one["id"]); self.nyx("run", "--once")
        self.assertEqual(self.items("tiktok"), []); self.assertIn("tiktok · done", self.nyx("show", id)); self.assertIn(f"TikTok inbox: {self.tiktok.publish_id}", self.nyx("report"))
        self.assertEqual(len(self.tiktok.drafts), 1); self.assertIn("can't be taken back", self.nyx("undo", id, code=4)); self.assertIn("verified", self.nyx("status"))
        for hidden in (self.tiktok.secret, *self.tiktok.given): self.nowhere(hidden)
    def look_now(self, id):
        """The run.SETTLES seconds between two askings are over: the time of the next one, as Nyx's record keeps it, is past."""
        st = state.State(self.data / "state.db")
        try: self.assertIsNotNone(st.said_of(f"look/{id}")); st.say(f"look/{id}", "0")
        finally: st.db.close()


if __name__ == "__main__":
    unittest.main()
