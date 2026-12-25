# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for a server that speaks the Model Context Protocol over HTTP and keeps no session: it has one tool, `list_reviews`, and counts how often it was called."""
import json
from stands import Refused


class Stand:
    host, key = "mcp.example.com", "mcp-token-e2e"
    def __init__(self):
        self.asked, self.called, self.failing = [], [], False
        self.reviews = [{"id": "r1", "text": "The export button does nothing on my phone."}, {"id": "r2", "text": "Does it work offline?"}]
    def answer(self, method, path, query, headers, body):
        if headers.get("Authorization") != f"Bearer {self.key}": raise Refused(401, error="invalid_token")
        if method != "POST" or path != "/mcp": raise Refused(404, error="not_found")
        does = {"initialize": self.initialize, "tools/list": self.listed, "tools/call": self.call}.get(body["method"])
        if "id" not in body: return {}   # a notice, which nothing answers
        if does is None: return {"jsonrpc": "2.0", "id": body["id"], "error": {"code": -32601, "message": "Method not found"}}
        return {"jsonrpc": "2.0", "id": body["id"], "result": does(body.get("params") or {})}
    def initialize(self, params):
        return {"protocolVersion": params["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "stand-in", "version": "1"}}
    def listed(self, params):
        return {"tools": [{"name": "list_reviews", "description": "The newest reviews", "inputSchema": {"type": "object", "properties": {"stars": {"type": "integer"}}, "required": ["stars"]}}]}
    def call(self, params):
        self.called.append((params["name"], params["arguments"]))
        if self.failing or params["name"] != "list_reviews": return {"content": [{"type": "text", "text": "the tool failed"}], "isError": True}
        return {"content": [{"type": "text", "text": json.dumps(self.reviews)}], "isError": False}
