# SPDX-License-Identifier: AGPL-3.0-only
"""Every end-to-end test, each in a program of its own and a few at a time: python3 tests/e2e. What failed is told as
unittest tells it; a test that was skipped is counted as skipped, and where all were, nothing is said to have passed."""
import concurrent.futures, os, pathlib, re, subprocess, sys, time, unittest
HERE = pathlib.Path(__file__).resolve().parent
APART = {**{name: value for name, value in os.environ.items() if name not in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "SSH_AUTH_SOCK")}, "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"}   # no way to the person's live session
LONGEST = 600   # seconds one test may take


def names(suite):
    for one in suite:
        if isinstance(one, unittest.TestSuite): yield from names(one)
        else: yield one.id()


def one(name):
    try: done = subprocess.run([sys.executable, "-m", "unittest", name], cwd=HERE, env=APART, capture_output=True, text=True, errors="replace", timeout=LONGEST)
    except subprocess.TimeoutExpired: return name, None, f"ERROR: {name}\nit didn't end in {LONGEST} seconds\n"
    return name, done.returncode, done.stderr


def main():
    began, sys.path[:0] = time.monotonic(), [str(HERE)]
    found = list(names(unittest.TestLoader().discover(str(HERE))))
    with concurrent.futures.ThreadPoolExecutor(min(6, os.cpu_count() or 1)) as beside: ended = list(beside.map(one, found))
    failed = [(name, said) for name, code, said in ended if code not in (0, 5)]   # 5: Python's word for "every test was skipped"
    skipped = [re.search(r"skipped=(\d+)", said) or code == 5 for _, code, said in ended if code in (0, 5)]
    for _, said in failed: print(said, file=sys.stderr)
    count = sum(map(bool, skipped)); print(f"Ran {len(found)} end-to-end tests in {time.monotonic() - began:.0f}s: {len(found) - len(failed) - count} passed, {len(failed)} failed, {count} skipped", file=sys.stderr)
    print("FAILED" if failed or not found else "SKIPPED: none of them can run here" if count == len(found) else "OK", file=sys.stderr)
    return 1 if failed or not found else 127 if count == len(found) else 0   # 127: the command could not be run here, which Nyx counts as skipped


if __name__ == "__main__":
    sys.exit(main())
