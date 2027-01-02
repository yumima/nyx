# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx goes on while its window is closed only where its owner switched that on, and what it writes for that is what systemd and launchd read."""
import os, pathlib, plistlib, re, shutil, subprocess, sys, tempfile, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, ops

ROOT = pathlib.Path(__file__).resolve().parents[1]


class Background(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory(); self.addCleanup(held.cleanup); self.top = pathlib.Path(held.name); self.script = self.top / 'my "50%" $tools' / "nyx.py"; self.script.parent.mkdir(); self.script.write_text("")
        self.said, self.up, self.fails, self.usual, self.elsewhere = [], False, "", True, ""; self.home = types.SimpleNamespace(data=self.top / "data")
        environment = {name: value for name, value in os.environ.items() if name != "XDG_CONFIG_HOME"} | {"HOME": str(self.top)}
        for one in (unittest.mock.patch.dict(os.environ, environment, clear=True), unittest.mock.patch.object(ops, "asked", self.answers), unittest.mock.patch.object(ops, "SETTLE", 0), unittest.mock.patch("desktop.elsewhere", lambda: self.elsewhere),
                    unittest.mock.patch.object(ops, "is_the_services", lambda home: self.usual), unittest.mock.patch.object(ops.shutil, "which", lambda name: "/bin/" + name)): one.start(); self.addCleanup(one.stop)
    def answers(self, *words, wait=60):
        words = [str(word) for word in words]; self.said.append(words)
        if "enable" in words or "bootstrap" in words:
            if self.fails: return 1, "", self.fails
            self.up = True
        if "disable" in words or "bootout" in words: self.up = False
        if "is-active" in words: return 0, "active" if self.up else "inactive", ""
        if "print" in words: return (0, "state = running", "") if self.up else (1, "", "Could not find service")
        return 0, "", ""
    def on(self): return ops.stay_on(self.home, self.script, True)
    def off(self): return ops.stay_on(self.home, self.script, False)
    def now(self): return ops.stays_on(self.home, self.script)

    def test_it_is_switched_on_and_off_and_nothing_is_left(self):
        for mac in (False, True):
            with self.subTest(mac=mac), unittest.mock.patch.object(ops, "MAC", mac):
                self.assertEqual(self.now(), ("off", "")); self.assertTrue(self.on()[1]); self.assertEqual(self.now(), ("on", "")); self.assertTrue(ops.starts(ops.loop_file(), self.script)); self.assertTrue(self.on()[1])
                self.assertTrue(self.off()[1]); self.assertFalse(ops.loop_file().exists()); self.assertEqual(self.now(), ("off", "")); self.assertTrue(self.off()[1])
    def test_what_does_not_start_leaves_nothing_half_made(self):
        self.fails = "no such thing"; said, ok = self.on(); self.assertFalse(ok); self.assertIn("no such thing", said); self.assertFalse(ops.loop_file().exists())
    def test_a_service_of_another_making_another_home_and_another_session_are_left_alone(self):
        unit = ops.loop_file(); unit.parent.mkdir(parents=True)
        for text in ("[Service]\nExecStart=python3 /opt/other/nyx.py run\n", "by hand"):
            unit.write_text(text)
            for press in (self.on, self.off): self.assertFalse(press()[1]); self.assertEqual(unit.read_text(), text)
        unit.unlink(); self.usual = False; self.assertFalse(self.on()[1]); self.usual, self.elsewhere = True, "the home folder in use is not this account's own"; self.assertFalse(self.on()[1]); self.assertFalse(unit.exists())
        self.assertFalse([words for words in self.said if {"enable", "disable"} & set(words)])
    def test_only_the_command_and_the_page_switch_it(self):
        self.assertEqual({path.name for path in ROOT.glob("*.py") if re.search(r"ops\.stay_on\(", path.read_text())}, {"ui.py", "nyx.py"})
    def test_launchd_is_given_a_list_it_can_read(self):
        with unittest.mock.patch.object(ops, "MAC", True): self.on(); told = plistlib.loads(ops.loop_file().read_bytes()); self.assertEqual(told["ProgramArguments"], [sys.executable, str(self.script.resolve()), "run"])


@unittest.skipUnless(shutil.which("systemd-analyze"), "systemd is not here")
class RealSystemd(unittest.TestCase):
    """systemd's own reading of the unit: nothing is started, and no session is asked."""
    def test_systemd_reads_the_unit_as_it_is_meant(self):
        with tempfile.TemporaryDirectory() as top:
            script = pathlib.Path(top) / 'my "50%" $tools' / "nyx.py"; script.parent.mkdir(); script.write_text(""); unit = pathlib.Path(top) / "nyx.service"
            with unittest.mock.patch.object(ops, "loop_file", lambda: unit), unittest.mock.patch.object(ops, "stays_on", lambda home, script: ("off", "")), unittest.mock.patch.object(ops, "loop_state", lambda: "on"), unittest.mock.patch.object(ops, "asked", lambda *words, **more: (0, "", "")), unittest.mock.patch.object(ops, "SETTLE", 0), unittest.mock.patch.object(ops, "MAC", False): self.assertTrue(ops.stay_on(None, script, True)[1])
            read = lambda: subprocess.run(["systemd-analyze", "--user", "--man=no", "verify", str(unit)], capture_output=True, text=True, timeout=30, env={**os.environ, "HOME": top, "XDG_RUNTIME_DIR": top})
            said = read(); text = unit.read_text(); unit.write_text(text.replace("ExecStart=", "ExecStart=/no/such/program ")); wrong = read()
            if "/no/such/program" not in wrong.stderr: self.skipTest(f"systemd reads no unit here: {wrong.stderr.strip()[:200]}")
            self.assertEqual((said.returncode, [line for line in said.stderr.splitlines() if str(unit) in line]), (0, []))   # it also names what it finds in units of others


if __name__ == "__main__": unittest.main()
