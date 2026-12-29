# SPDX-License-Identifier: AGPL-3.0-only
"""The tests go by no git setting of this computer or its owner: a signature asked for on each commit, a hook, or no name
to commit under must not decide whether a version passes, since `nyx update` moves only to one that does. Discovery loads
every module before it runs any, so what is set here holds for them all."""
import os, subprocess, unittest

os.environ.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
# Nor do they reach the person's live session, whose settings and services are the person's own whatever HOME a test names.
LIVE, NO_BUS = ("DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "SSH_AUTH_SOCK"), "unix:path=/nonexistent"
for name in LIVE: os.environ.pop(name, None)
os.environ["DBUS_SESSION_BUS_ADDRESS"] = NO_BUS


class PlainGit(unittest.TestCase):
    def test_no_setting_of_the_owner_is_seen(self):
        said = subprocess.run(["git", "config", "--list", "--show-scope"], cwd=os.path.abspath(os.sep), capture_output=True, text=True)
        self.assertEqual([line for line in said.stdout.splitlines() if line.startswith(("global", "system"))], [])


if __name__ == "__main__":
    unittest.main()
