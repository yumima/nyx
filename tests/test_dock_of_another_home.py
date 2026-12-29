# SPDX-License-Identifier: AGPL-3.0-only
"""The dock is the live session's, while its list is read from the home folder the environment names. Where that is not
the account's own, the list read is not the dock's, and written back it would replace what the owner put there."""
import os, pathlib, plistlib, sys, tempfile, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1])]
import desktop

LEFT = "the dock is left alone: "


class AnotherHome(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.top = pathlib.Path(folder.name).resolve(); self.own, self.other = self.top / "own", self.top / "other"
        for home in (self.own, self.other): (home / ".config").mkdir(parents=True)
        self.calls, self.held, self.session, self.gnome = [], "['files.desktop']", "", True
        for one in (unittest.mock.patch.object(desktop, "MAC", False), unittest.mock.patch.object(desktop, "asked", self.asked),
                    unittest.mock.patch.object(desktop, "account_home", lambda: self.own)):
            one.start(); self.addCleanup(one.stop)
    def asked(self, *words):
        if words[0] == "systemctl": return (False, "", "no bus") if self.session is None else (True, f"LANG=C.UTF-8\n{self.session}\n", "")
        if not self.gnome: return False, "", "gsettings: FileNotFoundError"
        if words[0] == "defaults": return True, plistlib.dumps({"persistent-apps": []}).decode(), ""
        if words[1] == "set": self.calls.append(words); self.held = words[4]
        return True, self.held, ""
    def at(self, home, config=""): return unittest.mock.patch.dict(os.environ, {"HOME": str(home), "XDG_CONFIG_HOME": str(config)})
    def left_alone(self):
        said, again = desktop.in_dock(); self.assertTrue(said.startswith(LEFT), said); self.assertTrue(again)
        self.held = "['files.desktop', 'nyx.desktop']"; self.assertTrue(desktop.undock()); self.assertEqual(self.calls, [])

    def test_with_another_home_the_dock_is_not_written(self):
        with self.at(self.other): self.left_alone()
    def test_nor_on_macos(self):
        with self.at(self.other), unittest.mock.patch.object(desktop, "MAC", True): self.left_alone()
    def test_nor_with_settings_kept_in_another_folder(self):
        for config in (self.other / ".config", "not/absolute"):   # GNOME reads the second too, from the folder it is started in
            with self.subTest(config=config), self.at(self.own, config): self.held = "['files.desktop']"; self.left_alone()
    def test_nor_where_only_the_session_keeps_them_elsewhere(self):
        self.session = f"XDG_CONFIG_HOME={self.other / '.config'}"
        with self.at(self.own): self.left_alone()
    def test_a_session_that_keeps_them_elsewhere_too_has_its_dock_changed(self):
        self.session = f"XDG_CONFIG_HOME={self.other / '.config'}"
        with self.at(self.own, self.other / ".config"): self.assertEqual(desktop.in_dock(), ("in the dock", False)); self.assertEqual(desktop.undock(), "")
    def test_without_gnome_that_is_what_is_said(self):
        self.gnome = False
        with self.at(self.other): self.assertEqual(desktop.in_dock(), ("no GNOME here: Nyx was put in no dock", False))
    def test_nor_for_an_account_whose_home_is_not_known(self):
        with self.at(self.own), unittest.mock.patch.object(desktop, "account_home", lambda: None): self.left_alone()
    def test_the_accounts_own_home_is_known_however_it_is_written(self):
        link = self.top / "link"; link.symlink_to(self.own)
        for home, config in ((self.own, ""), (link, ""), (self.own, self.own / ".config"), (self.own, ".config")):
            for self.session in ("", None):   # None: no systemd to ask
                with self.subTest(home=home, config=config, session=self.session), self.at(home, config):
                    self.held = "['files.desktop']"; self.assertEqual(desktop.in_dock(), ("in the dock", False)); self.assertEqual(self.held, "['files.desktop', 'nyx.desktop']")
                    self.assertEqual(desktop.undock(), ""); self.assertEqual(self.held, "['files.desktop']")


if __name__ == "__main__":
    unittest.main()
