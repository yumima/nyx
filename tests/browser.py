# SPDX-License-Identifier: AGPL-3.0-only
"""The owner's browser for the tests: a connection to the page's server that stands below the folder of its start and holds its cookie. What it reads is shown with the addresses as the page writes them, without that folder."""
import http.client, types


class Browser(http.client.HTTPConnection):
    def __init__(self, server, timeout=10):
        super().__init__("127.0.0.1", server.server_address[1], timeout=timeout); self.server = server
    def request(self, method, path, body=None, headers={}):
        super().request(method, self.server.base + path, body, {"Cookie": f"nyx-{self.port}={self.server.door}", **headers})
    def getresponse(self):
        answer = super().getresponse(); body, base = answer.read().replace(self.server.base.encode(), b""), self.server.base
        headers = http.client.HTTPMessage()
        for name, value in answer.headers.items(): headers[name] = value.replace(base, "") if name == "Location" else value
        return types.SimpleNamespace(status=answer.status, headers=headers, read=lambda: body, getheader=lambda name, other=None: headers.get(name, other))
