# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for TikTok's API with one account and one app: it signs the account in by OAuth 2.0 with PKCE, its proof in
hexadecimal, gives a new pair of tokens each time and takes a refresh token once, and tells the newest access token alone the account's figures. It takes photos as a draft, and says of it what the test sets."""
import hashlib, stands


class Stand:
    host, name = "open.tiktokapis.com", "acme"
    client, secret, back = "tiktok-client-e2e", "tiktok-client-secret-e2e", "http://127.0.0.1:8917/nyx"
    def __init__(self):
        self.asked, self.given, self.access, self.refresh = [], [], None, None   # given: every token given; then the two that count now
        self.drafts, self.publish_id, self.became = [], "p_pub_url~v2.700", "PROCESSING_DOWNLOAD"   # drafts: what each init was given; became: the status that is told of it
        self.ends_in, self.renewal = 86400, "good"  # renewal: good, refused, or lost, which closes the connection with no answer
    def grants(self, kind=None):
        """What was asked of the token address, all of it or one kind."""
        return [body for method, path, body in self.asked if path == "/v2/oauth/token/" and kind in (None, body.get("grant_type"))]
    def token(self, body):
        refused = lambda error: stands.Refused(400, error=error, error_description="It was not taken.", log_id="e2e")
        if (body.get("client_key"), body.get("client_secret")) != (self.client, self.secret): raise refused("invalid_client")
        if body.get("grant_type") == "authorization_code":
            fits = "code-" + hashlib.sha256(body.get("code_verifier", "").encode()).hexdigest()
            if body.get("code") != fits or body.get("redirect_uri") != self.back: raise refused("invalid_grant")
        else:
            if self.renewal == "lost": raise TimeoutError("no answer")   # the one error at which Python's own server closes the connection and says nothing
            if self.renewal == "refused" or body.get("grant_type") != "refresh_token" or not self.refresh or body.get("refresh_token") != self.refresh: raise refused("invalid_grant")
        number = len(self.given) // 2 + 1; self.access, self.refresh = f"tiktok-access-e2e-{number}-end", f"tiktok-refresh-e2e-{number}-end"; self.given += [self.access, self.refresh]
        return {"open_id": "o-1", "scope": "user.info.basic,user.info.profile,user.info.stats,video.list,video.upload", "access_token": self.access, "expires_in": self.ends_in,
                "refresh_token": self.refresh, "refresh_expires_in": 31536000, "token_type": "Bearer"}
    def answer(self, method, path, query, headers, body):
        if (method, path) == ("POST", "/v2/oauth/token/"): return self.token(body)
        problem = lambda code: {"code": code, "message": "", "log_id": "e2e"}
        if not self.access or headers.get("Authorization") != f"Bearer {self.access}": raise stands.Refused(401, error=problem("access_token_invalid"))
        asked = lambda values: {name: values[name] for name in query["fields"][0].split(",")}   # only what was asked for by its name
        if (method, path) == ("GET", "/v2/user/info/"):
            return {"data": {"user": asked({"username": self.name, "follower_count": 12, "following_count": 3, "likes_count": 40, "video_count": 1})}, "error": problem("ok")}
        if (method, path) == ("POST", "/v2/video/list/") and 1 <= body["max_count"] <= 20:
            video = {"id": "700", "create_time": 1893578400, "title": "Export on phones", "share_url": f"https://www.tiktok.com/@{self.name}/video/700", "view_count": 90, "like_count": 7, "comment_count": 0, "share_count": 1}
            return {"data": {"videos": [asked(video)], "cursor": 1893578400000, "has_more": False}, "error": problem("ok")}
        if (method, path) == ("POST", "/v2/post/publish/content/init/"):
            self.drafts.append(body); return {"data": {"publish_id": self.publish_id}, "error": problem("ok")}
        if (method, path) == ("POST", "/v2/post/publish/status/fetch/"):
            if not self.drafts or body != {"publish_id": self.publish_id}: raise stands.Refused(400, error=problem("invalid_publish_id"))
            return {"data": {"status": self.became}, "error": problem("ok")}
        raise stands.Refused(404, error=problem("invalid_params"))
