# SPDX-License-Identifier: AGPL-3.0-only
"""Stand-ins for the services Nyx works with. Each takes the key the real one would take, refuses any other as the real
one does, keeps what it is given, and answers with the fields the real one's documentation names."""
import datetime, html, http.server, json, ssl, threading, urllib.parse

now = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


class Refused(Exception):
    def __init__(self, code, **answer):
        self.code, self.answer = code, answer


class Mastodon:
    host, name, key = "social.example", "acme", "mastodon-token-e2e"
    def __init__(self):
        self.posts, self.once, self.deleted, self.asked = {}, {}, [], []
        self.mentions = [self.post("The export button does nothing on my phone.", "sam@example.com", "7001")]
    def post(self, text, by, id, parent=None):
        return {"id": id, "created_at": now(), "url": f"https://{self.host}/@{by}/{id}", "content": f"<p>{html.escape(text)}</p>", "account": {"acct": by}, "visibility": "public",
                "in_reply_to_id": parent, "mentions": [], "replies_count": 2, "reblogs_count": 1, "favourites_count": 5}
    def answer(self, method, path, query, headers, body):
        if path == "/api/v1/instance": return {"version": "4.3.0"}
        if headers.get("Authorization") != f"Bearer {self.key}": raise Refused(401, error="The access token is invalid")
        if path == "/api/v1/accounts/verify_credentials": return {"id": "1", "acct": self.name, "followers_count": 12, "following_count": 3, "statuses_count": len(self.posts)}
        if path == "/api/v1/accounts/1/statuses": return list(self.posts.values())[::-1]
        if path == "/api/v1/notifications": return [{"type": "mention", "status": one} for one in self.mentions]
        if path == "/api/v1/statuses" and method == "POST":
            mark = headers["Idempotency-Key"]
            if mark not in self.once:
                self.once[mark] = id = str(9001 + len(self.once)); self.posts[id] = self.post(body["status"], self.name, id, body.get("in_reply_to_id"))
            return self.posts[self.once[mark]]
        if path.startswith("/api/v1/statuses/"):
            id = path.rsplit("/", 1)[1]
            if method == "DELETE" and id in self.posts: self.deleted.append(id); return self.posts.pop(id)
            for one in (*self.posts.values(), *self.mentions):
                if one["id"] == id: return one
        raise Refused(404, error="Record not found")


class Bluesky:
    host, name, key, did = "bsky.social", "acme.example.com", "blue-sky-app-pass", "did:plc:acme"
    def __init__(self):
        self.posts, self.deleted, self.asked = {}, [], []
        self.mention = {"uri": "at://did:plc:kim/app.bsky.feed.post/3kin", "cid": "c0", "indexedAt": now(), "reason": "mention", "author": {"handle": "kim.example.com"}, "record": {"text": "Does it work offline?"}}
    def answer(self, method, path, query, headers, body):
        call = path.removeprefix("/xrpc/")
        if call == "com.atproto.server.describeServer": return {"did": "did:web:bsky.social"}
        if call == "com.atproto.server.createSession":
            if body != {"identifier": self.name, "password": self.key}: raise Refused(401, error="AuthenticationRequired", message="Invalid identifier or password")
            return {"did": self.did, "handle": self.name, "accessJwt": "session-e2e"}
        if headers.get("Authorization") != "Bearer session-e2e": raise Refused(401, error="AuthMissing", message="Authentication Required")
        if call == "app.bsky.notification.listNotifications": return {"notifications": [self.mention]}
        if call == "app.bsky.feed.getPosts":
            known = {self.mention["uri"]: self.mention, **{uri: {"uri": uri, "cid": "c1", "record": record, "replyCount": 1, "repostCount": 0, "quoteCount": 0, "likeCount": 4} for uri, record in self.posts.items()}}
            return {"posts": [known[one] for one in query.get("uris", []) if one in known]}
        if call == "com.atproto.repo.listRecords": return {"records": [{"uri": uri, "value": record} for uri, record in reversed(self.posts.items())]}
        if call == "com.atproto.repo.createRecord":
            uri = f"at://{self.did}/{body['collection']}/3k{len(self.posts) + len(self.deleted) + 1}"; self.posts[uri] = body["record"]
            return {"uri": uri, "cid": "c1"}
        if call == "com.atproto.repo.deleteRecord": self.deleted.append(body["rkey"]); self.posts.pop(f"at://{self.did}/{body['collection']}/{body['rkey']}"); return {}
        if call == "app.bsky.actor.getProfile": return {"followersCount": 8, "followsCount": 2, "postsCount": len(self.posts)}
        if call == "app.bsky.feed.getAuthorFeed": return {"feed": []}
        raise Refused(404, error="MethodNotImplemented", message=call)


class Grok:
    """A model at an address: it lists its models, and answers each job by the words `says` finds in what it is asked."""
    host, key = "api.x.ai", "xai-key-e2e"
    def __init__(self):
        self.asked, self.says = [], lambda words: {"ok": True}
    def answer(self, method, path, query, headers, body):
        if headers.get("Authorization") != f"Bearer {self.key}": raise Refused(401, error="Incorrect API key provided")
        if path == "/v1/models": return {"data": [{"id": "grok-e2e"}]}
        if path == "/v1/chat/completions" and body["model"] == "grok-e2e":
            words = "\n".join(str(one["content"]) for one in body["messages"])
            return {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(self.says(words))}}], "usage": {"total_tokens": 10}}
        raise Refused(404, error="no such model")


def serve(stands, certificate, key):
    """One server for them all, told apart by the name they are asked by. Returns it; its port is the stand-ins' own."""
    named = {one.host: one for one in stands}
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *said): pass
        def handle_one(self):
            stand, parts = named[self.headers["Host"].partition(":")[0]], urllib.parse.urlsplit(self.path)
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            form = "form-urlencoded" in (self.headers.get("Content-Type") or "")   # as a token is asked for; a picture is handed on as it came, and every other request here is JSON
            body, code = dict(urllib.parse.parse_qsl(raw.decode())) if form else raw if "multipart/" in (self.headers.get("Content-Type") or "") else json.loads(raw) if raw else None, 200
            stand.asked.append((self.command, parts.path, body))
            try: said = stand.answer(self.command, parts.path, urllib.parse.parse_qs(parts.query), self.headers, body)
            except Refused as no: code, said = no.code, no.answer
            data = said if isinstance(said, bytes) else json.dumps(said).encode()   # a service that answers in no JSON gives its bytes
            self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
        do_GET = do_POST = do_DELETE = do_PUT = do_PATCH = handle_one
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); context.load_cert_chain(certificate, key)
    server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    return server
