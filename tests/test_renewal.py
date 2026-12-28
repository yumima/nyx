# SPDX-License-Identifier: AGPL-3.0-only
"""A key that Nyx renews: outside the seal, by one program at a time, kept before it is used, and never sent twice."""
import base64, contextlib, http.client, http.server, io, json, os, pathlib, sys, tempfile, threading, time, tomllib, types, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, connectors, keys, nyx, renewal, run, seal, service
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests

ADDRESS = "https://social.example.com/@name"
APP = test_path.APP.replace('connector = "file"\nlocation = "outbox.jsonl"', f'connector = "mastodon"\nlocation = "{ADDRESS}"\nsecret = "social-key"').replace("[authority]", '[secrets]\nsocial-key = "the sign-in"\n[authority]')
SERVICE = {"title": "Social", "api": "social.example.com", "token": ("login.example.com", "/token"), "client": "client_id", "secret_in": "basic"}
GIVEN = {"access_token": "access-new", "token_type": "Bearer", "expires_in": 3600, "refresh_token": "refresh-new"}
AGAIN = f"not connected: sign in again: nyx connect account example {ADDRESS}"
TOKENS = ("access-old", "refresh-old", "access-new", "refresh-new", "the-client-secret")


class Renewal(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        (self.app / ".nyx/app.toml").write_text(APP); self.commit("an account")
        self.store, self.forms, self.heads, self.hosts, self.sealed, self.answers = {}, [], [], [], [], []
        self.down, self.unkept, self.meanwhile = False, None, None
        test = self
        class StandIn(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                test.heads.append((self.path, dict(self.headers)))
                test.forms.append(dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode())))
                if test.meanwhile: test.meanwhile()
                status, said = test.answers.pop(0) if test.answers else (200, GIVEN)
                self.close_connection = True
                if status is None: return   # closed without an answer
                body = json.dumps(said).encode()
                self.send_response(status); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
            def log_message(self, *args): pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), StandIn)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        def connection(host):
            self.hosts.append(host)
            if self.down: return unittest.mock.Mock(connect=unittest.mock.Mock(side_effect=ConnectionRefusedError))
            return http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        def write(home, app, name, value):   # in the key store's place
            if self.unkept and self.unkept in value: raise keys.Unavailable("busy")
            self.store[app, name] = value
        def sealed(command, request, folder, env=None, host=None, timeout=120, further=None):
            self.sealed.append((command, request, env, host, dict(self.store)))
            return b'{"done": true, "ref": "there"}'
        for module, name, stand_in in ((renewal, "SERVICES", {"mastodon": SERVICE}), (renewal, "connection", connection), (keys, "write", write),
                                       (keys, "fetch", lambda home, app, name, fully=False: self.store.get((app, name))), (seal, "available", lambda: True), (seal, "run", sealed)):
            patch = unittest.mock.patch.object(module, name, stand_in); patch.start(); self.addCleanup(patch.stop)
        self.keep()
    def record(self, **more):
        return {"service": "mastodon", "client": "the-client", "secret": "the-client-secret", "access": "access-old", "refresh": "refresh-old", "ends": time.time() + 10, "why": ""} | more
    def keep(self, **more):
        record = self.record(**more); self.store["example", "social-key"] = renewal.wrapped(record)
        return record
    def kept(self): return renewal.kept(self.home, "example", "social-key")
    def where(self, files=None): return connectors.Where(self.home, "example", files or {})
    def table(self, **more): return {"connector": "mastodon", "location": ADDRESS, "secret": "social-key"} | more
    def act(self, **more): return connectors.act(self.where(), self.table(**more), "id-1", {"text": "words"})
    def refused(self, **more):
        with self.assertRaises(connectors.NotNow) as raised: self.act(**more)
        for token in TOKENS: self.assertNotIn(token, str(raised.exception))
        self.assertEqual(self.sealed, [])
        return str(raised.exception)

    def test_a_token_far_from_its_end_is_handed_over_and_nothing_is_asked(self):
        self.keep(ends=time.time() + renewal.MARGIN + 60)
        self.act(); self.assertEqual(self.hosts, []); self.assertEqual(self.sealed[0][2], {"NYX_SECRET": "access-old"})
    def test_one_near_its_end_is_renewed_once_and_kept_before_it_is_used(self):
        self.act(); self.act()
        self.assertEqual(self.forms, [{"grant_type": "refresh_token", "refresh_token": "refresh-old"}])
        path, heads = self.heads[0]; self.assertEqual((path, heads["User-Agent"], heads["Authorization"]), ("/token", "nyx", "Basic " + base64.b64encode(b"the-client:the-client-secret").decode()))
        command, request, env, host, store = self.sealed[0]
        self.assertIn("refresh-new", store["example", "social-key"]); self.assertEqual(env, {"NYX_SECRET": "access-new"}); self.assertEqual(host, ("social.example.com", 443))
        for token in ("refresh-old", "refresh-new", "the-client-secret"): self.assertNotIn(token, f"{command} {request} {env}")
        now = self.kept(); self.assertEqual((now["access"], now["refresh"], now["why"]), ("access-new", "refresh-new", "")); self.assertAlmostEqual(now["ends"], time.time() + 3600, delta=60)
    def test_an_answer_that_names_no_refresh_token_leaves_the_earlier_one(self):
        self.answers = [(200, {name: value for name, value in GIVEN.items() if name != "refresh_token"})]
        self.act(); self.assertEqual((self.kept()["access"], self.kept()["refresh"]), ("access-new", "refresh-old"))
    def test_the_client_is_named_as_its_service_wants_it(self):
        for secret_in, secret, form in (("basic", "", {"client_key": "c"}), ("body", "s", {"client_key": "c", "client_secret": "s"}), ("body", "", {"client_key": "c"})):
            with self.subTest(secret_in=secret_in, secret=secret):
                self.forms.clear(); renewal.asked(SERVICE | {"client": "client_key", "secret_in": secret_in}, {"a": "b c"}, "c", secret)
                self.assertEqual(self.forms, [{"a": "b c", **form}]); self.assertNotIn("Authorization", self.heads[-1][1])
    def test_nothing_is_sent_with_a_token_that_could_not_be_kept(self):
        self.unkept = "refresh-new"; self.assertIn(AGAIN, self.refused())
        self.assertIn(AGAIN, self.refused()); self.assertEqual(len(self.forms), 1)   # and the refresh token, spent, is not sent again
    def test_nothing_is_asked_when_the_key_can_not_be_marked_first(self):
        self.unkept = "unanswered"; before = self.kept()
        self.assertIn("did not keep the key", self.refused()); self.assertEqual((self.forms, self.kept()), ([], before))
    def test_two_that_call_at_once_cause_one_renewal(self):
        self.meanwhile = lambda: time.sleep(0.3)
        failed = []
        def act():
            try: self.act()
            except Exception as error: failed.append(error)
        threads = [threading.Thread(target=act) for _ in range(2)]
        for one in threads: one.start()
        for one in threads: one.join(20)
        self.assertEqual((failed, len(self.forms), [env for _, _, env, _, _ in self.sealed]), ([], 1, [{"NYX_SECRET": "access-new"}] * 2))
    def test_a_lock_that_is_held_too_long_is_said_and_nothing_is_asked(self):
        with renewal.one(self.home, "example", "social-key"), unittest.mock.patch.object(renewal, "PATIENCE", 0): self.assertIn("being renewed by another program", self.refused())
        self.assertEqual(self.forms, [])
    def test_a_renewal_that_is_refused_or_not_answered_ends_in_a_new_sign_in_and_is_not_tried_again(self):
        for answer, why in (((400, {"error": "invalid_grant", "error_description": "refresh-old is not known"}), "refused"), ((400, {"error": "invalid_request"}), "refused"), ((403, {"error": "unauthorized_client"}), "refused"), ((403, {"error": "access_denied"}), "refused"), ((401, {}), "refused"),
                            ((400, {}), "unanswered"), ((400, {"error": ["invalid_grant"]}), "unanswered"), ((404, "<html>"), "unanswered"), ((500, {"error": "invalid_grant"}), "unanswered"),   # it may have been spent
                            ((None, None), "unanswered"), ((500, {}), "unanswered"), ((302, {}), "unanswered"),
                            ((200, {"token_type": "bearer"}), "unanswered"), ((200, []), "unanswered")):
            with self.subTest(answer=answer):
                self.keep(); self.forms.clear(); self.answers = [answer]
                self.assertIn(AGAIN, self.refused()); self.assertEqual((len(self.forms), self.kept()["why"], self.kept()["refresh"]), (1, why, "refresh-old"))
                self.assertIn("refused to renew" if why == "refused" else "may be spent", self.refused()); self.assertEqual(len(self.forms), 1)
    def test_what_may_pass_leaves_the_record_and_the_next_call_renews_it(self):
        before = self.kept(); self.down = True
        self.assertIn("could not be reached", self.refused()); self.assertEqual((self.kept(), self.forms), (before, []))
        self.down = False
        for answer, words in (((429, {}), "takes no more requests"), ((408, {}), "did not take the request"), ((403, "<html>"), "did not take the request"), ((403, {"title": "Forbidden"}), "did not take the request")):
            with self.subTest(answer=answer):
                self.answers = [answer]; said = self.refused()
                self.assertIn(words, said); self.assertNotIn("sign in again", said); self.assertEqual(self.kept(), before)
        self.act(); self.assertEqual(self.sealed[0][2], {"NYX_SECRET": "access-new"})
    def test_a_renewal_is_no_new_key_and_one_the_owner_keeps_is(self):
        path, first, stand_in = keys.place(self.home, "example", "social-key"), int(time.time()) - 7200, keys.write
        path.parent.mkdir(parents=True, exist_ok=True)
        def write(*given): stand_in(*given); path.write_text("not read")   # as the real one: the file is written anew each time
        def stands():
            st = self.home.state()
            try: return connect.standing(self.home, st, "example", [("outputs", "outbox", self.table())], ["social-key"])["said"]
            finally: st.db.close()
        st = self.home.state()
        with unittest.mock.patch.object(time, "time", lambda: first + 60): st.signed_in("example", self.table(), "name")
        st.db.close()
        with unittest.mock.patch.object(keys, "write", write):
            for answer, said in (((200, GIVEN), "connected as name"), ((429, {}), "connected as name"), ((403, {}), "connected as name"), ((400, {"error": "invalid_grant"}), "not tried yet"), ((500, {}), "not tried yet")):   # a sign-in that is lost is not said to be connected
                with self.subTest(answer=answer):
                    self.keep(); path.write_text("not read"); os.utime(path, (first, first)); self.answers = [answer]
                    with contextlib.suppress(connectors.NotNow): self.act()
                    self.assertEqual(self.answers, []); self.assertEqual(stands(), said)
            os.utime(path, (first, first)); self.assertEqual(stands(), "connected as name")
            keys.put(self.home, "example", "social-key", renewal.wrapped(self.record())); self.assertEqual(stands(), "not tried yet")
    def test_a_renewal_that_may_pass_is_no_finding_of_a_trial(self):
        noted = []
        with unittest.mock.patch.object(connectors, "check", side_effect=connectors.Unsigned("the service takes no more requests now")), unittest.mock.patch.object(connect, "noted", lambda home, name, found: noted.extend(found)):
            self.assertGreater(connect.application(self.home, "example", lambda line: None), 0)
            self.assertEqual([one for one in noted if one[0] == "signed_in"], [])
        with unittest.mock.patch.object(connectors, "check", side_effect=connectors.NotReady("the sign-in failed")), unittest.mock.patch.object(connect, "noted", lambda home, name, found: noted.extend(found)):
            connect.application(self.home, "example", lambda line: None); self.assertTrue([one for one in noted if one[0] == "signed_in"])
    def test_a_sign_in_that_is_held_and_lost_is_listed_as_not_connected(self):
        path = keys.place(self.home, "example", "social-key"); path.parent.mkdir(parents=True, exist_ok=True); path.write_text("not read")
        listed = lambda: next(line for line in connect.state_of(self.home) if line.startswith("app  "))
        for why, words in (("refused", "refused to renew"), ("unanswered", "may be spent")):
            with self.subTest(why):
                self.keep(why=why); self.assertIn(f"NOT CONNECTED: sign in again: nyx connect account example {ADDRESS} (", listed()); self.assertIn(words, listed())
        self.keep(); self.assertNotIn("NOT CONNECTED", listed()); self.assertEqual(self.hosts, [])
    def test_a_key_that_cant_be_read_for_a_moment_is_no_lost_sign_in(self):
        with unittest.mock.patch.object(keys, "fetch", side_effect=keys.Unavailable("busy")):
            said = self.refused(); self.assertIn("can't be read now", said); self.assertNotIn("sign in again", said)
        self.assertEqual(self.forms, []); self.act()
    def test_a_renewal_under_way_is_no_lost_sign_in_and_a_mark_that_was_left_is(self):
        seen = []; self.meanwhile = lambda: seen.append(connectors.not_ready(self.where(), self.table())); self.act(); self.assertEqual(seen, [""])
        self.keep(why="unanswered"); self.assertIn(AGAIN, connectors.not_ready(self.where(), self.table()))
    def test_one_renewed_just_as_it_is_looked_at_is_no_lost_sign_in(self):
        self.keep(why="unanswered")
        with unittest.mock.patch.object(renewal, "renewing", side_effect=lambda *_: self.keep() and False): self.assertEqual(renewal.lacks(self.home, "example", self.table()), "")
    def test_a_record_replaced_or_dropped_meanwhile_is_not_written_over(self):
        for answer in ((200, GIVEN), (400, {"error": "invalid_grant"}), (429, {}), (408, {})):
            for theirs in (renewal.wrapped(self.record(access="theirs", ends=time.time() + 9999)), None):
                with self.subTest(answer=answer[0], dropped=theirs is None):
                    self.keep(); self.answers = [answer]
                    self.meanwhile = lambda: self.store.update({("example", "social-key"): theirs})
                    self.assertIn("changed meanwhile", self.refused()); self.assertEqual(self.store["example", "social-key"], theirs)
    def test_the_addresses_are_the_fixed_ones_and_a_location_elsewhere_is_refused(self):
        self.act(location="https://social.example.com/login.evil.example"); self.assertEqual(self.hosts, ["login.example.com"])
        self.keep(); self.hosts.clear(); self.sealed.clear()
        for location in ("https://evil.example/@name", "http://social.example.com/@name", "https://me" + "@social.example.com/@name","https://social.example.com:444/@name", "https://social.example.com.evil.example/"):
            with self.subTest(location):
                said = "connector 'mastodon' reaches social.example.com alone, and its location names another address"
                self.assertEqual(renewal.lacks(self.home, "example", self.table(location=location)), said); self.assertEqual(self.refused(location=location), said)
                self.assertTrue([one for one in nyx.shape(tomllib.loads(APP.replace(ADDRESS, location))) if one.startswith("outputs.outbox.location")])
        self.assertEqual(self.hosts, [])
        self.assertEqual(nyx.shape(tomllib.loads(APP)), [])
        self.assertTrue([one for one in nyx.shape(tomllib.loads(APP.replace('secret = "social-key"\n', ""))) if one.startswith("outputs.outbox.secret")])
        self.assertIn("it needs a key", renewal.lacks(self.home, "example", {"connector": "mastodon", "location": ADDRESS}))
    def test_no_other_is_handed_such_a_key(self):
        self.assertIsNone(keys.get(self.home, "example", "social-key")); self.assertIsNotNone(keys.get(self.home, "example", "social-key", renewed=True))
        own = {"connector": "./connectors/post.py", "location": ADDRESS, "secret": "social-key"}
        self.assertIn("handed to that one alone", connectors.not_ready(self.where(), own))
        with self.assertRaises(connectors.NotReady): connectors.act(self.where({"connectors/post.py": b""}), own, "id-1", {})
        self.keep(service="bluesky"); self.assertEqual(renewal.lacks(self.home, "example", self.table()), AGAIN); self.assertEqual(self.sealed, [])
    def test_what_is_no_record_is_none(self):
        for wrong in ({"ends": "soon"}, {"ends": True}, {"access": 5}, {"more": ""}):
            self.keep(**wrong); self.assertIsNone(self.kept(), wrong)
        for text in ("nyx-renewed:", "nyx-renewed:[]", "plain words"):
            self.store["example", "social-key"] = text; self.assertIsNone(self.kept(), text)
    def test_only_a_whole_answer_is_taken(self):
        self.assertEqual(renewal.taken(GIVEN, 100), ("access-new", "refresh-new", 3700))
        for wrong in ({"access_token": ""}, {"access_token": "a b"}, {"access_token": "a\nb"}, {"access_token": 5}, {"token_type": "mac"}, {"token_type": None}, {"expires_in": True}, {"expires_in": 0},
                      {"expires_in": "3600"}, {"expires_in": 1.5}, {"expires_in": 315360001}, {"refresh_token": 5}, {"refresh_token": None}):
            self.assertIsNone(renewal.taken(GIVEN | wrong, 100), wrong)
        self.assertIsNone(renewal.taken(None, 100))
    def test_a_yes_is_kept_while_the_sign_in_is_lost_and_no_token_is_told(self):
        self.answers, printed = [(400, {"error": "invalid_grant", "error_description": "refresh-old"})], io.StringIO()
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
            item = self.waiting(); self.assertEqual(connectors.not_ready(self.where(), self.table()), ""); self.assertEqual(self.forms, [])   # asking whether it is ready asks no network
            answer = self.yes(item); self.assertEqual(answer["result"], "held"); self.assertIn(AGAIN, answer["reason"]); self.assertEqual(len(self.forms), 1)
            run.cycle(self.home, test_path.ENGINES); now = service.item(self.home, item["id"])
            (need,) = [one["need"] for one in service.needs(self.home)]
        self.assertEqual((now["status"], len(self.forms), self.sealed), ("held", 1, []))
        self.assertTrue(need["yours"]); self.assertIn(f"This can't be sent yet: {AGAIN}", need["ask"]); self.assertNotIn("nyx key set", str(need))
        for token in TOKENS:
            self.assertNotIn(token, now["reason"] + printed.getvalue() + self.home.ledger.read_text())
            for path in (path for path in self.home.data.rglob("*") if path.is_file()): self.assertNotIn(token.encode(), path.read_bytes(), path)
        self.keep(ends=time.time() + 10 ** 6)   # signed in again: the same yes carries it out
        with unittest.mock.patch.object(run.time, "time", lambda later=time.time() + run.AGAIN + 1: later): run.cycle(self.home, test_path.ENGINES)
        self.assertEqual(service.item(self.home, item["id"])["status"], "done"); self.assertEqual(self.sealed[0][2], {"NYX_SECRET": "access-old"})


class Kept(unittest.TestCase):
    def test_a_value_the_key_store_does_not_take_leaves_the_earlier_file(self):
        with tempfile.TemporaryDirectory() as folder:
            home = types.SimpleNamespace(config=pathlib.Path(folder)); path = keys.place(home, "example", "k")
            path.parent.mkdir(parents=True); path.write_text("what it held")
            def creds(*args, value=None, fully=False):
                pathlib.Path(args[-1]).write_text("half"); raise keys.Unavailable("busy")
            with unittest.mock.patch.object(keys, "MAC", False), unittest.mock.patch.object(keys, "creds", creds), self.assertRaises(keys.Unavailable): keys.put(home, "example", "k", "new")
            self.assertEqual(path.read_text(), "what it held"); self.assertEqual([one.name for one in path.parent.iterdir()], ["k.cred"])


if __name__ == "__main__":
    unittest.main()
