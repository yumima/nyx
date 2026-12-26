# SPDX-License-Identifier: AGPL-3.0-only
"""Claude Code is connected without the connectors of the owner's own account, and one listed without that word is said and left as it is."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from world import World


class OwnConnectors(World):
    def test_the_owners_own_connectors_stay_out_and_are_said_where_they_come_along(self):
        self.begin(); self.agent(); self.nyx("connect", "engine", "claude-code")
        host = self.config / "host.toml"
        self.assertIn('"acceptEdits", "--strict-mcp-config"]', host.read_text())
        self.assertNotIn("connectors of your own", self.nyx("connect"))
        earlier = host.read_text().replace(', "--strict-mcp-config"', ""); host.write_text(earlier)   # as an owner whose engine was listed earlier has it
        said = self.nyx("connect")
        self.assertIn("The connectors of your own Claude account come with it", said); self.assertIn("--strict-mcp-config", said)
        self.assertEqual(host.read_text(), earlier)


if __name__ == "__main__":
    unittest.main()
