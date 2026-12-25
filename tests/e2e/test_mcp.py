# SPDX-License-Identifier: AGPL-3.0-only
"""A server that speaks MCP, end to end: one tool of it is read, and another is called once, after a yes to its exact arguments."""
import json, pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

SETTINGS = '''[secrets]
tickets-key = "the ticket server's token"
[sources.tickets]
connector = "mcp"
location = "https://mcp.example.com/mcp"
secret = "tickets-key"
tool = "list_tickets"
arguments = { project = "shop" }
[outputs.ticket]
connector = "mcp"
location = "https://mcp.example.com/mcp"
secret = "tickets-key"
tool = "open_ticket"
arguments = { project = "shop" }
max_a_day = 2
[jobs.ticket-writer]
enabled = true
purpose = "open a ticket for what is missing"
reads = ["tickets"]
makes = ["ticket"]
mode = "approve"
schedule = "hourly"
'''


class Mcp(world.World):
    def connected(self):
        self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text() + SETTINGS); (self.app / ".nyx/jobs/ticket-writer.md").write_text("Open one ticket.\n")
        (self.app / ".nyx/cases/ticket-writer.toml").write_text('[[case]]\ninput = "It is broken."\nmakes = 1\n'); self.merge(); self.assertIn("shop: ok", self.nyx("check"))
        said = self.nyx("connect", "app", "shop", typed=["a-wrong-key"], code=None); self.assertIn("output ticket: not connected: it answered 401", said)
        self.nyx("key", "set", "shop", "tickets-key", typed=[self.mcp.key]); said = self.nyx("connect", "app", "shop", code=None)
        self.assertIn("source tickets: read: 1 item(s)", said); self.assertIn("output ticket: its server has the tool open_ticket, and nothing was called", said); self.assertEqual(self.mcp.opened, [])
    def made(self, **content):
        told = []; self.grok.says = lambda words: told.append(words) or {"proposals": [{"kind": "ticket", "content": content}]}
        self.nyx("run", "shop", "ticket-writer"); (one,) = self.items("ticket"); self.assertIn("The export button does nothing", "\n".join(told)); return one["id"][:8]
    def test_a_tool_is_called_once_after_a_yes_to_its_exact_arguments(self):
        self.connected(); id = self.made(title="Export fails on phones", body="Seen by one person.")
        shown = self.nyx("show", id); self.assertIn("Export fails on phones", shown); self.assertIn("Seen by one person.", shown); self.assertIn("the tool open_ticket at mcp.example.com", shown); self.assertIn('project: "shop"', shown)
        self.nyx("approve", id, typed=["n"], code=3); self.assertEqual(self.mcp.opened, [])
        self.nyx("approve", id, typed=["y"]); sent = [{"title": "Export fails on phones", "body": "Seen by one person.", "project": "shop"}]; self.assertEqual(self.mcp.opened, sent)
        self.nyx("run", "--once"); self.assertEqual(self.mcp.opened, sent); self.assertEqual(self.items("ticket"), [])
        self.assertIn("can't be taken back", self.nyx("undo", id, code=4)); self.assertIn("verified", self.nyx("status")); self.nowhere(self.mcp.key)
    def test_an_argument_the_settings_fix_is_refused_and_nothing_is_called(self):
        self.connected(); id = self.made(title="Mine", project="another"); self.nyx("approve", id, typed=["y"], code=4); self.assertEqual(self.mcp.opened, [])
        self.assertIn("the settings fix these arguments", self.nyx("show", id))
    def test_what_a_tool_answers_reaches_a_job_once_and_a_tool_that_fails_is_said(self):
        self.connected(); self.made(title="Export fails"); self.grok.asked.clear(); self.mcp.listed.append({"id": 8, "title": "Does it work offline?"})
        self.nyx("run", "shop", "ticket-writer"); told = json.dumps([body for _, _, body in self.grok.asked]); self.assertIn("Does it work offline?", told); self.assertNotIn("The export button does nothing", told)
        self.grok.asked.clear(); self.nyx("run", "shop", "ticket-writer", code=None); self.assertEqual(self.grok.asked, [])   # nothing new, so no model is asked
        self.mcp.fails = True; self.assertIn("its tool answered with an error", self.nyx("run", "shop", "ticket-writer", code=None)); self.assertEqual(self.grok.asked, [])
        self.assertEqual({json.dumps(given) for given in self.mcp.read}, {'{"project": "shop"}'}); self.assertEqual(self.mcp.opened, [])
    def test_a_call_that_failed_is_unknown_and_never_made_again(self):
        self.connected(); id = self.made(title="Export fails"); self.mcp.fails = True
        self.nyx("approve", id, typed=["y"], code=5); self.assertEqual(len(self.mcp.opened), 1); self.mcp.fails = False
        self.nyx("run", "--once", code=None); self.assertEqual(len(self.mcp.opened), 1); self.assertIn("can't be told whether it happened", self.nyx("show", id))


if __name__ == "__main__":
    unittest.main()
