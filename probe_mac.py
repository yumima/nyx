"""Temporary: what sandbox-exec allows on this macOS, tried rule by rule."""
import os, pathlib, shutil, socket, subprocess, sys, tempfile
print(sys.executable, sys.base_prefix, os.path.realpath(sys.executable), pathlib.Path.home(), tempfile.gettempdir(), os.path.realpath(tempfile.gettempdir()))
print("which", {name: shutil.which(name) for name in ("sandbox-exec", "python3", "git", "security", "open", "osascript", "curl")})
for path in ("/usr/bin/python3", "/opt/homebrew/bin/python3", "/usr/local/bin/python3"):
    try: print(path, os.path.realpath(path), subprocess.run([path, "-V"], capture_output=True, text=True, timeout=30).stdout.strip())
    except Exception as error: print(path, "no:", error)
def tried(name, profile, words, **more):
    try:
        done = subprocess.run(["sandbox-exec", "-p", profile, *words], capture_output=True, text=True, timeout=60, **more)
        print(f"--- {name}: {done.returncode} | {done.stdout.strip()[:300]!r} | {done.stderr.strip()[-400:]!r}")
        return done
    except Exception as error:
        print(f"--- {name}: {type(error).__name__} {error}")
py = os.path.realpath(sys.executable); prefix = os.path.realpath(sys.base_prefix); home = str(pathlib.Path.home().resolve())
scratch = pathlib.Path(tempfile.mkdtemp()).resolve(); (scratch / "tmp").mkdir(); (scratch / "work").mkdir(); (scratch / "work/hello.txt").write_text("hello")
secret = pathlib.Path(home) / "nyx-probe-secret.txt"; secret.write_text("secret")
tried("allow default", "(version 1)(allow default)", ["/usr/bin/true"])
for rule in ("(allow system-socket)", "(allow process-info* (target same-sandbox))", "(allow ipc-posix-sem)", "(allow user-preference-read)", "(allow file-map-executable)", "(allow pseudo-tty)", "(allow file-read-metadata)", "(allow iokit-open)", "(allow system-fsctl)", "(allow process-codesigning-status*)", "(allow network-outbound (remote unix-socket (path-literal \"/tmp/x\")))", "(allow network-bind (local ip \"localhost:3128\"))", "(allow network-outbound (remote ip \"localhost:3128\"))", "(allow signal (target same-sandbox))", "(deny mach-lookup)", "(allow mach-lookup (global-name \"com.apple.system.opendirectoryd.libinfo\"))", "(deny file-read* (subpath \"/Users\"))", "(allow sysctl-read)", "(allow file-ioctl)", "(allow mach-priv-task-port)", "(allow process-exec*)", "(allow lsopen)", "(deny appleevent-send)", "(deny lsopen)"):
    tried("compiles? " + rule, f"(version 1)(allow default){rule}", ["/usr/bin/true"])
BASE = f'''(version 1)
(deny default)
(allow process-fork)
(allow process-exec)
(allow signal (target same-sandbox))
(allow sysctl-read)
(allow file-read-metadata)
(allow file-read* (literal "/") (subpath "/usr") (subpath "/bin") (subpath "/sbin") (subpath "/System") (subpath "/Library") (subpath "/private/etc") (subpath "/private/var/db") (subpath "/dev") (subpath "/opt") (subpath "{prefix}") (subpath "{scratch}"))
(allow file-write* (subpath "{scratch}/tmp"))
(allow file-write-data (literal "/dev/null"))
'''
code = f"import os,sys; print('ran', sys.version_info[:2]); print(open('{scratch}/work/hello.txt').read()); open('{scratch}/tmp/out','w').write('x'); print('wrote')"
tried("strict python", BASE, [py, "-c", code], env={"PATH": "/usr/bin:/bin", "HOME": str(scratch / "tmp"), "TMPDIR": str(scratch / "tmp")})
tried("strict python -I -S", BASE, [py, "-I", "-S", "-c", "print('ran')"], env={"PATH": "/usr/bin:/bin", "HOME": str(scratch / "tmp")})
tried("strict sh", BASE, ["/bin/sh", "-c", "echo ran; ls /usr/bin | wc -l"], env={"PATH": "/usr/bin:/bin"})
for extra in ("(allow mach-lookup)", "(allow ipc-posix-shm-read*)", "(allow file-read*)", "(allow process-info*)", "(allow mach*)", "(allow iokit*)", "(allow user-preference-read)", "(allow system*)"):
    tried("strict python + " + extra, BASE + extra, [py, "-c", "print('ran')"], env={"PATH": "/usr/bin:/bin", "HOME": str(scratch / "tmp")})
tried("strict: reads home?", BASE, [py, "-c", f"print(open('{secret}').read())"], env={"PATH": "/usr/bin:/bin"})
tried("strict: writes work?", BASE, [py, "-c", f"open('{scratch}/work/new','w').write('x'); print('WROTE')"], env={"PATH": "/usr/bin:/bin"})
tried("strict: network?", BASE, [py, "-c", "import socket; socket.create_connection(('1.1.1.1', 443), timeout=5); print('CONNECTED')"], env={"PATH": "/usr/bin:/bin"})
tried("strict: security?", BASE, ["/usr/bin/security", "list-keychains"], env={"PATH": "/usr/bin:/bin"})
tried("strict: open?", BASE, ["/usr/bin/open", "-a", "Calculator"], env={"PATH": "/usr/bin:/bin"})
tried("strict: osascript?", BASE, ["/usr/bin/osascript", "-e", 'do shell script "echo ESCAPED"'], env={"PATH": "/usr/bin:/bin"})
ROOM = f'''(version 1)
(allow default)
(deny file-write*)
(allow file-write* (subpath "{scratch}/work") (subpath "{scratch}/tmp") (regex #"^/dev/(null|zero|tty|ptmx|ttys[0-9]+|fd/[0-9]+|dtracehelper)$"))
(deny file-read* (subpath "/Users") (subpath "/Volumes") (subpath "/private/tmp") (subpath "/private/var/folders") (subpath "/private/var/root"))
(allow file-read* (subpath "{prefix}") (subpath "{scratch}"))
(deny mach-lookup)
(allow mach-lookup (global-name "com.apple.system.opendirectoryd.libinfo") (global-name "com.apple.system.logger") (global-name "com.apple.logd") (global-name "com.apple.system.notification_center") (global-name "com.apple.dnssd.service") (global-name "com.apple.trustd") (global-name "com.apple.trustd.agent"))
(deny appleevent-send)
(deny lsopen)
'''
env = {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin", "HOME": str(scratch / "tmp"), "TMPDIR": str(scratch / "tmp")}
tried("room python", ROOM + "(deny network*)", [py, "-c", code + f"; open('{scratch}/work/new','w').write('x'); print('wrote work')"], env=env)
tried("room: reads home?", ROOM, [py, "-c", f"print(open('{secret}').read())"], env=env)
tried("room: lists home?", ROOM, ["/bin/ls", home], env=env)
tried("room: writes outside?", ROOM, [py, "-c", "open('/private/tmp/nyx-probe','w').write('x'); print('WROTE')"], env=env)
tried("room: security?", ROOM, ["/usr/bin/security", "list-keychains"], env=env)
tried("room: security find?", ROOM, ["/usr/bin/security", "find-generic-password", "-s", "nyx-probe", "-w"], env=env)
tried("room: open?", ROOM, ["/usr/bin/open", "-a", "Calculator"], env=env)
tried("room: osascript?", ROOM, ["/usr/bin/osascript", "-e", 'do shell script "echo ESCAPED"'], env=env)
tried("room: launchctl?", ROOM, ["/bin/launchctl", "list"], env=env)
tried("room no network: connect?", ROOM + "(deny network*)", [py, "-c", "import socket; socket.create_connection(('1.1.1.1', 443), timeout=5); print('CONNECTED')"], env=env)
tried("room network: https?", ROOM, [py, "-c", "import urllib.request; print(urllib.request.urlopen('https://api.github.com/zen', timeout=20).status)"], env=env)
tried("room network: git?", ROOM, ["git", "ls-remote", "--heads", "https://github.com/yumima/nyx", "main"], env=env)
tried("room network: curl?", ROOM, ["/usr/bin/curl", "-sS", "-o", "/dev/null", "-w", "%{http_code}", "https://api.github.com/zen"], env=env)
server = socket.socket(); server.bind(("127.0.0.1", 0)); server.listen(); port = server.getsockname()[1]
other = socket.socket(); other.bind(("127.0.0.1", 0)); other.listen(); closed = other.getsockname()[1]
PORTS = ROOM + f'(deny network*)(allow network-outbound (remote ip "localhost:{port}"))'
tried("room port: the allowed one?", PORTS, [py, "-c", f"import socket; socket.create_connection(('127.0.0.1', {port}), timeout=5); print('CONNECTED')"], env=env)
tried("room port: another?", PORTS, [py, "-c", f"import socket; socket.create_connection(('127.0.0.1', {closed}), timeout=5); print('CONNECTED')"], env=env)
tried("room port: outside?", PORTS, [py, "-c", "import socket; socket.create_connection(('1.1.1.1', 443), timeout=5); print('CONNECTED')"], env=env)
door = scratch / "door.sock"; listener = socket.socket(socket.AF_UNIX); listener.bind(str(door)); listener.listen()
DOOR = BASE + f'(allow network-outbound (remote unix-socket (path-literal "{door}")))(allow network-bind (local ip "localhost:{port + 1}"))(allow network-inbound (local ip "localhost:{port + 1}"))(allow network-outbound (remote ip "localhost:{port + 1}"))'
tried("strict door: unix + local port?", DOOR, [py, "-c", f"import socket; s=socket.socket(socket.AF_UNIX); s.connect('{door}'); print('DOOR'); l=socket.socket(); l.bind(('127.0.0.1',{port + 1})); l.listen(); c=socket.create_connection(('127.0.0.1',{port + 1}),timeout=5); print('LOCAL'); socket.create_connection(('1.1.1.1',443),timeout=5); print('OUT')"], env={"PATH": "/usr/bin:/bin"})
tried("strict door + system-socket", DOOR + "(allow system-socket)", [py, "-c", f"import socket; s=socket.socket(socket.AF_UNIX); s.connect('{door}'); print('DOOR'); l=socket.socket(); l.bind(('127.0.0.1',{port + 1})); l.listen(); c=socket.create_connection(('127.0.0.1',{port + 1}),timeout=5); print('LOCAL')"], env={"PATH": "/usr/bin:/bin"})
tried("nested sandbox?", ROOM, ["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)", "/usr/bin/true"], env=env)
print("keychain:", subprocess.run(["security", "list-keychains"], capture_output=True, text=True).stdout.strip()[:300])
done = subprocess.run(["security", "-i"], input="add-generic-password -a nyx-probe -s nyx-probe -w dmFsdWU= -U\n", capture_output=True, text=True, timeout=30); print("add:", done.returncode, done.stdout[:200], done.stderr[:300])
done = subprocess.run(["security", "find-generic-password", "-a", "nyx-probe", "-s", "nyx-probe", "-w"], capture_output=True, text=True, timeout=30); print("find:", done.returncode, done.stdout[:50], done.stderr[:300])
tried("room: security find, with one kept?", ROOM, ["/usr/bin/security", "find-generic-password", "-a", "nyx-probe", "-s", "nyx-probe", "-w"], env=env)
tried("strict: security find, with one kept?", BASE, ["/usr/bin/security", "find-generic-password", "-a", "nyx-probe", "-s", "nyx-probe", "-w"], env={"PATH": "/usr/bin:/bin"})
subprocess.run(["security", "delete-generic-password", "-a", "nyx-probe", "-s", "nyx-probe"], capture_output=True); secret.unlink()
