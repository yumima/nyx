# SPDX-License-Identifier: AGPL-3.0-only
"""An account at TikTok, end to end: its source is merged, it is signed in to in a browser, its sign-in is renewed by Nyx and its figures are read, and a sign-in that is lost is mended by the command that is named."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

BROWSER = '''#!/usr/bin/env python3
"""A stand-in for the owner's browser: the service's page lets the app in at once, and sends it back to this computer."""
import sys, urllib.parse, urllib.request
asked = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(sys.argv[1]).query))
back = asked["redirect_uri"] + "?" + urllib.parse.urlencode({"state": asked["state"], "code": "code-" + asked["code_challenge"]})
with urllib.request.urlopen(back, timeout=20) as answer: sys.exit(answer.status != 200)
'''
TYPED, HERE = "https://www.tiktok.com/@acme", "https://open.tiktokapis.com/@acme"
SETTINGS = f'''[secrets]
tiktok-key = "the sign-in of the account at TikTok, renewed by Nyx"
[sources.tiktok-figures]
connector = "tiktok"
location = "{HERE}/figures"
secret = "tiktok-key"
[jobs.numbers]
enabled = true
purpose = "say what the videos brought"
reads = ["tiktok-figures"]
makes = ["item"]
mode = "shadow"
schedule = "nightly"
'''


class TikTok(world.World):
    def ready(self):
        """The application is listed, its source is merged, and nobody signed in yet."""
        self.begin(); self.merge_source()
    def merge_source(self):
        there = self.home / ".local/bin/open-page"; there.write_text(BROWSER); there.chmod(0o755); self.env["BROWSER"] = str(there)
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\nproposals = "open"\nreview_rule = "waived"\n')
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text() + SETTINGS); (self.app / ".nyx/jobs/numbers.md").write_text("Say in one item what the videos brought.\n")
        self.merge(); self.assertIn("shop: ok", self.nyx("check"))
    def sign_in(self, address=TYPED):
        said = self.nyx("connect", "account", "shop", address, typed=[self.tiktok.client, self.tiktok.secret, "y"])
        self.assertIn("connected: it signs in as acme; its key tiktok-key is kept", said); self.assertEqual(self.git("branch", "--list", "nyx/*"), "")
        for hidden in (self.tiktok.client, self.tiktok.secret, *self.tiktok.given): self.assertNotIn(hidden, said.replace(f"client_key={self.tiktok.client}", ""))   # the page's own address names the app, as it must
    def lost(self, how, words):
        """A sign-in that can't be renewed: it is said with the command that mends it, and nothing more is asked."""
        self.tiktok.ends_in = 1; self.ready(); self.sign_in(); self.tiktok.renewal = how
        again = f"source tiktok-figures: not connected: sign in again: nyx connect account shop {HERE} ({words}"
        self.assertIn(again, self.nyx("connect", "app", "shop", code=3)); asked = len(self.tiktok.grants())
        self.assertIn(again, self.nyx("connect", "app", "shop", code=3)); self.assertEqual(len(self.tiktok.grants()), asked)
        self.tiktok.renewal, self.tiktok.ends_in = "good", 86400
        self.sign_in(HERE); self.assertIn("source tiktok-figures: signs in as acme", self.nyx("connect", "app", "shop"))

    def test_an_account_is_signed_in_to_once_its_source_is_merged(self):
        self.begin(); said = self.nyx("connect", "account", "shop", TYPED, code=4)
        self.assertIn("[sources.tiktok-figures]", said); self.assertIn(f'location = "{HERE}/figures"', said); self.assertEqual(self.tiktok.asked, [])
        self.merge_source(); self.sign_in(); self.assertIn("source tiktok-figures: signs in as acme", self.nyx("connect", "app", "shop"))
        self.assertEqual(len(self.tiktok.given), 2)   # far from its end, it was not renewed
        for hidden in (self.tiktok.secret, *self.tiktok.given): self.nowhere(hidden)
    def test_a_sign_in_that_ends_at_once_is_renewed_and_the_figures_are_read(self):
        self.tiktok.ends_in = 1; self.ready(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"]); self.sign_in(); before = len(self.tiktok.grants("refresh_token"))
        self.grok.says = lambda words: {"proposals": [{"kind": "item", "content": {"summary": "One video was seen 90 times."}}]}
        self.nyx("run", "shop", "numbers"); self.assertGreater(len(self.tiktok.grants("refresh_token")), before)
        told = str([body for _, _, body in self.grok.asked]); self.assertIn("12 followers, 3 following, 40 likes, 1 videos", told); self.assertIn("90 views, 7 likes, 0 comments, 1 shares", told)
        for hidden in (self.tiktok.secret, *self.tiktok.given): self.nowhere(hidden)
    def test_a_renewal_that_is_refused_is_mended_by_signing_in_again(self):
        self.lost("refused", "the service refused to renew the sign-in")
    def test_a_renewal_whose_answer_is_lost_is_mended_by_signing_in_again(self):
        self.lost("lost", "no answer came when the sign-in was renewed")


if __name__ == "__main__":
    unittest.main()
