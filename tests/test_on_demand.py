# SPDX-License-Identifier: AGPL-3.0-only
"""The person starts Nyx: init writes and names no service, and one that starts it at each login is said, never touched."""
import contextlib, io, os, pathlib, plistlib, shlex, shutil, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import desktop, nyx, ops
import test_ops, test_path

SCRIPT = pathlib.Path(nyx.__file__).resolve()
SAID = "a service starts Nyx at each login; to end that: systemctl --user disable --now nyx.service\n"


class OnDemand(test_ops.Fixture):
    def setUp(self):
        super().setUp()
        self.config = self.root / "new/config"
        env = {"HOME": str(self.root / "user"), "XDG_CONFIG_HOME": str(self.root / "xdg"), "NYX_CONFIG": str(self.config), "NYX_DATA": str(self.root / "new/data")}
        for one in (unittest.mock.patch.dict(os.environ, env), unittest.mock.patch.object(ops, "MAC", False)):
            one.start(); self.addCleanup(one.stop)
    def command(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): code = nyx.main(list(args))
        return code, out.getvalue()
    def enabled(self, script):
        """A unit of the account that runs this script, enabled at login. Returns the unit and the link that enables it."""
        unit = ops.loop_file(); link = unit.parent / "default.target.wants/nyx.service"
        link.parent.mkdir(parents=True, exist_ok=True); unit.write_text(test_path.UNIT.format(python="/usr/bin/python3", nyx=script))
        if not link.is_symlink(): link.symlink_to(unit)
        return unit, link

    def test_init_writes_no_service_and_names_none(self):
        for mac in (False, True):
            with self.subTest(mac=mac), unittest.mock.patch.object(ops, "MAC", mac):
                shutil.rmtree(self.config, ignore_errors=True)
                code, said = self.command("init", "the-owner"); self.assertEqual(code, 0, said)
                self.assertEqual(sorted(path.name for path in self.config.iterdir()), ["apps", "host.toml"])
                for word in ("systemctl", "launchctl", "loginctl"): self.assertNotIn(word, said)
                self.assertLess(said.index("nyx desktop"), said.index("nyx connect")); self.assertLess(said.index("nyx connect"), said.index("nyx add"))
                self.assertFalse(os.path.lexists(ops.loop_file()))
    def test_one_enabled_at_login_is_said_once_and_not_touched(self):
        with unittest.mock.patch.object(ops, "update", return_value=("already at v9.9.9", True)), unittest.mock.patch.object(ops, "moved", return_value=("", True)), \
                unittest.mock.patch.object(desktop, "run", return_value=0), unittest.mock.patch.object(ops, "asked") as asked:
            unit, link = self.enabled(SCRIPT); text = unit.read_text()
            self.assertEqual(self.command("update"), (0, "already at v9.9.9\n" + SAID))
            self.assertEqual(self.command("update", "--moved"), (0, SAID)); self.assertEqual(self.command("desktop"), (0, SAID))
            asked.assert_not_called(); self.assertEqual(unit.read_text(), text); self.assertTrue(link.is_symlink())
            self.enabled("/opt/other/nyx.py"); self.assertEqual(self.command("desktop"), (0, ""))   # another Nyx's
            self.enabled(SCRIPT); link.unlink(); self.assertEqual(self.command("desktop"), (0, ""))   # there, and not enabled at login
            unit.unlink(); self.assertEqual(self.command("update"), (0, "already at v9.9.9\n"))
    def test_one_whose_file_is_gone_is_said_by_init_too(self):   # what an earlier version told its owner to do leaves this
        unit, link = self.enabled(SCRIPT); unit.unlink(); unit.symlink_to(self.root / "nowhere/nyx.service")
        code, said = self.command("init", "the-owner"); self.assertEqual(code, 0)
        self.assertIn("its file is gone; to clear it: systemctl --user disable nyx.service\n", said); self.assertTrue(unit.is_symlink())
    def test_on_macos_the_agent_that_starts_at_login_is_said(self):
        with unittest.mock.patch.object(ops, "MAC", True):
            self.assertEqual(ops.at_login(SCRIPT), [])
            loop = ops.loop_file(); loop.parent.mkdir(parents=True)
            loop.write_bytes(plistlib.dumps({"Label": ops.AGENT, "ProgramArguments": ["/usr/bin/python3", str(SCRIPT), "run"]}))
            (line,) = ops.at_login(SCRIPT)
            self.assertIn(f"rm {shlex.quote(str(loop))} && launchctl bootout gui/{os.getuid()}/{ops.AGENT}", line); self.assertTrue(loop.is_file())


if __name__ == "__main__":
    unittest.main()
