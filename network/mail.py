# SPDX-License-Identifier: AGPL-3.0-only
"""A mailbox, through the mail server's own protocols and the account's own sign-in.

Its key is the account and its password as one value, `<account>:<password>`, so no address stands in the application's settings.
As a source: location imaps://<server>/<mailbox>, such as imaps://imap.example.com/INBOX. Each letter of the last two
weeks is one item, and its text names who wrote it and the letter it is, for a reply. Nothing in the mailbox is changed or marked.
As an output: location smtps://<server>. Letters are sent from the account, which is an address. An effect is
{"to": ..., "subject": ..., "text": ..., "reply_to": "<the letter's Message-ID>"}; reply_to may be left out.
A letter that was sent can't be asked after or taken back: find answers that it can't be told, and undo that it isn't done.
`check` signs in to the server of the location, says which account that is, and reads or sends nothing.
"""
import datetime
import email
import email.message
import email.policy
import email.utils
import imaplib
import os
import re
import smtplib
import socket
import urllib.parse

import common

DAYS, SEEN, LARGEST = 14, 50, 1_000_000   # how far back letters are read, how many at most, and the bytes of one that is read whole


def tunnel(host, port):
    """A connection to the one host this connector may reach: through the door of its seal, where it is sealed."""
    door = urllib.parse.urlsplit(os.environ.get("HTTPS_PROXY", ""))
    if not door.hostname:
        return socket.create_connection((host, port), timeout=60)
    made = socket.create_connection((door.hostname, door.port), timeout=60)
    made.sendall(f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode())
    head = b""
    while b"\r\n\r\n" not in head:
        data = made.recv(4096)
        if not data or len(head) > 8192:
            raise SystemExit("the door gave no answer")
        head += data
    if head.split(b"\r\n", 1)[0].split()[1:2] != [b"200"]:
        raise SystemExit("this connector reaches the host of its location and no other")
    return made


class Mailbox(imaplib.IMAP4_SSL):
    def _create_socket(self, timeout):
        return self.ssl_context.wrap_socket(tunnel(self.host, self.port), server_hostname=self.host)


class Post(smtplib.SMTP_SSL):
    def _get_socket(self, host, port, timeout):
        return self.context.wrap_socket(tunnel(host, port), server_hostname=self._host)


def place(location, port):
    """The server and its port, the mailbox named, and the account with its password."""
    parts = urllib.parse.urlsplit(location)
    account, _, password = common.key().partition(":")
    if not account or not password:
        raise SystemExit("the key of a mailbox is <account>:<password>")
    return parts.hostname, parts.port or port, urllib.parse.unquote(parts.path.strip("/")), account, password


def letter(data):
    """One letter as an item: who wrote it, its subject, the letter it is, and its words."""
    one = email.message_from_bytes(data, policy=email.policy.default)
    def header(name):
        try:
            return str(one[name] or "").strip()
        except Exception:   # a header written wrongly is no reason to lose the letter
            return ""
    try:
        body = one.get_body(preferencelist=("plain", "html"))
        words = body.get_content() if body is not None else ""
        words = common.plain(words) if body is not None and body.get_content_type() == "text/html" else words.strip()
    except Exception:   # a letter that names a writing nobody knows, or is broken, is read as far as it can be
        words = data.partition(b"\r\n\r\n")[2].decode("utf-8", "replace").strip()
    name = header("Message-ID") or common.digest(data)
    return {"id": common.digest(name), "at": header("Date"), "text": f"letter {name} from {header('From')}\nsubject: {header('Subject')}\n\n{words}"[:20_000]}


def fetched(box, number):
    """One letter's bytes: whole when it is small, and only its head, with a word on its size, when it is not."""
    size = re.search(rb"RFC822\.SIZE (\d+)", b" ".join(part if isinstance(part, bytes) else part[0] for part in box.fetch(number, "(RFC822.SIZE)")[1]))
    if size and int(size.group(1)) > LARGEST:
        return box.fetch(number, "(BODY.PEEK[HEADER])")[1][0][1].rstrip() + f"\r\n\r\n(a letter of {int(size.group(1))} bytes; only its head was read)".encode()
    return box.fetch(number, "(BODY.PEEK[])")[1][0][1]


def read(request, connect=Mailbox):
    host, port, mailbox, account, password = place(request["location"], 993)
    box = connect(host, port)
    try:
        box.login(account, password)
        box.select(mailbox or "INBOX", readonly=True)
        since = (datetime.date.today() - datetime.timedelta(days=DAYS)).strftime("%d-%b-%Y")
        numbers = box.search(None, "SINCE", since)[1][0].split()[-SEEN:]
        return {"items": [letter(fetched(box, number)) for number in numbers]}
    finally:
        box.logout()


ONE = re.compile(r"""[ \t]*(?:(?:"(?:[^"\\\r\n]|\\[^\r\n])*"|[^"@<>,;\r\n]*)[ \t]*<[^\s"@<>,;]+@[^\s"@<>,;]+>|[^\s"@<>,;]+@[^\s"@<>,;]+)[ \t]*""")   # one address, alone or after a name


def written(request, sender):
    """The letter an effect is, as it is sent."""
    content = request["content"]
    if not isinstance(content.get("to"), str) or not ONE.fullmatch(content["to"]):
        raise common.Unfit("a letter goes to one address")
    one = email.message.EmailMessage()
    one["From"], one["To"], one["Subject"] = sender, content["to"].strip(), " ".join(str(content.get("subject") or "").split()) or "(no subject)"
    one["Date"] = email.utils.formatdate(localtime=True)
    one["Message-ID"] = f"<{request['id']}@{sender.rsplit('@', 1)[-1]}>"
    if content.get("reply_to"):
        one["In-Reply-To"] = one["References"] = " ".join(str(content["reply_to"]).split())
    one.set_content(common.words(content))
    return one


def act(request, connect=Post):
    host, port, _, account, password = place(request["location"], 465)
    if "@" not in account:
        raise common.Unfit("letters are sent from the account, which is an address")
    one = written(request, account)
    with connect(host, port) as post:
        post.login(account, password)
        post.send_message(one)
    return {"done": True, "ref": f"mail:{one['Message-ID']} to {one['To']}", "undo": None}


def find(request):
    return {}   # a mail server is not asked whether a letter went out


def undo(request):
    return {"done": False}   # and a letter that went out stays out


def check(request, mailbox=Mailbox, post=Post):
    sends = urllib.parse.urlsplit(request["location"]).scheme == "smtps"
    host, port, _, account, password = place(request["location"], 465 if sends else 993)
    if sends:
        with post(host, port) as server:
            server.login(account, password)
    else:
        box = mailbox(host, port)
        try:
            box.login(account, password)
        finally:
            box.logout()
    return {"as": account}


if __name__ == "__main__":
    common.serve(read=read, act=act, find=find, undo=undo, check=check)
