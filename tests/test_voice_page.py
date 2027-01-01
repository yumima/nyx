# SPDX-License-Identifier: AGPL-3.0-only
"""The conversation as the page's own script holds it, run with Node where it is there: what is sent, what is read aloud, and that the microphone obeys. The page, the microphone and the server are stand-ins."""
import pathlib, shutil, subprocess, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import ui

WORLD = r"""
const assert = require("assert"), tick = async (n = 12) => { while (n--) await new Promise(r => setImmediate(r)); };
const world = (given = {}) => {
  const w = {now: 1e6, said: [], sent: [], beats: [], tracks: [], mem: given.mem || {}, hears: [], turns: given.turns || [], on: {}, gate: null};
  const el = () => ({classList: {add() {}, remove() {}}, on: {}, addEventListener(t, f) { this.on[t] = f; }, before() {}, append() {}});
  const box = {value: given.draft || "", readOnly: false}, line = {textContent: ""};
  const form = {elements: {token: {value: "k"}, only: {value: "app"}}, append(x) { this.elements[x.name] = x; }, querySelector: () => el(), requestSubmit() { w.sent.push([box.value, this.elements.aloud.value]); box.value = ""; }};
  const turn = one => ({id: one.id, querySelector: s => s.includes("busy") ? one.busy ? {} : null : one.text === undefined ? null : {cloneNode: () => ({querySelectorAll: () => [], textContent: one.text})}});
  const inside = () => given.away ? null : ({querySelector: s => ({}), querySelectorAll: () => w.turns.map(turn).reverse()});
  const store = (n, v) => v === undefined ? w.mem[n] ?? null : (w.mem[n] = v);
  class AC { sampleRate = 48000; state = "running"; destination = {}; async resume() {} async decodeAudioData(b) { return b; } createBufferSource() { return {connect() {}, stop() {}, start() { w.playing = this; }}; }
    createScriptProcessor() { return w.ear = {connect() {}, disconnect() {}}; } createMediaStreamSource() { return {connect: x => x}; } }
  const nav = {mediaDevices: {getUserMedia: async () => { if (w.gate) await w.gate; const t = {stopped: false, stop() { this.stopped = true; }}; w.tracks.push(t); return {getTracks: () => [t]}; }}};
  const fetch = async (u, o) => { if (u === "/voice") return {text: async () => "on"}; if (u === "/voice-say") { w.said.push(o.body.trim()); return {ok: true, arrayBuffer: async () => o.body}; } if (o.body.byteLength === 32044) return {ok: true, text: async () => ""};
    const words = w.hears.shift(); return {ok: true, text: async () => await words || ""}; };
  const D = class extends Date { static now() { return w.now; } };
  const f = new Function("form", "box", "line", "document", "store", "inside", "yes", "begins", "keep", "says", "window", "navigator", "AudioContext", "fetch", "Date", "setInterval", "clearInterval", "addEventListener", "sending", "flows", "dress", "setTimeout",
    "let listens = false;" + PART + ";return {begins_, ends, voices, talks, mutes, get call() { return call; }}");
  w.api = f(form, box, line, {createElement: el, querySelectorAll: () => []}, store, inside, () => given.yes || null, /^yes$/i, () => {}, "/", {AudioContext: AC}, nav, AC, fetch, D, fn => w.beats.push(fn), n => { w.beats[n - 1] = null; }, (t, fn) => { w.on[t] = fn; }, 0, null, () => {}, setTimeout);
  w.box = box; w.line = line;
  w.beat = async (n = 2) => { while (n--) { w.now += 100; for (const b of w.beats) if (b) b(); await tick(); } };
  w.heard = async () => { const one = w.playing; w.playing = null; if (one) one.onended(); await w.beat(); };
  w.noise = async (level, ms) => { for (let t = 0; t < ms; t += 85.33) { w.now += 85; w.ear.onaudioprocess({inputBuffer: {getChannelData: () => new Float32Array(4096).fill(level)}}); await tick(2); } };
  w.talk = async words => { w.hears.push(words); await w.noise(0, 300); await w.noise(.1, 600); await w.noise(0, 1200); await w.beat(); };
  w.start = async () => { await w.api.voices(); await w.api.begins_(); await tick(); await w.beat(1); return w; };
  return w;
};
(async () => { BODY })().catch(why => { console.error(why); process.exit(1); });
"""


@unittest.skipUnless(shutil.which("node"), "Node is not on this computer")
class Talk(unittest.TestCase):
    def held(self, body):
        part = ui.SCRIPT[ui.SCRIPT.index("// The voice, where"):]; part = part[:part.rindex("voices();")]
        came = subprocess.run(["node", "-"], input=f"const PART = {__import__('json').dumps(part)};" + WORLD.replace("BODY", body), capture_output=True, text=True, timeout=60)
        self.assertEqual(came.returncode, 0, came.stderr[-1500:])
    def test_what_is_said_is_sent_and_the_answer_is_read_sentence_by_sentence(self):
        self.held("""const w = await world({turns: [{id: "old", text: "An earlier answer."}]}).start(); await w.talk("how many wait"); assert.deepEqual(w.sent, [["how many wait", "yes"]]);
          const t = {id: "a", busy: true, text: "Two wait. The fir"}; w.turns.push(t); await w.beat(); assert.deepEqual(w.said, ["Two wait."]); t.text = "Two wait. The first is a page."; t.busy = false; await w.beat(); assert.deepEqual(w.said, ["Two wait.", "The first is a page."]);""")
    def test_an_answer_that_begins_anew_is_read_from_its_beginning(self):
        self.held("""const w = await world().start(); await w.talk("how many"); const t = {id: "a", busy: true, text: "Let me look at it. x"}; w.turns.push(t); await w.beat(); t.text = "Two."; t.busy = false; await w.beat(); assert.deepEqual(w.said, ["Let me look at it.", "Two."]);""")
    def test_a_noise_takes_nothing_from_an_answer_and_words_end_it(self):
        self.held("""const w = await world().start(); await w.talk("how many"); const t = {id: "a", text: "One is done. Two wait."}; w.turns.push(t); await w.beat(); w.hears.push(""); await w.noise(.3, 500); await w.noise(0, 1200); await w.beat(); assert.deepEqual(w.said, ["One is done. Two wait.", "One is done. Two wait."]);
          w.hears.push("one is done two wait"); await w.noise(.3, 500); await w.noise(0, 1200); await w.beat(); assert.equal(w.sent.length, 1); const before = w.said.length;   // its own voice, come back
          w.hears.push("stop there please"); await w.noise(.3, 500); await w.noise(0, 1200); await w.beat(); assert.equal(w.sent.length, 2); assert.equal(w.said.length, before);""")
    def test_a_thought_added_before_the_answer_loses_neither(self):
        self.held("""const w = await world().start(); await w.talk("first"); const t = {id: "a", busy: true}; w.turns.push(t); await w.beat(); await w.talk("second"); t.busy = false; t.text = "The first answer."; w.turns.push({id: "b", text: "The second answer."}); await w.beat(); await w.heard(); await w.beat(4); assert.deepEqual(w.said, ["The first answer.", "The second answer."]);""")
    def test_mute_holds_on_the_next_page_and_an_end_closes_the_microphone(self):
        self.held("""let w = await world().start(); w.api.mutes.on.click(); w.on.pagehide(); w = world({mem: w.mem}); await w.api.voices(); await tick(); assert.equal(w.api.call.muted, true); await w.noise(.3, 3000); assert.equal(w.api.call.speaking, false); w.api.ends(); assert.ok(w.tracks.every(one => one.stopped)); assert.equal(w.mem.talking, "0");""")
    def test_two_presses_begin_one_talk_and_one_taken_back_opens_none(self):
        self.held("""let w = world(); await Promise.all([w.api.begins_(), w.api.begins_()]); assert.equal(w.tracks.length, 1); w.api.ends(); assert.ok(w.tracks[0].stopped);
          w = world(); let opens; w.gate = new Promise(r => opens = r); await w.api.voices(); const begun = w.api.begins_(); w.api.talks.on.click(); opens(); await begun; assert.equal(w.api.call, null); assert.ok(w.tracks[0].stopped);""")
    def test_a_loud_room_is_no_speech_and_words_keep_their_order(self):
        self.held("""const w = await world().start(); await w.noise(.02, 12000); assert.equal(w.api.call.speaking, false); let slow; w.hears.length = 0; w.hears.push(new Promise(r => slow = r), "second"); await w.noise(.3, 600); await w.noise(.02, 1300); await w.noise(.3, 600); await w.noise(.02, 1300); slow("first"); await w.beat(); assert.deepEqual(w.sent.map(one => one[0]), ["first second"]);""")
    def test_a_half_written_draft_comes_back_and_a_yes_is_not_taken_from_a_voice(self):
        self.held("""let w = await world({draft: "half a thought"}).start(); await w.talk("hello"); assert.deepEqual(w.sent, [["hello", "yes"]]); await w.beat(); assert.equal(w.box.value, "half a thought");
          w = await world({yes: {textContent: "Build it"}}).start(); await w.talk("yes"); assert.deepEqual(w.sent, []); assert.match(w.said[0], /press Build it/);""")
    def test_the_next_page_goes_on_where_the_answer_was_heard(self):
        self.held("""let w = await world().start(); await w.talk("how many"); const t = {id: "a", busy: true, text: "One is done. x"}; w.turns.push(t); await w.beat(); await w.heard(); t.text = "One is done. Two wait."; t.busy = false; await w.beat(); w.on.pagehide();
          w = world({mem: w.mem, turns: w.turns}); await w.api.voices(); await tick(); await w.beat(); assert.deepEqual(w.said, ["Two wait."]);""")


if __name__ == "__main__": unittest.main()
