# SPDX-License-Identifier: AGPL-3.0-only
"""A whole computer for Nyx, for one test: a home folder of its own, an application with a remote, stand-ins for what
is outside, and `nyx` started as a person starts it, in a terminal, with keys typed when it asks. Nothing of Nyx is
replaced: the seal, the key store, the guard and the record are the real ones."""
import importlib, os, pathlib, pty, re, select, shutil, subprocess, sys, tempfile, time, tomllib, unittest
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT)]
import seal, stands

APP = '''name = "shop"
repo = "me/shop"
visibility = "private"
about = "a small shop"
[authority]
people = ["me"]
[code_host]
connector = "git"
[data]
code_may_leave = true
business_data_may_leave = true
[build]
prepare = []
blocked_hosts = []
[tests]
on_commit = ["sh test.sh"]
nightly = []
weekly = []
[monitor]
urls = []
[paths]
refused = []
to_authority = []
[jobs.builder]
enabled = true
purpose = "make the change a task spells out"
reads = ["owner"]
makes = ["pull-request"]
mode = "draft"
schedule = "on_new"
'''
AGENT = '''#!/usr/bin/env python3
"""A stand-in for a coding agent with its own sign-in: it does what the task's words ask, in the folder it was started in."""
import pathlib, sys
import json, re
if not (pathlib.Path.home() / ".claude/signed-in").is_file(): sys.exit("Not logged in. Please run /login")
task = sys.argv[sys.argv.index("-p") + 1]
if "whether the goal was reached" in task: sys.exit(print(json.dumps({"parts": [{"part": "the price is right", "answer": "holds" if pathlib.Path("price.txt").read_text() == "12\\n" else "fails", "why": "price.txt says " + pathlib.Path("price.txt").read_text().strip()}], "see": "Open price.txt.", "next": ""})))
elif "you are the application's chief" in task and "+99" in task: sys.exit(print(json.dumps({"answer": re.search(r"(\\d+): Reject", task)[1], "why": "The price is 99, and it is to be 12.", "wrong_if": "it is 12", "missing": ""})))
elif "you are the application's chief" in task: sys.exit(print(json.dumps({"answer": "1", "why": "It is what was asked.", "wrong_if": "it was not", "missing": ""})))
elif "ok.txt" in task: pathlib.Path("ok.txt").write_text("ok\\n")
elif '"ok": true' in task: sys.exit(print('{"ok": true}'))
elif "# planner" in task: sys.exit(print(json.dumps({"proposals": [{"kind": "item", "content": {"title": title, "why": "It is wanted.", "spec": "1. In price.txt write 12.", "done": ["the price is 12"], "test": "test_price.sh", "files": ["price.txt", "test_price.sh", *(["test.sh"] if "walking skeleton" in task else [])], "risks": "none seen"}} for title in ("Make the price 12", "Say the price aloud")]})))
elif "# critic" in task: sys.exit(print(json.dumps({"proposals": [{"kind": "report", "content": {"findings": [], "done": [{"number": 1, "answer": "holds", "why": "price.txt says 12"}]}}]})))
elif "BREAK IT" in task: pathlib.Path("price.txt").write_text("0\\n")
else:
    if "PICKY" in task and "turned down by the application's chief" not in task: pathlib.Path("price.txt").write_text("99\\n")
    else: pathlib.Path("price.txt").write_text("12\\n")
    if not pathlib.Path("test.sh").exists(): pathlib.Path("test.sh").write_text("test -s price.txt\\n")
    pathlib.Path("test_price.sh").write_text('test "$(cat price.txt)" -ge 10\\n')
print("done")
'''


def keeps():
    """Does this computer keep a key for this account? An older systemd does so for the system alone. Asked a few times: the
    store turns some away when many ask at once, as these tests do, and a test must not be skipped for that."""
    for wait in (0, 0.3, 0.7, 1.5, 3) if shutil.which("systemd-creds") else ():
        time.sleep(wait)
        if subprocess.run(["systemd-creds", "--user", "encrypt", "--name=e2e", "-", "-"], input=b"x", capture_output=True).returncode == 0: return True
    return False


@unittest.skipIf(sys.platform == "darwin", "the closed world is made for Linux's seal")
@unittest.skipUnless(shutil.which("openssl") and seal.starts(), "needs openssl and a seal that starts here")
@unittest.skipUnless(sys.platform == "darwin" or keeps(), "needs a key store for this account")
class World(unittest.TestCase):
    maxDiff = None
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="nyx-e2e."); self.addCleanup(temporary.cleanup)
        self.top = pathlib.Path(temporary.name).resolve(); self.home = self.top / "home"; self.config, self.data = self.home / ".config/nyx", self.home / ".local/state/nyx"
        (self.home / ".local/bin").mkdir(parents=True); (self.top / "tmp").mkdir()
        self.mastodon, self.bluesky, self.grok = stands.Mastodon(), stands.Bluesky(), stands.Grok(); all_ = [self.mastodon, self.bluesky, self.grok]
        for path in sorted(HERE.glob("stand_*.py")):   # one that came with its connector: its class Stand, known here by the file's name
            one = importlib.import_module(path.stem).Stand(); setattr(self, path.stem.removeprefix("stand_"), one); all_.append(one)
        pem, key, self.strays = self.top / "stand-ins.pem", self.top / "stand-ins.key", self.top / "strays"; self.strays.touch()
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out", str(pem), "-days", "2", "-subj", "/CN=stand-ins",
                        "-addext", "subjectAltName=" + ",".join(f"DNS:{one.host}" for one in all_)], check=True, capture_output=True)
        server = stands.serve(all_, pem, key); self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        ports = {one.host: one.listen(pem, key, self.addCleanup) if hasattr(one, "listen") else server.server_address[1] for one in all_}   # one that doesn't speak HTTP, such as a mail server, listens at a port of its own and tells which
        import json
        self.env = {"TMPDIR": str(self.top / "tmp"), "PATH": f"{self.home}/.local/bin:/usr/local/bin:/usr/bin:/bin", "HOME": str(self.home), "USER": os.environ.get("USER", "me"), "LANG": "C.UTF-8", "TERM": "dumb",
                    "PYTHONPATH": str(HERE / "closed"), "PYTHONDONTWRITEBYTECODE": "1", "SSL_CERT_FILE": str(pem), "NYX_E2E_STRAYS": str(self.strays), "NYX_E2E_TEST": f"{os.getpid()} {os.readlink('/proc/self/ns/pid')}",
                    "NYX_E2E_STANDS": json.dumps(ports),
                    "GIT_CONFIG_GLOBAL": str(self.home / ".gitconfig"), "GIT_CONFIG_NOSYSTEM": "1", "GIT_ALLOW_PROTOCOL": "file"}   # no desktop, no account's bus: nothing of the person's own is reached
        gh = self.home / ".local/bin/gh"; gh.write_text(f'#!/bin/sh\necho "gh $*" >> "{self.strays}"\nexit 1\n'); gh.chmod(0o755)   # git is let use folders alone, and the code host's program none
        (self.home / ".gitconfig").write_text("[user]\nname = me\nemail = me@example.com\n[init]\ndefaultBranch = main\n[commit]\ngpgsign = false\n")
        self.app, self.remote = self.home / "shop", self.top / "shop.git"; (self.app / ".nyx/jobs").mkdir(parents=True); (self.app / ".nyx/cases").mkdir()
        for path, text in {"price.txt": "10\n", "test.sh": 'test "$(cat price.txt)" -gt 0\n', ".nyx/app.toml": APP, ".nyx/jobs/builder.md": "Do what the task says.\n",
                           ".nyx/cases/builder.toml": '[[case]]\ninput = "Make the price 12."\nmakes = 1\n'}.items(): (self.app / path).write_text(text)
        self.git("init", "-q"); subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remote)], check=True, env=self.env)
        self.git("remote", "add", "origin", str(self.remote)); self.merge()
    def tearDown(self):
        self.assertEqual(self.strays.read_text(), "", "Nyx asked an address outside that no stand-in answers for")
    def git(self, *words):
        return subprocess.run(["git", "-C", str(self.app), *words], check=True, capture_output=True, text=True, env=self.env).stdout.strip()
    def merge(self, branch=None):
        """What the owner does at their code host: a branch, or what stands in the folder, comes onto the main branch."""
        if branch: self.git("merge", "-q", "--no-edit", branch)
        else: self.git("add", "-A"); self.git("commit", "-qm", "a change")
        self.git("push", "-q", "origin", "HEAD:main"); self.git("fetch", "-q")
    def nyx(self, *words, typed=(), code=0, wait=60):
        """Run `nyx` in a terminal; each of `typed` is entered when it next asks something. Returns what the terminal showed."""
        ours, theirs = pty.openpty(); typed, shown, end = list(typed), b"", time.monotonic() + wait
        process = subprocess.Popen([sys.executable, str(ROOT / "nyx.py"), *words], stdin=theirs, stdout=theirs, stderr=theirs, env=self.env, cwd=self.home, start_new_session=True); os.close(theirs)
        since = 0
        try:
            while True:
                if select.select([ours], [], [], 0.1)[0]:
                    try: more = os.read(ours, 65536)
                    except OSError: break   # the terminal is closed: it has ended
                    if not more: break
                    shown += more
                elif typed and re.search(rb"[:?\]] $", shown[since:]):
                    os.write(ours, typed.pop(0).encode() + b"\n"); since = len(shown)
                self.assertLess(time.monotonic(), end, f"nyx {' '.join(words)} did not end; it showed: {shown.decode(errors='replace')}")
            ended = process.wait(10)
        finally:
            if process.poll() is None: process.kill(); process.wait()
            os.close(ours)
        text = shown.decode("utf-8", "replace").replace("\r\n", "\n")
        if code is not None: self.assertEqual(ended, code, f"nyx {' '.join(words)}\n{text}")
        self.assertEqual(typed, [], f"it did not ask for all that was to be typed:\n{text}")
        self.assertNotIn("Traceback", text)
        return text
    def page(self):
        """`nyx ui`, started for this test: returns the program, and what asks it: ask(method, path, **form) -> (status, text)."""
        import http.client, urllib.parse
        page = subprocess.Popen([sys.executable, str(ROOT / "nyx.py"), "ui", "0"], stdout=subprocess.PIPE, text=True, env=self.env, cwd=self.home, start_new_session=True)
        self.addCleanup(page.stdout.close); self.addCleanup(page.wait, 10); self.addCleanup(page.kill); port, door = re.search(r"127\.0\.0\.1:(\d+)(/\?door=\S+)", page.stdout.readline()).groups(); cookie = base = ""
        def came(method, path, form=None):
            there = http.client.HTTPConnection("127.0.0.1", int(port), timeout=60); there.request(method, path, urllib.parse.urlencode(form) if form else None, {"Cookie": cookie, **({"Content-Type": "application/x-www-form-urlencoded"} if form else {})})
            answer = there.getresponse(); text = answer.read().decode(); there.close(); return answer, text
        self.assertEqual(came("GET", "/")[0].status, 403)   # as anyone else is answered
        let, _ = came("GET", door); cookie, base = let.headers["Set-Cookie"].partition(";")[0], let.headers["Location"].rstrip("/")   # by the address it printed, as a browser comes in
        def ask(method, path, **form): answer, text = came(method, base + path, form); return answer.status, text.replace(base, "")
        return page, ask
    def agent(self, signed_in=True):
        """A coding agent is installed on this computer, signed in or not."""
        there = self.home / ".local/bin/claude"; there.write_text(AGENT); there.chmod(0o755); (self.home / ".claude").mkdir(); (self.home / ".local/share/claude").mkdir(parents=True); (self.home / ".claude.json").write_text("{}")
        if signed_in: (self.home / ".claude/signed-in").touch()
    def begin(self):
        self.nyx("init", "me"); self.nyx("add", str(self.app))
    def items(self, kind=None):
        """What waits, as Nyx tells a program that asks it: `nyx api`, with the token it keeps for its callers."""
        import json, urllib.request
        api = subprocess.Popen([sys.executable, str(ROOT / "nyx.py"), "api", "0"], stdout=subprocess.PIPE, text=True, env=self.env, cwd=self.home)
        try:
            address, token = api.stdout.readline().split()[0], pathlib.Path(re.search(r"kept in (.+?), as:", api.stdout.readline())[1]).read_text().strip()
            with urllib.request.urlopen(urllib.request.Request(f"{address}/inbox", headers={"Authorization": f"Bearer {token}"}), timeout=30) as answer: found = json.load(answer)
        finally: api.kill(); api.wait(); api.stdout.close()
        found = found if isinstance(found, list) else next(value for value in found.values() if isinstance(value, list))
        return [one for one in found if kind is None or one["kind"] == kind]
    def settings(self): return tomllib.loads((self.config / "host.toml").read_text())
    def nowhere(self, secret):
        """The value of a key is in no file of this computer: not in the settings, the record, the application or a log."""
        for path in (one for one in self.top.rglob("*") if one.is_file()): self.assertNotIn(secret.encode(), path.read_bytes(), path)
