# SPDX-License-Identifier: AGPL-3.0-only
"""Every end-to-end test, each in a program of its own and a few at a time: python3 tests/e2e. What failed is told as
unittest tells it; a test that was skipped is counted as skipped, and where all were, nothing is said to have passed."""
import concurrent.futures, fcntl, os, pathlib, re, subprocess, sys, tempfile, time, unittest
HERE = pathlib.Path(__file__).resolve().parent
sys.path.append(str(HERE.parent)); import own_folder
APART = {**{name: value for name, value in os.environ.items() if name not in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "SSH_AUTH_SOCK")}, "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"}   # no way to the person's live session
LONGEST = 600   # seconds one test may take


def names(suite):
    for one in suite:
        if isinstance(one, unittest.TestSuite): yield from names(one)
        else: yield one.id()


def one(name, folder, held):
    try: done = subprocess.run([sys.executable, "-m", "unittest", name], cwd=HERE, env=APART | {"TMPDIR": str(folder)}, pass_fds=held, capture_output=True, text=True, errors="replace", timeout=LONGEST)
    except subprocess.TimeoutExpired: return name, None, f"ERROR: {name}\nit didn't end in {LONGEST} seconds\n"
    return name, done.returncode, done.stderr


def alone(longest=1800, place=None):
    """Wait for another run of these tests on this computer to end: two at once ask more of its key store than it takes from
    one account. Returns what holds the turn, which ends with this program; after `longest` seconds they are run all the same."""
    turn = os.open(place or f"{tempfile.gettempdir()}/nyx-e2e-{os.getuid()}", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    until, said = time.monotonic() + longest, False
    while True:
        try: fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB); return turn
        except BlockingIOError:
            if time.monotonic() >= until: return turn
            if not said: said = print("waiting for another run of these tests to end", file=sys.stderr, flush=True) is None
            time.sleep(0.2)


def main():
    turn = alone()   # held until this program and each test it started have ended
    began, sys.path[:0] = time.monotonic(), [str(HERE)]
    found = list(names(unittest.TestLoader().discover(str(HERE))))
    with own_folder.of_a_run("nyx-e2e-run.") as (folder, held), concurrent.futures.ThreadPoolExecutor(min(6, os.cpu_count() or 1)) as beside: ended = list(beside.map(lambda name: one(name, folder, (held, turn)), found))
    failed = [(name, said) for name, code, said in ended if code not in (0, 5)]   # 5: Python's word for "every test was skipped"
    skipped = [re.search(r"skipped=(\d+)", said) or code == 5 for _, code, said in ended if code in (0, 5)]
    for _, said in failed: print(said, file=sys.stderr)
    count = sum(map(bool, skipped)); print(f"Ran {len(found)} end-to-end tests in {time.monotonic() - began:.0f}s: {len(found) - len(failed) - count} passed, {len(failed)} failed, {count} skipped", file=sys.stderr)
    print("FAILED" if failed or not found else "SKIPPED: none of them can run here" if count == len(found) else "OK", file=sys.stderr)
    return 1 if failed or not found else 127 if count == len(found) else 0   # 127: the command could not be run here, which Nyx counts as skipped


if __name__ == "__main__":
    sys.exit(main())
