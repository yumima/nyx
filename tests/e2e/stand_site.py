# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for the application's own site: each path answers as `says` tells, with a status, a redirect or a
connection that breaks off. It listens at a port of its own, since a redirect is told in a header."""
import http.server, ssl, threading, urllib.parse


class Broken(Exception):
    """The site breaks off without an answer."""


class Stand:
    host = "shop.example.com"
    def __init__(self):
        self.asked, self.says = [], {}   # path -> a status, (a status, where it redirects to) or None to break off; 200 for any other
    def answer(self, method, path, query, headers, body):
        said = self.says.get(path, 200)
        if said is None: raise Broken
        return said if isinstance(said, tuple) else (said, None)
    def listen(self, certificate, key, cleanup):
        stand = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *said): pass
            def do_GET(self):
                parts = urllib.parse.urlsplit(self.path); stand.asked.append((self.command, parts.path, None))
                try: status, to = stand.answer(self.command, parts.path, urllib.parse.parse_qs(parts.query), self.headers, None)
                except Broken: return   # each connection carries one request: it is closed here with nothing said
                self.send_response(status)
                if to: self.send_header("Location", to)
                self.send_header("Content-Length", "0"); self.end_headers()
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); context.load_cert_chain(certificate, key)
        server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        cleanup(server.server_close); cleanup(server.shutdown)
        return server.server_address[1]
