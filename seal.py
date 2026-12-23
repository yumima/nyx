# SPDX-License-Identifier: AGPL-3.0-only
"""Run a program sealed. See docs/DESIGN.md, section 5.

    seal.run(["python3", "connector.py"], request, folder, env={"NYX_SECRET": value}, host=("api.example.com", 443))

Inside the seal there is no home folder, an empty environment but for what is passed, the given folder
read-only at /work, one empty folder to write in at /tmp, and no network. With `host`, the only way out
is a door that opens connections to that one host and port, and to nothing else. Sealing is bubblewrap's work; without bubblewrap nothing is run, and Missing is raised
before anything starts.

    with seal.room(["agent", "--fix"], folder, reads=["~/.agent"], ports=[11435]) as words: subprocess.run(words)

A room is for a program that has work to do on this computer and can't be sealed that far: a coding engine, an
application's test commands. It sees the system's files without changing them, nothing of the home folder but what
`reads` names, one folder it may change, and no network but the ports of this computer that `ports` names.
"""
import contextlib
import os
import pathlib
import shutil
import socket
import subprocess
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
import os, socket, subprocess, sys, threading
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
sys.exit(subprocess.run(sys.argv[cut + 1:]).returncode)
'''


class Missing(Exception):
    """This computer can't seal a program, so the program was not run."""


def available():
    """Can this computer seal a program? bubblewrap has to be there and has to be let start, which it is not everywhere:
    not inside a seal or a room, for one."""
    return shutil.which("bwrap") is not None and starts()


STARTED = []   # filled once it has started: a computer that can seal goes on being able to; one that couldn't is asked again


def starts():
    if not STARTED:
        try:
            if subprocess.run(["bwrap", "--unshare-all", "--ro-bind", "/", "/", "true"], capture_output=True, timeout=20).returncode == 0:
                STARTED.append(True)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return bool(STARTED)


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


def door(listener, allowed):
    """Outside the seal: accept CONNECT requests and open only the one allowed host."""
    allowed = (allowed[0].lower(), allowed[1])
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
            if (wanted.lower().strip("[]"), int(wanted_port) if wanted_port.isdigit() else -1) != allowed:
                inner.sendall(b"HTTP/1.1 403 Forbidden\r\n\r\n")
                return inner.close()
            outer = socket.create_connection(allowed, timeout=30)
            outer.settimeout(None)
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


def run(command, request, folder, env=None, host=None, timeout=120):
    """Run a command sealed, give it `request` on standard input, and return what it wrote. Raises on a non-zero exit or a timeout."""
    if not available():
        raise Missing("bubblewrap (bwrap) is not installed, or is not let start here")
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
            threading.Thread(target=door, args=(listener, host), daemon=True).start()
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


def keep_out(paths):
    """Name the folders that are there in no room of this program, each also where a link to it leads."""
    KEPT_OUT[:] = sorted({str(place) for path in paths for place in (os.path.abspath(pathlib.Path(path).expanduser()), pathlib.Path(path).expanduser().resolve())})


@contextlib.contextmanager
def room(command, folder, reads=(), ports=(), network=False, hidden=(), writes=()):
    """The words that start `command` in a room, for as long as the block lasts. The program may change `folder` and
    what it writes in /tmp, which is gone afterwards. It reads the system's files and the files and folders in `reads`,
    and nothing else under the home folder. It reaches the ports of this computer in `ports`, each at its own number,
    and no other address; with `network`, it reaches what this computer reaches. `hidden` names more folders that are
    not there for it, and `writes` the folders of its own that it may change besides: where a program keeps its sessions. Raises Missing before anything starts."""
    if not available():
        raise Missing("bubblewrap (bwrap) is not installed, or is not let start here")
    home, folder = pathlib.Path.home().resolve(), pathlib.Path(folder).resolve()
    python = next((path for path in ("/usr/bin/python3", shutil.which("python3")) if path and os.path.exists(path) and home not in pathlib.Path(path).resolve().parents), None)
    if python is None:   # the room's own first step is a Python outside the home folder, which is not there inside
        raise Missing("a room needs a python3 outside the home folder, and there is none")
    with tempfile.TemporaryDirectory() as scratch:
        scratch = pathlib.Path(scratch)
        (scratch / "within.py").write_text(WITHIN)
        (scratch / "door").mkdir()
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
            for gone in ("/run", "/root", "/mnt", "/media", *map(str, hidden)):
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
            for gone in KEPT_OUT:   # after what it may read and change, so that naming a folder above them brings none of them back
                if os.path.isdir(gone) and not os.path.islink(gone):
                    words += ["--tmpfs", gone]
            words += ["--ro-bind", str(scratch), "/tmp/.nyx", "--bind", str(folder), str(folder)]
            for path in named:   # and again what lies in the folder: it can be read there and not changed
                if folder in path.resolve().parents:
                    words += ["--ro-bind", str(path), str(path)]
            yield [*words, "--chdir", str(folder), python, "/tmp/.nyx/within.py", *(() if network else map(str, ports)), "--", *command]
        finally:
            for listener in listeners:   # shut first: closing alone leaves the thread that waits on it waiting
                with contextlib.suppress(OSError):
                    listener.shutdown(socket.SHUT_RDWR)
                listener.close()
