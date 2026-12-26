# SPDX-License-Identifier: AGPL-3.0-only
"""The connectors of the owner's own Claude account: Claude Code is offered without them, and `nyx connect` says where a listed engine brings them."""
import pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, ui
import test_connect

Fixture = type("Fixture", (test_connect.Fixture,), {name: value for name, value in vars(test_connect.Connect).items() if not name.startswith("test_")})   # its set-up, without its tests


class OwnConnectors(Fixture):
    def row(self, command):
        """What `nyx connect` says of a listed engine with this command; host.toml stays as it is."""
        self.host.write_text(self.first + connect.table("mine", {**connect.KNOWN["claude-code"], "command": command})); before = self.host.read_text()
        with unittest.mock.patch.object(connect.shutil, "which", lambda name: "/usr/bin/" + name):
            (line,) = [line for line in connect.state_of(self.home) if line.startswith("engine     mine ")]
        self.assertEqual(self.host.read_text(), before)
        return line

    def test_claude_code_is_offered_without_the_owners_own_connectors(self):
        for name in ("claude-code", "claude-code-strong"):
            self.assertEqual(connect.KNOWN[name]["command"][-1], "--strict-mcp-config", name)
    def test_a_listed_engine_that_brings_them_is_said_and_not_rewritten(self):
        for command in (["claude", "-p", "{task}"], ["/opt/bin/claude", "-p", "{task}"], ["env", "SOME=x", "claude", "-p", "{task}"]):
            line = self.row(command)
            self.assertIn("The connectors of your own Claude account come with it", line); self.assertIn('add "--strict-mcp-config" right after "claude" in its command', line)
        for command in (["claude", "-p", "{task}", "--strict-mcp-config"], ["grok", "-p", "{task}"], ["claude-like", "-p", "{task}"], ["grok", "-p", "{task}", "claude"]):
            self.assertNotIn("connectors", self.row(command))
    def test_the_word_among_those_added_for_some_of_its_work_is_not_enough(self):
        self.assertIn("come with it", connect.own_connectors({"command": ["claude", "-p", "{task}"], "looks": ["--strict-mcp-config"]}))
        self.assertIn("come with it", connect.own_connectors({"command": ["claude", "-p", "--", "{task}", "--strict-mcp-config"]}))   # after -- it is a plain word
        self.assertEqual(connect.own_connectors({"command": ["claude", "--strict-mcp-config", "-p", "--", "{task}"]}), "")
        self.assertEqual(connect.own_connectors({"command": ["bwrap", "--", "claude", "--strict-mcp-config", "-p", "{task}"]}), "")
        self.assertIn("come with it", connect.own_connectors({"command": ["other", "--strict-mcp-config", "claude", "-p", "{task}"]}))
    def test_the_page_says_it_too_and_its_commands_stay_whole(self):
        self.host.write_text(self.first + connect.table("mine", {**connect.KNOWN["claude-code"], "command": ["claude", "-p", "{task}"]}))
        with unittest.mock.patch.object(connect.shutil, "which", lambda name: None):
            shown = ui.connections(connect.connections(self.home)); (line,) = [line for line in connect.state_of(self.home) if line.startswith("engine     mine ")]
        self.assertEqual(shown.count("The connectors of your own Claude account come with it"), 1)
        self.assertIn("NOT CONNECTED", line); self.assertTrue(ui.unmet(line).endswith("<code>nyx connect engine mine</code></div>"), ui.unmet(line)); self.assertIn("come with it", ui.unmet(line))


if __name__ == "__main__":
    unittest.main()
