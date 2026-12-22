# SPDX-License-Identifier: AGPL-3.0-only
"""The ledger: an edited, deleted or cut-off record shows, and a key or an address never gets in."""
import json, pathlib, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import ledger


class Ledger(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.path = pathlib.Path(self.dir.name) / "ledger.jsonl"
        self.heads = [ledger.append(self.path, {"app": "shop", "job": "feedback", "n": n}) for n in range(4)]
    def tearDown(self): self.dir.cleanup()
    def lines(self): return self.path.read_bytes().split(b"\n")[:-1]
    def write(self, lines): self.path.write_bytes(b"".join(line + b"\n" for line in lines))

    def test_an_untouched_ledger_verifies(self):
        self.assertEqual(ledger.verify(self.path), [])
        self.assertEqual(ledger.verify(self.path, self.heads[-1]), [])
        self.assertEqual(ledger.head(self.path), self.heads[-1])
    def test_the_first_line_follows_the_start(self):
        self.assertEqual(json.loads(self.lines()[0])["prev"], ledger.START)
    def test_an_edited_line_is_detected(self):
        lines = self.lines(); lines[1] = lines[1].replace(b'"n": 1', b'"n": 9'); self.write(lines)
        self.assertIn("line 3 doesn't follow", " ".join(ledger.verify(self.path)))
    def test_a_deleted_line_is_detected(self):
        lines = self.lines(); del lines[1]; self.write(lines)
        self.assertIn("line 2 doesn't follow", " ".join(ledger.verify(self.path)))
    def test_an_inserted_line_is_detected(self):
        lines = self.lines(); lines.insert(2, lines[0]); self.write(lines)
        self.assertTrue(ledger.verify(self.path))
    def test_a_cut_off_tail_is_detected_by_the_head_sent_outside(self):
        self.write(self.lines()[:2])
        self.assertEqual(ledger.verify(self.path), [])   # the chain alone can't see it
        self.assertIn("cut off", " ".join(ledger.verify(self.path, self.heads[-1])))
    def test_a_missing_ledger_is_detected_by_the_head(self):
        self.path.unlink()
        self.assertIn("cut off", " ".join(ledger.verify(self.path, self.heads[-1])))
        self.assertEqual(ledger.head(self.path), ledger.START)
    def test_a_line_that_isnt_json_is_detected(self):
        self.write(self.lines() + [b"not json"])
        self.assertIn("line 5 doesn't follow", " ".join(ledger.verify(self.path)))
    def test_a_half_written_line_is_detected_and_nothing_is_added_after_it(self):
        self.path.write_bytes(self.path.read_bytes() + b'{"app": "sh')
        self.assertIn("incomplete", " ".join(ledger.verify(self.path)))
        with self.assertRaises(ValueError): ledger.append(self.path, {"app": "shop"})

    def test_a_key_never_gets_in(self):
        with self.assertRaises(ValueError): ledger.append(self.path, {"app": "shop", "note": "token gh" + "p_" + "a" * 30})
        self.assertEqual(len(self.lines()), 4)
    def test_an_address_never_gets_in(self):
        with self.assertRaises(ValueError): ledger.append(self.path, {"app": "shop", "from": "sam" + "@corp.com"})
    def test_the_ledger_sets_ts_and_prev_itself(self):
        for field in ("ts", "prev"):
            with self.assertRaises(ValueError): ledger.append(self.path, {"app": "shop", field: "0"})
    def test_long_lines_still_chain(self):
        ledger.append(self.path, {f"ref{n}": "x" * 200 for n in range(1000)}); ledger.append(self.path, {"app": "shop"})
        self.assertEqual(ledger.verify(self.path), [])
    def test_an_entry_holds_references_not_texts(self):
        for entry in ({"note": "x" * 201}, {"inputs": {"text": "hello"}}, {"paths": ["a", "b"]}):
            with self.assertRaises(ValueError): ledger.append(self.path, entry)
        self.assertEqual(len(self.lines()), 4)
    def test_more_keys_and_addresses_are_recognised(self):
        for text in ("ceo" + "@example.company", "x" + "@example.com.evil.org", "u" + "@почта.рф", "xox" + "b-123456789012-abcdef", "eyJ" + "a" * 12 + "." + "b" * 12 + ".c"):
            with self.assertRaises(ValueError, msg=text): ledger.append(self.path, {"note": text})
        ledger.append(self.path, {"note": "sam" + "@example.com"})   # the one address that is nobody's
    def test_a_ledger_rewritten_and_chained_again_is_detected(self):
        """Change line 2, then recompute every later prev: the chain holds, but the heads reported outside are gone."""
        import hashlib
        lines = self.lines(); lines[1] = lines[1].replace(b'"n": 1', b'"n": 9')
        for n in range(2, len(lines)):
            entry = json.loads(lines[n]); entry["prev"] = hashlib.sha256(lines[n - 1]).hexdigest()
            lines[n] = json.dumps(entry, sort_keys=True, ensure_ascii=False).encode()
        self.write(lines)
        self.assertEqual(ledger.verify(self.path), [])
        self.assertEqual(ledger.verify(self.path, ledger.head(self.path)), [])   # its own new head proves nothing
        self.assertIn("no longer in the ledger", " ".join(ledger.verify(self.path, self.heads)))
        self.assertIn("no longer in the ledger", " ".join(ledger.verify(self.path, self.heads[2])))
    def test_a_ledger_not_yet_written_is_sound(self):
        self.assertEqual(ledger.verify(self.path.with_name("none.jsonl")), [])
        self.assertIn("no longer in the ledger", " ".join(ledger.verify(self.path.with_name("none.jsonl"), self.heads[0])))
    def test_every_reported_head_is_still_there_in_an_untouched_ledger(self):
        self.assertEqual(ledger.verify(self.path, self.heads), [])


if __name__ == "__main__":
    unittest.main()
