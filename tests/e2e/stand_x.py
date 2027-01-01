# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for X's API with one account and one app: it signs the account in by OAuth 2.0 with PKCE, gives a new pair of
tokens each time and takes a refresh token once, and with the newest access token alone it is read, posted to and undone."""
import base64, hashlib, stands


class Stand:
    host, name, id, mention = "api.x.com", "acme", "100", "1890000000000000000"
    client, secret, back = "x-client-e2e", "x-client-secret-e2e", "http://127.0.0.1:8917/nyx"
    def __init__(self):
        self.asked, self.posts, self.once, self.deleted = [], {}, {}, []
        self.given, self.access, self.refresh = [], None, None   # every token given, and the two that count now
        self.ends_in, self.renewal = 7200, "good"   # renewal: good, refused, or lost, which closes the connection with no answer
    def grants(self, kind=None):
        """What was asked of the token address, all of it or one kind."""
        return [body for method, path, body in self.asked if path == "/2/oauth2/token" and kind in (None, body.get("grant_type"))]
    def token(self, headers, body):
        basic = "Basic " + base64.b64encode(f"{self.client}:{self.secret}".encode()).decode()
        if headers.get("Authorization") != basic and (headers.get("Authorization") or body.get("client_id") != self.client): raise stands.Refused(401, error="invalid_client")
        if body.get("grant_type") == "authorization_code":
            fits = "code-" + base64.urlsafe_b64encode(hashlib.sha256(body.get("code_verifier", "").encode()).digest()).decode().rstrip("=")
            if body.get("code") != fits or body.get("redirect_uri") != self.back: raise stands.Refused(400, error="invalid_grant")
        else:
            if self.renewal == "lost": raise TimeoutError("no answer")   # the one error at which Python's own server closes the connection and says nothing
            if self.renewal == "refused" or body.get("grant_type") != "refresh_token" or not self.refresh or body.get("refresh_token") != self.refresh: raise stands.Refused(400, error="invalid_grant")
        number = len(self.given) // 2 + 1; self.access, self.refresh = f"x-access-e2e-{number}-end", f"x-refresh-e2e-{number}-end"; self.given += [self.access, self.refresh]
        return {"token_type": "bearer", "expires_in": self.ends_in, "access_token": self.access, "refresh_token": self.refresh, "scope": "tweet.read tweet.write users.read media.write offline.access"}
    def answer(self, method, path, query, headers, body):
        if (method, path) == ("POST", "/2/oauth2/token"): return self.token(headers, body)
        if not self.access or headers.get("Authorization") != f"Bearer {self.access}": raise stands.Refused(401, title="Unauthorized", status=401, detail="Unauthorized")
        metrics = {"reply_count": 1, "repost_count": 0, "quote_count": 0, "like_count": 4}
        shown = lambda id: {"id": id, "text": self.posts[id]["text"], "created_at": self.posts[id]["at"], "public_metrics": metrics}
        if method == "GET" and path == "/2/users/me": return {"data": {"id": self.id, "username": self.name, "name": "Acme", "public_metrics": {"followers_count": 12, "following_count": 3, "post_count": len(self.posts)}}}
        if method == "GET" and path == f"/2/users/{self.id}/mentions":
            return {"data": [{"id": self.mention, "author_id": "7", "created_at": stands.now(), "text": f"@{self.name} Does it run offline?"}], "includes": {"users": [{"id": "7", "username": "sam", "name": "Sam"}]}, "meta": {"result_count": 1}}
        if method == "GET" and path == f"/2/users/{self.id}/tweets": return {"data": [shown(id) for id in reversed(self.posts)], "meta": {"result_count": len(self.posts)}} if self.posts else {"meta": {"result_count": 0}}
        if method == "GET" and path == "/2/tweets": return {"data": [shown(id) for id in query["ids"][0].split(",") if id in self.posts]}
        if method == "POST" and path == "/2/tweets":
            mark = headers["Idempotency-Key"]
            if mark not in self.once: self.once[mark] = id = str(500 + len(self.once)); self.posts[id] = {**body, "at": stands.now()}
            return {"data": {"id": self.once[mark], "text": body["text"]}}
        id = path.rpartition("/")[2]
        if method == "DELETE" and path.startswith("/2/tweets/") and id in self.posts: self.posts.pop(id); self.deleted.append(id); return {"data": {"deleted": True}}
        raise stands.Refused(404, title="Not Found Error", status=404, detail="Could not find what was asked for")
