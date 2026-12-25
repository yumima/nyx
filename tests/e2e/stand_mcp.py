# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for a server that speaks the Model Context Protocol, with one tool that lists tickets and one that opens them."""
import json, stands


class Stand:
    host, name, key = "mcp.example.com", "tickets", "mcp-token-e2e"
    def __init__(self):
        self.asked, self.opened, self.read, self.fails = [], [], [], False
        self.listed = [{"id": 7, "title": "The export button does nothing"}]
        text = {"type": "string"}
        self.tools = [{"name": "list_tickets", "inputSchema": {"type": "object", "properties": {"project": text}, "required": ["project"]}},
                      {"name": "open_ticket", "inputSchema": {"type": "object", "properties": {"title": text, "body": text, "project": text}, "required": ["title", "project"]}}]
    def answer(self, method, path, query, headers, body):
        if headers.get("Authorization") != f"Bearer {self.key}": raise stands.Refused(401, error="invalid_token")
        if method != "POST" or path != "/mcp": raise stands.Refused(405, error="Method Not Allowed")
        if "id" not in body: return {}
        said = lambda **more: {"jsonrpc": "2.0", "id": body["id"], **more}
        if body["method"] == "initialize": return said(result={"protocolVersion": body["params"]["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": self.name, "version": "1"}})
        if body["method"] == "tools/list": return said(result={"tools": self.tools})
        if body["method"] == "tools/call":
            name, given = body["params"]["name"], body["params"]["arguments"]
            if name == "list_tickets":
                self.read.append(given)
                return said(result={"content": [{"type": "text", "text": "the tool failed" if self.fails else json.dumps(self.listed)}], "isError": self.fails})
            if name == "open_ticket":
                self.opened.append(given)
                return said(result={"content": [{"type": "text", "text": "it broke afterwards" if self.fails else "opened"}], "isError": self.fails})
        return said(error={"code": -32601, "message": "Method not found"})
