# SPDX-License-Identifier: AGPL-3.0-only
"""A post with a yes for a later time is lost when its job is demoted and restored before that time: one cycle in between makes it a draft, which no cycle looks at again and no yes is taken for, though nothing that waits expires."""
import datetime, pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class TimedYesLostByADemotion(world.World):
    def waiting(self): return [one["id"] for one in self.items("mastodon")]
    def test_a_post_approved_for_later_still_stands_once_its_job_is_restored(self):
        self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        self.nyx("connect", "account", "shop", f"https://{self.mastodon.host}/@{self.mastodon.name}", typed=[self.mastodon.key]); self.merge("nyx/account-mastodon")
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('mode = "shadow"', 'mode = "approve"')); self.merge()
        self.grok.says = lambda words: {"proposals": [{"kind": "mastodon", "content": {"text": "We are looking into it.", "reply_to": "7001"}}]}
        self.nyx("run", "shop", "mastodon-replies"); (id,) = self.waiting()
        self.grok.says = lambda words: {"proposals": []}   # from here on no job makes anything more
        later = f"{datetime.datetime.now() + datetime.timedelta(days=2):%Y-%m-%d %H:%M}"
        self.assertIn(f"approved for {later}", self.nyx("approve", id[:8], "--at", later, typed=["y"], code=3))
        self.nyx("run", "--once"); self.assertEqual(self.waiting(), [id])   # a cycle before its time leaves it as it is
        self.nyx("demote", "shop", "mastodon-replies", "draft"); self.nyx("run", "--once"); self.assertEqual(self.mastodon.posts, {})
        self.nyx("restore", "shop", "mastodon-replies"); self.nyx("run", "--once"); self.assertEqual(self.mastodon.posts, {})   # its time is still two days ahead
        self.assertEqual(self.waiting(), [id], "the job is back in its mode, and the post its owner approved for later neither goes out at its time nor asks for a yes again")


if __name__ == "__main__":
    unittest.main()
