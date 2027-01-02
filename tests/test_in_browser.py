# SPDX-License-Identifier: AGPL-3.0-only
"""What the script of the page does, in a real browser: the list of commands under the arrows, a page that shows what is new by
itself, and words that ask for a yes. The browser has no window, a folder of its own and is spoken to through two pipes; where none can be started this is skipped."""
import http.server, json, os, pathlib, select, shutil, signal, subprocess, sys, tempfile, threading, time, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import desktop, ops, run, service, ui, version
from test_page_reads_once import Kept

BROWSER = next((found for found in map(shutil.which, desktop.BROWSERS) if found), None)
WAIT = 20   # seconds for anything to come


class Tab:
    """One page of a browser that has no window."""
    def __init__(self, folder):
        ours, self.write = os.pipe(); self.read, theirs = os.pipe(); self.last, self.rest = 0, b""
        def pipes():   # the browser reads 3 and writes 4
            one, two = os.dup(ours), os.dup(theirs); os.dup2(one, 3); os.dup2(two, 4)
        self.program = subprocess.Popen([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-background-networking", "--password-store=basic", "--remote-debugging-pipe", f"--user-data-dir={folder}", "about:blank"],
                                        preexec_fn=pipes, close_fds=False, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(ours); os.close(theirs); self.session = None
        target = self.say("Target.createTarget", within=120, url="about:blank")["targetId"]; self.session = self.say("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
    def say(self, method, within=0, **params):
        """Ask the browser. `within`: seconds it may take in place of WAIT, for the first word, which waits until a busy computer has started it."""
        self.last += 1; os.write(self.write, json.dumps({"id": self.last, "method": method, "params": params} | ({"sessionId": self.session} if self.session else {})).encode() + b"\0"); end = time.monotonic() + (within or WAIT)
        while True:
            while b"\0" not in self.rest:
                if not select.select([self.read], [], [], max(0, end - time.monotonic()))[0]: raise TimeoutError(method)
                got = os.read(self.read, 1 << 16)
                if not got: raise EOFError("the browser ended")
                self.rest += got
            one, _, self.rest = self.rest.partition(b"\0"); told = json.loads(one)
            if told.get("id") == self.last:
                if "error" in told: raise RuntimeError(told["error"]["message"])
                return told["result"]
    def js(self, words):
        """What an expression comes to; None while a page is just being exchanged for another."""
        try: return self.say("Runtime.evaluate", expression=words, returnByValue=True)["result"].get("value")
        except RuntimeError: return None
    def until(self, words):
        end = time.monotonic() + WAIT
        while not (found := self.js(words)):
            if time.monotonic() > end: raise AssertionError(f"never came: {words}\n{self.js('document.body.innerText')}")
            time.sleep(0.05)
        return found
    def go(self, url): self.say("Page.navigate", url=url); self.until(f"location.href === {json.dumps(url)} && document.readyState === 'complete' && !!document.querySelector('.mid > .ask p[role=status]')")
    def type(self, words): self.say("Input.insertText", text=words)
    def key(self, name, code):
        for kind in ("keyDown", "keyUp"): self.say("Input.dispatchKeyEvent", type=kind, key=name, code=name, windowsVirtualKeyCode=code, **({"text": "\r"} if name == "Enter" and kind == "keyDown" else {}))
    def close(self):
        try: os.killpg(self.program.pid, signal.SIGKILL)
        except ProcessLookupError: pass
        self.program.wait(); os.close(self.write); os.close(self.read)


def starts(browser):
    """Can this browser be started here without a window? It is tried with an empty page and nothing of Nyx: one that is installed may still end at its start, where its own sandbox can't be set up, and is never started without that. One that is only slow counts as there."""
    if browser is None: return False
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        try: done = subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-first-run", "--user-data-dir=" + folder, "--dump-dom", "about:blank"], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=60)
        except subprocess.TimeoutExpired: return True
    return done.returncode == 0 and "<html" in done.stdout


class Starts(unittest.TestCase):
    """Small programs in the place of a browser."""
    def test_only_a_browser_that_draws_a_page_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, words, said in (("ends", "exit 1", False), ("silent", "exit 0", False), ("breaks", "echo '<html></html>'; exit 1", False), ("draws", "echo '<html></html>'", True)):
                program = pathlib.Path(folder) / name; program.write_text(f"#!/bin/sh\n{words}\n"); program.chmod(0o755)
                self.assertIs(starts(str(program)), said, name)
        self.assertIs(starts(None), False)
    def test_a_computer_that_is_only_slow_skips_nothing(self):
        with unittest.mock.patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("browser", 60)): self.assertIs(starts("browser"), True)
    def test_its_sandbox_is_never_switched_off(self):
        with unittest.mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "")) as ran: starts("browser")
        self.assertFalse([word for word in ran.call_args.args[0] if "sandbox" in word])


@unittest.skipUnless(starts(BROWSER), "no browser can be started here without a window")
class InBrowser(Kept):
    def setUp(self):
        Kept.setUp(self); self.server = ui.server(self.home, 0); self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start(); self.at = f"http://127.0.0.1:{self.server.server_address[1]}{self.server.base}"
        folder = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, folder, True); self.tab = Tab(folder); self.addCleanup(self.tab.close); self.tab.say("Page.navigate", url=self.server.opens); self.tab.until("location.search === '' && document.readyState === 'complete' && !!document.querySelector('header')")   # let in, as the window is
    BOX, ON = "document.querySelector('.mid > .ask textarea').value", "[...document.querySelectorAll('.typed .on')].map(one => one.value).join('|')"

    def test_the_arrows_move_through_the_commands_and_enter_tab_and_escape_do_as_they_say(self):
        tab = self.tab; tab.go(f"{self.at}/chief?only=example"); names = [f"/{name}{' ' if follows else ''}" for name, follows, _ in ui.typed_in.COMMANDS]
        self.assertEqual(tab.js(self.ON), ""); tab.type("/"); self.assertEqual(tab.js(self.ON), names[0])
        tab.key("ArrowDown", 40); tab.key("ArrowDown", 40); self.assertEqual(tab.js(self.ON), names[2])
        tab.key("ArrowUp", 38); self.assertEqual(tab.js(self.ON), names[1]); self.assertEqual(tab.js("document.querySelector('.mid > .ask textarea').getAttribute('aria-activedescendant')"), "typed-" + names[1][1:].strip())
        tab.key("ArrowUp", 38); tab.key("ArrowUp", 38); self.assertEqual(tab.js(self.ON), names[-1])   # round, and in sight
        self.assertTrue(tab.js("(() => { const one = document.querySelector('.typed .on').getBoundingClientRect(), list = document.querySelector('.typed').getBoundingClientRect(); return one.top >= list.top - 1 && one.bottom <= list.bottom + 1; })()"))
        self.assertEqual(tab.js(self.BOX), "/")   # moving writes nothing
        tab.key("Escape", 27); self.assertTrue(tab.js("document.querySelector('.typed').hidden")); self.assertEqual(tab.js(self.BOX), "/")
        tab.type("pl"); self.assertEqual(tab.js(self.ON), "/plan "); tab.key("Enter", 13); self.assertEqual(tab.js(self.BOX), "/plan "); self.assertIn("/chief?only=example", tab.js("location.href"))   # it takes words: it is written, not sent
        tab.js("(() => { const box = document.querySelector('.mid > .ask textarea'); box.value = ''; box.dispatchEvent(new Event('input')); })()")
        tab.type("/sta"); tab.key("Tab", 9); self.assertEqual(tab.js(self.BOX), "/status"); tab.key("Enter", 13); tab.until("document.body.innerText.includes('/status') && !document.querySelector('.fresh')")   # it takes none: it is sent

    def test_a_page_shows_what_is_new_by_itself_and_keeps_what_was_written_and_opened(self):
        asked = service.ask(self.home, "example", "plan", "one more thing", "the-owner")["reason"]; tab = self.tab
        for path in ("/chief?only=example", f"/?only=example&ask={asked}"):   # the conversation too: its left column tells of the work
            with self.subTest(path):
                tab.go(self.at + path); tab.js("window.same = 1"); tab.type("half a thought"); tab.js("document.querySelectorAll('.mid .work details').forEach(one => one.open = true)"); more = f"found after {path}"
                self.keep("new-" + str(len(path)), more)
                tab.until(f"document.querySelector('.side').innerText.includes({json.dumps(more)})"); self.assertEqual(tab.js("window.same"), 1); self.assertEqual(tab.js(self.BOX), "half a thought")   # changed where it stands, beside words that are just being written
                if "ask=" in path: self.assertTrue(tab.js("(() => { const all = [...document.querySelectorAll('.mid .work details')]; return all.length > 0 && all.every(one => one.open); })()"))
                tab.js("sessionStorage.clear()")
    def test_a_page_that_only_shows_changes_where_it_stands(self):
        """System and Agents: what happens is seen by itself, nothing is loaded anew, and what was unfolded or moved sideways stays."""
        tab = self.tab; note = {"pid": os.getpid(), "born": run.born(os.getpid()), "app": "example", "job": "post", "since": 1.0}; (self.home.data / "now").mkdir(exist_ok=True); path = self.home.data / "now/example.json"
        tab.say("Emulation.setDeviceMetricsOverride", width=760, height=320, deviceScaleFactor=1, mobile=False)   # small, so that there is something to move
        with unittest.mock.patch.object(ui, "renews", lambda seconds, real=ui.renews: real(1)):
            for view, says in (("system", "working: example · post"), ("agents", "working since")):
                with self.subTest(view):
                    path.unlink(missing_ok=True); tab.say("Page.navigate", url=f"{self.at}/?view={view}"); tab.until(f"location.search === '?view={view}' && document.readyState === 'complete' && !!document.querySelector('.wide')")
                    tab.js("window.same = 1; window.moved = [...document.querySelectorAll('.wide, .wide *')].find(one => one.scrollWidth > one.clientWidth + 40 && /auto|scroll/.test(getComputedStyle(one).overflowX)); moved.scrollLeft = 40; scrollTo(0, 30)")
                    self.assertNotIn(says, tab.js("document.body.textContent")); path.write_text(json.dumps(note)); tab.until(f"document.body.textContent.includes({json.dumps(says)})")
                    path.unlink(); tab.until(f"!document.body.textContent.includes({json.dumps(says)})")   # and again: it goes on looking
                    self.assertEqual(tab.js("[window.same, moved.isConnected, moved.scrollLeft, scrollY].join()"), "1,true,40,30")
    def test_what_is_typed_first_on_the_search_goes_into_its_field_and_enter_finds_it(self):
        self.keep("found-again", "the harbour lamp"); tab = self.tab; tab.go(f"{self.at}/?only=example&view=search"); tab.type("LAMP"); tab.key("Enter", 13)
        tab.until("location.search.includes('words=LAMP') && !!document.querySelector('.found')"); self.assertEqual(tab.js("document.querySelector('.found mark').innerText"), "lamp")
    def test_the_answers_to_what_is_ticked_name_its_number_and_wait_until_something_is(self):
        def posts(st):
            for n in (1, 2, 3): st.add_item(f"tick-{n}", "example", "post", "outbox", {"text": f"ticked {n}"}, ()); st.set_item(f"tick-{n}", run.WAITING, "")
        self.record(posts); tab = self.tab; tab.go(f"{self.at}/?only=example&view=needs"); bar = "[...document.querySelectorAll('#many button[data-says]')].map(one => one.textContent + one.disabled).join('|')"
        self.assertEqual(tab.js(bar), "Approve selectedtrue|Reject selectedtrue"); tab.js("for (const n of [1, 3]) document.querySelector(`[name='tick.tick-${n}']`).click()"); self.assertEqual(tab.js(bar), "Approve selected (2)false|Reject selected (2)false")
        tab.js("document.querySelector('#many button[data-says]').click()"); tab.until("document.body.innerText.includes('2 of 2 approved')"); self.assertEqual([service.item(self.home, f"tick-{n}")["status"] for n in (1, 2, 3)], [run.DONE, run.WAITING, run.DONE])
    def test_enter_on_a_box_sends_nothing_with_the_script_and_without_it(self):
        def posts(st):
            for n in (1, 2): st.add_item(f"tick-{n}", "example", "post", "outbox", {"text": f"ticked {n}"}, ()); st.set_item(f"tick-{n}", run.WAITING, "")
        self.record(posts); tab = self.tab
        for off in (False, True):
            with self.subTest(without_script=off):
                tab.say("Emulation.setScriptExecutionDisabled", value=off); tab.say("Page.navigate", url=f"{self.at}/?only=example&view=needs&n={off}"); tab.until(f"location.search.endsWith('n={off}') && document.readyState === 'complete' && !!document.querySelector('#many')")
                tab.js("window.old = 1; document.querySelector(`[name='tick.tick-1']`).checked = true; document.querySelector(`[name='tick.tick-1']`).dispatchEvent(new Event('change', {bubbles: true})); document.querySelector(`[name='tick.tick-2']`).focus()")
                self.assertEqual(tab.js("document.activeElement.name + document.querySelector(`[name='tick.tick-1']`).checked"), "tick.tick-2true"); tab.key("Enter", 13); time.sleep(1.5)
                self.assertEqual(tab.js("window.old"), 1); self.assertEqual([service.item(self.home, f"tick-{n}")["status"] for n in (1, 2)], [run.WAITING] * 2); self.assertFalse(self.server.beside.many)
        tab.js("document.querySelector('#many button[data-says]').focus()"); tab.key("Enter", 13); tab.until("document.body.innerText.includes('1 of 1 approved')")   # a press on the answer itself sends, without a script too
    def test_the_boxes_and_the_bar_look_like_themselves_and_change_no_other_page(self):
        tab = self.tab; looks = "(s => { const one = document.querySelector(s); if (!one) return 'none there'; const it = getComputedStyle(one); return [it.float, it.position, it.bottom].join(' '); })"
        for view, part, kept in (("?view=agents", ".hood.many", "none static auto"), ("?only=example&view=links", "label.tick", "none static auto")):
            with self.subTest(view):
                tab.js("window.old = 1"); tab.say("Page.navigate", url=f"{self.at}/{view}"); tab.until("!window.old && document.readyState === 'complete' && !!document.querySelector('header')")
                found = tab.js(f"{looks}({json.dumps(part)})"); self.assertEqual(found, kept)
    def test_no_page_is_wider_than_the_window_while_nyx_is_stopped(self):
        """At 360 pixels, whatever the header has to say: every word of it is in the window, and the way to the details can be pressed."""
        tab, real = self.tab, service.status; tab.say("Emulation.setDeviceMetricsOverride", width=360, height=800, deviceScaleFactor=1, mobile=False)
        views = ("/", "/?view=needs", "/chief?only=example", "/?only=example&view=done", "/?only=example&view=launch", "/?only=example&view=search&words=a", "/?only=example&item=example-pull-0", "/?view=agents", "/?view=pipeline", "/?view=changes", "/?view=applications", "/?view=connections", "/?view=system")
        def measured(state, says):
            for view in views:
                with self.subTest(state=state, view=view):
                    tab.js("window.old = 1"); tab.say("Page.navigate", url=self.at + view); tab.until("!window.old && document.readyState === 'complete' && !!document.querySelector('header')")
                    self.assertIn(says, tab.js("document.querySelector('header .stopped').innerText")); self.assertNotIn("Not shown", tab.js("document.title"))
                    self.assertLessEqual(tab.js("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0)   # below 0 where room is kept for the scroll bar
                    if view == "/":
                        self.assertLessEqual(tab.js("document.querySelector('.side header .stopped').getBoundingClientRect().right"), 360); self.assertLessEqual(tab.js("document.querySelector('.side .foot a').getBoundingClientRect().right"), 360)
                        self.assertTrue(tab.js("(() => { const one = document.querySelector('.side .foot a'), at = one.getBoundingClientRect(); return document.elementFromPoint(at.x + at.width / 2, at.y + at.height / 2) === one; })()"))   # nothing lies over it
        for state, says, more in (("alone", "Paused: example, another", {"alone": ["example", "another"]}), ("ledger", "Ledger broken: line 12 does not follow from the one before it", {"ledger": ["line 12 does not follow from the one before it"]})):
            with unittest.mock.patch.object(service, "status", lambda *given, more=more, **named: real(*given, **named) | more): measured(state, says)
        for _ in range(2): service.stop(self.home, "the-owner")   # a second stop changes nothing
        measured("stopped", "Resume from the terminal: nyx resume")
    def test_the_settings_and_the_way_to_them_fit_in_light_and_dark(self):
        """At 1280 and at 400 pixels, with much to say of what is new: nothing is cut or moves sideways, and the button that looks for a newer version is reached with the keyboard."""
        tab, words = self.tab, "What is new, told at length. " * 40 + "\n\n" + "x" * 600; cut = "[...document.querySelectorAll('%s')].filter(one => one.clientWidth > 0 && one.scrollWidth > one.clientWidth + 1).map(one => one.outerHTML.slice(0, 200))"
        with unittest.mock.patch.object(version, "newer", lambda repo=None: ("v99.0.0", words)), unittest.mock.patch.object(ops, "stays_on", lambda home, script: ("off", "")):
            for width, scheme, view in [(width, scheme, view) for width in (1280, 400) for scheme in ("light", "dark") for view in ("/", "/?view=agents", "/?view=settings", "/?only=example&view=settings")]:
                with self.subTest(width=width, scheme=scheme, view=view):
                    tab.say("Emulation.setDeviceMetricsOverride", width=width, height=900, deviceScaleFactor=1, mobile=False); tab.say("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": scheme}])
                    tab.js("window.old = 1"); tab.say("Page.navigate", url=self.at + view); tab.until("!window.old && document.readyState === 'complete' && !!document.querySelector('header')"); self.assertIs(tab.js("matchMedia('(prefers-color-scheme: dark)').matches"), scheme == "dark")
                    self.assertLessEqual(tab.js("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0); self.assertEqual(tab.js(cut % "button.halt"), [])
                    self.assertTrue(tab.js("(() => { const one = [...document.querySelectorAll('a.tab')].find(one => one.textContent === 'Settings'), at = one.getBoundingClientRect(); return at.right <= innerWidth && document.elementFromPoint(at.x + at.width / 2, at.y + at.height / 2) === one; })()"))
                    if "settings" not in view: continue
                    self.assertIn("Nyx 99.0.0 is out.", tab.js("document.body.innerText")); self.assertEqual(tab.js(cut % ".wide, .wide *"), [])
                    for _ in range(30):
                        tab.key("Tab", 9)
                        if tab.js("document.activeElement.textContent") == "Check now": break
                    else: self.fail("the button is not reached with the keyboard")
    def test_the_cards_of_what_needs_you_stand_in_two_columns_from_1100(self):
        """Two beside each other next to the list, the most important at the top left; nothing in a card is cut, and the page is not wider than the window."""
        for n, title in enumerate(("a first plan", "a second plan that says at some length what it would change, and why that is worth the work", "a third plan")): self.keep(f"kept-{n}", title)
        tab = self.tab; first = next(one["id"] for one in service.needs(self.home) if one["need"]["yours"])
        def measured(width, columns):
            tab.say("Emulation.setDeviceMetricsOverride", width=width, height=900, deviceScaleFactor=1, mobile=False); tab.go(f"{self.at}/?view=needs")
            one, two = tab.js("[...document.querySelectorAll('.wanted')].slice(0, 2).map(one => one.getBoundingClientRect()).map(at => ({left: at.left, top: at.top, right: at.right}))")
            self.assertGreaterEqual(one["left"], tab.js("document.querySelector('.side').getBoundingClientRect().right")); self.assertIn(f"item={first}", tab.js("document.querySelector('.wanted').innerHTML"))
            if columns == 2: self.assertEqual(one["top"], two["top"]); self.assertGreaterEqual(two["left"], one["right"])
            else: self.assertEqual(one["left"], two["left"]); self.assertGreater(two["top"], one["top"])
            self.assertEqual(tab.js("[...document.querySelectorAll('.wanted, .wanted *')].filter(one => one.clientWidth > 0 && one.scrollWidth > one.clientWidth + 1).map(one => one.outerHTML.slice(0, 200))"), [])
            self.assertLessEqual(tab.js("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0)   # below 0 where room is kept for the scroll bar
        for width, columns in ((1099, 1), (1100, 2), (1280, 2)):
            with self.subTest(width=width): measured(width, columns)
        service.stop(self.home, "the-owner"); measured(1100, 2); self.assertTrue(tab.js("!!document.querySelector('header .stopped')"))
    def test_a_page_that_asks_for_itself_is_not_the_tab_that_was_opened_last(self):
        import urllib.request
        def at(path, **more):
            with urllib.request.urlopen(urllib.request.Request(self.at + path, headers={"Cookie": f"nyx-{self.server.server_address[1]}={self.server.door}"} | more)) as answer: return answer.url
        at("/?view=connections"); at("/?view=system", **{"X-Nyx-Look": "again"}); self.assertIn("view=connections", at("/?view=details")); at("/?view=system"); self.assertIn("view=system", at("/?view=details"))
    def test_what_was_unfolded_stays_when_something_over_it_goes_or_comes(self):
        tab, real = self.tab, ui.crew; over = [True]
        with unittest.mock.patch.object(ui, "renews", lambda seconds, real=ui.renews: real(1)), unittest.mock.patch.object(ui, "crew", lambda *given: ('<p class="said">it rests</p>' if over[0] else "") + real(*given).replace("<details><summary>More", ("<p>a line more</p>" if over[0] else "") + "<details><summary>More")):
            tab.say("Page.navigate", url=f"{self.at}/?view=agents"); tab.until("document.readyState === 'complete' && document.querySelectorAll('.agent details').length > 1"); tab.js("window.folds = [...document.querySelectorAll('.wide details')]; folds.forEach(one => one.open = true)")
            for there in (False, True):
                over[0] = there; tab.until(f"document.body.textContent.includes('it rests') === {json.dumps(there)}"); self.assertTrue(tab.js("folds.every(one => one.isConnected && one.open)"), there)
    def test_a_page_that_gets_no_answer_says_so_and_goes_on_once_there_is_one(self):
        tab = self.tab
        with unittest.mock.patch.object(ui, "renews", lambda seconds, real=ui.renews: real(1)):
            tab.say("Page.navigate", url=f"{self.at}/?view=system"); tab.until("document.readyState === 'complete' && !!document.querySelector('.wide')"); tab.js("window.same = 1; window.real = fetch; window.fetch = () => Promise.reject(new TypeError('gone'))")
            tab.until("document.body.textContent.includes('Nyx has not answered since')"); time.sleep(1.5); self.assertEqual(tab.js("document.querySelectorAll('.unanswered').length"), 1)
            tab.js("window.fetch = real"); tab.until("!document.querySelector('.unanswered')"); self.assertEqual(tab.js("window.same"), 1)
            tab.js("window.fetch = () => Promise.resolve(new Response('', {status: 404}))"); tab.until("window.same === undefined")   # what it was about is gone: loaded anew, the page says why
    def test_a_page_whose_subject_was_let_go_of_still_shows_what_is_new(self):
        tab = self.tab; tab.go(f"{self.at}/?only=example&item=example-pull-0"); tab.js("document.querySelector('.mid > .ask button[name=leave]').click()")
        tab.until("(location.pathname + location.search).endsWith('/chief?only=example') && document.readyState === 'complete'"); self.keep("late", "found late")
        tab.until("document.querySelector('.side').innerText.includes('found late')")   # nothing was under way here either: a page looks all the same
    def keep(self, id, title): self.record(lambda st: (st.add_item(id, "example", "notes", "item", {"title": title}, ()), st.set_item(id, run.WAITING, "kept by the test")))

    def test_the_command_that_merges_is_copied_with_a_press(self):
        for name in ("name", "email"): self.told(self.app, "config", f"user.{name}", "")   # with nobody's name to make a commit under there is no button
        tab = self.tab; tab.go(f"{self.at}/?only=example&item=example-pull-0"); self.assertIn("To accept it, merge it", tab.js("document.querySelector('.typed-in b').textContent"))
        tab.js("Object.defineProperty(navigator, 'clipboard', {value: {writeText: async words => { window.copied = words; }}})"); tab.js("document.querySelector('.copies').click()")
        tab.until("document.querySelector('.copies').textContent === 'Copied'"); self.assertIn("merge --no-edit", tab.js("window.copied")); self.assertEqual(tab.js("window.copied"), tab.js("document.querySelector('.typed-in code').textContent"))
    def test_words_that_ask_for_the_yes_lead_to_its_button_and_give_none(self):
        self.record(lambda st: (st.set_item("example-pull-0", run.DONE, "closed by the test"), st.add_item("second", "example", "plan", "item", {"title": "plan 0 too"}, ()), st.set_item("second", run.WAITING, "kept by the test"), st.note(run.state.action_id("example", "plan", "run", ["owner/example0"]), "made/second", 1)))
        tab = self.tab; tab.go(f"{self.at}/?only=example&ask=example0"); tab.type("start the plan"); tab.key("Enter", 13)
        tab.until("document.activeElement.textContent === 'Approve and start'"); self.assertEqual(tab.js(self.BOX), "start the plan"); self.assertIn("ask=example0", tab.js("location.href"))
        self.assertEqual({service.item(self.home, id)["status"] for id in ("example-plan-0", "second")}, {run.WAITING})
    def test_a_server_of_an_agent_on_this_computer_is_never_sent_the_key(self):
        got, port = [], self.server.server_address[1]
        class Agents(http.server.BaseHTTPRequestHandler):
            def log_message(self, *said): pass
            def do_GET(self):
                got.append((self.path, self.headers.get("Cookie"), self.headers.get("Referer"))); body = b"<title>app</title><script>fetch('/again').then(() => document.title = 'done')</script>"
                self.send_response(302 if self.path == "/" else 200); self.path == "/" and self.send_header("Location", f"http://127.0.0.1:{self.server.server_address[1]}/landed"); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        there = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Agents); self.addCleanup(there.server_close); self.addCleanup(there.shutdown); threading.Thread(target=there.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        for name in ("127.0.0.1", "localhost"):   # a link pressed on Nyx's own page, then what the page there asks for by itself
            got.clear(); self.tab.go(f"{self.at}/chief?only=example"); self.tab.js(f"location.href = 'http://{name}:{there.server_address[1]}/'"); self.tab.until("document.title === 'done'")
            self.assertEqual([path for path, _, _ in got if path != "/favicon.ico"], ["/", "/landed", "/again"]); self.assertEqual([one for one in got if one[1] or self.server.base in (one[2] or "")], [])
        self.tab.go(f"{self.at}/chief?only=example"); self.assertEqual(self.tab.js("document.cookie"), "")   # nor can a script read it



for name in [name for name in dir(Kept) if name.startswith("test_")]:
    setattr(InBrowser, name, None)   # its set-up, without its tests


if __name__ == "__main__":
    unittest.main()
