# SPDX-License-Identifier: AGPL-3.0-only
"""An effect through a server that speaks MCP: whoever says yes sees the tool, each argument by itself, and those the settings fix."""
import contextlib, io, pathlib, sys, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, nyx, run, service, ui
import test_path
from test_path import APP

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
SETTINGS = APP + '''[outputs.ticket]
connector = "mcp"
location = "https://tickets.example.com/mcp"
max_a_day = 2
tool = "open_ticket"
arguments = { project = "shop", tell = "everyone" }
[jobs.writer]
enabled = true
purpose = "open tickets"
reads = ["code"]
makes = ["ticket"]
mode = "approve"
schedule = "hourly"
'''
CONTENT = {"title": "Export", "text": "It fails", "disclosure": "a note", "priority": 2}
OUTPUT = {"connector": "mcp", "location": "https://tickets.example.com/mcp", "tool": "open_ticket"}


class Calls(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        (self.app / ".nyx/jobs/writer.md").write_text("x"); (self.app / ".nyx/cases/writer.toml").write_text(""); (self.app / ".nyx/app.toml").write_text(SETTINGS); self.commit("settings")
        patch = unittest.mock.patch.object(run.Home, "default", lambda *_: self.home); patch.start(); self.addCleanup(patch.stop)
        st = self.home.state(); st.add_item("ab12cd34ef", "example", "writer", "ticket", CONTENT, ()); st.set_item("ab12cd34ef", "waiting", ""); st.db.close()
    def item(self): return service.item(self.home, "ab12cd34")
    def nyx(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as said: code = nyx.main(list(args))
        return code, said.getvalue()

    def test_the_page_and_the_terminal_show_the_whole_call_and_no_joined_text(self):
        item = self.item(); need = service.need(self.home, item, run.applications(self.home)); self.assertEqual(need["ask"], "Call the tool open_ticket at tickets.example.com?")
        apps = run.applications(self.home); self.assertIsNone(service.sending(self.home, item, apps))
        for shown in (ui.card(self.home, "t", {**item, "need": need}, apps), ui.whole(self.home, "t", item), self.nyx("show", "ab12cd34")[1]):
            for word in ("open_ticket", "tickets.example.com", "project", "shop", "tell", "everyone", "disclosure", "a note", "It fails"): self.assertIn(word, shown)
            self.assertNotIn("It fails\n\na note", shown)
    def test_a_yes_counts_no_more_once_what_would_be_called_changed(self):
        later = time.time() + 3600; self.assertEqual(service.approve(self.home, "ab12cd34", self.item()["fingerprint"], "the-owner", later)["result"], "held")
        with unittest.mock.patch.object(connectors, "act", side_effect=AssertionError("called")), unittest.mock.patch.object(run.time, "time", lambda: later + 60):
            for name, changed in (("tool", SETTINGS.replace("open_ticket", "close_all")), ("arguments", SETTINGS.replace("everyone", "nobody")), ("location", SETTINGS.replace("tickets.example", "other.example"))):
                (self.app / ".nyx/app.toml").write_text(changed); self.commit(name); st = self.home.state()
                try: status, reason = run.carry(self.home, st, run.applications(self.home)["example"], st.item("ab12cd34ef"))
                finally: st.db.close()
                self.assertEqual(status, "waiting", name); self.assertIn("waits for a yes", reason)
    def test_a_field_that_is_no_text_keeps_its_type_when_it_is_edited(self):
        self.assertEqual(self.nyx("edit", "ab12cd34", "priority", "high")[0], 4); self.assertEqual(self.item()["content"]["priority"], 2)
        self.nyx("edit", "ab12cd34", "priority", "3"); self.assertEqual(self.item()["content"]["priority"], 3)
        self.nyx("edit", "ab12cd34", "title", "7"); self.assertEqual(self.item()["content"]["title"], "7")
        st = self.home.state(); st.edit_item("ab12cd34ef", {**CONTENT, "done": False}); st.db.close()   # the name a task's finish line has: here it is what the tool is given
        self.nyx("edit", "ab12cd34", "done", "true"); self.assertIs(self.item()["content"]["done"], True)
    def test_why_a_tool_cant_be_used_is_said_as_it_is(self):
        for answer, said in (({"there": False}, "no tool named open_ticket"), ({"done": False, "why": "the server doesn't say which arguments the tool takes"}, "which arguments the tool takes"), ({}, "can't be told")):
            with unittest.mock.patch.object(connectors, "call", lambda *_: answer), self.assertRaises(connectors.NotReady) as raised: connectors.tool(None, OUTPUT)
            self.assertIn(said, str(raised.exception))
        with unittest.mock.patch.object(connectors, "call", lambda *_: {"there": True}): connectors.tool(None, OUTPUT)


if __name__ == "__main__":
    unittest.main()
