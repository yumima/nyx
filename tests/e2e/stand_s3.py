# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for one bucket at S3: it checks each request's signature as the store does, lists and hands out files, and writes nothing."""
import hashlib, hmac, json, re, stands, urllib.parse
from xml.sax.saxutils import escape


class Stand:
    host, region, id, word = "acme-feedback.s3.eu-west-1.amazonaws.com", "eu-west-1", "AKIAE2E", "s3-secret-e2e"
    key = f"{id}:{word}"
    def __init__(self):
        self.asked, self.files, self.changed = [], {}, 0
        self.put("feedback/a1.json", text="The export stops halfway.", status="open", email="sam@example.com")
        self.put("feedback/a2.json", text="All good now.", status="closed", email="kim@example.com"); self.put("private/b.json", text="Not for a job.", status="open")
    def put(self, name, **record):
        self.changed += 1; self.files[name] = (f"2030-01-01T00:00:{self.changed:02}.000Z", json.dumps(record).encode())
    def signature(self, path, query, headers):
        """What this request must be signed with, by the published rules of Signature Version 4."""
        names = re.search(r"SignedHeaders=([^,]+)", headers.get("Authorization", "")); names = names[1] if names else ""
        asked = urllib.parse.urlencode(sorted((name, value) for name, values in query.items() for value in values), quote_via=urllib.parse.quote, safe="")
        said = "\n".join(["GET", path, asked, *(f"{name}:{headers.get(name, '')}" for name in names.split(";")), "", names, hashlib.sha256(b"").hexdigest()])
        at = headers.get("x-amz-date", ""); scope, made = f"{at[:8]}/{self.region}/s3/aws4_request", ("AWS4" + self.word).encode()
        for part in (*scope.split("/"), "\n".join(["AWS4-HMAC-SHA256", at, scope, hashlib.sha256(said.encode()).hexdigest()])): made = hmac.new(made, part.encode(), hashlib.sha256).digest()
        return f"AWS4-HMAC-SHA256 Credential={self.id}/{scope}, SignedHeaders={names}, Signature={made.hex()}"
    def answer(self, method, path, query, headers, body):
        if method != "GET" or headers.get("Authorization") != self.signature(path, query, headers): raise stands.Refused(403, error="AccessDenied")
        if path != "/":
            name = urllib.parse.unquote(path[1:])
            if name not in self.files: raise stands.Refused(404, error="NoSuchKey")
            return self.files[name][1]
        rows = "".join(f"<Contents><Key>{escape(urllib.parse.quote_plus(name, safe='/'))}</Key><LastModified>{at}</LastModified></Contents>" for name, (at, _) in sorted(self.files.items()) if name.startswith(query["prefix"][0]))
        return f'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><EncodingType>url</EncodingType><IsTruncated>false</IsTruncated>{rows}</ListBucketResult>'.encode()
