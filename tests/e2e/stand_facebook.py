# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for Meta's Graph API with one Page: its comments and figures are read, and posts and answers are kept, with the Page's token."""
import json, stands


class Stand:
    host, name, key, page = "graph.facebook.com", "Example Page", "page-token-e2e", "1000"
    def __init__(self):
        self.asked, self.scopes = [], ["pages_read_engagement", "pages_read_user_content"]
        self.posts, self.deleted, self.cut = {}, [], False   # cut: the next post is kept, and its answer is lost
        self.comments = [self.comment("122_2", "7", "Sam", "Does it run offline?"), self.comment("122_3", self.page, self.name, "Thank you all.")]
    def comment(self, id, who, name, text):
        return {"id": id, "message": text, "created_time": stands.now().replace("Z", "+0000"), "from": {"id": who, "name": name}, "permalink_url": f"https://www.facebook.com/{id}"}
    def answer(self, method, path, query, headers, body):
        if headers.get("Authorization") != f"Bearer {self.key}": raise stands.Refused(400, error={"message": "Invalid OAuth access token - Cannot parse access token", "type": "OAuthException", "code": 190})
        call = path.partition("/v")[2].partition("/")[2]
        if method == "POST" and path == "/":
            told = {"type": "PAGE", "is_valid": True, "scopes": self.scopes, "expires_at": 0}
            return [{"code": 200, "body": json.dumps({"data": told})}]
        if method == "GET" and call == "me": return {"id": self.page, "name": self.name}
        if method == "GET" and call == self.page: return {"id": self.page, "name": self.name, "followers_count": 12}
        if method == "GET" and call == f"{self.page}/published_posts":
            post = {"id": f"{self.page}_122", "message": "Version 2 is out.", "created_time": stands.now().replace("Z", "+0000")}
            if "since" in query: return {"data": [{**post, "comments": {"data": self.comments}}]}
            if "attachments" in query["fields"][0]: return {"data": [{"id": id, "message": one["message"], "created_time": one["at"].replace("Z", "+0000"), **({"attachments": {"data": [{"unshimmed_url": one["link"]}]}} if "link" in one else {})} for id, one in reversed(self.posts.items()) if one["to"].endswith("/feed")]}
            return {"data": [{**post, "reactions": {"data": [], "summary": {"total_count": 5}}, "comments": {"data": [], "summary": {"total_count": 2}}, "shares": {"count": 1}}]}
        if method == "POST" and call in (f"{self.page}/feed", "122_2/comments"):
            right = "pages_manage_posts" if call.endswith("/feed") else "pages_manage_engagement"
            if right not in self.scopes: raise stands.Refused(403, error={"message": f"Requires {right}", "type": "OAuthException", "code": 200})
            id = f"{self.page}_{900 + len(self.posts)}" if call.endswith("/feed") else f"122_{900 + len(self.posts)}"; self.posts[id] = {**body, "to": call, "at": stands.now()}
            if self.cut: self.cut = False; raise stands.Refused(500, error={"message": "Service temporarily unavailable", "type": "OAuthException", "code": 2})
            return {"id": id}
        if method == "GET" and call == "122_2": return {"id": "122_2", "can_comment": True}
        if method == "DELETE" and call in self.posts: self.posts.pop(call); self.deleted.append(call); return {"success": True}
        raise stands.Refused(400, error={"message": f"Unsupported {method.lower()} request", "type": "GraphMethodException", "code": 100})
