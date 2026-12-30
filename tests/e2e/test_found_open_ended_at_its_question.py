# SPDX-License-Identifier: AGPL-3.0-only
"""`nyx open <folder> "<goal>"` asks before it opens a project, and an owner who ends the input there (Ctrl-D) is shown a Python traceback and the code 1, not that nothing was opened."""
import pathlib, subprocess, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class OpenEndedAtItsQuestion(world.World):
    def test_ending_the_input_at_a_question_opens_nothing_and_says_so(self):
        self.agent(); self.nyx("init", "me"); self.nyx("connect", "engine", "claude-code"); self.nyx("connect", "engine", "claude-code-strong")
        pub = self.home / "pub"; pub.mkdir(); (pub / "price.txt").write_text("5\n"); (pub / "test.sh").write_text("test -s price.txt\n")
        for words in (("init", "-q", "-b", "main"), ("add", "-A"), ("commit", "-qm", "first")): subprocess.run(["git", "-C", str(pub), *words], check=True, capture_output=True, env=self.env)
        for typed in (["\x04"], ["", "y", "\x04"]):   # Ctrl-D at the first question, how it is tested, and at the last, whether posts are written
            with self.subTest(answered=len(typed) - 1):
                said = self.nyx("open", str(pub), "The price is right.", typed=typed, code=4)   # as `nyx new` and `nyx connect` end when they are left at a question
                self.assertIn("How is it tested?", said); self.assertIn("nothing was opened", said)
                self.assertFalse((self.config / "projects/pub").exists()); apps = self.config / "apps"; self.assertNotIn(str(pub), apps.read_text() if apps.exists() else "")


if __name__ == "__main__":
    unittest.main()
