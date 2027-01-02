# SPDX-License-Identifier: AGPL-3.0-only
"""`nyx deploy <application>` says that a commit is live at its address, and no more, when that address did not answer after it was put there: the Launch page says so of the same record."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class DeployHidesASilentAddress(world.World):
    def test_how_it_stands_says_that_the_address_does_not_answer(self):
        self.begin(); address = f"https://{self.site.host}/"; commit = self.git("rev-parse", "origin/main")
        host = self.config / "host.toml"; host.write_text(host.read_text() + f'\n[applications.shop]\ntests = "open"\ndeploy = "true"\naddress = "{address}"\n')
        self.env["NYX_E2E_SOON"] = "yes"; self.site.says["/"] = 503
        self.assertIn("does not answer as it should", self.nyx("deploy", "shop", commit, code=1)); self.assertTrue(self.site.asked)   # the command ended well, and the address was asked
        page, ask = self.page(); self.assertIn("its address does not answer", ask("GET", "/?only=shop&view=launch")[1])
        self.assertIn("does not answer", self.nyx("deploy", "shop"), "the address did not answer, and the command that tells how it stands says only that it is live there")


if __name__ == "__main__":
    unittest.main()
