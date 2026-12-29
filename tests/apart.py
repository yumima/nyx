# SPDX-License-Identifier: AGPL-3.0-only
"""Try a command, an install or a removal among them, on a computer somebody uses: python3 tests/apart.py <command>...

Another HOME alone keeps nothing apart: a program still reaches the person's live session, which changes the person's own
settings and services. Here the command has an empty home of its own, no way to the session, and nothing outside that home
can be written. The network is there. Without bubblewrap it does not run at all. The home is removed at the end."""
import os, pathlib, pwd, shutil, subprocess, sys, tempfile
KEPT = ("PATH", "LANG", "TERM")   # all that is taken over of the person's environment


def room(words, home, reads=()):
    """The words that start a command in a home of its own, in the place of the account's; `reads` are folders it may see."""
    if not (bwrap := shutil.which("bwrap")): raise SystemExit("apart: without bubblewrap (bwrap) nothing is kept apart, so nothing was run")
    own = pwd.getpwuid(os.getuid()).pw_dir
    given = {name: os.environ[name] for name in KEPT if name in os.environ} | {"HOME": own, "USER": "owner"}
    return [bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", "/run/user", "--tmpfs", "/home", "--bind", str(home), own,
            *(word for one in reads for word in ("--ro-bind", str(one), str(one))), "--unshare-pid", "--unshare-ipc", "--new-session", "--die-with-parent", "--chdir", own,
            "--clearenv", *(word for name, value in given.items() for word in ("--setenv", name, value)), "--", *words]


def main(words):
    if not words: raise SystemExit(__doc__)
    with tempfile.TemporaryDirectory(prefix="nyx-apart-") as home:
        (pathlib.Path(home) / "Desktop").mkdir()
        return subprocess.run(room(words, home, [pathlib.Path(__file__).resolve().parents[1]])).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
