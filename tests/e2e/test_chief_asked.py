# SPDX-License-Identifier: AGPL-3.0-only
"""The owner names a chief and asks it in the terminal: sealed, in a copy of the main branch that it can't change anything by."""
import unittest
import world

CHIEF = '''#!/usr/bin/env python3
"""A stand-in for a coding agent asked as a model, and as a chief: then it reads a file, says how it was started and tries to write."""
import pathlib, sys
if not (pathlib.Path.home() / ".claude/signed-in").is_file(): sys.exit("Not logged in. Please run /login")
if "--- the owner asks ---" not in sys.argv[2]: print('{"ok": true}'); sys.exit(0)
print("the price is", pathlib.Path("price.txt").read_text().strip())
print("started with", *sys.argv[3:])
try: pathlib.Path("price.txt").write_text("0\\n")
except OSError: pass
'''


class ChiefAsked(world.World):
    def test_the_chief_answers_from_the_main_branch_and_changes_nothing(self):
        self.agent(); (self.home / ".local/bin/claude").write_text(CHIEF); self.begin()
        self.nyx("connect", "engine", "claude-code-strong")
        self.assertEqual(self.settings()["engines"]["claude-code-strong"]["only_reads"], ["--tools", "Read,Glob,Grep", "--strict-mcp-config", "--restricted"])
        question = "What is the price?"
        self.assertIn('chief = "claude-code-strong" under [applications.shop]', self.nyx("chief", "shop", question, code=4))
        host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\nchief = "claude-code-strong"\n')
        before = self.git("rev-parse", "origin/main", "HEAD")
        said = self.nyx("chief", "shop", question)
        self.assertIn("the price is 10", said); self.assertIn("--strict-mcp-config", said)
        self.assertEqual((self.app / "price.txt").read_text(), "10\n"); self.assertEqual(self.git("rev-parse", "origin/main", "HEAD"), before); self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertIn(question, self.nyx("chief", "shop"))   # kept for the owner
        log = self.nyx("log"); self.assertIn("chief", log); self.assertIn("started", log); self.assertIn("answered", log); self.assertNotIn(question, log); self.assertNotIn("the price is", log)
        self.nyx("stop"); self.assertIn("nyx resume", self.nyx("chief", "shop", question, code=4))


if __name__ == "__main__":
    unittest.main()
