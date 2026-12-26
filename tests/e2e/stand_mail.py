# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for the server a mailbox is read from, over IMAP (RFC 3501) and TLS: it has one account with one mailbox, and
marks a letter as read where a real one would. It has no command that changes a letter, and keeps every command it got."""
import datetime, re, shlex, socketserver, ssl, sys, threading

ACCOUNT, PASSWORD = "support@example.com", "mail-password-e2e"   # one sign-in, at this server and at the one that sends


def listen(talk, certificate, key, after):
    """A TLS server at a free port of this computer, which it returns. talk(read, write) holds one connection's whole talk: read gives a line, b"" once the other side is gone."""
    class Server(socketserver.ThreadingTCPServer):
        daemon_threads = True
        def handle_error(self, request, address):
            if not isinstance(sys.exception(), OSError): super().handle_error(request, address)   # one that went away is no fault of the stand-in
    class Handler(socketserver.StreamRequestHandler):
        def handle(self): self.request.do_handshake(); talk(self.rfile.readline, self.wfile.write)
    server = Server(("127.0.0.1", 0), Handler); after(server.server_close)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); context.load_cert_chain(certificate, key)
    server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start(); after(server.shutdown)
    return server.server_address[1]


class Stand:
    host = "imap.example.com"
    def __init__(self):
        self.account, self.password, self.asked, self.letters = ACCOUNT, PASSWORD, [], []   # asked: (the command, what followed it)
    def listen(self, certificate, key, after): return listen(self.talk, certificate, key, after)
    def arrives(self, data, days_ago=0):
        self.letters.append({"data": data, "at": datetime.date.today() - datetime.timedelta(days=days_ago), "seen": False})
    def talk(self, read, write):
        def say(*lines): write("".join(f"{line}\r\n" for line in lines).encode())
        signed, opened = False, None
        say("* OK IMAP4rev1 ready")
        while line := read():
            tag, name, rest = (*line.decode().rstrip("\r\n").split(" ", 2), "", "")[:3]
            name = name.upper(); self.asked.append((name, rest))
            if name == "CAPABILITY": say("* CAPABILITY IMAP4rev1 AUTH=PLAIN", f"{tag} OK done")
            elif name == "LOGOUT": say("* BYE", f"{tag} OK done"); return
            elif name == "LOGIN" and not signed:
                signed = shlex.split(rest) == [self.account, self.password]
                say(f"{tag} OK signed in" if signed else f"{tag} NO [AUTHENTICATIONFAILED] Invalid credentials")
            elif name in ("SELECT", "EXAMINE") and signed:
                opened = name if shlex.split(rest)[0].upper() == "INBOX" else None
                if opened: say(f"* {len(self.letters)} EXISTS", "* 0 RECENT", "* FLAGS (\\Seen)", "* OK [UIDVALIDITY 1]", f"{tag} OK [{'READ-ONLY' if name == 'EXAMINE' else 'READ-WRITE'}] done")
                else: say(f"{tag} NO [NONEXISTENT] no such mailbox")
            elif name == "SEARCH" and opened and (since := re.fullmatch(r"SINCE (\d{1,2}-[A-Z][a-z]{2}-\d{4})", rest)):
                day = datetime.datetime.strptime(since[1], "%d-%b-%Y").date()
                say(" ".join(["* SEARCH", *(str(number) for number, one in enumerate(self.letters, 1) if one["at"] >= day)]), f"{tag} OK done")
            elif name == "FETCH" and opened and (part := re.fullmatch(r"(\d+) \((?:(RFC822\.SIZE)|BODY(\.PEEK)?\[(HEADER)?\])\)", rest)) and 1 <= int(part[1]) <= len(self.letters):
                one = self.letters[int(part[1]) - 1]
                if part[2]: say(f"* {part[1]} FETCH (RFC822.SIZE {len(one['data'])})")
                else:
                    if not part[3] and opened == "SELECT": one["seen"] = True   # RFC 3501, 6.4.5: only PEEK, or a mailbox opened to be read alone, leaves a letter unread
                    data = one["data"].partition(b"\r\n\r\n")[0] + b"\r\n\r\n" if part[4] else one["data"]
                    write(f"* {part[1]} FETCH (BODY[{part[4] or ''}] {{{len(data)}}}\r\n".encode() + data + b")\r\n")
                say(f"{tag} OK done")
            else: say(f"{tag} BAD not known, or not now")
