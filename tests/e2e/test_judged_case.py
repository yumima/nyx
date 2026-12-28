# SPDX-License-Identifier: AGPL-3.0-only
"""A judged change becomes a case, end to end: the owner asks, a coding agent builds, the owner judges, merges the printed case, and the job is graded on it."""
import pathlib, sys, tomllib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world


class JudgedCase(world.World):
    def test_a_change_the_owner_judged_right_is_printed_as_a_case_and_grades_its_job(self):
        self.begin(); self.agent(); self.nyx("connect", "engine", "claude-code"); host = self.config / "host.toml"; host.write_text(host.read_text() + '\n[applications.shop]\ntests = "open"\n')
        began = self.git("rev-parse", "origin/main"); self.nyx("ask", "shop", "builder", "Make the price 12, with a test."); self.nyx("run", "--once"); (pull,) = self.items("pull-request")
        self.assertIn("judge it first", self.nyx("case", pull["id"][:8], code=4)); self.nyx("judge", pull["id"][:8], "right")
        self.assertIn("1 case; a change to it can be judged from 6 on; 1 more can be made of judged items", self.nyx("cases", str(self.app)))
        text = self.nyx("case", pull["id"][:8]); (case,) = tomllib.loads(text)["case"]
        self.assertEqual(case, {"input": "Make the price 12, with a test.", "at": began, "makes": 1, "changes": ["price.txt", "test_price.sh"], "passes": True}); self.assertEqual(self.git("status", "--porcelain"), "")
        kept = self.app / ".nyx/cases/builder.toml"; kept.write_text(kept.read_text() + "\n" + text); self.merge()
        said = self.nyx("cases", str(self.app)); self.assertIn("2 of 2", said); self.assertIn("2 cases; a change to it can be judged from 6 on; 0 more", said)
        _, ask = self.page(); self.assertIn("As a case for .nyx/cases/builder.toml", ask("GET", f"/?item={pull['id']}")[1]); self.assertIn("2 cases; a change to it", ask("GET", "/?app=shop&box=job/builder")[1])


if __name__ == "__main__":
    unittest.main()
