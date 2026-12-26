# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for Gemini at its address for the chat completions request, by https://ai.google.dev/gemini-api/docs/openai: the
key as a bearer, models listed as models/<id>, and refusals in Google's own form, with a status in words. A wrong key is
answered 400, as Google does, and not 401."""
import json, stands


class Stand:
    host, key, model = "generativelanguage.googleapis.com", "gemini-e2e-key", "models/gemini-e2e"
    refusals = {"overloaded": (503, "UNAVAILABLE", "The model is overloaded. Please try again later."), "limit": (429, "RESOURCE_EXHAUSTED", "You exceeded your current quota, please check your plan and billing details.")}
    def __init__(self):
        self.asked, self.says = [], lambda words: {"ok": True}
        self.trouble, self.counts = [], True   # trouble: what the next requests are refused for, one each; counts: whether an answer tells its tokens
    def refused(self, code, status, message): return stands.Refused(code, error={"code": code, "message": message, "status": status})
    def answer(self, method, path, query, headers, body):
        if headers.get("Authorization") != f"Bearer {self.key}": raise self.refused(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key.")
        if (method, path) == ("GET", "/v1beta/openai/models"): return {"object": "list", "data": [{"id": self.model, "object": "model", "owned_by": "google"}]}
        if (method, path) == ("POST", "/v1beta/openai/chat/completions") and body["model"] in (self.model, self.model.removeprefix("models/")):
            if self.trouble: raise self.refused(*self.refusals[self.trouble.pop(0)])
            words = "\n".join(one["content"] for one in body["messages"])
            return {"id": "e2e", "object": "chat.completion", "created": 1, "model": body["model"], "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(self.says(words))}}],
                    **({"usage": {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150}} if self.counts else {})}
        raise self.refused(404, "NOT_FOUND", "Requested entity was not found.")
