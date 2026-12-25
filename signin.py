# SPDX-License-Identifier: AGPL-3.0-only
"""Signing in to a service in the owner's browser, for a key that Nyx renews. See docs/DESIGN.md, section 15.

The owner opens the service's own page and allows the app there. The service then sends the browser back to this
computer with a code, which is exchanged at once for the two tokens that renewal.py keeps. For that one answer Nyx
listens at 127.0.0.1, for a few minutes: what doesn't carry the word made for this one sign-in changes nothing.
"""
import base64
import contextlib
import hashlib
import hmac
import http.server
import queue
import secrets
import threading
import time
import urllib.parse
import webbrowser

import renewal

PORT = 8917       # one fixed address: services compare it exactly with what the owner's app registered
PATH = "/nyx"
LONGEST = 300     # seconds it listens for the answer
BUSY = 30         # seconds it waits for the port, which another sign-in may hold
THANKS = "Nyx has the answer. You can close this page and go back to the terminal."


class Failed(Exception):
    """The sign-in came to nothing. Its words are Nyx's own, and hold nothing the service or a browser sent."""


def redirect():
    """Where the service sends the browser back to."""
    return f"http://127.0.0.1:{PORT}{PATH}"


def address(service, client, state, verifier):
    """The sign-in page of a service, for this one sign-in."""
    challenge = hashlib.sha256(verifier.encode())
    written = challenge.hexdigest() if service["proof"] == "hex" else base64.urlsafe_b64encode(challenge.digest()).decode().rstrip("=")
    asked = {"response_type": "code", service["client"]: client, "redirect_uri": redirect(), "scope": service["between"].join(service["rights"]),
             "state": state, "code_challenge": written, "code_challenge_method": "S256"}
    return f"{service['authorize']}?{urllib.parse.urlencode(asked, quote_via=urllib.parse.quote)}"


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_port = False   # else another program of this account could listen at the port beside it, and be given the answer

    def handle_error(self, request, client_address):
        """A browser that went away is no matter, and nothing of it is printed."""


def opened(handler):
    """A server at the one address, once its port is free."""
    until = time.monotonic() + BUSY
    while True:
        try:
            return Server(("127.0.0.1", PORT), handler)
        except OSError:
            if time.monotonic() >= until:
                raise Failed(f"port {PORT} of this computer is in use") from None
            time.sleep(0.5)


@contextlib.contextmanager
def listening(state):
    """Listen for the one answer that carries this state. Gives the queue it is put in, as ("code" or "error", its value)."""
    answers, claimed = queue.Queue(), threading.Lock()   # claimed: held for good by the first answer that fits

    class Handler(http.server.BaseHTTPRequestHandler):
        timeout = 5

        def log_message(self, *args):
            pass

        def reply(self, status, text=""):
            body = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)

        def send_error(self, *args, **more):   # what Python's own server answers to any other method and to what is no request: its words would repeat the request
            self.close_connection = True
            self.reply(404)

        def fitting(self):
            """The answer this request brings, or None when it is not the one that is waited for."""
            path, _, query = self.requestline.split()[1].partition("?")
            if path != PATH or self.headers.get_all("Host") != [f"127.0.0.1:{PORT}"]:
                return None
            found = urllib.parse.parse_qs(query, keep_blank_values=True)
            states = found.get("state", [])
            if len(states) != 1 or not hmac.compare_digest(states[0].encode(), state.encode()):
                return None
            given = [(kind, value) for kind in ("code", "error") for value in found.get(kind, [])]
            return given[0] if len(given) == 1 and given[0][1] else None

        def do_GET(self):
            answer = self.fitting()
            if answer is None or not claimed.acquire(blocking=False):
                self.reply(404)
                return
            try:
                self.reply(200, THANKS)
            finally:   # answered first: once it is in the queue, the program may end
                answers.put(answer)

    server = opened(Handler)
    try:
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        try:
            yield answers
        finally:
            server.shutdown()
    finally:
        server.server_close()


def exchanged(service, client, secret, code, verifier):
    """The tokens a code is good for: (access, refresh, ends). It is asked for once."""
    asked_at = time.time()
    try:
        status, answer = renewal.asked(service, {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect(), "code_verifier": verifier}, client, secret)
    except renewal.NotReached:
        raise Failed("the service could not be reached to finish the sign-in") from None
    except renewal.Unanswered:
        raise Failed("the service gave no answer when the sign-in was to be finished") from None
    if status != 200:
        raise Failed(f"the service did not finish the sign-in: it answered {status}")
    new = renewal.taken(answer, asked_at)
    if new is None:
        if renewal.taken(answer, asked_at, "none"):   # all of it can be used but for the one that is missing
            raise Failed("the service answered 200 and gave no refresh token")
        raise Failed("the service answered 200 with something Nyx can't read")
    if "scope" in answer:   # a service may leave it out when it gave all that was asked for (RFC 6749, 5.1)
        given = answer["scope"].replace(",", " ").split() if isinstance(answer["scope"], str) else []
        missing = [right for right in service["rights"] if right not in given]
        if missing:
            raise Failed(f"the service did not give: {', '.join(missing)}")
    return new


def sign_in(name, service, client, secret, ask, say, open=webbrowser.open, before=lambda: None):
    """Take the owner through one sign-in: a record for renewal.wrapped. Raises Failed when it came to nothing. `before` is
    called once the answer is there and before the service is asked for anything: what it raises ends the sign-in."""
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    page = address(service, client, state, verifier)
    wanted = ask("Open the sign-in page in your browser? [y/N] ").strip().lower() in ("y", "yes")
    with listening(state) as answers:
        until = time.monotonic() + LONGEST
        say("The sign-in page, to be opened in a browser on this computer:")
        say(page)
        say("Nyx waits 5 minutes for the answer.")
        def show():
            try:
                shown = open(page)
            except Exception:   # whatever a browser's program raises
                shown = False
            if not shown:
                say("No browser could be opened: open the address by hand.")
        if wanted:   # beside the wait: some browsers' programs return only when they are closed
            threading.Thread(target=show, daemon=True).start()
        try:
            kind, value = answers.get(timeout=max(0, until - time.monotonic()))
        except queue.Empty:
            raise Failed("no answer came within 5 minutes") from None
    if kind == "error":
        raise Failed("the sign-in was not allowed at the service")
    before()
    access, refresh, ends = exchanged(service, client, secret, value, verifier)
    return {"service": name, "client": client, "secret": secret, "access": access, "refresh": refresh, "ends": ends, "why": ""}
