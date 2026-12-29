# SPDX-License-Identifier: AGPL-3.0-only
"""Every test of tests/, a file at a time in a program of its own and a few files beside one another: python3 tests.
The same tests as `python3 -m unittest discover tests`, in a fifth of the time. What failed is told as unittest tells it."""
import concurrent.futures, os, pathlib, re, subprocess, sys, tempfile, time
HERE = pathlib.Path(__file__).resolve().parent
LIVE = ("DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "SSH_AUTH_SOCK")   # the ways to the person's live session, which no test has
ALONE = f"import sys; sys.path.insert(0, {str(HERE)!r}); import test_0_plain_git, unittest; unittest.main(module=None)"   # what holds for every test is set there, for one file as for all
LONGEST = 600   # seconds the tests of one file may take
PLAIN = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"}   # the person's own git settings, a name or a signature on each commit, are no part of a test: what test_0_plain_git.py says where all run in one program
BESIDE = 6      # files at once: tests that send signals and wait for clocks need room beside them


def one(path):
    with tempfile.TemporaryDirectory(prefix="nyx-tests-", ignore_cleanup_errors=True) as own:   # the owner's Nyx is no part of a test: one that names no home has an empty one here
        return ran(path, {"NYX_CONFIG": f"{own}/config", "NYX_DATA": f"{own}/data", "NYX_OWNERS": os.environ.get("NYX_CONFIG", "~/.config/nyx")})   # test_public.py alone reads the last: the names that may not be here


def ran(path, own):
    try: done = subprocess.run([sys.executable, "-c", ALONE, "discover", "-s", str(HERE), "-p", path.name], cwd=HERE.parent, env={**{name: value for name, value in os.environ.items() if name not in LIVE}, **PLAIN, **own}, capture_output=True, text=True, errors="replace", timeout=LONGEST)
    except subprocess.TimeoutExpired: return path.name, None, f"ERROR: {path.name}\nit didn't end in {LONGEST} seconds\n"
    return path.name, done.returncode, done.stderr


def main():
    began, files = time.monotonic(), sorted(HERE.glob("test*.py"), key=lambda path: -path.stat().st_size)   # the longest first, so none is left for the end
    with concurrent.futures.ThreadPoolExecutor(min(BESIDE, os.cpu_count() or 1)) as beside:
        ended = []
        for told in concurrent.futures.as_completed([beside.submit(one, path) for path in files]):
            ended.append(told.result())
            if os.environ.get("NYX_TESTS_SHOWN"): print(f"{len(ended)} of {len(files)} files", flush=True)   # for `nyx update`, which shows it; whoever else reads these tests is told only how they ended
    count = lambda pattern, said: sum(map(int, re.findall(pattern, said, re.M)[-1:]))
    wrong = [(name, said) for name, code, said in ended if code != 0 and not (code == 5 and count(r"skipped=(\d+)", said))]   # 5: Python's word for "no test ran"; where all were skipped, that is said
    for name, said in sorted(wrong): print(f"{said}\n{name} FAILED\n", file=sys.stderr)
    ran, skipped = (sum(count(pattern, said) for _, _, said in ended) for pattern in (r"^Ran (\d+) test", r"skipped=(\d+)"))
    print(f"Ran {ran} tests of {len(files)} files in {time.monotonic() - began:.0f}s: {len(wrong)} files failed, {skipped} tests skipped\n" + ("FAILED" if wrong or not files else "OK"), file=sys.stderr)
    return 1 if wrong or not files else 0


if __name__ == "__main__":
    sys.exit(main())
