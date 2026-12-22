# SPDX-License-Identifier: AGPL-3.0-only
"""Run a program sealed. See docs/DESIGN.md, section 5.

    seal.run(["python3", "connector.py"], request, folder, env={"NYX_SECRET": value}, host=("api.example.com", 443))

Inside the seal there is no home folder, an empty environment but for what is passed, the given folder
read-only at /work, one empty folder to write in at /tmp, and no network. With `host`, the only way out
is a door that opens connections to that one host and port, and to nothing else. Sealing is bubblewrap's work; without bubblewrap nothing is run, and Missing is raised
before anything starts.
"""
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


class Missing(Exception):
    """This computer can't seal a program, so the program was not run."""


def available():
    return shutil.which("bwrap") is not None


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
        raise Missing("bubblewrap (bwrap) is not installed")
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
