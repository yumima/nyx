# SPDX-License-Identifier: AGPL-3.0-only
"""What a command says that was typed wrong, and what a cycle says that had nothing to do: the next step, never a wall of help or nothing at all."""
import contextlib, io, os, pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})


class PlainAnswers(Fixture):
    def command(self, *args):
        out = io.StringIO()
        with unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), contextlib.redirect_stdout(out), unittest.mock.patch.object(sys, "stdin", io.StringIO("")):
            code = nyx.main(list(args))
        return code, out.getvalue()
    def test_a_command_typed_wrong_is_answered_with_how_it_is_written_and_no_more(self):
        for typed, there, not_there in ((("connect", "acount", "x"), "nyx connect app <application>", "nyx inbox"), (("connect", "account", "x"), "nyx connect account <application> <address>", "nyx connect app"),
                                        (("approve",), "nyx approve <id>", "nyx reject"), (("cases",), "nyx cases <checkout>", "nyx draft"), (("compare", "x"), "nyx compare <checkout> <job> <file>", "nyx study"), (("uninstall", "--prge"), "nyx uninstall [--purge]", "nyx update")):
            code, said = self.command(*typed); self.assertEqual(code, 2, typed); self.assertIn(there, said); self.assertNotIn(not_there, said)
        self.assertEqual(self.command("upate"), (2, "nyx has no command 'upate'; did you mean nyx update? nyx help lists every one\n"))
        for asked in ("help", "--help", "-h"): self.assertEqual(self.command(asked), (0, nyx.__doc__ + "\n"))
        self.assertEqual(self.command(), (2, nyx.__doc__ + "\n"))
    def test_every_command_there_is_is_known_to_the_help(self):
        import re
        text = pathlib.Path(nyx.__file__).read_text(encoding="utf-8"); text = text[text.index("def operate("):]   # where the commands are told apart
        names = set(re.findall(r'name == "([a-z]+)"', text)) | {word for group in re.findall(r'name in \(([^)]*)\)', text) for word in re.findall(r'"([a-z]+)"', group)}
        self.assertTrue({"recover", "restore", "uninstall", "status"} <= names)
        for name in sorted(names - {"help"}):
            out = io.StringIO()
            with contextlib.redirect_stdout(out): nyx.usage(name)
            self.assertIn(f"nyx {name}", out.getvalue()); self.assertNotIn("has no command", out.getvalue(), name)
    def test_a_cycle_with_nothing_to_do_says_what_is_missing(self):
        path = self.app / ".nyx/app.toml"; path.write_text(path.read_text().replace("enabled = true", "enabled = false")); self.commit("off")
        code, said = self.command("run", "--once"); self.assertEqual(code, 0); self.assertIn("no job is switched on. enabled = true", said)
        (self.home.config / "apps").write_text(""); self.assertIn("no application is listed. nyx add", self.command("run", "--once")[1])


if __name__ == "__main__":
    unittest.main()
