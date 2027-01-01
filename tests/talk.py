# SPDX-License-Identifier: AGPL-3.0-only
"""Talk with a chief in Nyx's real window, with real keys, and tell what the page did meanwhile. python3 tests/talk.py <this folder> <address> <folder for photographs and signals>
Run by tests/test_chat_in_the_window.py, on a screen nobody sees. Every line it prints is one JSON object: what was seen at that moment."""
import ctypes, json, pathlib, sys, time
sys.path.insert(0, sys.argv[1]); import desktop
Gdk, GLib, Gtk, WebKit2 = desktop.toolkit()
url, out = sys.argv[2], pathlib.Path(sys.argv[3]); out.mkdir(parents=True, exist_ok=True); url, _, door = url.partition("#"); opens = "/".join(url.split("/")[:3]) + "/?door=" + door   # the address that lets the window in
x11, xtst = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXtst.so.6"); x11.XOpenDisplay.restype = ctypes.c_void_p; scr = ctypes.c_void_p(x11.XOpenDisplay(None))
SEES = r'''(() => { const talk = document.querySelector("iframe").contentDocument, box = document.querySelector("form.ask textarea"), said = document.querySelector(".mid > .said"), top = talk.querySelector(".turn"), roll = talk.scrollingElement;
return JSON.stringify({page: window.marked === 1, frame: talk.marked === 1, field: box.value, locked: box.readOnly, said: said ? said.innerText : "", turns: talk.querySelectorAll(".turn").length, top: top ? top.innerText : "", bold: top ? top.querySelectorAll(".theirs b").length : 0,
  links: [...talk.querySelectorAll(".theirs a")].map(one => one.getAttribute("href")), line: box.nextElementSibling.innerText, side: document.querySelector(".side").innerText.slice(0, 400), last: talk.body.innerText.slice(-300), wide: talk.documentElement.scrollWidth > roll.clientWidth}); })()'''
def spin(sec):
    end = time.monotonic() + sec
    while time.monotonic() < end:
        while Gtk.events_pending(): Gtk.main_iteration()
        time.sleep(.004)
def js(view, words):
    got = []; view.evaluate_javascript(words, -1, None, None, None, lambda v, r: got.append(v.evaluate_javascript_finish(r))); end = time.monotonic() + 8
    while not got and time.monotonic() < end: spin(.01)
    return got[0].to_string() if got else "null"
def key(view, name):
    code = x11.XKeysymToKeycode(scr, x11.XStringToKeysym(name.encode()))
    for down in (1, 0): xtst.XTestFakeKeyEvent(scr, code, down, 10)
    x11.XFlush(scr); spin(.03)
def write(view, words):
    for one in words: key(view, {" ": "space", "?": "question"}.get(one, one))
def sees(view, name, until=lambda now: True, most=15):
    """Look until it is so; the last look, with how often the text at the top was another one on the way."""
    end, grew, before = time.monotonic() + most, 0, None
    while True:
        now = json.loads(js(view, SEES)); grew += before is not None and now["top"] != before; before = now["top"]
        if until(now) or time.monotonic() > end: break
        spin(.05)
    spin(.2); g = view.get_window(); Gdk.pixbuf_get_from_window(g, 0, 0, g.get_width(), g.get_height()).savev(str(out / f"{name}.png"), "png", [], [])
    print(json.dumps({"at": name, "so": bool(until(now)), "grew": grew, **now}), flush=True); return now
WATCH = r'''(() => { const talk = document.querySelector("iframe").contentDocument, was = {}; window.moves = {step: 0, steps: 0, down: 0, off: 0, wrong: 0};
const look = now => { const top = talk.querySelector(".turn"), all = top && top.querySelector(".theirs"), old = talk.querySelectorAll(".turn")[1], roll = talk.querySelector(".turns"), y = old ? old.getBoundingClientRect().top : 0, long = all ? all.textContent.length : 0;
  if (top && top.id && top.id === was.id) { const step = long - was.long; if (step) moves.steps++; if (now - was.now < 50) moves.step = Math.max(moves.step, step); if (step < 0) { moves.wrong++; moves.less = [was.text.slice(-60), all ? all.textContent.slice(-60) : null, step, top.innerText.slice(-40)]; } if (old) moves.down = Math.max(moves.down, y - was.y); moves.off = Math.max(moves.off, Math.abs(roll.scrollTop)); }
  Object.assign(was, {id: top && !top.innerText.includes("Waiting") && top.id, long, y, now, text: all ? all.textContent : ""}); requestAnimationFrame(look); }; look(performance.now()); return 1; })()'''
def talk(view):
    js(view, 'window.marked = 1; document.querySelector("iframe").contentDocument.marked = 1; 1'); js(view, 'document.querySelector("form.ask textarea").focus(); 1')
    write(view, "how is it"); key(view, "Return")
    sees(view, "sent", lambda now: "how is it" in now["top"] and "Sending" in now["top"] or "Answering" in now["top"])
    sees(view, "begun", lambda now: "Two things" in now["top"]); (out / "more").touch()
    sees(view, "grows", lambda now: "second" in now["top"])
    js(view, WATCH); write(view, "and then"); key(view, "Return")   # while it answers
    sees(view, "waits", lambda now: "Waiting" in now["top"]); (out / "end").touch()
    sees(view, "ended", lambda now: "Waiting" not in now["top"] and "Answering" not in now["top"] and "and then" in now["top"], 25)
    print(json.dumps({"at": "moves", **json.loads(js(view, "JSON.stringify(window.moves)"))}), flush=True)
    up = js(view, """(() => { const roll = inside().querySelector(".turns"), before = roll.scrollHeight, more = roll.ownerDocument.createElement("div"); more.className = "turn"; more.style.height = "120px"; roll.scrollTop = -200; held(() => roll.prepend(more)); return JSON.stringify({top: roll.scrollTop, grew: roll.scrollHeight - before}); })()""")
    print(json.dumps({"at": "up", **json.loads(up)}), flush=True)
    (out / "stop").touch(); spin(1); write(view, "once more"); key(view, "Return")
    sees(view, "refused", lambda now: "stopped" in now["said"]); (out / "changes").touch()
    sees(view, "after", lambda now: "a new one here" in now["side"], 25)   # the page looked for itself meanwhile
def begin():
    window = next(one for one in Gtk.Window.list_toplevels() if hasattr(one.get_child(), "get_uri")); view = window.get_child()
    if view.is_loading() or not (view.get_uri() or "").startswith(url): return True
    if "/chief" not in view.get_uri(): view.load_uri(url + "/chief?only=example"); return True   # let in by the address that opens, then to the chief
    try: spin(.8); talk(view)
    except Exception as error: print(json.dumps({"at": "broke", "so": False, "why": repr(error)}), flush=True)
    __import__("os")._exit(0)
GLib.timeout_add(500, begin); desktop.web_view(opens, out / "profile", None)
