# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for OpenAI's API, by https://developers.openai.com/api/docs/api-reference/chat and its guide to error codes: the
chat completions request with the key as a bearer, and refusals that carry a message, a type, a param and a code."""
import json, stands


class Stand:
    host, key, model = "api.openai.com", "openai-e2e-key", "gpt-e2e"
    refusals = {"overloaded": (503, "service_unavailable_error", "server_is_overloaded", "Model temporarily overloaded"), "limit": (429, "insufficient_quota", "credit_balance_exhausted", "Credit balance exhausted")}
    def __init__(self):
        self.asked, self.says = [], lambda words: {"ok": True}
        self.trouble, self.counts = [], True   # trouble: what the next requests are refused for, one each; counts: whether an answer tells its tokens
        self.lacks = ()   # the parameters its model doesn't take, as a reasoning model
    def refused(self, status, kind, code, message, param=None): return stands.Refused(status, error={"message": message, "type": kind, "param": param, "code": code})
    def answer(self, method, path, query, headers, body):
        if headers.get("Authorization") != f"Bearer {self.key}": raise self.refused(401, "invalid_request_error", "invalid_api_key", "Incorrect API key provided")
        if (method, path) == ("GET", "/v1/models"): return {"object": "list", "data": [{"id": self.model, "object": "model", "created": 1, "owned_by": "openai"}]}
        if (method, path) == ("POST", "/v1/chat/completions") and body["model"] == self.model:
            if self.trouble: raise self.refused(*self.refusals[self.trouble.pop(0)])
            for name in self.lacks:
                if name in body: raise self.refused(400, "invalid_request_error", "unsupported_parameter", f"Unsupported parameter: '{name}' is not supported with this model.", name)
            words = "\n".join(one["content"] for one in body["messages"])
            return {"id": "chatcmpl-e2e", "object": "chat.completion", "created": 1, "model": self.model, "choices": [{"index": 0, "finish_reason": "stop", "logprobs": None, "message": {"role": "assistant", "content": json.dumps(self.says(words)), "refusal": None}}],
                    **({"usage": {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150}} if self.counts else {})}
        raise self.refused(404, "invalid_request_error", "model_not_found", "The model does not exist or you do not have access to it")
