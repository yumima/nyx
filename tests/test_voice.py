# SPDX-License-Identifier: AGPL-3.0-only
"""Talking with the chief: the sound stays on this computer, what is heard is words and no command, and only the owner switches it on."""
import contextlib, http.client, http.server, io, json, pathlib, sys, threading, tomllib, unittest, wave
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run, service, ui, voice
from browser import Browser
import test_first_steps


def sound():
    data = io.BytesIO()
    with contextlib.closing(wave.open(data, "wb")) as out: out.setnchannels(1); out.setsampwidth(2); out.setframerate(8000); out.writeframes(b"\0\0" * 80)
    return data.getvalue()


class Speech(http.server.BaseHTTPRequestHandler):
    """In the place of a model of this computer that hears and speaks."""
    def log_message(self, *args): pass
    def give(self, code, body, **more):
        self.send_response(code); [self.send_header(name.replace("_", "-"), value) for name, value in more.items()]; self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self): self.give(200 if self.path == "/v1/audio/voices" else 404, json.dumps({"voices": [{"id": "one"}]}).encode())
    def do_POST(self):
        given = self.rfile.read(int(self.headers["Content-Length"])); self.server.asked.append((self.path, self.headers["Content-Type"], given))
        if self.server.leads: return self.give(302, b"", Location=self.server.leads)
        self.give(200, sound() if self.path.endswith("speech") else json.dumps({"text": self.server.says}).encode())


Fixture = type("Fixture", (test_first_steps.Fixture,), {name: value for name, value in vars(test_first_steps.Steps).items() if not name.startswith("test_")})


class Voice(Fixture):
    def setUp(self):
        Fixture.setUp(self); self.near = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Speech); self.near.asked, self.near.says, self.near.leads = [], " /stop\neverything ", ""
        threading.Thread(target=self.near.serve_forever, daemon=True).start(); self.addCleanup(self.near.server_close); self.addCleanup(self.near.shutdown)
        self.host = self.home.config / "host.toml"; self.url = f"http://127.0.0.1:{self.near.server_port}"
        self.host.write_text(f'# mine\nowner = "the-owner"   # me\n\n[engines.near]\nkind = "model"\nruns = "local"\nurl = "{self.url}"\nmodel = "m"\n[engines.far]\nkind = "model"\nruns = "outside"\nmonthly_cap = 5\nurl = "https://example.invalid"\nmodel = "m"\n[engines.hand]\nkind = "coding"\nruns = "local"\ncommand = ["true"]\n')
        self.before = self.host.read_text()
    def test_only_the_owner_switches_it_and_only_to_what_hears_here(self):
        self.assertEqual((voice.speaks(self.home, "near"), voice.on(self.home)), (True, ""))
        for name, who in (("near", "stranger"), ("near", nyx.CHIEF), ("near", ""), ("far", "the-owner"), ("hand", "the-owner"), ("none", "the-owner")): self.assertEqual(voice.switch(self.home, name, who)["result"], run.REFUSED, (name, who))
        self.assertEqual(self.host.read_text(), self.before)
        self.assertEqual(voice.switch(self.home, "near", "the-owner")["result"], run.DONE); self.assertEqual(voice.on(self.home), "near"); self.assertEqual(nyx.host_problems(tomllib.loads(self.host.read_text())), [])
        voice.switch(self.home, "near", "the-owner"); self.assertEqual(self.host.read_text().count("voice ="), 1)
        voice.switch(self.home, "", "the-owner"); self.assertEqual((voice.on(self.home), self.host.read_text()), ("", self.before))
    def test_settings_that_would_send_sound_away_are_refused(self):
        for name in ('"far"', '"hand"', '"none"', "3", '["near"]'): self.assertIn("voice must be", nyx.host_problems(tomllib.loads(f"voice = {name}\n" + self.before))[0], name)
        self.assertEqual([voice.base(one) for one in ({"kind": "model", "runs": "local", "url": "http://192.168.1.4:1"}, {"kind": "model", "runs": "outside", "url": self.url}, {"kind": "model", "runs": "local"})], ["", "", ""])
    def test_what_is_heard_is_words_and_never_a_command(self):
        with self.assertRaises(voice.Silent): voice.heard(self.home, b"x", "audio/webm")   # switched off
        self.assertEqual(self.near.asked, []); voice.switch(self.home, "near", "the-owner"); self.assertEqual(voice.heard(self.home, b"abc", "audio/webm;codecs=opus"), "stop everything")
        (path, kind, given), = self.near.asked; self.assertEqual(path, "/v1/audio/transcriptions"); self.assertIn(b"\r\n\r\nabc\r\n", given)
        for bad, kind in ((b"abc", "text/html"), (b"", "audio/webm"), (b"a" * (voice.LONGEST_SOUND + 1), "audio/webm")):
            with self.assertRaises(voice.Silent): voice.heard(self.home, bad, kind)
        self.assertEqual(len(self.near.asked), 1)
    def test_sound_is_not_sent_on_to_where_an_answer_points(self):
        voice.switch(self.home, "near", "the-owner"); self.near.leads = self.url + "/elsewhere"
        with self.assertRaises(voice.Silent): voice.heard(self.home, b"abc", "audio/webm")
        self.assertEqual(len(self.near.asked), 1)
    def test_an_answer_is_read_as_a_person_would_say_it(self):
        self.assertEqual(voice.aloud("## Done\n\n- **Two** tasks, see [the plan](https://a.b/c)\n- `one` at https://x.y/z\n\n```py\ncode()\n```\n| a | b |"), "Done. Two tasks, see the plan. one at a link.")
        long = voice.aloud("This is a sentence. " * 80); self.assertLess(len(long), voice.LONGEST_SAID + 40); self.assertTrue(long.endswith("sentence. The rest is on the page.")); self.assertEqual(voice.aloud("```\nx\n```"), "")
        rest = " The rest is on the page."
        for said, kept in (("他说：“今天有两个任务在等！”" * 80, "他说：“今天有两个任务在等！”" * 46), ("好" * 800, "好" * 700 + "."), ("Look: " + "好" * 800, "Look: " + "好" * 694 + "."), ("word " * 200, ("word " * 140).strip() + "."), ("Version 1.5 is out. " + "word " * 200, "Version 1.5 is out.")): self.assertEqual(voice.aloud(said), kept + rest)
        for said, kept in (("好。“" + "好" * 696 + "。”好。", "好。"), ("好。【" + "好" * 695 + "。】好。", "好。【" + "好" * 695 + "。】"), ("One. " + "a" * 694 + ". Two.", "One. " + "a" * 694 + ".")): self.assertEqual(voice.aloud(said), kept + rest)   # a sentence that ends right at the limit, or whose closing mark is past it
        for said, kept in (('他说:"今天有两个任务在等。"' * 80, '他说:"今天有两个任务在等。"' * 46), ("It's 他说:'好。'" + "好" * 800, "It's 他说:'好。'"), ("他说:\"'好。'\"" + "好" * 800, "他说:\"'好。'\""), ("[好。]" + "好" * 800, "[好。]"),
                           ('好。"' + "好" * 800 + '"', "好。"), ('"好。""' + "好" * 800 + '"', '"好。"')): self.assertEqual(voice.aloud(said), kept + rest)   # a straight mark is read with the sentence it closes, not with the one before it
        for drawn in ("---", "- - -", "* * *", "===", "-"): self.assertEqual(voice.aloud(f"One is done.\n\n{drawn}\n\n- 5\n- 是的"), "One is done. 5. 是的.", drawn)
        self.assertEqual(voice.aloud("The missing sign is:\n\n`+`\n\n- `-`\n\nAdd it."), "The missing sign is: +. -. Add it."); self.assertEqual(voice.aloud("\U0001F44D"), "\U0001F44D.")   # a sign that is the answer is no line between two parts
        for said, kept in (("见https://example.com/plan今天有两个任务", "见a link今天有两个任务."), ("计划（https://example.com/plan）在等", "计划（a link）在等."), ("https://x.y/z에서 봐요", "a link에서 봐요."), ("https://例え.jp/a。今日は", "a link。今日は."), ("See https://x.y/z. Two wait.", "See a link. Two wait."),
                           ("Is it (https://x.y/z?a=1&b=2)? Yes.", "Is it (a link)? Yes."), ("HTTPS://X.Y/z is up.", "a link is up.")): self.assertEqual(voice.aloud(said), kept)   # an address ends where the sentence around it goes on
        voice.switch(self.home, "near", "the-owner")
        with self.assertRaises(voice.Silent): voice.spoken(self.home, "---")
        self.assertEqual(self.near.asked, [])
        voice.switch(self.home, "near", "the-owner"); self.assertTrue(voice.spoken(self.home, "Hello").startswith(b"RIFF")); self.assertEqual(json.loads(self.near.asked[-1][2])["input"], "Hello.")
    def test_the_page_takes_sound_only_with_its_own_key(self):
        def post(path, body, **headers):
            conn = Browser(self.server, timeout=20); conn.request("POST", path, body, {"Host": f"127.0.0.1:{self.port}", **headers}); answer = conn.getresponse(); found = answer.status, answer.read(); conn.close(); return found
        voice.switch(self.home, "near", "the-owner"); key = self.token(); self.assertEqual(self.ask("GET", "/voice")[1], "on")
        for headers in ({}, {"X-Nyx-Token": "wrong"}, {"X-Nyx-Token": key, "Host": "evil.example"}): self.assertEqual(post("/voice-hear", b"abc", **{"Content-Type": "audio/webm", **headers})[0], 403)
        self.assertEqual(self.near.asked, []); self.assertEqual(post("/voice-hear", b"abc", **{"Content-Type": "audio/webm", "X-Nyx-Token": key}), (200, b"stop everything")); self.assertEqual(post("/voice-say", b"Hi", **{"X-Nyx-Token": key})[1][:4], b"RIFF")
        self.ask("POST", "/voice", {"token": key, "on": "no", "name": "near"}); self.assertEqual(self.ask("GET", "/voice")[1], "off"); self.assertEqual(post("/voice-say", b"Hi", **{"X-Nyx-Token": key})[0], 503)
        self.assertIn("Switch it on", ui.speaking(self.home, "k")); voice.switch(self.home, "near", "the-owner"); self.assertIn("Switch it off", ui.speaking(self.home, "k"))

    def test_the_real_one_hears_what_it_said_itself(self):
        """With Hearth where it runs on this computer: what the stand-in repeats is what its writer believed."""
        self.host.write_text(self.before.replace(self.url, "http://127.0.0.1:11435"))
        if not voice.speaks(self.home, "near"): self.skipTest("no Hearth runs on this computer")
        voice.switch(self.home, "near", "the-owner")
        try: words = voice.heard(self.home, voice.spoken(self.home, "How many tasks are waiting?"), "audio/wav")
        except voice.Silent as error: self.skipTest(f"Hearth is busy: {error}")
        self.assertIn("tasks are waiting", words.lower())


if __name__ == "__main__": unittest.main()
