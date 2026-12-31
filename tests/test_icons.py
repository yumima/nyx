# SPDX-License-Identifier: AGPL-3.0-only
"""Nyx's icon on the desktop and in the dock: put there by one command, and by the installer once, and taken away by the removal."""
import ast, contextlib, io, os, pathlib, plistlib, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import desktop, nyx, ops
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
ROOT = pathlib.Path(__file__).resolve().parents[1]
OTHERS = ["é.desktop", "it's.desktop", "files.desktop"]
TILE = {"GUID": 1234567890, "tile-data": {"book": b"\x00\x01\xff", "file-label": "Café & more", "file-data": {"_CFURLString": "file:///Applications/Other.app/", "_CFURLStringType": 15}}, "tile-type": "file-tile"}
ICON = "Nyx's icon in the dock"

GIT = '''#!/bin/sh
case "$*" in
    *"config nyx.icon") [ -f "$2/.git/icon" ] && echo yes ;;
    clone*) for last; do :; done; mkdir -p "$last/.git"; cp "$FAKE_NYX" "$last/nyx.py" ;;
    *rev-parse*) echo 1234567 ;;
    *" tag "*) echo v1.0.0 ;;
esac
'''
NYX = 'import os, pathlib, sys\nif sys.argv[1] == "desktop": pathlib.Path(__file__).with_name(".git").joinpath("icon").touch(); print("in the dock")\nwith open(os.environ["FAKE_LOG"], "a") as log: log.write(" ".join(sys.argv[1:]) + "\\n")\n'


class Programs:
    """In the place of the desktop's programs: GNOME's list as text, macOS's as its entries, and every call."""
    def __init__(self, desk): self.desk, self.gnome, self.mac, self.calls, self.missing, self.deaf = desk, repr(OTHERS), [TILE], [], set(), False
    def __call__(self, *words):
        self.calls.append(words)
        if words[0] in self.missing: return False, "", f"{words[0]}: FileNotFoundError"
        if words[0] == "systemctl": return True, "", ""
        if words == ("xdg-user-dir", "DESKTOP"): return True, f"{self.desk}\n", ""
        if words == ("gsettings", "get", "org.gnome.shell", "favorite-apps"): return True, f"{self.gnome}\n", ""
        if words == ("defaults", "export", "com.apple.dock", "-"): return True, plistlib.dumps({"persistent-apps": self.mac, "tilesize": 48}).decode(), ""
        if self.writes(words):
            if self.deaf: return True, "", ""
            if words[0] == "gsettings":
                _, _, schema, key, self.gnome = words; assert (schema, key) == ("org.gnome.shell", "favorite-apps"), words
            else:
                _, _, domain, key, how, *tiles = words; assert (domain, key) == ("com.apple.dock", "persistent-apps") and how in ("-array", "-array-add"), words
                self.mac = [*(self.mac if how == "-array-add" else []), *(plistlib.loads(f'<plist version="1.0">{one}</plist>'.encode()) for one in tiles)]
            return True, "", ""
        assert words[0] in ("gio", "killall"), words
        return True, "", ""
    @staticmethod
    def writes(words): return words[:2] in (("gsettings", "set"), ("defaults", "write"))
    def written(self): return [words for words in self.calls if self.writes(words)]


class Icons(Fixture):
    def setUp(self):
        super().setUp()
        self.user = self.root / "user"; self.desk = self.user / "Desktop"; self.desk.mkdir(parents=True); self.programs = Programs(self.desk)
        self.entry, self.picture, self.icon = self.user / ".local/share/applications/nyx.desktop", self.user / ".local/share/icons/hicolor/scalable/apps/nyx.svg", self.desk / "nyx.desktop"
        for one in (unittest.mock.patch.dict(os.environ, {"HOME": str(self.user), "PATH": "/opt/an agent/bin:/usr/bin", "NYX_HOME": "", "XDG_CONFIG_HOME": ""}),
                    *(unittest.mock.patch.object(module, "MAC", False) for module in (desktop, ops)), unittest.mock.patch.object(desktop, "asked", self.programs),
                    unittest.mock.patch.object(desktop, "account_home", lambda: self.user)):
            one.start(); self.addCleanup(one.stop)
    def add(self):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said): code = nyx.command(self.home, "desktop", ["--install"], None, None)
        return code, said.getvalue()
    def removal(self):
        """What the removal says of the icons: the paths it names, what removes them, and what stays."""
        plan = ops.leaving(self.home, False)
        (paths, act), = [(paths, act) for name, paths, act in plan["steps"] if name == "window's entry"] or [([], lambda: None)]
        return paths, act, plan["stays"]
    def favorites(self): return ast.literal_eval(self.programs.gnome)
    def files(self): return [path for path in (self.entry, self.picture, self.icon) if os.path.lexists(path)]

    def test_the_icon_is_put_on_the_desktop_and_at_the_end_of_the_dock(self):
        code, said = self.add(); self.assertEqual(code, 0, said)
        text = self.entry.read_text(encoding="utf-8"); self.assertEqual(self.icon.read_text(encoding="utf-8"), text); self.assertTrue(os.access(self.icon, os.X_OK))
        self.assertIn('\nExec=env "PATH=/opt/an agent/bin:/usr/bin" ', text)
        self.assertIn(("gio", "set", str(self.icon), "metadata::trusted", "true"), self.programs.calls)
        self.assertEqual(self.favorites(), [*OTHERS, "nyx.desktop"]); self.assertEqual(desktop.listed(), [self.entry, self.picture, self.icon])
        self.assertIn(f"\non the desktop: {self.icon}\nin the dock\n", said)
    def test_asked_again_it_changes_nothing(self):
        def now(): return [(path.read_bytes(), path.stat().st_mode) for path in self.files()], self.programs.gnome
        self.add(); before = now(); code, said = self.add()
        self.assertEqual(code, 0, said); self.assertEqual(now(), before); self.assertEqual(len(before[0]), 3); self.assertEqual(len(self.programs.written()), 1)
        self.assertIn("already on the desktop", said); self.assertIn("already in the dock", said)
    def test_an_empty_dock_takes_it_and_a_list_that_cant_be_read_is_left_alone(self):
        self.programs.gnome = "@as []"; self.assertEqual(self.add()[0], 0); self.assertEqual(self.favorites(), ["nyx.desktop"])
        for odd in ("", "nonsense(", "[1, 2]", "{'a': 1}"):
            with self.subTest(odd=odd):
                self.programs.gnome = odd; self.programs.calls.clear(); code, said = self.add()
                self.assertEqual(code, 0, said); self.assertEqual(self.programs.written(), []); self.assertEqual(self.programs.gnome, odd); self.assertIn("the dock is left alone", said)
    def test_a_computer_without_a_desktop_or_a_dock_is_told_so(self):
        self.programs.missing, self.programs.desk = {"gsettings"}, self.user; code, said = self.add()
        self.assertEqual(code, 0, said); self.assertIn("no desktop folder here", said); self.assertIn("no GNOME here", said); self.assertFalse((self.user / "nyx.desktop").exists())
        self.programs.missing, self.programs.desk, self.programs.deaf = {"gio"}, self.desk, True; code, said = self.add()
        self.assertEqual(code, 0, said); self.assertIn("not put in the dock", said); self.assertIn("not marked as trusted", said); self.assertEqual(self.favorites(), OTHERS)
    def test_the_removal_takes_it_away_and_leaves_the_others_as_they_were(self):
        self.add(); self.programs.gnome = repr(["nyx.desktop", *OTHERS]); paths, act, _ = self.removal()
        self.assertIn(self.icon, paths); self.assertIn(ICON, paths); self.assertEqual(len(self.files()), 3)
        act(); self.assertEqual(self.favorites(), OTHERS); self.assertEqual(self.files(), [])
        self.add(); self.programs.gnome = "nonsense("; paths, act, stays = self.removal()
        self.assertTrue(any(line.startswith("the dock: ") for line in stays), stays); self.assertNotIn(ICON, paths)
        act(); self.assertEqual(self.programs.gnome, "nonsense("); self.assertEqual(self.files(), [])
    def test_a_dock_that_keeps_it_keeps_the_entry_and_a_second_run_finishes(self):
        self.add(); self.programs.deaf = True
        with self.assertRaises(ops.Left): self.removal()[1]()
        self.assertEqual(len(self.files()), 3)
        self.programs.deaf = False; self.removal()[1](); self.assertEqual(self.files(), []); self.assertEqual(self.favorites(), OTHERS)
    def test_what_starts_another_nyx_is_left_until_that_one_is_gone(self):
        other = self.root / "other/nyx.py"; other.parent.mkdir(); other.write_text("")
        text = f"[Desktop Entry]\nExec=/usr/bin/python3 {other} desktop\n"
        self.icon.write_text(text); code, said = self.add(); mine = self.entry.read_text(encoding="utf-8")
        self.assertEqual(code, 0, said); self.assertIn("left alone, it is not this Nyx's", said); self.assertEqual(self.icon.read_text(), text)
        self.removal()[1](); self.assertEqual(self.files(), [self.icon]); self.assertEqual(self.icon.read_text(), text)
        self.entry.write_text(text); self.programs.gnome = held = repr(["nyx.desktop", *OTHERS]); self.programs.calls.clear()   # now the other holds the applications entry
        def left(): self.assertEqual(self.entry.read_text(), text); self.assertEqual(self.programs.gnome, held); self.assertEqual(self.programs.written(), [])
        code, said = self.add(); self.assertEqual(code, 1, said); self.assertIn(f"{self.entry} does not start this Nyx", said); self.assertFalse(self.picture.exists()); left()
        self.icon.write_text(mine, encoding="utf-8"); paths, act, _ = self.removal(); self.assertEqual(paths, [self.icon])   # this Nyx's own icon goes, the dock's is the other's
        act(); self.assertEqual(self.files(), [self.entry]); left()
        other.unlink(); code, said = self.add(); self.assertEqual(code, 0, said); self.assertEqual(self.entry.read_text(encoding="utf-8"), mine)
    def test_on_macos_the_desktop_links_to_the_application_and_the_dock_holds_it(self):
        app, link = self.user / "Applications/Nyx.app", self.desk / "Nyx.app"
        with unittest.mock.patch.object(desktop, "MAC", True), unittest.mock.patch.object(ops, "MAC", True):
            code, said = self.add(); self.assertEqual(code, 0, said); self.assertEqual(os.readlink(link), str(app))
            first, added = self.programs.mac; self.assertEqual(first, TILE); self.assertTrue(desktop.nyx_in(added)); self.assertIn(("killall", "Dock"), self.programs.calls)
            self.programs.mac = held = [TILE, {"GUID": 7, "tile-data": {"file-data": {"_CFURLString": app.as_uri() + "/", "_CFURLStringType": 15}}}]   # as the dock writes it anew
            self.programs.calls.clear(); code, said = self.add()
            self.assertEqual(code, 0, said); self.assertIn("already on the desktop", said); self.assertIn("already in the dock", said)
            self.assertEqual(self.programs.mac, held); self.assertEqual(self.programs.written(), []); self.assertNotIn(("killall", "Dock"), self.programs.calls)
            paths, act, _ = self.removal(); self.assertEqual(paths, [app, link, ICON])
            act(); self.assertEqual(self.programs.mac, [TILE]); self.assertFalse(os.path.lexists(link)); self.assertFalse(app.exists())
            link.symlink_to("/opt/Nyx.app"); code, said = self.add(); self.assertEqual(code, 0, said); self.assertIn("left alone, it is not this Nyx's", said)
            self.removal()[1](); self.assertEqual(os.readlink(link), "/opt/Nyx.app"); self.assertFalse(app.exists())
    def test_on_macos_an_application_of_that_name_whose_program_is_called_otherwise_is_left(self):
        app = self.user / "Applications/Nyx.app"; (app / "Contents/MacOS").mkdir(parents=True); (app / "Contents/Info.plist").write_text("another's"); (app / "Contents/MacOS/NyxApp").write_text("")
        with unittest.mock.patch.object(desktop, "MAC", True), unittest.mock.patch.object(ops, "MAC", True):
            code, said = self.add(); self.assertEqual(code, 1, said); self.assertEqual((app / "Contents/Info.plist").read_text(), "another's"); self.assertEqual(self.programs.written(), [])
            self.assertFalse((app / "Contents/MacOS/nyx").exists()); self.removal()[1](); self.assertTrue((app / "Contents/MacOS/NyxApp").exists())
            (app / "Contents/MacOS/NyxApp").unlink(); (app / "Contents/Info.plist").write_text(desktop.PLIST); self.assertEqual(self.add()[0], 0)   # one of its own that was cut short
    def test_another_nyx_is_known_whatever_its_folder_is_called(self):
        for name in ("100%", "a $b `c` \"d\" 'e' \\f", "plain"):
            with self.subTest(folder=name):
                other = self.root / name / "nyx.py"; other.parent.mkdir(); other.write_text(""); self.entry.parent.mkdir(parents=True, exist_ok=True)
                line = f"Exec=env {desktop.exec_word('PATH=/a b:/c')} /usr/bin/python3 {desktop.exec_word(other)} desktop"
                self.assertEqual(desktop.exec_words(line), ["env", "PATH=/a b:/c", "/usr/bin/python3", str(other), "desktop"])
                self.entry.write_text(f"[Desktop Entry]\n{line}\n"); self.assertFalse(desktop.free(self.entry)); other.unlink(); self.assertTrue(desktop.free(self.entry))
        for line in ("Exec=/usr/bin/python3 /gone/100%/nyx.py desktop", "Exec=/usr/bin/python3 /gone/my nyx.py desktop", 'Exec=python3 "/gone/nyx.py desktop'):   # what can't be told is another's
            self.entry.write_text(f"{line}\n"); self.assertFalse(desktop.free(self.entry), line)
    def test_a_dock_that_does_not_answer_is_not_taken_for_none(self):
        self.add(); real = desktop.asked
        def silent(*words): return (False, "", "gsettings: TimeoutExpired") if words[:2] == ("gsettings", "get") else real(*words)
        with unittest.mock.patch.object(desktop, "asked", silent):
            self.assertIn("the dock is left alone: gsettings: TimeoutExpired", self.add()[1])
            self.assertTrue(any("gsettings: TimeoutExpired; if Nyx is in it, take it out by hand" in line for line in self.removal()[2]))
        _, act, _ = self.removal()
        with unittest.mock.patch.object(desktop, "asked", silent), self.assertRaises(ops.Left): act()
        self.assertEqual(len(self.files()), 3); act(); self.assertEqual(self.favorites(), OTHERS); self.assertEqual(self.files(), [])
    def test_the_docks_icon_goes_also_where_the_entry_is_gone_already(self):
        self.add(); [path.unlink() for path in self.files()]; paths, act, _ = self.removal(); self.assertEqual(paths, [ICON]); act(); self.assertEqual(self.favorites(), OTHERS)
    def test_an_entry_is_written_whole_or_not_at_all(self):
        with unittest.mock.patch.dict(os.environ, {"PATH": "/usr/bin:/a\udce9b:/bin"}): self.assertEqual(self.add()[0], 0)
        text = self.entry.read_text(encoding="utf-8"); self.assertIn("Exec=env PATH=/usr/bin:/bin ", text)
        with unittest.mock.patch.object(pathlib.Path, "write_text", side_effect=OSError("the disk is full")):
            code, said = self.add(); self.assertEqual(code, 1); self.assertIn("the disk is full", said)
        self.assertEqual(self.entry.read_text(encoding="utf-8"), text); self.assertEqual(self.add()[0], 0)
    def test_the_docks_other_names_are_written_as_gnome_reads_them(self):
        held = ["My\u00a0App.desktop", "a'b\\c.desktop", "é.desktop"]
        self.assertEqual(desktop.names(held), "['My\\U000000a0App.desktop', 'a\\'b\\\\c.desktop', 'é.desktop']"); self.assertEqual(ast.literal_eval(desktop.names(held)), held)
        self.programs.gnome = desktop.names(held); self.add(); self.assertEqual(self.favorites(), [*held, "nyx.desktop"])
        try:
            from gi.repository import GLib
        except ImportError:
            return   # GNOME's own reading is asked where it is here
        self.assertEqual(GLib.Variant.parse(GLib.VariantType("as"), desktop.names(held), None, None).unpack(), held)
    def test_the_installer_puts_it_there_at_the_first_install_that_gets_so_far(self):
        tools, fake, log = self.root / "tools", self.root / "fake.py", self.root / "log"; tools.mkdir(); fake.write_text(NYX)
        for name, text in (("uname", "#!/bin/sh\necho Linux\n"), ("bwrap", "#!/bin/sh\n"), ("git", GIT)): (tools / name).write_text(text); (tools / name).chmod(0o755)
        (tools / "python3").symlink_to(sys.executable)
        def run(home, code=0, **more):
            log.write_text(""); (self.root / home).mkdir(exist_ok=True)
            done = subprocess.run(["sh", str(ROOT / "site/install.sh")], env={"PATH": f"{tools}:/usr/bin:/bin", "HOME": str(self.root / home), "FAKE_NYX": str(fake), "FAKE_LOG": str(log), **more},
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, start_new_session=True)
            self.assertEqual(done.returncode, code, done.stdout + done.stderr)
            return log.read_text().splitlines(), "Open Nyx from its icon." in done.stdout.splitlines()
        self.assertEqual(run("one", DISPLAY=":0"), (["install", "desktop --install"], True))
        self.assertEqual(run("one", DISPLAY=":0"), (["install"], False))
        self.assertEqual(run("two"), (["install"], False))
        broken = NYX + 'sys.exit(1 if sys.argv[1] == "install" else 0)\n'
        fake.write_text(broken); self.assertEqual(run("four", 1, DISPLAY=":0"), (["install"], False))          # it stopped before the icon
        (self.root / "four/.local/share/nyx/nyx.py").write_text(NYX); self.assertEqual(run("four", DISPLAY=":0"), (["install", "desktop --install"], True)); fake.write_text(NYX)
        fake.write_text(NYX.replace(".touch()", "") + 'sys.exit(1 if sys.argv[1] == "desktop" else 0)\n')   # it could not be put there: the next install tries again
        for _ in range(2): self.assertEqual(run("five", DISPLAY=":0"), (["install", "desktop --install"], False))
        fake.write_text(NYX); self.assertEqual(run("three", WAYLAND_DISPLAY="wayland-0"), (["install", "desktop --install"], True))


if __name__ == "__main__":
    unittest.main()
