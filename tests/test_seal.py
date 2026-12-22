# SPDX-License-Identifier: AGPL-3.0-only
import os, pathlib, socket, subprocess, sys, tempfile, threading, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import keys, ledger, run, seal

PROBE = '''
import json, os, socket, sys
def reach(host, port):
    try:
        s = socket.create_connection(("127.0.0.1", 3128), timeout=5)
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
print(json.dumps({"env": sorted(os.environ), "secret": os.environ.get("NYX_SECRET"), "home": os.path.exists(ask["home"]), "root": sorted(os.listdir("/")),
                  "write_work": writable("/work/x"), "write_tmp": writable("/tmp/x"), "direct": direct(ask["port"]),
                  "allowed": reach("127.0.0.1", ask["port"]), "other_port": reach("127.0.0.1", ask["other"]), "other_host": reach("example.com", 443)}))
'''


@unittest.skipUnless(seal.available(), "bubblewrap is not installed, so nothing can be sealed here")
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
        for server in self.servers: server.close()
        self.dir.cleanup()
    def probe(self, **kwargs):
        import json
        ask = json.dumps({"home": str(pathlib.Path.home()), "port": self.ports[0], "other": self.ports[1]}).encode()
        return json.loads(seal.run(["python3", "probe.py"], ask, self.folder, **kwargs))

    def test_no_home_no_environment_and_one_folder_to_write_in(self):
        os.environ["NYX_TEST_KEY"] = "do-not-leak"
        try: seen = self.probe(env={"NYX_SECRET": "the-one"})
        finally: del os.environ["NYX_TEST_KEY"]
        self.assertFalse(set(seen["env"]) - {"HOME", "NYX_SECRET", "PATH", "PWD", "LC_CTYPE"}, seen["env"]); self.assertEqual(seen["secret"], "the-one")
        self.assertFalse(seen["home"]); self.assertNotIn("home", seen["root"])
        self.assertFalse(seen["write_work"]); self.assertTrue(seen["write_tmp"]); self.assertFalse((self.folder / "x").exists())
    def test_no_network_unless_a_host_is_named(self):
        seen = self.probe()
        self.assertEqual(seen["direct"], "no"); self.assertNotIn("200", seen["allowed"])
    def test_the_network_reaches_one_host_and_nothing_else(self):
        seen = self.probe(host=("127.0.0.1", self.ports[0]))
        self.assertEqual(seen["allowed"], "200:hello")
        self.assertEqual((seen["other_port"], seen["other_host"], seen["direct"]), ("403", "403", "no"))
    def test_a_failing_program_raises(self):
        (self.folder / "fail.py").write_text("raise SystemExit(3)")
        with self.assertRaises(subprocess.CalledProcessError): seal.run(["python3", "fail.py"], b"", self.folder)
    def test_without_bubblewrap_nothing_runs(self):
        which = seal.shutil.which; seal.shutil.which = lambda name: None
        try:
            with self.assertRaises(seal.Missing): seal.run(["python3", "probe.py"], b"{}", self.folder)
        finally: seal.shutil.which = which


def creds_work():
    try: keys.creds("encrypt", "--name=probe", "-", "-", value=b"x"); return True
    except keys.Unavailable: return False


@unittest.skipUnless(creds_work(), "systemd-creds can't encrypt for this account here")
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
    def test_a_name_cant_leave_the_keys_folder(self):
        for app, name in (("../x", "a"), ("example", "../../a"), ("example", "a/b"), ("", "a")):
            with self.assertRaises(ValueError): keys.put(self.home, app, name, "v")
            self.assertIsNone(keys.get(self.home, app, name))
    def test_without_systemd_creds_nothing_is_kept(self):
        which = keys.shutil.which; keys.shutil.which = lambda name: None
        try:
            with self.assertRaises(keys.Unavailable): keys.put(self.home, "example", "social", "v")
        finally: keys.shutil.which = which
        self.assertEqual([p for p in self.home.config.rglob("*") if p.is_file()], [])


if __name__ == "__main__":
    unittest.main()
