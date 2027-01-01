# SPDX-License-Identifier: AGPL-3.0-only
"""Run a program sealed. See docs/DESIGN.md, section 5.

    seal.run(["python3", "connector.py"], request, folder, env={"NYX_SECRET": value}, host=("api.example.com", 443))

Inside the seal there is no home folder, an empty environment but for what is passed, the given folder
read-only and the one it starts in, one empty folder to write in, and no network. With `host`, the only way out
is a door that opens connections to that one host and port, and to nothing else; `further` names one more host and
port the door opens, for Nyx's own connectors only. Sealing is the work of this computer's own tool: bubblewrap on
Linux, sandbox-exec on macOS. Without it nothing is run, and Missing is raised before anything starts.

    with seal.room(["agent", "--fix"], folder, reads=["~/.agent"], ports=[11435]) as words: subprocess.run(words)

A room is for a program that has work to do on this computer and can't be sealed that far: a coding engine, an
application's test commands. It sees the system's files without changing them, nothing of the home folder but what
`reads` names, one folder it may change, and no network but the ports of this computer that `ports` names.

The two systems seal differently, and what differs is said here. Linux gives the program a world of its own: the
folder is at /work, the folder to write in is /tmp, and what it may not see is not there. macOS has one world and
refuses in it: the folder stays where it is, the folder to write in is named by TMPDIR, and what the program may
not read is refused, though its name can be asked for. A room on macOS has a home folder of its own that holds
only what was named, and a program in it does not reach a port it opened itself.
"""
import contextlib
import json
import os
import pathlib
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading

DOOR_PORT = 3128
# Runs first inside the seal: joins the door's socket to a local port, then becomes the program.
INSIDE = r'''
import os, socket, sys, threading
def pipe(a, b):
    try:
        while (data := a.recv(65536)): b.sendall(data)
    except OSError: pass
    finally:
        for s in (a, b):
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass
def serve(listener):
    while True:
        inner, _ = listener.accept()
        outer = socket.socket(socket.AF_UNIX); outer.connect("/door/sock")
        threading.Thread(target=pipe, args=(inner, outer), daemon=True).start()
        threading.Thread(target=pipe, args=(outer, inner), daemon=True).start()
if os.path.exists("/door/sock"):
    listener = socket.socket(); listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", %d)); listener.listen()
    threading.Thread(target=serve, args=(listener,), daemon=True).start()
import subprocess
sys.exit(subprocess.run(sys.argv[1:]).returncode)
''' % DOOR_PORT


# Runs first inside a room: joins each named port of this computer to the same port inside, then becomes the program.
WITHIN = r'''
import json, os, shutil, socket, subprocess, sys, threading
def pipe(a, b):
    try:
        while (data := a.recv(65536)): b.sendall(data)
    except OSError: pass
    finally:
        for s in (a, b):
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass
def serve(listener, port):
    while True:
        inner, _ = listener.accept()
        outer = socket.socket(socket.AF_UNIX)
        try: outer.connect("/tmp/.nyx/door/" + port)
        except OSError: inner.close(); continue
        threading.Thread(target=pipe, args=(inner, outer), daemon=True).start()
        threading.Thread(target=pipe, args=(outer, inner), daemon=True).start()
cut = sys.argv.index("--")
for port in sys.argv[1:cut]:
    listener = socket.socket(); listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", int(port))); listener.listen()
    threading.Thread(target=serve, args=(listener, port), daemon=True).start()
for number, path in enumerate(json.load(open("/tmp/.nyx/given.json"))):
    if not os.path.lexists(path):   # one that is there lies in a folder the room holds already
        os.makedirs(os.path.dirname(path), exist_ok=True)
        shutil.copyfile(f"/tmp/.nyx/given/{number}", path); os.chmod(path, 0o600)
ended = subprocess.run(sys.argv[cut + 1:]).returncode
sys.exit(128 - ended if ended < 0 else ended)   # by a signal: said as a shell says it
'''


class Missing(Exception):
    """This computer can't seal a program, so the program was not run."""


MAC = sys.platform == "darwin"
TOOL = "sandbox-exec" if MAC else "bwrap"
SANDBOX = "/usr/bin/sandbox-exec"   # started from here and from nowhere else: it is part of macOS
NEEDS = "sandbox-exec" if MAC else "bubblewrap (bwrap)"
MISSING = f"{NEEDS} is not {'there' if MAC else 'installed'}, or is not let start here"


def available():
    """Can this computer seal a program? Its tool has to be there and has to be let start, which it is not everywhere:
    not inside a seal or a room, for one."""
    return shutil.which(TOOL) is not None and starts()


STARTED = []   # filled once it has started: a computer that can seal goes on being able to; one that couldn't is asked again


def starts():
    if not STARTED:
        words = [SANDBOX, "-p", "(version 1)(allow default)", "/usr/bin/true"] if MAC else ["bwrap", "--unshare-all", "--ro-bind", "/", "/", "true"]
        try:
            if subprocess.run(words, capture_output=True, timeout=20).returncode == 0:
                STARTED.append(True)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return bool(STARTED)


def quoted(path):
    """A path as the rules of sandbox-exec take it: where it really is, since a link on the way is not what is checked."""
    return '"' + os.path.realpath(path).replace("\\", "\\\\").replace('"', '\\"') + '"'


def literal(path):
    """A path as it was named, where a link on the way to it is part of its name."""
    return '"' + str(path).replace("\\", "\\\\").replace('"', '\\"') + '"'


def under(*paths):
    return " ".join(f"(subpath {quoted(path)})" for path in paths)


DATA = "/System/Volumes/Data"   # where macOS keeps what is not the system's own: every path there has this second name


def refused(*paths):
    """These paths and all under them, by each name macOS has for them."""
    return under(*paths) + " " + " ".join(f"(subpath {literal(DATA + os.path.realpath(path))})" for path in paths)


def above(*paths):
    """The folders on the way to these paths, each by itself: a program may ask whether one is there, and reads nothing in it."""
    ways = sorted({str(parent) for path in paths for form in (pathlib.Path(os.path.realpath(path)), pathlib.Path(path)) for parent in form.parents})
    return " ".join(f"(literal {literal(way)})" for way in ways)


# What every sealed program on macOS is let do, and nothing more: start programs, signal and see only those sealed with
# it, and ask what kind of computer this is. No service of the system is reached: none starts a program for it, none
# hands it a key, none shows it another program's windows or what was copied.
SEALED = """(version 1)
(deny default)
(allow process-fork)
(allow process-exec)
(allow signal (target same-sandbox))
(allow process-info* (target same-sandbox))
(allow sysctl-read)
(allow ipc-posix-sem)
(allow file-ioctl (literal "/dev/null") (literal "/dev/tty") (literal "/dev/ptmx") (regex #"^/dev/ttys[0-9]+$"))
(allow file-write-data (literal "/dev/null") (literal "/dev/zero") (literal "/dev/tty") (literal "/dev/ptmx") (literal "/dev/dtracehelper") (regex #"^/dev/ttys[0-9]+$") (regex #"^/dev/fd/[0-9]+$"))
(allow mach-lookup (global-name "com.apple.system.opendirectoryd.libinfo") (global-name "com.apple.system.opendirectoryd.membership") (global-name "com.apple.system.notification_center") (global-name "com.apple.system.logger") (global-name "com.apple.logd") (global-name "com.apple.diagnosticd"))
"""
# With a network: how names are looked up and how a certificate is checked, which on macOS are services of the system.
LOOKS_UP = """(allow mach-lookup (global-name "com.apple.dnssd.service") (global-name "com.apple.SystemConfiguration.configd") (global-name "com.apple.SystemConfiguration.DNSConfiguration") (global-name "com.apple.trustd") (global-name "com.apple.trustd.agent") (global-name "com.apple.ocspd"))
(allow network-outbound (remote unix-socket (path-literal "/private/var/run/mDNSResponder")))
(allow system-socket)
"""


# Of what the account installed under Homebrew's folder or /usr/local, the programs and what they are made of; never
# what its services keep there, their data and their settings.
INSTALLED = ("/bin", "/lib", "/opt", "/Cellar", "/Frameworks", "/share", "/etc/openssl@3", "/etc/openssl@1.1", "/etc/ca-certificates")


def python_of():
    """Where this Python is installed: a sealed program on macOS is started with the same one, wherever it lies."""
    return os.path.realpath(sys.base_prefix)


def run_mac(command, request, folder, env, host, timeout, further=None):
    with tempfile.TemporaryDirectory() as scratch:
        scratch, folder = pathlib.Path(scratch).resolve(), pathlib.Path(folder).resolve()
        (scratch / "tmp").mkdir()
        rules = SEALED + "(allow file-read-metadata)\n"   # a name can be asked for anywhere; what is read is listed
        rules += ('(allow file-read* (literal "/") (subpath "/usr") (subpath "/bin") (subpath "/sbin") (subpath "/System") (subpath "/Library/Frameworks") (subpath "/Library/Developer") (subpath "/Library/Apple")'
                  ' (subpath "/private/etc") (subpath "/private/var/db/dyld") (subpath "/private/var/db/timezone") (subpath "/private/var/select") (subpath "/dev"))\n'
                  f'(deny file-read* (subpath "/usr/local") (subpath {literal(DATA)}))\n'   # what the account installed, and the second name of everything
                  f"(allow file-read* {' '.join(f'(subpath {literal(top + part)})' for top in ('/opt/homebrew', '/usr/local') for part in INSTALLED)} {under(python_of(), folder, scratch)})\n"
                  f"(allow file-write* {under(scratch / 'tmp')})\n")
        listener, env, shut = None, dict(env or {}), threading.Event()
        shut.held = []   # every connection the door opened outward
        if host:   # the door listens at a port of this computer, and that port is the one address the program reaches
            listener = socket.socket()
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            threading.Thread(target=door, args=(listener, host, shut, further), daemon=True).start()
            env |= {name: f"http://127.0.0.1:{port}" for name in ("HTTPS_PROXY", "https_proxy")}
            rules += f'(allow network-outbound (remote ip "localhost:{port}"))\n'
        process = subprocess.Popen([SANDBOX, "-p", rules, *command], cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
                                   env={"PATH": f"{python_of()}/bin:/usr/bin:/bin", "HOME": str(scratch / "tmp"), "TMPDIR": str(scratch / "tmp"), **env})
        try:
            out, err = process.communicate(request, timeout=timeout)
            if process.returncode:
                raise subprocess.CalledProcessError(process.returncode, command, out, err)
            return out
        finally:   # what it started ends with it; a program that left its group lives on sealed, and reaches nothing: the door shuts behind it
            with contextlib.suppress(OSError):
                os.killpg(process.pid, signal.SIGKILL)
            shut.set()   # first, so that nothing more is opened; then every way out that was
            for one in list(shut.held):
                with contextlib.suppress(OSError):
                    one.shutdown(socket.SHUT_RDWR)
            process.wait()
            for pipe_ in (process.stdin, process.stdout, process.stderr):
                with contextlib.suppress(OSError):
                    pipe_.close()
            if listener:
                closed(listener)


def pipe(a, b):
    try:
        while (data := a.recv(65536)):
            b.sendall(data)
    except OSError:
        pass
    finally:
        for one in (a, b):
            try:
                one.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def door(listener, allowed, shut=None, further=None):
    """Outside the seal: accept CONNECT requests and open only the one allowed host, and the one further host where one
    is given. Once `shut` is set, nothing more is let through, whatever was still on its way."""
    allowed = [(name.lower(), port) for name, port in (allowed, *([further] if further else []))]
    def serve(inner):
        try:
            head = b""
            while b"\r\n\r\n" not in head and len(head) < 8192:
                data = inner.recv(4096)
                if not data:
                    return inner.close()
                head += data
            words = head.split(b"\r\n", 1)[0].decode("latin-1").split()
            wanted, _, wanted_port = words[1].rpartition(":") if len(words) == 3 and words[0] == "CONNECT" else ("", "", "")
            asked = (wanted.lower().strip("[]"), int(wanted_port) if wanted_port.isdigit() else -1)
            if asked not in allowed:
                inner.sendall(b"HTTP/1.1 403 Forbidden\r\n\r\n")
                return inner.close()
            if shut is not None and shut.is_set():
                return inner.close()
            outer = socket.create_connection(asked, timeout=30)
            outer.settimeout(None)
            if shut is not None:
                shut.held.append(outer)
                if shut.is_set():   # shut while this one was being opened: it is closed here, by whichever side saw it last
                    outer.close()
                    return inner.close()
            inner.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            threading.Thread(target=pipe, args=(outer, inner), daemon=True).start()
            pipe(inner, outer)
        except (OSError, ValueError):
            inner.close()
    while True:
        try:
            inner, _ = listener.accept()
        except OSError:
            return   # the listener was closed: the sealed program has ended
        threading.Thread(target=serve, args=(inner,), daemon=True).start()


def run(command, request, folder, env=None, host=None, timeout=120, further=None):
    """Run a command sealed, give it `request` on standard input, and return what it wrote. Raises on a non-zero exit or a timeout."""
    if not available():
        raise Missing(MISSING)
    if MAC:
        return run_mac(command, request, folder, env, host, timeout, further)
    with tempfile.TemporaryDirectory() as scratch:
        scratch = pathlib.Path(scratch)
        (scratch / "inside.py").write_text(INSIDE)
        (scratch / "door").mkdir()
        listener = None
        env = dict(env or {})
        if host:
            listener = socket.socket(socket.AF_UNIX)
            listener.bind(str(scratch / "door/sock"))
            listener.listen()
            threading.Thread(target=door, args=(listener, host, None, further), daemon=True).start()
            env |= {name: f"http://127.0.0.1:{DOOR_PORT}" for name in ("HTTPS_PROXY", "https_proxy")}
        sealed = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session",
                  "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/sbin", "/sbin",
                  "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
                  "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
                  "--ro-bind", str(scratch / "inside.py"), "/inside.py", "--ro-bind", str(scratch / "door"), "/door",
                  "--ro-bind", str(folder), "/work", "--chdir", "/work"]
        for path in ("/etc/ssl", "/etc/ca-certificates", "/etc/pki"):   # so a program can check who it is talking to
            if os.path.isdir(path):
                sealed += ["--ro-bind", path, path]
        try:   # the environment is handed over as one, never on the command line, where other programs could read a key
            return subprocess.run([*sealed, "python3", "/inside.py", *command], input=request, capture_output=True, timeout=timeout, check=True,
                                  env={"PATH": "/usr/bin", "HOME": "/tmp", **env}).stdout
        finally:
            if listener:
                closed(listener)


def closed(listener):
    """End a door. It is shut first: closing alone leaves the thread that waits at it waiting, and that one could later
    take a call meant for another server of this program, which was given the same number since."""
    with contextlib.suppress(OSError):
        listener.shutdown(socket.SHUT_RDWR)
    listener.close()


def through(listener, port):
    """Outside a room: join what comes through one door to that port of this computer, and to nothing else."""
    while True:
        try:
            inner, _ = listener.accept()
        except OSError:
            return   # the listener was closed: the program in the room has ended
        try:
            outer = socket.create_connection(("127.0.0.1", port), timeout=30)
            outer.settimeout(None)
        except OSError:
            inner.close()
            continue
        threading.Thread(target=pipe, args=(outer, inner), daemon=True).start()
        threading.Thread(target=pipe, args=(inner, outer), daemon=True).start()


KEPT_OUT = []   # folders no room holds, whoever starts it and whatever it is let read: the hidden cases
APART = []      # and those that hold the settings of an application apart from it, each once this program read of it


def keep_out(paths):
    """Name the folders that are there in no room of this program, each also where a link to it leads."""
    KEPT_OUT[:] = sorted({str(place) for path in paths for place in (os.path.abspath(pathlib.Path(path).expanduser()), pathlib.Path(path).expanduser().resolve())})


def apart(path):
    """Name one more folder that holds an application's settings: like the hidden cases, it is there in no room."""
    for place in (os.path.abspath(path), str(pathlib.Path(path).resolve())):
        if place not in APART:
            APART.append(place)


def copied(writes, hidden):
    """The files among `writes`, of which a room holds a copy of its own: [(its place, where it is read from)]. Only what lies below
    the home folder, and nothing of a folder no room holds, by its name or by where a link leads."""
    home = pathlib.Path(os.path.abspath(pathlib.Path.home()))
    shut = {pathlib.Path(place) for one in (*KEPT_OUT, *APART, *map(str, hidden)) for place in (os.path.abspath(one), os.path.realpath(one))}
    found = []
    for path in (pathlib.Path(os.path.abspath(pathlib.Path(path).expanduser())) for path in writes):
        real = path.resolve()
        if real.is_file() and home in path.parents and not any(one in (path, real, *path.parents, *real.parents) for one in shut):
            found.append((path, real))
    return found


@contextlib.contextmanager
def room(command, folder, reads=(), ports=(), network=False, hidden=(), writes=()):
    """The words that start `command` in a room, for as long as the block lasts. The program may change `folder` and
    what it writes in /tmp, which is gone afterwards. It reads the system's files and the files and folders in `reads`,
    and nothing else under the home folder. It reaches the ports of this computer in `ports`, each at its own number,
    and no other address; with `network`, it reaches what this computer reaches. `hidden` names more folders that are
    not there for it, and `writes` the folders of its own that it may change besides: where a program keeps its sessions.
    A file in `writes` is there as a copy, which the program may change and which is gone afterwards: a program puts a new file in the
    place of its settings, which can't be done to a single file of a room, and two at once would undo each other's.
    What it says is to be read through a pipe: macOS asks about each write, even to a file that was opened for the
    program. Raises Missing before anything starts."""
    if not available():
        raise Missing(MISSING)
    if MAC:
        with room_mac(command, folder, reads, ports, network, hidden, writes) as words:
            yield words
        return
    home, folder = pathlib.Path.home().resolve(), pathlib.Path(folder).resolve()
    python = next((path for path in ("/usr/bin/python3", shutil.which("python3")) if path and os.path.exists(path) and home not in pathlib.Path(path).resolve().parents), None)
    if python is None:   # the room's own first step is a Python outside the home folder, which is not there inside
        raise Missing("a room needs a python3 outside the home folder, and there is none")
    with tempfile.TemporaryDirectory() as scratch:
        scratch = pathlib.Path(scratch)
        (scratch / "within.py").write_text(WITHIN)
        (scratch / "door").mkdir()
        (scratch / "given").mkdir()
        given = copied(writes, hidden)
        for number, (_, real) in enumerate(given):
            shutil.copyfile(real, scratch / "given" / str(number))
        (scratch / "given.json").write_text(json.dumps([str(path) for path, _ in given]))
        listeners = []
        try:
            for port in () if network else ports:
                listener = socket.socket(socket.AF_UNIX)
                listener.bind(str(scratch / "door" / str(port)))
                listener.listen()
                listeners.append(listener)
                threading.Thread(target=through, args=(listener, port), daemon=True).start()
            words = ["bwrap", "--unshare-all", *(["--share-net"] if network else []), "--die-with-parent",
                     "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", str(home)]
            # Where a person's other things are, and where the services of this computer listen: a socket there is a way out.
            for gone in ("/run", "/root", "/mnt", "/media", "/var/log", *map(str, hidden)):
                if os.path.isdir(gone) and not os.path.islink(gone):
                    words += ["--tmpfs", gone]
            if network and os.path.isdir("/run/systemd/resolve"):   # how names are looked up, where that is kept under /run
                words += ["--ro-bind", "/run/systemd/resolve", "/run/systemd/resolve"]
            named = [path for path in (pathlib.Path(os.path.abspath(pathlib.Path(path).expanduser())) for path in reads) if path.exists()]   # at the place it was named: a link is there under its own name
            for path in named:   # first, so that one of them that holds the folder doesn't lie over it
                words += ["--ro-bind", str(path), str(path)]
            for path in (pathlib.Path(os.path.abspath(pathlib.Path(path).expanduser())) for path in writes):
                if path.is_dir():
                    words += ["--bind", str(path), str(path)]
            for gone in (*KEPT_OUT, *APART):   # after what it may read and change, so that naming a folder above them brings none of them back
                if os.path.isdir(gone) and not os.path.islink(gone):
                    words += ["--tmpfs", gone]
            words += ["--ro-bind", str(scratch), "/tmp/.nyx", "--bind", str(folder), str(folder)]
            for path in named:   # and again what lies in the folder: it can be read there and not changed
                if folder in path.resolve().parents:
                    words += ["--ro-bind", str(path), str(path)]
            yield [*words, "--chdir", str(folder), python, "/tmp/.nyx/within.py", *(() if network else map(str, ports)), "--", *command]
        finally:
            for listener in listeners:
                closed(listener)


@contextlib.contextmanager
def room_mac(command, folder, reads, ports, network, hidden, writes):
    """A room on macOS. The rules are read in order and the last one that fits decides: first the system to read and
    the home folder and what is hidden refused, then what is named, then what no room holds, then the folder itself."""
    lexical = lambda path: pathlib.Path(os.path.abspath(pathlib.Path(path).expanduser()))
    home, folder = pathlib.Path.home(), pathlib.Path(folder).resolve()
    named = [path for path in map(lexical, reads) if path.exists()]
    changed = [path for path in map(lexical, writes) if path.is_dir()]
    with tempfile.TemporaryDirectory() as scratch:
        scratch = pathlib.Path(scratch).resolve()
        (scratch / "tmp").mkdir()
        (scratch / "home").mkdir()
        for path in sorted({folder, *named, *changed}, key=lambda path: len(path.parts)):   # its home folder: one of its own, where each named thing is found under its name
            for top in {str(lexical(home)), os.path.realpath(home)}:
                if pathlib.Path(top) in path.parents:
                    link = scratch / "home" / path.relative_to(top)
                    with contextlib.suppress(OSError):   # one that lies in another named folder is there already
                        link.parent.mkdir(parents=True, exist_ok=True)
                        link.symlink_to(path)
        for path, real in copied(writes, hidden):
            own = scratch / "home" / path.relative_to(os.path.abspath(home))
            if not os.path.lexists(own):   # one that is there lies in a folder the room holds already
                own.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(real, own)
                own.chmod(0o600)
        rules = SEALED + "(allow ipc-posix-shm)\n(allow pseudo-tty)\n(allow file-read*)\n"
        # Where a person's things are, what other programs keep for a while, and other disks.
        rules += f'(deny file-read* {refused(home, "/private/tmp", "/private/var/folders", "/private/var/root", "/Volumes", *(path for path in map(str, hidden) if os.path.isdir(path)))})\n'
        for path in named:   # at its name and where that leads: a link is there under its own name
            rules += f"(allow file-read* {under(path)} (subpath {literal(path)}))\n"
        for path in changed:
            rules += f"(allow file-read* file-write* {under(path)})\n"
        gone = [path for path in (*KEPT_OUT, *APART) if os.path.isdir(path)]
        if gone:   # after what it may read and change, so that naming a folder above them brings none of them back
            rules += f"(deny file-read* file-write* {refused(*gone)})\n"
        rules += f"(allow file-read* file-write* {under(folder, scratch)})\n(allow file-read-metadata {above(folder, scratch, *named, *changed)})\n"
        inside = [path for path in named if folder in path.resolve().parents]
        if inside:   # and again what lies in the folder: it can be read there and not changed
            rules += f"(deny file-write* {under(*inside)})\n"
        if network:
            rules += LOOKS_UP + '(allow network-outbound (remote ip "*:*"))\n(allow network-bind (local ip "*:*"))\n(allow network-inbound (local ip "*:*"))\n'
        for port in () if network else ports:
            rules += f'(allow network-outbound (remote ip "localhost:{int(port)}"))\n'
        start = 'cd "$0" && HOME="$1" TMPDIR="$2" && export HOME TMPDIR && shift 2 && exec "$@"'
        yield [SANDBOX, "-p", rules, "/bin/sh", "-c", start, str(folder), str(scratch / "home"), str(scratch / "tmp"), *command]
