# SPDX-License-Identifier: AGPL-3.0-only
"""Connecting what is outside, end to end: a key that is refused changes nothing, one that is taken is kept encrypted."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class Connect(world.World):
    def test_a_model_is_connected_with_its_key_and_only_with_one_it_takes(self):
        self.begin()
        said = self.nyx("connect", "engine", "grok", typed=["a-wrong-key"], code=4); self.assertIn("the key was not taken", said); self.assertNotIn("grok", self.settings().get("engines", {}))
        said = self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); self.assertIn("grok did it", said); self.assertNotIn(self.grok.key, said)
        self.assertEqual(self.settings()["engines"]["grok"]["model"], "grok-e2e"); self.nowhere(self.grok.key)
        self.assertIn("grok", self.nyx("connect"))
    def test_a_coding_agent_is_connected_by_its_own_sign_in(self):
        self.begin(); self.agent(signed_in=False)
        said = self.nyx("connect", "engine", "claude-code", code=4); self.assertIn("did not do it", said); self.assertNotIn("claude-code", self.settings().get("engines", {}))
        (self.home / ".claude/signed-in").touch()
        self.assertIn("claude-code did it", self.nyx("connect", "engine", "claude-code")); self.assertEqual(self.settings()["engines"]["claude-code"]["kind"], "coding")
    def test_an_account_is_connected_with_its_key_and_only_as_itself(self):
        self.begin()
        for stand in (self.mastodon, self.bluesky):
            with self.subTest(network=stand.host):
                address = f"https://{stand.host}/@{stand.name}"
                said = self.nyx("connect", "account", "shop", address, typed=["a-wrong-key"], code=4); self.assertIn("401", said); self.assertEqual(self.git("branch", "--list", "nyx/*"), "")
                said = self.nyx("connect", "account", "shop", address, typed=[stand.key]); self.assertIn(f"it signs in as", said); self.assertNotIn(stand.key, said); self.nowhere(stand.key)
                self.assertEqual(stand.posts, {}); self.merge(self.git("branch", "--list", "nyx/*", "--format=%(refname:short)")); self.git("branch", "-D", *self.git("branch", "--list", "nyx/*", "--format=%(refname:short)").split())
        self.assertIn("ok", self.nyx("check"))
    def test_an_account_is_chosen_from_the_list_by_its_number(self):
        self.begin()
        said = self.nyx("connect", "account", typed=["1", f"https://{self.mastodon.host}/@{self.mastodon.name}", self.mastodon.key])
        self.assertIn("it signs in as", said); self.assertNotIn(self.mastodon.key, said); self.nowhere(self.mastodon.key)
        self.assertEqual(self.git("branch", "--list", "nyx/*", "--format=%(refname:short)"), "nyx/account-mastodon")


if __name__ == "__main__":
    unittest.main()
