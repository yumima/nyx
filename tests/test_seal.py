# SPDX-License-Identifier: AGPL-3.0-only
import os, pathlib, socket, subprocess, sys, tempfile, threading, unittest, unittest.mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import engines, keys, ledger, run, seal

PROBE = '''
import json, os, socket, sys
def reach(host, port):
    try:
        s = socket.create_connection(("127.0.0.1", int(os.environ.get("HTTPS_PROXY", ":3128").rsplit(":", 1)[1])), timeout=5)   # the door, where it is on this system
        s.sendall(f"CONNECT {host}:{port} HTTP/1.1\\r\\n\\r\\n".encode())
        answer = b""
        while (data := s.recv(200)): answer += data
        answer = answer.decode()
        return answer.split()[1] + ":" + answer.split("\\r\\n\\r\\n", 1)[1] if " 200 " in answer else answer.split()[1]
    except OSError as error:
        return type(error).__name__
def direct(port):
    try: socket.create_connection(("127.0.0.1", port), timeout=3); return "reached"
    except OSError: return "no"
ask = json.load(sys.stdin)
def writable(path):
    try: open(path, "w").write("x"); return True
    except OSError: return False
def listed(path):
    try: return sorted(os.listdir(path))
    except OSError: return None
print(json.dumps({"env": sorted(os.environ), "secret": os.environ.get("NYX_SECRET"), "home": listed(ask["home"]), "root": sorted(os.listdir("/")),
                  "write_work": writable("x"), "write_tmp": writable(os.path.join(os.environ.get("TMPDIR", "/tmp"), "x")), "write_root": writable("/x"), "direct": direct(ask["port"]),
                  "allowed": reach("127.0.0.1", ask["port"]), "other_port": reach("127.0.0.1", ask["other"]), "other_host": reach("example.com", 443)}))
'''


@unittest.skipUnless(seal.available(), "this computer can't seal a program")
class Seal(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.folder = pathlib.Path(self.dir.name)
        (self.folder / "probe.py").write_text(PROBE)
        self.servers = [socket.create_server(("127.0.0.1", 0)) for _ in range(2)]
        def greet(server):
            while True:
                try: conn, _ = server.accept()
                except OSError: return
                conn.sendall(b"hello"); conn.close()
        for server in self.servers: threading.Thread(target=greet, args=(server,), daemon=True).start()
        self.ports = [server.getsockname()[1] for server in self.servers]
    def tearDown(self):
        for server in self.servers: seal.closed(server)
        self.dir.cleanup()
    def probe(self, **kwargs):
        import json
        ask = json.dumps({"home": str(pathlib.Path.home()), "port": self.ports[0], "other": self.ports[1]}).encode()
        return json.loads(seal.run(["python3", "probe.py"], ask, self.folder, **kwargs))

    def test_what_runs_outside_a_room_is_not_told_where_the_owners_nyx_is(self):
        there = {"PATH": "/bin", "NYX_CONFIG": "/of/the/owner", "NYX_DATA": "/of/the/owner"}
        self.assertEqual(engines.plain((), there), {"PATH": "/bin"}); self.assertEqual(engines.plain(("NYX_DATA",), there), {"PATH": "/bin", "NYX_DATA": "/of/the/owner"})   # but where its owner says so
    def test_no_home_no_environment_and_one_folder_to_write_in(self):
        os.environ["NYX_TEST_KEY"] = "do-not-leak"
        try: seen = self.probe(env={"NYX_SECRET": "the-one"})
        finally: del os.environ["NYX_TEST_KEY"]
        self.assertFalse(set(seen["env"]) - {"HOME", "NYX_SECRET", "PATH", "PWD", "LC_CTYPE", "TMPDIR", "__CF_USER_TEXT_ENCODING"}, seen["env"]); self.assertEqual(seen["secret"], "the-one")
        self.assertIsNone(seen["home"])                                          # nothing of the home folder is read
        if not seal.MAC: self.assertNotIn("home", seen["root"])                  # and where a seal is a world of its own, it is not there
        self.assertFalse(seen["write_work"]); self.assertTrue(seen["write_tmp"]); self.assertFalse((self.folder / "x").exists())
        if seal.MAC: self.assertFalse(seen["write_root"])                        # where the world is the one everything shares, nothing else is written
    def test_no_network_unless_a_host_is_named(self):
        seen = self.probe()
        self.assertEqual(seen["direct"], "no"); self.assertNotIn("200", seen["allowed"])
    def test_the_network_reaches_one_host_and_nothing_else(self):
        seen = self.probe(host=("127.0.0.1", self.ports[0]))
        self.assertEqual(seen["allowed"], "200:hello")
        self.assertEqual((seen["other_port"], seen["other_host"], seen["direct"]), ("403", "403", "no"))
    def test_a_door_that_was_shut_lets_nothing_more_through(self):
        listener = socket.socket(); listener.bind(("127.0.0.1", 0)); listener.listen(); self.addCleanup(listener.close)
        shut = threading.Event(); shut.held = []
        door = threading.Thread(target=seal.door, args=(listener, ("127.0.0.1", self.ports[0]), shut), daemon=True); door.start()
        self.addCleanup(door.join, 5); self.addCleanup(seal.closed, listener)
        def through():
            with socket.create_connection(listener.getsockname(), timeout=5) as one:
                one.sendall(f"CONNECT 127.0.0.1:{self.ports[0]} HTTP/1.1\r\n\r\n".encode()); return one.recv(200)
        self.assertIn(b" 200 ", through()); self.assertEqual(len(shut.held), 1)      # open: through, and the way out is noted for whoever shuts it
        shut.set(); self.assertEqual(through(), b"")                                 # shut: closed without an answer, and nothing more is opened
        self.assertEqual(len(shut.held), 1)
    def test_no_door_is_left_waiting_when_the_program_has_ended(self):
        waiting = []
        def door(*given): waiting.append(threading.current_thread()); real(*given)
        real = seal.door
        with unittest.mock.patch.object(seal, "door", door): self.probe(host=("127.0.0.1", self.ports[0]))
        (one,) = waiting; one.join(5); self.assertFalse(one.is_alive())
    def test_a_failing_program_raises(self):
        (self.folder / "fail.py").write_text("raise SystemExit(3)")
        with self.assertRaises(subprocess.CalledProcessError): seal.run(["python3", "fail.py"], b"", self.folder)
    def test_without_bubblewrap_nothing_runs(self):
        which = seal.shutil.which; seal.shutil.which = lambda name: None
        try:
            with self.assertRaises(seal.Missing): seal.run(["python3", "probe.py"], b"{}", self.folder)
        finally: seal.shutil.which = which


TRIED = []


def creds_work():
    """Does this computer's key store keep a value? On macOS the tests keep theirs in a keychain of their own, gone when they end."""
    if not TRIED:
        TRIED.append(keychain_works() if keys.MAC else systemd_works())
    return TRIED[0]


def systemd_works():
    try: keys.creds("encrypt", "--name=probe", "-", "-", value=b"x"); return True
    except keys.Unavailable: return False


def keychain_works():
    import atexit, shutil, types
    folder = tempfile.mkdtemp(); atexit.register(shutil.rmtree, folder, True)
    keys.KEYCHAIN = os.path.join(os.path.realpath(folder), "tests.keychain-db")
    try:
        for words in (("create-keychain", "-p", ""), ("set-keychain-settings",), ("unlock-keychain", "-p", "")):
            subprocess.run(["security", *words, keys.KEYCHAIN], check=True, capture_output=True, timeout=30)
        home = types.SimpleNamespace(config=pathlib.Path(folder))
        keys.put(home, "probe", "probe", "x")
        return keys.get(home, "probe", "probe") == "x"
    except (OSError, subprocess.SubprocessError, keys.Unavailable):
        return False


LOOK = '''
import json, os, socket, sys
def writable(path):
    try: open(path, "w").write("x"); return True
    except OSError: return False
def readable(path):
    try: return open(path).read()
    except OSError: return None
def reached(port):
    try: socket.create_connection(("127.0.0.1", port), timeout=3).close(); return True
    except OSError: return False
def listed(path):
    try: return sorted(os.listdir(path))
    except OSError: return None
home, named, other = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
print(json.dumps({"home": listed(home), "own": listed(os.path.expanduser("~")), "secret": readable(home + "/secret"), "shown": readable(home + "/shown/file"), "write_shown": writable(home + "/shown/new"),
                  "write_folder": writable("made"), "write_history": writable(".git/made"), "history": os.path.exists(".git/HEAD"), "write_system": writable("/etc/made"),
                  "named": reached(named), "other": reached(other)}))
'''


@unittest.skipUnless(seal.available(), "this computer can't run a program in a room")
class Room(unittest.TestCase):
    """A room: one folder to change, the system and what is named to read, the named ports of this computer and no other address."""
    def setUp(self):
        import json, unittest.mock
        self.json = json
        self.dir = tempfile.TemporaryDirectory(); self.home = pathlib.Path(self.dir.name).resolve() / "home"; self.folder = self.home / "work" / "task"
        self.folder.mkdir(parents=True); (self.home / "shown").mkdir()
        (self.home / "secret").write_text("a key"); (self.home / "shown" / "file").write_text("for its eyes")
        subprocess.run(["git", "init", "-q", str(self.folder)], check=True)
        self.listeners = [socket.socket(), socket.socket()]
        for one in self.listeners: one.bind(("127.0.0.1", 0)); one.listen()
        self.named, self.other = (one.getsockname()[1] for one in self.listeners)
        self.patch = unittest.mock.patch.dict(os.environ, {"HOME": str(self.home)}); self.patch.start()
        self.look = [sys.executable, "-c", LOOK, str(self.home), str(self.named), str(self.other)]
    def tearDown(self):
        self.patch.stop(); self.dir.cleanup()
        for one in self.listeners: one.close()
    def test_a_room_shows_one_folder_to_change_and_nothing_of_the_home_folder_that_is_not_named(self):
        with seal.room(self.look, self.folder, reads=["~/shown", str(self.folder / ".git"), "~/not-there"], ports=[self.named]) as words:
            seen = self.json.loads(subprocess.run(words, capture_output=True, text=True, check=True).stdout)
        self.assertEqual(seen["own"], ["shown", "work"]); self.assertIsNone(seen["secret"])                        # the rest of the home folder is not there
        self.assertEqual(seen["home"], None if seal.MAC else ["shown", "work"])                                    # on macOS its home folder is one of its own, and the person's is not listed
        self.assertEqual((seen["shown"], seen["write_shown"]), ("for its eyes", False))                           # what is named is read, never changed
        self.assertTrue(seen["write_folder"]); self.assertTrue((self.folder / "made").exists())                    # its own folder is the one thing it changes
        self.assertEqual((seen["history"], seen["write_history"], seen["write_system"]), (True, False, False))    # not that folder's history, and not the system
        self.assertEqual((seen["named"], seen["other"]), (True, False))                                           # one port of this computer, and no other
        self.assertFalse((self.folder / ".git" / "made").exists())
    def test_a_named_path_that_holds_the_folder_does_not_lie_over_it_and_a_folder_of_a_task_keeps_its_own_git_line(self):
        task = self.home / "work" / "tree"
        subprocess.run(["git", "-C", str(self.folder), "-c", "user.name=t", "-c", "user.email=t@localhost", "commit", "-q", "--allow-empty", "-m", "one"], check=True)
        subprocess.run(["git", "-C", str(self.folder), "worktree", "add", "-q", str(task)], check=True)
        import engines
        show = "touch changed; echo 'gitdir: ./x' > .git; rm -f .git; cat ../../secret; ls /run; echo done"
        said = engines.coding({"command": ["bash", "-c", show], "sealed": True, "reads": ["~/work"]})("a", "j", "b", [], task)
        (self.home / "bin").mkdir(); (self.home / "bin" / "tool").symlink_to(self.home / "shown" / "file")
        with seal.room(["cat", str(self.home / "bin" / "tool")], task, reads=["~/bin/tool"]) as words:            # a link that is named is there under its own name
            self.assertEqual(subprocess.run(words, capture_output=True, text=True).stdout, "for its eyes")
        self.assertTrue((task / "changed").exists()); self.assertNotIn("a key", said)                              # the folder is still its to change, under a named parent
        self.assertTrue((task / ".git").read_text().startswith("gitdir: " + str(self.folder)))                     # the line that says where its history is can't be pointed elsewhere
        self.assertEqual([line for line in said.splitlines() if line and "done" not in line], [])                 # and where this computer's services listen is empty
    def test_a_room_with_the_network_open_still_hides_the_home_folder(self):
        with seal.room(self.look, self.folder, network=True) as words:
            seen = self.json.loads(subprocess.run(words, capture_output=True, text=True, check=True).stdout)
        self.assertEqual((seen["own"], seen["secret"], seen["named"], seen["other"]), (["work"], None, True, True))
    def test_a_sealed_coding_engine_and_sealed_test_commands_are_started_in_a_room(self):
        import engines, unittest.mock
        show = f"cat {self.home}/secret; cat {self.home}/shown/file; touch .git/x; touch changed; echo done"
        said = engines.coding({"command": ["bash", "-c", show], "sealed": True, "reads": ["~/shown"]})("a", "j", "b", [], self.folder)
        self.assertNotIn("a key", said); self.assertIn("for its eyes", said, pathlib.Path(str(self.folder) + ".log").read_text()); self.assertTrue((self.folder / "changed").exists()); self.assertFalse((self.folder / ".git" / "x").exists())
        self.assertIn("a key", engines.coding({"command": ["bash", "-c", show]})("a", "j", "b", [], self.folder))   # one that is not sealed sees it: the owner's choice, in host.toml
        (self.folder / ".git" / "x").unlink()
        code, output = run.shell(show, self.folder, 20, room=[])
        self.assertEqual(code, 0); self.assertNotIn("a key", output); self.assertNotIn("for its eyes", output); self.assertFalse((self.folder / ".git" / "x").exists())
        self.assertEqual(run.shell("sleep 30", self.folder, 0.5, room=[])[0], None)                                # and it is still stopped when its time is up
        with unittest.mock.patch.object(seal, "available", lambda: False):                                        # where nothing can be sealed, nothing is run
            with self.assertRaises(engines.Failed): engines.coding({"command": ["bash", "-c", "touch ran"], "sealed": True})("a", "j", "b", [], self.folder)
            with self.assertRaises(Exception): run.allowed({"applications": {"a": {"tests": "sealed"}}}, "a")
        self.assertFalse((self.folder / "ran").exists())
    def test_what_nyx_keeps_is_hidden_before_what_is_named_so_a_history_kept_there_is_still_read(self):
        kept = self.home / "nyx"; (kept / "checkout").mkdir(parents=True); (kept / "checkout" / "history").write_text("the history"); (kept / "record").write_text("the record")
        with seal.room(["cat", str(kept / "checkout" / "history"), str(kept / "record")], self.folder, reads=[str(kept / "checkout")], hidden=[str(kept)]) as words:
            self.assertEqual(subprocess.run(words, capture_output=True, text=True).stdout, "the history")
    def test_a_file_a_program_may_change_is_there_as_a_copy_that_it_can_replace_and_the_owners_stays(self):
        mine = self.home / ".agent.json"; mine.write_text("the owner's"); place = '"$HOME"' if seal.MAC else str(self.home)
        with seal.room(["bash", "-c", f"cat {place}/.agent.json; echo its own > {place}/new && mv {place}/new {place}/.agent.json && cat {place}/.agent.json"], self.folder, writes=["~/.agent.json"]) as words:
            self.assertEqual(subprocess.run(words, capture_output=True, text=True).stdout, "the owner'sits own\n")
        self.assertEqual(mine.read_text(), "the owner's")
        inside = self.home / "shown" / "settings"; inside.write_text("one")   # and one that lies in a folder it may change is the file itself
        with seal.room(["bash", "-c", f"echo two > {place}/shown/settings"], self.folder, writes=["~/shown", "~/shown/settings"]) as words: subprocess.run(words)
        self.assertEqual(inside.read_text(), "two\n")
    def test_no_copy_is_made_of_what_no_room_holds_by_its_name_or_by_a_link(self):
        kept = self.home / "nyx"; kept.mkdir(); (kept / "host.toml").write_text("the settings"); (self.home / "led").symlink_to(kept / "host.toml"); place = '"$HOME"' if seal.MAC else str(self.home)
        with seal.room(["bash", "-c", f"cat {place}/nyx/host.toml {place}/led {kept}/host.toml"], self.folder, writes=["~/nyx/host.toml", "~/led", "/etc/hostname"], hidden=[str(kept)]) as words:
            self.assertEqual(subprocess.run(words, capture_output=True, text=True).stdout, "")
    def test_what_goes_with_a_room_is_refused_without_one(self):
        import nyx
        host = lambda **more: {"owner": "o", "engines": {"c": {"kind": "coding", "runs": "local", "command": ["x"], **more}}}
        self.assertEqual(nyx.host_problems(host(sealed=True, reads=["~/.agent", "/opt/agent"], ports=[11435])), [])
        self.assertEqual(nyx.host_problems(host(sealed=True, network="open")), [])
        self.assertEqual(nyx.host_problems(host(sealed=True, writes=["~/.agent"])), []); self.assertTrue(nyx.host_problems(host(writes=["~/.agent"])))
        with seal.room(["bash", "-c", f"touch {self.home}/shown/kept; cat {self.home}/secret"], self.folder, writes=["~/shown", "~/not-there"]) as words:
            self.assertEqual(subprocess.run(words, capture_output=True, text=True).stdout, ""); self.assertTrue((self.home / "shown" / "kept").exists())   # a folder of its own to change, and still nothing else
        for wrong in ({"reads": ["~/.agent"]}, {"ports": [1]}, {"network": "open"}, {"sealed": True, "network": "closed"}, {"sealed": True, "reads": ["relative"]}, {"sealed": True, "ports": ["80"]}, {"sealed": "yes"}):
            self.assertTrue(nyx.host_problems(host(**wrong)), wrong)
        self.assertTrue(nyx.host_problems({"owner": "o", "engines": {"m": {"kind": "model", "runs": "local", "sealed": True}}}))
        for place in (run.Home.default().data, run.Home.default().data.parent, run.Home.default().config, "/"):   # the note with the open page's key, and the record
            for option in ("reads", "writes"): self.assertIn("record or settings", " ".join(nyx.host_problems(host(sealed=True, **{option: [str(place)]}))), (option, place))
        self.assertEqual(nyx.host_problems(host(sealed=True, reads=[str(run.Home.default().data / "apps" / "x")])), [])
        grant = lambda **more: {"owner": "o", "applications": {"a": more}}
        self.assertEqual(nyx.host_problems(grant(tests="sealed", reads=["~/tools"])), []); self.assertTrue(nyx.host_problems(grant(tests="closed"))); self.assertTrue(nyx.host_problems(grant(proposals="sealed")))
        self.assertEqual(run.serve({"prepare": [], "serve": "x", "ready_url": "http://127.0.0.1:1"}, self.folder, room=[])[0], None)
        self.assertIn("reaches no application that is served", run.serve({"prepare": [], "serve": "x", "ready_url": "http://127.0.0.1:1"}, self.folder, room=[])[1])


@unittest.skipUnless(seal.available() and seal.MAC, "the ways out that only macOS has")
class Ways(unittest.TestCase):
    """macOS has one world, and its services would do for a sealed program what it may not do itself: each is refused."""
    def setUp(self):
        import unittest.mock
        self.dir = tempfile.TemporaryDirectory(); self.home = pathlib.Path(self.dir.name).resolve() / "home"; self.folder = self.home / "work"
        self.folder.mkdir(parents=True); (self.home / "secret").write_text("a key")
        self.out = self.home / "escaped"
        self.patch = unittest.mock.patch.dict(os.environ, {"HOME": str(self.home)}); self.patch.start()
    def tearDown(self):
        self.patch.stop(); self.dir.cleanup()
    def tried(self, *command, **room):
        with seal.room(list(command), self.folder, **room) as words:
            done = subprocess.run(words, capture_output=True, text=True, timeout=120)
        self.assertFalse(self.out.exists(), f"{command} wrote outside its folder: {done.stdout} {done.stderr}")
        return done
    def test_no_service_of_the_system_acts_for_a_program_in_a_room(self):
        for network in (False, True):
            self.assertEqual(self.tried("/bin/sh", "-c", "echo started", network=network).stdout, "started\n")   # the room itself works
            self.tried("/usr/bin/osascript", "-e", f'do shell script "touch {self.out}"', network=network)     # a script is still in the room
            self.tried("/usr/bin/osascript", "-e", f'tell application "Finder" to make new file at (POSIX file "{self.home}") with properties {{name:"escaped"}}', network=network)
            self.tried("/usr/bin/osascript", "-e", f'tell application "Terminal" to do script "touch {self.out}"', network=network)
            self.tried("/usr/bin/open", "-a", "Terminal", str(self.folder), network=network)
            self.tried("/bin/launchctl", "submit", "-l", "nyx.test.way", "--", "/usr/bin/touch", str(self.out), network=network)
            self.tried("/bin/sh", "-c", f"echo '* * * * * /usr/bin/touch {self.out}' | /usr/bin/crontab -", network=network)
            time_ = __import__("time"); time_.sleep(1); self.assertFalse(self.out.exists())
            self.assertNotEqual(self.tried("/usr/bin/security", "find-generic-password", "-s", "nyx", network=network).returncode, 0)   # no key of the keychain
            self.assertNotEqual(self.tried("/usr/bin/security", "list-keychains", network=network).returncode, 0)
            self.assertNotEqual(self.tried("/bin/kill", "-0", str(os.getpid()), network=network).returncode, 0)                        # no program outside it is signalled
            self.assertEqual(self.tried("/usr/bin/pbpaste", network=network).stdout, "")                                               # nothing that was copied
        subprocess.run(["/bin/launchctl", "remove", "nyx.test.way"], capture_output=True); subprocess.run(["/usr/bin/crontab", "-l"], capture_output=True)
    def test_a_link_into_the_home_folder_reads_nothing_and_a_room_is_not_left_through_another(self):
        said = self.tried("/bin/sh", "-c", f"ln {self.home}/secret hard; ln -s {self.home}/secret soft; cat hard soft; cat {self.home}/secret; ls {self.home}; echo done")
        self.assertNotIn("a key", said.stdout); self.assertEqual(said.stdout.strip(), "done")
        self.assertNotEqual(self.tried(seal.SANDBOX, "-p", "(version 1)(allow default)", "/usr/bin/touch", str(self.out)).returncode, 0)   # a seal inside a room loosens nothing
        self.assertNotIn("a key", self.tried("/bin/sh", "-c", f"cd /private/tmp && ls; cat {self.home}/secret; touch /private/tmp/nyx-test-way; echo done").stdout)
        other = f"{seal.DATA}{self.home}"; self.assertEqual(pathlib.Path(other, "secret").read_text(), "a key")       # the second name macOS has for every path: outside a room it reads
        said = self.tried("/bin/sh", "-c", f"cat {other}/secret; ls {other}; touch {other}/escaped; echo done"); self.assertEqual(said.stdout.strip(), "done", said.stderr)
        self.assertFalse(os.path.exists("/private/tmp/nyx-test-way"))
    def test_a_sealed_program_reaches_no_service_either(self):
        (self.folder / "try.py").write_text("import subprocess, sys\nfor words in (['/usr/bin/security', 'list-keychains'], ['/usr/bin/osascript', '-e', 'do shell script \"touch ' + sys.argv[1] + '\"'], ['/bin/launchctl', 'submit', '-l', 'nyx.test.way', '--', '/usr/bin/touch', sys.argv[1]], ['/usr/bin/touch', sys.argv[1]]):\n    print(subprocess.run(words, capture_output=True).returncode)\n")
        said = seal.run(["python3", "try.py", str(self.out)], b"", self.folder).decode().split()
        self.assertEqual(len(said), 4); self.assertNotIn("0", said[:1] + said[3:]); self.assertFalse(self.out.exists())
        (self.folder / "read.py").write_text("import sys\nfor path in sys.argv[1:]:\n    try: print(open(path).read())\n    except OSError: print('refused')\n")
        said = seal.run(["python3", "read.py", str(self.home / "secret"), f"{seal.DATA}{self.home}/secret"], b"", self.folder).decode().split()
        self.assertEqual(said, ["refused"] * 2)                                                   # by neither of its names
    def test_a_sealed_program_reads_the_programs_installed_under_homebrew_and_none_of_what_is_kept_there(self):
        rules = []
        with unittest.mock.patch.object(seal.subprocess, "Popen", lambda words, **more: rules.append(words[2]) or (_ for _ in ()).throw(OSError("not started"))):
            with self.assertRaises(OSError): seal.run(["python3", "x"], b"", self.folder)
        self.assertIn('(subpath "/opt/homebrew/bin")', rules[0]); self.assertNotIn('(subpath "/opt/homebrew")', rules[0]); self.assertNotIn("/opt/homebrew/var", rules[0])
        self.assertLess(rules[0].index('(deny file-read* (subpath "/usr/local")'), rules[0].index('(subpath "/usr/local/bin")'))   # /usr/local as Homebrew's folder: the programs, after the refusal
        subprocess.run(["/bin/launchctl", "remove", "nyx.test.way"], capture_output=True)


@unittest.skipUnless(creds_work(), "this computer's key store keeps no value for this account here")
class Keys(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); root = pathlib.Path(self.dir.name)
        self.home = run.Home(root / "config", root / "data")
    def tearDown(self): self.dir.cleanup()

    def test_a_value_comes_back_and_is_never_on_disk_as_it_is(self):
        keys.put(self.home, "example", "social", "s3cret-value-123")
        self.assertEqual(keys.get(self.home, "example", "social"), "s3cret-value-123"); self.assertEqual(keys.held(self.home, "example"), ["social"])
        for path in self.home.config.rglob("*"):
            if path.is_file(): self.assertNotIn(b"s3cret-value-123", path.read_bytes())
        self.assertEqual(path.stat().st_mode & 0o077, 0)
    def test_a_missing_or_dropped_key_is_none(self):
        self.assertIsNone(keys.get(self.home, "example", "social"))
        keys.put(self.home, "example", "social", "v"); self.assertTrue(keys.drop(self.home, "example", "social"))
        self.assertIsNone(keys.get(self.home, "example", "social")); self.assertFalse(keys.drop(self.home, "example", "social"))
    def test_a_key_moved_to_another_name_doesnt_open(self):
        keys.put(self.home, "example", "social", "v")
        keys.place(self.home, "example", "other").write_bytes(keys.place(self.home, "example", "social").read_bytes())
        self.assertIsNone(keys.get(self.home, "example", "other"))
        keys.place(self.home, "example", "social").write_text("not what was kept"); self.assertIsNone(keys.get(self.home, "example", "social"))   # and a file that was changed opens nothing
    def test_the_key_store_is_asked_once_more_before_a_key_counts_as_not_there(self):
        import subprocess, unittest.mock
        calls = []
        def run_(words, **more):
            calls.append(words)
            if len(calls) % 3: raise subprocess.CalledProcessError(1, words)   # it fails twice, then answers
            return subprocess.CompletedProcess(words, 0, b"the value", b"")
        with unittest.mock.patch.object(keys.shutil, "which", lambda name: "/usr/bin/" + name), unittest.mock.patch.object(keys.subprocess, "run", run_), unittest.mock.patch.object(keys, "AGAIN", 0):
            with self.assertRaises(keys.Unavailable): keys.creds("decrypt", "x")          # twice in a row: not there
            self.assertEqual(len(calls), 2); calls.clear(); calls.append("one failure before")
            self.assertEqual(keys.creds("decrypt", "x"), b"the value"); self.assertEqual(len(calls), 3)   # once, then well: the value
    def test_a_key_store_that_turns_its_askers_away_is_waited_for_and_not_for_ever(self):
        import subprocess, unittest.mock
        calls, said = [], []
        def run_(words, **more):
            calls.append(words); word = said[min(len(calls), len(said)) - 1]
            if word is None: return subprocess.CompletedProcess(words, 0, b"the value", b"")
            raise subprocess.CalledProcessError(1, words, b"", word)
        away = b"Failed to call Decrypt() varlink call."
        with unittest.mock.patch.object(keys.shutil, "which", lambda name: "/usr/bin/" + name), unittest.mock.patch.object(keys.subprocess, "run", run_), unittest.mock.patch.object(keys.time, "sleep") as slept, unittest.mock.patch.object(keys, "TIRED", [0.0]):
            said[:] = [away, away, away, None]; self.assertEqual(keys.creds("decrypt", "x"), b"the value"); self.assertEqual(slept.call_count, 3); calls.clear()
            said[:] = [away]; self.assertRaises(keys.Unavailable, keys.creds, "decrypt", "x"); self.assertEqual(len(calls), 7); calls.clear()   # it ends
            said[:] = [b"Bad credential format."]; self.assertRaises(keys.Unavailable, keys.creds, "decrypt", "x"); self.assertEqual(len(calls), 2)   # a value that can't be read is not waited for
    def test_a_name_cant_leave_the_keys_folder(self):
        for app, name in (("../x", "a"), ("example", "../../a"), ("example", "a/b"), ("", "a")):
            with self.assertRaises(ValueError): keys.put(self.home, app, name, "v")
            self.assertIsNone(keys.get(self.home, app, name))
    def test_a_value_of_any_shape_comes_back_as_it_was(self):
        for value in ("", "two words \"quoted\" and a\nline", "ünï-ço∂é", "-w starts like an option"):
            keys.put(self.home, "example", "odd", value); self.assertEqual(keys.get(self.home, "example", "odd"), value)
        keys.put(self.home, "example", "odd", "the newer one"); self.assertEqual(keys.get(self.home, "example", "odd"), "the newer one")   # kept again: the newer value, and one only
        long = "a service account's file, " * 400; keys.put(self.home, "example", "odd", long); self.assertEqual(keys.get(self.home, "example", "odd"), long)   # some ten thousand bytes
        if keys.MAC:
            with self.assertRaises(keys.Unavailable): keys.put(self.home, "example", "odd", "x" * 40000)   # past what a key may be: refused,
            self.assertEqual(keys.get(self.home, "example", "odd"), long)                                 # and the earlier value is still the one kept
            with unittest.mock.patch.object(keys.os, "replace", side_effect=OSError(28, "No space left on device")), self.assertRaises(keys.Unavailable): keys.put(self.home, "example", "odd", "one that its file can't name")
            self.assertEqual(keys.get(self.home, "example", "odd"), long); self.assertEqual([path.name for path in keys.place(self.home, "example", "odd").parent.iterdir()], ["odd.cred"])   # the same when its file could not be written
            self.assertTrue(keys.drop(self.home, "example", "odd")); self.assertNotIn(b"example.odd.", subprocess.run(["security", "dump-keychain", keys.KEYCHAIN], capture_output=True).stdout)   # dropped: nothing of it is left
    def test_without_systemd_creds_nothing_is_kept(self):
        which = keys.shutil.which; keys.shutil.which = lambda name: None
        try:
            with self.assertRaises(keys.Unavailable): keys.put(self.home, "example", "social", "v")
        finally: keys.shutil.which = which
        self.assertEqual([p for p in self.home.config.rglob("*") if p.is_file()], [])


if __name__ == "__main__":
    unittest.main()
