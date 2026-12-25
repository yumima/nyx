# SPDX-License-Identifier: AGPL-3.0-only
"""A server that speaks the Model Context Protocol over HTTP: one of its tools is called, to read what it answers or to carry out an effect.

Location: the server's https address. The table of the source or the output names the tool, `tool = "…"`, and what it is
called with, `arguments = { … }`. Its key, when it names one, is sent as a bearer token.

As a source, the tool is called and its answer read: each text is one item; a text that is a JSON list is one item for
each entry. Which tool is called is the application's to say, and one that changes something does not belong in a source.

As an output, an effect's content is the tool's arguments, beside those the settings fix, which it can't give. The tool
is looked up first, and then called once. `check` lists the server's tools, says which arguments the tool takes and
needs, and calls none.

It is certain that nothing happened when something failed before the call, when the arguments don't fit the tool, and
when the server answers the call with a JSON-RPC error that says the request itself was refused (REFUSED). Every other
failure of the call is unknown: a tool that answers with an error, another JSON-RPC error, an HTTP status without one of
those errors, a timeout, a broken connection. There is no `find` and no `undo`: the protocol has no general way to do either.
"""
import contextlib
import json
import urllib.error
import urllib.request

import common

VERSION = "2025-06-18"   # the protocol as this connector speaks it; a server answers with the one it speaks
# Pages of tools looked at; the id of the call; the seconds an effect waits for each step before the call, for the call,
# and for the session's end. Together they stay below the 120 the seal gives.
PAGES, CALL, OPENING, CALLING, ENDING = 3, 100, 10, 40, 5
REFUSED = (-32601, -32602)   # JSON-RPC errors that say the request itself was refused, before a tool ran


def post(url, message, session=None, version=None, wait=None):
    """One message to the server. Returns (its answer to a request, or None for a notice; the session it names)."""
    headers = {"User-Agent": "nyx-connector", "Content-Type": "application/json", "Accept": "application/json, text/event-stream", **common.bearer(),
               **({"Mcp-Session-Id": session} if session else {}), **({"MCP-Protocol-Version": version} if version else {})}
    request = urllib.request.Request(url, data=json.dumps(message).encode(), method="POST", headers=headers)
    with urllib.request.urlopen(request, timeout=wait or common.wait) as answer:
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


@contextlib.contextmanager
def opened(url, wait=None):
    """A session with the server, ended afterwards: what sends one request in it and returns the answer."""
    told, session = post(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                               "params": {"protocolVersion": VERSION, "capabilities": {}, "clientInfo": {"name": "nyx", "version": "1"}}}, wait=wait)
    version = str(told["result"].get("protocolVersion") or VERSION)
    try:
        post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, session, version, wait)
        yield lambda id, method, params, wait=wait: post(url, {"jsonrpc": "2.0", "id": id, "method": method, "params": params}, session, version, wait)[0]
    finally:
        if session:   # the session is ended; a server that keeps none says so, and that is no failure
            with contextlib.suppress(Exception):
                urllib.request.urlopen(urllib.request.Request(url, method="DELETE", headers={"User-Agent": "nyx-connector", **common.bearer(), "Mcp-Session-Id": session, "MCP-Protocol-Version": version}), timeout=ENDING).close()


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
    with opened(request["location"]) as say:
        answer = say(2, "tools/call", {"name": request["tool"], "arguments": request.get("arguments") or {}})
    result = answer["result"]   # an answer that is an error has none, and the program ends with it: unknown, to Nyx
    if result.get("isError"):
        raise SystemExit("the tool answered with an error")
    texts = [block["text"] for block in result.get("content", []) if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)]
    return {"items": [one for text in texts for one in items(text)]}


def takes(say, name):
    """The arguments the tool of this name takes, and those it needs; None when the server has no such tool."""
    cursor = None
    for page in range(PAGES):
        listed = say(2 + page, "tools/list", {"cursor": cursor} if cursor else {})["result"]
        for tool in listed.get("tools") or []:
            if not isinstance(tool, dict) or tool.get("name") != name:
                continue
            schema = tool.get("inputSchema")
            known, needed = (schema.get("properties", {}), schema.get("required", [])) if isinstance(schema, dict) else (None, None)
            if not isinstance(known, dict) or not isinstance(needed, list) or not all(isinstance(one, str) for one in needed):
                raise common.Unfit("the server doesn't say which arguments the tool takes")
            return list(known), needed
        cursor = listed.get("nextCursor")
        if not cursor:
            return None
    raise common.Unfit(f"the server lists more than {PAGES} pages of tools, and the tool is not among those")


def named(names):
    """The first few of these names, fit to be shown: a proposal or the server wrote them."""
    return ", ".join("".join(mark for mark in name if mark.isprintable())[:40] for name in sorted(names)[:5])


def check(request):
    """Whether the server has the tool, and which arguments it takes and needs. No tool is called."""
    with opened(request["location"], OPENING) as say:
        found = takes(say, request["tool"])
    return {"there": False} if found is None else {"there": True, "takes": found[0], "needs": found[1]}


def called(say, params):
    """The one call that carries out an effect; its answer, also when a JSON-RPC error comes with an HTTP status that is a failure."""
    try:
        return say(CALL, "tools/call", params, CALLING)
    except urllib.error.HTTPError as error:
        answer = None
        with contextlib.suppress(Exception):
            answer = json.loads(error.read(common.MOST))
        if isinstance(answer, dict) and answer.get("id") == CALL and isinstance(answer.get("error"), dict):
            return answer
        raise


def act(request):
    content, fixed = request["content"], request.get("arguments") or {}
    if both := set(content) & set(fixed):
        raise common.Unfit(f"the settings fix these arguments, and a proposal can't give them: {named(both)}")
    sent = {**content, **fixed}
    with contextlib.ExitStack() as stack:
        with common.before(common.bearer()):
            say = stack.enter_context(opened(request["location"], OPENING))
            found = takes(say, request["tool"])
            if found is None:
                raise common.Unfit("the server has no tool of the name the settings give", True)
            known, needed = found
            if missing := set(needed) - set(sent):
                raise common.Unfit(f"the tool needs these arguments, and they are not given: {named(missing)}")
            if unknown := set(sent) - set(known):
                raise common.Unfit(f"the tool doesn't know these arguments: {named(unknown)}")
        answer = called(say, {"name": request["tool"], "arguments": sent})   # sent once, and never again
    error, result = answer.get("error"), answer.get("result")
    if isinstance(error, dict) and error.get("code") in REFUSED:   # the server's own message is left out: it can hold what was sent
        raise common.Unfit(f"the server refused the request before the tool ran: error {error['code']}")
    if not isinstance(result, dict):
        raise SystemExit("the server answered with an error, and not one that says the tool did not run")
    if result.get("isError", False) is not False:   # ending like this makes the outcome unknown to Nyx
        raise SystemExit("the tool answered with an error, which does not say that nothing happened")
    root, path = common.root(request["location"])
    return {"done": True, "ref": f"{root}{path}#{request['tool']}"}


common.serve(read=read, act=act, check=check)
