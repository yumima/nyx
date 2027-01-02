# SPDX-License-Identifier: AGPL-3.0-only
"""The picture of a post: read by Nyx itself, kept as it was shown, sent as those very bytes, and never without a yes."""
import base64, os, pathlib, struct, sys, time, types, unittest, unittest.mock, zlib
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, deploy, desktop, opening, pictures, run, service, ui
import test_network, test_opening

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_network.Network).items() if not name.startswith("test_")})


def png(wide=640, high=400, shade=0):
    part = lambda name, data: struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", wide, high, 8, 0, 0, 0, 0)) + part(b"IDAT", zlib.compress((b"\0" + bytes([shade]) * wide) * high)) + part(b"IEND", b"")


JPEG = b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x11\x08" + struct.pack(">HH", 300, 500) + b"\x03" + b"\0" * 9 + b"\xff\xd9"
SENT = {"data": base64.b64encode(png()).decode(), "type": "image/png", "shows": "The list \u2013 by date", "width": 640, "height": 400}


class Networks(Fixture):
    """Each network is given the picture and its words first, and then the post that names it."""
    def act(self, name, at, picture=SENT, fails=False, **content): return self.ask(name, {"do": "act", "location": self.root + at, "id": "a1", "content": {"text": "Out now.", "picture": {"sha256": "x"}, **content}, **({"picture": picture} if picture else {})}, fails=fails)
    def sent(self): return [(path, body, headers) for method, path, body, headers in self.asked if method == "POST"]
    def test_a_job_that_posts_is_told_the_name_and_the_address_and_no_other_job_is(self):
        st = types.SimpleNamespace(said_of=lambda about: '[{"came": "live"}]', db=types.SimpleNamespace(close=lambda: None)); home = types.SimpleNamespace(host=lambda: {"applications": {"shop": {"address": "https://shop.example", "watch": "https://shop.example"}}}, state=lambda: st); config = {"name": "shop", "outputs": {"posts": {}}}
        self.assertIn("https://shop.example", deploy.told(home, config, {"makes": ["posts"]})); self.assertEqual(deploy.told(home, config, {"makes": ["item"]}), "")
        for near in ("http://localhost:8000", "http://127.0.0.1", "http://192.168.1.4:80", "http://shop", "http://shop.local", "http://[::1]:8000"): self.assertNotIn("http", deploy.told(types.SimpleNamespace(host=lambda: {"applications": {"shop": {"address": near, "watch": near}}}, state=lambda: st), config, {"makes": ["posts"]}), near)
        self.assertNotIn("http", deploy.told(types.SimpleNamespace(host=lambda: None), config, {"makes": ["posts"]}))
    def test_x(self):
        self.answers |= {("GET", "/2/users/me"): {"data": {"id": "100", "username": "acme"}}, ("POST", "/2/media/upload"): {"data": {"id": "77"}}, ("POST", "/2/media/metadata"): {"data": {"id": "77"}}, ("POST", "/2/tweets"): {"data": {"id": "500"}}}
        self.assertTrue(self.act("x", "/@acme")["done"]); upload, words, post = self.sent()
        self.assertEqual(upload[1], {"media": SENT["data"], "media_category": "tweet_image"}); self.assertEqual(words[1], {"id": "77", "metadata": {"alt_text": {"text": SENT["shows"]}}}); self.assertEqual(post[1], {"text": "Out now.", "media": {"media_ids": ["77"]}})
        for place in (("POST", "/2/media/upload"), ("POST", "/2/media/metadata")):   # the sign-in lacks the right: nothing is sent, and it may be taken later
            kept, self.answers[place], self.asked = self.answers[place], (403, {"detail": "no"}, {}), []; told = self.act("x", "/@acme"); self.assertEqual((told["done"], told["later"]), (False, True)); self.assertNotIn("/2/tweets", [path for path, _, _ in self.sent()]); self.answers[place] = kept
        found = {"id": "500", "created_at": "2099-01-01T00:00:00Z", "text": "Out now. https://t.co/a", "entities": {"urls": [{"url": "https://t.co/a", "expanded_url": "https://x.com/acme/status/500/photo/1"}]}}
        find = lambda text: self.ask("x", {"do": "find", "location": self.root + "/@acme", "id": "a1", "since": time.time() - 60, "content": {"text": text, "picture": {"sha256": "x"}}})
        self.answers[("GET", "/2/users/100/tweets")] = {"data": [found], "meta": {}}; self.assertTrue(find("Out now.")["found"]); self.assertEqual(find("Another"), {})   # never said to be absent, so never sent twice
    def test_mastodon_waits_until_the_picture_is_there(self):
        looks = iter([{"id": "5", "url": None}, {"id": "5", "url": "https://s/5"}]); self.answers |= {("POST", "/api/v2/media"): (202, {"id": "5", "url": None}, {}), ("GET", "/api/v1/media/5"): lambda body: next(looks), ("POST", "/api/v1/statuses"): {"id": "9", "url": "https://s/9"}}
        self.assertTrue(self.act("mastodon", "/@me")["done"]); upload, post = self.sent(); self.assertEqual(post[1], {"status": "Out now.", "media_ids": ["5"]})
        self.assertIn(png(), upload[1]); self.assertIn(SENT["shows"].encode(), upload[1]); self.assertIn(b'name="file"; filename="picture.png"', upload[1]); self.assertIn(upload[2]["Content-Type"].partition("boundary=")[2].encode(), upload[1])
    def test_bluesky(self):
        blob = {"$type": "blob", "ref": {"$link": "b"}, "mimeType": "image/png", "size": 9}
        self.answers |= {("POST", "/xrpc/com.atproto.server.createSession"): {"did": "did:plc:a", "handle": "me", "accessJwt": "jwt"}, ("POST", "/xrpc/com.atproto.repo.uploadBlob"): {"blob": blob}, ("POST", "/xrpc/com.atproto.repo.createRecord"): {"uri": "at://did:plc:a/app.bsky.feed.post/3k", "cid": "c"}}
        self.assertTrue(self.act("bluesky", "/me")["done"]); _, upload, post = self.sent(); self.assertEqual((upload[1], upload[2]["Content-Type"]), (png(), "image/png"))
        self.assertEqual(post[1]["record"]["embed"], {"$type": "app.bsky.embed.images", "images": [{"image": blob, "alt": SENT["shows"], "aspectRatio": {"width": 640, "height": 400}}]})
        self.asked = []; told = self.act("bluesky", "/me", {**SENT, "data": base64.b64encode(b"\0" * 1_000_001).decode()}); self.assertEqual(told["done"], False); self.assertIn("at most 1000 kB", told["why"]); self.assertEqual(len(self.sent()), 1)   # the sign-in alone
    def test_a_picture_that_did_not_come_sends_nothing(self):
        self.answers |= {("GET", "/2/users/me"): {"data": {"id": "100", "username": "acme"}}, ("POST", "/2/tweets"): {"data": {"id": "500"}}, ("POST", "/api/v1/statuses"): {"id": "9"}}
        for name, at in (("x", "/@acme"), ("mastodon", "/@me")): self.assertIn("did not come", self.act(name, at, None)["why"])
        self.assertEqual(self.sent(), [])


class Kept(test_opening.Opening):
    def setUp(self):
        super().setUp(); self.open(); self.owner = service.owner(self.home); self.called = self.account()
        with self.named(): opening.posting(self.home, "shop", self.owner)
        self.app = run.applications(self.home)["shop"]
        self.put("media/list.png", png()); self.put("icon.png", png(64, 64)); self.put("notes.png", b"not a picture")
    def put(self, name, data):
        path = self.app.path / name; path.parent.mkdir(exist_ok=True); path.write_bytes(data); self.at(self.app.path, "add", "-A"); self.at(self.app.path, "commit", "-qm", name); self.app = run.applications(self.home)["shop"]
    def keep(self, connector="mastodon", **content): return pictures.keep(self.home, self.app, {"text": "Out now.", **content}, connector)
    def test_it_is_known_by_its_bytes(self):
        self.assertEqual(pictures.kind(png(640, 400)), ("image/png", 640, 400)); self.assertEqual(pictures.kind(JPEG), ("image/jpeg", 500, 300))
        for data in (b"", b"<svg onload=alert(1)>", b"GIF89a" + b"\0" * 40, png(0, 9), b"\xff\xd8\xff" + b"\0" * 20):
            with self.assertRaises(pictures.Unusable): pictures.kind(data)
    def test_what_was_shown_is_what_is_kept_whatever_the_name_holds_later(self):
        one = self.keep(picture="media/list.png", shows="The list,\n by date"); first = one["picture"]; self.assertNotIn("shows", one); self.assertEqual((first["name"], first["width"], first["type"], first["shows"]), ("media/list.png", 640, "image/png", "The list, by date"))
        self.put("media/list.png", png(shade=200)); second = self.keep(picture="media/list.png", shows="The list")["picture"]; self.assertNotEqual(first["sha256"], second["sha256"]); self.assertEqual(pictures.shown(self.home, "shop", first["sha256"]), (png(), "image/png"))
        self.assertNotEqual(run.state.digest(one), run.state.digest({**one, "picture": second}))   # a yes to the one is none to the other
        (pictures.place(self.home, "shop") / "kept" / first["sha256"]).write_bytes(png(shade=9)); self.assertIsNone(pictures.shown(self.home, "shop", first["sha256"]))
        for sha in ("", "../../host.toml", "0" * 64): self.assertIsNone(pictures.shown(self.home, "shop", sha))
    def test_what_an_account_does_not_take_is_refused_before_a_yes(self):
        with unittest.mock.patch.dict(pictures.TAKE, bluesky=10), self.assertRaisesRegex(pictures.Unusable, "larger"): self.keep("bluesky", picture="media/list.png", shows="The list")
        with self.assertRaisesRegex(pictures.Unusable, "no link"): self.keep("facebook", picture="media/list.png", shows="The list", link="https://shop.example")
        for one in ({"sha256": "x"}, {"sha256": "x", "name": "n", "type": "image/png", "shows": "x", "width": "<b>", "height": 1, "bytes": 1}): self.assertIsNone(pictures.of({"content": {"picture": one}}))
        st = self.home.state(); self.addCleanup(st.db.close)
        for content in ({"text": "x", "picture": {"sha256": "x"}}, {"text": "half a sign \ud800"}): self.assertEqual(run.propose(self.home, st, self.app, "marketing", {"kind": self.called, "content": content}), "dropped")
    def test_what_is_no_picture_of_the_application_is_refused(self):
        secret = pathlib.Path(self.app.path).parent / "secret.png"; secret.write_bytes(png()); os.symlink(secret, self.app.path / "link.png"); self.at(self.app.path, "add", "-A"); self.at(self.app.path, "commit", "-qm", "link")
        for name in ("../secret.png", str(secret), "link.png", "notes.png", "none.png", ".nyx/app.toml", "media", "live-20260101-000000.png", ["media/list.png"], {"sha256": "0" * 64}, "media/list.png\n"):
            with self.assertRaises(pictures.Unusable, msg=name): self.keep(picture=name, shows="The list")
        for shows in (None, " ", "x" * 1001):
            with self.assertRaises(pictures.Unusable): self.keep(picture="media/list.png", shows=shows)
        with unittest.mock.patch.object(pictures, "MOST", 50), self.assertRaises(pictures.Unusable): self.keep(picture="media/list.png", shows="The list")
        self.assertEqual(self.keep(picture="", shows=""), {"text": "Out now."})
    def test_a_job_that_posts_is_told_what_there_is(self):
        folder = pictures.place(self.home, "shop"); folder.mkdir(parents=True, exist_ok=True); (folder / "live-20261231-120000.png").write_bytes(png()); self.app.config["outputs"][self.called]["connector"] = "mastodon"
        told = pictures.offered(self.home, self.app, {"makes": [self.called]}); self.assertIn("media/list.png: 640 by 400", told); self.assertIn("live-20261231-120000.png: Nyx's own", told); self.assertNotIn("icon.png", told); self.assertNotIn("notes.png", told); self.assertEqual(pictures.offered(self.home, self.app, {"makes": ["draft"]}), "")
    def test_it_is_sent_as_it_was_approved_and_never_alone(self):
        config = self.app.config; config["outputs"][self.called] |= {"alone": True, "disclosure": "Written with AI."}; where = config["outputs"][self.called]["location"]; job = next(name for name, one in config["jobs"].items() if self.called in one["makes"]); st = self.home.state(); self.addCleanup(st.db.close)
        with unittest.mock.patch.object(connectors, "not_ready", lambda *args: ""), unittest.mock.patch.object(connectors, "act", return_value={"ref": "https://social.example/1", "undo": {}}) as act:
            self.assertEqual(run.propose(self.home, st, self.app, job, {"kind": self.called, "content": {"text": "Out now.", "picture": "none.png", "shows": "x"}}), "dropped")
            run.propose(self.home, st, self.app, job, {"kind": self.called, "content": {"text": "Out now.", "picture": "media/list.png", "shows": "The list"}}); (item,) = [one for one in st.items(app="shop") if one["kind"] == self.called]; self.assertEqual(item["status"], run.WAITING, item["reason"]); act.assert_not_called()
            action, now = run.question(self.home, st, self.app, item); bounds = {self.called: {"at": where}}; config["jobs"][job]["mode"] = "alone"; told = run.guard.decide(action, config, {**now, "autopost": bounds, "earned": 99, "down": False}); self.assertFalse(told.allowed); self.assertIn("has a picture", told.reason)
            self.assertIn("has a picture", run.guard.decide(action, config, {**now, "autopost": {}, "alone": True, "earned": 99, "down": False}).reason)
            self.put("media/list.png", png(shade=99)); st.approve(item["id"], run.agreed(self.app.config, item), self.owner); told = run.carry(self.home, st, self.app, st.item(item["id"])); self.assertEqual(told[0], run.DONE, told); self.assertEqual(base64.b64decode(act.call_args[0][4]["data"]), png()); self.assertEqual(act.call_args[0][4]["shows"], "The list")
    def test_one_that_is_gone_is_not_sent(self):
        item = {"id": "a", "app": "shop", "content": self.keep(picture="media/list.png", shows="The list")}; self.assertEqual(pictures.of(item)["width"], 640); self.assertIsNone(pictures.of({"content": {"picture": "media/list.png"}}))
        (pictures.place(self.home, "shop") / "kept" / pictures.of(item)["sha256"]).unlink(); self.assertIsNone(pictures.shown(self.home, "shop", pictures.of(item)["sha256"]))
    def test_the_page_shows_the_kept_one_and_no_other_file(self):
        sha = self.keep(picture="media/list.png", shows="A <b>list")["picture"]["sha256"]; drawn = ui.pictured({"app": "shop", "content": {"picture": {"sha256": sha, "name": "n", "type": "image/png", "shows": "A <b>list", "width": 640, "height": 400, "bytes": 9}}}); self.assertIn("A &lt;b&gt;list", drawn); self.assertNotIn("<b>list", drawn)
        answer = []
        with unittest.mock.patch.object(ui.http.server.BaseHTTPRequestHandler, "send_response", lambda this, code, *more: answer.append(code) or real(this, code, *more)) if (real := ui.http.server.BaseHTTPRequestHandler.send_response) else None, self.assertRaises(UnicodeDecodeError): self.ask("GET", f"/picture?app=shop&sha={sha}")   # the bytes of a picture, and no words
        self.assertEqual(answer, [200])
        for query in (f"app=other&sha={sha}", "app=shop&sha=../app.toml", "app=../shop&sha=" + sha): self.assertEqual(self.ask("GET", "/picture?" + query)[0], 404, query)
    def test_only_the_owner_has_one_taken_and_the_page_tells_of_it(self):
        for page in ("//other.example/x", "https://other.example", "http://shop.example/", "javascript:x()", "/a b", "\\\\other.example", "/\n"): self.assertEqual(pictures.press(self.home, "shop", "https://shop.example", self.owner, lambda work: self.fail("taken"), page if page != "/\n" else "/\nx")["result"], run.REFUSED, page)
        for page, whole in (("", "https://shop.example"), ("/#sample", "https://shop.example/#sample"), ("?day=1", "https://shop.example?day=1"), ("about", "https://shop.example/about")): self.assertEqual(pictures.page_of("https://shop.example", page), whole)
        for who in ("", "nyx", "sam"): self.assertEqual(pictures.press(self.home, "shop", "https://shop.example", who, lambda work: self.fail("taken")), service.answer(run.REFUSED, "only the owner of this computer has one taken"))
        self.addCleanup(pictures.TAKING.clear); later = []; pictures.press(self.home, "shop", "https://shop.example", self.owner, later.append); self.assertIn("is being taken", ui.of_it(self.home, "k", "shop")); self.assertEqual(pictures.press(self.home, "shop", "https://shop.example", self.owner, later.append)["result"], run.REFUSED)
        with unittest.mock.patch.object(pictures, "take", side_effect=pictures.Unusable("no browser")): later[0]()
        self.assertIn("could not be taken: no browser", ui.of_it(self.home, "k", "shop")); self.assertEqual(self.ask("POST", "/picture-take", {"app": "shop"})[0], 403)
        for name in ("../../host.toml", "live-20260101-000000.png", ""): self.assertEqual(self.ask("GET", "/picture?app=shop&name=" + name)[0], 404)
    def test_a_picture_of_the_live_page_is_taken_with_a_browser_or_not_at_all(self):
        tool = pathlib.Path(self.home.data) / "browser"; tool.write_text(f"#!{sys.executable}\nimport sys, pathlib\nout = next(one.partition('=')[2] for one in sys.argv if one.startswith('--screenshot='))\npathlib.Path(out).write_bytes(bytes.fromhex('{png().hex()}'))\n"); tool.chmod(0o755)
        import monitor
        with unittest.mock.patch.object(monitor, "ask", return_value=("it answers 502", None)), self.assertRaisesRegex(pictures.Unusable, "502"): pictures.take(self.home, "shop", "https://shop.example", [None, str(tool)])
        up = unittest.mock.patch.object(monitor, "ask", return_value=("", None)); up.start(); self.addCleanup(up.stop)
        name = pictures.take(self.home, "shop", "https://shop.example", [None, str(tool)]); self.assertEqual(pictures.taken(self.home, "shop"), [name]); self.assertIn(f"{name}: Nyx's own picture of its live page https://shop.example, taken on", pictures.offered(self.home, self.app, {"makes": [self.called]})); self.assertEqual(self.keep(picture=name, shows="The page")["picture"]["width"], 640)
        for address, browsers in (("https://shop.example", []), ("", [str(tool)]), ("file:///etc/passwd", [str(tool)]), ("https://shop.example", ["/bin/true"])):
            with self.assertRaises(pictures.Unusable): pictures.take(self.home, "shop", address, browsers)

    @unittest.skipUnless(any(desktop.found_browsers()), "no browser of the Chrome family is here")
    def test_the_real_browser_takes_one(self):
        data = pictures.latest(self.home, "shop", pictures.take(self.home, "shop", f"http://127.0.0.1:{self.port}/"))[0]; self.assertEqual(pictures.kind(data), ("image/png", pictures.WIDE, pictures.HIGH)); self.assertGreater(len(data), 5000)   # a page with something on it


for name in dir(test_opening.Opening):   # its stand-ins are wanted here, not its tests
    if name.startswith("test_"): setattr(Kept, name, None)


if __name__ == "__main__": unittest.main()
