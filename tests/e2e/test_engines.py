# SPDX-License-Identifier: AGPL-3.0-only
"""Every engine `nyx connect engine` offers beside grok and claude-code, which test_connect.py and test_journeys.py run, and a
model on this computer, end to end: connected, asked for a change, overloaded, chosen among others, held to its cap, and planning."""
import http.server, json, pathlib, re, sys, threading, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

MODELS = ("claude", "gemini", "openai")
AGENTS = {"grok-build": "grok", "claude-code-strong": "claude", "grok-build-strong": "grok"}   # each with its program
STRONG = (*MODELS, "claude-code-strong", "grok-build-strong")
HERE = "here"   # the model on this computer
SAID = {"overloaded": "API Error: 529 Overloaded", "limit": "You have hit your limit, it resets at 3pm"}   # an agent's last words, before it ends with an error
CHANGE = {"write": [{"path": "price.txt", "content": "12\n"}], "summary": "The price is 12 now."}
PROGRAM = r'''#!/usr/bin/env python3
"""A stand-in for a coding agent with its own sign-in, called claude or grok: let edit, it changes the folder it was started
in; asked a question, it answers with JSON. It plans from the files of that folder, and claude only where it is let read them."""
import json, pathlib, re, sys
name = pathlib.Path(sys.argv[0]).name; own = pathlib.Path.home() / f".{name}"
if not (own / "signed-in").is_file(): sys.exit("Not logged in. Please run /login")
with (own / "asked").open("a") as asked: asked.write("once\n")
trouble = json.loads((own / "trouble").read_text()) if (own / "trouble").is_file() else []
if trouble: (own / "trouble").write_text(json.dumps(trouble[1:])); sys.exit(trouble[0])
task = sys.argv[sys.argv.index("-p") + 1]
if "--permission-mode" in sys.argv:
    if "ok.txt" in task: pathlib.Path("ok.txt").write_text("ok\n")
    else: pathlib.Path("price.txt").write_text("12\n")
    print("done")
elif '{"write"' in task: print(json.dumps(CHANGE))
elif '{"proposals"' in task:
    price = pathlib.Path("price.txt").read_text().strip() if name != "claude" or "--allowedTools" in sys.argv else "unknown"
    print(json.dumps({"proposals": [{"kind": "item", "content": {"title": f"Raise the price from {price} to 12 for {re.search('new price for ([a-z-]+)', task)[1]}."}}]}))
else: print('{"ok": true}')
'''.replace("CHANGE", repr(CHANGE))
PLANNER = '''[jobs.planner]
enabled = true
purpose = "plan what the owner asks"
reads = ["owner", "files"]
makes = ["item"]
strong = true
mode = "draft"
schedule = "on_new"
'''


def says(words):
    """What each model answers: a change, a plan made from the price it asked to be shown, or the trial's one word."""
    if '{"write"' in words: return CHANGE
    if '{"proposals"' not in words: return {"ok": True}
    price = re.search(r"\n1: (\d+)", words)
    if not price: return {"read": [{"path": "price.txt", "from": 1}]}
    return {"proposals": [{"kind": "item", "content": {"title": f"Raise the price from {price[1]} to 12 for {re.search('new price for ([a-z-]+)', words)[1]}."}}]}


class Here:
    """A model served on this computer, asked by the chat completions request over plain HTTP and with no key."""
    refusals = {"overloaded": (503,), "limit": (429,)}
    def __init__(self, test):
        self.asked, self.trouble, stand = [], [], self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *said): pass
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); stand.asked.append((self.command, self.path, body))
                code = stand.refusals[stand.trouble.pop(0)][0] if stand.trouble else 200 if self.path == "/v1/chat/completions" and body["model"] == "here-e2e" else 404
                said = {"choices": [{"message": {"role": "assistant", "content": json.dumps(says("\n".join(one["content"] for one in body["messages"])))}}]} if code == 200 else {"error": {"message": "busy"}}
                self.send_response(code); self.end_headers(); self.wfile.write(json.dumps(said).encode())
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler); threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        test.addCleanup(server.server_close); test.addCleanup(server.shutdown)
        self.table = f'\n[engines.{HERE}]\nkind = "model"\nruns = "local"\nurl = "http://localhost:{server.server_address[1]}"\nmodel = "here-e2e"\n'


class Engines(world.World):
    def setUp(self):
        super().setUp(); self.here = Here(self)
        for name in MODELS: getattr(self, name).says = says
        for name in ("claude", "grok"):
            there = self.home / ".local/bin" / name; there.write_text(PROGRAM); there.chmod(0o755); (self.home / f".{name}").mkdir(); (self.home / f".{name}/signed-in").touch()
        (self.home / ".local/share/claude").mkdir(parents=True); (self.home / ".claude.json").write_text("{}")
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text().replace('reads = ["owner"]', 'reads = ["owner", "planner"]') + PLANNER)
        (self.app / ".nyx/jobs/planner.md").write_text("Plan what is asked.\n"); (self.app / ".nyx/cases/planner.toml").write_text('[[case]]\ninput = "A new price."\nmakes = 1\n'); self.merge(); self.begin()
        self.host = self.config / "host.toml"; self.bare = self.host.read_text() + '\n[applications.shop]\ntests = "open"\nproposals = "open"\nreview_rule = "waived"\nplans = "ask"\n'
    def connect(self, name, *more):
        """One engine more is connected as its owner does it: with a key and a model chosen from its list, by its own sign-in, or by a table written by hand."""
        if name == HERE: self.host.write_text(self.host.read_text() + self.here.table)
        typed = [getattr(self, name).key, *(["1"] if name != "claude" else [])] if name in MODELS else []   # claude's model is Nyx's to name
        return self.nyx("connect", "engine", name, *more, typed=typed)
    def only(self, *names):
        """These engines are listed, in this order, and no other."""
        self.host.write_text(self.bare)
        for name in names: self.connect(name)
    def stand(self, name): return self.here if name == HERE else getattr(self, name)
    def own(self, name): return self.home / f".{AGENTS[name]}"
    def times(self, name):
        """How often this engine itself was asked something."""
        if name in AGENTS: return len((self.own(name) / "asked").read_text().split())
        return sum(method == "POST" for method, *_ in self.stand(name).asked)
    def refuses(self, name, *kinds):
        """What this engine's next askings end with; returns the words Nyx says each by."""
        if name in AGENTS: (self.own(name) / "trouble").write_text(json.dumps([SAID[one] for one in kinds])); return [SAID[one] for one in kinds]
        self.stand(name).trouble = list(kinds); return [f"the model answered {self.stand(name).refusals[one][0]}" for one in kinds]
    def did(self, job):
        """The engine the record names for the last run of a job."""
        return [line["engine"] for line in json.loads(self.nyx("log", "shop", "--json")) if line.get("job") == job and line.get("engine")][-1]
    def cost(self, name):
        """What the report says of an engine's month, or "" where it names none."""
        return next((line for line in self.nyx("report").splitlines() if re.search(rf"\b{name}: asked", line)), "")
    def proposed(self):
        """The one change that waits, looked at in its branch; its owner then merges it, so the next one has its place, and sets the price back."""
        (one,) = self.items("pull-request"); self.assertEqual(self.git("show", f"{one['content']['branch']}:price.txt"), "12"); self.assertEqual(self.git("show", "origin/main:price.txt"), "10")
        self.merge(one["content"]["branch"]); (self.app / "price.txt").write_text("10\n"); self.merge(); return one
    def branches(self): return set(self.git("branch", "--list", "nyx/*", "--format=%(refname:short)").split())

    def test_each_is_connected_with_its_own_key_or_sign_in_and_with_no_other(self):
        for name in (*MODELS, *AGENTS, HERE):
            with self.subTest(engine=name):
                self.host.write_text(self.bare)
                if name in MODELS:
                    stand = self.stand(name); said = self.nyx("connect", "engine", name, stand.model, typed=["a-wrong-key"], code=4); self.assertIn("did not do it", said); self.assertIn("its key was not taken", said); self.nowhere("a-wrong-key")
                elif name in AGENTS:
                    (self.own(name) / "signed-in").unlink(); said = self.nyx("connect", "engine", name, code=4); self.assertIn("Not logged in", said); (self.own(name) / "signed-in").touch()
                if name != HERE: self.assertNotIn(name, self.settings().get("engines", {}))
                said = self.connect(name); self.assertIn(f"{name} did it", said); self.assertIn(name, self.settings()["engines"])
                if name in MODELS: self.assertEqual(self.settings()["engines"][name]["model"], stand.model); self.assertNotIn(stand.key, said); self.nowhere(stand.key)

    def test_a_model_that_takes_neither_parameter_is_connected_and_does_its_job_with_each_request_counted(self):
        self.openai.lacks = ("max_tokens", "temperature"); self.only("openai"); self.assertEqual(self.times("openai"), 3)
        self.nyx("ask", "shop", "builder", "Make the price 12, by openai."); self.proposed(); self.assertEqual(self.did("builder"), "openai")
        self.assertIn("asked 6 of 200 times", self.cost("openai")); self.nowhere(self.openai.key)   # each command is a process of its own, and learns it anew

    def test_a_job_makes_its_proposal_and_the_record_names_the_engine_and_the_tokens_it_told(self):
        for name in (*MODELS, *AGENTS, HERE):
            with self.subTest(engine=name):
                self.only(name)
                if name in MODELS: self.stand(name).counts = False
                self.nyx("ask", "shop", "builder", f"Make the price 12, by {name}."); self.proposed(); self.assertEqual(self.did("builder"), name)
                if name == HERE: self.assertEqual(self.cost(name), ""); continue   # an engine on this computer has no month to count
                said = self.cost(name); self.assertIn("asked 2 of 200 times" if name in MODELS else "asked 2 times this month, with no limit", said); self.assertIn("not known", said); self.assertNotIn("token", said)   # its trial and its task: nothing was told, and it is not called 0
                if name in MODELS:
                    self.stand(name).counts = True; self.nyx("ask", "shop", "builder", f"Make the price 12 again, by {name}."); self.proposed()
                    self.assertIn("120 tokens in and 30 out for 1 of them", self.cost(name))

    def test_one_that_is_overloaded_or_at_its_limit_makes_nothing_says_why_and_the_asking_is_done_later(self):
        for name in (*MODELS, *AGENTS, HERE):
            with self.subTest(engine=name):
                self.only(name); before, branches = self.times(name), self.branches(); words = self.refuses(name, *(("limit", "overloaded") if name == "gemini" else ("overloaded", "limit")))
                if name in MODELS: words = words[1:]   # a busy model outside is asked once more, in the same run
                said = self.nyx("ask", "shop", "builder", f"Make the price 12, by {name}."); self.assertIn("skipped: ", said); self.assertIn(words[0], said); self.assertEqual(self.items("pull-request"), [])
                for word in words[1:]: self.assertIn(word, self.nyx("run", "--once"))
                self.assertEqual((self.times(name) - before, self.items("pull-request"), self.branches() - branches), (2, [], set())); self.assertIn(words[-1], self.nyx("log", "shop"))
                self.nyx("run", "--once"); self.assertEqual(self.times(name) - before, 3); self.proposed()

    def test_of_two_a_job_goes_to_the_one_its_settings_name_and_else_as_the_owner_lists_them(self):
        settings = self.app / ".nyx/app.toml"; plain = settings.read_text()
        for first, second in (("gemini", "openai"), ("claude", "claude-code-strong")):
            self.only(first, second)
            for named, chosen in (((), first), ((second,), second), ((first,), first)):
                with self.subTest(listed=(first, second), named=named):
                    if named: settings.write_text(plain + f"[engines]\ncoding = {json.dumps(named)}\n"); self.merge()
                    before = {name: self.times(name) for name in (first, second)}; self.nyx("ask", "shop", "builder", f"Make the price 12, by {chosen}, {'as named' if named else 'as listed'}."); self.proposed()
                    self.assertEqual(self.did("builder"), chosen); self.assertEqual({name: self.times(name) - before[name] for name in before}, {name: int(name == chosen) for name in before})
            settings.write_text(plain); self.merge()
        with self.subTest("the owner's strong engine plans, and the other does the rest"):
            self.only("claude", HERE); self.nyx("ask", "shop", "planner", "Plan a new price for shop."); self.nyx("ask", "shop", "builder", "Make the price 12, spelled out."); self.assertEqual((self.did("planner"), self.did("builder")), ("claude", HERE))

    def test_one_whose_monthly_cap_is_reached_is_not_asked(self):
        self.host.write_text(self.bare); outside = (*MODELS, *AGENTS)
        for name in outside: self.connect(name, "--cap", "1")   # its trial is the one asking
        before = {name: self.times(name) for name in outside}; said = self.nyx("ask", "shop", "builder", "Make the price 12."); self.assertIn("1 of 1 spent this month", said); self.assertEqual(self.items("pull-request"), [])
        self.assertIn("1 of 1 spent this month", self.nyx("ask", "shop", "planner", "Plan a new price for shop."))
        self.connect(HERE); self.nyx("run", "--once"); self.proposed(); self.assertEqual(self.did("builder"), HERE)   # another that is listed does what waited
        for name in outside:
            with self.subTest(engine=name): self.assertEqual(self.times(name), before[name]); self.assertIn("asked 1 of 1 times", self.cost(name))

    def test_a_strong_one_plans_what_the_owner_asks_and_nothing_is_built_before_their_yes(self):
        for name in STRONG:
            with self.subTest(engine=name):
                self.only(name); branches = self.branches(); self.nyx("ask", "shop", "planner", f"Plan a new price for {name}."); self.assertEqual(self.did("planner"), name)
                (plan,) = self.items("item"); self.assertEqual(plan["content"]["title"], f"Raise the price from 10 to 12 for {name}.")   # 10 is in the main branch's file, which it read
                self.nyx("run", "--once"); self.assertEqual(self.branches() - branches, set()); self.assertEqual([one["id"] for one in self.items("item")], [plan["id"]])
                self.nyx("approve", plan["id"][:8], typed=["y"]); self.nyx("run", "--once"); self.assertEqual(self.items("item"), []); self.assertEqual(self.proposed()["content"]["for"], plan["id"])


if __name__ == "__main__":
    unittest.main()
