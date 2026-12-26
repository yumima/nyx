# SPDX-License-Identifier: AGPL-3.0-only
"""An account at X, end to end: signed in to in a browser, its sign-in renewed by Nyx, a reply sent once after a yes and undone, and a sign-in that is lost holds what was approved."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

BROWSER = '''#!/usr/bin/env python3
"""A stand-in for the owner's browser: the service's page lets the app in at once, and sends it back to this computer."""
import pathlib, sys, urllib.error, urllib.parse, urllib.request
asked = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(sys.argv[1]).query))
def back(**words):
    try:
        with urllib.request.urlopen(asked["redirect_uri"] + "?" + urllib.parse.urlencode(words), timeout=20) as answer: return answer.status
    except urllib.error.HTTPError as error: return error.code
FIRST
sys.exit(back(state=asked["state"], code="code-" + asked["code_challenge"]) != 200)
'''
STRANGER = 'pathlib.Path(__file__).with_name("stranger").write_text(str(back(state="a-guess", code="code-of-a-stranger")))'
HERE, LINE = "https://api.x.com/@acme", "\n\nDrafted with AI, approved by a person."


class X(world.World):
    def browser(self, first=""):
        there = self.home / ".local/bin/open-page"; there.write_text(BROWSER.replace("FIRST", first)); there.chmod(0o755); self.env["BROWSER"] = str(there)
    def sign_in(self, address="https://x.com/acme"):
        said = self.nyx("connect", "account", "shop", address, typed=[self.x.client, self.x.secret, "y"])
        self.assertIn("connected: it signs in as acme", said); self.assertNotIn("No browser could be opened", said)
        for hidden in (self.x.client, self.x.secret, *self.x.given): self.assertNotIn(hidden, said.replace(f"client_id={self.x.client}", ""))   # the page's own address names the app, as it must
        return said
    def replying(self):
        """The account is connected, and a reply waits for its yes: its number."""
        self.begin(); self.browser(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); self.sign_in()
        self.merge("nyx/account-x"); self.git("branch", "-D", "nyx/account-x")
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('mode = "shadow"', 'mode = "approve"')); self.merge(); self.assertIn("shop: ok", self.nyx("check"))
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\nproposals = "open"\nreview_rule = "waived"\n')
        self.grok.says = lambda words: {"proposals": [{"kind": "x", "content": {"text": "Yes, it does.", "reply_to": self.x.mention}}]}
        self.nyx("run", "shop", "x-replies"); (one,) = self.items("x"); self.assertEqual(self.x.posts, {})
        return one["id"][:8]
    def sent(self): return [{name: value for name, value in one.items() if name != "at"} for one in self.x.posts.values()]
    def lost(self, how, words):
        """A sign-in that can't be renewed: what was approved is held, nothing more is asked, and the command that is named mends it."""
        self.x.ends_in = 1; id = self.replying(); self.x.renewal = how
        self.nyx("approve", id, typed=["y"], code=3); self.assertEqual(self.x.posts, {})
        shown = self.nyx("show", id); self.assertIn(f"not connected: sign in again: nyx connect account shop {HERE}", shown); self.assertIn(words, shown)
        asked = len(self.x.grants()); self.nyx("run", "--once"); self.assertEqual((len(self.x.grants()), self.x.posts), (asked, {}))
        self.x.renewal, self.x.ends_in = "good", 7200
        self.assertIn("its key x-key is kept", self.sign_in(HERE)); self.assertEqual(self.git("branch", "--list", "nyx/*"), "")
        self.assertIn("output x: signs in as acme", self.nyx("connect", "app", "shop")); self.assertEqual(self.x.posts, {})

    def test_an_account_is_signed_in_to_and_a_reply_is_sent_once_after_a_yes_and_undone(self):
        id, reply = self.replying(), {"text": "Yes, it does." + LINE, "reply": {"in_reply_to_tweet_id": self.x.mention}}
        self.nyx("approve", id, typed=["n"], code=3); self.assertEqual(self.sent(), [])
        self.nyx("approve", id, typed=["y"]); self.assertEqual(self.sent(), [reply]); self.nyx("run", "--once"); self.assertEqual(self.sent(), [reply])
        self.nyx("undo", id); self.assertEqual((self.sent(), len(self.x.deleted)), ([], 1)); self.assertIn("verified", self.nyx("status"))
        self.assertEqual(len(self.x.given), 2)   # far from its end, it was not renewed
        for hidden in (self.x.secret, *self.x.given): self.nowhere(hidden)
    def test_a_strangers_request_is_refused_and_the_sign_in_still_ends_well(self):
        self.begin(); self.browser(STRANGER); self.sign_in()
        self.assertEqual((self.home / ".local/bin/stranger").read_text(), "404"); self.assertEqual(len(self.x.grants("authorization_code")), 1)
        self.assertEqual(self.git("branch", "--list", "nyx/*", "--format=%(refname:short)"), "nyx/account-x")
    def test_a_sign_in_that_ends_at_once_is_renewed_at_each_use(self):
        self.x.ends_in = 1; id = self.replying(); before = len(self.x.grants("refresh_token")); self.assertGreaterEqual(before, 2)   # when it was tried, and when the mentions were read
        self.nyx("approve", id, typed=["y"]); self.assertEqual(len(self.sent()), 1); self.assertEqual(len(self.x.grants("refresh_token")), before + 1)
        for hidden in self.x.given: self.nowhere(hidden)
    def test_a_renewal_that_is_refused_holds_the_reply_until_the_owner_signs_in_again(self):
        self.lost("refused", "the service refused to renew the sign-in")
    def test_a_renewal_whose_answer_is_lost_holds_the_reply_until_the_owner_signs_in_again(self):
        self.lost("lost", "no answer came when the sign-in was renewed")


if __name__ == "__main__":
    unittest.main()
