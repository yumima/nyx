# SPDX-License-Identifier: AGPL-3.0-only
"""A server that speaks the Model Context Protocol over HTTP, as a source: one of its tools is called, and what it answers is read.

Location: the server's https address. The source's table names the tool, `tool = "…"`, and what it is called with,
`arguments = { … }`. Each text the tool answers with is one item; a text that is a JSON list is one item for each
entry. The source's key, when it names one, is sent as a bearer token. A source is only read: which tool is called is
the application's to say, and one that changes something does not belong in a source.
"""
import contextlib
import json
import urllib.request

import common

VERSION = "2025-06-18"   # the protocol as this connector speaks it; a server answers with the one it speaks


def post(url, message, session=None, version=None):
    """One message to the server. Returns (its answer to a request, or None for a notice; the session it names)."""
    headers = {"User-Agent": "nyx-connector", "Content-Type": "application/json", "Accept": "application/json, text/event-stream", **common.bearer(),
               **({"Mcp-Session-Id": session} if session else {}), **({"MCP-Protocol-Version": version} if version else {})}
    request = urllib.request.Request(url, data=json.dumps(message).encode(), method="POST", headers=headers)
    with urllib.request.urlopen(request, timeout=60) as answer:
        session = answer.headers.get("Mcp-Session-Id") or session
        if "id" not in message:
            return None, session
        if "text/event-stream" not in (answer.headers.get("Content-Type") or ""):
            return json.loads(answer.read(common.MOST)), session
        said, read = [], 0
        for line in answer:   # a stream of events: the answer is the one that carries this request's id
            read += len(line)
            line = line.decode("utf-8", "replace").rstrip("\r\n")
            if line.startswith("data:"):
                said.append(line[5:].removeprefix(" "))
            elif not line and said:
                with contextlib.suppress(ValueError):
                    found = json.loads("\n".join(said))
                    if isinstance(found, dict) and found.get("id") == message["id"]:
                        return found, session
                said = []
            if read > common.MOST:
                break
    raise ValueError("the server gave no answer to the request")


def items(text):
    """What one text of a tool's answer holds: each entry of a JSON list, or the text itself."""
    try:
        listed = json.loads(text)
    except ValueError:
        listed = None
    for one in listed if isinstance(listed, list) else [text]:
        words = one if isinstance(one, str) else json.dumps(one, ensure_ascii=False, sort_keys=True)
        name = f"{one['id']}@" if isinstance(one, dict) and isinstance(one.get("id"), (str, int)) and not isinstance(one.get("id"), bool) else ""
        yield {"id": name + common.digest(words), "text": words[:20_000]}


def read(request):
    url = request["location"]
    told, session = post(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                               "params": {"protocolVersion": VERSION, "capabilities": {}, "clientInfo": {"name": "nyx", "version": "1"}}})
    version = str(told["result"].get("protocolVersion") or VERSION)
    try:
        post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, session, version)
        answer, _ = post(url, {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": request["tool"], "arguments": request.get("arguments") or {}}}, session, version)
    finally:
        if session:   # the session is ended; a server that keeps none says so, and that is no failure
            with contextlib.suppress(Exception):
                urllib.request.urlopen(urllib.request.Request(url, method="DELETE", headers={"User-Agent": "nyx-connector", **common.bearer(), "Mcp-Session-Id": session, "MCP-Protocol-Version": version}), timeout=20).close()
    result = answer["result"]   # an answer that is an error has none, and the program ends with it: unknown, to Nyx
    if result.get("isError"):
        raise SystemExit("the tool answered with an error")
    texts = [block["text"] for block in result.get("content", []) if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)]
    return {"items": [one for text in texts for one in items(text)]}


common.serve(read=read)
