# SPDX-License-Identifier: AGPL-3.0-only
"""The conversation with a chief as its owner sees it, in Nyx's real window with real keys: the answer grows where it stands, nothing is loaded anew, no words are lost, and why something was refused stays."""
import json, pathlib, subprocess, sys, tempfile, threading, time, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import service, test_page_chief
from test_links_out import hidden, reaches

SAYS = '''#!/usr/bin/env python3
import json, pathlib, sys, time
here = pathlib.Path(%r); say = lambda one: print(json.dumps(one), flush=True)
piece = lambda words: say({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": words}}})
def wait(name):
    end = time.monotonic() + 40
    while not (here / name).exists() and time.monotonic() < end: time.sleep(.02)
assert "--include-partial-messages" in sys.argv
asked = sys.argv[2].rpartition("--- the owner asks ---")[2]
say({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": "plan.md"}}]}}); time.sleep(.5)
whole = ["**Two things** ", "wait for you:\\n", "\\n- the first", "\\n- the second"] if "how is it" in asked else [("A long line of words that goes on for a while. " * 6 + "\\n\\n") * 5] * 3 + ["That is all."]
for one in whole[:2]: piece(one); time.sleep(.3)
if len(whole) > 2: wait("more")
for one in whole[2:]: piece(one); time.sleep(.3)
if len(whole) > 2: wait("end")
say({"type": "assistant", "message": {"content": [{"type": "text", "text": "".join(whole)}]}}); say({"type": "result", "result": "".join(whole), "is_error": False})
'''


@unittest.skipUnless(reaches(), "needs GTK with WebKit, xvfb-run and dbus-run-session")
class InTheWindow(test_page_chief.Fixture):
    serve = test_page_chief.PageChief.serve
    def test_an_answer_grows_and_nothing_is_loaded_anew(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            signs = pathlib.Path(folder) / "talk"; signs.mkdir(); program = self.root / "claude"; program.write_text(SAYS % str(signs)); program.chmod(0o755)
            self.host(command=json.dumps([str(program), "-p", "{task}"])); self.served = []; self.serve(); over = threading.Event()
            def new():
                st = self.home.state(); st.add_item("a1b2c3d4", "example", "notes", "pull-request", {"title": "a new one here", "branch": "nyx/notes-0", "commit": "1" * 40}, ()); st.set_item("a1b2c3d4", "held", "kept by the test"); st.db.close()
            def owner():   # what happens beside the window, when it asks for it
                left = {"stop": lambda: service.stop(self.home, "the-owner", "example"), "changes": new}
                while left and not over.is_set():
                    for name in [name for name in left if (signs / name).exists()]: left.pop(name)()
                    time.sleep(.05)
            beside = threading.Thread(target=owner, daemon=True); beside.start()
            try: ran = subprocess.run(hidden(folder, sys.executable, str(ROOT / "tests/talk.py"), str(ROOT), f"http://127.0.0.1:{self.port}{self.server.base}#{self.server.door}", str(signs)), capture_output=True, text=True, timeout=120)
            finally: over.set(); beside.join(10)
            saw = {one["at"]: one for one in map(json.loads, (line for line in ran.stdout.splitlines() if line.startswith("{")))}
            if (keep := __import__("os").environ.get("NYX_PHOTOGRAPHS")): __import__("shutil").copytree(signs, keep, dirs_exist_ok=True, ignore=__import__("shutil").ignore_patterns("profile"))
        moves, up = saw.pop("moves", {}), saw.pop("up", {})
        self.assertEqual(list(saw), ["sent", "begun", "grows", "waits", "ended", "refused", "after"], ran.stderr[-1500:])
        for name, one in saw.items():
            with self.subTest(name): self.assertTrue(one["so"], one); self.assertTrue(one["page"], "the page was loaded anew"); self.assertTrue(one["frame"], "the conversation was loaded anew"); self.assertFalse(one["wide"])
        self.assertEqual(saw["begun"]["bold"], 1); self.assertNotIn("**", saw["begun"]["top"]); self.assertIn("Answering", saw["begun"]["top"]); self.assertNotIn("second", saw["begun"]["top"])   # seen before it was said whole
        self.assertEqual(saw["waits"]["field"], ""); self.assertEqual(saw["ended"]["turns"], 2); self.assertIn("That is all.", saw["ended"]["top"]); self.assertIn("the second", saw["ended"]["last"])
        self.assertGreater(moves["steps"], 25, moves); self.assertLess(moves["step"], 500, moves); self.assertEqual(moves["wrong"], 0, moves)   # it came in lumps of 600 letters, and flowed in; a frame that a busy computer drew late carries more, and is not judged
        self.assertLessEqual(moves["down"], 1, moves); self.assertLessEqual(moves["off"], 1, moves)   # what was said before is never pushed down, and the newest is in sight at the bottom
        self.assertGreater(up["grew"], 50, up); self.assertLess(abs(up["top"] + 200 + up["grew"]), 3, up)   # who reads further up is left there, however much comes in below
        for name in ("refused", "after"): self.assertEqual(saw[name]["field"], "once more"); self.assertIn("stopped", saw[name]["said"])   # the words and the reason, also after the page became another one


for name in [name for name in dir(test_page_chief.Fixture) if name.startswith("test_")]:
    setattr(InTheWindow, name, None)   # its set-up, without its tests


if __name__ == "__main__":
    unittest.main()
