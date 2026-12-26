# SPDX-License-Identifier: AGPL-3.0-only
"""The s3 source: JSON files in a folder of S3, or of a store that speaks its protocol, read against a stand-in for one."""
import datetime, hashlib, http.server, importlib.util, json, pathlib, subprocess, sys, threading, unittest, unittest.mock, urllib.parse
from xml.sax.saxutils import escape
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import connectors

KEY = "AKIA" + "IOSFODNN7EXAMPLE:wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"   # the one Amazon's published examples are signed with
AMAZON = "https://bucket.s3.eu-west-1.amazonaws.com/feedback/"


def loaded(test):
    """network/s3.py as a module."""
    sys.path.insert(0, str(connectors.NETWORK)); test.addCleanup(sys.path.remove, str(connectors.NETWORK))
    import common
    spec = importlib.util.spec_from_file_location("nyx_s3", connectors.NETWORK / "s3.py"); module = importlib.util.module_from_spec(spec)
    with unittest.mock.patch.object(common, "serve"):   # loading it answers a request on standard input
        spec.loader.exec_module(module)
    return module


class Signature(unittest.TestCase):
    def test_it_is_the_one_in_amazons_published_examples(self):
        s3, moment = loaded(self), datetime.datetime(2013, 5, 24, tzinfo=datetime.timezone.utc)
        for path, more, signature in (("/test.txt", {"Range": "bytes=0-9"}, "f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41"),
                                      ("/?lifecycle", {}, "fea454ca298b7da1c68078a5d1bdbfbbe0d65c699e0f91ac7a200a0136783543"),
                                      ("/?max-keys=2&prefix=J", {}, "34b48302e7b5fa45bde8084f4b7868a86f0a534bc59db6670ed5711ef69dc6f7")):
            sent = s3.signed("https://examplebucket.s3.amazonaws.com" + path, "us-east-1", KEY, moment, more)
            self.assertTrue(sent["Authorization"].endswith(f"Signature={signature}"), path)
    def test_the_address_says_the_bucket_and_its_region_or_the_table_does(self):
        s3 = loaded(self)
        with unittest.mock.patch.dict("os.environ", {"NYX_SECRET": KEY}):
            self.assertEqual(s3.place({"location": AMAZON}), ("https://bucket.s3.eu-west-1.amazonaws.com", "eu-west-1", "bucket", "feedback/"))
            self.assertEqual(s3.place({"location": "https://store.example.com/bucket/a%20b/", "region": "auto"}), ("https://store.example.com/bucket", "auto", "bucket", "a b/"))
            self.assertEqual([s3.place({"location": AMAZON[:-len(end)] if end else AMAZON})[3] for end in ("/", "feedback/")], ["feedback/", ""])   # never a neighbour whose name begins the same, and the whole bucket when no folder is named


class Store(unittest.TestCase):
    """A stand-in store with one bucket: `files` holds {name: (when it changed, its bytes)}, `asked` each request."""
    def setUp(self):
        self.files, self.asked, self.page, self.gone, self.refuses = {}, [], 1000, set(), lambda query: False
        test = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                path, _, query = self.path.partition("?")
                query = dict(urllib.parse.parse_qsl(query)); test.asked.append((self.command, path, query, dict(self.headers)))
                name = urllib.parse.unquote(path).removeprefix("/bucket/")
                if name == "":
                    status, data = (403, b"") if test.refuses(query) else (200, test.listing(query))
                else:
                    status, data = (200, test.files[name][1]) if name in test.files and name not in test.gone else (403, b"")
                self.send_response(status); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
            def refused(self): test.asked.append((self.command, self.path, {}, {})); self.send_response(405); self.end_headers()
            do_PUT = do_POST = do_DELETE = refused
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.location = f"http://127.0.0.1:{self.server.server_address[1]}/bucket/feedback/"
    def listing(self, query):
        names, start = sorted(name for name in self.files if name.startswith(query["prefix"])), int(query.get("continuation-token", 0))
        end = start + min(self.page, int(query["max-keys"])); more = end < len(names)
        rows = "".join(f"<Contents><Key>{escape(urllib.parse.quote_plus(name, safe='/'))}</Key><LastModified>{self.files[name][0]}</LastModified></Contents>" for name in names[start:end])
        return (f'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><EncodingType>url</EncodingType><IsTruncated>{"true" if more else "false"}</IsTruncated>'
                f'{f"<NextContinuationToken>{end}</NextContinuationToken>" if more else ""}{rows}</ListBucketResult>').encode()
    def put(self, name, record, at="2030-01-01T00:00:00.000Z"):
        self.files["feedback/" + name] = (at, record if isinstance(record, bytes) else json.dumps(record).encode())
    def ask(self, do="read", key=KEY, fails=False, **more):
        out = subprocess.run([sys.executable, str(connectors.NETWORK / "s3.py")], input=json.dumps({"do": do, "location": self.location, "region": "auto", **more}), capture_output=True, text=True, env={"PATH": "/usr/bin", "NYX_SECRET": key})
        self.assertEqual(out.returncode != 0, fails, out.stderr)
        return out.stderr if fails else json.loads(out.stdout)

    def test_only_the_named_fields_of_json_files_are_shown_and_every_request_is_a_signed_get(self):
        self.put("2030/a b+ü.json", {"text": "It crashes", "status": "open", "email": "someone at a place"}); self.put("photo.jpg", b"x"); self.put("voice.json.m4a", b"x")
        self.files["other/c.json"] = ("t", b"{}")
        told = self.ask(fields=["text", "status"]); (one,) = told["items"]
        self.assertEqual((json.loads(one["text"]), one["id"].rpartition("@")[0]), ({"text": "It crashes", "status": "open"}, "2030/a b+ü.json")); self.assertNotIn("more", told)
        self.assertNotIn("a place", json.dumps(told)); self.assertEqual(len(self.asked), 2)   # the listing and the one file: no picture, no sound, nothing beside the folder
        self.assertEqual({method for method, *_ in self.asked}, {"GET"})
        self.assertTrue(all(headers["Authorization"].startswith("AWS4-HMAC-SHA256 Credential=AKIA") and "/auto/s3/aws4_request" in headers["Authorization"] for *_, headers in self.asked))
        self.assertNotIn(KEY.partition(":")[2], json.dumps([headers for *_, headers in self.asked]))   # the secret itself is never sent
    def test_a_file_is_new_when_its_shown_words_change_and_not_when_it_changed_elsewhere(self):
        names = lambda **record: (self.put("a.json", {"text": "x", **record}), self.ask(fields=["text"])["items"][0]["id"])[1]
        first = names(seen=1); self.assertEqual(names(seen=2), first); self.assertNotEqual(names(text="y"), first)
    def test_without_fields_the_whole_text_is_given(self):
        self.put("a.json", b'{"text":  "x"}'); self.assertEqual(self.ask()["items"][0]["text"], '{"text":  "x"}')
    def test_the_fields_are_shown_in_the_order_they_are_named(self):
        self.put("a.json", {"about": "long " * 10, "text": "It crashes", "id": 7})
        text = self.ask(fields=["id", "text", "about"])["items"][0]["text"]
        self.assertTrue(text.startswith('{"id": '), text); self.assertEqual(list(json.loads(text)), ["id", "text", "about"])
    def test_an_order_that_changed_makes_nothing_new(self):
        def name(record, *fields): self.put("a.json", record); return self.ask(fields=list(fields))["items"][0]["id"]
        first = name({"text": "x", "on": {"os": "1", "app": "2"}, "z": 1}, "text", "on")
        self.assertEqual(name({"on": {"app": "2", "os": "1"}, "text": "x", "z": 2}, "text", "on"), first); self.assertEqual(name({"text": "x", "on": {"os": "1", "app": "2"}}, "on", "text"), first)
        self.assertNotEqual(name({"text": "x", "on": {"os": "1", "app": "3"}}, "text", "on"), first)
        self.assertEqual(first, "a.json@" + hashlib.sha256(b'{"on": {"app": "2", "os": "1"}, "text": "x"}').hexdigest()[:12])
    def test_where_compares_a_text_without_regard_to_case_and_to_spaces_around_it(self):
        for name, status in (("a", "Open"), ("b", " open "), ("c", "opened"), ("d", "resolved"), ("e", True)): self.put(name + ".json", {"status": status})
        shown = lambda value: sorted(one["id"].partition("@")[0] for one in self.ask(where={"status": value})["items"])
        self.assertEqual(shown("open"), ["a.json", "b.json"]); self.assertEqual(shown(" OPEN"), ["a.json", "b.json"])
        self.assertEqual((shown(1), shown(True)), ([], ["e.json"]))   # true is not 1
    def test_where_asks_for_all_of_them(self):
        for name, record in (("a", {"status": "open", "n": 1}), ("b", {"status": "closed", "n": 1}), ("c", {"n": 1}), ("d", {"status": "open", "n": True})): self.put(name + ".json", record)
        told = self.ask(where={"status": "open", "n": 1})
        self.assertEqual([one["id"].partition("@")[0] for one in told["items"]], ["a.json"]); self.assertNotIn("more", told)   # what doesn't match was read: nothing was left out
    def test_a_file_that_is_no_json_or_has_none_of_the_fields_is_said_and_passed_over(self):
        self.put("a.json", {"text": "x"}); self.put("b.json", b"not json"); self.put("c.json", b"[1]"); self.put("d.json", {"other": 1}); self.put("e.json", b"[" * 100_000)
        told = self.ask(fields=["text"])
        self.assertEqual((len(told["items"]), told["more"]), (1, "no JSON object in 3; none of its fields in 1"))
        self.put("a.json", b'{"text": "\\ud800"}'); self.assertEqual(json.loads(self.ask(fields=["text"])["items"][0]["text"]), {"text": "?"})   # half a letter stops nothing
    def test_the_names_are_read_page_by_page_and_the_newest_files_first(self):
        self.page = 300
        for n in range(502): self.put(f"{n:03}.json", {"n": n}, at=f"2030-01-01T00:{n // 60:02}:{n % 60:02}.000Z")
        told = self.ask()
        self.assertEqual((len(told["items"]), told["more"], told["items"][0]["text"]), (500, "older files not read: 2", '{"n": 501}'))
        self.assertEqual(sum("list-type" in query for _, _, query, _ in self.asked), 2)
    def test_names_past_the_most_are_said(self):
        for n in range(5001): self.put(f"{n}.jpg", b"")
        self.assertEqual(self.ask(), {"items": [], "more": "only the first 5000 names were seen"})
    def test_a_later_page_that_fails_loses_nothing_that_was_listed(self):
        self.page, self.refuses = 1, lambda query: "continuation-token" in query
        self.put("a.json", {"n": 1}); self.put("b.json", {"n": 2}); told = self.ask()
        self.assertEqual((len(told["items"]), told["more"]), (1, "only the first 1 names were seen"))
    def test_a_file_that_cant_be_read_is_said_and_when_none_can_the_source_fails(self):
        self.put("a.json", {"n": 1}); self.put("b.json", {"n": 2}); self.gone = {"feedback/b.json"}
        told = self.ask(); self.assertEqual((len(told["items"]), told["more"]), (1, "1 could not be read"))
        self.gone = set(self.files); self.assertIn("HTTP Error 403", self.ask(fails=True))
    def test_a_file_that_is_too_long_is_said(self):
        self.put("a.json", b'"' + b"x" * 2_000_000 + b'"'); self.assertEqual(self.ask(), {"items": [], "more": "1 could not be read"})
    def test_a_folder_that_cant_be_listed_fails(self):
        self.refuses = lambda query: True; self.assertIn("HTTP Error 403", self.ask(fails=True)); self.ask("check", fails=True)
    def test_check_lists_one_name_and_reads_no_file(self):
        self.put("a.json", {"n": 1}); self.assertEqual(self.ask("check"), {"as": "a key that lists bucket/feedback/"})
        ((method, path, query, _),) = self.asked; self.assertEqual((method, path, query["max-keys"], query["prefix"]), ("GET", "/bucket/", "1", "feedback/"))
    def test_a_key_that_is_no_pair_is_refused_and_nothing_is_asked(self):
        self.assertIn("<access key id>:<secret>", self.ask(key="only-one-part", fails=True)); self.assertEqual(self.asked, [])
    def test_it_writes_nothing(self):
        for do in ("act", "find", "undo"): self.assertIn(f"doesn't {do}", self.ask(do, id="a", content={"text": "x"}, fails=True))
        self.assertEqual(self.asked, [])


if __name__ == "__main__":
    unittest.main()
