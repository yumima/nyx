# SPDX-License-Identifier: AGPL-3.0-only
"""The view Connections, end to end: an account that is connected, given another key and refused is shown as it stands, and looking asks no network."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class ConnectionsView(world.World):
    def test_the_page_tells_how_an_account_stands_and_asks_nobody(self):
        self.begin(); stand = self.mastodon; _, ask = self.page()
        def look():
            before = len(stand.asked); status, text = ask("GET", "/?view=connections"); text = text.split("</header>")[1]
            self.assertEqual((status, len(stand.asked)), (200, before)); self.assertNotIn(stand.key, text); self.assertNotIn("<form", text)
            return text
        self.assertIn("it names no source", look())
        self.nyx("connect", "account", "shop", f"https://{stand.host}/@{stand.name}", typed=[stand.key]); self.merge("nyx/account-mastodon")
        text = look(); self.assertIn(f"connected as {stand.name}", text); self.assertIn(f"{stand.host}/@{stand.name}", text)
        self.nyx("key", "set", "shop", "mastodon-key", typed=["a-wrong-key"])
        text = look(); self.assertIn("not tried yet", text); self.assertNotIn("connected as", text)   # what the earlier key showed says nothing of this one
        self.nyx("connect", "app", "shop", code=3)
        text = look(); self.assertIn("its key was refused", text); self.assertIn("<code>nyx connect app shop</code>", text); self.assertNotIn("a-wrong-key", text)
        self.nyx("key", "drop", "shop", "mastodon-key"); self.assertIn("its key mastodon-key is missing", look())


if __name__ == "__main__":
    unittest.main()
