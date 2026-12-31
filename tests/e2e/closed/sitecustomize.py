# SPDX-License-Identifier: AGPL-3.0-only
"""Read by each Python program that is started with this folder in PYTHONPATH, before anything else: it closes the
world around Nyx and changes nothing of Nyx itself. An address that has a stand-in leads there, by the same name and
with a certificate of the tests' own; any other address outside this computer is refused, and written down."""
import json
import os
import socket
import subprocess
import threading
import time

STANDS = json.loads(os.environ.get("NYX_E2E_STANDS", "{}"))   # host -> the stand-in's port on this computer
STRAYS, TRUST = os.environ.get("NYX_E2E_STRAYS"), os.environ.get("SSL_CERT_FILE")
create, connect, sendall, Popen = socket.create_connection, socket.socket.connect, socket.socket.sendall, subprocess.Popen
SHUT = b"HTTP/1.1 403 Forbidden\r\n\r\n"   # what the seal's door says to a sealed program that asks for another address than its own


def refused(host, port):
    with open(STRAYS, "a") as strays:
        strays.write(f"{host}:{port}\n")
    raise ConnectionRefusedError(f"the closed world has no stand-in for {host}")


def to_stand_in(address, *given, **named):
    host, port = address[:2]
    if host in STANDS:
        address = ("127.0.0.1", STANDS[host])
    elif host not in ("127.0.0.1", "localhost", "::1"):
        refused(host, port)
    return create(address, *given, **named)


def near(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6) and address[0] not in ("127.0.0.1", "localhost", "::1"):
        refused(*address[:2])
    return connect(self, address)


def said(self, data, *given):
    if data == SHUT:
        with open(STRAYS, "a") as strays:
            strays.write("a sealed program asked for an address that is not its own\n")
    return sendall(self, data, *given)


class Sealed(Popen):
    """A sealed program sees the tests' certificate beside this computer's own; its room is otherwise the one Nyx made."""
    def __init__(self, words, *given, **named):
        if isinstance(words, (list, tuple)) and words and os.path.basename(str(words[0])) == "bwrap" and TRUST:
            words = [words[0], "--ro-bind", TRUST, "/stand-ins.pem", "--setenv", "SSL_CERT_FILE", "/stand-ins.pem", *words[1:]]
        super().__init__(words, *given, **named)


def ends_with(test, look=time.sleep):
    """A program of the closed world ends once the test that made this world is gone: one that was killed cleans nothing up, and what it started is in sessions of its own."""
    while True:
        look(1)
        try:
            os.kill(test, 0)
        except ProcessLookupError:
            os._exit(1)
        except OSError:
            pass


test, _, numbers = os.environ.get("NYX_E2E_TEST", "").partition(" ")
if test and os.readlink("/proc/self/ns/pid") == numbers:   # in a sealed room processes have numbers of their own, and it ends with who made it
    threading.Thread(target=ends_with, args=(int(test),), daemon=True).start()
if os.environ.get("NYX_E2E_SOON"):   # a test that would wait minutes for Nyx's own pauses: each is a second at most, and what follows it is the same
    sleep = time.sleep
    time.sleep = lambda seconds: sleep(min(seconds, 1))
if STRAYS:
    socket.create_connection, socket.socket.connect, socket.socket.sendall, subprocess.Popen = to_stand_in, near, said, Sealed
