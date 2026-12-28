# SPDX-License-Identifier: AGPL-3.0-only
"""Signing in to a service in a browser: one answer is taken, at 127.0.0.1, and what fails keeps nothing."""
import base64, hashlib, http.client, http.server, json, pathlib, socket, sys, threading, time, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, connectors, keys, renewal, service, signin
import test_account
from test_path import APP

Fixture = type("Fixture", test_account.Account.__bases__, {name: value for name, value in vars(test_account.Account).items() if not name.startswith("test_")})   # its set-up, without its tests

AUTHORIZE, TOOT, TYPED = "https://login.example.com/authorize", "https://social.example.com/@name", "https://social.example.com/users/name"
SERVICE = {"title": "Social", "api": "social.example.com", "token": ("login.example.com", "/token"), "client": "client_id", "secret_in": "body", "authorize": AUTHORIZE,
           "rights": ("read", "write"), "between": " ", "proof": "base64url", "needs_secret": True, "app": "make an app, and set its address to {redirect}",
           "typed": r"https://social\.example\.com/users/([A-Za-z0-9_]+)/?"}
GIVEN = {"access_token": "access-new", "token_type": "Bearer", "expires_in": 3600, "refresh_token": "refresh-new", "scope": "read,write"}
HIDDEN = ("the-client-secret", "the-code", "access-new", "refresh-new")


class Service:
    """A stand-in for the service: its token address, and the browser that comes back from its sign-in page."""
    def serve(self):
        self.forms, self.answer, self.pages, self.back, self.threads = [], (200, GIVEN), [], [], []
        self.brings = {"code": "the-code"}   # what the browser comes back with, beside the state
        test = self
        class StandIn(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                test.forms.append(dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode())))
                status, said = test.answer
                self.close_connection = True
                if status is None: return   # closed without an answer
                body = json.dumps(said).encode()
                self.send_response(status); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
            def log_message(self, *args): pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), StandIn)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        with socket.socket() as free: free.bind(("127.0.0.1", 0)); port = free.getsockname()[1]
        for module, name, stand_in in ((renewal, "connection", lambda host: http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)), (signin, "PORT", port), (signin, "LONGEST", 20)):
            patch = unittest.mock.patch.object(module, name, stand_in); patch.start(); self.addCleanup(patch.stop)
    def get(self, target, method="GET", host=None):
        line = http.client.HTTPConnection("127.0.0.1", signin.PORT, timeout=10)
        try:
            line.request(method, target, headers={"Host": host or f"127.0.0.1:{signin.PORT}"}); answer = line.getresponse()
            self.heads = answer.headers
            return answer.status, answer.read().decode()
        finally: line.close()
    def browser(self, page):
        """Open a page as a browser does: the service sends it back, from a thread."""
        asked = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(page).query)); self.pages.append(asked)
        target = urllib.parse.urlsplit(asked["redirect_uri"]).path + "?" + urllib.parse.urlencode({"state": asked["state"], **self.brings})
        self.threads.append(threading.Thread(target=lambda: self.back.append(self.get(target)), daemon=True)); self.threads[-1].start()
        return True


class SignIn(Service, unittest.TestCase):
    def setUp(self): self.serve(); self.said = []
    def sign_in(self, answer="y", open=None, say=None, **more):
        return signin.sign_in("mastodon", SERVICE | more, "the-client", "the-client-secret", lambda question: answer, say or self.said.append, open=open or self.browser)
    def failed(self, **more):
        with self.assertRaises(signin.Failed) as raised: self.sign_in(**more)
        for word in (*HIDDEN, "the-client", *(form["code_verifier"] for form in self.forms), *(page["state"] for page in self.pages)): self.assertNotIn(word, str(raised.exception))
        self.closed()
        return str(raised.exception)
    def closed(self):
        with self.assertRaises(ConnectionRefusedError): socket.create_connection(("127.0.0.1", signin.PORT), timeout=5).close()

    def test_a_good_answer_gives_a_record_and_the_proof_fits(self):
        written = {"base64url": lambda digest: base64.urlsafe_b64encode(digest).decode().rstrip("="), "hex": lambda digest: digest.hex()}
        for proof, client in (("base64url", "client_id"), ("hex", "client_key")):
            with self.subTest(proof):
                self.forms.clear(); self.pages.clear(); self.back.clear(); before = time.time()
                record = self.sign_in("YES", proof=proof, client=client)
                self.assertTrue(before + 3600 <= record.pop("ends") <= time.time() + 3600)
                self.assertEqual(record, {"service": "mastodon", "client": "the-client", "secret": "the-client-secret", "access": "access-new", "refresh": "refresh-new", "why": ""})
                (form,), (page,) = self.forms, self.pages
                self.assertEqual(page["code_challenge"], written[proof](hashlib.sha256(form.pop("code_verifier").encode()).digest()))
                self.assertEqual(form, {"grant_type": "authorization_code", "code": "the-code", "redirect_uri": signin.redirect(), client: "the-client", "client_secret": "the-client-secret"})
                self.assertEqual((page["response_type"], page[client], page["scope"], page["code_challenge_method"]), ("code", "the-client", "read write", "S256"))
                self.threads[-1].join(10); self.assertEqual(self.back, [(200, signin.THANKS)]); self.closed()
        self.assertFalse([word for word in HIDDEN if word in "\n".join(self.said)])
    def test_a_browser_is_opened_only_after_a_yes(self):
        for typed in ("n", "", "yes please"):
            with self.subTest(typed):
                opened = unittest.mock.Mock()
                self.assertEqual(self.sign_in(typed, open=opened, say=lambda line: self.browser(line) if line.startswith(AUTHORIZE) else None)["access"], "access-new")   # opened by hand, from the address that is said
                opened.assert_not_called()
        for opened in (unittest.mock.Mock(return_value=False), unittest.mock.Mock(side_effect=OSError)):
            def say(line):
                if "by hand" in line: self.browser(opened.call_args.args[0])
            self.assertEqual(self.sign_in(open=opened, say=say)["access"], "access-new")
    def test_every_other_request_is_refused_and_changes_nothing(self):
        right = "/nyx?state=the-state&code=the-code"
        with signin.listening("the-state") as answers:
            for name, target, more in (("a wrong state", "/nyx?state=another&code=the-code", {}), ("no state", "/nyx?code=the-code", {}), ("two states", right + "&state=the-state", {}), ("another path", right.replace("/nyx", "/nyx/"), {}),
                                       ("the root", right.replace("/nyx", "/"), {}), ("a POST", right, {"method": "POST"}), ("a method nobody knows", right, {"method": "OTHER"}), ("another host", right, {"host": f"localhost:{signin.PORT}"}),
                                       ("no port", right, {"host": "127.0.0.1"}), ("no code", "/nyx?state=the-state", {}), ("an empty code", "/nyx?state=the-state&code=", {}), ("two codes", right + "&code=b", {}), ("both", right + "&error=b", {})):
                with self.subTest(name): self.assertEqual(self.get(target, **more), (404, "")); self.assertTrue(answers.empty())
            self.assertEqual(self.get(right), (200, signin.THANKS))
            self.assertEqual((self.heads["Cache-Control"], self.heads["Referrer-Policy"], self.heads.get_content_type()), ("no-store", "no-referrer", "text/plain"))
            self.assertEqual(self.get(right), (404, ""))
            self.assertEqual(answers.get(timeout=5), ("code", "the-code")); self.assertEqual(self.get(right), (404, "")); self.assertTrue(answers.empty())
    def test_it_listens_on_this_computer_alone_and_no_longer_than_it_must(self):
        bound = []
        class Seen(signin.Server):
            def __init__(self, *args): super().__init__(*args); bound.append(self.server_address)
        with unittest.mock.patch.object(signin, "Server", Seen):
            self.sign_in(); self.closed()
            self.brings = {"error": "access_denied"}; self.failed()
            with self.assertRaises(KeyboardInterrupt): self.sign_in(say=unittest.mock.Mock(side_effect=KeyboardInterrupt))
            self.closed()
        self.assertEqual(bound, [("127.0.0.1", signin.PORT)] * 3)
    def test_a_browser_that_returns_only_when_it_is_closed_holds_nothing_up(self):
        closed = threading.Event(); self.addCleanup(closed.set)
        def stays(page): self.browser(page); closed.wait(60); return True
        began = time.monotonic(); self.assertEqual(self.sign_in(open=stays)["access"], "access-new"); self.assertLess(time.monotonic() - began, 15)
    def test_a_port_that_is_in_use_is_said(self):
        with socket.socket() as other, unittest.mock.patch.object(signin, "BUSY", 0):
            other.bind(("127.0.0.1", signin.PORT)); other.listen()
            with self.assertRaisesRegex(signin.Failed, f"^port {signin.PORT} of this computer is in use$"): self.sign_in()
        self.assertEqual(self.pages, [])
    def test_without_an_answer_it_ends(self):
        with unittest.mock.patch.object(signin, "LONGEST", 0.2): self.assertIn("no answer came", self.failed(open=lambda page: True))
        self.assertEqual(self.forms, [])
    def test_what_fails_is_said_without_a_secret(self):
        self.brings = {"error": "access_denied"}; self.assertEqual(self.failed(), "the sign-in was not allowed at the service"); self.assertEqual(self.forms, [])
        self.brings = {"code": "the-code"}
        for answer, said in (((400, {"error": "the-code the-client-secret"}), "it answered 400"), ((None, None), "gave no answer"), ((200, {name: value for name, value in GIVEN.items() if name != "refresh_token"}), "gave no refresh token"),
                             ((200, GIVEN | {"access_token": ""}), "can't read"), ((200, ["access-new"]), "can't read"), ((200, GIVEN | {"scope": "read the-code"}), "the service did not give: write")):
            with self.subTest(said): self.answer = answer; self.assertIn(said, self.failed())
        with unittest.mock.patch.object(renewal, "connection", return_value=unittest.mock.Mock(connect=unittest.mock.Mock(side_effect=ConnectionRefusedError))): self.assertIn("could not be reached", self.failed())
    def test_a_scope_that_is_left_out_means_all_that_was_asked_for(self):
        self.answer = (200, {name: value for name, value in GIVEN.items() if name != "scope"}); self.assertEqual(self.sign_in()["access"], "access-new")


class Account(Service, Fixture):
    def setUp(self):
        Fixture.setUp(self); self.serve()
        self.belongs, self.meanwhile = "name", None   # whose the record is; and what happens while it is tried
        for module, name, stand_in in ((renewal, "SERVICES", {"mastodon": SERVICE}), (keys, "fetch", lambda home, app, name, fully=False: self.kept.get((app, name)))):
            patch = unittest.mock.patch.object(module, name, stand_in); patch.start(); self.addCleanup(patch.stop)
    def call(self, where, table, request):
        self.asked.append((table["secret"], table["location"]))
        self.assertEqual(renewal.kept(where.home, where.app, table["secret"])["access"], "access-new")
        if self.meanwhile: self.meanwhile(table["secret"])
        return {"as": self.belongs}
    def hear(self, line):
        self.said.append(line)
        if line.startswith(AUTHORIZE): self.browser(line)
    def account(self, address=TYPED, typed=("the-client", "the-client-secret"), **more):
        left = iter(typed)
        return connect.account(self.home, "example", address, **{"say": self.hear, "secret": lambda question: next(left), "ask": lambda question: "n", "open": self.open, **more})
    def record(self, **more): return {"service": "mastodon", "client": "the-client", "secret": "the-client-secret", "access": "access-old", "refresh": "refresh-old", "ends": 1, "why": "refused"} | more
    def merged(self, table='[outputs.social]\nmax_a_day = 1\n', location=TOOT):
        (self.app / ".nyx/app.toml").write_text(APP + f'[secrets]\nsocial-key = "the sign-in"\n{table}connector = "mastodon"\nlocation = "{location}"\nsecret = "social-key"\n'); self.commit("an account")
        self.kept[("example", "social-key")] = renewal.wrapped(self.record())
    def now(self, name="social-key"): return renewal.kept(self.home, "example", name)

    def test_a_new_account_ends_with_a_record_and_a_branch(self):
        lines = self.account()
        self.assertIn("connected: it signs in as name; its key is kept", lines[0]); self.assertEqual(self.branches(), ["nyx/account-mastodon"])
        self.assertEqual(self.settings("nyx/account-mastodon")["outputs"]["mastodon"]["location"], TOOT)
        self.assertEqual(list(self.kept), [("example", "mastodon-key")]); self.assertEqual((self.now("mastodon-key")["refresh"], self.now("mastodon-key")["why"]), ("refresh-new", ""))
        self.assertEqual(self.said[0], f"make an app, and set its address to {signin.redirect()}")
        self.assertFalse([word for word in HIDDEN if word in "\n".join(self.said + lines)])
    def test_a_refused_sign_in_leaves_no_key_and_no_branch(self):
        self.brings = {"error": "access_denied"}; self.assertEqual(self.refused(), "the sign-in was not allowed at the service")
        self.assertIn("no client id", self.refused(typed=("", ""))); self.assertIn("no client secret", self.refused(typed=("the-client", "")))
        self.brings = {"code": "the-code"}; self.belongs = "other"; self.assertEqual(self.refused(), "the key signs in as other, not as name")
        self.assertEqual((self.kept, self.branches()), ({}, []))
    def test_the_same_command_signs_in_again(self):
        for address in (TYPED, TOOT):
            with self.subTest(address):
                self.merged(); self.asked.clear()
                self.assertEqual(self.account(address), ["connected: it signs in as name; its key social-key is kept, encrypted for this computer and this account"])
                self.assertEqual((self.branches(), list(self.kept), self.tried()), ([], [("example", "social-key")], [("social-key-new-", TOOT)]))
                self.assertEqual((self.now()["refresh"], self.now()["why"]), ("refresh-new", ""))
        self.merged("[sources.social]\n", TOOT + "/figures"); self.asked.clear(); self.account()   # one that is only read
        self.assertEqual((self.branches(), self.tried(), self.now()["why"]), ([], [("social-key-new-", TOOT)], ""))
    def tried(self): return [(name[:-16], place) for name, place in self.asked]   # without the part that is made for one run
    def test_each_key_of_one_account_is_signed_in_and_first_the_one_that_needs_it(self):
        self.merged(); path = self.app / ".nyx/app.toml"; path.write_text(path.read_text().replace('[secrets]\n', '[secrets]\nread-key = "to read"\n') + f'[sources.mentions]\nconnector = "mastodon"\nlocation = "{TOOT}"\nsecret = "read-key"\n'); self.commit("read with a key of its own")
        self.kept[("example", "social-key")] = renewal.wrapped(self.record(why="", ends=time.time() + 9999)); self.kept[("example", "read-key")] = renewal.wrapped(self.record())
        self.assertIn("its key read-key is kept", self.account()[0]); self.assertEqual((self.now("read-key")["why"], self.now()["refresh"]), ("", "refresh-old"))
        for name in ("read-key", "social-key"): self.kept[("example", name)] = renewal.wrapped(self.record())
        lines = self.account(); self.assertIn("its key social-key is kept", lines[0]); self.assertIn("its key read-key is not signed in: run the same command again", lines[1])
        self.assertEqual(len(self.account()), 1); self.assertEqual((self.now()["why"], self.now("read-key")["why"]), ("", ""))
    def test_two_sign_ins_at_once_never_take_each_others_token_and_no_kept_key_is_touched(self):
        self.merged(); self.kept[("example", "social-key-new")] = "the owner's own"
        def another(name): self.meanwhile = None; self.belongs = "name"; self.account()
        self.meanwhile = another; self.account(); self.assertEqual(len({name for name, _ in self.asked}), 2)
        self.assertEqual(self.kept[("example", "social-key-new")], "the owner's own"); self.assertEqual(len(self.kept), 2)
    def test_a_stop_put_on_at_the_page_asks_the_service_for_nothing(self):
        self.merged(); real = self.browser
        def stopping(page): service.stop(self.home, "the-owner", "example"); return real(page)
        self.browser = stopping; self.assertIn("stopped", self.refused()); self.assertEqual((self.forms, self.asked, self.now()), ([], [], self.record()))
    def test_the_command_nyx_prints_works_however_the_settings_name_the_place(self):
        self.merged(location=TYPED); self.assertEqual(len(self.account(TYPED)), 1); self.assertEqual((self.branches(), self.now()["why"]), ([], ""))
        tag = "https://social.example.com/tags/news"; self.merged("[sources.social]\n", tag)   # a place that is no account: the owner says whose key it is
        self.assertIn("not confirmed", self.refused(address=tag)); self.assertEqual(self.now(), self.record())
        self.account(tag, ask=lambda question: "y" if "signs in as name" in question else "n"); self.assertEqual((self.branches(), self.now()["why"]), ([], ""))
        self.assertIn("name no such place", self.refused(address=tag + "/other"))
    def test_a_token_renewed_while_it_was_tried_is_the_one_that_is_kept(self):
        self.merged()
        self.meanwhile = lambda name: self.kept.__setitem__(("example", name), renewal.wrapped(self.record(refresh="refresh-newer", why="")))
        self.account(); self.assertEqual(self.now()["refresh"], "refresh-newer"); self.assertEqual(list(self.kept), [("example", "social-key")])
    def test_another_account_does_not_take_the_place_of_the_earlier_one(self):
        self.merged(); self.belongs = "other"
        self.assertEqual(self.refused(), "the key signs in as other, not as name")   # it looks that all that is kept is as before
        self.assertEqual((self.now(), list(self.kept)), (self.record(), [("example", "social-key")]))
        self.belongs = "name"
        with unittest.mock.patch.object(renewal, "PATIENCE", 0), renewal.one(self.home, "example", "social-key"): self.assertIn("being renewed by another program", self.refused())
        with unittest.mock.patch.object(keys, "put", side_effect=keys.Unavailable("busy")): self.assertIn("can't be kept on this computer", self.refused())
    def test_without_a_terminal_it_is_refused_before_anything_is_asked(self):
        for more in ({"ask": None}, {"secret": None}, {"ask": None, "secret": None}):
            with self.subTest(more): self.assertIn(f"in a terminal: nyx connect account example {TYPED}", self.refused(**more))
        self.assertEqual((self.said, self.asked), ([], []))
    def test_its_key_is_never_asked_for_by_name(self):
        self.merged(); self.kept.clear()
        again = f"not connected: sign in again: nyx connect account example {TOOT}"
        with unittest.mock.patch.object(connectors, "check", side_effect=connectors.NotReady(again)):
            self.assertEqual(connect.application(self.home, "example", say=self.said.append, secret=unittest.mock.Mock(side_effect=AssertionError("asked"))), 1)
        self.assertIn(f"  key social-key: not kept. Sign in: nyx connect account example {TOOT}", self.said)
        self.assertIn(f"  output social: {again}", self.said); self.assertEqual(self.kept, {})


if __name__ == "__main__":
    unittest.main()
