# SPDX-License-Identifier: AGPL-3.0-only
"""What a coding engine does is told step by step while it works, in plain lines, and its answer stays what it would have been; the files it changed are read with git."""
import json, pathlib, sys, tempfile, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, run, service, ui

def says(*parts): return {"type": "assistant", "message": {"content": list(parts)}}
def uses(name, **given): return {"type": "tool_use", "name": name, "input": given}
STREAM = [{"type": "system", "subtype": "init"}, says(uses("Read", file_path="FOLDER/src/a.py")), {"type": "user", "message": {"content": [{"type": "tool_result", "content": "secret words"}]}}, {"type": "rate_limit_event"},
          says({"type": "thinking", "thinking": "hm"}), says(uses("Bash", command="python3 -m pytest\n -q", description="")), says(uses("Bash", command="ls", description="List the files")), says(uses("Own")), says({"type": "text", "text": "It is done — “yes”."}), {"type": "result", "subtype": "success", "is_error": False, "result": "It is done — “yes”."}]


class Steps(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory(); self.addCleanup(held.cleanup); self.top = pathlib.Path(held.name); self.folder = self.top / "work"; self.folder.mkdir()
    def program(self, lines, ends=0, name="claude"):
        """A stand-in under the program's own name: it notes its words and writes what the real one wrote."""
        path = self.top / name; text = "".join((one if isinstance(one, str) else json.dumps(one).replace("FOLDER", str(self.folder))) + "\n" for one in lines)
        path.write_text(f"#!{sys.executable}\nimport pathlib, sys\npathlib.Path({str(self.top / 'words')!r}).write_text(repr(sys.argv[1:]))\nsys.stdout.write({text!r})\nsys.exit({ends})\n"); path.chmod(0o755); return str(path)
    def said(self, command): return engines.coding({"command": command}).say("do it", self.folder)
    def log(self): return pathlib.Path(str(self.folder) + ".log").read_text()

    def test_each_step_is_a_plain_line_and_the_answer_is_the_last_message_alone(self):
        self.assertEqual(self.said([self.program(STREAM), "-p", "{task}"]), "It is done — “yes”.")
        self.assertEqual(self.log(), "· Reads src/a.py\n· Runs python3 -m pytest -q\n· List the files\n· Uses Own\nIt is done — “yes”.\n")
        self.assertIn("stream-json", (self.top / "words").read_text())
    def test_it_is_read_the_same_however_the_bytes_are_cut(self):
        whole = "".join(json.dumps(one, ensure_ascii=False) + "\n" for one in STREAM).encode(); want = engines.Told("FOLDER"); once = want.take(whole) + want.take(b"", last=True)
        for size in (1, 7, 100):
            told = engines.Told("FOLDER"); self.assertEqual(b"".join([*(told.take(whole[at:at + size]) for at in range(0, len(whole), size)), told.take(b"", last=True)]), once); self.assertEqual(told.answer, "It is done — “yes”.")
    def test_what_is_no_such_line_stays_as_it_is(self):
        self.assertEqual(self.said([self.program(["plain words", "[1, 2]", '{"type": 5}']), "-p", "{task}"]).splitlines(), ["plain words", "[1, 2]", '{"type": 5}'])
    def test_why_it_failed_is_still_its_last_words(self):
        with self.assertRaises(engines.Failed) as found: self.said([self.program([says({"type": "text", "text": "working"}), {"type": "result", "is_error": True, "result": "You are out of luck"}], ends=1), "-p", "{task}"])
        self.assertIn("You are out of luck", str(found.exception))
    def test_another_program_or_one_told_how_to_answer_is_started_as_its_owner_wrote_it(self):
        for command in (["grok", "-p", "x"], ["claude", "-p", "x", "--output-format", "json"], ["claude", "-p", "--", "x"], ["claude", "x"], ["env", "claude", "-p", "x"]): self.assertEqual(engines.telling(command), (), command)
        self.said([self.program(["{}"], name="other"), "-p", "{task}"]); self.assertEqual((self.top / "words").read_text(), "['-p', 'do it']")

    def test_what_changed_so_far_is_read_with_git(self):
        home = type("Home", (), {"data": self.top})(); name = "fix-0123456789"; self.assertIsNone(service.touched(home, "example", name)); folder = self.top / "work2"
        folder = self.top / "work/example" / name; folder.mkdir(parents=True); run.git(folder, "init", "-q"); (folder / "a.py").write_text("one\ntwo\n"); run.git(folder, "add", "-A"); run.git(folder, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")
        self.assertIsNone(service.touched(home, "example", name)); (folder / "a.py").write_text("one\n2\n3\n"); (folder / "new <b>.py").write_text("x"); found = service.touched(home, "example", name)
        self.assertEqual(found, {"files": 2, "added": 3, "removed": 1, "paths": ["a.py", "new <b>.py"]}); self.assertIsNone(service.touched(home, "example", "../" + name))
        (folder / "out").symlink_to("/etc/passwd"); unknown = service.touched(home, "example", name); self.assertEqual((unknown["files"], unknown["added"]), (3, None)); self.assertNotIn("+", ui.so_far(unknown, None)); (folder / "out").unlink()   # a link is not followed to be counted
        drawn = ui.so_far(found, {"text": "· Reads a.py\n· Edits <a.py>\n"}); self.assertIn("2 files changed so far", drawn); self.assertIn("Edits &lt;a.py&gt;", drawn); self.assertNotIn("<b>.py", drawn); self.assertEqual(ui.so_far(None, None), "")


if __name__ == "__main__":
    unittest.main()
