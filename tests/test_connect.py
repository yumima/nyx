# SPDX-License-Identifier: AGPL-3.0-only
"""Connecting an engine, an application and the watcher: each is tried first, and what fails changes nothing."""
import io, json, pathlib, socket, sys, tomllib, unittest, unittest.mock, urllib.error
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, connectors, engines, keys, nyx, run
import test_path
from test_path import APP, HOST

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class Connect(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.kept, self.host = {}, self.home.config / "host.toml"   # in the place of this computer's own keeping of keys
        self.host.write_text(HOST + 'url = "http://127.0.0.1:1"\nmodel = "m"\n'); self.first = self.host.read_text()
        for name, stand_in in (("put", lambda home, app, name, value: self.kept.__setitem__((app, name), value)), ("get", lambda home, app, name: self.kept.get((app, name))),
                               ("held", lambda home, app: sorted(name for owner, name in self.kept if owner == app)), ("drop", lambda home, app, name: self.kept.pop((app, name), None) is not None)):
            patch = unittest.mock.patch.object(keys, name, stand_in); patch.start(); self.addCleanup(patch.stop)
    def engine(self, name, *args, did="", models=("small", "large"), **more):
        said = []
        more = {"secret": lambda question: "the-key", "ask": lambda question: "2", **more}
        return connect.engine(self.home, name, *args, say=said.append, tried=lambda home, setting, value=None: did, models_at=lambda setting, value: list(models), **more), said
    def refused(self, call, *args, **more):
        before = self.host.read_text()
        with self.assertRaises(connect.Refused) as raised: call(*args, **more)
        self.assertEqual(self.host.read_text(), before); self.assertEqual(self.kept, {})   # nothing was changed
        return str(raised.exception)

    def test_a_model_is_listed_and_its_key_kept_once_it_did_the_trial(self):
        (first, *given), said = self.engine("grok")
        table = self.home.host()["engines"]["grok"]   # usable as it now reads
        self.assertEqual((table["model"], table["runs"], table["monthly_cap"], table["key"], table["strong"]), ("large", "outside", 200, "grok", True))   # the second of the models its key may ask
        self.assertEqual(self.kept, {("engines", "grok"): "the-key"}); self.assertNotIn("the-key", self.host.read_text() + first + "".join(said))   # the value is in no file and in no word said
        self.assertTrue(self.host.read_text().startswith(self.first)); self.assertEqual(self.host.stat().st_mode & 0o777, 0o600)   # what the owner wrote stands as it was
        self.assertIn("it is listed", first); self.assertIn("its key is kept", first)
        self.assertEqual(given, ["  example: it is given no job: another engine listed before it takes them"])   # strong: asked only where no other can take the work
        st = self.home.state(); self.assertEqual(st.asked_since("grok", 0), 1); st.db.close()   # the trial was one asking of its month
    def test_a_model_and_a_cap_can_be_named_and_claude_needs_no_choice(self):
        self.engine("claude", None, 7, ask=None); self.engine("gemini", "the-model", ask=None)
        found = self.home.host()["engines"]
        self.assertEqual((found["claude"]["model"], found["claude"]["speaks"], found["claude"]["monthly_cap"], found["gemini"]["model"]), ("claude-opus-5-6", "messages", 7, "the-model"))
    def test_an_engine_that_fails_the_trial_changes_nothing(self):
        self.assertIn("did not do it: the model answered 401: its key was not taken", self.refused(self.engine, "grok", did="the model answered 401: its key was not taken"))
        self.assertIn("no key was given", self.refused(self.engine, "grok", secret=lambda question: ""))
        self.assertIn("asked for in a terminal", self.refused(self.engine, "grok", secret=None))          # nothing is read from a pipe as a key by accident
        self.assertIn("name the model: nyx connect engine grok <model>. This key may ask: small, large", self.refused(self.engine, "grok", ask=None))
        self.assertIn("name the model", self.refused(self.engine, "grok", models=()))                       # an address that lists none
        self.assertIn("neither listed in host.toml nor one Nyx knows", self.refused(self.engine, "other"))
        self.assertIn("has no monthly_cap", self.refused(self.engine, "grok", None, 0))                    # an engine never asked is not asked for a trial either
        self.kept[("engines", "grok")] = "kept by hand"; before = self.host.read_text()
        with unittest.mock.patch.object(connect, "written", lambda path, text: (_ for _ in ()).throw(connect.Refused("host.toml would not be usable with it"))), self.assertRaises(connect.Refused): self.engine("grok")
        self.assertEqual((self.kept, self.host.read_text()), ({("engines", "grok"): "kept by hand"}, before)); self.kept.clear()   # a key the owner kept before stands as it was
    def test_a_coding_agent_is_connected_with_its_own_sign_in_and_only_where_its_program_is(self):
        with unittest.mock.patch.object(connect.shutil, "which", lambda name: None):
            self.assertIn("its program, claude, is not installed: install Claude Code and sign in once", self.refused(self.engine, "claude-code"))
        with unittest.mock.patch.object(connect.shutil, "which", lambda name: str(pathlib.Path.home() / "bin" / name)):
            (first, given), _ = self.engine("claude-code", secret=None, ask=None)   # no key is asked for: the program signs in itself
        table = self.home.host()["engines"]["claude-code"]
        self.assertEqual((table["kind"], table["runs"], table["sealed"], table["network"], table["monthly_cap"]), ("coding", "outside", True, "open", "unlimited"))
        self.assertIn("~/bin/claude", table["reads"]); self.assertEqual(self.kept, {})                       # a room shows its program, and nothing else of the home folder but what is named
        self.assertNotIn("strong", table); self.assertEqual(given, "  example: it is given no job: engine 'claude-code' is a coding engine, and this job changes no files")
    def test_an_installed_agent_is_connected_as_a_strong_model_with_no_key(self):
        with unittest.mock.patch.object(connect.shutil, "which", lambda name: "/usr/bin/" + name):
            (first, given), _ = self.engine("claude-code-strong", secret=None, ask=None)
        table = self.home.host()["engines"]["claude-code-strong"]
        self.assertEqual((table["kind"], table["strong"], table["command"], table["sealed"]), ("model", True, ["claude", "-p", "{task}", "--strict-mcp-config"], True)); self.assertEqual(self.kept, {})
        self.assertNotIn("acceptEdits", " ".join(table["command"])); self.assertIn("it is given no job: another engine listed before it takes them", given)   # it answers and changes nothing; spelled-out work stays with the others
        with unittest.mock.patch.object(connect.shutil, "which", lambda name: None):
            self.assertIn("NOT CONNECTED: its program is not installed", "\n".join(connect.state_of(self.home)))
    def test_an_applications_own_count_is_said_where_it_has_a_cap(self):
        import service
        self.host.write_text(self.first + connect.table("far", {**connect.KNOWN["grok"], "model": "m"}) + '[applications.example]\nmonthly_cap = 5\n')
        st = self.home.state()
        for app in ("example", "example", "other"): st.start(app, "asked far")
        st.db.commit(); st.db.close()
        lines = service.cost_lines(self.home)
        self.assertEqual(lines[:2], ["far: asked 3 of 200 times this month; what that cost is not known: its table names no price", "  example: asked far 2 of 5 times this month, its own cap"])
        self.assertFalse([line for line in lines if line.startswith("  other")])   # an application without a cap of its own is given no line
        for said in (connect.state_of(self.home), service.report_lines(self.home)): self.assertIn("example: asked far 2 of 5", "\n".join(said))
    def test_what_a_month_cost_is_said_where_it_can_be_told_and_never_as_nothing(self):
        import service
        self.host.write_text(self.first + connect.table("far", {**connect.KNOWN["grok"], "model": "m", "price": [2, 10]}) + connect.table("agent", {**connect.KNOWN["claude-code"]}) + connect.table("unpriced", {**connect.KNOWN["gemini"], "model": "m"}))
        self.assertEqual(service.cost_lines(self.home), ["far: asked 0 of 200 times this month", "agent: asked 0 times this month, with no limit", "unpriced: asked 0 of 200 times this month"])   # the local one is not counted
        st = self.home.state()
        for name, count in (("far", 3), ("agent", 2), ("unpriced", 1)):
            for _ in range(count): st.start("example", f"asked {name}")
        st.used("far", 1_000_000, 100_000); st.used("far", 500_000, 0); st.used("unpriced", 10, 1); st.db.close()
        far, agent, unpriced = service.cost_lines(self.home)
        self.assertEqual(far, "far: asked 3 of 200 times this month; 1,500,000 tokens in and 100,000 out for 2 of them, 4.00 at its price; what the other 1 cost is not known")
        self.assertEqual(agent, "agent: asked 2 times this month, with no limit; what that cost is not known: it is a program with its own sign-in, which tells Nyx no count")
        self.assertEqual(unpriced, "unpriced: asked 1 of 200 times this month; what that cost is not known: its table names no price (10 tokens in and 1 out)")
        self.assertIn(far, service.report_lines(self.home)); self.assertIn("month      " + far, connect.state_of(self.home))
    def test_a_listed_engine_is_tried_and_nothing_is_written(self):
        before = self.host.read_text()
        (first, *_), _ = self.engine("plain"); self.assertIn("nothing needed changing", first); self.assertEqual(self.host.read_text(), before)
        self.assertIn("listed already: its monthly_cap is changed in", self.refused(self.engine, "plain", None, 5))
        self.host.write_text(before + connect.table("far", {**connect.KNOWN["grok"], "model": "m"}))
        asked = []
        self.engine("far", secret=lambda question: asked.append(question) or "new-key"); self.assertEqual(self.kept, {("engines", "grok"): "new-key"}); self.assertEqual(len(asked), 1)   # listed, its key missing: asked for
        self.engine("far", secret=lambda question: asked.append(question) or "x"); self.assertEqual(len(asked), 1)                                                                          # held: not asked for again
        self.host.write_text(before + connect.table("far", {**connect.KNOWN["grok"], "model": "m", "monthly_cap": 2}))
        with self.assertRaises(connect.Refused) as raised: self.engine("far")
        self.assertIn("asked 2 of 2 times this month", str(raised.exception))                                 # the two trials above were its month
        self.host.write_text(before + connect.table("far", connect.KNOWN["grok"]))                               # a table the owner began, with no model: not tried, and theirs to finish
        with self.assertRaises(connect.Refused) as raised: self.engine("far")
        self.assertIn("names no model: write it there", str(raised.exception))
        self.host.write_text('heartbeat = "https://name:word' + chr(64) + 'watch.example.com/beat"\n' + before)   # chr(64): written whole, it would read as an address that signs in
        said = " ".join(connect.state_of(self.home)); self.assertIn("with no sign-in in it", said); self.assertNotIn("word", said)   # refused, and never repeated
        self.host.write_text('heartbeat = "https://watch.example.com/beat"\n' + before); self.assertEqual(connect.state_of(self.home)[-1], "watcher    named: watch.example.com")
    def test_settings_that_are_not_usable_are_not_added_to(self):
        self.host.write_text(HOST + "odd = 1\n")
        with self.assertRaises(connect.Refused) as raised: self.engine("grok")
        self.assertIn("is not usable", str(raised.exception)); self.assertEqual(self.host.read_text(), HOST + "odd = 1\n")
        self.assertIn("is not usable", connect.state_of(self.home)[0])
        self.host.write_text(HOST); self.assertIn("plain              model · local · NOT CONNECTED: its table names no address or no model", connect.state_of(self.home)[0])

    def test_the_models_a_key_may_ask_are_read_from_the_address_and_a_key_not_taken_is_said(self):
        asked = []
        def answers(data=None, code=None):
            def open(request, timeout):
                asked.append((request.full_url, dict(request.header_items())))
                if code: raise urllib.error.HTTPError(request.full_url, code, "no", {}, io.BytesIO(b""))
                return io.BytesIO(json.dumps(data).encode())
            return open
        self.assertEqual(connect.models_at(connect.KNOWN["grok"], "k", answers({"data": [{"id": "b"}, {"id": "a"}, {"name": "odd"}, 7]})), ["a", "b"])
        self.assertEqual((asked[-1][0], asked[-1][1]["Authorization"]), ("https://api.x.ai/v1/models", "Bearer k"))
        connect.models_at(connect.KNOWN["gemini"], "k", answers({"data": []})); self.assertEqual(asked[-1][0], "https://generativelanguage.googleapis.com/v1beta/openai/models")
        connect.models_at(connect.KNOWN["claude"], "k", answers({"data": []})); self.assertEqual((asked[-1][0], asked[-1][1]["X-api-key"]), ("https://api.anthropic.com/v1/models", "k"))
        with self.assertRaises(connect.Refused): connect.models_at(connect.KNOWN["grok"], "k", answers(code=401))
        self.assertEqual(connect.models_at(connect.KNOWN["grok"], "k", answers(code=404)), []); self.assertEqual(connect.models_at(connect.KNOWN["grok"], "k", answers("words")), [])
        def google(words): return lambda request, timeout: (_ for _ in ()).throw(urllib.error.HTTPError(request.full_url, 400, "no", {}, io.BytesIO(json.dumps({"error": {"code": 400, "message": words, "status": "INVALID_ARGUMENT"}}).encode())))
        with self.assertRaises(connect.Refused) as raised: connect.models_at(connect.KNOWN["gemini"], "k", google("API key not valid. Please pass a valid API key."))
        self.assertIn("the key was not taken", str(raised.exception)); self.assertEqual(connect.models_at(connect.KNOWN["gemini"], "k", google("no such request")), [])

    def test_a_trial_a_model_refused_a_parameter_of_is_made_again_and_each_is_counted(self):
        def trial(refusals):
            left = [engines.Unfit("no")] * refusals
            def tried(home, setting, value=None):
                if left: raise left.pop()
                return ""
            return tried
        connect.engine(self.home, "openai", "m", say=lambda line: None, secret=lambda question: "the-key", tried=trial(2))
        st = self.home.state(); self.assertEqual(st.asked_since("openai", 0), 3); st.db.close()
        with self.assertRaises(connect.Refused) as raised: connect.engine(self.home, "grok", "m", 1, say=lambda line: None, secret=lambda question: "the-key", tried=trial(1))
        self.assertIn("was asked 1 of 1 times", str(raised.exception)); self.assertNotIn("grok", self.home.host()["engines"]); self.assertNotIn(("engines", "grok"), self.kept)   # the cap holds between the two

    def test_a_watcher_is_named_only_once_it_took_a_heartbeat(self):
        self.assertIn("begins with https://", self.refused(connect.watcher, self.home, "http://watch.example.com"))
        self.assertIn("was not told", self.refused(connect.watcher, self.home, "https://watch.example.com/nyx", beat=lambda home: "the watcher was not told: no route"))
        told = []
        self.assertIn("took it", connect.watcher(self.home, "https://watch.example.com/nyx", beat=lambda home: told.append(home.host()["heartbeat"]) or ""))
        self.assertEqual((told, self.home.host()["heartbeat"]), (["https://watch.example.com/nyx"], "https://watch.example.com/nyx"))
        connect.watcher(self.home, "https://other.example.com/", beat=lambda home: "")
        self.assertEqual((self.home.host()["heartbeat"], self.host.read_text().count("heartbeat")), ("https://other.example.com/", 1))   # named anew, not twice
        self.assertEqual(self.home.host()["engines"], tomllib.loads(self.first)["engines"])

    def test_a_model_on_this_computer_is_offered_only_while_its_server_answers(self):
        with socket.create_server(("127.0.0.1", 0)) as server:
            there = {"near": {**connect.KNOWN["hearth"], "url": f"http://127.0.0.1:{server.getsockname()[1]}"}}
            with unittest.mock.patch.object(connect, "KNOWN", there), unittest.mock.patch.object(connect, "LOCAL", ("near",)): self.assertEqual(connect.models_here(), ["near"])
        with unittest.mock.patch.object(connect, "KNOWN", there), unittest.mock.patch.object(connect, "LOCAL", ("near",)): self.assertEqual(connect.models_here(), [])
        self.assertEqual((connect.KNOWN["hearth"]["runs"], connect.KNOWN["hearth"].get("key")), ("local", None))
    def test_what_is_missing_is_said_with_the_command_that_finishes_it(self):
        settings = APP + '[secrets]\npost_key = "the token of the account that posts"\n[outputs.social]\nconnector = "mastodon"\nlocation = "https://social.example/@me"\nmax_a_day = 1\nsecret = "post_key"\n'
        (self.app / ".nyx/app.toml").write_text(settings); self.commit("an account")
        lines = "\n".join(connect.state_of(self.home))
        self.assertIn("NOT CONNECTED: 1 key(s) not kept (post_key)", lines); self.assertIn("nyx connect app example", lines); self.assertIn("nyx connect watcher <https address>", lines)
        self.assertIn("not listed: hearth, claude, grok, gemini, openai", lines); self.assertIn("plain              model · local · listed", lines)
        said, calls = [], []
        def check(where, table): calls.append(table["connector"]); return "the-account"
        with unittest.mock.patch.object(connectors, "check", check):
            self.assertEqual(connect.application(self.home, "example", said.append, secret=lambda question: ""), 0)   # nothing typed: the key is left out, and said so
            self.assertEqual(self.kept, {}); self.assertIn("key post_key: not kept", said[0])
            said.clear(); self.assertEqual(connect.application(self.home, "example", said.append, secret=lambda question: "tok"), 0)
        self.assertEqual(self.kept, {("example", "post_key"): "tok"}); self.assertNotIn("tok", "".join(said).replace("token", ""))
        self.assertIn("  output social: signs in as the-account", said); self.assertIn("  output outbox: on this computer", said); self.assertIn("  jobs: notes, post → plain", said)
        self.assertNotIn("NOT CONNECTED: 1 key", "\n".join(connect.state_of(self.home)))
        (self.app / ".nyx/app.toml").write_text(settings.replace("[secrets]", '[secrets]\napp_key = "the private key of the App"').replace("[outputs.social]", '[code_host]\nconnector = "github"\nsecret = "app_key"\napp = 7\n[outputs.social]')); self.commit("an App")
        asked = []
        with unittest.mock.patch.object(connectors, "check", check), unittest.mock.patch.object(connect.codehost, "token_of", lambda home, config: ""):
            said.clear(); connect.application(self.home, "example", said.append, secret=lambda question: asked.append(question) or "one line")
        self.assertEqual(asked, []); self.assertNotIn(("example", "app_key"), self.kept)                       # a key of many lines is never taken from a prompt, which takes one
        self.assertIn("  key app_key: not kept. It is the App's private key, kept from its file: nyx key set example app_key < the key's file", said)
        (self.app / ".nyx/app.toml").write_text(settings); self.commit("no App")
        def down(where, table): raise connectors.NotReady("the key 'post_key' is not on this computer")
        with unittest.mock.patch.object(connectors, "check", down):
            said.clear(); self.assertEqual(connect.application(self.home, "example", said.append), 1); self.assertIn("  output social: not connected: the key 'post_key' is not on this computer", said)
        with unittest.mock.patch.object(connectors, "check", lambda where, table: None):   # a connector that can't say: unknown, never "connected"
            said.clear(); self.assertEqual(connect.application(self.home, "example", said.append), 0); self.assertIn("not tried", next(line for line in said if "social" in line))
        with self.assertRaises(connect.Refused): connect.application(self.home, "another", said.append)

    def test_an_engine_is_really_asked_for_the_trial(self):
        asked = []
        class Model:
            def __init__(self, answer): self.answer = answer
            def once(self, system, turns): asked.append(system); return self.answer
        with unittest.mock.patch.object(engines, "model", lambda setting, key=None: Model('{"ok": true}')):
            self.assertEqual(connect.tried(self.home, {"kind": "model", "url": "u", "model": "m"}), ""); self.assertEqual(len(asked), 1)
        with unittest.mock.patch.object(engines, "model", lambda setting, key=None: Model("certainly!")):
            self.assertIn("not with the JSON object", connect.tried(self.home, {"kind": "model", "url": "u", "model": "m"}))
        does = {"kind": "coding", "runs": "local", "command": ["sh", "-c", "echo ok > ok.txt"]}
        self.assertEqual(connect.tried(self.home, does), ""); self.assertEqual(list(self.home.data.glob("trial.*")), [])   # its folder is gone afterwards
        self.assertIn("left no change", connect.tried(self.home, {**does, "command": ["true"]}))
        self.assertIn("ended with 3: not signed in", connect.tried(self.home, {**does, "command": ["sh", "-c", "echo not signed in >&2; exit 3"]}))


class Command(Fixture):
    def test_the_command_says_what_was_refused_and_that_nothing_changed(self):
        import contextlib
        said = io.StringIO()
        with contextlib.redirect_stdout(said), unittest.mock.patch.object(sys, "stdin", io.StringIO("")):
            self.assertEqual(nyx.operate(self.home, "connect", ["engine", "other"]), 4); self.assertEqual(nyx.operate(self.home, "connect", ["engine", "grok"]), 4)
            self.assertEqual(nyx.operate(self.home, "connect", []), 0); self.assertEqual(nyx.operate(self.home, "connect", ["what"]), 2)
        self.assertEqual(said.getvalue().count("Nothing was changed."), 2); self.assertIn("nyx connect engine <name>", said.getvalue())


if __name__ == "__main__":
    unittest.main()
