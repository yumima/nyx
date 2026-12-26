# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for the server letters are sent through, over SMTP (RFC 5321, with AUTH of RFC 4954) and TLS: the mailbox's own
account signs in to it. It keeps every command it got and each letter it took, and can break off before it says that it took one."""
import base64, re, stand_mail


class Stand:
    host = "smtp.example.com"
    def __init__(self):
        self.account, self.password, self.asked, self.letters = stand_mail.ACCOUNT, stand_mail.PASSWORD, [], []   # asked: (the command, what followed it)
        self.away = False
        self.cut = False   # after a letter's last line the connection is closed with no answer, the letter taken
    def listen(self, certificate, key, after): return stand_mail.listen(self.talk, certificate, key, after)
    def talk(self, read, write):
        def say(*lines): write("".join(f"{line}\r\n" for line in lines).encode())
        signed, sender, to = False, None, []
        if self.away: return   # the call is taken, and nobody speaks
        say(f"220 {self.host} ESMTP ready")
        while line := read():
            name, _, rest = line.decode().rstrip("\r\n").partition(" ")
            name = name.upper(); self.asked.append((name, rest))
            if name == "EHLO": say(f"250-{self.host}", "250-SIZE 35882577", "250-8BITMIME", "250 AUTH PLAIN")
            elif name == "QUIT": say("221 bye"); return
            elif name == "RSET": sender, to = None, []; say("250 done")
            elif name == "AUTH":
                signed = rest == "PLAIN " + base64.b64encode(f"\0{self.account}\0{self.password}".encode()).decode()
                say("235 signed in" if signed else "535 5.7.8 Authentication credentials invalid")
            elif not signed: say("530 5.7.0 Authentication required")
            elif name == "MAIL" and sender is None and (found := re.match(r"FROM:<([^<>]+)>", rest, re.I)): sender = found[1]; say("250 done")
            elif name == "RCPT" and sender and (found := re.match(r"TO:<([^<>]+)>", rest, re.I)): to.append(found[1]); say("250 done")
            elif name == "DATA" and to:
                say("354 go on"); lines = []
                while (line := read()) != b".\r\n":
                    if not line: return   # it broke off in the middle: no letter
                    lines.append(line.removeprefix(b"."))
                self.letters.append({"from": sender, "to": to, "data": b"".join(lines)}); sender, to = None, []
                if self.cut: return
                say("250 taken")
            else: say("503 not known, or not now")
