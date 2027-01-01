# SPDX-License-Identifier: AGPL-3.0-only
"""What one page shows is read once for it: the programs it starts are few, and as many however much is on record. What a
page read and kept is for showing alone: a merge shows on the next page, and a yes is judged by what is there now."""
import hashlib, http.client, os, pathlib, re, sqlite3, subprocess, sys, threading, unittest, unittest.mock, urllib.parse
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import drawing, engines, keys, ledger, nyx, run, seal, service, state, ui
from test_one_application import Two

JOBS = '''[jobs.plan]
enabled = true
purpose = "plan what the owner asks"
reads = ["owner"]
makes = ["item"]
mode = "draft"
schedule = "on_new"
[jobs.fix]
enabled = true
purpose = "build what is planned"
reads = ["plan"]
makes = ["pull-request"]
mode = "draft"
schedule = "on_new"
'''
KEYED = '''[secrets]
host = "the token of the code host"
toot = "the token of one account"
sky = "the token of another"
[code_host]
connector = "github"
secret = "host"
[outputs.toot]
connector = "mastodon"
location = "https://social.example/@me"
max_a_day = 2
secret = "toot"
[outputs.sky]
connector = "bluesky"
location = "https://sky.example/@me.sky.example"
max_a_day = 2
secret = "sky"
'''
MOST = 12   # programs one page starts, with two applications that name no keys: the key store's come on top
APPS = ("example", "another")
VIEWS = ("", "needs", "work", "done", "applications", "pipeline", "system", "agents", "changes", "connections")


class Kept(Two):
    def setUp(self):
        Two.setUp(self)
        for folder in (self.app, self.other):
            path = folder / ".nyx/app.toml"; path.write_text(path.read_text() + JOBS)
            for job in ("plan", "fix"): (folder / f".nyx/jobs/{job}.md").write_text("do it\n"); (folder / f".nyx/cases/{job}.toml").write_text("")
            self.merge(folder)
        self.made = {name: 0 for name in APPS}
        for name in APPS: self.add(name, 1)
    def told(self, folder, *args, **more): return subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, **more).stdout.decode().strip()
    def merge(self, folder):
        self.told(folder, "add", "-A"); self.told(folder, "commit", "-qm", "merged"); self.told(folder, "update-ref", "refs/remotes/origin/main", "HEAD")
    def record(self, do):
        st = self.home.state()
        try: return do(st)
        finally: st.db.close()
    def add(self, name, count):
        """So many askings more of one application, each with its log and what was made of it: a plan that waits, a post that waits and a pull request that is held."""
        folder, first = {"example": self.app, "another": self.other}[name], self.made[name]; self.made[name] += count
        new = range(first, first + count)
        self.told(folder, "fast-import", "--quiet", input="".join(f"commit refs/heads/nyx/fix-{n}\ncommitter t <t@example.com> {1700000000 + n} +0000\ndata 1\nx\nfrom refs/heads/main^0\nM 100644 inline change-{n}.txt\ndata 2\nx\n\n" for n in new).encode())
        heads = dict(line.split() for line in self.told(folder, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads/nyx/").splitlines())
        (self.home.data / "logs" / name).mkdir(parents=True, exist_ok=True)
        def kept(st):
            for n in new:
                asking, input = f"{name}{n}", f"owner/{name}{n}"
                st.ask(asking, name, "plan", f"asked {n}", "the-owner"); st.saw(name, "plan", [input])
                for id, job, kind, content, status in ((f"{name}-plan-{n}", "plan", "item", {"title": f"plan {n}", "spec": "do it"}, run.WAITING), (f"{name}-post-{n}", "post", "outbox", {"text": f"post {n}"}, run.WAITING),
                                                       (f"{name}-pull-{n}", "fix", "pull-request", {"title": f"change {n}", "branch": f"nyx/fix-{n}", "commit": heads[f"nyx/fix-{n}"], "for": f"{name}-plan-{n}"}, run.HELD)):
                    st.add_item(id, name, job, kind, content, ()); st.set_item(id, status, "kept by the test")
                st.note(state.action_id(name, "plan", "run", [input]), f"made/{name}-plan-{n}", 1)
                (self.home.data / "logs" / name / f"plan-{hashlib.sha256(input.encode()).hexdigest()[:10]}.log").write_text("what it said\n")
        self.record(kept)
    def views(self):
        """Every view, with one application chosen and with none, an item of each kind in full, an asking and a box: {what it is: how `ui.page` is asked for it}."""
        found = {f"{view or 'own page'} of {name}": {"view": view, "only": name} for name in APPS for view in VIEWS} | {view or "the list": {"view": view} for view in VIEWS}
        found |= {f"item {kind}": {"chosen": f"example-{kind}-0"} for kind in ("plan", "post", "pull")}
        return found | {"an asking": {"view": "work", "ask": "example0"}, "a box": {"box": ("example", "job/fix"), "only": "example"}}
    def drawn(self, **how):
        """One page as a page just started draws it: (its text, the programs it started)."""
        started, real = [], subprocess.Popen
        class Counted(real):
            def __init__(self, words, *given, **named): started.append(list(words)); real.__init__(self, words, *given, **named)
        drawing.SETTINGS.clear()
        with unittest.mock.patch.object(subprocess, "Popen", Counted): return ui.page(self.home, "t", **how), started


class Once(Kept):
    def test_the_programs_of_a_page_are_few_and_do_not_grow_with_what_is_on_record(self):
        before = {}
        for what, how in self.views().items():
            with unittest.mock.patch.object(nyx, "read_host", wraps=nyx.read_host) as settings, unittest.mock.patch.object(ledger, "verify", wraps=ledger.verify) as verified: before[what] = self.drawn(**how)[1]
            self.assertEqual([sum(call.args[0] == path for call in asked.call_args_list) for asked, path in ((settings, self.home.config / "host.toml"), (verified, self.home.ledger))], [1, 1], what)   # the ledger is still verified for each page
            self.assertLessEqual(len(before[what]), MOST, (what, before[what]))
        for name in APPS: self.add(name, 8)
        for n in range(300): run.record(self.home, app="example", job="notes", stage="decide", result="done")
        for what, how in self.views().items():
            body, started = self.drawn(**how)
            self.assertEqual(len(started), len(before[what]), (what, started))
        self.assertIn("asked 8", ui.page(self.home, "t", view="work", only="example")); self.assertIn("example-pull-8", ui.page(self.home, "t", view="pipeline", only="example"))
    def test_each_asking_is_told_with_the_applications_read_once_for_any_interface(self):
        self.add("example", 5)
        with unittest.mock.patch.object(run, "applications", wraps=run.applications) as read: found = service.asks(self.home)
        self.assertEqual(len(found), 7); self.assertTrue(all(one["log"] for one in found)); self.assertEqual(read.call_count, 1)


class Keyed(Kept):
    """Both applications name a key for their code host and one for each of two networks, and something waits for each."""
    def setUp(self):
        Kept.setUp(self)
        for name, folder in zip(APPS, (self.app, self.other)):
            path = folder / ".nyx/app.toml"; path.write_text(path.read_text().replace('makes = ["outbox"]', 'makes = ["outbox", "toot", "sky"]') + KEYED); self.merge(folder)
            for key in ("host", "toot", "sky"): kept = keys.place(self.home, name, key); kept.parent.mkdir(parents=True, exist_ok=True); kept.write_text("kept")
            self.posts(name, 0, 1)
        path = self.home.config / "host.toml"; path.write_text(path.read_text() + "".join(f'[applications.{name}]\nproposals = "open"\n' for name in APPS))
        store = self.root / "bin/systemd-creds"; store.parent.mkdir(); store.write_text("#!/bin/sh\necho a value\n"); store.chmod(0o755)   # in the key store's place
        for patch in (unittest.mock.patch.object(keys, "MAC", False), unittest.mock.patch.object(seal, "available", lambda: True), unittest.mock.patch.dict(os.environ, {"PATH": f"{store.parent}{os.pathsep}{os.environ['PATH']}"})):
            patch.start(); self.addCleanup(patch.stop)
    def posts(self, name, first, count):
        self.record(lambda st: [(st.add_item(f"{name}-{kind}-{n}", name, "post", kind, {"text": f"{kind} {n}"}, ()), st.set_item(f"{name}-{kind}-{n}", run.WAITING, "")) for kind in ("toot", "sky") for n in range(first, first + count)])
    def split(self, **how):
        """(the keys one page asks the key store for, how many other programs it starts)"""
        started = self.drawn(**how)[1]; asked = [words for words in started if words[0] == "systemd-creds"]
        return sorted(word.removeprefix("--name=") for words in asked for word in words if word.startswith("--name=")), len(started) - len(asked)
    def test_each_key_is_asked_for_once_for_a_page_however_much_waits_for_it(self):
        each, before = sorted(f"{name}.{key}" for name in APPS for key in ("host", "toot", "sky")), {}
        for what, how in self.views().items():
            asked, before[what] = self.split(**how); self.assertEqual(asked, each, what)
            self.assertLessEqual(before[what], 4 * len(APPS) + 2, what)
        for name in APPS: self.add(name, 8); self.posts(name, 1, 8)
        for what, how in self.views().items(): self.assertEqual(self.split(**how), (each, before[what]), what)


class Now(Kept):
    def setUp(self):
        Kept.setUp(self)
        server = self.server = ui.server(self.home, 0); self.port = server.server_address[1]
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
    def ask(self, method, path, form=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, urllib.parse.urlencode(form) if form else None, {"Cookie": f"nyx-{self.port}={self.server.door}", "Host": f"127.0.0.1:{self.port}", "Content-Type": "application/x-www-form-urlencoded"})
        answer = conn.getresponse(); body = answer.read().decode(); conn.close()
        return body, urllib.parse.unquote_plus(answer.getheader("Location") or "")
    def change(self, old, new):
        path = self.app / ".nyx/app.toml"; text = path.read_text(); self.assertIn(old, text); path.write_text(text.replace(old, new)); self.merge(self.app)
    def yes(self):
        """A yes to one waiting post, given by the page that shows it: (what is done between the page and the yes) -> what came of it."""
        body = self.ask("GET", "/?item=example-post-0")[0]; found = re.search(r'action="/approve">(.*?)</form>', body)[1]
        form = dict(re.findall(r'name="(\w+)" value="([^"]*)"', found)); self.assertEqual(form["id"], "example-post-0")
        return lambda: self.ask("POST", "/approve", form)[1]

    def test_a_merge_shows_on_the_very_next_page(self):
        for _ in range(2): self.assertIn("build what is planned", self.ask("GET", "/?view=agents&only=example")[0])
        self.change("build what is planned", "build it better")
        body = self.ask("GET", "/?view=agents&only=example")[0]; self.assertIn("build it better", body); self.assertNotIn("build what is planned", body)
        (self.app / ".nyx/app.toml").write_text("not settings"); self.merge(self.app)
        self.assertTrue("app.toml can&#x27;t be read" in self.ask("GET", "/?view=system")[0])
    def test_what_is_only_in_the_folder_or_on_a_branch_does_not_show(self):
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text().replace("build what is planned", "not merged yet"))
        self.assertNotIn("not merged yet", self.ask("GET", "/?view=agents&only=example")[0])
    def test_a_yes_from_the_page_is_judged_by_the_main_branch_as_it_is_now(self):
        yes = self.yes(); self.change('people = ["the-owner"]', 'people = ["somebody-else"]')
        said = yes(); self.assertIn("refused", said); self.assertIn("is not among the people example names", said)
        self.assertEqual((service.item(self.home, "example-post-0")["status"], self.sent()), ("waiting", []))
    def test_a_yes_from_the_page_is_held_to_a_stop_put_on_since(self):
        yes = self.yes(); self.home.stop_file.touch(); said = yes()
        self.assertIn("held: stopped", said); self.assertEqual(self.sent(), [])
    def test_a_yes_from_the_page_is_judged_by_host_toml_as_it_is_now(self):
        yes = self.yes(); path = self.home.config / "host.toml"; path.write_text(path.read_text().replace("the-owner", "a-stranger"))
        self.assertIn("'a-stranger' is not among the people", yes()); self.assertEqual(self.sent(), [])
    def test_a_yes_that_nothing_stands_against_is_carried_out(self):
        self.assertIn("done", self.yes()()); self.assertEqual(len(self.sent()), 1)


class ForShowingAlone(Kept):
    def test_a_change_made_to_settings_a_page_was_handed_does_not_reach_the_next_page(self):
        for _ in range(2):   # as they were read, and as they were kept
            with drawing.of(self.home) as once:
                mine = run.applications(once)["example"]
                self.assertEqual((mine.config, mine.files, mine.problems, mine.ref), tuple(getattr(run.applications(self.home)["example"], name) for name in ("config", "files", "problems", "ref")))
                mine.config["authority"]["people"].append("a-stranger"); mine.config["jobs"].clear(); mine.files.clear(); mine.problems.append("made up"); once.host()["owner"] = "a-stranger"
        body = ui.page(self.home, "t", view="agents", only="example"); self.assertIn("build what is planned", body); self.assertNotIn("a-stranger", body)
        with drawing.of(self.home) as once: self.assertEqual(once.host()["owner"], "the-owner")
    def test_what_a_page_read_decides_nothing_and_changes_nothing(self):
        before, item = self.home.ledger.read_bytes(), service.item(self.home, "example-post-0")
        with drawing.of(self.home) as once:
            application = run.applications(once)["example"]
            for do in (lambda: service.approve(once, item["id"], item["fingerprint"], "the-owner"), lambda: service.reject(once, item["id"], "the-owner"), lambda: service.ask(once, "example", "plan", "x", "the-owner"),
                       lambda: run.carry(once, once.state(), application, item), lambda: run.cycle(once, {}), lambda: run.record(once, stage="act")):
                with self.assertRaisesRegex(ValueError, "decides nothing"): do()
            with self.assertRaises(sqlite3.OperationalError): once.state().set_item(item["id"], run.DONE, "")
        self.assertEqual(self.home.ledger.read_bytes(), before); self.assertEqual(service.item(self.home, item["id"]), item)
    def test_only_the_newest_commits_of_each_application_are_kept(self):
        for n in range(drawing.LATEST + 2):
            (self.app / ".nyx/notes.md").write_text(f"note {n}"); self.merge(self.app)
            with drawing.of(self.home) as once: self.assertEqual(run.applications(once)["example"].files["notes.md"], f"note {n}".encode())
        kept = drawing.SETTINGS[str(self.app)]; self.assertEqual(len(kept), drawing.LATEST); self.assertEqual(list(kept)[-1], self.told(self.app, "rev-parse", "HEAD"))
    def test_a_folder_is_read_as_everyone_else_reads_it(self):
        top = self.app / ".nyx"; (top / "deep/er").mkdir(parents=True)
        for name, data in (("deep/er/empty", b""), ("deep/a b.txt", b"two\nlines"), ("raw", b"\x00\n\xff\n\n"), ("é", b"x"), ("line\nbreak", b"y")): (top / name).write_bytes(data)
        os.symlink("raw", top / "link"); self.merge(self.app)
        with drawing.of(self.home) as once: mine = run.applications(once)["example"].files
        self.assertEqual(mine, nyx.read_main(self.app)); self.assertEqual(list(mine), list(nyx.read_main(self.app))); self.assertEqual(mine["line\nbreak"], b"y")
    def test_a_page_leaves_what_is_kept_from_every_room_as_it_is(self):
        for name in ("one", "two"): (self.root / name).mkdir()
        path, text = self.home.config / "host.toml", (self.home.config / "host.toml").read_text(); kept = list(seal.KEPT_OUT); self.addCleanup(seal.keep_out, kept)
        with drawing.of(self.home) as drawn:
            path.write_text(f'hidden = "{self.root / "one"}"\n' + text); self.assertIn("hidden", drawn.host())
            path.write_text(f'hidden = "{self.root / "two"}"\n' + text); self.home.host(); now = list(seal.KEPT_OUT); self.assertIn(str(self.root / "two"), now)
            drawn.host(); engines.available(drawn.host(), drawn); self.assertEqual(seal.KEPT_OUT, now)
        ui.page(self.home, "t", view="system"); self.assertEqual(seal.KEPT_OUT, now)
    def test_a_listed_folder_inside_a_repository_is_not_shown_with_the_settings_of_that_repository(self):
        inner = self.app / "inner"; inner.mkdir(); (inner / "a.txt").write_text("x\n"); self.merge(self.app)
        with drawing.of(self.home) as drawn:
            _, files, config, _ = drawing.read(drawn, inner); self.assertEqual((files, config), ({}, nyx.load({})[0]))
        self.assertEqual(nyx.read_main(inner, "origin/main"), {})
    def test_a_repository_without_files_of_its_own_is_read_as_everyone_else_reads_it(self):
        bare = self.root / "bare"; subprocess.run(["git", "clone", "-q", "--bare", str(self.app), str(bare)], check=True)
        with drawing.of(self.home) as drawn: ref, files, config, wrong = drawing.read(drawn, bare)
        self.assertEqual(files, nyx.read_main(bare, ref)); self.assertIn("app.toml", files); self.assertEqual(wrong, [])
    def test_a_folder_however_deep_is_read_and_closes_no_page(self):
        blob, held = "a" * 40, {"a" * 40: ("a" * 40, "blob", b"x")}; under = blob
        for n in range(3000): name = f"{n:040x}"; held[name] = (name, "tree", (b"100644 f\0" if under == blob else b"40000 d\0") + bytes.fromhex(under)); under = name
        found = drawing.folder(held.get, held[under]); self.assertEqual(found, {"d/" * 2999 + "f": b"x"})
    def test_one_that_cant_be_read_is_told_as_everyone_else_tells_it(self):
        (self.home.config / "apps").write_text(f"{self.app}\n{self.root / 'nothing'}\n{self.other}\n{self.other}\n")
        told = lambda home: {name: (one.path, one.ref, one.config, one.problems, one.files) for name, one in run.applications(home).items()}
        with drawing.of(self.home) as once: self.assertEqual(told(once), told(self.home))
    def test_what_git_says_of_all_the_open_changes_at_once_is_what_it_says_of_each(self):
        git = lambda *args: self.told(self.app, *args)
        def branch(name, files, start="main"):
            git("checkout", "-q", "-b", f"nyx/{name}", start)
            for path, text in files.items(): (self.app / path).write_text(text)
            git("add", "-A"); git("commit", "-qm", name, "--allow-empty"); git("checkout", "-q", "main")
        (self.app / "shared.txt").write_text("one\n"); (self.app / "old.txt").write_text("a file that is moved\n" * 9); self.merge(self.app)
        branch("as-it-is", {"a.txt": "a"}); branch("squashed", {"s.txt": "s"}); branch("conflict", {"shared.txt": "theirs\n"}); branch("gone", {"g.txt": "g"})
        branch("open", {"line\nbreak": "x", ":colon": "x", "é.txt": "x", "0" * 40: "x"}); branch("empty", {})
        git("checkout", "-q", "nyx/open"); git("mv", "old.txt", "new.txt"); git("commit", "-qm", "moved"); git("checkout", "-q", "main")
        git("merge", "-q", "--no-ff", "--no-edit", "nyx/as-it-is"); (self.app / "s.txt").write_text("s"); (self.app / "shared.txt").write_text("ours\n"); self.merge(self.app)
        git("update-ref", "refs/heads/nyx/alone", git("commit-tree", "HEAD^{tree}", "-m", "no history"))
        one, two = (git("commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", name) for name in ("one", "two"))   # merged both ways round: two places where they part
        git("update-ref", "refs/heads/nyx/crossed", git("commit-tree", "HEAD^{tree}", "-p", one, "-p", two, "-m", "crossed")); git("update-ref", "refs/remotes/origin/main", git("commit-tree", "HEAD^{tree}", "-p", two, "-p", one, "-m", "main"))
        git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        names = ("as-it-is", "squashed", "conflict", "gone", "open", "empty", "alone", "crossed")
        commits = {name: git("rev-parse", f"nyx/{name}") for name in names} | {"never": "0" * 39 + "1"}; git("branch", "-D", "nyx/gone")
        self.record(lambda st: [(st.add_item(f"git-{name}", "example", "fix", "pull-request", {"title": name, "branch": f"nyx/{name}", "commit": commit}, ()), st.set_item(f"git-{name}", run.HELD, "")) for name, commit in commits.items()])
        plain = run.applications(self.home)["example"]; self.assertEqual(plain.ref, "origin/HEAD")
        with drawing.of(self.home) as once:
            mine, seen = run.applications(once)["example"], {}
            for name, commit in commits.items():
                seen[name] = run.merged(plain, commit); self.assertIs(once.merged(mine, commit), seen[name], name); self.assertIs(run.merged(mine, commit, once), seen[name], name)
                paths = run.changing(self.home, plain, f"nyx/{name}"); self.assertEqual(run.changing(once, mine, f"nyx/{name}"), paths, name)
                self.assertEqual(once.paths(mine, f"nyx/{name}"), () if name == "crossed" else (paths,), name)
            self.assertEqual((once.main_name(mine), run.main_name(self.home, plain)), ("main", "main"))
        self.assertEqual([name for name in seen if seen[name]], ["as-it-is", "squashed", "empty", "crossed"]); self.assertEqual([seen["conflict"], seen["open"], seen["alone"], seen["never"]], [False] * 4)


class Heard(Kept):
    def test_a_link_that_is_pressed_shows_it_by_style_alone(self):
        links = set()
        for how in self.views().values():   # whatever link a header holds, the one to the chief among them
            body = ui.page(self.home, "t", **how); header = re.sub(r"<details.*?</details>", "", re.search(r"<header>.*?</header>", body, re.S)[0], flags=re.S) + "".join(re.findall(r'<div class="foot">.*?</div>', body, re.S))
            for link in re.findall(r"<a\b[^>]*>", header): links.add("header a." + re.search(r'class="([\w-]+)', link)[1])
        self.assertEqual(links, {"header a.tab"})
        for link in (*links, ".strip a"): self.assertRegex(ui.STYLE, re.escape(link + ":focus") + r"[^{}]*\{ background: ")
        for link in ("a.tab", ".strip a"): self.assertRegex(ui.STYLE, re.escape(link + ":active") + r"[^{}]*\{ box-shadow: inset ")
        self.assertIn(":focus-visible { outline: 2px solid", ui.STYLE); self.assertNotIn("<script", ui.STYLE)


if __name__ == "__main__":
    unittest.main()
