# SPDX-License-Identifier: AGPL-3.0-only
"""No test and no trial reaches the live session of whoever runs it, and what Nyx does to a desktop is tried on a real one
of its own: a stand-in holds only what its writer already believed."""
import ast, contextlib, importlib.util, io, os, pathlib, shutil, subprocess, sys, tempfile, threading, time, unittest
HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import apart, test_0_plain_git

TOOLS = ("dbus-run-session", "gsettings", "dconf")
STOCK, PINNED = "['stock.desktop']", "['mine.desktop', 'other.desktop']"
SCHEMA = f'<schemalist><schema id="org.gnome.shell" path="/org/gnome/shell/"><key name="favorite-apps" type="as"><default>{STOCK}</default></key></schema></schemalist>'


class Turns(unittest.TestCase):
    def test_a_second_run_of_the_end_to_end_tests_waits_for_the_first(self):
        spec = importlib.util.spec_from_file_location("nyx_e2e_runner", HERE / "e2e/__main__.py"); runner = importlib.util.module_from_spec(spec); spec.loader.exec_module(runner)
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stderr(io.StringIO()) as said:
            place = f"{folder}/turn"; first = runner.alone(place=place); self.assertEqual(said.getvalue(), "")
            ends = threading.Timer(0.5, os.close, [first]); ends.start(); began = time.monotonic(); second = runner.alone(place=place); self.assertGreater(time.monotonic() - began, 0.3); ends.join()
            self.assertIn("waiting for another run", said.getvalue()); os.close(runner.alone(0, place)); os.close(second)


class Walls(unittest.TestCase):
    def test_a_test_has_no_way_to_the_live_session(self):
        for name in test_0_plain_git.LIVE: self.assertNotIn(name, os.environ)
        self.assertEqual(os.environ["DBUS_SESSION_BUS_ADDRESS"], test_0_plain_git.NO_BUS)

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("bwrap"), "bubblewrap is not here")
    def test_a_trial_sees_an_empty_home_and_no_session(self):
        look = ('import os, pathlib; home = pathlib.Path.home(); print(sorted(p.name for p in home.iterdir()), os.listdir("/run/user"), sorted(set(os.environ) & {"DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "SSH_AUTH_SOCK"}))\n'
                '(home / "x").write_text("x")\ntry: open("/var/tmp/nyx-apart-stray", "w"); print("wrote outside")\nexcept OSError: print("held")')
        with tempfile.TemporaryDirectory() as home:
            done = subprocess.run(apart.room([sys.executable, "-c", look], home), capture_output=True, text=True, timeout=30)
            if "ermission" in done.stderr and not done.stdout: self.skipTest("this system lets no room be made")
            self.assertEqual(done.stdout, "[] [] []\nheld\n", done.stderr); self.assertTrue((pathlib.Path(home) / "x").is_file())


@unittest.skipUnless(sys.platform == "linux" and all(map(shutil.which, (*TOOLS, "glib-compile-schemas"))), "GNOME's own programs are not here")
class RealDock(unittest.TestCase):
    """GNOME's own programs on a session bus of their own, with a home of their own."""
    def dock_after(self, home):
        with tempfile.TemporaryDirectory() as folder:
            top = pathlib.Path(folder); schemas = top / "schemas"; schemas.mkdir(); (schemas / "dock.gschema.xml").write_text(SCHEMA)
            subprocess.run(["glib-compile-schemas", str(schemas)], check=True, capture_output=True)
            for one in ("own", "other"): (top / one).mkdir()
            env = {**os.environ, "GSETTINGS_SCHEMA_DIR": str(schemas), "HOME": str(top / "own"), "XDG_RUNTIME_DIR": str(top), "PYTHONPATH": str(HERE.parent), "OWN": str(top / "own")}
            for name in ("DBUS_SESSION_BUS_ADDRESS", "XDG_CONFIG_HOME", "GSETTINGS_BACKEND", "DCONF_PROFILE"): env.pop(name, None)
            add = "import desktop, os, pathlib; desktop.account_home = lambda: pathlib.Path(os.environ['OWN']); print(desktop.in_dock())"
            get, put = "gsettings get org.gnome.shell favorite-apps", f'gsettings set org.gnome.shell favorite-apps "{PINNED}"'
            done = subprocess.run(["dbus-run-session", "--", "sh", "-c", f'{put} && {get} && HOME="{top / home}" "$0" -c "$1" >&2; {get}', sys.executable, add], env=env, capture_output=True, text=True, timeout=60)
            before, after = (done.stdout.splitlines() + ["", ""])[:2]
            if before != PINNED: self.skipTest(f"GNOME's own program can't keep a list here: {done.stderr.strip()[:200]}")   # nothing of Nyx's was asked yet
            return ast.literal_eval(after), done.stderr

    def test_what_the_owner_pinned_stays_and_nyx_is_added(self):
        self.assertEqual(self.dock_after("own")[0], [*ast.literal_eval(PINNED), "nyx.desktop"])
    def test_with_another_home_nothing_changes(self):
        after, said = self.dock_after("other"); self.assertEqual(after, ast.literal_eval(PINNED), said); self.assertIn("left alone", said)


if __name__ == "__main__":
    unittest.main()
