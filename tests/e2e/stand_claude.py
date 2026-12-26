# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for Claude's API, by https://platform.claude.com/docs/en/api/messages and /errors: the messages request with its
key in x-api-key, an answer in blocks of content, and what it counted as input_tokens and output_tokens."""
import json, stands


class Stand:
    host, key, model = "api.anthropic.com", "sk-ant-e2e-key", "claude-opus-5-6"
    refusals = {"overloaded": (529, "overloaded_error", "Overloaded"), "limit": (429, "rate_limit_error", "You have reached your API usage limits")}
    def __init__(self):
        self.asked, self.says = [], lambda words: {"ok": True}
        self.trouble, self.counts = [], True   # trouble: what the next requests are refused for, one each; counts: whether an answer tells its tokens
    def refused(self, code, kind, message): return stands.Refused(code, type="error", error={"type": kind, "message": message}, request_id="req_e2e")
    def answer(self, method, path, query, headers, body):
        if headers.get("x-api-key") != self.key: raise self.refused(401, "authentication_error", "invalid x-api-key")
        if not headers.get("anthropic-version"): raise self.refused(400, "invalid_request_error", "anthropic-version: header is required")
        if (method, path) == ("GET", "/v1/models"): return {"data": [{"type": "model", "id": self.model, "display_name": "Claude", "created_at": stands.now()}], "has_more": False, "first_id": self.model, "last_id": self.model}
        if (method, path) == ("POST", "/v1/messages") and body["model"] == self.model:
            if type(body.get("max_tokens")) is not int: raise self.refused(400, "invalid_request_error", "max_tokens: Field required")
            if self.trouble: raise self.refused(*self.refusals[self.trouble.pop(0)])
            words = "\n".join([body.get("system", ""), *(one["content"] for one in body["messages"])])
            return {"id": "msg_e2e", "type": "message", "role": "assistant", "model": self.model, "content": [{"type": "text", "text": json.dumps(self.says(words))}], "stop_reason": "end_turn", "stop_sequence": None,
                    **({"usage": {"input_tokens": 120, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 30}} if self.counts else {})}
        raise self.refused(404, "not_found_error", "The requested resource could not be found.")
