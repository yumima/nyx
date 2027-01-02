# SPDX-License-Identifier: AGPL-3.0-only
"""An answer that grows on the page never goes back, run with Node where it is there: the page's own script, with the clock, the frames, the server and the document as stand-ins."""
import json, pathlib, shutil, subprocess, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import ui

WORLD = r"""
const assert = require("assert"), tick = async (n = 12) => { while (n--) await new Promise(r => setImmediate(r)); };
const page = (text, busy = true) => {   // a conversation of one turn, as much of a document as the script asks of it
  const all = {textContent: text, replaceWith(one) { all.textContent = one.textContent; }}, turn = {id: "turn-a", querySelector: () => all};
  return {all, body: null, dataset: {}, cloneNode: () => page(all.textContent, busy), querySelector: s => s === ".top" ? {querySelector: () => null} : s === "#turn-a" ? turn : s.includes("busy") && busy ? turn : null};
};
const world = text => {
  const w = {now: 1000, frames: [], asks: [], seen: [text], body: page(text)};
  const become = (now, next) => { const all = next.all || next; w.body.all.textContent = all.textContent; w.seen.push(all.textContent); };
  const cut = (all, most) => ({textContent: all.textContent.slice(0, most)});
  const asked = () => new Promise(r => w.asks.push(r)), whole = (text, busy) => { const one = page(text, busy); one.body = one; const clone = one.cloneNode; one.cloneNode = () => { const two = clone(); two.body = two; return two; }; return one; };
  const f = new Function("inside", "held", "become", "cut", "cards", "still", "CSS", "performance", "requestAnimationFrame", "asked", "talk", "setTimeout", "clearTimeout", "let flows = null;" + PART + "; return {draw, follow};");
  Object.assign(w, {whole}, f(() => w.body, change => change(), become, cut, () => {}, {matches: false}, {escape: one => one}, {now: () => w.now}, go => w.frames.push(go), asked, {src: "talk"}, () => 0, () => {}));
  w.frame = now => { const due = w.frames.splice(0); for (const go of due) go(now); };
  return w;
};
(async () => { BODY })().catch(why => { console.error(why); process.exit(1); });
"""


@unittest.skipUnless(shutil.which("node"), "Node is not on this computer")
class Flows(unittest.TestCase):
    def held(self, body):
        part = ui.SCRIPT[ui.SCRIPT.index("const said_ ="):ui.SCRIPT.index("const again =")]
        came = subprocess.run(["node", "-"], input=f"const PART = {json.dumps(part)};" + WORLD.replace("BODY", body), capture_output=True, text=True, timeout=60)
        self.assertEqual(came.returncode, 0, came.stderr[-1500:])
    def test_a_frame_whose_clock_reads_earlier_takes_no_letter_away(self):
        self.held("""for (const early of [1.8189894035458565e-12, 5, 1000]) { const w = world("the second"); w.draw(w.whole("the second")); assert.equal(w.frames.length, 1); w.frame(w.now - early); assert.deepEqual([...new Set(w.seen)], ["the second"]);
            w.draw(w.whole("the second and more")); for (let n = 0; n < 500 && w.frames.length; n++) w.frame(w.now += 16); assert.equal(w.seen.at(-1), "the second and more"); w.seen.reduce((a, b) => (assert.ok(b.startsWith(a), b), b)); }""")
    def test_an_older_text_that_arrives_after_a_newer_one_is_not_drawn(self):
        self.held("""const w = world("one"); w.follow(); w.follow(); assert.equal(w.asks.length, 2); w.asks[1](w.whole("one two three")); await tick(); for (let n = 0; n < 500 && w.frames.length; n++) w.frame(w.now += 16); assert.equal(w.seen.at(-1), "one two three");
          const before = w.seen.length; w.asks[0](w.whole("one two")); await tick(); for (let n = 0; n < 500 && w.frames.length; n++) w.frame(w.now += 16); assert.equal(w.seen.length, before); assert.equal(w.body.all.textContent, "one two three");""")


if __name__ == "__main__": unittest.main()
